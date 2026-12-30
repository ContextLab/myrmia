"""Offline contract tests for the writing comparison. No model required."""

from itertools import permutations
from unittest import TestCase, main

from focus import compare, split


class ReadingTest(TestCase):
    def test_gate(self):
        for raw, why in [
            ("[]", "declined"),
            (None, "unavailable"),
            ('["x"," X "]', "duplicate"),
            ('["a"]', "malformed"),
            ('["a","b","c"]', "malformed"),
            ('["a",3]', "malformed"),
            ('["a", "  "]', "malformed"),
            ("bad", "malformed"),
            ('["a","\\ud800"]', "malformed"),
        ]:
            self.assertEqual(split(raw), (why, []))
            tags = []

            def run(tag, prompt, limit, *args):
                tags.append(tag)
                return raw if tag == "plan" else "response"

            r = compare("request", "source", "FGD", run)
            self.assertEqual(tags, ["plan", "D"])
            self.assertEqual(r["answers"], dict.fromkeys("DGF", "response"))

    def test_isolation(self):
        for order in permutations("DGF"):
            seen = {}

            def run(tag, prompt, limit, schema=None):
                seen[tag] = prompt
                if tag == "plan":
                    self.assertEqual(schema["type"], "array")
                    return '["where?","when?"]'
                self.assertIsNone(schema)
                return None if tag == "F1" else tag + "-report"

            goal = "☁ instructions"
            src = "資料 \r\n with data and JSON"
            trial = compare(goal, src, order, run)
            self.assertEqual(
                list(seen),
                ["plan", *(i for k in order for i in ([k] if k == "D" else [k + "1", k + "2", k]))],
            )
            self.assertNotIn(src, seen["plan"])
            self.assertTrue(all(goal in p for p in seen.values()))
            self.assertTrue(all(src in p for t, p in seen.items() if t != "plan"))
            self.assertEqual(seen["G1"], seen["G2"])
            self.assertIn("where?", seen["F1"])
            self.assertIn("when?", seen["F2"])
            self.assertNotIn("when?", seen["F"])
            for tag in seen:
                present = {k for k in ("G1", "G2", "F1", "F2") if k + "-report" in seen[tag]}
                self.assertEqual(present, {"G": {"G1", "G2"}, "F": {"F2"}}.get(tag, set()))
            self.assertEqual(trial["answers"], {k: k + "-report" for k in "FGD"})


if __name__ == "__main__":
    main()
