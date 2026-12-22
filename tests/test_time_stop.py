"""Keep forecast refusals visible without inventing calls or spending reservations."""

from contextlib import nullcontext
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from myrmia import Client, allocation, resources, submission
from tests.test_models import reply


def refused_review(state, *, shared, queued):
    """Use the normal transport path. Control only one reading of the forecast inputs."""
    cutoff = allocation.cutoff

    def observe(session, req, role, worker, planning, **kwargs):
        args = session, req, role, worker, planning
        if role["kind"] != "verify" or kwargs.get("queued", False) != queued:
            return cutoff(*args, **kwargs)
        with (
            patch.object(session.store, "remaining_time", return_value=0.35),
            patch.object(allocation, "samples", return_value={"verify": {"conservative": 0.375}}),
        ):
            return cutoff(*args, **kwargs)

    with (
        Client(state, repair_limit=0) as client,
        patch("myrmia.workers.openai_compat._post_json", return_value=reply("Alpha")) as post,
        patch(
            "myrmia.documents._get_json",
            return_value=dict(model_alias="mock", default_generation_settings=dict(n_ctx=32768)),
        ),
        patch.object(allocation, "cutoff", observe),
    ):
        worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
        job = client.submit_prompt(
            "Say Alpha", worker=worker, max_calls=2, deadline=60, plan=False, shared_pool=shared
        ).wait(6)
        post.assert_called_once()
        return job.submission_trace()


class TimeStop(unittest.TestCase):
    def test_review_before_or_after_queue(self):
        for shared in (False, True):
            for queued in (False, True):
                with self.subTest(shared=shared, queued=queued), TemporaryDirectory() as state:
                    trace = refused_review(state, shared=shared, queued=queued)
                    self.assertEqual(
                        trace["run"]["error"], "verifier failed: " + resources.MANDATORY_MISS
                    )
                    [decision] = [e for e in trace["events"] if e["kind"] == "time_stop"]
                    data = decision["data"]
                    self.assertEqual(data["stage"], "queue" if queued else "service")
                    self.assertEqual(data["role"]["kind"], "verify")
                    self.assertEqual(data["reason"], "serial")
                    self.assertEqual(data["estimated_s"], 0.375)
                    self.assertAlmostEqual(data["save_s"], 0.007)
                    self.assertEqual(data["remaining_s"], 0.35)
                    self.assertEqual(data["calls_including_holds"], 1)
                    self.assertNotIn("call", data)
                    self.assertEqual(sum(e["kind"] == "send" for e in trace["events"]), 1)
                    self.assertFalse(trace["result_manifest"].get("publication"))
                    balance = trace["balance"]
                    self.assertEqual(
                        (balance["dispatched"], balance["held"], balance["uncommitted"]), (1, 0, 1)
                    )
                    self.assertFalse(balance["discrepancies"])
                    with Client(state) as reopened:
                        recovered = reopened.trace(trace["id"])
                        self.assertEqual(recovered["events"], trace["events"])
                        self.assertEqual(recovered["balance"], balance)

    def test_failed_intake_survives_rollback_once(self):
        for rollback in (False, True):
            with TemporaryDirectory() as state:
                with Client(state) as client:
                    store = client._store
                    worker = store.get_worker(client.add_worker("mock"))
                    with self.assertRaisesRegex(ValueError, resources.MANDATORY_MISS):
                        with submission.intake(store, "fixture", "Plan") as s:
                            s.limits(6, 60)
                            s.work = dict(
                                readers=0, parts=0, exact=False, write=False, browser=False
                            )
                            history = {
                                op: dict(conservative=3) for op in ("draft", "solve", "verify")
                            }
                            with (
                                store.atomic() if rollback else nullcontext(),
                                patch.object(s, "remaining", return_value=8),
                                patch.object(store, "service_slots", 2),
                                patch.object(allocation, "samples", return_value=history),
                            ):
                                allocation.cutoff(
                                    s, SimpleNamespace(meta={}), dict(kind="draft"), worker, True
                                )
                with Client(state) as reopened:
                    events = reopened.trace(s.id)["events"]
                    [decision] = [e["data"] for e in events if e["kind"] == "time_stop"]
                    self.assertEqual(decision["reason"], "planning")
                    self.assertEqual((decision["current_s"], decision["hold_s"]), (3, 6))
                    self.assertFalse(any(e["kind"] == "send" for e in events))

    def test_boundaries_and_parallel_search(self):
        with TemporaryDirectory() as state, Client(state) as client:
            store = client._store
            worker = store.get_worker(client.add_worker("mock"))
            role = dict(kind="verify", attempt="current")
            run = dict(max_calls=5, calls_made=2, calls_reserved=4)
            graph = {"current": ("verify", ()), "sibling": ("solve", ())}
            history = {"verify": {"conservative": 4}, "solve": {"conservative": 5}}
            lower = {}

            def samples(*args, bounds):
                bounds.update(lower)
                return history

            with (
                submission.intake(store, "fixture", "Example") as s,
                patch.object(allocation, "samples", samples),
                patch.object(store, "get_run", return_value=run),
                patch.object(store, "remaining_time", return_value=10) as left,
                patch.object(allocation, "_forecast_graph", return_value=graph),
                patch.object(allocation, "commitments", return_value=([], 0)) as busy,
                patch.object(resources, "save_allowance", return_value=1),
            ):
                args = s, SimpleNamespace(meta={}), role, worker, False
                for seconds in (0, -1):
                    left.return_value = seconds
                    for queued in (False, True):
                        with self.assertRaisesRegex(ValueError, "Earlier work"):
                            allocation.cutoff(*args, queued=queued)
                left.return_value = 10
                self.assertEqual(allocation.cutoff(*args), 4)
                lower["solve"] = 5
                with self.assertRaisesRegex(ValueError, "Invalid service bounds"):
                    allocation.cutoff(*args)
                self.assertFalse(s.events("time_stop"))
                history.pop("solve")
                with self.assertRaisesRegex(ValueError, resources.MANDATORY_MISS):
                    allocation.cutoff(*args)
                [stop] = s.events("time_stop")
                d = stop["data"]
                self.assertEqual((d["estimated_s"], d["lower_s"], d["unmeasured"]), (4, 5, 1))
                self.assertEqual(d["calls_including_holds"], 3)
                busy.return_value = ([(0, 0, 9)], 1)
                with self.assertRaisesRegex(ValueError, "Earlier work"):
                    allocation.cutoff(*args)
                d = s.events("time_stop")[-1]["data"]
                self.assertEqual(
                    (d["reason"], d["first_free_s"], d["unknown_jobs"]), ("occupied", 9, 1)
                )
                busy.return_value = ([], 0)
                lower.clear()
                history["solve"] = dict(conservative=12)
                with patch.object(store, "service_slots", 2):
                    with self.assertRaisesRegex(ValueError, "forecast_miss"):
                        allocation.cutoff(*args)
                    exhausted = resources.Schedule("search_exhausted", 11, {}, {})
                    with patch.object(resources, "schedule", return_value=exhausted):
                        with self.assertRaisesRegex(ValueError, "search_exhausted"):
                            allocation.cutoff(*args)
                self.assertEqual(
                    [
                        (e["data"]["reason"], e["data"]["finish_s"])
                        for e in s.events("time_stop")[2:]
                    ],
                    [("forecast_miss", 12), ("search_exhausted", 11)],
                )
