"""Document admission fixtures. Durations are assumed, no external inference."""

from contextlib import contextmanager, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from myrmia import Client, allocation, document_time, resources
from myrmia.admission import OccupancyError
from myrmia.workers import OpenAICompatWorker, WorkerRequest
from tests.test_models import reply


def measured(**times):
    return {k: dict(expected=v, conservative=v, count=3) for k, v in times.items()}


class TreeTime(unittest.TestCase):
    def test_observed_shape(self):
        dependencies = [()] * 10 + [tuple(range(6)), tuple(range(6, 10)), (10, 11)]
        kwargs = dict(readers=13, profile=dict(read=1, solve=1, verify=1, save=1))
        serial = resources.workload(**kwargs)
        steps = resources.workload(**kwargs, reader_dependencies=dependencies)
        self.assertEqual(resources.schedule(serial, 2).finish, 16)
        self.assertEqual(resources.schedule(steps, 1).finish, 16)
        schedule = resources.schedule(steps, 2, 10)
        self.assertEqual((schedule.status, schedule.finish), ("fits", 10))
        for s in steps:
            lane, start, end = schedule.intervals[s.name]
            self.assertEqual(end - start, 1)
            for dep in s.after:
                self.assertLessEqual(schedule.intervals[dep][2], start)
        for lane in range(2):
            starts = [a for i, a, b in schedule.intervals.values() if i == lane]
            self.assertEqual(len(starts), len(set(starts)))
        self.assertNotEqual(resources.schedule(steps, 2, 9).status, "fits")
        busy = [(1, 0, 3)]
        self.assertNotEqual(resources.schedule(steps, 2, 10, busy=busy).status, "fits")

    def test_wide_tree_with_competing_service(self):
        leaves = [resources.Step(str(i), 1) for i in range(5000)]
        steps = leaves + [resources.Step("merge", 1, tuple(s.name for s in leaves))]
        plan = resources.schedule(steps, 2, busy=[(0, 0, 10), (1, 2, 12)])
        self.assertEqual(plan.finish, 2511)
        for lane, start, end in plan.intervals.values():
            if lane == 0:
                self.assertGreaterEqual(start, 10)
            else:
                self.assertTrue(end <= 2 or start >= 12)

    def test_continuation_time_withheld_from_first_send(self):
        request = WorkerRequest(
            "Return one",
            timeout_s=20,
            meta={"request_floor_s": 18, "continuation_s": 9, "allowance": lambda: 25},
        )
        with patch("myrmia.workers.openai_compat._post_json", return_value=reply("one")) as post:
            result = OpenAICompatWorker("mock", model="local").run(request)
        self.assertTrue(result.ok, result.error)
        self.assertAlmostEqual(post.call_args.kwargs["timeout"], 11, delta=0.5)

    def test_digest_and_missing_dependencies(self):
        docs = [dict(id=i, document=dict(limit=1)) for i in "abcd"]
        docs[1]["digest"] = docs[2]["digest"] = "a"
        self.assertIsNone(document_time.dependencies(docs))
        docs[3]["children"] = ["b", "c"]
        self.assertEqual(document_time.dependencies(docs), ((), (0,), (0,), (1, 2)))
        docs[3]["children"] = ["a", "missing"]
        self.assertIsNone(document_time.dependencies(docs))

    def test_serial_reserves_and_shared_clock(self):
        history = measured(solve=10, verify=20, write=170, ack=140, tool=5)
        pace = document_time.pace(
            ["read:section:8"] * 4 + ["solve", "verify"], history, {"read:section:8": 5}, 100, 9
        )
        self.assertEqual(pace["timeout_reserve_s"], 20)
        self.assertEqual(pace["extra_per_unknown_serial_s"], 10)
        self.assertIsNone(
            document_time.pace(["read"], {}, {}, None, 0)["extra_per_unknown_serial_s"]
        )
        graph = {
            "a": ("tool", ()),
            "t/discovery": ("write", ("a",)),
            "t/write": ("ack", ("t/discovery",)),
            "t/check": ("verify", ("t/write",)),
        }
        self.assertEqual(document_time.request_cost(graph, "a", history), 315)
        self.assertEqual(document_time.request_cost(graph, "t/write", history), 140)
        self.assertEqual(document_time.over_limit(history, history, True, 300), {"write+ack": 310})

    def test_tool_round_does_not_reset_clock(self):
        charges = []

        def exchange(body):
            time.sleep(0.2)
            return "the first page"

        request = WorkerRequest(
            "Return one",
            timeout_s=2,
            meta={
                "charge": lambda: charges.append(1),
                "exchange": exchange,
                "project_window": 8192,
                "request_floor_s": 1.9,
            },
        )
        with patch(
            "myrmia.workers.openai_compat._post_json", return_value=reply('MYRMIA {"read":0}')
        ) as post:
            result = OpenAICompatWorker("mock", model="local").run(request)
        self.assertIn("forecast_miss", result.error)
        self.assertEqual(charges, [1])
        self.assertEqual(post.call_count, 1)

    def test_tighter_share_after_wait(self):
        @contextmanager
        def delayed():
            time.sleep(0.2)
            yield

        request = WorkerRequest(
            "Return one",
            timeout_s=20,
            meta={
                "admission": delayed,
                "allowance": lambda: 1,
                "request_floor_s": 0.9,
            },
        )
        with patch("myrmia.workers.openai_compat._post_json") as post:
            result = OpenAICompatWorker("mock", model="local").run(request)
        self.assertIn("forecast_miss", result.error)
        post.assert_not_called()

    def test_wait_and_admission_share_clock(self):
        @contextmanager
        def slow(*args):
            time.sleep(0.15)
            yield

        for delay in ("slot", "admission"):
            events = []
            request = WorkerRequest(
                "Return one",
                timeout_s=1,
                meta={
                    delay: slow,
                    "request_floor_s": 0.9,
                    "record": lambda kind, **data: events.append(kind),
                    "allowance": lambda: 2,
                },
            )
            with patch("myrmia.workers.openai_compat._post_json") as post:
                result = OpenAICompatWorker("mock", model="local").run(request)
            self.assertIn("forecast_miss", result.error)
            self.assertIn("forecast_stop", events)
            self.assertNotIn("send", events)
            post.assert_not_called()


