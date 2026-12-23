"""Replay fixed observations. No live service, modifications or grade regeneration."""

import json
import unittest
from copy import deepcopy

from benchmarks.field_return.report import PAGE, STUDY, record, render, rows, verify_study


class FieldReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = PAGE.read_text()
        cls.study = record(cls.html)
        cls.records = cls.study["rows"]

    def test_receipts_and_first_results(self):
        verify_study(self.study)
        self.assertEqual(render(self.study), self.html)
        self.assertEqual(
            {k for k, v in self.records.items() if v["passed"]},
            {"A1", "A4", "B1", "B4", "A6", "B6"},
        )
        for k, row in self.records.items():
            self.assertEqual([v["pass"] for v in row["votes"]], [row["passed"]] * 2)
            self.assertEqual(bool(row["files"]), k[1] in "14")
            self.assertEqual(bool(row["steps"]), k[1] in "145")
            self.assertFalse(rows(row["trace"]["events"], "preview"))
        self.assertEqual(
            [
                sum(v["usage"][field] for v in self.records.values())
                for field in ("input_tokens", "generated_tokens", "estimated_usd")
            ],
            [26218, 2612, 0],
        )
        self.assertAlmostEqual(
            sum(v["usage"]["recorded_service_s"] or 0 for v in self.records.values()),
            64.55062,
            places=4,
        )

    def test_grades_and_keys_are_external(self):
        keys = json.loads((STUDY / "cases.json").read_text())
        for row in self.records.values():
            for send in rows(row["trace"]["events"], "send"):
                payload = json.dumps(send["payload"], ensure_ascii=False)
                for key in keys:
                    self.assertNotIn(key["answer"], payload)
                for vote in row["votes"]:
                    self.assertNotIn(vote["reason"], payload)
                self.assertEqual(send["payload"]["reasoning_effort"], "none")

    def test_source_passages_and_outcomes(self):
        source = self.study["cases"][2]["inputs"]["orchard-log.txt"].encode()
        self.assertEqual(len(source), 88901)
        self.assertEqual(source.index(b"Booking RB-482"), 88540)
        self.assertEqual(source.index(b"Dispatch note for RB-482"), 88810)
        for k, first in [("A5", 5), ("B5", 3)]:
            row = self.records[k]
            for i, step in enumerate(row["steps"], 1):
                ranges = [source[a:b] for _, a, b, _, _ in step["ranges"]]
                self.assertTrue(any(b"pears" in text for text in ranges))
                self.assertFalse(any(b"Reed Brook" in text for text in ranges))
                for term in (b"14 crates", b"east gate"):
                    self.assertEqual(any(term in text for text in ranges), i >= first)
            self.assertFalse(row["files"])
        self.assertTrue(rows(self.records["A5"]["trace"]["events"], "question"))
        self.assertIn("NO VERDICT", " ".join(self.records["B5"]["steps"][-1]["changes"]["Records"]))
        self.assertIn("14 crates of pears", next(iter(self.records["B5"]["drafts"].values())))

    def test_record_order(self):
        steps = self.records["A5"]["steps"]
        for step, markers in [
            (steps[0], ["proposal", "Discarded", "Assigned", "Linked", "Dispatched"]),
            (
                steps[-1],
                [
                    "Saved a question",
                    "charge",
                    "Failed attempt",
                    "Released",
                    "blocking",
                    "Run status",
                ],
            ),
        ]:
            records = step["changes"]["Records"]
            for line, marker in zip(records, markers, strict=True):
                self.assertIn(marker, line)

    def test_reject_changed_evidence(self):
        def change(data, field):
            a = data["rows"]["A4"]
            t = a["trace"]
            if field == "source":
                data["cases"][3]["inputs"]["spring-schedule.txt"] += "!"
            if field == "message":
                rows(t["events"], "send")[0]["payload"]["messages"][0]["content"] += "!"
            if field == "charge":
                t["balance"]["charged"] = 1
            if field == "call":
                t["events"].remove(next(x for x in t["events"] if x["kind"] == "send"))
            if field == "effect":
                a["steps"][1]["changes"]["Artifacts"].clear()
            if field == "grade":
                a["votes"][0]["pass"] = False
            if field == "path":
                a["files"]["wrong.txt"] = a["files"].pop(next(iter(a["files"])))
            if field == "recovery":
                a["recovery"]["390"]["downloads"].clear()
            if field == "root":
                t["result_manifest"]["publication"]["task"] = "unrelated"
            if field == "manifest":
                t["result_manifest"]["items"][0]["path"] = "wrong"
            if field == "trace":
                a["recovery"]["390"]["trace_downloads"]["initial"] = "0" * 64
            if field == "privacy":
                a["comment"] = "/Users/example/location"
            if field == "draft":
                data["rows"]["B5"]["drafts"].clear()

        for field in [
            "source",
            "message",
            "charge",
            "call",
            "effect",
            "grade",
            "path",
            "recovery",
            "root",
            "manifest",
            "trace",
            "privacy",
            "draft",
        ]:
            with self.subTest(field=field):
                data = deepcopy(self.study)
                change(data, field)
                with self.assertRaises((AssertionError, ValueError, RuntimeError)):
                    verify_study(data)
