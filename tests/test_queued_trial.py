"""Exercise the observer on an unrelated synthetic request with no model service."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from benchmarks import queued_trial as trial
from tests.test_file_sets import tool
from tests.test_models import reply


class Observation(unittest.TestCase):
    def test_capture(self):
        self.capture(False)

    def test_earlier_grammar(self):
        self.capture(True)

    def capture(self, repair):
        with TemporaryDirectory() as name:
            root = Path(name).resolve()
            case = root / "inputs"
            (case / "project").mkdir(parents=True)
            (case / "project" / "source.txt").write_bytes(b"two\r\n")
            request = "Read source.txt. Write foo/report.md and totals.csv.\n"
            values = {"foo/report.md": "Some numbers", "totals.csv": "total,amount"}
            plan = dict(
                title="Report",
                instructions="Check the total.",
                check="Verify amounts.",
                subtasks=[],
            )
            traffic = [
                reply(json.dumps(plan)),
                reply(tools=[tool(k, k, v) for k, v in values.items()]),
                reply(None),
                reply("PASS " + json.dumps(values)),
            ]
            if repair:
                traffic[1:1] = [
                    reply(tools=[tool(k, k, "Initial") for k in values]),
                    reply(None),
                    reply("FAIL\nIncorrect totals."),
                ]
            calls = 7 if repair else 4
            responses = [
                dict(
                    r,
                    model=trial.MODEL,
                    usage=dict(prompt_tokens=42, completion_tokens=23, total_tokens=65),
                )
                for r in traffic
            ]
            metadata = dict(models=[dict(name=trial.MODEL, context_length=262144)])
            with (
                patch.object(trial, "SECOND" if repair else "CASE", trial.files(case)),
                patch("myrmia.documents._get_json", return_value=metadata),
                patch("myrmia.workers.openai_compat._post_json", side_effect=responses) as send,
            ):
                with trial.Client(root / "state") as client:
                    worker = client.add_worker(trial.MODEL, endpoint=trial.ENDPOINT)
                    first = trial.observe(client, root, case, worker, request)
                    before = trial.snapshot(
                        client, root, "before", trial.SECOND if repair else None
                    )
                with trial.Client(root / "state") as client:
                    after = trial.snapshot(client, root, "after", trial.SECOND if repair else None)
                self.assertEqual(send.call_count, calls)
                self.assertEqual(first["status"], "completed")
                self.assertEqual(before[2], after[2])
                for trace, usage, data in (before, after):
                    self.assertEqual(trace["run_id"], first["id"])
                    self.assertTrue(trial.check_delivery(trace, data))
                    self.assertEqual(
                        trial.audit(trace, usage, worker, request)["dispatched"], calls
                    )
                    bindings = [e["data"] for e in trace["events"] if e["kind"] == "file_review"]
                    self.assertEqual(len(bindings), 2 if repair else 1)
                    with patch.dict(bindings[0]):
                        bindings[0].pop("grammar")
                        with self.assertRaises((AssertionError, KeyError)):
                            trial.audit(trace, usage, worker, request)
                    with (
                        patch.dict(
                            trace, events=[e for e in trace["events"] if e["kind"] != "file_set"]
                        ),
                        self.assertRaises(AssertionError),
                    ):
                        trial.check_delivery(trace, data)
                    final = next(e for e in reversed(trace["events"]) if e["kind"] == "receive")
                    with (
                        patch.dict(final["data"]["role"], task="unrelated"),
                        self.assertRaises(AssertionError),
                    ):
                        trial.check_delivery(trace, data)
                    selected = next(e["data"] for e in trace["events"] if e["kind"] == "selected")
                    with (
                        patch.dict(selected, reasoning="medium"),
                        self.assertRaises(AssertionError),
                    ):
                        trial.audit(trace, usage, worker, request)

                write = next(e["data"] for e in trace["events"] if e["kind"] == "tool_result")
                for key, value in (("call", "missing"), ("tool_call_id", "missing")):
                    with patch.dict(write, {key: value}), self.assertRaises(AssertionError):
                        trial.check_delivery(trace, data)
                receipts = [e["data"] for e in trace["events"] if e["kind"] == "receive"]
                a, b = receipts[0]["call"], receipts[-1]["call"]
                with (
                    patch.dict(receipts[0], call=b),
                    patch.dict(receipts[-1], call=a),
                    self.assertRaises(AssertionError),
                ):
                    trial.audit(trace, usage, worker, request)
                with (
                    patch.dict(receipts[0], tools=[tool("read", "source.txt")]),
                    self.assertRaisesRegex(ValueError, "execution receipts"),
                ):
                    trial.check_delivery(trace, data)
                # A review *request* does not constitute approval.
                trace["run_events"] = [e for e in trace["run_events"] if e["type"] != "check"]
                with self.assertRaises(ValueError):
                    trial.check_delivery(trace, data)
                with self.assertRaises(AssertionError):
                    trial.audit(trace, usage, worker, request.rstrip())
                self.assertEqual(json.loads((root / "first.json").read_text()), first)

    def test_stop_before_run(self):
        with TemporaryDirectory() as name:
            folder = Path(name).resolve()
            (folder / "project").mkdir()
            with trial.Client(folder / "state") as client, patch.object(trial, "CASE", {}):
                outcome = trial.observe(client, folder, folder, "missing", "Write a.md and b.csv.")
                self.assertEqual(outcome["status"], "exception")
                trace, _, data = trial.snapshot(client, folder, "initial")
                self.assertIsNone(trace["run_id"])
                self.assertFalse(data)
                self.assertFalse(trial.check_delivery(trace, data))

    def test_timeout_after_submit(self):
        with TemporaryDirectory() as name, patch.object(trial.Client, "submit_prompt") as submit:
            folder = Path(name)
            submit.return_value.id = "observed"
            submit.return_value.wait.side_effect = TimeoutError
            with trial.Client(folder / "state") as client:
                outcome = trial.observe(client, folder, folder, "fixture", "test")
            self.assertEqual(outcome["phase"], "wait")
            self.assertEqual(outcome["status"], "exception")
            self.assertEqual(json.loads((folder / "submit.json").read_bytes())["id"], "observed")
            self.assertEqual(outcome["id"], "observed")
