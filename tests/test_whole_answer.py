"""Exercise complete-answer review through the linked public client."""

from pathlib import Path
import json
from unittest.mock import patch

from myrmia import DocumentOptions, final_text
from tests.test_answer_checks import LinkedChat, CLEAR, BASIS
from tests.test_support import prompt
from tests.test_rechecks import sends
from tests.test_evidence_links import FILES, STOCK, PAIR


OPEN = "Compare the two options. Leave the choice open."
PAIR_TEXT = "Option A costs $40. Option B costs $50."
OK = 'PASS "Option A costs $40."'
PICK = PAIR_TEXT + "\n\n**Recommendation:** Choose option A."
FIX = 'PASS\n1 FIXED "Option B costs $50."'


def checks(run):
    return [e["detail"] for e in run.events() if e["type"] == "check"]


class WholeAnswer(LinkedChat):
    def test_entire_answer(self):
        run = self.job(OPEN, PICK, OK, PAIR_TEXT, FIX)
        self.assertEqual([c["passed"] for c in checks(run)], [False, True])
        self.assertEqual(run.artifacts()[0].read_text(), PAIR_TEXT)
        self.assertIn("choice open", checks(run)[0]["evidence"])
        self.assertIn("choice open", prompt(sends(run)[2]))
        for turn in sends(run)[1::2]:
            self.assertIn("one verdict", prompt(turn).lower())
            self.assertIn("prohibition", prompt(turn).lower())
            self.assertEqual(prompt(turn).count("PASS"), 1)
        self.assertIn("1 FIXED", prompt(sends(run)[3]))
        self.assertIn("do not favor", prompt(sends(run)[1]).lower())
        events = run.submission_trace()["events"]
        self.assertEqual(
            [e["data"]["content"] for e in events if e["kind"] == "receive"],
            [PICK, OK, PAIR_TEXT, FIX],
        )

    def test_persistent_advice_and_invalid_repair(self):
        goal = "Compare options. Please don’t recommend either interpretation."
        for second, expected in (
            (FIX, False),
            ('FAIL add details\nPASS "Option B costs $50."', None),
            ('PASS\n1 FIXED "not a real quote"', None),
        ):
            with self.subTest(second=second):
                run = self.job(goal, PICK, OK, PAIR_TEXT + " I recommend option B.", second)
                self.assertEqual([c["passed"] for c in checks(run)], [False, expected])
                self.assertFalse(run.artifacts())
        for bad in ("FAIL correct the prices", 'PASS "not there"'):
            run = self.job(OPEN, PICK, bad)
            self.assertNotIn("choice open", checks(run)[0]["evidence"])
            self.assertFalse(run.artifacts())

    def test_actual_final_sentence(self):
        cases = json.loads(
            (
                Path(__file__).resolve().parents[1]
                / "plans/allocation/format-repeat/observations.json"
            ).read_bytes()
        )["cases"]
        case = cases[1]
        answer, approval = [c["reply"] for c in case["run"]["calls"][1:]]
        with patch("myrmia.final_text.CURRENT", 5):
            self.assertTrue(
                self.job(
                    case["prompt"], answer, approval, documents=DocumentOptions(context=32768)
                ).artifacts()
            )
        run = self.job(case["prompt"], answer, approval, documents=DocumentOptions(context=32768))
        self.assertFalse(run.artifacts())
        self.assertIs(checks(run)[0]["passed"], False)
        neutral = answer.split("Until that is confirmed,")[0].strip()
        run = self.job(case["prompt"], neutral, approval, documents=DocumentOptions(context=32768))
        self.assertTrue(run.artifacts())

    def test_requested_advice(self):
        for goal, body, approval in (
            ("Compare both and recommend one.", PICK, OK),
            ("Choose the best option. Return just its name.", "Alto", 'PASS "Alto"'),
            ("Explain this instruction: “Leave the choice open.”", PICK, OK),
            ("Translate the following sentence. Leave the choice open.", PICK, OK),
            ("Compare both. If the fees tie, leave the choice open.", PICK, OK),
            ("Compare both. We don't need a recommendation.", PICK, OK),
            (OPEN, PAIR_TEXT + " The clerk wrote: “Choose option A.”", OK),
            (OPEN, PAIR_TEXT + "\n> I recommend option A.", OK),
            (OPEN, PAIR_TEXT + "\nThe clerk wrote:\nChoose option A.", OK),
            (OPEN, PAIR_TEXT + "\n“Compare prices.\nChoose option A.\nThanks.”", OK),
            (OPEN, PAIR_TEXT + "\nChoose option A if time matters.", OK),
            (OPEN, PAIR_TEXT + "\nI do not recommend either.", OK),
            (OPEN, PAIR_TEXT + "\nIf delivery is extra, the higher figure applies.", OK),
            (OPEN, PAIR_TEXT + "\nThe clerk recommends option A.", OK),
        ):
            with self.subTest(goal=goal, body=body):
                self.assertTrue(self.job(goal, body, approval).artifacts())
        self.assertNotIn(
            "neutral", final_text.policy([("goal", OPEN), ("guidance-1", "Now pick one.")])
        )

    def test_direct_versus_reported(self):
        for goal in (
            "Show the outcomes and leave the choice open.",
            "Compare both without picking one.",
        ):
            for advice in (
                "**Recommendation:** Budget for the higher figure.",
                "A is labelled “Basic.” Choose option A.",
            ):
                with self.subTest(goal=goal, advice=advice):
                    run = self.job(goal, PAIR_TEXT + "\n" + advice, OK)
                    self.assertIs(checks(run)[0]["passed"], False)
        for goal in (
            "He said, leave the choice open.",
            "Compare both. In the event of a tie, leave the choice open.",
            "I can’t do it without picking one.",
        ):
            self.assertNotIn("neutral", final_text.policy([("goal", goal)]))
        for safe in (
            "You should not\nchoose option A.",
            "Choose option A\nif you want speed, option B if you want savings.",
            "Budget for the higher figure\nif the order is separate.",
            "The clerk said, ‘Please compare. Choose option A. Thanks.’",
        ):
            self.assertTrue(self.job(OPEN, PAIR_TEXT + "\n" + safe, OK).artifacts())

    def test_quoted_feedback(self):
        for feedback in (
            'FAIL Change "PASS" to "OK".',
            'FAIL Remove "FAIL: typo"',
            "FAIL Remove 'FAIL: typo'",
        ):
            for goal, body, files in (
                (CLEAR, "32", None),
                ("Write an update.", "Text", None),
                (CLEAR, STOCK, FILES),
            ):
                run = self.job(goal, body, feedback, files=files)
                self.assertIs(checks(run)[0]["passed"], False)
                self.assertEqual(checks(run)[0]["evidence"], feedback)

    def test_one_record(self):
        for text in (
            "FAIL incorrect\nFAIL wrong name",
            "FAIL wrong. FAIL recalculate.",
            "FAIL Incorrect. PASS",
            "FAIL wrong PASS",
            "FAIL wrong FAIL recalculate",
            'FAIL change title\nPASS "Text"',
            'FAIL wrong\n1 FIXED "Text"',
            'FAIL wrong\nEXCEPTION "one rule" "apply both 3 and 4"',
            'PASS "Text"\nPASS "Text"',
            "FAIL",
            "FAIL PASS",
            'FAIL wrong pass "Text"',
            'FAIL wrong PASS EXCEPTION "one" "two"',
            'FAIL missing name EXCEPTION ["one","two"] "why"',
        ):
            with self.subTest(text=text):
                run = self.job(
                    "Write an update.", "Text", text, "Updated", 'PASS\n1 FIXED "Updated"'
                )
                self.assertFalse(run.artifacts())
                self.assertEqual(len(sends(run)), 2)
                self.assertIsNone(checks(run)[0]["passed"])
        run = self.job(
            "Write an update.",
            "Text",
            "FAIL correct the heading.\nAlso include the due date.",
            "Revised today",
            'PASS\n1 FIXED "today"',
        )
        self.assertTrue(run.artifacts())

    def test_one_per_requirement_is_invalid(self):
        raw = "PASS " + BASIS.strip() + ' "32"'
        run = self.job(CLEAR, "32", raw + "\n" + raw, "32", BASIS + 'PASS\n1 FIXED "32"')
        self.assertFalse(run.artifacts())
        self.assertEqual(len(sends(run)), 2)
        self.assertIn("one verdict", prompt(sends(run)[1]).lower())
        self.assertIn("one line", prompt(sends(run)[1]).lower())
        self.assertIn("all", prompt(sends(run)[1]).lower())
        run = self.job("Quote the labels.", "PASS and FAIL", 'PASS "PASS and FAIL"')
        self.assertTrue(run.artifacts())

    def test_compact(self):
        body = "Blue " * 240 + "flag."
        run = self.job(
            "Describe the flag.", body, 'PASS "flag."', documents=DocumentOptions(context=4096)
        )
        self.assertTrue(run.artifacts())
        self.assertIn("one verdict", prompt(sends(run)[1]).lower())
        self.assertIn("prohibition", prompt(sends(run)[1]).lower())
        self.assertTrue(
            any(e["kind"] == "compact_review" for e in run.submission_trace()["events"])
        )

    def test_combined(self):
        raw = "PASS " + PAIR + " " + BASIS.strip() + ' "Books"'
        run = self.job(CLEAR, STOCK, raw, files=FILES, documents=DocumentOptions(context=8192))
        text = prompt(sends(run)[1])
        self.assertIn("one verdict", text.lower())
        self.assertEqual(text.count("PASS"), 1)
        self.assertIn("PASS EXCEPTION [", text)
        self.assertIn(" BASIS ", text)
        self.assertTrue(run.artifacts())
