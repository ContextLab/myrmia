"""Controller lifecycle tests: completion, repair, halt, reconciliation, budgets, settling."""

import os
import shutil
import tempfile
import threading
import time
import unittest

from myrmia import store as st
from myrmia.controller import (
    Controller,
    copy_inputs,
    create_run_tree,
    halt_run,
    parse_duration,
    poll_until_settled,
)
from myrmia.store import Store
from myrmia.workers.base import WorkerResult
from tests.helpers import Scenario


def wait_for(predicate, timeout=10.0, interval=0.01):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return predicate()


def okResponder(content=""):
    return lambda req: WorkerResult(ok=True, content=content)


class TestParseDuration(unittest.TestCase):
    def test_units_and_bare_numbers(self):
        self.assertEqual(parse_duration("10m"), 600)
        self.assertEqual(parse_duration("90s"), 90)
        self.assertEqual(parse_duration("1h"), 3600)
        self.assertEqual(parse_duration("1h30m"), 5400)
        self.assertEqual(parse_duration("45"), 45)
        self.assertIsNone(parse_duration(None))
        self.assertIsNone(parse_duration(""))
        with self.assertRaises(ValueError):
            parse_duration("abc")


class TestCopyInputs(unittest.TestCase):
    def test_copies_files_and_rejects_missing(self):
        src_dir = tempfile.mkdtemp()
        dst_dir = tempfile.mkdtemp()
        try:
            with open(os.path.join(src_dir, "a.csv"), "w") as f:
                f.write("x")
            copy_inputs([os.path.join(src_dir, "a.csv")], dst_dir)
            self.assertEqual(os.listdir(dst_dir), ["a.csv"])
            with self.assertRaises(FileNotFoundError):
                copy_inputs([os.path.join(src_dir, "missing.csv")], dst_dir)
        finally:
            shutil.rmtree(src_dir, ignore_errors=True)
            shutil.rmtree(dst_dir, ignore_errors=True)


class TestPlannedTree(unittest.TestCase):
    def setUp(self):
        self.state_dir = tempfile.mkdtemp()
        self.store = Store(self.state_dir)

    def tearDown(self):
        self.store.close()
        shutil.rmtree(self.state_dir, ignore_errors=True)

    def test_root_children_plan_links_parents(self):
        plan = {
            "root": {"id": "root", "title": "R", "goal": "g", "children": ["c1", "c2"]},
            "tasks": [
                {"id": "c1", "title": "C1", "goal": "g1"},
                {"id": "c2", "title": "C2", "goal": "g2"},
            ],
        }
        rid = create_run_tree(self.store, "g", plan=plan)
        run = self.store.get_run(rid)
        root = self.store.get_task(run["root_task_id"])
        self.assertEqual(root["id"], f"{rid}:root")
        children = self.store.list_tasks(run_id=rid, parent_id=root["id"])
        self.assertEqual(sorted(c["id"] for c in children), [f"{rid}:c1", f"{rid}:c2"])

    def test_flat_plan_with_parent_refs(self):
        plan = {
            "tasks": [
                {"id": "root", "title": "R", "goal": "g"},
                {"id": "c1", "title": "C1", "goal": "g1", "parent": "root"},
            ]
        }
        rid = create_run_tree(self.store, "g", plan=plan)
        root = self.store.get_task(f"{rid}:root")
        child = self.store.get_task(f"{rid}:c1")
        self.assertEqual(child["parent_id"], root["id"])

    def test_unknown_child_reference_raises(self):
        plan = {
            "root": {"id": "root", "title": "R", "goal": "g", "children": ["nope"]},
            "tasks": [],
        }
        with self.assertRaises(ValueError):
            create_run_tree(self.store, "g", plan=plan)


