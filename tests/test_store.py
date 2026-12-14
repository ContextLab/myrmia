"""Tests for the Myrmia store: atomic budget ledger, charge-once, claims, events."""

import os
import shutil
import sqlite3
import tempfile
import threading
import unittest

from myrmia import store as st
from myrmia.store import Store


class StoreTestCase(unittest.TestCase):
    def setUp(self):
        self.state_dir = tempfile.mkdtemp()
        self.store = Store(self.state_dir)

    def tearDown(self):
        self.store.close()
        shutil.rmtree(self.state_dir, ignore_errors=True)

    def mk_task(self, rid, title="t"):
        return self.store.create_task(rid, title, "goal")


class TestBudgetLedger(StoreTestCase):
    def test_reserve_tracks_reserved_and_charged(self):
        rid = self.store.create_run("g", cloud_budget=10)
        tid = self.mk_task(rid)
        self.assertTrue(self.store.reserve(rid, tid, "a1", "w1", "solve", 3))
        run = self.store.get_run(rid)
        self.assertEqual(run["budget_reserved"], 3)
        self.assertEqual(run["budget_charged"], 0)
        self.assertTrue(self.store.charge("a1", 3))
        run = self.store.get_run(rid)
        self.assertEqual(run["budget_reserved"], 0)
        self.assertEqual(run["budget_charged"], 3)

    def test_fractional_dollars_allow_exact_budget_including_tool_rounds(self):
        rid = self.store.create_run("g", cloud_budget=0.3)
        tid = self.mk_task(rid)
        self.store.set_task_status(tid, st.TASK_RUNNING)
        self.assertTrue(self.store.reserve(rid, tid, "first", "w", "solve", 0.1))
        self.store.mark_dispatched("first")
        self.assertTrue(self.store.next_round("first", 0.1))
        self.assertTrue(self.store.reserve(rid, tid, "last", "w", "solve", 0.1))
        self.assertFalse(self.store.next_round("first", 0.000001))
        self.store.charge("first", 0.2)
        self.store.charge("last", 0.1)
        run = self.store.get_run(rid)
        self.assertEqual(run["budget_charged"], 0.3)
        self.assertEqual(run["budget_reserved"], 0)

    def test_reserve_rejects_over_budget(self):
        rid = self.store.create_run("g", cloud_budget=5)
        tid = self.mk_task(rid)
        self.assertTrue(self.store.reserve(rid, tid, "a1", "w1", "solve", 4))
        self.assertFalse(self.store.reserve(rid, tid, "a2", "w1", "solve", 2))
        self.assertFalse(self.store.reserve(rid, tid, "a3", "w1", "solve", 5))
        self.assertTrue(self.store.reserve(rid, tid, "a4", "w1", "solve", 1))

    def test_reserve_rejects_when_run_not_active(self):
        rid = self.store.create_run("g", cloud_budget=10)
        tid = self.mk_task(rid)
        self.store.set_run_status(rid, st.RUN_HALTED)
        self.assertFalse(self.store.reserve(rid, tid, "a1", "w1", "solve", 1))

    def test_charge_is_idempotent(self):
        rid = self.store.create_run("g", cloud_budget=10)
        tid = self.mk_task(rid)
        self.store.reserve(rid, tid, "a1", "w1", "solve", 2)
        self.assertTrue(self.store.charge("a1", 2))
        self.assertFalse(self.store.charge("a1", 2))
        self.assertFalse(self.store.charge("a1", 2))
        self.assertEqual(self.store.get_run(rid)["budget_charged"], 2)

    def test_release_frees_reservation_once(self):
        rid = self.store.create_run("g", cloud_budget=2)
        tid = self.mk_task(rid)
        self.assertTrue(self.store.reserve(rid, tid, "a1", "w1", "solve", 2))
        self.assertTrue(self.store.release("a1"))
        self.assertFalse(self.store.release("a1"))
        # Freed budget is reusable.
        self.assertTrue(self.store.reserve(rid, tid, "a2", "w1", "solve", 2))

    def test_max_calls_enforced(self):
        rid = self.store.create_run("g", cloud_budget=100, max_calls=2)
        tid = self.mk_task(rid)
        self.assertTrue(self.store.reserve(rid, tid, "a1", "w1", "solve", 0))
        self.assertTrue(self.store.reserve(rid, tid, "a2", "w1", "solve", 0))
        self.assertFalse(self.store.reserve(rid, tid, "a3", "w1", "solve", 0))

    def test_mark_late_only_for_dispatched(self):
        rid = self.store.create_run("g", cloud_budget=10)
        tid = self.mk_task(rid)
        self.store.reserve(rid, tid, "a1", "w1", "solve", 1)
        # Reserved (never dispatched) cannot be marked late.
        self.assertFalse(self.store.mark_late("a1"))
        self.assertTrue(self.store.mark_dispatched("a1"))
        self.assertTrue(self.store.mark_late("a1"))
        self.assertFalse(self.store.mark_late("a1"))
        self.assertEqual(self.store.get_attempt("a1")["status"], st.ATTEMPT_LATE)

    def test_mark_dispatched_counts_calls_once(self):
        rid = self.store.create_run("g", cloud_budget=10)
        tid = self.mk_task(rid)
        self.store.reserve(rid, tid, "a1", "w1", "solve", 1)
        self.assertTrue(self.store.mark_dispatched("a1"))
        self.assertFalse(self.store.mark_dispatched("a1"))
        self.assertEqual(self.store.get_run(rid)["calls_made"], 1)

    def test_failed_dispatch_consumes_reserved_cost_once(self):
        rid = self.store.create_run("g", cloud_budget=3)
        tid = self.mk_task(rid)
        self.store.reserve(rid, tid, "a1", "w1", "solve", 3)
        self.store.mark_dispatched("a1")
        self.assertTrue(self.store.mark_attempt_failed("a1", "boom"))
        run = self.store.get_run(rid)
        self.assertEqual(run["budget_reserved"], 0)
        self.assertEqual(run["budget_charged"], 3)
        self.assertFalse(self.store.mark_attempt_failed("a1", "duplicate"))
        self.assertFalse(self.store.reserve(rid, tid, "a2", "w1", "solve", 3))


