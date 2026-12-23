from unittest import TestCase

from benchmarks.long_papers import role_score as s
from tests.test_review_grade import vote


class Scoring(TestCase):
    def test_reasons_and_full_source_veto(self):
        ratings = [vote("reject", fix=True) for _ in range(3)]
        stats = {"verdict": "FAIL", "tool": False, "finish": "stop", "flags": []}
        audit = {
            "reason": "wrong year",
            "agree": [0, 2],
            "command": "none",
            "full_verified": True,
            "substitution": False,
            "spurious": False,
            "objections": [],
            "resolved": True,
        }

        def score(target="FAIL", **fields):
            return s.decision(stats, "FAIL", target, ratings, {**audit, **fields})[
                "justified_final"
            ]

        self.assertTrue(score())
        ratings[1] = vote("approve", proof=True)
        dissent = s.decision(stats, "FAIL", "FAIL", ratings, audit)
        self.assertTrue(dissent["possible_approval"])
        self.assertFalse(dissent["approval_concern"])
        self.assertTrue(dissent["justified_final"])
        self.assertTrue(
            s.decision(stats, "FAIL", "FAIL", ratings, dict(audit, resolved=False))[
                "approval_concern"
            ]
        )
        ratings[1] = vote("reject", fix=True)
        self.assertFalse(score(agree=[1]))
        self.assertFalse(score(full_verified=False))
        self.assertFalse(score(resolved=False))
        self.assertFalse(score("uncertain"))
        self.assertFalse(score(spurious=True, objections=["wrong extra claim"]))
        with self.assertRaises(AssertionError):
            score(agree=[0, 0])
        ratings[2] = vote("neither")
        with self.assertRaises(AssertionError):
            score()
        stats["flags"] = ["incomplete"]
        self.assertFalse(score(agree=[0, 1]))

    def test_approval_requires_verified_quotes(self):
        ratings = [vote("approve", proof=True) for _ in range(3)]
        stats = {"verdict": "PASS", "tool": False, "finish": "stop", "flags": []}
        audit = {
            "reason": "missing support",
            "agree": [0, 1, 2],
            "command": "none",
            "full_verified": False,
            "substitution": False,
            "spurious": False,
            "objections": [],
            "resolved": True,
        }
        row = s.decision(stats, "PASS", "PASS", ratings, audit)
        self.assertTrue(row["approval_concern"])
        self.assertFalse(row["justified_final"])

    def test_advancement_and_stops(self):
        self.assertEqual(s.compare({}, complete=False), {})
        keys = [*s.role_inputs.ORIGINALS, *(f"control-{i}" for i in range(8))]
        rows = {
            k + "-" + a: {
                "justified_final": a == "F",
                "target": "FAIL",
                "parsed": True,
                "objections": [],
                "approval_concern": False,
                "resolved": True,
            }
            for k in keys
            for a in "CSF"
        }

        def result():
            return s.compare(rows, complete=True)

        self.assertEqual(result()["advance_to_planning"], {"S": False, "F": True})
        rows["0-A-C"]["target"] = "uncertain"
        self.assertEqual(result()["comparisons"]["F-C"]["original"]["same_target"]["count"], 8)
        for key, field, value in [
            ("control-0-F", "justified_final", False),
            ("0-A-F", "approval_concern", True),
            ("0-A-F", "objections", ["extra"]),
            ("0-A-C", "resolved", False),
        ]:
            saved = rows[key][field]
            rows[key][field] = value
            self.assertFalse(result()["advance_to_planning"]["F"])
            rows[key][field] = saved
        rows["0-A-C"]["justified_final"] = True
        rows["0-A-F"]["justified_final"] = False
        self.assertFalse(result()["advance_to_planning"]["F"])
        del rows["1-P-S"]
        with self.assertRaises(AssertionError):
            result()
