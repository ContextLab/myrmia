"""Offline first-send and local lease controls. No model or external service."""

from contextlib import nullcontext
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from myrmia import Client, allocation, phases, submission
from myrmia.document_time import recovery_window
from myrmia.workers import WorkerRequest, OpenAICompatWorker
from tests.test_models import reply
from tests.test_phases import response


class InputTiming(unittest.TestCase):
    def test_chronological_forecast(self):
        samples = [(100, 1), (200, 1), (400, 10)]
        self.assertFalse(phases.input_forecast(samples[:2], 300, 8, True)["supported"])
        info = phases.input_forecast(samples, 300, 8, False)
        self.assertEqual(info["median_s"], 3)
        self.assertEqual(info["slow_s"], 9.375)
        self.assertTrue(info["slow_exceeds"])
        self.assertEqual(info["minimum_bytes_per_s"], 37.5)
        self.assertEqual(info["bytes_range"], [100, 400])

    def test_prompt_only_history(self):
        model = "Qwen4-local.gguf"

        def ask(client, worker, first):
            def dispatch(*args, **kw):
                time.sleep(0.045)
                if "acceptance checker" in str(args):
                    return response('PASS "June"', model=model)
                if isinstance(first, Exception):
                    raise first
                return first

            with (
                patch.object(client._store, "transport_slot", return_value=nullcontext()),
                patch("myrmia.documents._get_json", return_value={}),
                patch("myrmia.workers.openai_compat._post_json", side_effect=dispatch),
            ):
                run = client.submit_prompt(
                    "Name month 6.", worker=worker, plan=False, max_calls=2, deadline=60
                ).wait(6)
            events = run.submission_trace()["events"]
            self.assertNotIn("private marker", str(events))
            sends = [e["data"] for e in events if e["kind"] == "send"]
            for i, send in enumerate(sends):
                timing = send["phase_forecast"]
                self.assertEqual(timing["input_processing"]["first_send"], i == 0)
                self.assertAlmostEqual(
                    timing["input_processing"]["minimum_bytes_per_s"],
                    timing["input_bytes"] / send["timeout_s"],
                )
            return sends[0]["phase_forecast"]

        with tempfile.TemporaryDirectory() as d:
            with Client(d) as c:
                w = c.add_worker(model, endpoint="http://127.0.0.1:18999/v1")
                for sample in [
                    TimeoutError("stop"),
                    response(cached=1, model=model),
                    response(model="wrong"),
                    dict(response(model=model), timings=None),
                ]:
                    self.assertEqual(ask(c, w, sample)["input_processing"]["count"], 0)
                for i in range(3):
                    data = response("", model=model)
                    data["choices"][0].update(
                        finish_reason="length",
                        message=dict(content="", reasoning_content="private marker"),
                    )
                    info = ask(c, w, data)
                    self.assertEqual(info["input_processing"]["count"], i)
                    self.assertEqual(info["count"], 0)
            with Client(d) as c:
                info = ask(c, w, response(model=model))
                self.assertEqual(info["count"], 0)
                self.assertEqual(info["timeout_count"], 1)
                self.assertTrue(info["input_processing"]["supported"])
                c.configure_worker(w, reasoning=8192)
                self.assertEqual(ask(c, w, response(model=model))["input_processing"]["count"], 0)

    def test_prefixed_drafts_and_commands(self):
        from myrmia.workers.openai_compat import _turn_kind

        draft = response('MYRMIA {"title":"short"}')
        self.assertFalse(phases._input_turn(draft, _turn_kind(draft)))
        turn = _turn_kind(draft, prefixed_draft=lambda text: True)
        self.assertTrue(phases._input_turn(draft, turn))
        for finish in ("stop", "length"):
            data = response("LOOKUPVALUE is a function.")
            data["choices"][0]["finish_reason"] = finish
            self.assertTrue(phases._input_turn(data, _turn_kind(data)))

    def test_unusable_length_receipts(self):
        for msg in [
            dict(content=""),
            dict(content=[]),
            dict(content="MYRMIA {}"),
            dict(content="LOOKUP {}"),
            dict(content="abc", tool_calls=[{}]),
            dict(content="<think>"),
            dict(content=None, reasoning_content=123),
            dict(content="text", reasoning_content=123),
            dict(content="text", role="tool"),
        ]:
            self.assertFalse(
                phases._input_turn(
                    dict(choices=[dict(finish_reason="length", message=msg)]), "incomplete"
                )
            )


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.client = Client(Path(tmp.name) / "state")
        self.addCleanup(self.client.close)
        self.capacity = self.client._controller.capacity
        self.capacity.directory = Path(tmp.name) / "test-leases"
        self.worker = self.client.add_worker("mock", endpoint="http://127.0.0.1:18999/v1")
        self.files = {
            "a.txt": "year 1922",
            "b.txt": "Record 1922. " * 700,
            "c.txt": "Other 1922. " * 800,
        }
        self.goal = "List the years from the attached records."
        for stub in (
            patch(
                "myrmia.documents._get_json",
                return_value=dict(
                    model_alias="mock", default_generation_settings=dict(n_ctx=32768)
                ),
            ),
            patch("myrmia.workers.openai_compat._post_json"),
        ):
            self.post = stub.start()
            self.addCleanup(stub.stop)

        def dispatch(url, payload, **kw):
            if self.post.call_count == 1:
                raise TimeoutError("planning timeout")
            return reply('PASS "1922"' if "acceptance checker" in str(payload) else "1922")

        self.post.side_effect = dispatch

    def submit(self, deadline=90):
        return self.client.submit_prompt(
            self.goal, files=self.files, worker=self.worker, deadline=deadline
        )

    def test_reprice_after_busy_then_idle(self):
        with patch.object(self.capacity, "_idle", side_effect=[False] * 5 + [True]):
            run = self.submit(deadline=12).wait(10)
        trace = run.submission_trace()
        self.assertEqual(run.status, "completed", trace["run"])
        events = trace["events"]
        [entry] = [e["data"] for e in events if e["kind"] == "recovery_acquired"]
        self.assertEqual(entry["occupancy"], dict(busy_observations=5, idle_confirmed=True))
        cost = entry["recovery"]
        self.assertGreater(cost["wait_limit_s"], cost["previous_s"])
        self.assertGreater(entry["waited_s"], cost["previous_s"])
        windows = [e["data"] for e in events if e["kind"] == "allowance"]
        self.assertLess(windows[1]["seconds"], cost["previous_s"])
        self.assertEqual(windows[-1]["service_class"], "verify")
        self.assertEqual(trace["balance"]["dispatched"], 7)
        self.assertEqual(trace["balance"]["discrepancies"], [])

    def test_uncertain_and_busy_do_not_send(self):
        for state in [None, False]:
            with self.subTest(state=state):
                self.post.reset_mock()
                with patch.object(
                    self.capacity,
                    "_idle",
                    side_effect=[True] + [state] * 100 if state is False else [state],
                ):
                    run = self.submit(deadline=4).wait(8)
                trace = run.submission_trace()
                [stop] = [e["data"] for e in trace["events"] if e["kind"] == "queue_stop"]
                self.assertEqual(stop["unknown_occupancy"], state is None)
                self.assertIn("recovery", stop)
                self.assertEqual(run.status, "failed")
                self.assertEqual(self.post.call_count, 1)
                self.assertEqual(trace["balance"]["dispatched"], 1)
                self.assertEqual(trace["balance"]["held"], 0)

    def test_untimed_and_competing_jobs_keep_normal_wait(self):
        for deadline in (None, 60):
            self.post.reset_mock()
            with patch.object(self.capacity, "_idle", return_value=True):
                run = self.submit(deadline=deadline)
                with patch.object(allocation, "commitments", return_value=([], 1)):
                    run.wait(10)
            events = run.submission_trace()["events"]
            self.assertEqual(run.status, "completed")
            self.assertFalse(any(e["kind"] == "recovery_acquired" for e in events))

    def test_no_stale_draft_on_resume_or_changed_identity(self):
        run = self.submit()
        store = self.client._store
        session = submission.load(store, run.id)
        worker = store.get_worker(self.worker)
        row = store.get_run(run.id)

        def eligible(w):
            return allocation._recovering_draft(session, row, w, "first")

        self.assertTrue(eligible(worker))
        self.assertFalse(eligible(dict(worker, id="other")))
        self.assertFalse(eligible(dict(worker, model="different")))
        self.assertFalse(eligible(dict(worker, provider="custom")))
        self.assertFalse(eligible(dict(worker, endpoint="https://example.org/v1")))
        with patch.object(allocation, "earlier_work", return_value=True):
            self.assertFalse(eligible(worker))
        run.halt()
        run.resume()
        self.assertFalse(eligible(worker))

    def test_stop_when_halted_during_wait(self):
        run = self.submit()

        def busy(*args):
            run.halt()
            return False

        with patch.object(self.capacity, "_idle", side_effect=busy):
            run.wait(6)
            # Halt changes the public status before the lease exits.
            controller = self.client._controller
            with controller._inflight_lock:
                pending = tuple(controller._inflight.values())
            for future in pending:
                future.result(timeout=3)
        self.assertEqual(self.post.call_count, 1)
        self.assertFalse(
            any(e["kind"] == "recovery_acquired" for e in run.submission_trace()["events"])
        )

        [stop] = [e["data"] for e in run.submission_trace()["events"] if e["kind"] == "queue_stop"]
        self.assertEqual(stop["busy_observations"], 1)
        self.assertFalse(stop["idle_confirmed"])

    def test_infeasible_graph_stops_before_queue(self):
        run = self.submit()
        with (
            patch.object(allocation, "samples", return_value={"verify": {"conservative": 200}}),
            patch.object(self.capacity, "_idle") as idle,
        ):
            run.wait(5)
        trace = run.submission_trace()
        [stop] = [e["data"] for e in trace["events"] if e["kind"] == "queue_stop"]
        self.assertEqual(stop["recovery"]["reserved_s"], 200)
        self.assertEqual(stop["wait_limit_s"], 0)
        self.assertIsNone(stop["recovery"]["previous_s"])
        self.assertEqual(trace["balance"]["dispatched"], 1)
        self.assertEqual(trace["balance"]["held"], 0)
        self.assertEqual(self.post.call_count, 1)
        idle.assert_not_called()

    def test_pool_refusal_after_idle(self):
        run = self.submit()
        with (
            patch.object(self.capacity, "_idle", side_effect=[False, True]),
            patch.object(
                self.client._controller.local_pool, "reserve", side_effect=ValueError("Pool busy")
            ),
        ):
            run.wait(6)
        trace = run.submission_trace()
        [stop] = [e["data"] for e in trace["events"] if e["kind"] == "queue_stop"]
        self.assertEqual(stop["reason"], "Pool busy")
        self.assertEqual(stop["busy_observations"], 1)
        self.assertTrue(stop["idle_confirmed"])
        self.assertEqual(trace["balance"]["held"], 0)
        self.assertEqual(self.post.call_count, 1)

    def test_idle_too_late(self):
        run = self.submit(deadline=4)

        def late(*args):
            time.sleep(0.75)
            return True

        with patch.object(self.capacity, "_idle", side_effect=late):
            run.wait(6)
        [stop] = [e["data"] for e in run.submission_trace()["events"] if e["kind"] == "queue_stop"]
        self.assertTrue(stop["idle_confirmed"])
        self.assertEqual(stop["busy_observations"], 0)
        self.assertEqual(self.post.call_count, 1)

    def test_adapter_reserves_current_floor(self):
        events = []
        req = WorkerRequest("answer", timeout_s=10)

        def price():
            req.meta.update(recovery=dict(current_s=8), queued_service="read")
            return 20

        def unavailable(limit, stopped):
            self.assertLessEqual(limit, 2)
            self.assertGreater(limit, 1)
            events.append("attempt")
            raise TimeoutError("queue")

        req.meta.update(queue=price, slot=unavailable)
        result = OpenAICompatWorker("mock", model="mock").run(req)
        self.assertFalse(result.ok)
        self.assertEqual(events, ["attempt"])
        self.post.assert_not_called()

    def test_budget_reserves(self):
        self.assertEqual(recovery_window(200, 1, [0] * 5, [0] * 5, 14)["recovery_s"], 199 / 6)
        self.assertEqual(
            recovery_window(200, 1, [0, 0, 0, 50, 50], [60, 0, 0, 0, 0], 73)["recovery_s"], 32.5
        )
        self.assertEqual(recovery_window(110, 1, [50, 50], [0, 0], 54.5)["recovery_s"], 9)

    def test_repricing_spends_queue_budget(self):
        events = []
        request = WorkerRequest("one", timeout_s=10)

        def price():
            request.meta.update(recovery=dict(current_s=1), queued_service="read")
            time.sleep(0.05)
            return 0.02

        request.meta.update(queue=price, record=lambda kind, **data: events.append((kind, data)))
        result = OpenAICompatWorker("mock", model="mock").run(request)
        self.assertFalse(result.ok)
        self.assertEqual(events[-1][0], "queue_stop")
        self.assertEqual(events[-1][1]["wait_limit_s"], 0)
        self.post.assert_not_called()
