"""Resuming work must preserve history, limits and completed dependencies."""

import time
import unittest
from pathlib import Path
from unittest.mock import patch

from myrmia.board import change
from myrmia.demo import submit_demo
from tests.helpers import Scenario
from tests.test_models import reply


class ContinuationTests(unittest.TestCase):
    def test_budget_failure_reuses_successful_children(self):
        with Scenario() as sc:
            sc.controller.scripted_responders.clear()
            rid = submit_demo(sc.store, max_calls=3)
            run = sc.controller.run_until_complete(rid, timeout=4)
            self.assertEqual(run["status"], "failed")
            before = [t["id"] for t in sc.store.list_tasks(run_id=rid) if t["status"] == "done"]
            self.assertEqual(len(before), 2)
            args = dict(run_id=rid, max_calls=None, deadline=None, note="Use milliseconds")
            change(sc.controller, "/api/continue", args)
            with self.assertRaises(ValueError):
                change(sc.controller, "/api/continue", args)
            run = sc.controller.run_until_complete(rid, timeout=4)
            self.assertEqual((run["status"], run["calls_made"]), ("completed", 5))
            self.assertIsNone(run["max_calls"])
            self.assertIsNone(run["deadline"])
            for tid in before:
                self.assertEqual(len(sc.store.list_attempts(task_id=tid)), 1)
            self.assertEqual(len(list(Path(sc.state_dir, "runs", rid, "versions").iterdir())), 5)

    def test_unlimited_runs_beyond_initial_repair_ceiling_and_revises(self):
        with (
            Scenario() as sc,
            patch(
                "myrmia.workers.openai_compat._post_json",
                side_effect=[reply("bad")] * 4 + [reply("yes"), reply("yes")],
            ) as post,
        ):
            wid = sc.store.upsert_worker(
                "local",
                "openai",
                "test",
                endpoint="http://127.0.0.1:1234/v1",
                model="chat",
                est_cost_per_call=0,
            )
            body = dict(
                worker=wid,
                goal="Write x",
                filename="file.txt",
                check="yes",
                mode="exact",
                max_calls=None,
                deadline=None,
            )
            rid = change(sc.controller, "/api/submit", body)["run_id"]
            run = sc.controller.run_until_complete(rid, timeout=4)
            self.assertEqual((run["status"], run["calls_made"]), ("completed", 5))
            with self.assertRaisesRegex(ValueError, "Describe"):
                change(sc.controller, "/api/continue", dict(run_id=rid))
            change(
                sc.controller,
                "/api/continue",
                dict(run_id=rid, note="Review it again", max_calls=1, deadline="5m"),
            )
            run = sc.controller.run_until_complete(rid, timeout=4)
            self.assertEqual(
                (run["status"], run["calls_made"], run["max_calls"]), ("completed", 6, 6)
            )
            self.assertIn("Review it again", post.call_args.args[1]["messages"][-1]["content"])
            self.assertGreater(run["deadline"], time.time())

    def test_halt_and_expiration_require_renewed_consent(self):
        with Scenario() as sc:
            for halt in [True, False]:
                rid = sc.controller.submit(
                    "job", worker_id="w-script", deadline_s=0.001, cloud_budget=None
                )
                if halt:
                    sc.controller.halt(rid)
                else:
                    time.sleep(0.005)
                    sc.controller.tick()
                args = dict(run_id=rid, max_calls=2, deadline=None)
                with self.assertRaisesRegex(ValueError, "Authorize"):
                    change(sc.controller, "/api/continue", args)
                change(sc.controller, "/api/continue", dict(args, allow_cloud=True))
                self.assertEqual(
                    sc.controller.run_until_complete(rid, timeout=4)["status"], "completed"
                )
