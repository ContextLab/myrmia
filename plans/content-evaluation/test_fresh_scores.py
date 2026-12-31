import unittest
from fractions import Fraction

from fresh_scores import CASES, METHODS, gaps, intervals, parse, report, votes


class TestPaired(unittest.TestCase):
    def setUp(self):
        self.data = {
            (t, m): dict(
                case=t, method=m, valid="11", overall="PP", parts="PP PP", missing="0", over="0"
            )
            for t in CASES
            for m in METHODS
        }

    def test_split(self):
        self.data["b1", "B"]["overall"] = "TP"
        self.data["b1", "O"].update(overall="PF", parts="PP PF")
        r = report(self.data.values())
        self.assertEqual(r["counts"]["split_overall"], 2)
        self.assertEqual(r["counts"]["split_parts"], 1)
        p = r["primary"]
        self.assertEqual(p["flags"], dict(loss=["b1.complete"], gain=[]))
        self.assertEqual(p["differences"]["b1"], dict(parts=-0.25, complete=-1, substance=-0.5))
        self.assertEqual(p["tables"]["all"]["scores"]["parts"]["difference"], -0.25 / 20)
        self.assertEqual(p["intervals"]["parts"], [-0.0375, 0.0])

    def test_any_ungradable(self):
        for m in METHODS:
            self.data["h3", m].update(overall="AP", parts="AP AP", valid="01")
        r = report(self.data.values())
        for k in ("primary", "stress"):
            self.assertIsNone(r[k]["comparison"])
            self.assertEqual(r[k]["ungradable"], ["h3"])

    def test_ungradable_even_when_all_missing(self):
        for m in METHODS:
            self.data["b1", m].update(valid="10", overall="FF", parts="FF FF", missing="1")
        r = report(self.data.values())
        self.assertEqual(r["counts"]["missing"], 5)
        for k in ("primary", "stress"):
            self.assertIsNone(r[k]["comparison"])
            self.assertEqual(r[k]["ungradable"], ["b1"])
        self.data["b1", "O"]["valid"] = "11"
        with self.assertRaises(ValueError):
            parse(self.data.values())

    def test_missing_and_limit(self):
        self.data["p2", "U"].update(overall="FF", parts="FF FF", missing="1")
        self.data["p2", "V"]["over"] = "1"
        raw = parse(self.data.values())["p2"]
        self.assertEqual(votes(raw, False)["complete"], "VWBO")
        self.assertEqual(votes(raw, True)["complete"], "WBO")
        self.data["p2", "U"]["overall"] = "TP"
        with self.assertRaises(ValueError):
            parse(self.data.values())

    def test_exact_thirds_and_quarters(self):
        records = {}
        for tag in CASES:
            n = 3 if tag[0] == "b" else 4
            records[tag] = {f"part{i + 1}": "UVB" if i == 0 else "" for i in range(n)}
            records[tag].update(complete="BO", substance="BO")
        diff = gaps(records)
        self.assertEqual(diff["b1"]["parts"], Fraction(-1, 18))
        self.assertEqual(diff["h5"]["parts"], Fraction(-1, 24))
        self.assertEqual(intervals(diff)["parts"], [-13 / 288] * 2)

    def test_malformed(self):
        data = list(self.data.values())
        for rows in (data[:-1], data + [data[0]]):
            with self.assertRaises(ValueError):
                parse(rows)
        for fields in (
            dict(method="X"),
            dict(parts="PP PP PP"),
            dict(parts="PP PF"),
            dict(over="X"),
            dict(overall="PA"),
            dict(overall="XX"),
            dict(parts="PT PP"),
        ):
            with self.assertRaises(ValueError):
                parse([dict(data[0], **fields), *data[1:]])


if __name__ == "__main__":
    unittest.main()
