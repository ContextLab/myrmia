"""Offline regression checks for the delivery report."""

import unittest
from copy import deepcopy
from benchmarks import paired_recovery as report


class Recovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = report.record()

    def test_totals(self):
        results = list(report.summarize(self.data))
        self.assertEqual([r["calls"] for r in results], [13, 15, 9, 9])
        self.assertEqual([r["named"] for r in results], [0] * 4)
        self.assertEqual([r["positive"] for r in results], [0, 1, 0, 0])
        self.assertEqual([r["controls"] for r in results], [1, 1, 0, 0])
        self.assertEqual([r["replies"] for r in results], [0, 0, 3, 3])

    def test_swapped_attempts(self):
        d = deepcopy(self.data)
        r = d["rows"]
        r["MO1"], r["FO1"] = r["FO1"], r["MO1"]
        with self.assertRaises(AssertionError):
            report.verify(d)

    def test_recovery_needs_first_bytes(self):
        r = deepcopy(self.data["rows"]["MO2"])
        r["files"][0]["body"] = ""
        with self.assertRaises(AssertionError):
            report.verify_recovery(r, self.data["cases"][1])

    def test_same_basename_different_folders(self):
        r = deepcopy(self.data["rows"]["FO5"])
        case = self.data["cases"][3]
        r["files"] = [dict(path=path) for path in case["choice"]]
        r["code"] = "FO4"
        self.assertTrue(report.score(r, case)["paths"])
        r["files"][1]["path"] = r["files"][0]["path"]
        self.assertFalse(report.score(r, case)["full"])

    def test_early_send(self):
        row = deepcopy(self.data["rows"]["FC1"])
        send = next(e for e in row["trace"]["events"] if e["kind"] == "send")
        row["pause"]["events"].append(send)
        with self.assertRaises(AssertionError):
            report.verify_choice(row, self.data["cases"][0], self.data["freeze"]["handoff"]["time"])

    def test_no_pause_or_disagreement(self):
        r = deepcopy(self.data["rows"]["FO5"])
        case = self.data["cases"][4]
        self.assertTrue(report.score(r, case)["full"])
        r["code"] = "FC5"
        self.assertFalse(report.score(r, case)["full"])
        r["code"] = "FO5"
        r["grades"][1]["content"] = False
        self.assertFalse(report.score(r, case)["full"])

    def test_grades_bound_to_operator(self):
        d = deepcopy(self.data)
        a, b = d["rows"]["MO5"], d["rows"]["FO5"]
        a["grades"], b["grades"] = b["grades"], a["grades"]
        with self.assertRaises(AssertionError):
            report.verify(d)

    def test_receipt_cached_input(self):
        row = deepcopy(self.data["rows"]["FO5"])
        row["usage"]["calls"][0]["cached_input"] += 1
        with self.assertRaises(AssertionError):
            report.verify_calls(row)
