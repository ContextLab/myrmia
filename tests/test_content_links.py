"""Literal traversal is independent of model success and the demonstration content."""

import random
import unittest

from myrmia import ContentReader, ContentTree
from myrmia.content_links import linked
from myrmia.content_window import ContentWindow
from tests.test_content_reader import output


class LinksTests(unittest.TestCase):
    def test_chains(self):
        rng = random.Random(4897)
        for trial in range(16):
            ids = [f"Z/{n}" for n in rng.sample(range(10000, 99999), 25)]
            lines = [
                "Morning Glass " + ids[0],
                *(f"{a} = {b}" for a, b in zip(ids, ids[1:])),
                ids[-1] + " Done",
            ]
            rng.shuffle(lines)
            with ContentTree(":memory:", page_bytes=7) as tree:
                for s in lines:
                    key = tree.append("file", str(rng.random()), "\n" + s)
                tree.append("file", "other", "Unrelated X001")
                found = [
                    tree.read(r.key, r.start, r.end).decode()
                    for r, _, _ in linked(tree, key, "Trace Morning Glass")
                ]
                self.assertEqual(set(lines), {v for v in found if v.strip()})

    def test_collisions_and_page_splits(self):
        with ContentTree(":memory:", page_bytes=5) as tree:
            tree.append("file", "A", "First line\nRío Compass a-273\nAnother")
            tree.append("file", "B", "A-273 choice one\n")
            tree.append("file", "C", "Newer ledger\nA-273 choice two\n")
            tree.append("file", "D", "unrelated\n" * 4100)
            events = []
            reader = ContentReader(
                tree,
                lambda *_: output("Answer"),
                record=events.append,
                window=16384,
                profile="test",
            )
            ContentWindow(reader, follow_links=True).turn("Trace Río Compass")
            prompt = next(e["prompt"] for e in events if e["action"] == "work")
            for value in [
                "Río Compass a-273",
                "First line",
                "choice one",
                "choice two",
                "Newer ledger",
            ]:
                self.assertIn(value, prompt)
            edges = next(e["links"] for e in events if e["action"] == "ranges")
            self.assertEqual(sum(e["via"] == "a-273" for e in edges), 2)

    def test_common_value_does_not_link_everything(self):
        with ContentTree(":memory:") as tree:
            tree.append("file", "main", "Morning Glass 2025")
            for k in range(20):
                tree.append("file", str(k), "year 2025")
            found = list(linked(tree, tree.root, "Morning Glass"))
            self.assertEqual(len(found), 1)
            self.assertEqual(list(linked(tree, tree.root, "year 2025")), [])

    def test_focused_mode_keeps_identical_links_and_falls_back_without_any(self):
        def run(fill, request):
            events = []
            with ContentTree(":memory:") as tree:
                tree.append("file", "a", "Short Story X-235")
                tree.append("file", "b", "Header\nX-235 complete\n" + "unused " * 3500)
                reader = ContentReader(
                    tree,
                    lambda *_: output("done"),
                    profile="test",
                    window=16384,
                    record=events.append,
                )
                ContentWindow(reader, follow_links=True, fill=fill).turn(request)
            return next(e["links"] for e in events if e["action"] == "ranges"), next(
                e["prompt"] for e in events if e["action"] == "work"
            )

        original, message = run(True, "Check Short Story")
        focused, short = run(False, "Check Short Story")
        self.assertEqual(original, focused)
        self.assertIn("X-235 complete", short)
        self.assertIn("unused", message)
        self.assertNotIn("unused", short)
        self.assertEqual(run(True, "Unmatched"), run(False, "Unmatched"))
