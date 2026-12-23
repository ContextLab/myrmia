"""Replay the development batch without connecting to Ollama."""

from unittest import TestCase

from benchmarks import assignment_report as report


class Evidence(TestCase):
    def test_legacy_templates_require_literal_replies(self):
        import json

        from benchmarks.single_return import report as single

        trace = {"events": [{"kind": "receive", "data": {"withheld": "inline_reasoning"}}]}
        with self.assertRaisesRegex(ValueError, "current board"):
            report.render({"records": {"case": {"trace": trace}}})
        row = {"trace": trace, "trace_text": json.dumps(trace)}
        with self.assertRaisesRegex(ValueError, "current board"):
            single.render({"rows": {"case": row}})
        row["trace"] = {"events": []}
        with self.assertRaisesRegex(ValueError, "download differs"):
            single.render({"rows": {"case": row}})

    def test_results(self):
        data = report.record()
        self.assertEqual(report.verify(data), 27)
        self.assertEqual(report.render(data), report.PAGE.read_text())
        self.assertEqual(
            [k for k, s in data["scores"].items() if s["passed"]],
            ["filename", "members", "theater", "cafe"],
        )
        self.assertEqual(sum(s["content"] for s in data["scores"].values()), 6)
        self.assertEqual(sum(s["reviewed"] for s in data["scores"].values()), 6)
        for d in data["records"].values():
            t = d["trace"]
            for send in report.rows(t, "send"):
                self.assertTrue(
                    any(
                        m["role"] == "user" and t["request"]["goal"] in (m.get("content") or "")
                        for m in send["payload"]["messages"]
                    )
                )
        data["records"]["garden"]["files"].clear()
        with self.assertRaises(AssertionError):
            report.verify(data)

    def test_billing_and_manifest(self):
        data = report.record()
        case = next(c for c in data["cases"] if c["id"] == "members")
        row = data["records"][case["id"]]
        attempt = row["trace"]["attempts"][0]
        attempt["actual_cost"] = None
        with self.assertRaises(AssertionError):
            report.verify_case(case, row)
        attempt["actual_cost"] = 0
        row["files"].clear()
        row["digests"].clear()
        with self.assertRaises(AssertionError):
            report.verify_case(case, row)
