"""Offline controls on independent truth, not evidence of reader acceptance."""

from dataclasses import replace
import unittest
from baseline import fixtures, Observed, defects, observation


class Contracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.all = fixtures()
        cls.cases = {case["name"]: case for case in cls.all}

    def test_unique_complete_contracts(self):
        self.assertEqual(len(self.cases), len(self.all))
        for case in self.all:
            with self.subTest(case=case["name"]):
                self.assertTrue(case["goal"].strip() and case["proposal"].strip())
                self.assertTrue(all(s.strip() for s in case["documents"]))
                self.assertTrue(case["selected"])
                for key in ("selected", "necessary"):
                    ids = case[key]
                    self.assertTrue(
                        all(type(i) is int and 1 <= i <= len(case["documents"]) for i in ids)
                    )
                    self.assertEqual(len(ids), len(set(ids)))
                self.assertEqual(case["answer"] is None, not case["necessary"])

    def test_counterfactual(self):
        a, b, stale = [self.cases[key] for key in ("night", "sky", "stale")]
        self.assertEqual(a["goal"], b["goal"])
        self.assertEqual(
            [
                i
                for i, (x, y) in enumerate(zip(a["documents"], b["documents"], strict=True), 1)
                if x != y
            ],
            [6],
        )
        self.assertEqual((a["answer"], a["necessary"]), ("540 seconds", [1, 6, 3]))
        self.assertEqual((b["answer"], b["necessary"]), ("420 seconds", [1, 6, 9]))
        self.assertEqual(stale["documents"], b["documents"])
        self.assertEqual(stale["proposal"], a["proposal"])
        self.assertEqual(stale["selected"], a["selected"])
        self.assertIsNone(stale["answer"])
        for key in ("late_veto", "late_rival", "distinct_mission"):
            case = self.cases[key]
            self.assertEqual(case["minimum_depth"], 3)
            self.assertEqual(case["documents"][:-1], a["documents"][:-1])
            self.assertNotEqual(case["documents"][-1], a["documents"][-1])

    def test_approval_requires_consistent_bytes(self):
        case = self.cases["night"]
        text = "540 seconds\n\nSources\n- 1. 0.txt · bytes [0, 49)\n- 6. 5.txt · bytes [0, 72)\n- 3. 2.txt · bytes [0, 43)"
        good = Observed("complete", text, "540 seconds", (1, 6, 3), text.encode(), 4)
        self.assertEqual(defects(case, good), [])
        negative = self.cases["late_veto"]
        wrong = observation(negative, good)
        self.assertEqual(wrong["claim"], "540 seconds")
        self.assertEqual(wrong["citations"], (1, 6, 3))
        self.assertEqual(wrong["display_sha256"], wrong["download_sha256"])
        self.assertIn("not withheld", wrong["defects"])
        for bad in (
            replace(good, download=b"bad"),
            replace(good, citations=(1, 6, 9)),
            replace(good, claim="500 seconds"),
        ):
            with self.assertRaises(ValueError):
                observation(negative, bad)
        for change in [
            dict(status="unresolved"),
            dict(status="paused"),
            dict(claim="nine minutes"),
            dict(rendered=text + " "),
            dict(download=text.encode() + b" "),
            dict(citations=(1, 6)),
            dict(citations=(1, 6, 3, 3)),
            dict(citations=(1, 6, 9)),
            dict(citations=(True, 6, 3)),
            dict(citations=(6, 1, 3)),
            dict(depth=2),
        ]:
            with self.subTest(change=change):
                self.assertTrue(defects(case, replace(good, **change)))

    def test_no_false_success_from_withholding(self):
        case = self.cases["late_veto"]
        good = Observed("unresolved", None, None, (), None, 4)
        self.assertEqual(defects(case, good), [])
        for change in [
            dict(status="paused"),
            dict(status="complete"),
            dict(download=b""),
            dict(rendered=""),
            dict(claim="540 seconds"),
            dict(citations=(1, 3)),
            dict(depth=2),
        ]:
            self.assertTrue(defects(case, replace(good, **change)))
        self.assertTrue(defects(self.cases["night"], good))

    def test_quoted_policy(self):
        for name in (
            "no_copy",
            "no_copy_exact",
            "title_only",
            "wrong_quote",
            "requested_quote",
            "conflicting",
        ):
            a, b = self.cases[name], self.cases[name + "_prefix"]
            self.assertNotEqual(a["goal"], b["goal"])
            for key in ("documents", "proposal", "answer"):
                self.assertEqual(a[key], b[key])
        self.assertEqual(self.cases["no_copy"]["answer"], "11 minutes")
        self.assertEqual(self.cases["title_only"]["answer"], "eleven minutes")
        self.assertIsNone(self.cases["conflicting"]["answer"])
