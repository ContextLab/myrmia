"""Replay only the public record. No model service or private files."""

import unittest

from benchmarks.spending import independent_report as report


class ClosedTrial(unittest.TestCase):
    def setUp(self):
        self.data = report.record()
        self.calls = self.data["direct"]["calls"]

    def test_totals(self):
        self.assertEqual(
            report.verify(self.data),
            dict(
                calls=5,
                inputs=4637,
                outputs=81,
                reserved=7837,
                distinct_bytes=1036,
                direct="incorrect",
                client="unscored",
            ),
        )

    def test_missing_coverage(self):
        self.calls[0]["operation"][1]["value"]["start"] = 0
        with self.assertRaisesRegex(ValueError, "Wrong page"):
            report.verify(self.data)

    def test_missing_history(self):
        self.calls[-1]["proposal"]["payload"]["messages"].pop()
        with self.assertRaisesRegex(ValueError, "History lost"):
            report.verify(self.data)

    def test_rewritten_answer(self):
        self.calls[-1]["response"]["choices"][0]["message"]["content"] = "850 copies"
        with self.assertRaisesRegex(ValueError, "Caller result"):
            report.verify(self.data)

    def test_unstarted_caller(self):
        self.data["client"]["result"] = {"text": "unverified"}
        with self.assertRaisesRegex(ValueError, "startup stop"):
            report.verify(self.data)

    def test_receipt(self):
        self.calls[1]["receipt"]["remaining"] += 1
        with self.assertRaisesRegex(ValueError, "Receipt mismatch"):
            report.verify(self.data)

    def test_cache_disagreement(self):
        self.calls[1]["response"]["timings"]["cache_n"] = 1
        with self.assertRaisesRegex(ValueError, "Receipt mismatch"):
            report.verify(self.data)

    def test_guard_missing(self):
        self.data["direct"]["ledger"]["guard_receipts"].pop()
        with self.assertRaisesRegex(ValueError, "Ledger mismatch"):
            report.verify(self.data)

    def test_metadata(self):
        self.calls[1]["rendered"] += " "
        with self.assertRaisesRegex(ValueError, "Public trace changed"):
            report.verify(self.data)
