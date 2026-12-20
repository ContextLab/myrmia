"""Check the requested quantity and complete initial approvals through the client."""

from pathlib import Path
import tempfile
import json
from myrmia import final_text, DocumentOptions
from tests.test_answer_checks import LinkedChat, CLEAR, QUESTION
from tests.test_linked_results import TABLE, PRICE, GOOD
from tests.test_rechecks import sends
from tests.test_support import prompt
from tests.test_resolution import GOAL

BASIS = 'PASS BASIS "once for the entire order" "One addition covers all groups" "32"'
CASES = 'PASS CASES "Shared 32" "Separate 36" "Shared 32"'
EXCEPTION = 'PASS EXCEPTION "independent schedules" "Groups run 4 and 8 sessions"'
ONLY = "Use the file to prepare a Markdown table. Just the table, please."


class Results(LinkedChat):
    def test_scoped(self):
        for goal, answer, text in [
            (CLEAR, "32", BASIS),
            (QUESTION, "Shared 32 or Separate 36", CASES),
            (CLEAR + " " + GOAL, TABLE, EXCEPTION + BASIS[4:-4] + '"Team"'),
        ]:
            with self.subTest(text=text):
                run = self.job(goal, answer, text)
                self.assertEqual(run.status, "completed", run.snapshot()["run"])
                self.assertEqual(run.artifacts()[0].read_text(), answer)
                expected = (
                    "PASS CASES"
                    if text == CASES
                    else ("PASS EXCEPTION" if text.startswith("PASS EXCEPTION") else "PASS BASIS")
                )
                self.assertIn(expected, prompt(sends(run)[1]))
                self.assertEqual(
                    [e["detail"]["evidence"] for e in run.events() if e["type"] == "check"], [text]
                )

    def test_invalid(self):
        for text in (
            BASIS + " FAIL wrong",
            BASIS + ' "32"',
            BASIS + "\n" + BASIS,
            BASIS[:-4],
            BASIS.replace("order", "book"),
            BASIS.replace("32", "3"),
            BASIS.replace('order"', 'order"\n'),
            BASIS.replace("covers", '"covers"'),
            BASIS.replace("32", "31"),
            BASIS.replace(" BASIS ", " EXCEPTION "),
        ):
            with self.subTest(text=text):
                run = self.job(CLEAR, "32", text)
                self.assertFalse(run.artifacts())
        run = self.job(
            QUESTION, "Shared 32 or Separate 36", CASES.replace("Separate 36", "Separate 3")
        )
        self.assertFalse(run.artifacts())

    def test_diagnostic(self):
        run = self.job(
            CLEAR, "32", 'BASIS "first line" "one two three"\n' + BASIS[5:-5] + '\nPASS "32"'
        )
        self.assertIn("Multiple evidence", run.snapshot()["run"]["error"])

    def test_maxima(self):
        for source, quote, ok in [
            (GOAL, "independent schedules", True),
            ("The teams have 4 sessions and 8 sessions.", "4 sessions and 8 sessions", True),
            ("Teams have non-independent schedules.", "independent schedules", False),
            (
                "They do not use the suggested 4.0 hours or independent schedules.",
                "independent schedules",
                False,
            ),
            (
                "An average of 4.0 hours. Teams have independent schedules.",
                "independent schedules",
                True,
            ),
            ("These are not independent schedules.", "independent schedules", False),
            ("These are not\nindependent schedules.", "independent schedules", False),
            ("Keep separate inventory records.", "separate inventory records", False),
            (
                "Each team runs its own visits independently.",
                "runs its own visits independently",
                True,
            ),
            ("Teams have 4 sessions and 8 sessions available.", "4 sessions and 8 sessions", False),
            ("No separate groups are allowed.", "separate groups", False),
            (
                "They have 4 units and 8 units per session.",
                "4 units and 8 units per session",
                False,
            ),
            ("Stock has 12 units.", "Stock has 12 units", False),
        ]:
            with self.subTest(source=source):
                text = EXCEPTION.replace("independent schedules", quote) + ' "Team"'
                run = self.job(source, TABLE, text)
                self.assertEqual(bool(run.artifacts()), ok, run.snapshot()["run"])
                self.assertIn("16-4*2=8", prompt(sends(run)[1]))
                self.assertIn("PASS EXCEPTION", prompt(sends(run)[1]))
        run = self.job(GOAL, TABLE, "FAIL use a common count", TABLE, EXCEPTION + ' "Team"')
        self.assertFalse(run.artifacts())

    def test_table(self):
        goal = "Build a Markdown table. Just the table, please."
        for body in ("Before.\n" + GOOD, GOOD + "\n\nAfter."):
            run = self.job(goal, body, 'PASS "Team"', GOOD, 'PASS\n1 FIXED "Team"')
            self.assertEqual(run.artifacts()[0].read_text(), GOOD)
            self.assertIn("table only", prompt(sends(run)[0]))
            self.assertEqual(len(sends(run)), 4)
        for text in (
            "If requested give a Markdown table. Just the table, please.",
            "Example: Give a Markdown table. Just the table, please.",
            "Give a Markdown table and a brief note. Just the table.",
            "Give me a Markdown table. Include one sentence explaining it. Just the table, please.",
            "Give a Markdown table and a summary. Just the table, please.",
            "Use a Markdown table. For part 1, just the table.",
            'Give a Markdown table. "Just the table, please."',
        ):
            self.assertNotIn("table_only", final_text.policy([("goal", text)]))
        self.assertNotIn(
            "table_only", final_text.policy([("goal", ONLY), ("guidance-1", "Include notes")])
        )
        self.assertNotIn("table_only", final_text.policy([("goal", ONLY)], version=2))

    def test_grouped_counts(self):
        table = TABLE.replace("12", "1200").replace("16", "1600")
        run = self.job(
            "Teams have 1,400 sessions and 1,800 sessions.",
            table,
            'PASS EXCEPTION "1,400 sessions and 1,800 sessions" "They need 400 and 800 sessions." "Team"',
        )
        self.assertFalse(run.artifacts())

        for actual, ok in (("1,400", False), ("400", True)):
            run = self.job(
                f"We do not have 400 sessions and 800 sessions. We have {actual} sessions and 800 sessions.",
                table,
                'PASS EXCEPTION "400 sessions and 800 sessions" "They need 400 and 800 sessions." "Team"',
            )
            self.assertEqual(bool(run.artifacts()), ok)

    def test_multirow_maxima(self):
        from myrmia.table_checks import finding

        table = TABLE + "\n|C|7|3|1|"
        hint, rule = finding(table, modern=True)
        self.assertIn("12-2*3=6", hint)
        self.assertEqual(rule["numbers"], ["4", "8"])
        self.assertIsNone(finding(table.replace("|7|", "|1,007|"), modern=True))

    def test_paged_denial(self):
        with tempfile.TemporaryDirectory() as d:
            for clause, trim, ok in (
                ("These are not ", 0, False),
                ("They do not use 4.0 hours or ", 13, False),
                ("These are ", 12, True),
            ):
                prefix = "Filler. " * 1800 + clause
                Path(d, "schedule.txt").write_text(
                    prefix + "independent schedules. " + "Text. " * 3000
                )
                offset = len(prefix) - trim
                run = self.job(
                    "Show remaining stock.",
                    'MYRMIA {"read":0,"offset":18000}',
                    TABLE,
                    f'MYRMIA {{"read":0,"offset":{offset}}}',
                    EXCEPTION + ' "Team"',
                    project=d,
                    documents=DocumentOptions(context=9600),
                    calls=6,
                )
                self.assertIn("independent schedules", str(sends(run)[-1]["payload"]))
                self.assertEqual(bool(run.artifacts()), ok, run.snapshot()["run"])

    def test_quote_escapes(self):
        text = BASIS.removesuffix('"32"') + json.dumps('Total "32"')
        run = self.job(CLEAR, 'Total "32"', text)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_price(self):
        text = 'PASS EXCEPTION "discount of twenty" "Credit reduces 60 to 40" "Product"'
        run = self.job(ONLY, PRICE, text, files={"a.txt": "Apply a discount of twenty."})
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertIn("PASS EXCEPTION", prompt(sends(run)[1]))
        run = self.job(ONLY, PRICE, text)
        self.assertFalse(run.artifacts())
