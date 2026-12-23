"""Mixed service estimates must not consume the reserves of downstream work."""

import time
from contextlib import contextmanager
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from myrmia import Client, allocation, resources, submission
from myrmia.workers.base import WorkerRequest
from myrmia.workers.openai_compat import OpenAICompatWorker
from tests.test_models import reply

SECTION = "read:section:14"


class Windows(TestCase):
    def test_reserves_and_weights(self):
        for spare in (0.01, 1, 30, 600, 86400):
            floors = [7, 8, 0, 0]
            kw = {"protected": 3, "weights": [1, 1, 2, 3], "lower": [0, 0, 10, 2]}
            old = resources.service_windows(30 + spare, floors, **kw)
            a, b, c, d = resources.service_windows(30 + spare, floors, section=True, **kw)
            self.assertAlmostEqual(a - 7, min(spare / 100, 1.75))
            self.assertEqual(b, 8)
            self.assertGreater(c, 10)
            self.assertGreater(d, 2)
            self.assertAlmostEqual(3 * (c - 10), 2 * (d - 2))
            self.assertGreaterEqual(c - 10 + 1e-10, 0.99 * (old[2] - 10))
            self.assertAlmostEqual(a + b + c + d + 3, 30 + spare)
        with self.assertRaisesRegex(ValueError, resources.MANDATORY_MISS):
            resources.service_windows(30, floors, section=True, **kw)

    def test_boundaries(self):
        for floor in (0, 0.1, 0.249, 0.25, 1):
            old = resources.service_windows(100, [floor, 0], protected=1, dispatch=True)
            revised = resources.service_windows(
                100, [floor, 0], protected=1, dispatch=True, section=True
            )
            if floor < 0.25:
                self.assertEqual(old, revised)
            else:
                self.assertEqual(revised[0], floor * 1.25)
        for floors in ([0, 3], [2, 3]):
            self.assertEqual(
                resources.service_windows(100, floors, protected=1),
                resources.service_windows(100, floors, protected=1, section=True),
            )
        with self.assertRaises(ValueError):
            resources.service_windows(
                2**48 + 0.5, [0.25, 0], protected=0, lower=[0, 2**48], section=True
            )

    def test_only_active_isolated_measured_section(self):
        def graph(store, rid, history, sizes, **kwargs):
            sizes["here"] = 11500
            return {"here": (role, ()), "next": ("verify", ("here",))}

        with TemporaryDirectory() as folder, Client(folder) as c:
            store = c._store
            wid = c.add_worker("mock", endpoint="http://127.0.0.1:18999/v1")
            worker = store.get_worker(wid)
            with (
                submission.intake(store, "fixture", "Example") as s,
                patch.object(allocation, "samples") as history,
                patch.object(store, "get_run", return_value={"max_calls": 16, "calls_made": 3}),
                patch.object(store, "remaining_time", return_value=600) as clock,
                patch.object(allocation, "_forecast_graph", graph),
                patch.object(allocation, "commitments", return_value=([], 0)) as bookings,
                patch.object(allocation, "_recovering_draft", return_value=False),
                patch.object(store, "list_attempts", return_value=[]) as attempts,
            ):
                req = SimpleNamespace(meta={})
                args = (s, req, {"kind": "solve", "attempt": "here"}, worker, False)
                for role in ("read", "read:merge:14", "read:Revisit:14", "tool", SECTION):
                    history.return_value = {role: {"conservative": 4}}
                    self.assertEqual(allocation.cutoff(*args, queued=True), 4)
                    self.assertNotIn("section_extra_s", req.meta)
                    self.assertEqual(allocation.cutoff(*args), 5 if role == SECTION else 4)
                self.assertEqual(req.meta["section_extra_s"], 1)
                self.assertEqual(req.meta["request_floor_s"], 4)
                self.assertEqual(s.events("allowance")[-1]["data"]["section_extra_s"], 1)
                for slots, busy, unknown, sibling in (
                    (1, [], 1, False),
                    (1, [(0, 0, 2)], 0, False),
                    (2, [], 0, False),
                    (1, [], 0, True),
                ):
                    attempts.return_value = (
                        [{"id": "sib", "status": "dispatched"}] if sibling else []
                    )
                    bookings.return_value = busy, unknown
                    with patch.object(store, "service_slots", slots):
                        self.assertEqual(allocation.cutoff(*args), 4)
                        self.assertNotIn("section_extra_s", req.meta)
                clock.return_value = None
                self.assertIsNone(allocation.cutoff(*args))

    def test_later_job_sees_occupied_lane_until_cutoff(self):
        with TemporaryDirectory() as folder, Client(folder) as c:
            wid = c.add_worker("mock", endpoint="http://127.0.0.1:18999/v1")
            store = c._store
            worker = store.get_worker(wid)
            first = c.submit_prompt("Report dates.", worker=wid, plan=False)
            active = {"id": "active", "run_id": first.id, "task_id": "reader"}
            graph = {"active": (SECTION, ()), "next": ("verify", ("active",))}
            with (
                submission.intake(store, "fixture", "Later") as s,
                patch.object(store, "get_attempt", return_value=active),
                patch.object(store, "list_attempts", return_value=[active]),
                patch.object(allocation, "_forecast_graph", return_value=graph),
                patch.object(allocation, "samples", return_value={SECTION: {"conservative": 4}}),
                patch.object(allocation, "time", SimpleNamespace(monotonic=lambda: 4.5)),
            ):
                for interval, wait in ((resources.ExtendedSection(0, 5), 0.5), ((0, 5), 0)):
                    with patch.dict(store.active_sends, active=interval):
                        busy, unknown = allocation.commitments(s, worker)
                        self.assertEqual(unknown, 1)
                        self.assertAlmostEqual(resources.first_free(1, busy), wait)
            first.halt()

    def test_tool_round_does_not_reset_deadline(self):
        @contextmanager
        def slot(wait, stopped):
            time.sleep(0.03)
            yield

        @contextmanager
        def admission():
            time.sleep(0.02)
            yield

        waits, intervals = [], []

        def send(url, payload, headers, timeout):
            waits.append(timeout)
            return dict(reply('MYRMIA {"list":0}' if len(waits) == 1 else "Blue 15"), model="mock")

        req = WorkerRequest(
            prompt="Report Blue.",
            timeout_s=2,
            meta={
                "slot": slot,
                "admission": admission,
                "allowance": lambda: 3,
                "service": intervals.append,
                "request_floor_s": 0.8,
                "continuation_s": 0.4,
                "exchange": lambda _: '{"files":[]}',
                "next_round": lambda: True,
                "lookups": 1,
                "max_tool_rounds": 2,
                "document_window": 8192,
                "project_window": 8192,
                "section": True,
            },
            lookup=lambda **kwargs: [],
        )
        with patch("myrmia.workers.openai_compat._post_json", side_effect=send):
            started = time.monotonic()
            result = OpenAICompatWorker("fixture", model="mock").run(req)
        self.assertTrue(result.ok, result.error)
        (start1, end1), released1, (start2, end2), released2 = intervals
        self.assertIsNone(released1)
        self.assertIsNone(released2)
        self.assertAlmostEqual(end1, started + 2 - 0.4, delta=0.02)
        self.assertAlmostEqual(end1, end2, delta=0.001)
        self.assertGreaterEqual(start2 - start1, 0.05)
        first, second = waits
        self.assertLessEqual(first, end1 - start1)
        self.assertLessEqual(second, end2 - start2)
        self.assertLessEqual(first, 1.56)
        self.assertLess(second, first - 0.04)
