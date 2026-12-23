"""Public reconciliation of the incomplete reviewer series."""

from unittest import TestCase

from benchmarks.long_papers import role_results as rr


class Results(TestCase):
    def test_finished_has_no_interrupted_receipt(self):
        self.assertIsNone(rr.review_grade.stopped_usage(rr.PRIVATE, {"captures": {}}))

    def test_interrupted_series(self):
        report = rr.load(rr.PUBLIC / "results.json")
        proof = rr.load(rr.PUBLIC / "proof.json")
        self.assertFalse(report["complete"])
        self.assertNotIn("comparisons", report)
        self.assertNotIn("advance_to_planning", report)
        self.assertEqual(len(report["rows"]), report["closed"])
        self.assertEqual(set(report["order"]), set(report["rows"]))
        self.assertFalse(set(report["rows"]).intersection(report["unstarted"]))
        self.assertEqual(report["planned"], report["closed"] + 1 + len(report["unstarted"]))
        self.assertIn("stop.json", proof)
        self.assertNotIn("finished.json", proof)
        excluded = report["interrupted"]["case"]
        self.assertIn(excluded + "/capture.json", proof)
        self.assertNotIn(excluded, report["rows"])
        self.assertNotIn(excluded, report["unstarted"])
        totals = report["closed_totals"]
        for field in (
            "input",
            "generated",
            "parsed",
            "justified_final",
            "substitution",
            "approval_concern",
        ):
            self.assertEqual(totals[field], sum(row[field] for row in report["rows"].values()))
        self.assertEqual(totals["justified_final"], 0)
        self.assertEqual(totals["parsed"], 5)
        self.assertEqual(sum(totals["verdicts"].values()), report["closed"])
        self.assertEqual(sum(totals["commands"].values()), report["closed"])
        preflight = rr.load(rr.PUBLIC / "preparation.json")
        for key, row in report["rows"].items():
            name, arm = key.rsplit("-", 1)
            self.assertEqual(row["target"], preflight["cases"][name]["targets"][arm])
            self.assertIn(key + "/capture.json", proof)
            self.assertEqual(len(row["votes"]), 3)
            self.assertFalse(row["flags"])
        self.assertEqual(report["interrupted"]["before"]["connected"], 0)
        self.assertEqual(report["interrupted"]["after"]["connected"], 2)
