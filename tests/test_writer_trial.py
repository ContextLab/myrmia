"""Exercise the experiment observer without reading or issuing a scored case."""

import json
from unittest import TestCase
from unittest.mock import Mock

from myrmia.admission import NotSent
from benchmarks.writer_trial import Observe


class WriterObserver(TestCase):
    def test_command_and_reply_unchanged(self):
        payload = {"messages": [dict(role="user", content="List the primary colors.")]}
        reply = dict(
            choices=[
                dict(
                    message=dict(role="assistant", content="blue", reasoning_content="omitted"),
                    finish_reason="stop",
                )
            ],
            model="mock",
            usage=dict(prompt_tokens=11, completion_tokens=1),
        )
        post = Mock(return_value=reply)
        wire = Observe(post)
        for send in (post, wire):
            self.assertIs(send("local", payload, timeout=3), reply)
        self.assertEqual(post.call_args_list[0], post.call_args_list[1])
        payload["messages"].clear()
        self.assertEqual(wire.records[0]["payload"]["messages"][0]["role"], "user")
        self.assertNotIn("omitted", json.dumps(wire.records))
        self.assertEqual(wire.records[0]["content"], "blue")

    def test_private_or_malformed_does_not_replace_return_value(self):
        for message in [
            None,
            dict(role="assistant", content="<think>omitted</think>"),
            dict(role="assistant", content=r"\u003cthink\u003eomitted"),
            dict(role="assistant", content="<analysis>omitted</analysis>"),
            dict(role="assistant", content=[dict(type="analysis", text="omitted")]),
        ]:
            reply = dict(
                choices=[dict(message=message, finish_reason="stop")], model="mock", usage={}
            )
            wire = Observe(Mock(return_value=reply))
            self.assertIs(wire("local", {}), reply)
            self.assertIn("capture_error", wire.records[0])
            self.assertNotIn("omitted", json.dumps(wire.records))

    def test_failure_and_cancellation(self):
        for failure in (NotSent("cancelled"), TimeoutError("pending")):
            post = Mock(side_effect=failure)
            wire = Observe(post)
            for send in (post, wire):
                with self.assertRaises(type(failure)) as err:
                    send("local", {}, timeout=1)
                self.assertIs(err.exception, failure)
            self.assertEqual(post.call_args_list[0], post.call_args_list[1])
            self.assertEqual(wire.records[0]["error"], type(failure).__name__)

    def test_snapshot_keeps_rejected_and_published_versions(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from benchmarks.writer_trial import snapshot
        from myrmia import Client
        from tests.test_models import reply

        for verdict, published in [('FAIL "wrong color"', False), ('PASS "blue"', True)]:
            with (
                self.subTest(verdict=verdict),
                TemporaryDirectory() as root,
                patch("myrmia.documents._get_json", return_value={}),
                patch("myrmia.workers.openai_compat._get_json", return_value={}),
                patch(
                    "myrmia.workers.openai_compat._post_json",
                    side_effect=[reply("blue"), reply(verdict)],
                ),
            ):
                with Client(root, repair_limit=0) as c:
                    worker = c.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
                    c.submit_prompt("Save the color as hue.txt.", worker=worker, plan=False).wait(5)
                    sample = snapshot(c)
                    self.assertEqual(len(sample["versions"]), 1 + int(published))
                    self.assertEqual(set(sample["versions"].values()), {"blue"})
                    self.assertEqual(sample["hashes"].keys(), sample["versions"].keys())
                    self.assertEqual(bool(sample["outputs"]), published)
                with Client(root) as c:
                    self.assertEqual(snapshot(c), sample)

    def test_truncated_reply_is_observed_and_charged(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from unittest.mock import patch
        from myrmia import Client
        from benchmarks.writer_trial import check, snapshot, write

        def result(content, finish):
            return dict(
                model="mock",
                usage=dict(prompt_tokens=123, completion_tokens=9, total_tokens=132),
                choices=[
                    dict(message=dict(role="assistant", content=content), finish_reason=finish)
                ],
            )

        draft = json.dumps(
            dict(
                title="Sample", instructions="Read the paint code", check="Check color", subtasks=[]
            )
        )
        wire = Observe(Mock(side_effect=[result(draft, "stop"), result("blu", "length")]))
        case = dict(prompt="Write color.txt with the word blue.", files={})
        service = SimpleNamespace(ENDPOINT="http://127.0.0.1:18543/v1", MODEL="mock")
        with (
            TemporaryDirectory() as tmp,
            patch("myrmia.documents._get_json", return_value={}),
            patch("myrmia.workers.openai_compat._get_json", return_value={}),
            patch("myrmia.workers.openai_compat._post_json", wire),
        ):
            root = Path(tmp)
            with Client(root / "state", repair_limit=0) as c:
                worker = c.add_worker(service.MODEL, endpoint=service.ENDPOINT)
                run = c.submit_prompt(case["prompt"], worker=worker, sole_model=True).wait(5)
                write(root / "first.json", snapshot(c))
                write(root / "operator.json", dict(id=run.id, status=run.status))
                write(root / "adapter.json", wire.records)
                self.assertEqual(run.status, "failed")
            with Client(root / "state") as c:
                write(root / "reopen.json", snapshot(c))
            self.assertEqual(check(root, case, service), 2)
