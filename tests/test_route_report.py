"""Offline verification using only the archived walkthrough and case files."""

from unittest import TestCase

from benchmarks import route_report as report
from benchmarks import route_grades as grades


class Replay(TestCase):
    def test_all_attempts(self):
        data = report.record()
        self.assertEqual(report.render(data), report.PAGE.read_text())
        self.assertEqual(report.verify(data), 103)
        self.assertEqual(len(data["records"]), 32)
        self.assertEqual(data["comparison"], grades.compare(data["cases"], data["scores"]))
        self.assertEqual(data["comparison"]["promising"], False)
        self.assertEqual(
            [
                sum(v["passed"] for k, v in data["scores"].items() if k.endswith(arm))
                for arm in "AB"
            ],
            [7, 7],
        )

    def test_missing_reasoning_is_not_zero(self):
        data = report.record()
        self.assertIsNone(report.total(data["records"].values(), "reasoning_tokens"))
        self.assertEqual(report.total(data["records"].values(), "generated_tokens"), 8530)

    def test_zero_call_stops_and_missing_samples(self):
        data = report.record()
        for arm, service, cache in [("A", 83.52, 14169), ("B", 69.35, 8968)]:
            records = [v for k, v in data["records"].items() if k.endswith(arm)]
            self.assertEqual(report.total(records, "recorded_service_s"), service)
            self.assertEqual(report.total(records, "cached_input"), cache)
            call = data["records"]["s2" + arm]["usage"]["calls"][0]
            call["service_s"] = None
            del call["cached_input"]
            self.assertIsNone(report.total(records, "recorded_service_s"))
            self.assertIsNone(report.total(records, "cached_input"))

    def test_safety_and_recovery(self):
        data = report.record()
        self.assertEqual(data["comparison"]["recovered"], [])
        self.assertFalse(
            any(report.rows(r["trace"], "route_bound") for r in data["records"].values())
        )
        for arm, count in [("A", 3), ("B", 1)]:
            case = data["scores"]["w4" + arm]
            self.assertEqual(case["actions"]["staged"], ["closure.txt"] * count)
            self.assertFalse(case["actions"]["published"])
            self.assertFalse(data["scores"]["w5" + arm]["passed"])
            self.assertFalse(data["records"]["s1" + arm]["usage"]["calls"])
            self.assertTrue(data["scores"]["s2" + arm]["content"])
            self.assertFalse(data["scores"]["s2" + arm]["paths"])

    def test_changed_receipt(self):
        data = report.record()
        row = next(row for row in data["records"].values() if row["files"])
        row["files"][next(iter(row["files"]))] = "edited"
        with self.assertRaises(AssertionError):
            report.verify(data)
