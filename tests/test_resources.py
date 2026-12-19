"""Offline resource profiles. Durations are fixtures, never benchmark results."""

import unittest

from myrmia.resources import Step, schedule, allocate, workload, minimum


class ResourceTests(unittest.TestCase):
    def test_pricing(self):
        profile = dict(solve=75, verify=50, save=10)
        route = workload(parts=3, profile=profile)
        self.assertEqual(schedule(route, 1, 464).status, "forecast_miss")
        self.assertEqual(schedule(route, 1).finish, 510)
        self.assertLessEqual(schedule(route, 2, 464).finish, 385)
        self.assertEqual(schedule(workload(profile=profile), 1).finish, 135)
        self.assertEqual(minimum(readers=13), 15)
        self.assertEqual(minimum(parts=2, exact=True), 5)
        self.assertEqual(minimum(parts=3, browser=True), 9)

    def test_nonpreemptible_review(self):
        steps = workload(parts=3, profile=dict(solve=10, verify=10, save=1))
        self.assertNotEqual(schedule(steps, 2, 55).status, "fits")
        plan = schedule(steps, 2, 61)
        self.assertEqual(plan.finish, 61)
        for i in range(3):
            lane, _, end = plan.intervals[f"part-{i}"]
            self.assertEqual(plan.intervals[f"part-{i}-check"][:2], (lane, end))

    def test_reorder(self):
        graph = [Step(str(i), cost) for i, cost in enumerate([3, 3, 2, 2, 2])]
        self.assertEqual(schedule(graph, 2, 6, search=1).status, "search_exhausted")
        result = schedule(graph, 2, 6)
        self.assertEqual(result.status, "fits")
        self.assertEqual(result.finish, 6)
        self.assertEqual(schedule(graph, 2, 6, busy=[(0, 0, 2)]).status, "forecast_miss")

    def test_uneven_floors(self):
        self.assertEqual(allocate(130, [0, 0, 0], protected=10), [40, 40, 40])
        self.assertEqual(allocate(130, [30, 30, 0], protected=10), [50, 50, 20])
        with self.assertRaises(ValueError):
            allocate(69, [30, 30, 0], protected=10)

    def test_graph(self):
        with self.assertRaisesRegex(ValueError, "cycle"):
            schedule([Step("x", 1, ("y",)), Step("y", 1, ("x",))], 2)
        with self.assertRaisesRegex(ValueError, "dependency"):
            schedule([Step("x", 1, ("z",))], 1)
        s = schedule([Step("a", 2), Step("b", 3, ("a",))], 2, 9, busy=[(0, 0, 4)])
        self.assertEqual(s.finish, 5)
        self.assertEqual(s.latest["a"], 4)


