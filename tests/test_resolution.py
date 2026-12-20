"""Exercise the disputed arithmetic protocol through live submission and recovery paths."""

from unittest.mock import patch

from myrmia import DocumentOptions, review_history
from tests.test_answer_checks import BASIS, CLEAR, LinkedChat
from tests.test_linked_results import GOOD, PRICE, TABLE
from tests.test_rechecks import sends
from tests.test_support import prompt

GOAL = "Compare teams. The groups have independent schedules."
SOURCE = "The groups have independent schedules."
EXCEPTION = 'EXCEPTION "independent schedules" "The teams can use 4 and 8 different sessions."\n'
CREDIT = 'EXCEPTION "discount of twenty" "The discount cuts 60 to 40."\n'


class Resolution(LinkedChat):
    def test_all_four_routes(self):
        for scope in (False, True):
            for recheck in (False, True):
                goal = CLEAR + " " + SOURCE if scope else GOAL
                old = (TABLE, "FAIL include labels") if recheck else ()
                answer = TABLE + "\nSeparate groups."
                approval = (
                    EXCEPTION
                    + (BASIS if scope else "")
                    + ('PASS\n1 FIXED "Separate groups."' if recheck else 'PASS "Team"')
                )
                with self.subTest(scope=scope, recheck=recheck):
                    run = self.job(goal, *old, answer, approval)
                    review = sends(run)[-1]
                    self.assertEqual(review["arithmetic"], "included")
                    self.assertIn("goal", review["basis_sources"]["instructions"])
                    self.assertIn("EXCEPTION", prompt(review))
                    self.assertEqual("BASIS" in prompt(review), scope)
                    self.assertEqual("1 FIXED" in prompt(review), recheck)
                    self.assertEqual(run.artifacts()[0].read_text(), answer)
                    self.assertEqual(
                        [e["detail"]["evidence"] for e in run.events() if e["type"] == "check"][-1],
                        approval,
                    )

    def test_source_and_numbers(self):
        attachment = {"memo.txt": "Apply a discount of twenty to each subtotal."}
        valid = CREDIT + 'PASS "Product"'
        run = self.job("Calculate charges.", PRICE, valid, files=attachment)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        for bad in (
            'PASS "Product"',
            valid.replace("discount of twenty", "Unit price"),
            valid.replace("discount of twenty", "Check table columns"),
            valid.replace("60", "160"),
            valid.replace("40", "40.1"),
            valid.replace("40", "40e3"),
            valid.replace("40", "400"),
            valid.replace("60", "-60"),
            valid.replace("60", "−60"),
            valid.replace("60", "60\u202f000"),
            valid.replace("60", "60\u2009000"),
            valid.replace("60", "60 000"),
            valid.replace("60", "60’000"),
            valid.replace("Product", "absent"),
            CREDIT + valid,
            CREDIT + "FAIL fix the subtotal",
            "FAIL fix\n" + valid,
            "FAIL fix\n" + CREDIT,
            "FAIL " + CREDIT.lower(),
            valid + "\nFAIL no",
            CREDIT + "PASS",
            CREDIT + 'PASS\n"Product"',
            CREDIT + 'PASS "Product" "Product"',
            valid.replace("60", "item60"),
            valid.replace("40", "40th"),
        ):
            with self.subTest(reply=bad):
                run = self.job("Calculate charges.", PRICE, bad, files=attachment)
                self.assertFalse(run.artifacts())
                self.assertEqual(run.snapshot()["run"]["calls_made"], 2)
                self.assertIsNone(
                    [e["detail"]["passed"] for e in run.events() if e["type"] == "check"][-1]
                )

    def test_feedback_with_quoted_exception(self):
        run = self.job(
            "Calculate charges.",
            PRICE,
            'FAIL The exception "bulk discount" does not apply. Restore the 60 subtotal.',
            PRICE.replace("|40|", "|60|"),
            'PASS\n1 FIXED "20|60"',
        )
        self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_partial_price(self):
        run = self.job(
            "Apply a discount of 200.", PRICE, CREDIT.replace("twenty", "20") + 'PASS "Product"'
        )
        self.assertFalse(run.artifacts())

    def test_partial_group_in_source(self):
        run = self.job(
            "Apply a discount of 20\u202f000.",
            PRICE,
            CREDIT.replace("twenty", "20") + 'PASS "Product"',
        )
        self.assertFalse(run.artifacts())

    def test_repaired_discrepancy(self):
        run = self.job(
            "Both teams run four sessions.",
            TABLE,
            "FAIL Recompute the second remainder for four sessions.\nException applies to the first row only.",
            GOOD,
            'PASS\n1 FIXED "16|2|8"',
        )
        self.assertEqual(run.artifacts()[0].read_text(), GOOD)
        self.assertIn("EXCEPTION", prompt(sends(run)[1]))
        self.assertNotIn("EXCEPTION", prompt(sends(run)[-1]))

    def test_history_still_required(self):
        for text in (
            EXCEPTION + 'PASS "Team"',
            EXCEPTION + 'PASS\n1 FIXED "absent"',
            'PASS\n1 FIXED "Team"',
        ):
            run = self.job(GOAL, TABLE, "FAIL clarify", TABLE, text)
            self.assertFalse(run.artifacts())

    def test_fitted_source_and_no_room(self):
        for n in (190, 345):
            body = "Extra " * n + "\n" + TABLE
            run = self.job(
                GOAL, body, EXCEPTION + 'PASS "Team"', documents=DocumentOptions(context=4096)
            )
            review = sends(run)[-1]
            self.assertIn("goal", review["basis_sources"]["instructions"])
            self.assertTrue(
                any(e["kind"] == "compact_review" for e in run.submission_trace()["events"])
            )
            self.assertIn("One line per record.", prompt(review))
            self.assertEqual(review["arithmetic"], "included" if n == 190 else "no_room")
            self.assertEqual(bool(run.artifacts()), n == 190)

    def test_legacy_approval(self):
        real = review_history.history

        def historical(*args):
            state = real(*args)
            for contract in state[2].values():
                contract.pop("resolution", None)
            return state

        with (
            patch("myrmia.final_text.CURRENT", 2),
            patch.object(review_history, "history", historical),
        ):
            run = self.job(GOAL, TABLE, 'PASS "Team"')
        self.assertEqual(run.artifacts()[0].read_text(), TABLE)

    def test_source_must_be_visible(self):
        from pathlib import Path
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            Path(d, "discount.txt").write_text(
                "data " * 2200 + "discount of twenty" + " data" * 3000
            )
            for offset, success in ((16000, False), (10999, True)):
                run = self.job(
                    "Calculate the charges.",
                    'MYRMIA {"read":0,"offset":16000}',
                    PRICE,
                    f'MYRMIA {{"read":0,"offset":{offset}}}',
                    CREDIT + 'PASS "Product"',
                    project=d,
                    documents=DocumentOptions(context=9600),
                    calls=6,
                )
                self.assertEqual(bool(run.artifacts()), success, run.snapshot()["run"])
                self.assertEqual("discount of twenty" in str(sends(run)[-1]["payload"]), success)

    def test_unknown_rule_and_final_omission(self):
        real = review_history.history

        def unknown(*args):
            state = real(*args)
            for contract in state[2].values():
                if rule := contract.get("resolution"):
                    rule["version"] = 999
            return state

        with patch.object(review_history, "history", unknown):
            run = self.job(GOAL, TABLE, EXCEPTION + 'PASS "Team"')
        self.assertFalse(run.artifacts())
        self.assertIn("Unknown resolution", run.snapshot()["run"]["error"])

        from myrmia import table_checks

        attach = table_checks.attach

        def omit_last(payload, hint, room):
            return attach(payload, hint, room if len(payload["messages"]) == 1 else 0)

        with patch.object(table_checks, "attach", omit_last):
            run = self.job(GOAL, TABLE, 'MYRMIA {"notes":0}', EXCEPTION + 'PASS "Team"')
        self.assertEqual([s["arithmetic"] for s in sends(run)[1:]], ["included", "no_room"])
        self.assertFalse(run.artifacts())

    def test_charged_resolution_recovery(self):
        import tempfile
        import subprocess
        import sys
        from myrmia import Client

        script = """
from contextlib import nullcontext
from unittest.mock import patch
import sys,os
from myrmia import Client
from tests.test_models import reply
from tests.test_resolution import GOAL, TABLE
from tests.test_evidence_links import PAIR,ARTS,BOOKS,STOCK
if sys.argv[2].startswith("PASS EXCEPTION ["):
    GOAL, TABLE=ARTS+" "+BOOKS,STOCK
c=Client(sys.argv[1])
wid=c.add_worker("local",endpoint="http://127.0.0.1:18623/v1")
c._controller._finish_check=lambda *args,**kwargs: os._exit(43)
with patch.object(c._store,"transport_slot",return_value=nullcontext()),patch("myrmia.documents._get_json",return_value={}),patch("myrmia.workers.openai_compat._post_json",side_effect=[reply(TABLE),reply(sys.argv[2])]):
    c.submit_prompt(GOAL,worker=wid,plan=False,max_calls=2).wait(6)
"""
        from tests.test_evidence_links import PAIR, links

        for prefix in (EXCEPTION, "PASS " + EXCEPTION.strip(), "", "PASS " + PAIR):
            with tempfile.TemporaryDirectory() as d:
                raw = prefix + (' "Team"' if prefix.startswith("PASS") else 'PASS "Team"')
                result = subprocess.run([sys.executable, "-c", script, d, raw], timeout=18)
                self.assertEqual(result.returncode, 43)
                with Client(d) as client:
                    run = client.run(client.submissions()[0]["run_id"]).wait(6)
                    self.assertEqual(bool(run.artifacts()), bool(prefix))
                    self.assertEqual(run.snapshot()["run"]["calls_made"], 2)
                    self.assertEqual(len([e for e in run.events() if e["type"] == "charge"]), 2)
                    self.assertEqual(sends(run)[-1]["arithmetic"], "included")
                    checks = [e["detail"] for e in run.events() if e["type"] == "check"]
                    self.assertEqual(len(checks), 1)
                    self.assertEqual(len(links(run)), int(prefix == "PASS " + PAIR))
                    if prefix:
                        self.assertEqual(checks[0]["evidence"], raw)
                    else:
                        self.assertIn("Unresolved discrepancy", checks[0]["evidence"])
        self.post.assert_not_called()
