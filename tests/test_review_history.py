"""Repair evidence must survive until the current answer has been checked."""

import tempfile
import unittest
from contextlib import nullcontext
from unittest.mock import patch

from myrmia import Client
from tests.test_models import reply


class HistoryTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.client = Client(root.name)
        self.addCleanup(self.client.close)
        self.wid = self.client.add_worker("local", endpoint="http://127.0.0.1:18623/v1")
        for p in (
            patch.object(self.client._store, "transport_slot", return_value=nullcontext()),
            patch("myrmia.documents._get_json", return_value={}),
            patch("myrmia.workers.openai_compat._post_json"),
        ):
            self.post = p.start()
            self.addCleanup(p.stop)

    def submit(self, *answers):
        self.post.side_effect = [reply(x) for x in answers]
        return self.client.submit_prompt(
            "Give the sum.", worker=self.wid, plan=False, max_calls=len(answers)
        ).wait(6)

    def test_verdict_wrappers(self):
        for verdict in (
            "**FAIL** Fix the total.",
            '{"result":"PASS","excerpt":"6"}',
            "PASS `6` with commentary",
            'PASS "6" followed by a caveat',
        ):
            with self.subTest(verdict=verdict):
                run = self.submit("6", verdict)
                self.assertFalse(run.artifacts())
                prompt = self.post.call_args.args[1]["messages"][-1]["content"]
                self.assertIn('PASS "exact excerpt" (JSON string)', prompt)
                self.assertIn("No wrappers, objects or commentary", prompt)
                self.assertIn("Keep Markdown", prompt)
                self.assertIn("No default guesses", prompt)

    def test_permitted_estimate(self):
        self.post.side_effect = [reply("About 6 assuming dry weather."), reply('PASS "About 6"')]
        run = self.client.submit_prompt(
            "Estimate hours. You may assume the weather.",
            worker=self.wid,
            plan=False,
            max_calls=2,
        ).wait(6)
        self.assertEqual(run.status, "completed")
        prompt = self.post.call_args.args[1]["messages"][-1]["content"]
        self.assertIn("permission to assume", prompt)
        self.assertIn("required result", prompt)
        self.assertIn("You may assume the weather.", prompt)

    def test_mixed_first_review(self):
        critique = "FAIL ASSUMPTION Missing units. 2 m or 2 cm changes scale. Also 1+1 is 2."
        run = self.submit("3 cm", critique, "2 m or 2 cm", 'PASS\n1 FIXED "2 m or 2 cm"')
        self.assertEqual(run.status, "completed")
        _, first, repair, recheck = [
            call.args[1]["messages"][-1]["content"] for call in self.post.call_args_list
        ]
        for prompt in (first, recheck):
            self.assertIn("rival", prompt)
            self.assertIn("FAIL ASSUMPTION", prompt)
            self.assertIn("outcomes", prompt)
            self.assertIn("other errors", prompt)
        for prompt in (repair, recheck):
            self.assertIn(critique, prompt)

    def test_lost_assumption(self):
        run = self.submit("5", "FAIL ASSUMPTION Which units?", "6", 'PASS "6"')
        self.assertEqual(run.status, "failed")
        self.assertFalse(run.artifacts())
        self.assertIn("Which units?", str(self.post.call_args))

    def test_conditional(self):
        run = self.submit(
            "5",
            "FAIL ASSUMPTION Which units?",
            "6 if cm, 60 if mm",
            'PASS\n1 FIXED "6 if cm, 60 if mm"',
        )
        self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_corrections_survive_another_failure(self):
        # The previous diagnostic included this qualification in ordinary prose.
        critique = (
            'FAIL Missing a destination. Note on interpretation: this treats "four tram rides" '
            "as exactly four `nextStop` hops with no line-transfer restriction."
        )
        run = self.submit("5", critique, "6", "FAIL Correct the total.", "7", 'PASS\n1 FIXED "7"')
        self.assertEqual(run.status, "failed")
        self.assertFalse(run.artifacts())
        self.assertEqual(self.post.call_count, 6)
        for call in self.post.call_args_list[-2:]:
            prompt = call.args[1]["messages"][-1]["content"]
            self.assertIn(critique, prompt)
            self.assertIn("FAIL Correct the total.", prompt)

    def test_wrong_advice_is_not_a_requirement(self):
        run = self.submit(
            "5",
            "FAIL Use dollars.",
            "six",
            "FAIL Say which units.",
            "6 cm",
            'PASS\n1 DISMISSED "6 cm"\n2 FIXED "6 cm"',
        )
        self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_initial_detection_and_limit(self):
        run = self.submit("6", 'PASS "6"')
        self.assertEqual(run.status, "completed")
        self.assertIn("FAIL ASSUMPTION", str(self.post.call_args))
        # A wrong semantic judgment can still pass without a recorded objection.
        self.assertEqual(self.post.call_count, 2)

    def test_resume(self):
        for note in ("Use kilograms.", ""):
            run = self.submit("5", "FAIL ASSUMPTION OLD_ISSUE")
            self.assertEqual(run.status, "failed")
            self.post.reset_mock()
            self.post.side_effect = [
                reply("6 kg"),
                reply('PASS "6 kg"' if note else 'PASS\n1 FIXED "6 kg"'),
            ]
            run.resume(note, max_calls=2).wait(5)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            self.assertEqual(self.post.call_count, 2)
            for call in self.post.call_args_list:
                self.assertEqual("OLD_ISSUE" in str(call), not note)
                if note:
                    self.assertIn(note, str(call))

    def test_disposition(self):
        from myrmia.review_history import disposition

        for text in [
            "PASS",
            'PASS "6"',
            'PASS\n2 FIXED "6"',
            'PASS\n1 FIXED "7"',
            'PASS\n1 FIXED "6" but no',
            'PASS\n1 FIXED "6"\nFAIL',
            'PASS\n1 FIXED "6"\n1 FIXED "6"',
            'PASS\n1 FIXED "."',
            'PASS\n1 FIXED ["6"]',
        ]:
            self.assertFalse(disposition(text, "6.", 1), text)

    def test_recovery_after_charged_review(self):
        import subprocess
        import sys
        from pathlib import Path

        code = """
import os,sys
from myrmia import Client
from tests.test_models import reply
from unittest.mock import patch
from contextlib import nullcontext
client=Client(sys.argv[1])
wid=client.add_worker("local",endpoint="http://127.0.0.1:18623/v1")
finish=client._controller._finish_check
def interrupt(*args,**kwargs):
    if client._store.get_attempt(args[2])["kind"]=="repair":
        os._exit(43)
    return finish(*args,**kwargs)
client._controller._finish_check=interrupt
with patch.object(client._store,"transport_slot",return_value=nullcontext()),patch("myrmia.documents._get_json",return_value={}),patch("myrmia.workers.openai_compat._post_json",side_effect=[reply("5"),reply("FAIL ASSUMPTION old"),reply("6 cm"),reply(sys.argv[2])]):
    client.submit_prompt("Give the sum.",worker=wid,plan=False,max_calls=4).wait(6)
"""
        for verdict, expected in [('PASS "6 cm"', "failed"), ('PASS\n1 FIXED "6 cm"', "completed")]:
            with tempfile.TemporaryDirectory() as d:
                process = subprocess.run(
                    [sys.executable, "-c", code, str(Path(d)), verdict], timeout=12
                )
                self.assertEqual(process.returncode, 43)
                with Client(d) as client:
                    run = client.run(client.submissions()[0]["run_id"]).wait(5)
                    self.assertEqual(run.status, expected, run.snapshot()["run"])
                    self.assertEqual(run.snapshot()["run"]["calls_made"], 4)
                    self.assertEqual(bool(run.artifacts()), expected == "completed")
        self.post.assert_not_called()

    def test_resume_with_guidance_drops_unclear_verdict(self):
        for verdict in ("PASS OLD_ISSUE", "inconclusive OLD_ISSUE"):
            run = self.submit("5", verdict)
            self.assertEqual(run.status, "failed")
            self.post.reset_mock()
            self.post.side_effect = [reply("6 kg"), reply('PASS "6 kg"')]
            run.resume("Now use kilograms.", max_calls=2).wait(5)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            self.assertNotIn("OLD_ISSUE", str(self.post.call_args_list))

    def test_no_unreviewed_assumption_truncation(self):
        from myrmia.review_history import fit
        from myrmia.submission import _fit_feedback

        with self.assertRaisesRegex(ValueError, "Required review"):
            fit(["FAIL ASSUMPTION " + "word " * 500], 500, checking=False, shorten=_fit_feedback)
