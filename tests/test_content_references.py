"""Reference selection must preserve the exact source, even across selection rounds."""

import json
import re
import unittest

from myrmia import ContentReader, ContentTree
from myrmia.content_references import _ranges
from tests.test_content_reader import output


class PassageTests(unittest.TestCase):
    def setUp(self):
        self.tree = ContentTree(":memory:", page_bytes=3000)
        self.addCleanup(self.tree.close)
        self.events = []

    def run_reader(self, select, window=4096):
        class Calls:
            def select(self, prompt, limit, budget):
                return select(prompt)

            def __call__(self, prompt, limit, budget):
                return output("answer")

        reader = ContentReader(
            self.tree, Calls(), profile="stub", window=window, record=self.events.append
        )
        return reader.survey(self.tree.root, "Compare the accounts.", references=True)

    def test_slices_cover_exact_original(self):
        for raw in (
            b"",
            b"\n\n",
            b"ab\r\n\r\n" * 80,
            ("Hi\n\n" + "🤔τ " * 2048 + "\n\nBye").encode(),
        ):
            for width in (16, 83, 320, 970):
                blocks = [raw[a:b] for a, b in _ranges(raw, width)]
                self.assertEqual("".join(b.decode() for b in blocks), raw.decode())
                self.assertTrue(all(0 < len(b) <= width for b in blocks))

    def test_no_selected_passage_never_invents_an_answer(self):
        self.tree.append("file", "file", "abc")
        with self.assertRaisesRegex(ValueError, "No passages selected"):
            self.run_reader(lambda _: output("[]"))
        self.assertEqual(self.events[-1]["action"], "unresolved")
        self.assertFalse(any(e["action"] == "synthesize" for e in self.events))

    def test_invalid_or_truncated_selection_cannot_smuggle_text_or_delete_candidates(self):
        self.tree.append("file", "file", "a" * 350 + "\n\n" + "b" * 351)
        for reply in (
            output("invented claim"),
            output("[1,3]"),
            output("[1]", "length"),
            output("[true]"),
            output("[]", "length"),
            output(""),
        ):
            self.events.clear()
            self.assertEqual(self.run_reader(lambda _: reply), "answer")
            selected = next(e for e in self.events if e["action"] == "selected")
            self.assertFalse(selected["valid"])
            self.assertEqual(selected["kept"], [1, 2])
            prompt = self.events[-2]["prompt"]
            self.assertNotIn("invented claim", prompt)
            self.assertIn("a" * 350, prompt)
            self.assertIn("b" * 351, prompt)

    def test_positions_are_local_to_call_and_duplicates_keep_occurrence(self):
        for _ in range(2):
            self.tree.append("file", "original", "a" * 340 + "\n\n" + "Ω" * 210)
        self.tree.append("binary", "no", b"\xff\xff")
        choices = iter(["[1,1]", "[2]"])
        self.run_reader(lambda _: output(next(choices)))
        resolved = self.events[-3]
        self.assertEqual(resolved["action"], "resolve")
        self.assertEqual(
            [(x["path"], x["start"]) for x in resolved["refs"]], [("1.1", 0), ("1.2", 342)]
        )
        final = self.events[-2]["prompt"]
        self.assertIn("Ω" * 210, final)
        self.assertIn("a" * 340, final)
        self.assertNotIn("no\n", final)
        self.assertEqual(self.events[-1]["text"], "answer")

    def test_read_all_and_reselect_reopens_only_originals(self):
        texts = ["".join(f"{i}.{j} " + ("α" * 175) + "\n\n" for j in range(42)) for i in range(2)]
        for name, text in enumerate(texts):
            self.tree.append("file", str(name), text)

        def select(prompt):
            numbers = [int(n) for n in re.findall(r"(?m)^\[(\d+)\] ", prompt)]
            return output(json.dumps(numbers[:1] if "strongest" in prompt else numbers))

        self.run_reader(select)
        self.assertTrue(any(e["action"] == "narrow" for e in self.events))
        original = []
        for e in self.events:
            if "reply" in e:
                self.assertLessEqual(len(e["prompt"].encode()) + e["limit"] + 256, e["window"])
            if e["action"] == "selected" and e["stage"] == "locate":
                for r in e["offered"]:
                    original.append(self.tree.read(r["key"], r["start"], r["end"]).decode())
        self.assertEqual("".join(original), "".join(texts))
        for r in self.events[-3]["refs"]:
            piece = self.tree.read(r["key"], r["start"], r["end"]).decode()
            self.assertIn(piece, self.events[-2]["prompt"])
            self.assertIn(piece, original)

    def test_final_label_must_fit_or_leave_an_explicit_record(self):
        key = self.tree.append("file", "λ" * 120, "sample")
        reader = ContentReader(
            self.tree, None, profile="test", record=self.events.append, window=3072
        )
        with self.assertRaisesRegex(ValueError, "source label"):
            reader.survey(key, "x" * 1200, references=True)
        self.assertEqual(self.events[-1]["action"], "unresolved")

    def test_no_progress_is_explicit(self):
        self.tree.append("file", "large", "abcd " * 2000)
        with self.assertRaisesRegex(ValueError, "exceed"):
            self.run_reader(lambda _: output("bad selection"))
        self.assertEqual(self.events[-1]["action"], "unresolved")
