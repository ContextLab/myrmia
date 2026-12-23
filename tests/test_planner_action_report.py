"""Check the 22 captured planner calls, not a fresh inference."""

from copy import deepcopy
from unittest import TestCase
from benchmarks.planner_action import report


class PublishedActions(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = report.record()

    def test_evidence(self):
        grade = report.verify(self.data)
        self.assertTrue(grade["control"])
        self.assertFalse(grade["eligible"])
        self.assertEqual(grade["passed"], dict(P=False, S=False))
        results = grade["results"]
        self.assertEqual({k for k, x in results.items() if not x["match"]}, {"c1P", "c3P"})
        self.assertEqual(
            {k for k, x in results.items() if x.get("plans") == [False, False]},
            {"c2P", "c3P", "c4S"},
        )
        self.assertEqual(sum(x.get("proposals") == [True, True] for x in results.values()), 8)
        for k in ("c1P", "c3P"):
            item = results[k]
            self.assertEqual(item["action"]["plan"]["new_files"], item["raw_proposals"])
            self.assertFalse(item["accepted"])
        for arm, n in (("P", 904), ("S", 806)):
            costs = report.previous.costs(self.data, arm)
            self.assertEqual((costs["calls"], costs["inputs"], costs["generated"]), (11, 4071, n))

    def test_changed_grade_or_response(self):
        for field in ("grade", "response", "request", "vote"):
            with self.subTest(field=field):
                data = deepcopy(self.data)
                if field == "grade":
                    data["grade"]["eligible"] = True
                elif field == "response":
                    data["record"]["replies"]["c4S"]["reply"] += "!"
                elif field == "request":
                    data["record"]["freeze"]["calls"]["c3S"].pop("response_format")
                else:
                    data["votes"]["plans"][0]["p08"]["ok"] = True
                with self.assertRaises(AssertionError):
                    report.verify(data)
