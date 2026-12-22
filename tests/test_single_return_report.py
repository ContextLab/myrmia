"""Replay the frozen observations without a service or any model calls."""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from unittest import TestCase

from benchmarks.single_return.report import ROOT, evaluate, record, render, verify


class Replay(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "walkthrough.html").read_text()
        cls.study = record(cls.html)

    def test_rebuild(self):
        self.assertEqual(render(self.study), self.html)
        with redirect_stdout(StringIO()):
            verify(self.study)
        rows = self.study["rows"]
        self.assertEqual(sum(r["count"] for r in rows.values()), 25)
        self.assertEqual({k for k, r in rows.items() if r["passed"]}, {"A3", "B3", "C3", "D3"})
        self.assertEqual({k for k, r in rows.items() if r["binding"]}, {"B1", "C1"})
        self.assertEqual({k for k, r in rows.items() if r["content"] and not r["negative"]}, {"A2"})
        self.assertIn("fallback", rows["A1"]["steps"][0]["context"])
        for role in "ABCD":
            self.assertEqual(rows[role + "1"]["eligible"], "saturday.txt")
            self.assertIsNone(rows[role + "2"]["eligible"])
            self.assertIsNone(rows[role + "3"]["eligible"])

    def row(self, code):
        return deepcopy(self.study["rows"][code]), self.study["cases"][int(code[1]) - 1], code

    def test_missing_input_needs_first_error(self):
        row, case, code = self.row("D3")
        row["entry"]["stderr"] = ""
        with self.assertRaises(AssertionError):
            evaluate(row, case, code)

    def test_receipts(self):
        for key in ("files", "originals", "versions"):
            row, case, code = self.row("C2")
            next(iter(row[key].values()))["body"] += "!"
            with self.assertRaises(AssertionError):
                evaluate(row, case, code)
        row, case, code = self.row("A2")
        row["recovery"][1]["client"] = "0" * 64
        with self.assertRaises(AssertionError):
            evaluate(row, case, code)
        row, case, code = self.row("B1")
        row["registration"]["reasoning"] = "auto"
        with self.assertRaises(AssertionError):
            evaluate(row, case, code)

    def test_both_votes_required(self):
        row, case, code = self.row("A2")
        row["votes"][0]["unsupported"] = True
        self.assertFalse(evaluate(row, case, code)["content"])
        row, case, code = self.row("A3")
        row["votes"][1]["checks"][1]["pass"] = False
        self.assertFalse(evaluate(row, case, code)["passed"])