class DocumentClient(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.client = Client(Path(tmp.name), service_slots=2)
        self.addCleanup(self.client.close)
        self.worker = self.client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
        self.kwargs = dict(
            files={f"{i}.txt": "A date in 1922. " * 110 for i in range(10)},
            worker=self.worker,
            plan=False,
        )
        self.goal = "List the years from the attached reports."
        for stub in (
            patch(
                "myrmia.documents._get_json",
                return_value=dict(
                    model_alias="mock", default_generation_settings=dict(n_ctx=32768)
                ),
            ),
            patch.object(self.client._store, "transport_slot", return_value=nullcontext()),
            patch("myrmia.workers.openai_compat._post_json"),
        ):
            self.post = stub.start()
            self.addCleanup(stub.stop)
        self.post.side_effect = lambda url, payload, **kw: reply(
            'PASS "1922"' if "acceptance checker" in str(payload) else "1922"
        )

    def test_unsent_reader_records_queue_stop_only(self):
        for error in (OccupancyError("No slot acquired", 3), TimeoutError("Stopped while queued")):

            @contextmanager
            def unavailable(worker, timeout, stopped):
                time.sleep(0.01)
                if isinstance(error, OccupancyError):
                    raise OccupancyError(str(error), 3)
                raise TimeoutError(str(error))
                yield

            with patch.object(self.client._store, "transport_slot", side_effect=unavailable):
                run = self.client.submit_prompt(self.goal, **self.kwargs).wait(10)
            trace = run.submission_trace()
            events = trace["events"]
            stops = [e["data"] for e in events if e["kind"] == "queue_stop"]
            self.assertTrue(stops)
            self.assertTrue(
                all(s["role"]["task"] and s["service_class"].startswith("read:") for s in stops)
            )
            for stop in stops:
                self.assertGreaterEqual(stop["waited_s"], 0.01)
                self.assertGreater(stop["wait_limit_s"], stop["waited_s"])
                self.assertEqual(stop["reason"], str(error))
                self.assertEqual(
                    stop["busy_observations"], getattr(error, "busy_observations", None)
                )
            self.assertFalse(
                any(e["kind"] in {"send", "transport_error", "service"} for e in events)
            )
            self.assertEqual(trace["run"]["calls_made"], 0)
            self.assertEqual(trace["balance"]["discrepancies"], [])
            self.assertEqual(trace["balance"]["held"], 0)
            self.post.assert_not_called()

    def test_parallel_admission_and_receipts(self):
        with patch.object(
            allocation, "samples", return_value=measured(read=10, solve=10, verify=10)
        ):
            run = self.client.submit_prompt(self.goal, **self.kwargs, deadline=100).wait(12)
        trace = run.submission_trace()
        self.assertEqual(run.status, "completed", trace["run"])
        self.assertEqual(self.post.call_count, 15)
        plans = [e["data"]["options"][0] for e in trace["events"] if e["kind"] == "allocation"]
        self.assertGreaterEqual(len(plans), 2)
        for option in plans:
            self.assertEqual(option["reader_schedule"], "tree")
            self.assertEqual(option["conservative"], 91)
            self.assertEqual(option["pace"]["calls"], dict(read=13, solve=1, verify=1))
        sends = [e for e in trace["events"] if e["kind"] == "send"]
        windows = [e["data"] for e in trace["events"] if e["kind"] == "allowance"]
        self.assertEqual(len(sends), len(windows))
        self.assertEqual(windows[-1]["pace"]["calls"], {"verify": 1})
        self.assertEqual(trace["run"]["calls_made"], 15)

    def test_reject_before_adapter_limit(self):
        with patch.object(allocation, "samples", return_value=measured(verify=600)):
            with self.assertRaisesRegex(ValueError, "worker limit: forecast_miss"):
                self.client.submit_prompt(self.goal, **self.kwargs, deadline=1200)
        self.post.assert_not_called()

    def test_untimed_limit_before_optional_draft(self):
        with patch.object(allocation, "samples", return_value=measured(read=300)):
            with self.assertRaisesRegex(ValueError, "worker limit: forecast_miss"):
                self.client.submit_prompt(self.goal, **dict(self.kwargs, plan=True), deadline=None)
        self.post.assert_not_called()

    def test_measured_tree_leaves_room_for_draft(self):
        with patch.object(
            allocation, "samples", return_value=measured(read=10, solve=10, verify=10, draft=5)
        ):
            run = self.client.submit_prompt(
                self.goal, **dict(self.kwargs, plan=True), deadline=105
            ).wait(12)
        events = run.submission_trace()["events"]
        preflight = next(e["data"] for e in events if e["kind"] == "preflight")
        self.assertEqual(preflight["execution_s"], 91)
        self.assertFalse(preflight["skip_optional"])
        first = next(e["data"] for e in events if e["kind"] == "allowance")
        self.assertEqual(first["role"]["kind"], "draft")
        self.assertGreater(first["seconds"], 5)
        self.assertLess(first["seconds"], 15)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_discarded_timeout_marks_uncertain_capacity(self):
        self.post.side_effect = (
            [TimeoutError("planning")] + [reply("1922")] * 14 + [reply('PASS "1922"')]
        )
        run = self.client.submit_prompt(self.goal, **dict(self.kwargs, plan=True)).wait(12)
        decisions = [
            e["data"] for e in run.submission_trace()["events"] if e["kind"] == "allocation"
        ]
        self.assertTrue(decisions)
        self.assertTrue(all(d["prior_planning_timeout"] and not d["busy"] for d in decisions))

    def test_late_optional_draft_does_not_abort_qualified_tree(self):
        with patch(
            "myrmia.planning.draft",
            side_effect=ValueError("Remaining worker window: forecast_miss"),
        ):
            run = self.client.submit_prompt(self.goal, **dict(self.kwargs, plan=True)).wait(12)
        self.assertTrue(
            any(e["kind"] == "discarded_plan" for e in run.submission_trace()["events"])
        )
        self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_partial_history_still_reaches_transport(self):
        with patch.object(allocation, "samples", return_value=measured(read=5)):
            run = self.client.submit_prompt(self.goal, **self.kwargs).wait(12)
        events = run.submission_trace()["events"]
        first = next(e["data"] for e in events if e["kind"] == "allowance")
        self.assertEqual(first["pace"]["unknown_calls"], 2)
        self.assertEqual(first["seconds"], 5)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_cold_first_reader_stays_unknown(self):
        self.post.side_effect = TimeoutError("first stop")
        run = self.client.submit_prompt(self.goal, **self.kwargs, deadline=600).wait(8)
        events = run.submission_trace()["events"]
        plan = next(e["data"]["options"][0] for e in events if e["kind"] == "allocation")
        self.assertEqual(plan["timing"], "unknown")
        self.assertEqual(plan["pace"]["unknown_calls"], 15)
        self.assertAlmostEqual(plan["pace"]["extra_per_unknown_serial_s"], 599 / 15, delta=0.2)
        self.assertLessEqual(self.post.call_count, 2)
        self.assertEqual(run.status, "failed")
