"""One approval example in the actual outgoing linked review, with existing checks."""

from unittest.mock import patch

from myrmia import DocumentOptions
from tests.test_answer_checks import LinkedChat, QUESTION, CLEAR, NUMBER, BASIS
from tests.test_evidence_links import STOCK, FILES, PAIR, GOAL, CHAIRS, ROWS, links
from tests.test_linked_results import TABLE, GOOD, PRICE
from tests.test_rechecks import sends
from tests.test_resolution import SOURCE, EXCEPTION
from tests.test_support import prompt


def formats(run):
    return [e["detail"]["approval_format"] for e in run.events() if e["type"] == "review_contract"]


class ReviewFormat(LinkedChat):
    def test_single(self):
        for goal, body, raw, route in (
            (CLEAR + " " + NUMBER, "32", "PASS " + BASIS.strip() + ' "32"', "basis"),
            (
                QUESTION,
                "Shared 32 or Separate 36",
                'PASS CASES "Shared 32" "Separate 36" "32"',
                "cases",
            ),
            (QUESTION, CHAIRS, "PASS " + ROWS + ' "Source"', "rows"),
            (GOAL + " " + SOURCE, TABLE, "PASS " + EXCEPTION.strip() + ' "Team"', "source"),
            (
                "Apply a discount of twenty.",
                PRICE,
                'PASS EXCEPTION "discount of twenty" "discount lowers 60 to 40" "Product"',
                "source",
            ),
            (GOAL, STOCK, "PASS " + PAIR + ' "Books"', "bookings"),
        ):
            with self.subTest(route=route):
                run = self.job(goal, body, raw, files=FILES if route == "bookings" else None)
                self.assertTrue(run.artifacts(), run.snapshot()["run"])
                text = prompt(sends(run)[1])
                self.assertEqual(text.count("PASS"), 1, text)
                self.assertEqual("PASS BASIS " in text, route == "basis")
                self.assertEqual("PASS CASES " in text, route in ("cases", "rows"))
                self.assertEqual("PASS EXCEPTION " in text, route in ("source", "bookings"))
                self.assertEqual("PASS EXCEPTION [" in text, route == "bookings")
                self.assertIn(route, formats(run)[0].values())

    def test_combined(self):
        for recheck in (False, True):
            old = (STOCK, "FAIL clarify stock") if recheck else ()
            raw = (
                PAIR + "\n" + BASIS + 'PASS\n1 FIXED "Books"'
                if recheck
                else "PASS " + PAIR + " " + BASIS.strip() + ' "Books"'
            )
            run = self.job(
                CLEAR, *old, STOCK, raw, files=FILES, documents=DocumentOptions(context=8192)
            )
            self.assertTrue(run.artifacts(), run.snapshot()["run"])
            text = prompt(sends(run)[-1])
            self.assertEqual(text.count("PASS"), 1)
            self.assertIn("EXCEPTION [", text)
            self.assertNotIn('EXCEPTION "', text)
            self.assertNotIn("CASES", text)
            self.assertIn("BASIS", text)
            if recheck:
                self.assertIn("\nPASS\n1 FIXED", text)
                self.assertIn("DISMISSED", text)
            else:
                self.assertIn("PASS EXCEPTION [", text)
                self.assertIn(" BASIS ", text.split("PASS EXCEPTION [")[1].splitlines()[0])

    def test_followup(self):
        run = self.job(
            SOURCE,
            GOOD,
            "FAIL use all",
            TABLE,
            "FAIL recalculate",
            GOOD,
            'PASS\n1 DISMISSED "Team"\n2 FIXED "Team"',
        )
        self.assertTrue(run.artifacts(), run.snapshot()["run"])
        for turn, required in zip(sends(run)[1::2], (False, True, False), strict=True):
            self.assertEqual("EXCEPTION" in prompt(turn), required)
            self.assertEqual(prompt(turn).count("PASS"), 1)
        self.assertIn("Review 2:", prompt(sends(run)[-1]))
        self.assertIn("DISMISSED", prompt(sends(run)[-1]))

    def test_no_warning(self):
        body = "Extra " * 345 + "\n" + TABLE
        run = self.job(SOURCE, body, 'PASS "Team"', documents=DocumentOptions(context=4096))
        review = sends(run)[1]
        self.assertEqual(review["arithmetic"], "no_room")
        self.assertNotIn("PASS", prompt(review))
        self.assertFalse(run.artifacts())

    def test_choice_not_verdict(self):
        run = self.job(SOURCE, STOCK, "PASS " + PAIR + ' "Books"', files=FILES)
        self.assertIn('PASS EXCEPTION "', prompt(sends(run)[1]))
        self.assertTrue(links(run))
        run = self.job(CLEAR, CHAIRS, "PASS " + BASIS.strip() + ' "Source"')
        self.assertIn("PASS CASES", prompt(sends(run)[1]))
        self.assertTrue(run.artifacts())
        self.assertFalse(links(run))
        run = self.job(QUESTION, CHAIRS, 'PASS CASES "$322" "$414" "Source"')
        self.assertFalse(run.artifacts())

    def test_v4(self):
        with patch("myrmia.final_text.CURRENT", 4):
            run = self.job(CLEAR, CHAIRS, "PASS " + ROWS + ' "Source"')
        text = prompt(sends(run)[1])
        self.assertIn("PASS CASES", text)
        self.assertIn("PASS BASIS", text)
        self.assertTrue(links(run))

    def test_separate_source_rechecks(self):
        for goal, files, choice in [
            (GOAL, FILES, "bookings"),
            (SOURCE, FILES, "source"),
            (
                GOAL,
                dict(FILES, **{"arts.txt": "Do not use this schedule\n" + FILES["arts.txt"]}),
                "source",
            ),
            (GOAL, {"summary.txt": "Both teams have 12 units. Cite the files."}, "source"),
        ]:
            with self.subTest(choice=choice):
                run = self.job(
                    goal,
                    STOCK,
                    'MYRMIA {"notes":0}',
                    'PASS "Team"',
                    files=files,
                    documents=DocumentOptions(context=8192),
                )
                self.assertEqual(formats(run)[0]["exception"], choice)
                self.assertFalse(run.artifacts())
                for send in sends(run)[1:]:
                    self.assertEqual(send["arithmetic"], "included")
                    self.assertEqual("PASS EXCEPTION [" in prompt(send), choice == "bookings")
                    self.assertEqual(prompt(send).count("PASS"), 1)

    def test_single_template_uses_only_current_draft(self):
        run = self.job(
            QUESTION,
            CHAIRS,
            "FAIL omit rates",
            "Shared 32 or Separate 36",
            'CASES "Shared 32" "Separate 36"\nPASS\n1 FIXED "Shared 32"',
        )
        self.assertEqual([r["scope"] for r in formats(run)], ["rows", "cases"])
        self.assertTrue(run.artifacts())
        self.assertNotIn("entire |", prompt(sends(run)[-1]))
        self.assertNotIn("BASIS", prompt(sends(run)[-1]))

    def test_unsupported_basis_still_stops(self):
        run = self.job(CLEAR, "32", 'PASS BASIS "missing rule" "This settles all fees" "32"')
        self.assertFalse(run.artifacts())
        self.assertEqual(formats(run)[0]["scope"], "basis")
        self.assertNotIn("CASES", prompt(sends(run)[1]))

    def test_scope_cues(self):
        goal = "Calculate the total for both tickets at $15 each. Add $2 once per order."
        for answer in (
            "Subtotal: $30. Total: $32.",
            "Base $30. Total $32.",
            "If both tickets qualify, pay $32. This includes $2.",
        ):
            run = self.job(
                goal,
                answer,
                'PASS BASIS "Add $2 once per order" "A single addition covers both" "$32"',
            )
            self.assertEqual(formats(run)[0]["scope"], "basis")
        run = self.job(
            QUESTION + " Give both possible totals.",
            "Once per order yields 32. Per group yields 36.",
            'PASS CASES "Once per order yields 32" "Per group yields 36" "32"',
        )
        self.assertEqual(formats(run)[0]["scope"], "cases")
        self.assertTrue(run.artifacts())

    def test_later_independence(self):
        goal = "These are not independent schedules. Correction: each group runs independently."
        raw = 'PASS EXCEPTION "each group runs independently" "Groups use 4 and 8 sessions" "Team"'
        run = self.job(goal, STOCK, raw, files=FILES)
        self.assertEqual(formats(run)[0]["exception"], "source")
        self.assertTrue(run.artifacts())

    def test_detailed_prose_has_no_simple_cases(self):
        from pathlib import Path
        import json

        cases = json.loads(
            (
                Path(__file__).resolve().parents[1]
                / "plans/allocation/verdict-fresh/observations.json"
            ).read_bytes()
        )["cases"]
        case = cases[2]
        archived = next(c["reply"] for c in case["run"]["calls"] if c["role"] == "solve")
        self.assertIn("Base rate $15/lunch", archived)
        for body in (
            archived,
            "Base rate $15/lunch or Case A (60 lunches)",
            "First $15 per lunch or Second $12 per lunch",
            "If pooled 60 lunches. Otherwise $540.",
            "First $12 or second £15.",
        ):
            run = self.job(
                case["prompt"], body, "FAIL unsupported", documents=DocumentOptions(context=32768)
            )
            self.assertEqual(formats(run)[0]["scope"], "basis")
            self.assertNotIn("PASS CASES", prompt(sends(run)[1]))