class TestControllerLifecycle(unittest.TestCase):
    def test_happy_path_completes_and_publishes_artifact(self):
        content = "event,time_ms\nB,1500\nA,2000\n"

        def responder(req):
            with open(os.path.join(req.workspace, "report.csv"), "w") as f:
                f.write(content)
            return WorkerResult(ok=True, content=content)

        with Scenario(responder=responder) as sc:
            rid = sc.controller.submit("merge", check_cmd="test -s report.csv")
            run = sc.controller.run_until_complete(rid, timeout=30)
            self.assertEqual(run["status"], st.RUN_COMPLETED)
            art_dir = os.path.join(sc.store.state_dir, "runs", rid, "artifacts")
            files = os.listdir(art_dir)
            self.assertEqual(len(files), 1)
            with open(os.path.join(art_dir, files[0], "report.csv")) as f:
                self.assertIn("B,1500", f.read())

    def test_inconclusive_command(self):
        from unittest.mock import patch
        import json

        with (
            Scenario(responder=okResponder("candidate")) as sc,
            patch("subprocess.Popen", side_effect=TimeoutError("check command timed out")),
        ):
            rid = sc.controller.submit("demo", check_cmd="true", max_calls=5)
            run = sc.controller.run_until_complete(rid, timeout=5)
            self.assertEqual(run["status"], st.RUN_FAILED)
            self.assertEqual(run["calls_made"], 1)
            checks = [
                json.loads(e["detail"]) for e in sc.store.list_events(rid) if e["type"] == "check"
            ]
            self.assertEqual([e["verdict"] for e in checks], ["NO VERDICT"])

    def test_check_failure_repairs_then_blocks(self):
        with Scenario(responder=okResponder("wrong")) as sc:
            rid = sc.controller.submit("g", check_cmd="exit 1")
            run = sc.controller.run_until_complete(rid, timeout=30)
            self.assertEqual(run["status"], st.RUN_FAILED)
            kinds = sorted(a["kind"] for a in sc.store.list_attempts(run_id=rid))
            self.assertEqual(kinds, ["repair", "repair", "solve"])
            task = sc.store.list_tasks(run_id=rid)[0]
            self.assertEqual(task["status"], st.TASK_BLOCKED)

    def test_max_calls_blocks_repairs(self):
        with Scenario(responder=okResponder("wrong")) as sc:
            rid = sc.controller.submit("g", check_cmd="exit 1", max_calls=2)
            run = sc.controller.run_until_complete(rid, timeout=30)
            self.assertEqual(run["status"], st.RUN_FAILED)
            self.assertEqual(len(sc.store.list_attempts(run_id=rid)), 2)
            task = sc.store.list_tasks(run_id=rid)[0]
            self.assertEqual(task["status"], st.TASK_BLOCKED)

    def test_halt_records_late_result_without_merging(self):
        gate = threading.Event()
        entered = threading.Event()

        def responder(req):
            entered.set()
            gate.wait(timeout=15)
            return WorkerResult(ok=True, content="late content", cost_usd=1.0)

        with Scenario(responder=responder) as sc:
            sc.store.upsert_worker(
                "w-script",
                "scripted",
                "scripted",
                tier=1,
                enabled=True,
                model="csv-demo",
                est_cost_per_call=1.0,
            )
            rid = sc.controller.submit("g", cloud_budget=1.0)
            sc.controller.tick()
            # Dispatch is persisted before the worker thread starts. A halt
            # before entry can legitimately cancel the call without a receipt.
            self.assertTrue(entered.wait(timeout=10))
            self.assertEqual(sc.store.list_attempts(run_id=rid)[0]["status"], st.ATTEMPT_DISPATCHED)
            halt_run(sc.store, rid)
            gate.set()
            self.assertTrue(
                wait_for(
                    lambda: any(
                        a["status"] == st.ATTEMPT_LATE for a in sc.store.list_attempts(run_id=rid)
                    )
                )
            )
            run = sc.store.get_run(rid)
            self.assertEqual(run["status"], st.RUN_HALTED)
            self.assertEqual(run["budget_charged"], 1.0)
            late = [
                a for a in sc.store.list_attempts(run_id=rid) if a["status"] == st.ATTEMPT_LATE
            ][0]
            self.assertEqual(sc.store.get_receipt(late["id"]), "late content")
            art_dir = os.path.join(sc.store.state_dir, "runs", rid, "artifacts")
            self.assertFalse(os.path.exists(art_dir) and os.listdir(art_dir))
            task = sc.store.list_tasks(run_id=rid)[0]
            self.assertEqual(task["status"], st.TASK_HALTED)

    def test_guidance_requeues_done_task_of_active_run(self):
        gate = threading.Event()
        calls = {"a": 0}

        def responder(req):
            if req.meta["task_id"].endswith(":b"):
                gate.wait(timeout=15)
                return WorkerResult(ok=True, content="b done")
            calls["a"] += 1
            return WorkerResult(ok=True, content="a done")

        with Scenario(responder=responder) as sc:
            plan = {
                "tasks": [
                    {"id": "a", "title": "A", "goal": "ga"},
                    {"id": "b", "title": "B", "goal": "gb"},
                ]
            }
            rid = create_run_tree(sc.store, "g", plan=plan)
            sc.controller.tick()
            task_a = sc.store.get_task(f"{rid}:a")
            self.assertTrue(
                wait_for(lambda: sc.store.get_task(task_a["id"])["status"] == st.TASK_DONE)
            )
            sc.store.add_guidance(rid, "recheck A", task_id=task_a["id"])
            sc.controller.tick()
            self.assertTrue(wait_for(lambda: calls["a"] == 2))
            gate.set()
            run = sc.controller.run_until_complete(rid, timeout=30)
            self.assertEqual(run["status"], st.RUN_COMPLETED)
            self.assertEqual(len(sc.store.list_attempts(task_id=task_a["id"])), 2)
            self.assertEqual(len(sc.store.list_guidance(rid, unacked_only=True)), 0)