class TestConcurrentReservations(StoreTestCase):
    def test_siblings_cannot_overspend(self):
        """Many threads reserving from one run budget: total never exceeds it.

        max_calls is set high so the cloud budget is the binding constraint.
        """
        rid = self.store.create_run("g", cloud_budget=10, max_calls=1000)
        tids = [self.mk_task(rid, f"t{i}") for i in range(40)]
        successes = []
        lock = threading.Lock()

        def worker(i):
            ok = self.store.reserve(rid, tids[i], f"a{i}", "w1", "solve", 1)
            with lock:
                successes.append(ok)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(40)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sum(successes), 10)
        run = self.store.get_run(rid)
        self.assertEqual(run["budget_reserved"], 10)

    def test_concurrent_charge_once(self):
        """Only one of many concurrent charge() calls for one attempt succeeds."""
        rid = self.store.create_run("g", cloud_budget=100)
        tid = self.mk_task(rid)
        self.store.reserve(rid, tid, "a1", "w1", "solve", 5)
        self.store.mark_dispatched("a1")
        results = []
        lock = threading.Lock()

        def charger():
            ok = self.store.charge("a1", 5)
            with lock:
                results.append(ok)

        threads = [threading.Thread(target=charger) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sum(results), 1)
        self.assertEqual(self.store.get_run(rid)["budget_charged"], 5)


