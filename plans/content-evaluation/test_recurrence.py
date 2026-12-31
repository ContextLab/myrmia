"""Check the experiment on synthetic inputs. No model or benchmark data."""

from unittest import TestCase, main
from myrmia import ContentTree
from myrmia.content_access import Range
from recurrence import counted, diversify, occurrences, terms


class RecurrenceTests(TestCase):
    def setUp(self):
        self.tree = ContentTree(":memory:")
        self.addCleanup(self.tree.close)

    def add(self, text, kind="file"):
        key = self.tree.append(kind, "Text", text)
        number = self.tree.node(key).count
        item = self.tree.source(key, number - 1)
        return Range(number, item.key, 0, item.size, kind, "Text")

    def scan(self, goal="two words", omit=()):
        return occurrences(self.tree, self.tree.root, goal, omit)

    def test_one_mention_straddles_windows(self):
        self.add("a " * 2161 + "two words " + "b " * 550)
        self.assertEqual(self.scan()[0], {})

    def test_boundary(self):
        # A word cut off just before the last s in the first window.
        self.add("x " * 236 + "recurring " + "z " * 2600 + "recurrin")
        self.assertNotIn(("recurrin",), self.scan("recurrin")[0])
        self.assertEqual(list(terms("une école", left_cut=True, right_cut=True)), [])

    def test_distinct_occurrences_and_duplicate_entries(self):
        left = self.add("First two words.")
        self.add("First two words.")
        self.assertEqual(self.scan()[0], {})
        right = self.add("A different two words.", "prompt")
        hits, candidates, weights = self.scan()
        self.assertEqual(len(hits[("two", "words")]), 2)
        self.assertEqual(len(candidates), 2)
        self.assertTrue(all(w > 0 for w in weights.values()))
        self.assertEqual(self.scan(omit=[left])[0], {})
        self.assertTrue(all(r["regions"] == 1 for r in counted(hits, [right])))
        self.assertTrue(all(r["regions"] == 2 for r in counted(hits, [left, right])))

    def test_distant_utf8_matches(self):
        text = "ß Élan. " + ("茶 " * 1400) + "SS élan."
        self.add(text)
        hits = self.scan("ss Élan")[0]
        refs = hits[("ss", "élan")]
        self.assertEqual([text.encode()[a:b].decode() for _, a, b in refs], ["ß Élan", "SS élan"])

    def test_tie_is_stable_across_order(self):
        def selected(order, room):
            with ContentTree(":memory:") as tree:
                for text in order:
                    tree.append("file", "same", text)
                _, c, w = occurrences(tree, tree.root, "two words", [])
                picked = []

                def accept(ref):
                    if len(picked) >= room:
                        return False
                    picked.append(tree.read(ref.key))
                    return True

                diversify(c, w, accept)
                return picked

        data = ["first two words", "last two words", "two words again"]
        self.assertEqual(selected(data, 0), [])
        self.assertEqual(selected(data, 2), selected(reversed(data), 2))
        self.assertEqual(len(selected(data, 3)), 3)

    def test_merge_frees_room(self):
        earlier = self.add("a")
        bridge = self.add("b")
        hits = {earlier: (1, b"a", ["a"]), bridge: (2, b"b", ["b"])}
        order = []

        def add(ref):
            if ref == earlier and bridge not in order:
                return False
            order.append(ref)
            return True

        diversify(hits, {"a": 2, "b": 1}, add)
        self.assertEqual(order, [bridge, earlier])

    def test_different_roles_and_recovery(self):
        a = self.add("two words in a question", "prompt")
        b = self.add("two words in a reply", "response")
        self.assertEqual({r.kind for r in self.scan()[1]}, {"prompt", "response"})
        self.assertEqual(self.scan(omit=[b])[0], {})
        self.assertEqual(self.scan(omit=[a])[0], {})


if __name__ == "__main__":
    main()