class TestReconciliation(unittest.TestCase):
    def setUp(self):
        self.state_dir = tempfile.mkdtemp()
        self.store = Store(self.state_dir)
        self.store.upsert_worker(
            "w-script",
            "scripted",
            "scripted",
            tier=1,
            enabled=True,
            model="csv-demo",
            est_cost_per_call=1.0,
        )

    def tearDown(self):
        self.store.close()
        shutil.rmtree(self.state_dir, ignore_errors=True)

    def _orphan_dispatch(self, with_receipt, budget=1.0):
        rid = self.store.create_run("g", cloud_budget=budget)
        tid = self.store.create_task(rid, "root", "goal", check_cmd="true")
        self.store.set_task_status(tid, st.TASK_RUNNING)
        att_id = st.new_id("att")
        self.assertTrue(self.store.reserve(rid, tid, att_id, "w-script", "solve", 1.0))
        self.assertTrue(self.store.mark_dispatched(att_id))
        if with_receipt:
            self.store.store_receipt(att_id, tid, rid, "receipt-content")
        return rid, tid, att_id

    def test_charged_document_projection(self):
        store = self.store
        rid = store.create_run("review", cloud_budget=10.0)
        tid = store.create_task(rid, "leaf", "read", document={"id": "leaf"}, check_spec="Check")
        store.set_task_status(tid, st.TASK_RUNNING)
        produce = tid + "/produce"
        self.assertIn(produce, store.unfinished(rid))
        self.assertTrue(store.reserve(rid, tid, "first", "w-script", "solve", 1.0))
        self.assertTrue(store.mark_dispatched("first"))
        self.assertTrue(store.charge("first", 0.6))
        self.assertIn(produce, store.unfinished(rid))
        store.store_receipt("first", tid, rid, "")
        self.assertEqual(set(store.unfinished(rid)), {tid + "/check"})
        self.assertIn(produce, store.unfinished(rid, reopen=[tid]))
        self.assertTrue(store.reserve(rid, tid, "review", "w-script", "verify", 1.0))
        self.assertEqual(set(store.unfinished(rid)), {"review"})
        store.release("review")
        store.add_guidance(rid, "Changed", tid)
        self.assertIn(produce, store.unfinished(rid))
        store.set_task_status(tid, st.TASK_READY)
        store.set_task_status(tid, st.TASK_RUNNING)
        self.assertFalse(store.get_task(tid)["inputs_changed"])
        self.assertIn(produce, store.unfinished(rid))
        self.assertEqual(store.get_run(rid)["budget_charged"], 0.6)

    def test_orphan_receipt_is_charged_once_and_replay_converges(self):
        rid, tid, att_id = self._orphan_dispatch(with_receipt=True)
        controller = Controller(self.store, scripted_responders={"csv-demo": okResponder()})
        try:
            self.assertEqual(self.store.get_attempt(att_id)["status"], st.ATTEMPT_CHARGED)
            run = controller.run_until_complete(rid, timeout=30)
            self.assertEqual(run["status"], st.RUN_COMPLETED)
            self.assertEqual(self.store.get_run(rid)["budget_charged"], 1.0)
        finally:
            controller.close()
        controller = Controller(self.store, scripted_responders={"csv-demo": okResponder()})
        try:
            self.assertEqual(self.store.get_attempt(att_id)["status"], st.ATTEMPT_CHARGED)
            self.assertEqual(self.store.get_run(rid)["budget_charged"], 1.0)
        finally:
            controller.close()

    def test_lost_dispatch_cannot_reuse_the_same_dollar(self):
        rid, tid, attempt = self._orphan_dispatch(with_receipt=False)
        controller = Controller(self.store, scripted_responders={"csv-demo": okResponder()})
        try:
            run = controller.run_until_complete(rid, timeout=5)
            self.assertEqual(run["status"], st.RUN_FAILED)
            self.assertEqual(run["budget_charged"], 1)
            self.assertEqual(self.store.get_attempt(attempt)["actual_cost"], 1)
            self.assertEqual(len(self.store.list_attempts(task_id=tid)), 1)
        finally:
            controller.close()

    def test_lost_dispatch_is_failed_and_task_requeued(self):
        rid, tid, att_id = self._orphan_dispatch(with_receipt=False, budget=2.0)
        controller = Controller(
            self.store,
            scripted_responders={"csv-demo": lambda req: WorkerResult(ok=True, cost_usd=1)},
        )
        try:
            self.assertEqual(self.store.get_attempt(att_id)["status"], st.ATTEMPT_FAILED)
            run = controller.run_until_complete(rid, timeout=30)
            self.assertEqual(run["status"], st.RUN_COMPLETED)
            self.assertEqual(run["budget_charged"], 2)
            atts = self.store.list_attempts(task_id=tid)
            self.assertEqual(len(atts), 2)
            self.assertEqual(sum(1 for a in atts if a["status"] == st.ATTEMPT_CHARGED), 1)
        finally:
            controller.close()


