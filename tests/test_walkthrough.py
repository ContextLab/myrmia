"""Run the README scenarios against the actual controller and its saved files."""

import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from myrmia import demo
from myrmia.board import change, local_endpoint, submit
from myrmia.controller import Controller, create_run_tree
from myrmia.store import Store
from myrmia.workers.openai_compat import _safe_workspace_path, local_chat_model
from tests.helpers import Scenario


class Walkthrough(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(temp.name)
        self.addCleanup(self.store.close)
        self.controller = Controller(self.store)
        self.addCleanup(self.controller.close)

    def start(self, calls=8):
        self.rid = demo.submit_demo(self.store, max_calls=calls)
        self.root = self.store.get_run(self.rid)["root_task_id"]
        self.folder = Path(self.store.state_dir, "runs", self.rid)
        return self.rid

    def checks(self):
        return [
            json.loads(e["detail"])
            for e in self.store.list_events(self.rid)
            if e["type"] == "check" and e["task_id"] == self.root
        ]

    def drive(self):
        return self.controller.run_until_complete(self.rid, poll_interval=0.005, timeout=4)

    def test_versioned_repair_and_completed_guidance(self):
        self.start()
        run = self.drive()
        self.assertEqual(
            (run["status"], run["calls_made"], run["budget_reserved"]), ("completed", 5, 0)
        )
        self.assertEqual(len(self.store.list_tasks(run_id=self.rid)), 4)
        first, second = self.checks()
        self.assertEqual([first["observed"], second["observed"]], ["A → B", "B → A"])
        for version, verdict in [(first, "FAIL"), (second, "PASS")]:
            data = (self.folder / version["check"]).read_text()
            self.assertTrue(data.startswith(verdict))
            self.assertIn(version["files"][0], data)
        self.assertIn("A,2\nB,1500", (self.folder / first["files"][0]).read_text())
        published = list(self.folder.glob("artifacts/*/report.csv"))
        self.assertEqual(len(published), 1)
        self.assertEqual(published[0].read_text(), demo.REPORT_EXPECTED)
        self.store.add_guidance(self.rid, "Keep timestamps in ms.")
        self.assertEqual(self.drive()["calls_made"], 6)
        self.assertTrue(self.store.list_guidance(self.rid)[0]["acked_at"])
        self.assertEqual(len(self.checks()), 3)
        self.assertEqual(self.drive()["calls_made"], 6)

    def test_exhaustion_preserves_first_report(self):
        self.start(calls=3)
        run = self.drive()
        self.assertEqual(run["status"], "failed")
        self.assertEqual(run["calls_made"], 3)
        self.assertIn("budget", run["error"])
        self.assertFalse(list(self.folder.glob("artifacts/*/report.csv")))
        self.assertEqual(len(self.checks()), 1)
        self.assertFalse(self.checks()[0]["passed"])
        self.assertTrue((self.folder / self.checks()[0]["files"][0]).is_file())

    def test_halt_inflight_repair(self):
        gate = threading.Event()
        entered = threading.Event()

        def responder(request):
            if request.meta["task_id"].endswith("-repair"):
                entered.set()
                gate.wait(5)
            return demo._respond(request)

        self.controller.scripted_responders["csv-demo"] = responder
        self.start()
        try:
            for _ in range(200):
                self.controller.tick()
                if entered.wait(0.01):
                    break
            self.assertTrue(entered.is_set())
            self.controller.halt(self.rid)
        finally:
            gate.set()
        self.controller.close()
        self.assertEqual(self.store.get_run(self.rid)["status"], "halted")
        self.assertEqual(self.store.list_attempts(run_id=self.rid)[-1]["status"], "late")
        self.assertEqual(len(self.checks()), 1)
        self.assertFalse(list(self.folder.glob("artifacts/*/report.csv")))

    def test_subtree_halt_leaves_sibling_schedulable(self):
        self.start()
        self.controller.halt(self.rid, self.rid + ":read-ms")
        self.assertEqual(self.drive()["status"], "failed")
        self.assertEqual(self.store.get_task(self.rid + ":read-seconds")["status"], "done")
        self.assertEqual(self.store.get_task(self.rid + ":read-ms")["status"], "halted")
        self.assertFalse(self.checks())

    def test_invalid_plan_rolls_back_and_does_not_notify(self):
        seen = []
        self.store.subscribe(seen.append)
        with self.assertRaises(ValueError):
            create_run_tree(
                self.store,
                "bad",
                plan={"root": {"title": "root", "goal": "x", "children": ["bad"]}},
            )
        self.assertEqual(self.store.list_runs(), [])
        self.assertFalse(seen)

    def test_ambiguous_paid_dispatch_is_not_reissued(self):
        self.store.upsert_worker("paid", "openai", "paid", est_cost_per_call=1)
        rid = self.controller.submit("job", worker_id="paid", cloud_budget=2)
        tid = self.store.get_run(rid)["root_task_id"]
        self.store.set_task_status(tid, "running")
        self.store.reserve(rid, tid, "lost", "paid", "solve", 1)
        self.store.mark_dispatched("lost")
        self.controller.close()
        controller = Controller(self.store)
        self.addCleanup(controller.close)
        controller.tick()
        self.assertEqual(self.store.get_run(rid)["status"], "failed")
        self.assertEqual(len(self.store.list_attempts(run_id=rid)), 1)
        self.assertEqual(self.store.get_run(rid)["budget_reserved"], 1)


class BoardActions(unittest.TestCase):
    def test_lm_studio_compute_error_reports_recovery_without_retrying(self):
        def failure(*args, **kwargs):
            detail = json.dumps({"code": 500, "message": "Compute error."})
            body = {"error": "Engine protocol predict stream returned an error: " + detail}
            raise HTTPError(
                "http://localhost:1234",
                400,
                "Bad Request",
                {},
                io.BytesIO(json.dumps(body).encode()),
            )

        with (
            Scenario() as sc,
            patch("myrmia.workers.openai_compat._post_json", side_effect=failure) as post,
        ):
            worker = change(
                sc.controller,
                "/api/workers",
                {"model": "qwen/qwen4-35b-a3b", "endpoint": "http://localhost:1234/v1", "tier": 1},
            )
            result = change(sc.controller, "/api/test", worker)
            self.assertFalse(result["ok"])
            self.assertIn("unload and reload", result["error"])
            rid = submit(sc.controller, {"worker": worker["id"], "goal": "Test", "check": "OK"})[
                "run_id"
            ]
            run = sc.controller.run_until_complete(rid, timeout=3)
            self.assertEqual(run["status"], "failed")
            self.assertIn("compute error", run["error"])
            self.assertEqual(run["calls_made"], 1)
            self.assertEqual(run["calls_reserved"], 1)
            self.assertEqual(post.call_count, 2)

    def test_inflight_guidance_reaches_owner_before_publication(self):
        entered, release = threading.Event(), threading.Event()

        def work(req):
            entered.set()
            release.wait(2)
            return "new" if "Use milliseconds" in req.prompt else "old"

        with Scenario(responder=work) as sc:
            rid = sc.controller.submit("job", check_cmd="true")
            sc.controller.tick()
            self.assertTrue(entered.wait(1))
            sc.store.add_guidance(rid, "Use milliseconds")
            release.set()
            run = sc.controller.run_until_complete(rid, timeout=4)
            self.assertEqual(run["calls_made"], 2)
            files = Path(sc.store.state_dir, "runs", rid).glob("artifacts/*/*")
            self.assertEqual([p.read_text() for p in files], ["new"])

    def test_untrusted_inputs(self):
        for url in ("https://example.com/v1", "http://localhost:1234@evil.example/v1"):
            with self.assertRaises(ValueError):
                local_endpoint(url)
        for name in ("model:cloud", "foo:1t-cloud", "text-embedding-1"):
            self.assertFalse(local_chat_model(name))
        with Scenario() as sc:
            for key in ("inputs", "check_cmd", "plan"):
                with self.assertRaises(ValueError):
                    submit(sc.controller, {key: "bad"})
            Path(sc.state_dir, "outside").symlink_to("/tmp")
            with self.assertRaises(ValueError):
                _safe_workspace_path(sc.state_dir, "outside/test")
            self.assertFalse(sc.store.list_runs())

    def test_independent_file_check(self):
        def response(**message):
            return {"choices": [{"message": message}]}

        replies = [response(content="one\\ntwo"), response(content="one\ntwo")]
        with (
            Scenario() as sc,
            patch("myrmia.workers.openai_compat._post_json", side_effect=replies) as post,
        ):
            wid = change(
                sc.controller,
                "/api/workers",
                dict(model="test", endpoint="http://localhost:1234/v1", tier=2),
            )["id"]
            change(sc.controller, "/api/tier", {"id": wid, "tier": 1})
            self.assertEqual(sc.store.get_worker(wid)["tier"], 1)
            rid = submit(
                sc.controller,
                dict(
                    mode="exact",
                    filename="answer.txt",
                    check="one\ntwo",
                    goal="count",
                    files=[{"name": "in.txt", "content": "1,2"}],
                    worker=wid,
                ),
            )["run_id"]
            run = sc.controller.run_until_complete(rid, timeout=3)
            self.assertEqual(run["status"], "completed")
            self.assertEqual(run["calls_made"], 2)
            self.assertEqual(post.call_count, 2)
            checks = [
                json.loads(e["detail"])["passed"]
                for e in sc.store.list_events(rid)
                if e["type"] == "check"
            ]
            self.assertEqual(checks, [False, True])

    def test_tool_rounds_are_metered(self):
        write = {
            "id": "t",
            "function": {
                "name": "write_file",
                "arguments": json.dumps({"path": "answer.txt", "content": "yes"}),
            },
        }
        replies = [
            {"choices": [{"message": message}]}
            for message in [{"tool_calls": [write]}, {"content": "done"}, {"content": 'PASS "yes"'}]
        ]
        with (
            Scenario() as sc,
            patch("myrmia.workers.openai_compat._post_json", side_effect=replies) as post,
        ):
            wid = change(
                sc.controller,
                "/api/workers",
                dict(model="test", endpoint="http://localhost:1234/v1", tier=2),
            )["id"]
            rid = submit(sc.controller, dict(check="yes", goal="answer", worker=wid, max_calls=3))[
                "run_id"
            ]
            run = sc.controller.run_until_complete(rid, timeout=3)
            self.assertEqual(run["status"], "completed")
            self.assertEqual(run["calls_made"], 3)
            self.assertEqual(post.call_count, 3)

    def test_sibling_cannot_spend_reserved_review_call(self):
        release = threading.Event()

        def work(request):
            if request.prompt.startswith("You are"):
                return 'PASS "candidate"'
            release.wait(2)
            return "candidate"

        with Scenario(responder=work) as sc:
            rid = sc.controller.submit(
                "shared cap",
                max_calls=2,
                plan={
                    "root": {"title": "combine", "goal": "combine", "children": ["a", "b"]},
                    "tasks": [
                        {"title": "a", "goal": "first", "check": "review this"},
                        {"title": "b", "goal": "second"},
                    ],
                },
            )
            try:
                sc.controller.tick()
                self.assertEqual(sc.store.get_run(rid)["calls_reserved"], 2)
                self.assertEqual(sc.store.get_task(rid + ":b")["status"], "blocked")
            finally:
                release.set()
            run = sc.controller.run_until_complete(rid, timeout=3)
            self.assertEqual(run["calls_made"], 2)
            self.assertEqual(sc.store.get_task(rid + ":a")["status"], "done")

    def test_halt_during_review_never_publishes(self):
        gate = threading.Event()
        reviewing = threading.Event()

        def work(request):
            if request.prompt.startswith("You are"):
                reviewing.set()
                gate.wait(2)
                return 'PASS "candidate"'
            return "candidate"

        with Scenario(responder=work) as sc:
            rid = sc.controller.submit("job", check_spec="criterion")
            sc.controller.tick()
            self.assertTrue(reviewing.wait(2))
            sc.controller.halt(rid)
            gate.set()
            sc.controller.close()
            self.assertFalse((Path(sc.state_dir, "runs", rid, "artifacts")).exists())
            self.assertEqual(sc.store.list_tasks(run_id=rid)[0]["status"], "halted")

    def test_verifier_receipt_is_never_published(self):
        def work(request):
            return (
                'PASS "worker output"' if request.prompt.startswith("You are") else "worker output"
            )

        with Scenario(responder=work) as sc:
            rid = sc.controller.submit("job", check_spec="criterion")
            run = sc.controller.run_until_complete(rid, timeout=3)
            self.assertEqual(run["calls_made"], 2)
            self.assertEqual(run["status"], "completed")
            files = Path(sc.store.state_dir, "runs", rid).glob("artifacts/*/*")
            self.assertEqual([p.read_text() for p in files], ["worker output"])
