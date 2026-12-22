"""Mixed service windows, protected work and admission before actual transport."""

from math import inf, nan
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client, allocation, resources, submission
from myrmia.resources import service_windows


class DispatchRoom(unittest.TestCase):
    def test_hold_censored_work_and_share_only_the_remainder(self):
        for spare in (0.001, 2, 15, 500, 86000):
            args = dict(protected=3, weights=[1, 1, 3, 1], lower=[0, 15, 0, 0])
            previous = service_windows(20.1 + spare, [0.1, 0, 0, 2], **args)
            current = service_windows(20.1 + spare, [0.1, 0, 0, 2], dispatch=True, **args)
            self.assertEqual(previous[0], 0.1)
            self.assertAlmostEqual(current[0], min(0.25, 0.1 + spare * 0.01))
            self.assertAlmostEqual(sum(current), 17.1 + spare)
            self.assertEqual(current[3], 2)
            self.assertAlmostEqual(3 * (current[1] - 15), current[2])
            self.assertGreaterEqual(current[2] + 1e-10, previous[2] * 0.99)
            self.assertGreater(current[1], 15)

    def test_tiny_relative_weights_do_not_inflate_the_pool(self):
        windows = service_windows(
            600, [0.1, 0, 0], weights=[1, 1e-323, 1.5e-323], protected=1, dispatch=True
        )
        self.assertEqual(windows, [0.25, 239.5, 359.25])
        self.assertEqual(sum(windows), 599)

    def test_unrepresentable_spare_cannot_grow_or_shrink(self):
        bound = 2.0**48
        for dispatch in (True, False):
            with self.assertRaises(ValueError):
                service_windows(
                    bound + 0.1 + 0.1875,
                    [0.1, 0, 0],
                    protected=0,
                    lower=[0, bound, 0],
                    dispatch=dispatch,
                )
            with self.assertRaises(ValueError):
                service_windows(
                    0.852, [0.1, 0, 0], protected=0, weights=[1, 1e-323, 1], dispatch=dispatch
                )
            with self.assertRaises(ValueError):
                service_windows(
                    1e308, [0.1, 0, 0], protected=0, weights=[1, 3e-16, 1e308], dispatch=dispatch
                )
            with self.assertRaises(ValueError):
                service_windows(1.5e-323, [0, 0], protected=0, dispatch=dispatch)

    def test_no_mixed_fast_first_operation(self):
        for floors in ([0, 0], [0, 0.1], [0.25, 0], [0.1, 0.1], [0.1], [0, 2, 0]):
            self.assertEqual(
                service_windows(10, floors, protected=1),
                service_windows(10, floors, protected=1, dispatch=True),
            )
        with self.assertRaisesRegex(ValueError, "cannot fit"):
            service_windows(3, [0.1, 0, 1], lower=[0, 1, 0], protected=1, dispatch=True)

    def test_reject_invalid_windows_before_reserving(self):
        for estimates, options in [
            ([], {}),
            ([0.1, -0.01, 0], {}),
            ([0.1, 0], dict(protected=-0.01)),
            ([0.1, 0], dict(lower=[0])),
            ([0.1, 0], dict(weights=[])),
            ([0.1, 0, 0], dict(weights=[1, 1e308, 1e308])),
            ([0.1, 0], dict(weights=[1, nan])),
            ([0.1, 0], dict(lower=[inf, 0])),
            ([0.1, 0], dict(weights=[1, 0])),
            ([0.1, 0], dict(lower=[1, 0])),
            ([0.1, 0], dict(lower=[0, -1])),
            ([0.1, inf], {}),
        ]:
            with self.subTest(options=options, estimates=estimates), self.assertRaises(ValueError):
                service_windows(20, estimates, **dict(dict(protected=1, dispatch=True), **options))

    def test_queue_and_busy_intervals_keep_their_original_limits(self):
        with tempfile.TemporaryDirectory() as folder, Client(folder) as client:
            store = client._store
            wid = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            worker = store.get_worker(wid)
            with (
                submission.intake(store, "fixture", "Example") as s,
                patch.object(allocation, "samples", return_value={"draft": {"conservative": 0.1}}),
            ):
                s.limits(16, 600)
                for slots, busy, unknown in [
                    (1, [], 0),
                    (1, [], 1),
                    (1, [(0, 0.12, 0.3)], 0),
                    (2, [(0, 0, 0.3), (1, 0.12, 0.3)], 0),
                    (2, [], 0),
                ]:
                    self.assertEqual(resources.first_free(slots, busy), 0)
                    with (
                        patch.object(store, "service_slots", slots),
                        patch.object(allocation, "commitments", return_value=(busy, unknown)),
                    ):
                        args = (s, SimpleNamespace(meta={}), dict(kind="draft"), worker, True)
                        self.assertEqual(allocation.cutoff(*args, queued=True), 0.1)
                        expected = 0.25 if slots == 1 and not busy and not unknown else 0.1
                        self.assertEqual(allocation.cutoff(*args), expected)

    def test_history_window_still_retains_recent_timeouts(self):
        with tempfile.TemporaryDirectory() as folder, Client(folder) as client:
            store = client._store
            wid = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            worker = store.get_worker(wid)
            with submission.intake(store, "fixture", "Example") as s:
                key = allocation.identity(worker, store.service_slots, s)
                allocation.timing(s, worker, "tool", 7, False, turn="timeout")
                for _ in range(95):
                    allocation.timing(s, worker, "tool", 0.001, True)

                def price():
                    estimate = allocation.samples(store, key)["tool"]["conservative"]
                    return service_windows(20, [estimate, 0], protected=1, dispatch=True)[0]

                self.assertEqual(price(), 8.75)
                allocation.timing(s, worker, "tool", 0.001, True)
                self.assertEqual(price(), 0.25)

    def test_dispatched_sibling_and_recovery_pricing(self):
        # Use the same two-operation graph at the queue and at dispatch.
        def graph(store, rid, history, sizes, **kwargs):
            sizes["current"] = 4096
            return {"current": ("read", ()), "next": ("verify", ("current",))}

        with tempfile.TemporaryDirectory() as folder, Client(folder) as client:
            store = client._store
            wid = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            worker = store.get_worker(wid)
            with (
                submission.intake(store, "fixture", "Example") as s,
                patch.object(allocation, "samples", return_value={"read": {"conservative": 0.1}}),
                patch.object(store, "get_run", return_value={"max_calls": 16, "calls_made": 3}),
                patch.object(store, "remaining_time", return_value=600),
                patch.object(allocation, "_forecast_graph", graph),
                patch.object(allocation, "commitments", return_value=([], 0)),
                patch.object(allocation, "_recovering_draft", return_value=True),
                patch.object(store, "list_attempts", return_value=[]) as attempts,
            ):
                req = SimpleNamespace(meta={})
                args = (s, req, dict(kind="solve", attempt="current"), worker, False)
                allocation.cutoff(*args, queued=True)
                self.assertEqual(req.meta["recovery"]["previous_s"], 0.1)
                self.assertEqual(allocation.cutoff(*args), 0.25)
                attempts.return_value = [dict(id="sibling", status="dispatched")]
                self.assertEqual(allocation.cutoff(*args), 0.1)