class TestWorkerEligibility(unittest.TestCase):
    def _with_unknown_cost_worker(self):
        sc = Scenario()
        sc.store.upsert_worker(
            "w-unknown",
            "scripted",
            "unknown-cost",
            tier=1,
            enabled=True,
            model="csv-demo",
            est_cost_per_call=None,
        )
        sc.store.set_worker_enabled("w-script", False)
        return sc

    def test_finite_cap_excludes_unknown_cost_worker(self):
        with self._with_unknown_cost_worker() as sc:
            rid = sc.controller.submit("g", cloud_budget=0.0)
            run = sc.controller.run_until_complete(rid, timeout=30)
            self.assertEqual(run["status"], st.RUN_FAILED)
            task = sc.store.list_tasks(run_id=rid)[0]
            self.assertEqual(task["status"], st.TASK_BLOCKED)
            self.assertIn("no eligible worker", task["error"] or "")

    def test_unlimited_budget_allows_unknown_cost_worker(self):
        with self._with_unknown_cost_worker() as sc:
            rid = sc.controller.submit("g", cloud_budget=None)
            run = sc.controller.run_until_complete(rid, timeout=30)
            self.assertEqual(run["status"], st.RUN_COMPLETED)
            atts = sc.store.list_attempts(run_id=rid)
            self.assertEqual(len(atts), 1)
            self.assertEqual(atts[0]["worker_id"], "w-unknown")

    def test_pinned_worker_cannot_bypass_finite_cap(self):
        with self._with_unknown_cost_worker() as sc:
            rid = sc.controller.submit("g", cloud_budget=0.0, worker_id="w-unknown")
            run = sc.controller.run_until_complete(rid, timeout=30)
            self.assertEqual(run["status"], st.RUN_FAILED)
            self.assertIn("cost is unknown", run["error"])
            self.assertEqual(sc.store.list_attempts(run_id=rid), [])

    def test_pinning_unknown_worker_blocks_task(self):
        with Scenario() as sc:
            rid = sc.controller.submit("g", worker_id="ghost")
            run = sc.controller.run_until_complete(rid, timeout=30)
            self.assertEqual(run["status"], st.RUN_FAILED)
            task = sc.store.list_tasks(run_id=rid)[0]
            self.assertEqual(task["status"], st.TASK_BLOCKED)
            self.assertIn("ghost", task["error"] or "")


class TestSettleAndPoll(unittest.TestCase):
    def test_tick_settles_run_without_run_until_complete(self):
        with Scenario(responder=okResponder("x")) as sc:
            rid = sc.controller.submit("g")
            settled = False
            for _ in range(500):
                sc.controller.tick()
                run = sc.store.get_run(rid)
                if run["status"] != st.RUN_ACTIVE:
                    settled = True
                    break
                time.sleep(0.01)
            self.assertTrue(settled)
            self.assertEqual(sc.store.get_run(rid)["status"], st.RUN_COMPLETED)

    def test_poll_until_settled_returns_terminal_run(self):
        with Scenario(responder=okResponder("x")) as sc:
            rid = sc.controller.submit("g")
            timer = threading.Timer(0.1, lambda: halt_run(sc.store, rid))
            timer.start()
            try:
                run = poll_until_settled(sc.store, rid, timeout=10, poll_interval=0.01)
                self.assertEqual(run["status"], st.RUN_HALTED)
            finally:
                timer.cancel()

    def test_poll_until_settled_raises_for_missing_run(self):
        with Scenario() as sc:
            with self.assertRaises(KeyError):
                poll_until_settled(sc.store, "run-nope", timeout=1, poll_interval=0.01)


if __name__ == "__main__":
    unittest.main()
