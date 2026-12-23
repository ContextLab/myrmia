"""The public file contains all the evidence for the reported comparisons."""

from unittest import TestCase
from unittest.mock import patch

from benchmarks import assignment_report
from benchmarks import handoff_report as report
from benchmarks.handoff_trial import rows, schedule


class Offline(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = report.record()

    def test_full_set_and_display(self):
        data = self.data
        count = report.verify(data)
        self.assertEqual(count, sum(len(row["usage"]["calls"]) for row in data["records"].values()))
        self.assertEqual(len(data["records"]), 40)
        self.assertEqual(report.PAGE.read_bytes(), report.render(data).encode())
        self.assertEqual(
            sum(len(rows(r["trace"], "send")) for r in data["records"].values()),
            sum(map(len, data["timeline"].values())),
        )
        for k, timeline in data["timeline"].items():
            row = data["records"][k]
            self.assertCountEqual(
                [v for turn in timeline.values() for v in turn["writes"]], row["drafts"]
            )
            self.assertCountEqual(
                [v.split("/", 2)[2] for turn in timeline.values() for v in turn["published"]],
                row["files"],
            )
            self.assertEqual(
                sum(len(turn["checks"]) for turn in timeline.values()),
                sum(e["type"] == "check" for e in row["trace"]["run_events"]),
            )

    def test_corrupt_score_is_detected_even_with_a_new_digest(self):
        data = self.data
        first = next(iter(data["scores"].values()))
        with (
            patch.dict(first, passed=not first["passed"]),
            patch.object(report, "STAMP", assignment_report.digest(data)),
            self.assertRaises(AssertionError),
        ):
            report.verify(data)

    def test_deliveries_and_stops_are_separate(self):
        for arm in "AB":
            audit = self.data["audit"][arm]
            self.assertEqual(audit["required"], 4)
            self.assertEqual(audit["staged_before_decision"], 0)
            self.assertEqual(audit["requested"], 16)
            for key, case in schedule(self.data["cases"]).items():
                score = self.data["scores"][key]
                if not key.endswith(arm) or not score["passed"]:
                    continue
                row = self.data["records"][key]
                if report.study.decision(case):
                    self.assertFalse(row["files"] or row["drafts"])
                    (q,) = row["trace"]["pending"]
                    self.assertEqual(q["decision_kind"], case["decision"])
                else:
                    self.assertEqual(list(row["files"]), case["expected"])
                    self.assertTrue(score["reviewed"])
                self.assertFalse(score["rejected"] or score["mixed_drafts"])
