"""Check the public diagnostic without inference."""

import json
from unittest import TestCase
from unittest.mock import patch
from benchmarks import body_review_report as report
from benchmarks.single_effort import service


class Replay(TestCase):
    def test_render(self):
        with patch.object(service, "request", side_effect=AssertionError("offline")):
            records = report.guide()
        html = report.render(records)
        self.assertEqual(html, (report.ROOT / "walkthrough.html").read_text())
        self.assertNotIn("File boundaries", html)
        self.assertNotIn("Both effort settings had 4,096", html)
        self.assertIn("No tool access", html)
        self.assertEqual(len(records), 96)
        for key, row in records.items():
            plan, writer, check, live = row["steps"]
            self.assertEqual(
                [v["role"] for v in row["steps"]], ["draft", "solve", "verify", "verify"]
            )
            self.assertEqual(check["payload"]["max_tokens"], 1024)
            self.assertEqual(check["payload"]["reasoning_effort"], "none")
            self.assertEqual(live["payload"]["max_tokens"], 4096 if key[-1] in "BD" else 1024)
            self.assertEqual(live["payload"]["messages"], check["payload"]["messages"])
            self.assertEqual(live["samples"], check["samples"])
            self.assertEqual(len(live["samples"]), len(row["files"]))
            self.assertEqual(len(row["votes"]), 2 if row["status"] == "reject" else 0)
            self.assertEqual(records[row["mate"]]["mate"], key)
            if key[-1] in "CD":
                content = live["payload"]["messages"][0]["content"]
                encoded = content.split(report.study.LABEL)[1].split("\n", 1)[0]
                self.assertEqual(json.loads(encoded)["body"], writer["reply"])
            else:
                self.assertIn(writer["reply"], live["payload"]["messages"][0]["content"])
            self.assertNotIn(check["reply"], live["payload"]["messages"][0]["content"])

    def test_heading(self):
        case = dict(path="cursor.txt", good="## Paging through search results\nInstructions")

        def quoted(value):
            return report.copied_heading(case, "good", dict(reply="PASS " + json.dumps(value)))

        self.assertFalse(quoted(case["good"]))
        self.assertFalse(quoted("absent text"))
        self.assertTrue(quoted("## cursor.txt\n" + case["good"]))
        for text in (
            'pass "## cursor.txt"',
            "PASS\n“## cursor.txt”",
            'PASS "## cursor.txt\nActual text"',
        ):
            self.assertTrue(report.copied_heading(case, "good", dict(reply=text)))
        for text in ('FAIL "## cursor.txt"', 'PASS "## cursor.txt', 'PASS "## cursor.txtx"'):
            self.assertFalse(report.copied_heading(case, "good", dict(reply=text)))
        case["good"] = "## cursor.txt\nInstructions"
        self.assertFalse(quoted(case["good"]))
