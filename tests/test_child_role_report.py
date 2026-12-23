"""Regenerate the diagnostic from the original responses and independent grades."""

from unittest import TestCase
from benchmarks.child_role import report


class Comparison(TestCase):
    def test_calls(self):
        data = report.record()
        grade = report.verify(data)
        self.assertFalse(grade["advance"])
        self.assertEqual(grade["wins"], [])
        self.assertEqual(grade["losses"], ["notices2bad", "briefs1bad", "briefs2bad"])
        self.assertEqual(grade["disputed"], ["briefs1solveB"])
        self.assertIs(data["parsed"]["briefs1badB"][0], True)
        self.assertFalse(grade["results"]["briefs1badB"]["passed"])
        self.assertEqual(
            [sum(x["passed"] for n, x in grade["results"].items() if n.endswith(a)) for a in "AB"],
            [5, 2],
        )
        for n, meta in data["record"]["freeze"]["calls"].items():
            if n.endswith("B"):
                base = data["record"]["freeze"]["calls"][n[:-1] + "A"]
                self.assertEqual(meta["messages"][0]["role"], "system")
                self.assertEqual(dict(meta, messages=meta["messages"][1:]), base)
        data["record"]["replies"]["briefs1badB"]["reply"] = "FAIL"
        with self.assertRaises(AssertionError):
            report.verify(data)
