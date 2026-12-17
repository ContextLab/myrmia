"""Mutation tests for final review, no live inference. Run via unittest discover."""

from copy import deepcopy
from dataclasses import replace
import json
import unittest
from unittest.mock import patch

from benchmarks import prose_check
from myrmia.delivery import canonical, digest
from tests import test_answer_repair
from tests.test_evidence import Model
from final_review import Expected, InvalidReview, verify


def radio():
    fixture, gold = prose_check.inputs("ordinary/radio")
    if (
        digest(canonical(fixture))
        != "aa77f6b89117980f932a08beac67b18fbfc5c7040f6dedbb2c3c2d2e658734bf"
    ):
        raise ValueError("changed public fixture")
    if (
        digest(canonical(gold))
        != "3b65c4be11a6d44c60447885744690b17a40d785cdc4a5e39cbf1121115105f4"
    ):
        raise ValueError("changed public oracle")
    units = []
    for i, (name, text) in enumerate(fixture["files"], 1):
        for j, paragraph in enumerate(text.split("\n\n")):
            units.append((f'Document {i} "{name}"', paragraph + ("\n\n" if j < 2 else "")))
    return Expected(fixture["task"], gold["answer"], tuple(units), (10, 21, 30), (14, 2, 29))


def sample(test, rival):
    """Read the approved revision 28 synthetic trajectory, including the signed replies."""
    original = Model.reply

    def scripted(self, q):
        if rival and q["role"] == "challenge" and 16 in q["sources"]:
            return chr(65 + q["sources"].index(16))
        if q["role"] == "compare":
            return "NO"
        return original(self, q)

    case = test_answer_repair.Repair()
    try:
        with patch.object(Model, "reply", scripted):
            rd, rid, v, _ = case.radio("11 minutes")
        test.assertEqual(v["status"], "complete", v["error"])
        with rd.connection(rid) as db:
            result = db.execute("""select d.id,d.reason,r.body from ev_decisions d join ev_results r
             on r.decision=d.id""").fetchall()
            test.assertEqual([tuple(row) for row in result], [(28, "29", "eleven minutes")])
            calls = [
                (json.loads(q), out)
                for q, out in db.execute(
                    "select request,output from ev_turns where state='accepted' order by id"
                )
            ]
            test.assertEqual(len(calls), v["calls"])
            return calls
    finally:
        case.doCleanups()


class FinalReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.expected = radio()
        cls.plain = sample(cls(), False)
        cls.flagged = sample(cls(), True)

    def check(self, calls, decision=28, support=29):
        verify(self.expected, calls, decision=decision, support=support)

    def test_reader_trajectories(self):
        self.check(self.plain)
        self.check(self.flagged)
        self.assertEqual(
            [q["role"] for q, _ in self.flagged[30:]],
            ["challenge", "challenge", "compare", "challenge", "coverage"],
        )

    def test_wrong_parent_can_pass_union(self):
        for indexes in ((30,), (30, 31, 32)):
            calls = deepcopy(self.plain)
            for index in indexes:
                calls[index][0]["parents"] = [26]
            self.assertEqual(
                {u for q, _ in calls if q["role"] == "challenge" for u in q["sources"]},
                set(range(1, 31)),
            )
            with self.assertRaisesRegex(InvalidReview, "parents"):
                self.check(calls)

    def test_typed_parent(self):
        # Only the review boundary is synthetic here. The proof itself is not built.
        calls = deepcopy(self.flagged)
        key = "composition:28"
        for q, _ in calls[29:]:
            q["parents"] = [key] + q["parents"][1:]
        self.check(calls, key)
        stale = deepcopy(calls)
        stale[27][0]["parents"] = [key]
        with self.assertRaisesRegex(InvalidReview, "earlier use"):
            self.check(stale, key)
        for i in range(29, len(calls)):
            for impostor in (28, 28.0, "28", "composition:26", True):
                with self.subTest(i=i, parent=impostor), self.assertRaises(InvalidReview):
                    bad = deepcopy(calls)
                    bad[i][0]["parents"][0] = impostor
                    self.check(bad, key)
        with self.assertRaises(InvalidReview):
            self.check(calls)

    def test_mutations(self):
        cases = [
            (28, "sources", [14, 16, 2, 29, 19]),
            (28, "sources", [14, 2, 16, 29.0, 19]),
            (29, "question", "other claim"),
            (29, "sources", [14, 29]),
            (29, "parents", [26]),
            (30, "sources", [True, *range(2, 11)]),
            (30, "parents", [28.0]),
            (30, "sources", [2, 1, *range(3, 11)]),
            (30, "sources", list(range(1, 10))),
            (30, "sources", [1, 1, *range(3, 11)]),
            (31, "role", "search"),
            (31, "seq", 31.0),
            (32, "parents", [26, 31]),
            (32, "parents", [28, 30]),
            (32, "sources", [17]),
            (34, "sources", []),
            (34, "parents", [26]),
            (34, "question", "wrong task"),
        ]
        for i in range(29, 35):
            q = self.flagged[i][0]
            cases.extend(
                [
                    (i, "text", q["text"] + "!"),
                    (i, "limit", q["limit"] - 1),
                    (i, "grammar", 'root ::= "NONE"'),
                    (i, "run", "other"),
                    (i, "node", q["node"] + 1),
                    (i, "begin", q["begin"] + 1),
                    (i, "end", q["end"] - 1),
                ]
            )
        for i, key, value in cases:
            with (
                self.subTest(i=i, key=key, value=str(value)[:15]),
                self.assertRaises(InvalidReview),
            ):
                calls = deepcopy(self.flagged)
                calls[i][0][key] = value
                self.check(calls)

    def test_batched_challenges_with_multiple_rivals(self):
        # Three outstanding challenge pages, each with two distinct selections.
        # Build the comparison packets independently from the original challenge bytes.
        calls = deepcopy(self.flagged[:32] + self.flagged[33:34])
        calls[32][0]["seq"] = 32
        compare = self.flagged[32][0]
        prefix = compare["text"][: compare["begin"]]
        suffix = compare["text"][compare["end"] :]
        witnesses = self.flagged[29][0]
        established = witnesses["text"][witnesses["begin"] : witnesses["end"]]
        for index in (30, 31, 32):
            q = calls[index][0]
            calls[index] = (q, "A,B")
            pair = q["text"][q["begin"] : q["end"]].split("\n[C] Document ")[0]
            body = "Established evidence:\n" + established + "\nNew evidence:\n" + pair
            calls.append(
                (
                    dict(
                        compare,
                        seq=len(calls),
                        parents=[28, index],
                        sources=q["sources"][:2],
                        text=prefix + body + suffix,
                        end=len(prefix + body),
                    ),
                    "NO",
                )
            )
        calls.append((dict(self.flagged[-1][0], seq=len(calls)), "MATCH"))
        self.check(calls)
        for i in (33, 34, 35):
            for change in ("drop", "swap", "partial"):
                with self.subTest(i=i, change=change), self.assertRaises(InvalidReview):
                    bad = deepcopy(calls)
                    if change == "drop":
                        del bad[i]
                    elif change == "swap":
                        j = 33 if i == 35 else i + 1
                        bad[i], bad[j] = bad[j], bad[i]
                    else:
                        bad[i][0]["sources"].pop()
                    for n, (q, _) in enumerate(bad[1:], 1):
                        q["seq"] = n
                    self.check(bad)

    def test_selection_and_judgments(self):
        for i, value in [
            (28, "11 minutes | A,B,D"),
            (28, "eleven minutes | A,D"),
            (29, "INSUFFICIENT"),
            (30, "A"),
            (31, "NONE"),
            (31, "F,F"),
            (31, "F,A"),
            (31, "Z"),
            (31, ""),
            (31, "A"),
            (32, "UNCLEAR"),
            (32, "YES"),
            (34, "MISSING"),
        ]:
            with self.subTest(i=i, value=value), self.assertRaises(InvalidReview):
                calls = deepcopy(self.flagged)
                calls[i] = (calls[i][0], value)
                self.check(calls)

    def test_drop_or_repeat_with_renumbering(self):
        for i in range(29, 35):
            for repeat in (False, True):
                with self.subTest(i=i, repeat=repeat), self.assertRaises(InvalidReview):
                    calls = deepcopy(self.flagged)
                    if repeat:
                        calls.insert(i, deepcopy(calls[i]))
                    else:
                        del calls[i]
                    for seq, (q, _) in enumerate(calls[1:], 1):
                        q["seq"] = seq
                    self.check(calls)

    def test_oracle_binding(self):
        for key, value in [
            ("answer", "11 minutes"),
            ("field", "How many"),
            ("question", "Why?"),
            ("citations", (14, 29)),
            ("page_ends", (9, 21, 30)),
            ("page_ends", (10, 21)),
            ("units", self.expected.units[::-1]),
        ]:
            with self.subTest(key=key), self.assertRaises(InvalidReview):
                verify(replace(self.expected, **{key: value}), self.plain, decision=28, support=29)


if __name__ == "__main__":
    unittest.main()