class TestTaskClaims(StoreTestCase):
    def test_claim_task_is_atomic(self):
        rid = self.store.create_run("g")
        tid = self.store.create_task(rid, "t", "goal")
        self.assertTrue(self.store.claim_task(tid, st.TASK_READY, st.TASK_RUNNING))
        # Second claim from 'ready' fails: status is now 'running'.
        self.assertFalse(self.store.claim_task(tid, st.TASK_READY, st.TASK_RUNNING))
        self.assertEqual(self.store.get_task(tid)["status"], st.TASK_RUNNING)

    def test_concurrent_claim_single_winner(self):
        rid = self.store.create_run("g")
        tid = self.store.create_task(rid, "t", "goal")
        wins = []
        lock = threading.Lock()

        def claimer():
            won = self.store.claim_task(tid, st.TASK_READY, st.TASK_RUNNING)
            with lock:
                wins.append(won)

        threads = [threading.Thread(target=claimer) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sum(wins), 1)


class TestEventsAndGuidance(StoreTestCase):
    def test_events_append_in_order(self):
        rid = self.store.create_run("g")
        self.store.log_event(rid, None, "e1", {"n": 1})
        self.store.log_event(rid, None, "e2", {"n": 2})
        events = self.store.list_events(run_id=rid)
        self.assertEqual([e["type"] for e in events], ["run_created", "e1", "e2"])

    def test_events_since_id(self):
        rid = self.store.create_run("g")
        self.store.log_event(rid, None, "e1", None)
        events = self.store.list_events(run_id=rid)
        first_id = events[0]["id"]  # run_created
        self.store.log_event(rid, None, "e2", None)
        newer = self.store.list_events(run_id=rid, since_id=first_id)
        self.assertEqual([e["type"] for e in newer], ["e1", "e2"])

    def test_guidance_revisions_increment(self):
        rid = self.store.create_run("g")
        self.store.add_guidance(rid, "first")
        self.store.add_guidance(rid, "second")
        notes = self.store.list_guidance(rid)
        self.assertEqual([n["revision"] for n in notes], [1, 2])

    def test_guidance_ack(self):
        rid = self.store.create_run("g")
        gid = self.store.add_guidance(rid, "note")
        self.assertEqual(len(self.store.list_guidance(rid, unacked_only=True)), 1)
        self.store.ack_guidance(gid)
        self.assertEqual(len(self.store.list_guidance(rid, unacked_only=True)), 0)

    def test_subscriber_receives_events(self):
        received = []
        self.store.subscribe(lambda ev: received.append(ev))
        rid = self.store.create_run("g")
        self.store.log_event(rid, None, "ping", None)
        self.assertEqual([e["type"] for e in received], ["run_created", "ping"])

    def test_dead_subscriber_does_not_break_ledger(self):
        def bad(ev):
            raise RuntimeError("subscriber died")

        self.store.subscribe(bad)
        rid = self.store.create_run("g", cloud_budget=1)
        tid = self.mk_task(rid)
        self.assertTrue(self.store.reserve(rid, tid, "a", "w", "solve", 1))


class TestUnlimitedBudget(StoreTestCase):
    def test_create_run_with_unlimited_cloud_budget(self):
        rid = self.store.create_run("g", cloud_budget=None)
        self.assertIsNone(self.store.get_run(rid)["cloud_budget"])

    def test_reserve_allows_any_cost_when_budget_unlimited(self):
        rid = self.store.create_run("g", cloud_budget=None)
        tid = self.mk_task(rid)
        self.assertTrue(self.store.reserve(rid, tid, "a1", "w1", "solve", 999))
        self.assertTrue(self.store.reserve(rid, tid, "a2", "w1", "solve", 999))

    def test_finite_cap_still_rejects(self):
        rid = self.store.create_run("g", cloud_budget=1)
        tid = self.mk_task(rid)
        self.assertTrue(self.store.reserve(rid, tid, "a1", "w1", "solve", 1))
        self.assertFalse(self.store.reserve(rid, tid, "a2", "w1", "solve", 1))


