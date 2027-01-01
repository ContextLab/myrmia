"""Separate combining correct parts from choosing an existing answer."""

from pathlib import Path
import unittest

from complement import analyze, limits


def case(b, o, a, c):
    return {"BO": [b, o], "AC": [a, c], "DE": [b, o], "UVW": [b, o, a]}


class Limits(unittest.TestCase):
    def test_no_single_good_choice(self):
        rows = {"a": case("1000", "0100", "1000", "0100")}
        result = limits(rows, "BOAC")
        self.assertEqual(result["represented"], 1)
        self.assertEqual((result["pooled_mean"], result["chosen_parts"]), (1, 0.5))
        self.assertEqual(result["improvement_over_mean"], [0, 0, 0])
        self.assertFalse(result["sufficient_room"])

    def test_same_choice_for_all_three(self):
        rows = {"a": case("1100", "1101", "1111", "1111")}
        result = limits(rows, "BOAC")
        self.assertEqual(result["chosen"], {"a": "A"})
        self.assertEqual((result["complete"], result["substance"]), (1, 1))
        self.assertFalse(result["sufficient_room"])

    def test_published_votes(self):
        result = analyze(Path(__file__).with_name("keep-votes.csv"))
        self.assertTrue(result["check_detectability"])
        self.assertEqual(result["without_c5"]["requests"], 19)
        self.assertEqual(result["BOAC"]["pooled_passed"], 51)
        self.assertEqual(result["BOAC"]["chosen_parts"], 203 / 240)
        self.assertEqual(
            set(result["BOAC"]["whole_successes_missing"]), {"c2.part3", "b3.part4", "h5.part3"}
        )


if __name__ == "__main__":
    unittest.main()
