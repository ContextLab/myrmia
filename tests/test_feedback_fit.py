"""Exercise repair handoffs and terminal instructions through an offline Client."""

from contextlib import nullcontext
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client
from myrmia.workers.openai_compat import _request_bytes
from tests.test_models import reply


class FeedbackFit(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "inputs"
        self.folder.mkdir()
        self.client = Client(Path(temp.name) / "state")
        self.addCleanup(self.client.close)
        self.worker = self.client.add_worker("offline", endpoint="http://127.0.0.1:18623/v1")

    def submit(self, goal, window, responses, *, blocked=False):
        with (
            patch.object(self.client._store, "transport_slot", return_value=nullcontext()),
            patch(
                "myrmia.documents._get_json",
                return_value=dict(
                    model_alias="offline", default_generation_settings=dict(n_ctx=window)
                ),
            ),
            patch("myrmia.workers.openai_compat._post_json", side_effect=responses),
        ):
            run = self.client.submit_prompt(
                goal, worker=self.worker, project=self.folder, max_calls=len(responses), plan=False
            ).wait(6)
        if blocked:
            self.assertEqual(run.status, "failed")
            self.assertIn("Complete review history cannot fit", run.snapshot()["run"]["error"])
            self.assertFalse(run.artifacts())
        else:
            self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        events = self.client.trace(self.client.submissions()[0]["id"])["events"]
        sends = [e["data"]["payload"] for e in events if e["kind"] == "send"]
        self.assertEqual(len(sends), len(responses) - int(blocked))
        return events, sends

    def repair(self, window):
        goal = "Explain the units in study.txt."
        (self.folder / "study.txt").write_text("Unit: mètres.")
        verdict = (
            "FAIL Fix length. "
            + ("Feedback example. " * 100)
            + "If these are yards the answer changes. "
            + ("Feedback example. " * 100)
            + "Check the final units."
        )
        events, sends = self.submit(
            goal,
            window,
            [
                reply('MYRMIA {"note":"Verify length."}'),
                reply("bad"),
                reply(verdict),
                reply("metres"),
                reply('PASS\n1 FIXED "metres"'),
            ],
            blocked=window == 4096,
        )
        if window > 4096:
            self.assertIn(verdict, sends[-1]["messages"][-1]["content"])
        payload = sends[3]
        prompt = payload["messages"][-1]["content"]
        for item in (
            goal,
            "Unit: mètres.",
            "Verify length.",
            "FAIL Fix length.",
            "Check the final units.",
        ):
            self.assertIn(item, prompt)
        self.assertGreaterEqual(payload["max_tokens"], 512)
        self.assertLessEqual(
            _request_bytes(payload["messages"], payload) + 144 + payload["max_tokens"], window
        )
        return verdict, prompt, [e for e in events if e["kind"] == "feedback_shortened"]

    def test_small_window_preserves_both_ends_and_marks_omission(self):
        verdict, prompt, cuts = self.repair(4096)
        self.assertNotIn(verdict, prompt)
        self.assertIn("Middle of review omitted", prompt)
        self.assertEqual(len(cuts), 1)
        self.assertGreater(cuts[0]["data"]["omitted_bytes"], 0)

    def test_larger_window_keeps_review_verbatim(self):
        verdict, prompt, cuts = self.repair(16384)
        self.assertIn(verdict, prompt)
        self.assertFalse(cuts)

    def test_required_read_precedes_terminal_instruction(self):
        (self.folder / "study.txt").write_text("x" * 5000 + "value=215")
        _, sends = self.submit(
            "Read study.txt at byte offset 5000 and return the value.",
            16384,
            [reply('MYRMIA {"read":0,"offset":5000}'), reply("215"), reply("PASS")],
        )
        self.assertNotIn("No spare calls", sends[0]["messages"][-1]["content"])
        self.assertIn("value=215", sends[1]["messages"][-1]["content"])
        self.assertIn("No spare calls", sends[2]["messages"][-1]["content"])

    def test_paged_repair_fits(self):
        from myrmia import DocumentOptions

        goal = "  Explain the units.   \r\n"
        with patch(
            "myrmia.workers.openai_compat._post_json",
            side_effect=[
                reply("bad"),
                reply("FAIL " + "x" * 3000 + " Check the units."),
                reply("correct"),
                reply("PASS"),
            ],
        ) as post:
            run = self.client.submit_prompt(
                goal,
                worker=self.worker,
                files={"study.txt": "units " + "a" * 780},
                documents=DocumentOptions(context=4096, evidence_fraction=0.6),
                plan=False,
                max_calls=4,
            ).wait(6)
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        for call in post.call_args_list:
            self.assertIn(goal, call.args[1]["messages"][-1]["content"])
        self.assertIn("Check the units.", post.call_args_list[2].args[1]["messages"][-1]["content"])

    def test_paged_repair_after_multiple_reads(self):
        from myrmia import DocumentOptions

        checks = iter(["FAIL " + "x" * 3000 + " Check the units.", "PASS"])

        def answer(url, payload, *args, **kwargs):
            return reply(
                next(checks)
                if "You are an acceptance checker" in payload["messages"][-1]["content"]
                else "short"
            )

        with patch("myrmia.workers.openai_compat._post_json", side_effect=answer) as post:
            run = self.client.submit_prompt(
                "  Explain the units.  \r\n",
                worker=self.worker,
                files={"study.txt": "units " + "a" * 3000},
                documents=DocumentOptions(context=4096, evidence_fraction=0.6),
                plan=False,
                max_calls=24,
            ).wait(8)
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        self.assertGreater(post.call_count, 4)
        self.assertIn(
            "Check the units.", post.call_args_list[-2].args[1]["messages"][-1]["content"]
        )