_OLD_RUNS_SCHEMA = """
CREATE TABLE runs (
    id TEXT PRIMARY KEY,
    goal TEXT NOT NULL,
    check_spec TEXT,
    check_cmd TEXT,
    cloud_budget REAL NOT NULL DEFAULT 0,
    max_calls INTEGER NOT NULL DEFAULT 8,
    deadline REAL,
    status TEXT NOT NULL DEFAULT 'running',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    budget_reserved REAL NOT NULL DEFAULT 0,
    budget_charged REAL NOT NULL DEFAULT 0,
    calls_reserved INTEGER NOT NULL DEFAULT 0,
    calls_made INTEGER NOT NULL DEFAULT 0,
    root_task_id TEXT,
    error TEXT
)
"""


class TestSchemaMigration(unittest.TestCase):
    def test_old_notnull_db_is_migrated_and_data_preserved(self):
        state_dir = tempfile.mkdtemp()
        try:
            db = os.path.join(state_dir, "myrmia.db")
            conn = sqlite3.connect(db)
            conn.execute(_OLD_RUNS_SCHEMA)
            conn.execute(
                "INSERT INTO runs (id, goal, cloud_budget, created_at,"
                " updated_at) VALUES ('run-old', 'g', 5, 1, 1)"
            )
            conn.commit()
            conn.close()

            store = Store(state_dir)
            try:
                self.assertEqual(store.get_run("run-old")["cloud_budget"], 5)
                rid = store.create_run("g", cloud_budget=None)
                self.assertIsNone(store.get_run(rid)["cloud_budget"])
                tid = store.create_task(rid, "t", "goal")
                self.assertEqual(store.get_task(tid)["run_id"], rid)
            finally:
                store.close()

            store = Store(state_dir)  # reopen: migration must be idempotent
            try:
                self.assertEqual(store.get_run("run-old")["cloud_budget"], 5)
                rid2 = store.create_run("g", cloud_budget=None)
                self.assertIsNone(store.get_run(rid2)["cloud_budget"])
            finally:
                store.close()
        finally:
            shutil.rmtree(state_dir, ignore_errors=True)


class TestWorkers(StoreTestCase):
    def test_upsert_and_list(self):
        self.store.upsert_worker(
            "w1", "openai", "W1", endpoint="http://x/v1", model="m", tier=1, est_cost_per_call=0.5
        )
        w = self.store.get_worker("w1")
        self.assertEqual(w["model"], "m")
        self.assertEqual(w["est_cost_per_call"], 0.5)
        self.store.upsert_worker("w1", "openai", "W1-renamed", tier=2)
        self.assertEqual(len(self.store.list_workers()), 1)
        self.assertEqual(self.store.get_worker("w1")["tier"], 2)

    def test_set_worker_enabled_preserves_fields(self):
        self.store.upsert_worker(
            "w1", "openai", "W1", endpoint="http://x/v1", model="m", tier=1, est_cost_per_call=0.5
        )
        self.store.set_worker_enabled("w1", False)
        w = self.store.get_worker("w1")
        self.assertFalse(w["enabled"])
        self.assertEqual(w["kind"], "openai")
        self.assertEqual(w["endpoint"], "http://x/v1")
        self.assertEqual(w["model"], "m")
        self.assertEqual(w["tier"], 1)
        self.assertEqual(w["est_cost_per_call"], 0.5)
        self.store.set_worker_enabled("w1", True)
        self.assertTrue(self.store.get_worker("w1")["enabled"])

    def test_set_worker_enabled_unknown_raises(self):
        with self.assertRaises(KeyError):
            self.store.set_worker_enabled("nope", True)

    def test_record_worker_test(self):
        self.store.upsert_worker("w1", "openai", "W1")
        self.store.record_worker_test("w1", {"ok": True, "latency_s": 1.0})
        w = self.store.get_worker("w1")
        self.assertIsNotNone(w["last_test"])
        self.assertIn("ok", w["last_test"])


if __name__ == "__main__":
    unittest.main()
