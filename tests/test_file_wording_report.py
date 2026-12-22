"""Recompute the frozen comparison without invoking a model or requiring Git."""

import unittest

from benchmarks import file_wording as study, file_wording_report


class Report(unittest.TestCase):
    def setUp(self):
        self.record = study.read(study.ROOT / "comparison.json")

    def test_arithmetic(self):
        study.verify(self.record)
        self.assertFalse(self.record["passed"])
        fresh = self.record["groups"]["fresh"]
        self.assertTrue(all(row["current"] == row["candidate"] for row in fresh["rows"]))
        self.assertTrue(all(v == q["outputs"] for q in fresh["cases"] for v in q["votes"]))
        self.assertEqual([r["extras"] for r in fresh["rows"] if r["extras"]], [["gallery-2.txt"]])
        self.assertEqual(sum(bool(r["expected"]) and not r["candidate"] for r in fresh["rows"]), 13)
        self.assertEqual(
            file_wording_report.diagnose(fresh["cases"]),
            dict(
                requested=13,
                literal_hits=13,
                literal_extras=8,
                literal_exact=19,
                selectable=13,
                distractors=65,
            ),
        )

    def test_changed_path(self):
        self.record["groups"]["public"]["rows"][0]["candidate"].append("extra.md")
        with self.assertRaises(AssertionError):
            study.verify(self.record)

    def test_promotion_rule(self):
        # Exercise each decision independently on a synthetic success.
        groups = self.record["groups"]
        positive = [r for r in groups["fresh"]["rows"] if r["expected"]]
        for r in positive[:3]:
            r["candidate"] = r["expected"]
        self.assertFalse(study.passed(groups))
        positive[3]["candidate"] = positive[3]["expected"]
        self.assertTrue(study.passed(groups))
        groups["previous"]["preserved"] = False
        self.assertFalse(study.passed(groups))
        groups["previous"]["preserved"] = True
        groups["fresh"]["cases"][0]["votes"][0] = ["not-an-answer.md"]
        self.assertFalse(study.passed(groups))
