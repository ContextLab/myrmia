"""Check every live first-call receipt and the distinction from scripted setup."""

import unittest
from benchmarks.verifier_report import record, verify


class RecordedReview(unittest.TestCase):
    def test_outcomes(self):
        data = record()
        summary = verify(data)
        self.assertEqual(summary["advance"], None)
        self.assertEqual(set(data["notes"]), set(data["records"]))
        for arm, expected in zip("ABC", [(4, 0, 3), (11, 4, 9), (12, 5, 9)], strict=True):
            row = summary["counts"][arm]
            self.assertEqual((row["positive"], row["harmful"], row["actionable"]), expected)
        for key, t in data["freeze"]["fixtures"].items():
            steps = t["steps"]
            self.assertEqual(steps[2]["receipt"]["choices"][0]["message"]["content"], "NEEDS_TEST")
            self.assertEqual(steps[2]["payload"], data["freeze"]["calls"][key + "-A"])

    def test_replay_rejects_drift(self):
        for what in ("request", "raw", "votes", "selection"):
            with self.subTest(what=what), self.assertRaises(ValueError):
                data = record()
                if what == "votes":
                    data["votes"][0]["item22"] = True
                elif what == "selection":
                    data["freeze"]["fixtures"]["01-correct"]["selection"] = []
                else:
                    data["records"]["01-correct-B"][what] += " "
                verify(data)