class AdmissionTests(unittest.TestCase):
    def test_hold_survives_controller_loss(self):
        import os
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from myrmia.admission import Capacity

        with tempfile.TemporaryDirectory() as d:
            a, b = Capacity(directory=Path(d)), Capacity(directory=Path(d))
            endpoint = "http://localhost:19298/v1"

            def use(capacity):
                return capacity.lease(endpoint, 0.05, lambda: False)

            with self.assertRaises(TimeoutError):
                with use(a):
                    with self.assertRaisesRegex(ValueError, "queued"):
                        with use(b):
                            self.fail()
                    raise TimeoutError()
            self.assertGreater(os.stat(next(Path(d).iterdir())).st_size, 0)
            with patch.object(b, "_idle", return_value=False):
                with self.assertRaisesRegex(ValueError, "active"):
                    with use(b):
                        self.fail()
            with patch.object(b, "_idle", return_value=None):
                with self.assertRaisesRegex(ValueError, "Reconcile"):
                    with use(b):
                        self.fail()
            with patch.object(b, "_idle", side_effect=[False, True]) as probe:
                with b.lease(endpoint, 1, lambda: False):
                    self.assertEqual(probe.call_count, 2)
            with use(a):
                pass

    def test_deadline_is_whole_operation(self):
        from myrmia.admission import bounded
        import time
        import threading

        stop = threading.Event()
        start = time.monotonic()
        try:
            with self.assertRaises(TimeoutError):
                bounded(lambda: stop.wait(5), 0.05)
        finally:
            stop.set()
        self.assertLess(time.monotonic() - start, 1)

    def test_timeout_can_prevent_delayed_start_but_never_refund_a_started_call(self):
        from myrmia.admission import NotSent, transmit
        import threading
        import time

        posted, cancelled, release = threading.Event(), threading.Event(), threading.Event()
        late = threading.Event()
        count = 0

        def delayed():
            nonlocal count
            count += 1
            if count == 2:
                release.wait(2)
            return 2

        try:
            with self.assertRaises(NotSent):
                transmit(
                    lambda timeout: late.set(),
                    time.monotonic() + 0.1,
                    delayed,
                    lambda: False,
                    cancelled.set,
                )
            self.assertTrue(cancelled.is_set())
            cancelled.clear()

            def start(timeout):
                posted.set()
                release.wait(2)

            with self.assertRaises(TimeoutError):
                transmit(start, time.monotonic() + 0.1, None, lambda: False, cancelled.set)
            self.assertTrue(posted.is_set())
            self.assertFalse(cancelled.is_set())
        finally:
            release.set()
        self.assertFalse(late.wait(0.05))

    def test_stalled_setup_cannot_send_late_or_release_slot(self):
        from myrmia.admission import Capacity, transmit
        from myrmia.workers.openai_compat import _post_json
        from unittest.mock import Mock, patch
        from pathlib import Path
        import tempfile
        import threading
        import time

        entered, release, exited = threading.Event(), threading.Event(), threading.Event()
        opener = Mock()
        endpoint = "http://127.0.0.1:18543/v1"

        def setup(*args):
            entered.set()
            release.wait(2)
            return opener

        def operation(timeout):
            try:
                return _post_json(endpoint, {}, timeout=timeout)
            finally:
                exited.set()

        with (
            tempfile.TemporaryDirectory() as folder,
            patch("urllib.request.build_opener", side_effect=setup),
            patch.object(Capacity, "_idle", return_value=True),
        ):
            a, b = Capacity(directory=Path(folder)), Capacity(directory=Path(folder))
            try:
                with self.assertRaises(TimeoutError), a.lease(endpoint, 1, lambda: False):
                    transmit(operation, time.monotonic() + 0.15, None, lambda: False, lambda: None)
                self.assertTrue(entered.is_set())
                with (
                    self.assertRaisesRegex(ValueError, "queued"),
                    b.lease(endpoint, 0.06, lambda: False),
                ):
                    self.fail("The sender still owns its slot")
            finally:
                release.set()
                self.assertTrue(exited.wait(1))
            with b.lease(endpoint, 1, lambda: False):
                opener.open.assert_not_called()

    def test_ssh_setup_cutoff(self):
        from myrmia.admission import transmit
        from myrmia.servers import ssh_json
        from unittest.mock import MagicMock, patch
        import threading
        import time

        opened, release, exited = threading.Event(), threading.Event(), threading.Event()
        channel = MagicMock()

        def delayed(*args):
            opened.set()
            release.wait(2)
            return channel

        def request(timeout):
            try:
                return ssh_json(
                    "ssh://gpu:11434/v1", "chat/completions", {"model": "test"}, timeout
                )
            finally:
                exited.set()

        with patch("myrmia.servers._channel", side_effect=delayed):
            try:
                with self.assertRaises(TimeoutError):
                    transmit(request, time.monotonic() + 0.15, None, lambda: False, lambda: None)
                self.assertTrue(opened.is_set())
            finally:
                release.set()
                self.assertTrue(exited.wait(1))
            channel.__enter__.return_value.request.assert_not_called()

    def test_model_profiles(self):
        from myrmia.resources import profile

        self.assertEqual(profile({"verify": [(2, True), (5, True), (15, False)]}), {})
        self.assertEqual(profile({"verify": [(5, True)] * 3})["verify"]["conservative"], 6.25)
        self.assertEqual(profile({"solve": [(0.0001, True)] * 3})["solve"]["conservative"], 0.1)


class RecoveryTests(unittest.TestCase):
    def test_partial_publish_is_invisible(self):
        from myrmia import artifacts
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            paths = ["versions/a/nested/foo", "versions/a/bar"]
            for name in paths:
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(name)
            states = iter([False, True])
            with self.assertRaisesRegex(ValueError, "Stopped"):
                artifacts.publish(root, "a", paths, stopped=lambda: next(states))
            self.assertFalse((root / "artifacts/a").exists())
            for name in artifacts.publish(root, "a", paths):
                self.assertEqual((root / name).read_text(), name.replace("artifacts", "versions"))

    def test_long_route(self):
        ops = workload(readers=3000, profile=dict(read=2, solve=4, verify=3, save=1))
        self.assertEqual(schedule(ops, 2).finish, 6008)

    def test_zero_time_successor(self):
        route = [Step("solve", 1), Step("save", 0, ("solve",))]
        self.assertEqual(schedule(route, 1, 10).latest, {"solve": 9, "save": 10})
