"""Mechanical invariants of the content hierarchy, independent of model quality."""

import io
import math
import random
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zipfile import ZipFile

from myrmia import ContentTree


class Slow(io.BytesIO):
    def read(self, n=-1):
        return super().read(min(n, 1))


class ContentTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "store.db"

    def test_round_trip_14_books_after_restart(self):
        archive = Path(__file__).parents[1] / "examples/oz/oz.zip"
        with ZipFile(archive) as books:
            names = books.namelist()
            self.assertEqual(len(names), 14)
            with ContentTree(self.path, page_bytes=3000) as tree:
                for name in names:
                    with books.open(name) as source:
                        last = tree.append("file", name, source)
            with ContentTree(self.path) as tree:
                self.assertEqual(tree.root, last)
                for i, name in enumerate(names):
                    key = tree.snapshot(i + 1)
                    a = tree.source(key, i)
                    self.assertEqual(a.name, name)
                    self.assertEqual(a, tree.source(last, i))
                    self.assertEqual(tree.read(a.key), books.read(name))
                self.assertEqual(tree.read(last), b"".join(books.read(k) for k in names))

    def test_streaming_deterministic_pages_odd_characters_and_ranges(self):
        rng = random.Random(537)
        symbols = ["a", "𐌸", "🦋", "\r\n", "ñ", "\x00", "e\u0301", "行", " ", "\t"]
        for budget in (4, 5, 8, 17, 67, 600):
            raw = "".join(rng.choices(symbols, k=507)).encode()
            with (
                ContentTree(":memory:", page_bytes=budget, fanout=3) as a,
                ContentTree(":memory:", page_bytes=budget, fanout=3) as b,
            ):
                key = a.append("prompt", "重复", raw)
                self.assertEqual(key, b.append("prompt", "重复", Slow(raw)))
                pages = [n.data for n in a.walk(key) if n.kind == "page"]
                self.assertTrue(all(0 < len(p) <= budget for p in pages))
                self.assertEqual("".join(p.decode() for p in pages), raw.decode())
                self.assertEqual(b"".join(a.chunks(key)), raw)
                for _ in range(50):
                    start, end = sorted(rng.choices(range(len(raw) + 1), k=2))
                    self.assertEqual(a.read(key, start, end), raw[start:end])

    def test_cross_page_and_overlapping_matches(self):
        with ContentTree(self.path, page_bytes=4) as tree:
            tree.append("file", "same", "aaabbbbbbbbaaa")
            root = tree.append("file", "same", "aaabbbbbbbbaaa")
            self.assertEqual(
                list(tree.find(root, "bbb")), [(n, i) for n in (0, 1) for i in range(3, 9)]
            )
            self.assertEqual(list(tree.find(root, "abbbbbbbba")), [(0, 2), (1, 2)])
            self.assertEqual(list(tree.find(root, "aaaa")), [])
            self.assertEqual(len(list(tree.find(root, b"b"))), 16)
            self.assertEqual(tree.source(root, 0).key, tree.source(root, 1).key)
            root = tree.append("tool", "unicode", "abc🦋行🦋")
            self.assertEqual(list(tree.find(root, "🦋行")), [(2, 3)])
            with self.assertRaises(ValueError):
                list(tree.find(root, ""))

    def test_append_history_stays_shallow_and_old_snapshots_are_immutable(self):
        for fanout in (2, 3, 4, 9):
            with ContentTree(":memory:", fanout=fanout) as tree:
                self.assertIsNone(tree.root)
                for i in range(1, 1002):
                    key = tree.append(("prompt", "response", "tool")[i % 3], "turn", str(i))
                    if i in (1, fanout, fanout + 1, 500, 1001):
                        self.assertLessEqual(tree.node(key).level, math.ceil(math.log(i, fanout)))
                        self.assertEqual(tree.node(key).count, i)
                        self.assertEqual(tree.read(tree.source(key, i - 1).key), str(i).encode())
                self.assertTrue(all(len(n.children) <= fanout for n in tree.walk(key)))
                self.assertEqual(
                    [tree.read(n.key) for n in tree.sources(key)],
                    [str(i).encode() for i in range(1, 1002)],
                )
                self.assertEqual(tree.read(tree.snapshot(3)), b"123")
                self.assertEqual(tree.source(key, 2), tree.source(tree.snapshot(3), 2))

    def test_binary_empty_and_duplicate_names(self):
        with ContentTree(self.path, page_bytes=7) as tree:
            a = tree.append("file", "été", "")
            self.assertEqual(tree.read(a), b"")
            tree.append("binary", "été", bytes(range(256)))
            k = tree.append("file", "été", "latest")
            self.assertEqual(tree.read(tree.source(k, 1).key), bytes(range(256)))
            self.assertEqual(tree.read(k, 254, 258), b"\xfe\xffla")
            for start, end in [(-1, 2), (4, 3), (0, 263)]:
                with self.assertRaises(ValueError):
                    tree.read(k, start, end)
            for index in (-1, 3):
                with self.assertRaises(IndexError):
                    tree.source(k, index)
            with self.assertRaises(KeyError):
                tree.snapshot(4)
            with self.assertRaises(KeyError):
                tree.node("unknown")

    def test_bad_stream_rolls_back_and_bad_address_fails(self):
        with ContentTree(self.path, page_bytes=4) as tree:
            a = tree.append("response", "old", "kept")
            for data in (b"abcd\xff", b"ab\xf0\x9f", b"x" * 300 + b"\x80"):
                with self.assertRaises(UnicodeDecodeError):
                    tree.append("file", "bad", data)
                self.assertEqual(tree.root, a)
            with self.assertRaises(ValueError):
                tree.append("unknown", "test", "bad")
        with self.assertRaises(ValueError):
            ContentTree(self.path, page_bytes=7)
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT count(*) FROM nodes").fetchone()[0], 2)
        with db:
            db.execute("UPDATE nodes SET data=? WHERE data=?", (b"garbled", b"kept"))
        with ContentTree(self.path) as tree:
            with self.assertRaisesRegex(ValueError, "address"):
                tree.read(a)

    def test_multiple_connections_no_lost_appends(self):
        with ContentTree(self.path) as tree:
            tree.append("file", "name", "start")

        def send(i):
            with ContentTree(self.path) as writer:
                return writer.append("tool", "result", str(i))

        with ThreadPoolExecutor(max_workers=4) as workers:
            roots = list(workers.map(send, range(30)))
        with ContentTree(self.path) as tree:
            self.assertEqual(set(roots), {tree.snapshot(i) for i in range(2, 32)})
            self.assertCountEqual(
                [tree.read(n.key) for n in tree.sources(tree.root)],
                [b"start"] + [str(i).encode() for i in range(30)],
            )

    def test_summary_profiles_cannot_overwrite_original(self):
        with ContentTree(self.path) as tree:
            key = tree.append("file", "paper", "Original")
            tree.remember(key, "model A", "note")
            tree.remember(key, "model B", "another")
            tree.remember(key, "model A", "note")
            with self.assertRaises(ValueError):
                tree.remember(key, "model A", "changed")
        with ContentTree(self.path) as tree:
            self.assertEqual(tree.summary(key, "model A"), "note")
            self.assertEqual(tree.summary(key, "model B"), "another")
            self.assertIsNone(tree.summary(key, "unknown"))
            self.assertEqual(tree.read(key), b"Original")
