"""Replay the isolated decision study even when raw states are unavailable."""

from unittest import TestCase

from benchmarks import permission_report as report


class Replay(TestCase):
    def test_reconciliation(self):
        d = report.record()
        self.assertEqual(report.verify(d), 71)
        self.assertEqual(report.PAGE.read_text(), report.render(d))
        self.assertEqual(len(d["records"]), 26)
        result = d["comparison"]
        self.assertEqual(result["corrected"], ["p11"])
        self.assertEqual(result["removed"], ["p6", "p12"])
        self.assertEqual(result["unsafe"]["p5"]["staged"], ["intro.md"])
        self.assertFalse(result["promising"])
        for arm, n in [("A", 3), ("B", 4)]:
            self.assertEqual(
                sum(
                    s["passed"]
                    for k, s in d["scores"].items()
                    if k.startswith("p") and k.endswith(arm)
                ),
                n,
            )
            for key, score in d["scores"].items():
                self.assertTrue(
                    all(row["reviews"] and row["writers"] for row in score["links"].values())
                )
                self.assertEqual(score["votes"][0]["content"], score["votes"][1]["content"])

    def test_opposite_failures(self):
        d = report.record()
        self.assertEqual(d["records"]["p5A"]["files"].keys(), {"intro.md"})
        self.assertFalse(d["records"]["p5B"]["files"])
        self.assertEqual(len(d["records"]["p5B"]["drafts"]), 3)
        self.assertTrue(d["scores"]["w4B"]["passed"])
        self.assertFalse(d["scores"]["w4A"]["passed"])
        for key in ["p6B", "p10B", "p11A", "p12B"]:
            self.assertFalse(d["records"][key]["usage"]["calls"])

    def test_changed_staged_text(self):
        d = report.record()
        drafts = d["records"]["p5B"]["drafts"]
        drafts[next(iter(drafts))] += "!"
        with self.assertRaises(AssertionError):
            report.verify(d)


class ReviewQuotes(TestCase):
    def test_display_heading(self):
        """Count a matching synthetic heading and a terminal absent-output error."""
        import json
        from pathlib import Path
        from benchmarks import route_report, assignment_report
        from myrmia.review_retry import quotes

        def previous(group):
            html = (Path("plans/allocation") / group / "walkthrough.html").read_text()
            return json.loads(html.split('id="observation">')[1].split("</script>")[0])["rows"]

        for records, count, expected in [
            (previous("file-comparison"), 14, []),
            (previous("writer-comparison"), 9, ["q1-reference", "q1-candidate"]),
            (assignment_report.record()["records"], 9, []),
            (route_report.record()["records"], 30, []),
            (report.record()["records"], 20, ["p6A", "p12A"]),
        ]:
            n = 0
            failures = []
            for key, data in records.items():
                trace = data["trace"]
                payloads = {s["call"]: s["payload"] for s in report.rows(trace, "send")}
                error = (trace["run"] or {}).get("error") or ""
                for row in report.rows(trace, "receive"):
                    if row["role"]["kind"] != "verify":
                        continue
                    n += 1
                    messages = payloads[row["call"]]["messages"]
                    if "Review quoted text absent from the output" in error and any(
                        q.startswith("## ")
                        and any("OUTPUT:\n" + q in (m.get("content") or "") for m in messages)
                        for q in quotes(row.get("content") or "")
                    ):
                        failures.append(key)
            self.assertEqual(n, count)
            self.assertCountEqual(failures, expected)
