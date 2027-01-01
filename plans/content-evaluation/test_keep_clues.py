from dataclasses import replace
import unittest

from myrmia import ContentTree
from keep_clues import extend
from second_reading import originals


class Preserve(unittest.TestCase):
    def setUp(self):
        self.tree = ContentTree(":memory:", page_bytes=5)
        self.addCleanup(self.tree.close)
        self.tree.append("file", "a", "αβ\n\nblue\n\ngreen")
        root = self.tree.append("file", "a", "αβ\n\nblue\n\ngreen")
        self.a, self.b = originals(self.tree, root)
        self.old = replace(self.a, end=4)
        self.blue = replace(self.a, start=6, end=10)
        self.other = replace(self.blue, ordinal=2)
        self.green = replace(self.a, start=12)

    def render(self, rs):
        return (
            "head"
            + "".join(r.label() + self.tree.read(r.key, r.start, r.end).decode() for r in rs)
            + "tail"
        )

    def run_view(self, room, selected, direct=(), shared=()):
        return extend(self.tree, [self.old], shared, selected, direct, self.render, len, room=room)

    def test_exact_fit_expands_across_pages(self):
        ranges, text, log = self.run_view(len(self.render([self.a])), {self.blue: dict(rank=1)})
        self.assertEqual(ranges, [self.a])
        self.assertEqual(text, self.render([self.a]))
        self.assertFalse(log[0]["fits"])
        self.assertTrue(log[-1]["fits"])

    def test_merge_counts_full_labels(self):
        ranges, text, log = self.run_view(1000, {self.blue: dict(rank=0)}, [self.other])
        self.assertEqual(ranges, [self.a, self.b])
        self.assertIn("αβ", text)
        self.assertEqual(log[0]["reason"], "selected")

    def test_ties_and_room(self):
        new = dict(rank=0)
        rs, text, log = self.run_view(
            len(self.render([self.old, self.other])),
            {self.blue: new, self.other: new},
            [self.green],
        )
        self.assertEqual(log[0]["source"]["ordinal"], 2)
        self.assertEqual(log[1]["fits"], False)
        self.assertEqual(rs[1], self.other)
        self.assertEqual(self.render(rs), text)

    def test_no_space_or_already_shared(self):
        limit = len(self.render([self.old]))
        for room, shared in ((limit, []), (200, [self.blue])):
            rs, text, log = self.run_view(room, {self.blue: dict(rank=1)}, shared=shared)
            self.assertEqual(rs, [self.old])
            self.assertEqual(text, self.render(rs))
            self.assertFalse(any(step["fits"] for step in log))
        with self.assertRaises(ValueError):
            self.run_view(limit - 1, {})

    def test_empty_selection_keeps_prompt(self):
        before = self.render([self.old])
        self.assertEqual(self.run_view(500, {}), ([self.old], before, []))

    def test_utf8_neighborhood_at_dense_boundary(self):
        # A whole paragraph cannot fit. Each fallback byte radius cuts a
        # three-byte code point at one or both of its ends.
        root = self.tree.append("file", "c", "文" * 3000)
        last = list(originals(self.tree, root))[-1]
        r = replace(last, start=3900, end=3903)
        rs, text, log = extend(
            self.tree,
            [self.old],
            [],
            {r: dict(rank=1)},
            [],
            self.render,
            lambda s: len(s.encode()),
            room=300,
        )
        self.assertEqual(rs[0], self.old)
        self.assertEqual(len(rs), 2)
        self.assertEqual(rs[1].start % 3, 0)
        self.assertEqual(rs[1].end % 3, 0)
        self.assertLess(rs[1].start, r.start)
        self.assertGreater(rs[1].end, r.end)
        self.assertEqual(text, self.render(rs))
        self.assertEqual(log[-1]["reason"], "nearby")

    def test_all_selected_before_expansion(self):
        rs, _, log = self.run_view(200, {self.blue: dict(rank=1), self.other: dict(rank=2)})
        self.assertEqual([v["reason"] for v in log[:2]], ["selected", "selected"])
        self.assertEqual(rs, [self.a, self.b])


if __name__ == "__main__":
    unittest.main()
