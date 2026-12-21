"""Regression tests for timing profiles and whole-verdict checks."""

from contextlib import nullcontext
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client, Job, allocation, resources, submission
from myrmia.controller import Controller
from myrmia.workers.openai_compat import _turn_kind
from tests.test_models import reply


class ServiceReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.client = Client(self.root / "state")
        self.addCleanup(self.client.close)
        self.model = "Qwen4-local.gguf"
        self.wid = self.client.add_worker(self.model, endpoint="http://127.0.0.1:18543/v1")
        self.store = self.client._store
        # Simulated interruptions must not quarantine a real service lane.
        slot = patch.object(self.store, "transport_slot", return_value=nullcontext())
        slot.start()
        self.addCleanup(slot.stop)
        self.worker = self.store.get_worker(self.wid)
        props = patch(
            "myrmia.documents._get_json",
            return_value=dict(
                model_alias=self.model, default_generation_settings=dict(n_ctx=32768)
            ),
        )
        props.start()
        self.addCleanup(props.stop)
        mock = patch("myrmia.workers.openai_compat._post_json")
        self.post = mock.start()
        self.addCleanup(mock.stop)

    def test_turn_kinds(self):
        for text in ('MYRMIA {"read":0}', 'LOOKUP {"query":"date"}', "Final answer"):
            msg = reply(text)
            command = text != "Final answer"
            self.assertEqual(_turn_kind(msg), "tool" if command else "answer")
            msg["usage"] = dict(prompt_tokens=3500, prompt_tokens_details=dict(cached_tokens=3400))
            self.assertEqual(_turn_kind(msg), "cached_tool" if command else "cached")
            msg["usage"] = dict(input_tokens=100, cache_read_input_tokens=3400)
            self.assertEqual(_turn_kind(msg, "anthropic"), "cached_tool" if command else "cached")
        self.assertEqual(_turn_kind(reply("cut", "length")), "incomplete")
        self.assertEqual(_turn_kind(reply(None)), "incomplete")
        self.assertEqual(_turn_kind(reply(None), wrote_file=True), "ack")
        self.assertEqual(_turn_kind(reply("Done"), wrote_file=True), "ack")
        call = dict(function=dict(name="write_file"))
        self.assertEqual(_turn_kind(reply(None, "tool_calls", [call])), "write")

        usage = dict(prompt_tokens=100, prompt_tokens_details=dict(cached_tokens=95))
        cached = dict(reply(None, "tool_calls", [call]), usage=usage)
        self.assertEqual(_turn_kind(cached), "cached_write")
        self.assertEqual(_turn_kind(dict(reply(None), usage=usage), wrote_file=True), "cached_ack")

    def test_unseen_writes_are_not_priced_as_text(self):
        with submission.intake(self.store, "fixture", "Modify main.py") as s:
            for _ in range(3):
                allocation.timing(s, self.worker, "solve", 0.1, True)
                allocation.timing(s, self.worker, "solve", 0.1, True, turn="cached_write")
            allocation.timing(s, self.worker, "write", 45, False, turn="timeout")
            bounds = {}
            history = allocation.samples(
                self.store, allocation.identity(self.worker, 1, s), bounds=bounds
            )
            self.assertEqual(bounds, {"write": 45})
            self.assertTrue(set(allocation._owner_roles(True)).isdisjoint(history))

    def test_discovery_prices_command_then_writer(self):
        source = self.root / "project"
        source.mkdir()
        (source / "b.txt").write_text("x" * 6000 + "AMBER")
        run = self.client.submit_prompt(
            "What is the last word of b.txt?",
            project=source,
            worker=self.wid,
            plan=False,
            max_calls=3,
            deadline=90,
        )
        s = submission.load(self.store, run.id)
        for _ in range(3):
            allocation.timing(s, self.worker, "solve", 0.2, True)
            allocation.timing(s, self.worker, "tool", 10, True)
        self.post.side_effect = [
            reply('MYRMIA {"read":0,"offset":5500}'),
            reply("AMBER"),
            reply("PASS"),
        ]
        run.wait(5)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        windows = [e["data"] for e in run.submission_trace()["events"] if e["kind"] == "allowance"]
        self.assertEqual([w["service_class"] for w in windows], ["tool", "solve", "verify"])
        self.assertGreaterEqual(windows[0]["seconds"], 12.5)

    def test_queue_stop_after_tool_does_not_restart_producer(self):
        source = self.root / "project"
        source.mkdir()
        (source / "b.txt").write_text("x" * 6000 + "AMBER")
        for failure in (TimeoutError("no slot"), ValueError("service busy")):
            self.post.reset_mock()
            read = reply('MYRMIA {"read":0,"offset":5500}')
            self.post.side_effect = [read, read, reply("AMBER"), reply("PASS")]
            slots = [nullcontext(), failure, nullcontext(), nullcontext(), nullcontext()]
            with patch.object(self.store, "transport_slot", side_effect=slots):
                run = self.client.submit_prompt(
                    "What is the last word of b.txt?",
                    project=source,
                    worker=self.wid,
                    plan=False,
                    max_calls=8,
                    deadline=90,
                ).wait(5)
            self.assertEqual(run.status, "failed")
            self.assertEqual(self.post.call_count, 1)
            trace = run.submission_trace()
            kinds = [e["kind"] for e in trace["events"]]
            self.assertEqual(kinds.count("queue_stop"), 1)
            self.assertNotIn("transport_error", kinds)
            self.assertEqual(trace["balance"]["dispatched"], 1)
            self.assertEqual(trace["balance"]["held"], 0)
            self.assertEqual(trace["balance"]["discrepancies"], [])

    def test_required_lookup_timeout_keeps_its_booking(self):
        source = self.root / "project"
        source.mkdir()
        (source / "main.py").write_text("x" * 9000)
        self.post.side_effect = TimeoutError("protected remainder")
        run = self.client.submit(
            Job(
                "Read main.py at byte offset 5300. Modify main.py to print 2.",
                self.wid,
                "main.py prints 2",
                project=source,
                max_calls=4,
                deadline=90,
            )
        ).wait(5)
        self.assertEqual(run.status, "failed")
        events = run.submission_trace()["events"]
        self.assertEqual(
            [e["data"]["service_class"] for e in events if e["kind"] in ("allowance", "service")],
            ["tool", "tool"],
        )
        s = submission.load(self.store, run.id)
        bounds = {}
        allocation.samples(self.store, allocation.identity(self.worker, 1, s), bounds=bounds)
        self.assertEqual(set(bounds), {"tool"})

    def test_short_commands_do_not_time_the_writer(self):
        source = self.root / "project"
        source.mkdir()
        (source / "brief").write_text("The review is on Friday.")
        commands = [reply('MYRMIA {"notes":0}') for _ in range(3)]
        self.post.side_effect = commands + [reply("Friday"), reply('PASS "Friday"')]
        run = self.client.submit_prompt(
            "When is the review?",
            worker=self.wid,
            project=source,
            plan=False,
            deadline=120,
            max_calls=6,
        ).wait(5)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        events = run.submission_trace()["events"]
        times = [e["data"] for e in events if e["kind"] == "service"]
        self.assertEqual([s["service_class"] for s in times], ["tool"] * 3 + ["solve", "verify"])
        self.assertNotIn("solve", allocation.samples(self.store, times[0]["profile"]))
        windows = [e["data"] for e in events if e["kind"] == "allowance"]
        self.assertGreater(windows[3]["seconds"], 50)

    def test_timeout_reserves_a_bound_without_claiming_a_forecast(self):
        with submission.intake(self.store, "fixture", "Compare the reports.") as s:
            role = "read:section:14"
            allocation.timing(s, self.worker, role, 53, False)
            key = allocation.identity(self.worker, self.store.service_slots, s)
            bounds = {}
            self.assertEqual(allocation.samples(self.store, key, bounds=bounds), {})
            self.assertEqual(bounds, {role: 53})
            windows = resources.service_windows(
                171, [0, 0, 30], lower=[53, 0, 0], protected=1, weights=[2, 1, 1]
            )
            self.assertAlmostEqual(sum(windows), 170)
            self.assertEqual(windows[2], 30)
            self.assertGreater(windows[0], 53)
            with self.assertRaises(ValueError):
                resources.service_windows(84, [0, 0, 30], lower=[53, 0, 0], protected=1)
            for n in (31, 32, 33):
                allocation.timing(s, self.worker, role, n, True)
            bounds = {}
            self.assertGreaterEqual(
                allocation.samples(self.store, key, bounds=bounds)[role]["conservative"], 53
            )
            self.assertFalse(bounds)

    def test_earlier_censored_reader_occupies_the_queue(self):
        earlier = self.client.submit_prompt(
            "Summarize the study.",
            worker=self.wid,
            files={"text": "Sample paragraph. " * 1800},
            deadline=600,
            plan=False,
        )
        try:
            previous = submission.load(self.store, earlier.id)
            services = {}
            self.store.unfinished(earlier.id, document_services=services)
            role = next(iter(services.values()))[0]
            allocation.timing(previous, self.worker, role, 53, False)
            with submission.intake(self.store, "fixture", "Two colors") as s:
                busy, unknown = allocation.commitments(s, self.worker)
                self.assertEqual(unknown, 1)
                self.assertGreaterEqual(resources.first_free(1, busy), 53)
            with self.assertRaisesRegex(ValueError, "forecast_miss"):
                self.client.submit_prompt("Two colors", worker=self.wid, plan=False, deadline=40)
            self.post.assert_not_called()
        finally:
            earlier.halt()

    def test_live_censored_reader_keeps_lane_past_its_bound(self):
        import time

        with Client(self.root / "three", max_workers=3, service_slots=3) as client:
            wid = client.add_worker(self.model, endpoint="http://127.0.0.1:18543/v1")
            store = client._store
            worker = store.get_worker(wid)
            earlier = client.submit_prompt("Two colors", worker=wid, plan=False)
            previous = submission.load(store, earlier.id)
            role = "read:section:14"
            allocation.timing(previous, worker, role, 5, False)
            for _ in range(3):
                allocation.timing(previous, worker, "solve", 10, True)
            graph = {"attempt": (role, ()), "a": ("solve", ()), "b": ("solve", ())}
            attempt = dict(run_id=earlier.id, task_id="reader", id="attempt")
            now = time.monotonic()
            with (
                submission.intake(store, "fixture", "Later") as s,
                patch.object(store, "get_attempt", return_value=attempt),
                patch.object(store, "list_attempts", return_value=[attempt]),
                patch.object(allocation, "_forecast_graph", return_value=graph),
                patch.dict(store.active_sends, attempt=(now - 6, now + 35)),
            ):
                busy, unknown = allocation.commitments(s, worker, running=["attempt"])
                self.assertEqual(unknown, 1)
                self.assertGreaterEqual(resources.first_free(3, busy), 12.5)
                self.assertEqual(allocation.commitments(s, worker), (busy, unknown))
            earlier.halt()

    def test_file_write_and_ack_have_independent_prices(self):
        goal = "Modify main.py to print 2."
        job = Job(
            goal,
            self.wid,
            "main.py prints 2",
            files={"main.py": "print(1)"},
            max_calls=3,
            deadline=120,
        )
        args = json.dumps(dict(path="main.py", content="print(2)"))
        write = dict(id="write", type="function", function=dict(name="write_file", arguments=args))
        self.post.side_effect = [reply(tools=[write]), reply(None), reply('PASS "print(2)"')]
        first = self.client.submit(job).wait(5)
        self.assertEqual(first.status, "completed", first.snapshot()["run"])
        events = first.submission_trace()["events"]
        self.assertEqual(
            [e["data"]["service_class"] for e in events if e["kind"] == "service"],
            ["write", "ack", "verify"],
        )
        s = submission.load(self.store, first.id)
        for op, duration in (("write", 45), ("ack", 1), ("solve", 0.1), ("verify", 2)):
            for _ in range(3):
                allocation.timing(s, self.worker, op, duration, True)
        self.post.side_effect = [reply(tools=[write]), reply(None), reply('PASS "print(2)"')]
        second = self.client.submit(job).wait(5)
        self.assertEqual(second.status, "completed", second.snapshot()["run"])
        windows = [
            e["data"] for e in second.submission_trace()["events"] if e["kind"] == "allowance"
        ]
        self.assertEqual([w["service_class"] for w in windows], ["write", "ack", "verify"])
        self.assertGreater(windows[0]["seconds"], 55)
        self.assertLess(windows[1]["seconds"], windows[0]["seconds"])

    def test_rejected_reply_does_not_train_solver(self):
        self.post.return_value = dict(reply("24"), model="wrong")
        run = self.client.submit_prompt(
            "What is 20 plus 4?", worker=self.wid, plan=False, sole_model=True, deadline=120
        ).wait(5)
        self.assertEqual(run.status, "failed")
        (service,) = [e["data"] for e in run.submission_trace()["events"] if e["kind"] == "service"]
        self.assertFalse(service["complete"])
        self.assertEqual(service["service_class"], "failed:solve")
        self.assertEqual(_turn_kind(reply("<think>draft</think>24"), tunable=True), "incomplete")

    def test_write_timeout_stays_with_its_phase(self):
        job = Job(
            "Modify main.py to print 2.",
            self.wid,
            "main.py prints 2",
            files={"main.py": "print(1)"},
            max_calls=3,
            deadline=120,
        )
        args = json.dumps(dict(path="main.py", content="print(2)"))
        write = dict(id="write", type="function", function=dict(name="write_file", arguments=args))
        for expected, replies in [("write", []), ("ack", [reply(tools=[write])])]:
            self.post.side_effect = [*replies, TimeoutError("protected remainder")]
            run = self.client.submit(job).wait(5)
            self.assertEqual(run.status, "failed")
            service = [
                e["data"] for e in run.submission_trace()["events"] if e["kind"] == "service"
            ][-1]
            self.assertEqual(service["turn"], "timeout")
            self.assertFalse(service["complete"])
            self.assertEqual(service["service_class"], expected)

    def test_transport_failure_is_not_a_censored_reader(self):
        with submission.intake(self.store, "fixture", "Review the report.") as s:
            allocation.timing(s, self.worker, "read:section:14", 25, False, turn="incomplete")
            bounds = {}
            allocation.samples(self.store, allocation.identity(self.worker, 1, s), bounds=bounds)
            self.assertEqual(bounds, {})

    def test_verdict_consumes_all_text(self):
        task = dict(reply_name="response.txt")
        candidate = "Total 23\nFinal 24"
        for verdict in (
            "PASS but totals disagree.",
            "PASS\nThe answer could differ.",
            'PASS "Total 23"\nFAIL wrong sum',
            'PASS "invented"',
            "PASS",
            'PASS ["Final 24"]',
        ):
            with self.subTest(verdict=verdict):
                self.assertIsNone(Controller._rubric_verdict(task, candidate, verdict)[0])
        self.assertFalse(
            Controller._rubric_verdict(task, candidate, "FAIL reconcile the totals")[0]
        )
        self.assertTrue(Controller._rubric_verdict(task, "24", "PASS")[0])
        task.update(source_notes="terms", check_spec="Name and path")
        a, b = 'The "label" is café', r"c:\site"
        evidence = "PASS " + json.dumps(a) + " " + json.dumps(b)
        self.assertTrue(Controller._rubric_verdict(task, a + "\n" + b, evidence)[0])
        self.assertIsNone(Controller._rubric_verdict(task, a, "PASS " + json.dumps(a))[0])

    def test_conflicted_review_cannot_publish(self):
        for note in (
            "One internal inconsistency. The row omits the last value.",
            "One ambiguity. If the field denotes a different category, the result could differ.",
        ):
            self.post.side_effect = [reply("42"), reply("PASS\n" + note)]
            run = self.client.submit_prompt(
                "What is the total?", worker=self.wid, plan=False, max_calls=2
            ).wait(4)
            self.assertEqual(run.status, "failed")
            self.assertFalse(run.artifacts())
            self.assertIn(note, run.snapshot()["run"]["error"])

    def test_model_budget_fits_and_round_trips(self):
        self.client.configure_worker(self.wid, reasoning=8192)
        second = self.client.add_worker(
            "Qwen4-other.gguf", endpoint="http://127.0.0.1:18543/v1", reasoning=128
        )
        value = self.store.get_worker(self.wid)["reasoning"]
        self.client.configure_worker(self.wid, reasoning=value)
        self.assertNotEqual(value, self.store.get_worker(second)["reasoning"])
        for value in (True, -1, 2**31, 1.5, "-1"):
            with self.assertRaises(ValueError):
                self.client.configure_worker(self.wid, reasoning=value)
        self.post.side_effect = [reply("36"), reply('PASS "36"')]
        self.assertEqual(self.client.ask("Six squared?", worker=self.wid, plan=False), "36")
        for call, output in zip(self.post.call_args_list, [4096, 1024], strict=True):
            payload = call.args[1]
            self.assertEqual(payload["max_tokens"], output + 8192 + 8)
            self.assertNotIn("reasoning_effort", payload)
            self.assertEqual(payload["thinking_budget_tokens"], 8192)
