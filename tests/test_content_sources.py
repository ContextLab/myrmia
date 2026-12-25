import unittest
import json
from examples.content.source_review import locate, firsts
from myrmia.content_access import Range
from myrmia import ContentTree


class Sources(unittest.TestCase):
    group = [(Range(2, "k", 58, 107, "file", "name"), "Éva had a cat.\nÉva had a cat.")]

    def check(self, n, quote):
        return locate(
            json.dumps(dict(support=[dict(source=n, quote=quote)], answer="A cat.")), self.group
        )

    def test_multiple_locations(self):
        text, locations = self.check(2, "Éva had a cat")
        self.assertEqual(text, "A cat.")
        self.assertEqual([r["start"] for r in locations[0]["matches"]], [58, 74])

    def test_answer_format(self):
        answer = "    indented\n"
        raw = json.dumps(dict(support=[dict(source=2, quote="Éva had a cat")], answer=answer))
        self.assertEqual(locate(raw, self.group)[0], answer)

    def test_missing(self):
        for n, q in [
            (1, "Éva had a cat"),
            (2, "Éva had a dog"),
            (2, "a cat"),
            (True, "Éva had a cat"),
        ]:
            with self.assertRaises(ValueError):
                self.check(n, q)

    def test_first(self):
        with ContentTree(":memory:", page_bytes=19) as tree:
            tree.append(
                "file",
                "notes",
                "The inspector saw a small window.\\n" + "gap " * 12000 + "No small window here.",
            )
            (ref,) = firsts(tree, tree.root, "A **small window**")
            self.assertEqual(tree.read(ref.key, ref.start, ref.end), b"small window")
            self.assertEqual(ref.start, 20)
