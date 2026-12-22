"""Check the published comparison and keep the failed gate closed."""

import json
from pathlib import Path
import unittest

from benchmarks import directions as study


class Directions(unittest.TestCase):
    def test_first_comparison(self):
        root = Path(__file__).resolve().parents[1] / "plans/allocation/directions-results"
        digest = study.trial.digest
        raw = (root / "freeze.json").read_bytes()
        first = json.loads(raw)
        saved = json.loads((root / "results.json").read_bytes())
        self.assertEqual(digest(raw), saved["freeze"])
        self.assertEqual(first["original"], study.BASE)
        self.assertEqual(first["baseline"], study.FROZEN)
        self.assertEqual(first["candidate"], "714ccd8d93784511f1fc79fcd2f089fba4a37701")
        self.assertEqual(first["fresh"], study.FRESH)
        self.assertEqual(digest((root / "cases.json").read_bytes()), study.FRESH)
        fresh = saved["groups"]["fresh"]["rows"]
        self.assertEqual(len(fresh), 24)
        self.assertEqual(
            [r["expected"] for r in fresh],
            [q["outputs"] for q in json.loads((root / "cases.json").read_bytes())],
        )
        self.assertEqual([r["current"] for r in fresh], [r["candidate"] for r in fresh])
        self.assertEqual(sum(r["candidate"] == r["expected"] for r in fresh), 14)
        self.assertFalse(saved["passed"])
        self.assertFalse(study.passed(saved["groups"]))

    def test_scoring(self):
        rows = [dict(outputs=["a", "b"])] * 4
        result = study.summarize(
            rows, [(["a"], 1)] * 4, [([], 2), (["b", "a"], 2), (["a", "c"], 2), (["a", "b"], 2)]
        )
        self.assertFalse(result["preserved"])
        self.assertEqual(result["methods"]["candidate"]["extras"], 1)
        self.assertEqual(result["methods"]["candidate"]["missing"], 3)
        self.assertEqual(result["methods"]["candidate"]["outcomes"]["order"], 1)
        self.assertEqual(result["paired"]["wins"], 1)
        self.assertEqual(result["rows"][0]["lost"], ["a"])
        self.assertFalse(study.passed({}))

    def test_decision(self):
        groups = {
            name: dict(
                preserved=True,
                empty_ok=True,
                methods=dict(current=dict(exact=15), candidate=dict(exact=n, extras=0)),
            )
            for name, n in dict(development=26, replays=2, controls=10, fresh=16).items()
        }
        self.assertTrue(study.passed(groups))
        fresh = groups["fresh"]
        fresh["methods"]["current"]["exact"] = 16
        self.assertFalse(study.passed(groups))
        for method in fresh["methods"].values():
            method["exact"] = 24
        self.assertTrue(study.passed(groups))
        fresh["preserved"] = False
        self.assertFalse(study.passed(groups))
        fresh["preserved"] = True
        groups["development"]["methods"]["candidate"]["extras"] = 1
        self.assertFalse(study.passed(groups))
