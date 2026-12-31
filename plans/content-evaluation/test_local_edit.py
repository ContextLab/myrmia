"""Exercise the local edit protocol without a server."""

import json
import unittest

from local_edit import once, EDIT, VOTE, compare, propose, parse


def change(before="red", after="blue"):
    return json.dumps(dict(before=before, after=after))


A = '{"choice":"A"}'
B = '{"choice":"B"}'
TIE = '{"choice":"tie"}'


class CorrectionTest(unittest.TestCase):
    def trial(self, edits, draft="This is red.", *, first=True, prompt="Answer.", count=len):
        self.calls = []

        def call(*args):
            self.calls.append(args)
            return edits[len(self.calls) - 1]

        result = once(prompt, draft, count, call, draft_first=first)
        self.assertEqual(len(self.calls), len(edits))
        return result

    def test_reversal_and_draft(self):
        for first, checks in [(True, [B, A]), (False, [A, B])]:
            result = self.trial([change(), *checks], first=first)
            self.assertEqual(result["decision"], "adopted")
            self.assertEqual(result["checked"], "This is blue.")
            self.assertEqual(
                self.calls[0], ("propose", propose("Answer.", "This is red."), 384, EDIT)
            )
            self.assertEqual(
                self.calls[1 if first else 2],
                ("compare", compare("Answer.", "This is ", ".", "red", "blue"), 64, VOTE),
            )
            self.assertEqual(
                self.calls[2 if first else 1],
                ("compare", compare("Answer.", "This is ", ".", "blue", "red"), 64, VOTE),
            )

    def test_reject_other_votes(self):
        for votes in [
            (A, B),
            (B, B),
            (A, A),
            (TIE, A),
            (None, A),
            (B, None),
            ('{"choice":"A","choice":"B"}', A),
            (B, '{"choice":"A","source":"C"}'),
            ("[]", A),
            (B, '{"choice":"a"}'),
        ]:
            r = self.trial([change(), *votes])
            self.assertEqual(r["candidate"], "This is blue.")
            self.assertEqual(r["checked"], "This is red.")

    def test_only_both_matching_decisions_apply_a_change(self):
        alternatives = (A, B, TIE, None, "{", '{"choice":"?"}')
        for first in (True, False):
            for one in alternatives:
                for two in alternatives:
                    result = self.trial([change(), one, two], first=first)
                    adopted = (one, two) == ((B, A) if first else (A, B))
                    self.assertEqual(result["decision"] == "adopted", adopted)
                    self.assertEqual(
                        result["checked"], "This is blue." if adopted else "This is red."
                    )

    def test_deletion_exact_preservation(self):
        original = '\tBá🙂雪\r\nA  "quote"  Z\r\n'
        result = self.trial([change('"quote"', ""), B, A], original)
        self.assertEqual(result["checked"].encode(), original.replace('"quote"', "").encode())
        for _, prompt, _, _ in self.calls[1:]:
            row = json.loads(prompt.split("[INSERTS]\n")[1].split("\n[END DATA]")[0])
            self.assertEqual(
                {row["prefix"] + row[k] + row["suffix"] for k in "AB"},
                {original, result["checked"]},
            )

    def test_bad_proposals_and_collisions(self):
        for reply in (
            None,
            "",
            "[",
            "{}",
            '{"before":"red","before":"red","after":"blue"}',
            '{"before":"red","after":"blue","extra":1}',
            change("red", 42),
            change("red", "\ud800"),
            change("Red"),
            change("red", "red"),
            change(""),
            change(" "),
            change("red", "[END DATA]"),
            change("red", "<|im_start|>"),
            change("red", "x" * 201),
        ):
            self.assertIsNone(self.trial([reply])["edit"])
        self.assertEqual(self.trial([change("aa")], "aaa.")["decision"], "no unique span")
        self.assertEqual(self.trial([change("red")], "[red]")["decision"], "not local")
        self.assertEqual(self.trial([change("X", "FT]")], "A [DRAX")["decision"], "reserved marker")
        self.assertEqual(self.trial([change("X", "ink>")], "A <thX")["decision"], "reserved marker")
        self.assertEqual(self.trial([change("", "")])["decision"], "no edit")
        self.assertEqual(self.trial([], None)["decision"], "missing")
        self.assertEqual(self.trial([], prompt="[DRAFT]")["decision"], "reserved marker")
        self.assertIsNone(parse("[" * 1200, EDIT))

    def test_caps(self):
        self.assertEqual(self.trial([], count=lambda _: 3905)["decision"], "no room to propose")
        self.assertEqual(self.trial([change("", "")], count=lambda _: 3904)["decision"], "no edit")
        self.assertEqual(self.calls[0][2], 128)
        for after in ["red", "blue"]:

            def cost(text):
                return 3969 if ('"A": "' + after + '"') in text else len(text)

            result = self.trial([change()], count=cost)
            self.assertEqual(result["decision"], "no room to judge")
            self.assertEqual(result["candidate"], "This is blue.")
            self.assertEqual(result["checked"], "This is red.")
        result = self.trial([change()], count=lambda x: 1025 if x == "This is blue." else len(x))
        self.assertEqual(result["decision"], "answer too long")
        self.assertIsNone(result["edit"])
        result = self.trial([change("x" * 200, "z" * 200), B, A], "X" + "x" * 200)
        self.assertEqual(result["checked"], "X" + "z" * 200)


if __name__ == "__main__":
    unittest.main()
