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
    def test_frozen_cases(self):
        for i, case in enumerate(
            [trial.CASE, trial.SECOND, trial.THIRD, trial.FOURTH, trial.FIFTH], 1
        ):
            self.assertEqual(trial.selection(case), (i, "medium" if i >= 3 else "auto"))
        with self.assertRaises(ValueError):
            trial.selection({})

    def test_eligibility(self):
        from benchmarks import directions

        root = Path(__file__).resolve().parents[1]
        with (
            TemporaryDirectory() as tmp,
            patch.object(trial, "command", return_value="frozen"),
            patch.object(directions, "PLAN", root / directions.PLAN),
        ):
            folder = Path(tmp)
            freeze = dict(
                candidate="frozen",
                original=directions.BASE,
                fresh=directions.FRESH,
                plan=trial.digest(directions.PLAN.read_bytes()),
                script=trial.digest(Path(directions.__file__).read_bytes()),
            )
            groups = {
                k: dict(
                    empty_ok=True,
                    preserved=True,
                    methods=dict(current=dict(exact=0), candidate=dict(exact=n, extras=0)),
                )
                for k, n in dict(development=29, replays=2, controls=10, fresh=18).items()
            }
            trial.save(folder / "freeze.json", freeze)
            link = trial.digest((folder / "freeze.json").read_bytes())
            trial.save(folder / "results.json", dict(freeze=link, groups=groups, passed=True))
            self.assertEqual(trial.eligibility(folder, "frozen")["plan"], freeze["plan"])
            with self.assertRaises(ValueError):
                trial.eligibility(folder, "other")
            with self.assertRaises(ValueError):
                trial.eligibility(None, "frozen")
            (folder / "results.json").write_text(
                json.dumps(dict(freeze="different", groups=groups, passed=True))
            )
            with self.assertRaises(ValueError):
                trial.eligibility(folder, "frozen")
            groups["fresh"]["preserved"] = False
            (folder / "results.json").write_text(
                json.dumps(dict(freeze=link, groups=groups, passed=False))
            )
            with self.assertRaises(ValueError):
                trial.eligibility(folder, "frozen")

    def test_capture(self):
        self.capture(False)

    def test_earlier_grammar(self):
        self.capture(True)

    def test_medium(self):
        self.capture(False, medium=True)
        self.capture(True, medium=True)

    def capture(self, repair, medium=False):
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
            if medium:
                for row in responses[3::3]:
                    row["choices"][0]["message"].update(role="assistant", reasoning="private")
                for index in reversed(range(3, len(responses), 3)):
                    responses.insert(
                        index,
                        dict(
                            responses[index],
                            choices=[
                                dict(
                                    message=dict(
                                        role="assistant",
                                        content='MYRMIA {"read":0}',
                                        reasoning="private",
                                    ),
                                    finish_reason="stop",
                                )
                            ],
                        ),
                    )
                    calls += 1
            metadata = dict(models=[dict(name=trial.MODEL, context_length=262144)])
            with (
                patch.object(
                    trial,
                    "THIRD" if medium else ("SECOND" if repair else "CASE"),
                    trial.files(case),
                ),
                patch("myrmia.documents._get_json", return_value=metadata),
                patch("myrmia.workers.openai_compat._get_json", return_value=metadata),
                patch("myrmia.workers.openai_compat._post_json", side_effect=responses) as send,
            ):
                with trial.Client(root / "state") as client:
                    worker = client.add_worker(
                        trial.MODEL, endpoint=trial.ENDPOINT, reasoning="medium" if medium else None
                    )
                    first = trial.observe(client, root, case, worker, request)
                    before = trial.snapshot(
                        client,
                        root,
                        "before",
                        trial.THIRD if medium else (trial.SECOND if repair else None),
                    )
                with trial.Client(root / "state") as client:
                    after = trial.snapshot(
                        client,
                        root,
                        "after",
                        trial.THIRD if medium else (trial.SECOND if repair else None),
                    )
                self.assertEqual(send.call_count, calls)
                self.assertEqual(first["status"], "completed")
                self.assertEqual(before[2], after[2])
                if medium:
                    seen = trial.observations(before)
                    self.assertTrue(seen["grouped"])
                    self.assertEqual(seen["dispatched"], calls)
                    self.assertIn("medium", seen["effort"])

                    def rows(kind):
                        return [e["data"] for e in before[0]["events"] if e["kind"] == kind]

                    with self.assertRaisesRegex(AssertionError, "No grouped review dispatched"):
                        trial.check_medium(rows, rows("send")[:1], before[0])
                    with (
                        patch.dict(rows("send")[-1]["payload"], reasoning_effort="none"),
                        self.assertRaises(AssertionError),
                    ):
                        trial.check_medium(rows, rows("send"), before[0])
                    with patch.dict(rows("send")[-1]["payload"], reasoning_effort="none"):
                        separate = trial.assess(before, worker, request, True)
                        self.assertEqual(separate["accounting"]["dispatched"], calls)
                        self.assertTrue(separate["delivery"])
                        self.assertNotIn("treatment", separate)
                        self.assertIn("Wrong grouped review effort", separate["errors"][0])
                    with patch.object(trial, "command", side_effect=["revision", ""]):
                        checks = trial.evidence(
                            case,
                            worker,
                            request,
                            before,
                            after,
                            dict(case=trial.THIRD, head="revision"),
                        )
                    self.assertTrue(checks["delivery"])
                    self.assertEqual(checks["errors"], [])
                    with (
                        patch.dict(rows("send")[-1]["payload"], reasoning_effort="none"),
                        patch.object(trial, "command", side_effect=["revision", ""]),
                    ):
                        bad = trial.evidence(
                            case,
                            worker,
                            request,
                            before,
                            after,
                            dict(case=trial.THIRD, head="revision"),
                        )
                    self.assertFalse(bad["comparison"]["trace"])
                    self.assertIn("Mismatch: trace", bad["errors"])
                    self.assertIn("initial: treatment", str(bad["errors"]))
                    self.assertTrue(bad["reopened"]["treatment"])
                    self.assertTrue(bad["delivery"])
                    self.assertEqual(bad["ledger"]["dispatched"], calls)
                    with (
                        patch.dict(
                            before[0],
                            events=[e for e in before[0]["events"] if e["kind"] != "workspace"],
                        ),
                        self.assertRaises(AssertionError),
                    ):
                        trial.audit(before[0], before[1], worker, request, medium=True)
                for trace, usage, data in (before, after):
                    self.assertEqual(trace["run_id"], first["id"])
                    self.assertTrue(trial.check_delivery(trace, data))
                    self.assertEqual(
                        trial.audit(trace, usage, worker, request, medium=medium)["dispatched"],
                        calls,
                    )
                    if medium:
                        reviews = [
                            e["data"]
                            for e in trace["events"]
                            if e["kind"] == "receive" and e["data"]["role"]["kind"] == "verify"
                        ]
                        for row in reviews:
                            with (
                                patch.dict(row, separate_reasoning=False),
                                self.assertRaises(AssertionError),
                            ):
                                trial.audit(trace, usage, worker, request, medium=True)
                    bindings = [e["data"] for e in trace["events"] if e["kind"] == "file_review"]
                    self.assertEqual(len(bindings), 2 if repair else 1)
                    with patch.dict(bindings[0]):
                        bindings[0].pop("grammar")
                        with self.assertRaises((AssertionError, KeyError)):
                            trial.audit(trace, usage, worker, request, medium=medium)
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
                        patch.dict(selected, reasoning="auto" if medium else "medium"),
                        self.assertRaises(AssertionError),
                    ):
                        trial.audit(trace, usage, worker, request, medium=medium)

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
                    trial.audit(trace, usage, worker, request, medium=medium)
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
                    trial.audit(trace, usage, worker, request.rstrip(), medium=medium)
                self.assertEqual(json.loads((root / "first.json").read_text()), first)

    def test_stop_before_run(self):
        with TemporaryDirectory() as name:
            folder = Path(name).resolve()
            (folder / "project").mkdir()
            with trial.Client(folder / "state") as client, patch.object(trial, "CASE", {}):
                outcome = trial.observe(client, folder, folder, "missing", "Write a.md and b.csv.")
                self.assertEqual(outcome["status"], "exception")
                trace, usage, data = trial.snapshot(client, folder, "initial")
                seen = trial.assess((trace, usage, data), "missing", trace["request"]["goal"], True)
                self.assertIn("Missing grouped file route", str(seen["errors"]))
                self.assertEqual(seen["dispatched"], 0)
                self.assertEqual(seen["current_files"], {})
                self.assertIsNone(trace["run_id"])
                self.assertFalse(data)
                self.assertFalse(trial.check_delivery(trace, data))

    def test_single_file_despite_requested_set(self):
        # Never use a real inference lease for the mock endpoint.
        with TemporaryDirectory() as name, patch.dict("os.environ", HOME=name):
            folder = Path(name).resolve()
            with (
                trial.Client(folder / "state") as client,
                patch.object(trial, "CASE", {}),
                patch(
                    "myrmia.workers.openai_compat._post_json",
                    side_effect=[dict(reply(x), model="mock") for x in ["abc", "PASS"]],
                ),
            ):
                worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
                run = client.submit_prompt(
                    "Save a.csv.", worker=worker, sole_model=True, plan=False, max_calls=2
                ).wait(5)
                self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
                capture = trial.snapshot(client, folder, "initial")
                seen = trial.assess(capture, worker, "Save a.csv.", True)
                self.assertIn("Missing grouped file route", str(seen["errors"]))
                self.assertEqual(seen["current_files"], {"a.csv": trial.digest(b"abc")})
                self.assertEqual(seen["dispatched"], seen["receipts"])
                self.assertFalse(seen["grouped"])
                with self.assertRaises(AssertionError):
                    trial.check_delivery(capture[0], capture[2])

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
