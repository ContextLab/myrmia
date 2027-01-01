"""The chooser never reads these grades. Check fallbacks and comparison weights."""

import unittest
from copy import deepcopy
from choice_scores import report, schedule, evaluate


def sample():
    return [
        dict(
            call=str(i),
            case=t,
            order=order,
            status="voted",
            pick="A",
            sizes="1 2 3 4"[: 2 * len(order) - 1],
            inputs="1000",
            outputs="52",
        )
        for i, (t, order) in enumerate(schedule(), 1)
    ]


class TestChoice(unittest.TestCase):
    def test_repeated_choice(self):
        rows = sample()
        self.assertEqual(len(rows), 82)
        s = report(rows)
        self.assertEqual(s["all"]["scores"]["kept"], s["all"]["scores"]["A"])
        self.assertEqual(s["all"]["scores"]["kept"][0], 35 / 48)
        self.assertEqual(s["all"]["winners"], {"unanimous": 20})
        self.assertEqual(s["positions"]["4"], dict.fromkeys(range(1, 5), 19))
        self.assertEqual(s["positions"]["3"], dict.fromkeys(range(1, 4), 2))
        self.assertNotEqual(s["all"]["scores"]["mean"], s["all"]["scores"]["uniform"])
        self.assertEqual(s["without_c5"]["scores"]["mean"], s["without_c5"]["scores"]["uniform"])

    def test_missing_ties(self):
        rows = sample()
        for r in rows:
            r.update(status="invalid", pick="")
        rows[1].update(status="voted", pick="O")
        rows[21].update(status="voted", pick="A")
        r = report(rows)
        self.assertEqual(r["all"]["winners"], {"no votes": 19, "tie": 1})
        self.assertFalse(r["numerically_eligible"])
        self.assertEqual(r["all"]["changed"], {})
        self.assertEqual(r["positions"]["3"], {"invalid": 6})
        self.assertEqual(r["positions"]["4"]["invalid"], 74)
        self.assertEqual(sum(r["positions"]["4"].values()), 76)

    def test_no_decision_without_output(self):
        rows = sample()
        for status in ("voted", "abstained"):
            rows[0].update(status=status, pick="B" if status == "voted" else "", outputs="0")
            with self.assertRaises(ValueError):
                report(rows)
        rows[0].update(status="cutoff")
        positions = report(rows)["positions"]["4"]
        self.assertEqual(sum(positions.values()), 76)
        self.assertEqual(positions["cutoff"], 1)

    def test_malformed(self):
        rows = sample()
        for edit in (
            {"case": "h2"},
            {"order": "OABC"},
            {"sizes": "3 2 1 2"},
            {"status": "abstained"},
            {"pick": "D"},
        ):
            bad = deepcopy(rows)
            bad[0].update(**edit)
            with self.assertRaises(ValueError):
                report(bad)
        with self.assertRaises(ValueError):
            report(rows[:-1])

    def test_must_beat_length(self):
        bad = (0, 0, 0, 0)
        good = (1, 1, 1, 1)
        marks = {"a": dict(A=good, B=bad, O=bad, C=bad)}
        trial = dict(shortest="B", longest="O", kept="A", rule="plurality")
        self.assertTrue(evaluate({"a": trial}, marks)["numerically_eligible"])
        trial["longest"] = "A"
        self.assertFalse(evaluate({"a": trial}, marks)["numerically_eligible"])


if __name__ == "__main__":
    unittest.main()
