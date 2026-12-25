import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from myrmia import ContentLookup, ContentTree


class TestLookup(unittest.TestCase):
    def setUp(self):
        self.tree = ContentTree(":memory:", page_bytes=4, fanout=2)
        self.addCleanup(self.tree.close)

    def pages(self, lookup, **command):
        while command:
            page = lookup(**command)
            yield from page["items"]
            command = page["next"]

    def test_reopen(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "saved.db"
            with ContentTree(path) as tree:
                first = tree.append("file", "one", "Monday")
                second = tree.append("prompt", "two", "Tuesday")
                old = ContentLookup(tree, second)
                later = tree.append("response", "three", "Wednesday")
                self.assertEqual(old("list")["count"], 2)
                self.assertEqual(old("find", text="Wednesday")["items"], [])
                self.assertRaises(ValueError, old, "read", source=3)
                self.assertRaises(ValueError, ContentLookup, tree, tree.source(later, 1).key)
                self.assertRaises(ValueError, ContentLookup, tree, tree.node(first).children[0])
            with ContentTree(path) as tree:
                self.assertEqual(ContentLookup(tree, first)("read")["items"][0]["text"], "Monday")
                self.assertEqual(ContentLookup(tree, second)("list")["count"], 2)
                self.assertEqual(ContentLookup(tree, later)("list")["count"], 3)

    def test_list(self):
        for _ in range(13):
            root = self.tree.append("tool", "A" + "🤗" * 1000, "")
        lookup = ContentLookup(self.tree, root)
        result = lookup("list")
        self.assertEqual(len(result["items"]), 6)
        labels = list(self.pages(lookup, action="list"))
        self.assertEqual([i["source"] for i in labels], list(range(1, 14)))
        self.assertEqual(labels[0]["name"], "A" + "🤗" * 39)
        self.assertTrue(labels[0]["shortened"])
        self.assertEqual(lookup("read")["items"][0]["text"], "")
        self.assertIsNone(lookup("read")["next"])

    def test_exact_intervals(self):
        text = "é🌎中X" * 112
        raw = text.encode()
        lookup = ContentLookup(self.tree, self.tree.append("file", "unicode", text))
        for i in range(len(raw) + 1):
            page = lookup("read", offset=i)
            (item,) = page["items"]
            start = i
            while start < len(raw) and raw[start] & 192 == 128:
                start -= 1
            expected = raw[start : start + 1024].decode(errors="ignore")
            self.assertEqual(item["text"], expected)
            self.assertEqual(item["start"], start)
            self.assertEqual(item["end"], start + len(expected.encode()))
            if item["end"] == len(raw):
                self.assertIsNone(page["next"])
            else:
                self.assertEqual(page["next"]["offset"], item["end"])
        self.assertEqual("".join(x["text"] for x in self.pages(lookup, action="read")), text)

    def test_match_pages(self):
        raw = ("🤗" * 62 + "é" * 9 + "🤗" * 62).encode()
        self.tree.append("file", "x", raw)
        self.tree.append("binary", "x", raw + b"\xff")
        self.tree.append("file", "x", raw)
        query = "é" * 4
        lookup = ContentLookup(self.tree, self.tree.root)
        self.assertEqual(lookup("read", source=2)["unavailable"], "binary")
        self.assertEqual(len(lookup("find", text=query)["items"]), 3)
        self.assertEqual(lookup("find", text="🤗" * 32)["items"][0]["match_end"], 128)
        rows = list(self.pages(lookup, action="find", text=query, offset=249))
        self.assertEqual(
            [(r["source"], r["match_start"]) for r in rows],
            [(1, 248 + 2 * n) for n in range(1, 6)] + [(3, 248 + 2 * n) for n in range(6)],
        )
        for row in rows:
            self.assertEqual(raw[row["start"] : row["end"]], row["text"].encode())
            self.assertEqual(raw[row["match_start"] : row["match_end"]], query.encode())
            self.assertLessEqual(len(row["text"].encode()), 488)
            self.assertLessEqual(row["start"], row["match_start"])
            self.assertGreaterEqual(row["end"], row["match_end"])
        self.assertEqual(lookup("find", source=3, text=query, offset=len(raw))["items"], [])

    def test_no_crossing_sources(self):
        self.tree.append("prompt", "first", "blue")
        lookup = ContentLookup(self.tree, self.tree.append("response", "next", "berry"))
        self.assertEqual(lookup("find", text="blueberry")["items"], [])
        self.assertEqual(lookup("find", text="Berry")["items"], [])
        self.assertEqual(lookup("find", text="berry", offset=4)["items"][0]["kind"], "response")

    def test_seek(self):
        for i in range(40):
            self.tree.append("prompt", str(i), "abc")
        root = self.tree.append("tool", "large", "abcdef" * 3000 + "xyz")
        lookup = ContentLookup(self.tree, root)
        key = self.tree.source(root, 40).key
        with (
            patch.object(self.tree, "source", wraps=self.tree.source) as src,
            patch.object(self.tree, "chunks", wraps=self.tree.chunks) as chunks,
        ):
            matches = lookup("find", text="xyz", source=41, offset=18000)
            src.assert_called_once_with(root, 40)
            self.assertEqual(
                [c.args[1] for c in chunks.call_args_list if c.args[0] == key], [18000, 17760]
            )
            self.assertEqual(matches["items"][0]["match_start"], 18000)

    def test_bad_command(self):
        lookup = ContentLookup(self.tree, self.tree.append("file", "x", "abc"))
        for args in (
            {"source": True},
            {"source": 0},
            {"source": 2},
            {"offset": False},
            {"offset": 4},
            {"offset": -1},
            {"offset": 1.1},
            {"text": "x"},
            {"text": b""},
        ):
            self.assertRaises(ValueError, lookup, "read", **args)
        self.assertRaises(TypeError, lookup, "list", root=self.tree.root)
        self.assertRaises(ValueError, lookup, "list", offset=1)
        self.assertRaises(ValueError, lookup, "find", text="🤗" * 33)
        self.assertRaises(ValueError, lookup, "find", text="")
        self.assertRaises(ValueError, lookup, "find", text="x", offset=4)
        self.assertRaises(ValueError, lookup, "write")

    def test_repeated_branch_occurrences(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "saved.db"
            with ContentTree(path, page_bytes=4, fanout=2) as tree:
                root = tree.append("prompt", "first", "abcdefghabcd")
                page = tree.node(tree.node(root).children[0]).children[0]
                leaf = tree.node(page).children[0]
                tree.remember(root, "reader", "Earlier question")
                tree.remember(page, "reader", "Two pages")
                tree.remember(leaf, "reader", "Shared page")
                tree.append("response", "reply", "")
                saved = tree.append("prompt", "first", "abcdefghabcd")
                tree.append("tool", "future", "Not available")
            with ContentTree(path) as tree:
                first = ContentLookup(tree, root, "reader")
                self.assertEqual(first("branch")["items"][0]["summary"], "Earlier question")
                self.assertEqual(first("branch", path="1.1.1")["items"][0]["summary"], "Two pages")
                lookup = ContentLookup(tree, saved, "reader")
                self.assertEqual(lookup("branch")["items"][0]["last_source"], 3)
                self.assertIsNone(lookup("branch")["items"][0]["summary"])
                for n, prefix in [(1, "1.1.1"), (3, "1.2.1")]:
                    for suffix, start in [(".1.1.1", 0), (".1.2", 8)]:
                        leafpath = prefix + suffix
                        guide = lookup("branch", path=leafpath)["items"][0]
                        self.assertEqual(guide["summary"], "Shared page")
                        self.assertEqual((guide["first_source"], guide["last_source"]), (n, n))
                        self.assertEqual(guide["source"]["source"], n)
                        self.assertEqual(guide["source"]["size"], 12)
                        self.assertEqual((guide["start"], guide["end"]), (start, start + 4))
                        page = lookup("page", path=leafpath)["items"][0]
                        self.assertEqual(
                            (page["text"], page["text_start"], page["text_end"]),
                            ("abcd", start, start + 4),
                        )
                self.assertRaises(ValueError, lookup, "branch", path="1.2.2")
                self.assertEqual(lookup("branch", path="1.1.2")["items"][0]["children"], 0)

    def test_long_guide_and_page(self):
        text = "ab🦋世界🐢" * 750
        data = text.encode()
        with ContentTree(":memory:", page_bytes=len(data)) as tree:
            root = tree.append("tool", "tool", text)
            tree.remember(root, "chosen", text)
            tree.remember(root, "other", "a different guide")
            lookup = ContentLookup(tree, root, "chosen")
            self.assertIsNone(ContentLookup(tree, root)("branch")["items"][0]["summary"])
            for action, path, field in [("branch", "1", "summary"), ("page", "1.1", "text")]:
                command = dict(action=action, path=path)
                rows = list(self.pages(lookup, **command))
                self.assertEqual("".join(x[field] for x in rows), text)
                for offset in (0, 3, 4, 5, 1023, 1024, 1025, len(data) - 1, len(data)):
                    start = offset
                    while start < len(data) and data[start] & 192 == 128:
                        start -= 1
                    item = lookup(**command, offset=offset)["items"][0]
                    self.assertEqual(
                        item[field], data[start : start + 1024].decode(errors="ignore")
                    )
                    self.assertEqual(item[field + "_start"], start)
                    self.assertEqual(item[field + "_end"], start + len(item[field].encode()))
                self.assertRaises(ValueError, lookup, **command, offset=len(data) + 1)

    def test_guide_compatibility_slice(self):
        key = self.tree.append("file", "short", "xyz")
        self.tree.remember(key, "chosen", "🐦" * 290)
        lookup = ContentLookup(self.tree, key, "chosen")

        class SQLOnly:
            execute = self.tree._db.execute

        with patch.object(self.tree, "_db", SQLOnly()):
            guide = list(self.pages(lookup, action="branch", offset=3))
            self.assertEqual([len(x["summary"]) for x in guide], [256, 34])

    def test_nontext_guide(self):
        key = self.tree.append("prompt", "text", "x")
        self.assertRaises(ValueError, self.tree.remember, key, "chosen", b"\xff")
        with self.tree._db:
            self.tree._db.execute("INSERT INTO summaries VALUES(?,?,?)", ("chosen", key, b"\xff"))
        self.assertRaises(ValueError, ContentLookup(self.tree, key, "chosen"), "branch")
        for raw in (b"AB\xffCD", b"\x80" * 4, b"\xf0\x9f"):
            with self.tree._db:
                self.tree._db.execute("UPDATE summaries SET text = CAST(? AS TEXT)", (raw,))
            self.assertRaises(ValueError, ContentLookup(self.tree, key, "chosen"), "branch")

    def test_existing_utf16_database(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "utf16.db"
            db = sqlite3.connect(path)
            try:
                db.executescript("PRAGMA encoding='UTF-16le'; CREATE TABLE unrelated(id);")
            finally:
                db.close()
            with ContentTree(path) as tree:
                key = tree.append("prompt", "text", "x")
                guide = "x" + "🐱" * 2110
                tree.remember(key, "long", guide)
                self.assertEqual(
                    "".join(
                        p["summary"]
                        for p in self.pages(ContentLookup(tree, key, "long"), action="branch")
                    ),
                    guide,
                )
                tree.remember(key, "chosen", "🐱" * 301)
                lookup = ContentLookup(tree, key, "chosen")
                first = lookup("branch")
                self.assertEqual(first["next"]["offset"], 1024)
                last = lookup(**first["next"])
                self.assertEqual(last["items"][0]["summary"], "🐱" * 45)
                self.assertIsNone(last["next"])

    def test_random_access_to_late_leaf(self):
        with ContentTree(":memory:", page_bytes=4, fanout=8) as tree:
            for n in range(75):
                tree.append("file", str(n), "earlier")
            root = tree.append("response", "answer", "word" * 499 + "last")
            lookup = ContentLookup(tree, root)
            node = tree.node(root)
            path = "1"
            while node.children:
                path += "." + str(len(node.children))
                node = tree.node(node.children[-1])
            with (
                patch.object(tree, "read", side_effect=AssertionError),
                patch.object(tree, "sources", side_effect=AssertionError),
                patch.object(tree, "walk", side_effect=AssertionError),
                patch.object(tree, "node", wraps=tree.node) as visits,
            ):
                item = lookup("page", path=path)["items"][0]
                self.assertEqual(
                    (item["first_source"], item["text_start"], item["text"]), (76, 1996, "last")
                )
                self.assertLessEqual(visits.call_count, 2 + tree.fanout * path.count("."))

    def test_invalid_branch(self):
        key = self.tree.append("binary", "blob", b"\xffxxx")
        lookup = ContentLookup(self.tree, key)
        self.assertRaises(ValueError, lookup, "page")
        self.assertEqual(lookup("page", path="1.1")["unavailable"], "binary")
        self.assertRaises(ValueError, lookup, "branch", offset=1)
        self.assertRaises(ValueError, lookup, "branch", path="1" + ".1" * 250000)
        self.assertRaises(ValueError, lookup, "branch", source=1)
        self.assertRaises(ValueError, lookup, "page", path="1.1", text="")
        self.assertRaises(ValueError, lookup, "read", path="1")
        self.assertRaises(TypeError, lookup, "branch", profile="other")
        self.assertRaises(ValueError, ContentLookup, self.tree, key, "")
        for p in ("", "1.0", "1.01", "1.1.1", "1.", "1.2", key, "2", "1.１", True, 1, None):
            self.assertRaises(ValueError, lookup, "branch", path=p)
