"""Smoke-test eligibility, tied outcomes and repeat controls without any live outputs."""

from pathlib import Path
import unittest
import csv
from keep_scores import CASES, METHODS, REQUIREMENTS, report, table


class Scores(unittest.TestCase):
    def setUp(self):
        with Path(__file__).with_name("keep-clues.csv").open() as f:
            self.coverage = list(csv.DictReader(f))
        self.data = {
            (t, m): dict(
                case=t,
                method=m,
                overall="FF",
                parts="PP " * (REQUIREMENTS[t] - 1) + "FF",
                valid="11",
                missing="0",
            )
            for t in CASES
            for m in METHODS
        }

    def go(self):
        return report(self.data.values(), self.coverage)

    def test_repeat(self):
        tag = "h1"
        for m in "DE":
            self.data[tag, m].update(overall="PP", parts="PP PP PP")
        r = self.go()
        self.assertEqual(r["requires_trace"], [tag + ".part3"])
        self.assertTrue(r["numerically_eligible"])
        scores = r["scores"]
        self.assertEqual(scores["all"]["parts"]["difference"], 1 / 60)
        self.assertEqual(scores["all"]["complete"]["difference"], 1 / 20)
        self.assertEqual(scores["unchanged"]["parts"]["interval"], [0, 0])
        self.assertEqual(scores["unchanged"]["empty_draws"], 15)
        self.assertEqual(scores["changed"]["parts"]["difference"], 1 / 45)
        self.assertEqual([scores[k]["pairs"] for k in ("selected", "other")], [15, 15])

    def test_missing_control_and_split(self):
        for m in "DE":
            self.data["c2", m].update(overall="PT", parts="PP PP PP")
        self.data["c2", "C"].update(parts="PP PP FP")
        self.assertTrue(self.go()["numerically_eligible"])
        self.data["c2", "A"].update(missing="1", parts="FF FF FF")
        r = self.go()
        self.assertFalse(r["numerically_eligible"])
        self.assertEqual(r["scores"]["all"]["complete"]["difference"], 0)
        self.assertEqual(r["scores"]["all"]["substance"]["difference"], 1 / 20)

    def test_extra_part(self):
        for m in METHODS:
            self.data["b2", m].update(parts="PP PP PP" if m in "DE" else "PP PP FF")
        with self.assertRaises(ValueError):
            self.go()

    def test_swapped_labels_preserving_group_sizes(self):
        for r in self.coverage:
            if r["room"] == "3008" and r["case"] == "c1":
                r["changed"] = str(int(r["method"] == "O"))
        with self.assertRaises(ValueError):
            self.go()

    def test_unknown_case(self):
        for m in METHODS:
            self.data["h1", m].update(valid="01", overall="AF", parts="AP AP AF")
        self.assertIsNone(self.go()["comparison"])
        bad = list(self.data.values())
        for seq in (bad[:-1], bad + bad[:1]):
            with self.assertRaises(ValueError):
                table(seq)


if __name__ == "__main__":
    unittest.main()
