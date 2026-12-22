"""Drive a completed local run through cleanup without rewriting terminal states."""

from concurrent.futures import Future
from threading import Event, Thread
import unittest
from unittest.mock import patch

from myrmia import store as st
from tests.helpers import Scenario


class DriverCleanup(unittest.TestCase):
    def setUp(self):
        self.sc = Scenario(responder=lambda req: "PASS")
        self.addCleanup(self.sc.close)
        self.store = self.sc.store
        self.ctrl = self.sc.controller
        self.rid = self.ctrl.submit("List.", check_spec="A short reply", max_calls=10)
        self.end = self.drive()
        self.assertEqual(self.end["status"], st.RUN_COMPLETED)
        # The synchronous verifier has no worker callback that can remove our stand-in.
        self.aid = next(
            a["id"] for a in self.store.list_attempts(run_id=self.rid) if a["kind"] == "verify"
        )

    def drive(self, timeout=3, **options):
        return self.ctrl.run_until_complete(
            self.rid, poll_interval=0.001, timeout=timeout, **options
        )

    def hold(self):
        wait = Future()
        with self.ctrl._inflight_lock:
            self.ctrl._inflight[self.aid] = wait
            self.ctrl._inflight["another"] = Future()
        self.addCleanup(self.ctrl._forget, "another")
        self.addCleanup(self.ctrl._forget, self.aid)
        return wait

    def test_success_waits_for_current_attempt_only(self):
        wait = self.hold()
        entered = Event()
        old = wait.done
        result = []
        with patch.object(wait, "done", side_effect=lambda: entered.set() or old()):
            worker = Thread(target=lambda: result.append(self.drive()))
            worker.start()
            try:
                self.assertTrue(entered.wait(1))
                self.assertFalse(result)
            finally:
                wait.set_result(None)
                worker.join(4)
        self.assertEqual(result, [self.end])
        self.assertEqual(self.drive(0), self.end)
        with self.assertRaisesRegex(ValueError, "Describe what"):
            self.ctrl.continue_run(self.rid, None, "", 2, None)

    def test_cleanup_expiry_does_not_rewrite_completed_run(self):
        self.hold()
        attempts = self.store.list_attempts(run_id=self.rid)
        with self.assertRaisesRegex(TimeoutError, self.rid + " completed"):
            self.drive(0.01)
        self.assertEqual(self.store.get_run(self.rid), self.end)
        self.assertEqual(self.store.list_attempts(run_id=self.rid), attempts)
        with self.assertRaisesRegex(ValueError, "outstanding calls"):
            self.ctrl.continue_run(self.rid, None, "change", 2, None)

    def test_guidance_during_cleanup(self):
        original = self.ctrl.wait_for_cleanup
        seen = []

        def change(rid, end, **kwargs):
            ids = original(rid, end, **kwargs)
            seen.append(ids)
            if len(seen) == 1:
                self.store.add_guidance(rid, "Make the wording shorter.")
            return ids

        with patch.object(self.ctrl, "wait_for_cleanup", change):
            result = self.drive()
        self.assertEqual(result["status"], st.RUN_COMPLETED)
        self.assertEqual(len(seen), 2)
        self.assertTrue(seen[0] < seen[1])

    def test_recheck_a_new_completion(self):
        original = self.ctrl.wait_for_cleanup
        seen = []

        def change(rid, end, **kwargs):
            ids = original(rid, end, **kwargs)
            seen.append(ids)
            if len(seen) == 1:
                self.store.add_guidance(rid, "Make the wording shorter.")
                with patch.object(self.ctrl, "wait_for_cleanup", original):
                    self.drive()
            return ids

        with patch.object(self.ctrl, "wait_for_cleanup", change):
            result = self.drive()
        self.assertEqual(result["status"], st.RUN_COMPLETED)
        self.assertEqual(len(seen), 2)
        self.assertTrue(seen[0] < seen[1])

    def test_expiry_during_a_second_completion(self):
        original = self.ctrl.wait_for_cleanup

        def change(rid, end, **kwargs):
            ids = original(rid, end, **kwargs)
            self.store.add_guidance(rid, "Use fewer words.")
            with patch.object(self.ctrl, "wait_for_cleanup", original):
                self.drive()
            return ids

        with patch.object(self.ctrl, "wait_for_cleanup", change):
            # The second completion occurs after the first wait has expired.
            with self.assertRaisesRegex(
                TimeoutError, "completed again but local cleanup timed out"
            ):
                self.ctrl._settle_completed(self.end, 0)
        self.assertEqual(self.store.get_run(self.rid)["status"], st.RUN_COMPLETED)

    def test_status_changed_between_last_poll_and_timeout(self):
        for state in (st.RUN_FAILED, st.RUN_HALTED, st.RUN_NEEDS_TEST):
            self.store.set_run_status(self.rid, st.RUN_COMPLETED)

            def expire(rid, end, **kwargs):
                self.store.set_run_status(rid, state)
                raise TimeoutError(rid)

            with patch.object(self.ctrl, "wait_for_cleanup", expire):
                self.assertEqual(self.drive()["status"], state)

    def test_halt_ends_unlimited_cleanup_while_old_worker_is_pending(self):
        from myrmia.controller import halt_run

        pending = self.hold()
        entered = Event()
        old = pending.done
        result = []
        with patch.object(pending, "done", side_effect=lambda: entered.set() or old()):
            worker = Thread(target=lambda: result.append(self.drive(None)))
            worker.start()
            try:
                self.assertTrue(entered.wait(2))
                self.store.add_guidance(self.rid, "Use shorter wording.")
                halt_run(self.store, self.rid)
                worker.join(2)
                self.assertFalse(worker.is_alive())
                self.assertFalse(pending.done())
                self.assertEqual(result[0]["status"], st.RUN_HALTED)
            finally:
                pending.set_result(None)
                worker.join(3)

    def test_cleanup_timeout_after_reopening(self):
        self.hold()
        for status in (st.RUN_ACTIVE, st.RUN_FAILED, st.RUN_HALTED, st.RUN_NEEDS_TEST):
            self.store.set_run_status(self.rid, st.RUN_COMPLETED)
            original = self.ctrl.wait_for_cleanup

            def change(rid, end, **kwargs):
                self.store.set_run_status(rid, status)
                return original(rid, end, **kwargs)

            with patch.object(self.ctrl, "wait_for_cleanup", change):
                if status == st.RUN_ACTIVE:
                    with self.assertRaisesRegex(TimeoutError, "reopened"):
                        self.drive(0.005)
                else:
                    self.assertEqual(self.drive(0.005)["status"], status)
            self.assertEqual(self.store.get_run(self.rid)["status"], status)

    def test_concurrent_stop_or_publication_during_last_poll(self):
        for stall in (True, False):
            for status in (st.RUN_COMPLETED, st.RUN_HALTED, st.RUN_FAILED, st.RUN_NEEDS_TEST):
                self.store.set_run_status(self.rid, st.RUN_ACTIVE)
                with (
                    patch.object(self.ctrl, "tick", return_value=False),
                    patch(
                        "myrmia.controller.time.sleep",
                        side_effect=lambda _: self.store.set_run_status(self.rid, status),
                    ),
                    patch.object(
                        self.ctrl, "wait_for_cleanup", wraps=self.ctrl.wait_for_cleanup
                    ) as clean,
                ):
                    run = self.drive(3 if stall else 1e-12, stall_rounds=0 if stall else 200)
                    self.assertEqual(run["status"], status)
                    self.assertEqual(clean.call_count, int(status == st.RUN_COMPLETED))


class DriverCLI(unittest.TestCase):
    def test_submit_wait_reports_cleanup_timeout_and_preserves_result(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from tempfile import TemporaryDirectory

        from myrmia import Client, cli
        from myrmia.controller import Controller
        from tests.test_models import reply

        with TemporaryDirectory() as home:
            with Client(home) as client:
                worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            out = StringIO()
            with (
                patch("myrmia.documents._get_json", return_value={}),
                patch(
                    "myrmia.workers.openai_compat._post_json",
                    side_effect=[reply("Blue"), reply("PASS")],
                ),
                patch.object(Controller, "wait_for_cleanup", side_effect=TimeoutError),
                redirect_stdout(out),
                self.assertRaisesRegex(SystemExit, "completed but local cleanup timed out"),
            ):
                cli.main(
                    [
                        "--state-dir",
                        home,
                        "submit",
                        "Name a color",
                        "--check",
                        "A color",
                        "--worker",
                        worker,
                        "--wait",
                        "--timeout",
                        "5",
                    ]
                )
            with Client(home) as client:
                run = client.run(out.getvalue().strip())
                self.assertEqual(run.status, "completed")
                self.assertEqual(run.artifacts()[0].read_text(), "Blue")
