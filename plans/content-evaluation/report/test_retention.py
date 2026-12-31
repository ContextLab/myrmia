"""Offline checks for the part comparisons and the original byte offsets."""

from unittest import TestCase, main

from delivered import locate
from retention import compare, pattern


class Comparison(TestCase):
    def setUp(self):
        self.row = dict(
            U="PP",
            V="PP",
            W="PP",
            O="MM",
            B="XX",
            O_missing=0,
            B_missing=0,
            O_request="YY",
            B_request="YY",
            O_evidence="NN",
            B_evidence="NN",
            W_limit=2048,
            V_limit=1024,
            U_limit=512,
            B_limit=1024,
            O_limit=512,
        )

    def test_repeated_losses(self):
        r = self.row
        self.assertEqual(pattern(r), "missing evidence")
        self.assertEqual(pattern(dict(r, O_evidence="NY")), "mixed or uncertain inputs")
        self.assertEqual(pattern(dict(r, O="PX")), "uncertain grades")
        self.assertEqual(pattern(dict(r, B_missing=1)), "missing reply")
        self.assertEqual(pattern(dict(r, O="PP")), "one retained")
        self.assertEqual(pattern(dict(r, O_evidence="YY", B_evidence="YY")), "both available")
        self.assertEqual(
            pattern(dict(r, O_request="NN", B_request="NN", O_evidence="YU")),
            "mixed or uncertain inputs",
        )
        self.assertFalse(pattern(dict(r, W="MP")))

    def test_majority_and_cap(self):
        r = dict(self.row, W="MP")
        self.assertEqual(compare([r], "UVW", "B", False), (0, 1, 0, 0, 0))
        self.assertEqual(compare([r], "UVW", "B", True), (0, 0, 0, 0, 1))
        self.assertEqual(compare([r], "UV", "B", True), (0, 1, 0, 0, 0))
        self.assertEqual(compare([r], "W", "B", False), (0, 0, 0, 1, 0))
        self.assertEqual(compare([dict(r, B="PP")], "W", "B", False), (0, 0, 1, 0, 0))


class Quotes(TestCase):
    def test_role_and_byte_positions(self):
        visible = dict(entry=8, name="User", kind="prompt", position=7, start=100, end=106)
        assistant = dict(entry=7, name="Assistant", kind="response", position=4, start=0, end=3)
        attempt = dict(prompt="sys oldééé", number=55, spans=[assistant, visible])
        for invalid in ("sys", "old", "dé", ""):
            with self.assertRaises(ValueError):
                locate(attempt, invalid)
        self.assertEqual(
            [(p["message"], p["entry"], p["start"], p["end"]) for p in locate(attempt, "éé")],
            [(7, 8, 100, 104), (9, 8, 102, 106)],
        )


if __name__ == "__main__":
    main()
