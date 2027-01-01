"""Order, parsing, abstention and tie behavior without model calls."""

from collections import Counter
import json
import unittest
from choose_answer import ballot, orders, vote, select


class Choice(unittest.TestCase):
    def test_balance(self):
        for n in (2, 3, 4):
            variants = orders(n)
            for column in zip(*variants, strict=True):
                self.assertEqual(Counter(column), dict.fromkeys(range(n), len(variants) // n))
            edges = Counter((a, b) for seq in variants for a, b in zip(seq, seq[1:]))
            self.assertEqual(
                edges, {(a, b): len(variants) // n for a in range(n) for b in range(n) if a != b}
            )

    def test_no_labels(self):
        values = ["twice\n\n", "“Three”", "\t四"]
        prompt, schema = ballot("a\nb", values)
        self.assertEqual(
            json.loads(prompt.split("\n")[-1]),
            dict(request="a\nb", answers=dict(zip("123", values))),
        )
        self.assertEqual(schema["properties"]["choice"]["enum"], [0, 1, 2, 3])
        for invalid in ([None, "ok"], ["one", "one"], ["one", "  "], ["one"]):
            with self.assertRaises(ValueError):
                ballot("Good", invalid)

    def test_vote(self):
        def parse(s, done="stop"):
            return vote(dict(text=s, finish=done), "OACB")

        valid = '{"difference":"actual","choice":4}'
        self.assertEqual(parse(valid), ("B", "voted"))
        self.assertEqual(parse('{"choice":4,"difference":"actual"}'), ("B", "voted"))
        self.assertEqual(parse(valid, "length"), (None, "cutoff"))
        self.assertEqual(parse(valid.replace("4", "0")), (None, "abstained"))
        for wrong in (
            valid + "suffix",
            valid.replace("actual", " "),
            valid.replace("4", "4.0"),
            valid.replace("4", "5"),
            valid.replace("4", "true"),
            valid.replace("4", '1,"choice":3'),
            valid.replace("4", '4,"extra":0'),
            "[]",
            "",
        ):
            self.assertEqual(parse(wrong), (None, "invalid"))

    def test_winner(self):
        for votes, expect in [
            ([None] * 4, ("B", "no votes")),
            ("CCOO", ("B", "tie")),
            ("COOCBO", ("O", "plurality")),
            ("AAAA", ("A", "unanimous")),
            ([None, "C", None, None], ("C", "plurality")),
        ]:
            self.assertEqual(select("BOAC", votes), expect)
        with self.assertRaises(ValueError):
            select("BOA", "OOOC")


if __name__ == "__main__":
    unittest.main()
