"""Offline exercises of the experimental reader. No model service or private archive."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from myrmia import ContentReader, ContentTree
from myrmia.content_revision import KEEP, ContentRevision, RevisionUnavailable, pairs, pieces
from tests.test_content_reader import output


def cost(text):
    return len(text.encode())


class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.tree = ContentTree(":memory:", page_bytes=73, fanout=3)
        self.addCleanup(self.tree.close)
        self.events = []
        self.calls = []

    def worker(self, respond, *, all_pairs=True):
        def complete(prompt, limit, window):
            n = cost(prompt) + 23
            self.assertLessEqual(n + limit, window)
            self.calls.append(prompt)
            result = respond(prompt, limit)
            if isinstance(result, str):
                result = output(result, inputs=n)
            return result

        reader = ContentReader(
            self.tree, complete, profile="offline", window=4096, record=self.events.append
        )
        if all_pairs is None:
            return ContentRevision(reader, cost)
        return ContentRevision(reader, cost, all_pairs=all_pairs)

    def log(self, what):
        return [e for e in self.events if e["action"] == what]

    def test_dense_repeated_entries_overlap_and_boundaries(self):
        self.tree.append("binary", "bad", b"\xff")
        item = "café ø\r\n湖 🧀" * 80
        for _ in range(2):
            root = self.tree.append("file", "e", item)
        self.tree.append("prompt", "Later", "ignore this")
        for budget in (40, 81, 591, 6000):
            groups = list(pieces(self.tree, root, cost, budget))
            ends = {2: 0, 3: 0}
            for group in groups:
                total = 0
                for r in group:
                    self.assertEqual(r.key, self.tree.source(root, r.ordinal - 1).key)
                    self.assertLessEqual(r.start, ends[r.ordinal])
                    self.assertGreater(r.end, ends[r.ordinal])
                    text = self.tree.read(r.key, r.start, r.end).decode()
                    self.assertEqual(text.encode(), item.encode()[r.start : r.end])
                    ends[r.ordinal] = r.end
                    total += cost(r.label() + text)
                self.assertLessEqual(total, budget)
            self.assertEqual(ends, {2: cost(item), 3: cost(item)})
        with self.assertRaises(RevisionUnavailable):
            list(pieces(self.tree, root, cost, 2))

    def test_all_pairs_keep_revise_and_publish_once(self):
        self.tree.append("file", "source", "1234567890 " * 310)
        earlier = self.tree.append("binary", "missing", b"\xff")

        def respond(prompt, limit):
            if len(self.calls) == 1:
                self.assertIn("No draft yet.", prompt)
                return " A "
            self.assertIn("Current draft\nA\n", prompt)
            size = len(self.log("piece"))
            if self.log("adjacent") and f"Original passages 1 and {size} of {size}" in prompt:
                return " B "
            return " " + KEEP + "\n"

        worker = self.worker(respond)
        self.assertEqual(worker.turn("Which version?"), "B")
        n = len(self.log("piece"))
        self.assertGreater(n, 2)
        self.assertEqual(
            [e["path"] for e in self.log("draft")],
            [f"{i}-{i + d}" for d in range(1, n) for i in range(1, n - d + 1)],
        )
        self.assertEqual(len(self.calls), n * (n - 1) // 2)
        self.assertTrue(all("Unavailable binary entries: 1" in p for p in self.calls))
        self.assertEqual([e["text"] for e in self.log("adjacent")], ["A"])
        self.assertEqual(self.tree.snapshot(2), earlier)
        self.assertEqual(
            [r.kind for r in self.tree.sources(self.tree.root)],
            ["file", "binary", "prompt", "response"],
        )
        self.assertEqual(self.tree.read(self.tree.source(self.tree.root, 3).key), b"B")

    def test_only_adjacent_by_default_and_fits_directly_after_restart(self):
        self.tree.append("file", "doc", "z" * 2800)
        worker = self.worker(lambda p, n: "done", all_pairs=None)
        self.assertEqual(worker.turn("read"), "done")
        self.assertEqual(len(self.calls), len(self.log("piece")) - 1)
        with TemporaryDirectory() as d:
            db = Path(d) / "store"
            with ContentTree(db) as t:
                t.append("file", "a", "retained")
            with ContentTree(db) as t:
                self.tree = t
                self.assertEqual(self.worker(lambda p, n: "reply").turn("again"), "reply")
                self.assertIn("retained", self.calls[-1])
                self.assertNotIn("Current draft", self.calls[-1])

    def test_oversized_stream_keeps_every_byte(self):
        raw = ("Please review.\n\n" + "Äbc" * 1400 + "\n\nGive a short response.").encode()

        def reply(prompt, limit):
            return "done" if "Original passages " in prompt else "[]"

        self.assertEqual(self.worker(reply, all_pairs=False).turn_stream(BytesIO(raw)), "done")
        self.assertEqual(self.tree.read(self.tree.source(self.tree.root, 0).key), raw)
        self.assertTrue(self.log("task"))
        seen = set()
        for e in self.log("piece"):
            for r in e["ranges"]:
                seen.update(range(r["start"], r["end"]))
        self.assertEqual(seen, set(range(len(raw))))

    def test_empty_retention_cannot_publish(self):
        self.tree.append("file", "doc", "a" * 3500)
        with self.assertRaises(RevisionUnavailable):
            self.worker(lambda *_: KEEP).turn("go")
        self.assertEqual(self.tree.node(self.tree.root).count, 2)
        self.assertFalse(self.log("result"))

    def test_cutoff_does_not_overwrite_adjacent_or_create_response(self):
        self.tree.append("file", "doc", "a" * 3500)

        def answer(p, n):
            if self.log("adjacent"):
                return output("cut", "length", inputs=cost(p) + 23, used=n)
            return "first"

        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.worker(answer).turn("go")
        self.assertEqual([r["text"] for r in self.log("adjacent")], ["first"])
        self.assertGreaterEqual(sum("error" in e for e in self.log("revise")), 2)
        self.assertEqual(self.tree.node(self.tree.root).count, 2)
        self.assertTrue(all(x["text"] == "first" for x in self.log("draft")))

    def test_missing_range_list_does_not_complete(self):
        with TemporaryDirectory() as folder:
            f = Path(folder) / "empty"
            f.touch()
            with self.assertRaisesRegex(ValueError, "Incomplete range"):
                list(pairs(f, 3, 1))

    def test_completed_first_pass_survives_an_oversized_handoff(self):
        self.tree.append("file", "a", "x" * 3500)

        # A tokenizer may measure the returned string differently from the provider.
        def last(p, n):
            size = len(self.log("piece"))
            if f"Original passages {size - 1} and {size} of {size}" in p:
                return "e" * 1025
            return "first"

        with self.assertRaisesRegex(RevisionUnavailable, "Draft cannot fit"):
            self.worker(last).turn("go")
        self.assertEqual(self.log("adjacent")[0]["text"], "e" * 1025)
        self.assertFalse(self.log("result"))
