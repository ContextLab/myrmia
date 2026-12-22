"""The public trace is self-contained and never opens a connection."""

from unittest import TestCase

from benchmarks.spending import guide_report as report


class Publication(TestCase):
    def setUp(self):
        self.data = report.record()
        self.freeze = report.load(report.ROOT / "freeze.json")

    def test_complete_record(self):
        self.assertEqual(
            report.verify(self.data, self.freeze),
            dict(
                calls=92,
                leases=68,
                generated=0,
                metadata=800,
                inputs=94806,
                reserved=153778,
                refused=4,
                returned=8,
            ),
        )

    def test_templates_and_timings_are_pinned(self):
        row = self.data["paths"]["v1-client-compact"]["calls"][4]
        self.assertEqual(row["allotted_s"], 0.25)
        row["allotted_s"] = 10
        with self.assertRaisesRegex(ValueError, "Observation changed"):
            report.verify(self.data, self.freeze)
        self.data["templates"][row["template"]][0] += "new"
        with self.assertRaisesRegex(ValueError, "Rendered text"):
            report.verify(self.data, self.freeze)

    def test_input_and_reply_are_pinned(self):
        row = self.data["paths"]["v0-negative-spaced"]["calls"][-1]
        self.data["messages"][row["messages"][0]]["content"] += "new"
        with self.assertRaisesRegex(ValueError, "Changed exchange"):
            report.verify(self.data, self.freeze)
