"""Interruption matrix, with the real coordinator and a deterministic model."""

import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

from myrmia import Client, inquiry, ledger
from myrmia.evidence import Evidence
from myrmia.instances import Reader
from tests.test_core_reader import Local


class Subscriber(Local):
    epoch = "fixture"

    def reply(self, q):
        if q["role"] == "read":
            return "FIND Mira"
        if q["role"] in ("continue", "respond"):
            return "Relevant."
        return super().reply(q)


class Recovery(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.client = Client(folder.name, max_workers=2)
        self.addCleanup(self.client.close)
        self.reader = self.client.complete_reader
        self.reader.native_factory = Subscriber

    def stage(self, slots, **kw):
        return self.reader.stage(
            [("same", io.BytesIO(x)) for x in (b"Mira lives in Helsinki.", b"The photo is red.")],
            goal="Where is Mira?",
            worker="native",
            operation="evidence",
            slots=slots,
            context=1024,
            **{"max_calls": 100, **kw},
        )["id"]

    def finish(self, rid, **kw):
        self.reader.start(rid, **kw)
        return self.reader.wait(rid)

    def logical(self, rid):
        self.assertEqual(ledger.replay(self.reader, rid)["status"], "complete")
        with self.reader.connection(rid) as db:
            calls, answer = db.execute("SELECT calls,answer FROM run").fetchone()
            rows = db.execute(
                "SELECT seq,role,state,output,request FROM ev_turns ORDER BY id"
            ).fetchall()
            self.assertEqual(len(rows), calls)
            self.assertFalse(any(row["state"] == "sent" for row in rows))
            turns = sorted(
                (seq, role, reply, json.loads(req)["parents"], json.loads(req)["sources"])
                for seq, role, state, reply, req in rows
                if seq > 0 and state == "accepted"
            )
            self.assertEqual([x[0] for x in turns], list(range(1, len(turns) + 1)))
            self.assertEqual(sum(role == "respond" for _, role, *_ in turns), 1)
            self.assertEqual(
                db.execute("SELECT count(distinct subscriber) FROM ev_messages").fetchone()[0], 2
            )
            self.assertEqual(db.execute("SELECT count(*) FROM ev_pages").fetchone()[0], 1)
            self.assertEqual(
                db.execute("SELECT sum(credited),sum(complete) FROM files").fetchone()[:], (40, 2)
            )
            return turns, answer

    def test_repeated_yields_and_commit_boundaries(self):
        for slots in (1, 2):
            baseline = self.stage(slots)
            self.assertEqual(self.finish(baseline)["status"], "complete")
            expected = self.logical(baseline)
            rid = self.stage(slots)

            def fail(*a, **kw):
                raise OSError("injected outage")

            dispatch = Evidence.dispatch

            def after_dispatch(engine, req, aid):
                if req["role"] == "read":
                    fail()
                return dispatch(engine, req, aid)

            append = ledger.append

            def before_commit(db, key):
                append(db, key)
                if db.execute(
                    "SELECT 1 FROM ev_turns WHERE role='read' AND state='accepted'"
                ).fetchone():
                    fail()

            step = Evidence.batch_jobs

            def after_commit(engine, requests, seq=None):
                result = step(engine, requests, seq)
                if requests[0]["role"] == "respond":
                    fail()
                return result

            history = inquiry.history

            def after_barrier(*a, **kw):
                history(*a, **kw)
                fail()

            replace = Path.replace

            def after_anchor(p, dest):
                result = replace(p, dest)
                if p.suffix == ".tmp" and dest.suffix == ".seal":
                    fail()
                return result

            previous = 0
            for target, name, inject in (
                (Evidence, "dispatch", after_dispatch),
                (ledger, "append", before_commit),
                (Evidence, "batch_jobs", after_commit),
                (inquiry, "history", after_barrier),
                (ledger, "outcome_tag", fail),
                (Path, "replace", after_anchor),
            ):
                with self.subTest(slots=slots, phase=name), patch.object(target, name, inject):
                    v = self.finish(rid)
                    self.assertEqual(v["status"], "paused", v["error"])
                    self.assertIn("injected outage", v["error"])
                    self.assertIsNone(v["answer"])
                    self.assertGreater(v["calls"], previous)
                    previous = v["calls"]
            v = self.finish(rid)
            self.assertEqual(v["status"], "complete", v["error"])
            self.assertEqual(v["calls"], previous + 1)
            self.assertEqual(self.logical(rid), expected)
            with self.reader.connection(rid) as db:
                self.assertEqual(
                    db.execute("SELECT count(*) FROM ev_turns WHERE state='discarded'").fetchone()[
                        0
                    ],
                    slots * 2,
                )

    def test_cancel_after_send_and_late_return(self):
        for slots in (1, 2):
            rid = self.stage(slots)
            gate = threading.Barrier(slots + 1, timeout=10)
            release = threading.Event()
            original = Subscriber.infer

            def late(worker, slot, req):
                response = original(worker, slot, req)
                if req["role"] == "read":
                    gate.wait()
                    release.wait(10)
                return response

            with patch.object(Subscriber, "infer", late):
                self.reader.start(rid)
                try:
                    gate.wait()
                    self.reader.stop(rid)
                finally:
                    release.set()
                v = self.reader.wait(rid)
            self.assertEqual(
                (v["status"], v["calls"], v["covered"], v["answer"]), ("paused", slots + 1, 0, None)
            )
            self.assertEqual(self.finish(rid)["status"], "complete")
            self.logical(rid)

    def test_lost_controller_and_worker(self):
        rid = self.stage(2, max_calls=6)
        v = self.finish(rid)
        self.assertEqual(v["status"], "paused")
        # A new controller has no attested worker. It must never dispatch.
        other = Reader(self.reader.controller)
        other.native_factory = Subscriber
        try:
            other.start(rid, max_calls=100)
            failed = other.wait(rid)
            self.assertIn("attested worker exited", failed["error"])
            self.assertEqual(failed["calls"], v["calls"])
        finally:
            other.close()
        self.assertEqual(self.finish(rid)["status"], "complete")
        self.logical(rid)

    def test_stale_authority_or_epoch_before_retry(self):
        for slots in (1, 2):
            for fault in ("epoch", "dropped", "authority", "time"):
                rid = self.stage(slots, max_calls=6)
                initial = self.finish(rid)
                self.assertEqual(initial["status"], "paused")
                worker = self.reader.native[1]
                if fault == "epoch":
                    worker.epoch = "replacement"
                elif fault == "dropped":
                    worker.epoch = None
                elif fault == "authority":
                    with self.reader.connection(rid) as db:
                        db.execute("UPDATE ev_authorizations SET calls=calls+1")
                with patch.object(worker, "infer", side_effect=AssertionError) as infer:
                    if fault == "time":
                        with patch("myrmia.evidence.time.time_ns", return_value=2**62):
                            result = self.finish(rid, max_calls=100)
                    else:
                        result = self.finish(rid, max_calls=100)
                infer.assert_not_called()
                self.assertEqual(result["calls"], initial["calls"])
                self.assertEqual(result["status"], "paused")
                self.assertIn(
                    {
                        "epoch": "epoch",
                        "dropped": "epoch",
                        "authority": "authorization",
                        "time": "elapsed",
                    }[fault],
                    result["error"],
                )

    def test_cannot_refund_an_unanswered_probe(self):
        rid = self.stage(1)
        with patch.object(Subscriber, "infer", side_effect=OSError("probe lost")):
            v = self.finish(rid)
        self.assertEqual(v["calls"], 1)
        with self.reader.connection(rid) as db:
            db.execute("DELETE FROM ev_turns")
            db.execute("UPDATE run SET calls=0")
        with self.assertRaisesRegex(ValueError, "policy changed"):
            self.reader.start(rid)

    def test_rebuilding_does_not_erase_coverage(self):
        for slots in (1, 2):
            rid = self.stage(slots, max_calls=6)
            v = self.finish(rid)
            self.assertEqual((v["covered"], v["credited"]), (2, 40))
            with patch.object(Evidence, "fit", side_effect=OSError("during rebuild")):
                interrupted = self.finish(rid, max_calls=100)
            self.assertIn("during rebuild", interrupted["error"])
            self.assertEqual((interrupted["covered"], interrupted["credited"]), (2, 40))
            self.assertEqual(self.finish(rid)["status"], "complete")
            self.logical(rid)

    def test_coordinator_start_failure_does_not_wedge_reader(self):
        for resume in (False, True):
            rid = self.stage(2, max_calls=6)
            if resume:
                self.assertEqual(self.finish(rid)["status"], "paused")
            calls = self.reader.view(rid)["calls"]
            worker = self.reader.native
            with patch.object(
                threading.Thread, "start", side_effect=RuntimeError("cannot start thread")
            ):
                with self.assertRaisesRegex(RuntimeError, "cannot start"):
                    self.reader.start(rid, max_calls=100)
            v = self.reader.wait(rid)
            self.assertEqual((v["status"], v["calls"]), ("paused", calls))
            self.assertIs(worker, self.reader.native)
            self.assertFalse(self.reader.active)
            self.assertEqual(self.finish(rid)["status"], "complete")
            self.logical(rid)

    def long_reading(self, slots, max_calls):
        return self.reader.stage(
            [("long", io.BytesIO(b"Mira lives in Helsinki. " * 400))],
            goal="Where?",
            worker="native",
            operation="evidence",
            slots=slots,
            context=1024,
            max_calls=max_calls,
        )["id"]

    def test_unaffordable_planned_tree_blocks_first_read(self):
        for slots in (1, 2):
            rid = self.long_reading(slots, 5)
            v = self.finish(rid)
            self.assertIn("planned tree", v["error"])
            self.assertEqual((v["calls"], v["credited"]), (1, 0))
            with self.reader.connection(rid) as db:
                self.assertEqual([r[0] for r in db.execute("SELECT role FROM ev_turns")], ["probe"])

    def test_one_call_short_for_outline_or_second_search_page(self):
        for slots in (1, 2):
            # At 1024 tokens these fixtures have a binary tree, 2 or 70
            # total nodes. Both need two more calls after planning.
            for kind, count, limit in (("report", 1, 5), ("answer", 33, 73)):
                with self.subTest(slots=slots, kind=kind):
                    rid = self.reader.stage(
                        [("p", io.BytesIO(b"Mira.")) for _ in range(count)],
                        goal="Where?",
                        worker="native",
                        operation="evidence",
                        format=kind,
                        slots=slots,
                        context=1024,
                        max_calls=limit,
                    )["id"]
                    v = self.finish(rid)
                    self.assertEqual(v["calls"], 1)
                    self.assertIn(f"at least {limit + 1} calls", v["error"])
                    with self.reader.connection(rid) as db:
                        self.assertEqual(
                            [r[0] for r in db.execute("SELECT role FROM ev_turns")], ["probe"]
                        )

    def test_token_split_requires_second_page(self):
        for slots in (1, 2):
            rid = self.reader.stage(
                [("p", io.BytesIO(b"Mira. " * 135)) for _ in range(3)],
                goal="Where?",
                worker="native",
                operation="evidence",
                slots=slots,
                context=1024,
                max_calls=9,
            )["id"]
            v = self.finish(rid)
            self.assertEqual(v["calls"], 1)
            self.assertIn("at least 10 calls", v["error"])

    def test_ordered_pages_repriced_before_search(self):
        self.reader.native_factory = Local
        for slots in (1, 2):
            rid = self.reader.stage(
                [("p", io.BytesIO(b"Mira. " * 108)) for _ in range(5)],
                goal="Where?",
                worker="native",
                operation="evidence",
                slots=slots,
                context=1024,
                max_calls=15,
            )["id"]
            v = self.finish(rid)
            self.assertIn("Full scan requires at least 16 calls", v["error"])
            self.assertEqual(v["calls"], 13)
            with self.reader.connection(rid) as db:
                self.assertFalse(
                    db.execute("SELECT 1 FROM ev_turns WHERE role='search'").fetchone()
                )

    def test_comparisons_do_not_pay_for_unread_challenge_pages(self):
        from myrmia.evidence import Fact

        class Rival(Local):
            def reply(self, q):
                if q["role"] == "challenge" and 1 in q["sources"]:
                    return "A"
                return super().reply(q)

        self.reader.native_factory = Rival

        def review(engine):
            engine.challenge("Where?", Fact("Helsinki", (1,), engine.root_turn.seq))
            raise AssertionError("underfunded review finished")

        call = Evidence.call

        def interrupt(engine, req, seq=None):
            result = call(engine, req, seq)
            if req["role"] == "compare":
                raise OSError("after comparison")
            return result

        for slots in (1, 2):
            for resume in (False, True):
                # Seven files form four challenge pages. The comparison
                # adds one more call and resumption adds another probe.
                rid = self.reader.stage(
                    [("p", io.BytesIO(b"Mira. " * 108)) for _ in range(7)],
                    goal="Where?",
                    worker="native",
                    operation="evidence",
                    slots=slots,
                    context=1024,
                    max_calls=20 + int(resume),
                )["id"]
                with patch.object(Evidence, "reason", review):
                    if resume:
                        with patch.object(Evidence, "call", interrupt):
                            v = self.finish(rid)
                        self.assertIn("after comparison", v["error"])
                    v = self.finish(rid)
                    self.assertIn(
                        f"Full scan requires at least {21 + int(resume)} calls", v["error"]
                    )
                    with self.reader.connection(rid) as db:
                        self.assertEqual(
                            db.execute(
                                "SELECT count(*) FROM ev_turns WHERE role='challenge'"
                            ).fetchone()[0],
                            slots,
                        )
                        self.assertEqual(
                            db.execute(
                                "SELECT count(*) FROM ev_turns WHERE role='compare'"
                            ).fetchone()[0],
                            int(resume),
                        )

    def test_partial_file_gap_after_an_interrupted_rebuild(self):
        original = Evidence.batch_jobs

        def after_first(engine, requests, seq=None):
            if requests[0]["role"] == "read" and engine.seq:
                raise OSError("after partial file")
            return original(engine, requests, seq)

        for slots in (1, 2):
            rid = self.long_reading(slots, 100)
            with patch.object(Evidence, "batch_jobs", after_first):
                v = self.finish(rid)
            self.assertIn("after partial file", v["error"])
            self.assertGreater(v["credited"], 0)
            self.assertLess(v["credited"], v["bytes"])
            with patch.object(Evidence, "fit", side_effect=OSError("during rebuild")):
                resumed = self.finish(rid)
            self.assertIn("during rebuild", resumed["error"])
            self.assertEqual(resumed["credited"], v["credited"])
            self.assertEqual(resumed["files"][0]["gap"], [v["credited"], v["bytes"]])

    def test_deleting_unspent_authorization_does_not_reset_time(self):
        rid = self.stage(1, max_seconds=10)
        with patch.object(Subscriber, "prepare", side_effect=OSError("lost before probe")):
            v = self.finish(rid)
        self.assertEqual((v["status"], v["calls"]), ("paused", 0))
        with self.reader.connection(rid) as db:
            db.execute("DELETE FROM ev_authorizations")
        with self.assertRaisesRegex(ValueError, "authorization"):
            self.reader.start(rid)
        self.assertEqual(self.reader.view(rid)["calls"], 0)

    def test_unanswered_attempt_cannot_be_relabelled(self):
        rid = self.stage(1)
        with patch.object(Subscriber, "infer", side_effect=OSError("probe lost")):
            v = self.finish(rid)
        self.assertEqual(v["calls"], 1)
        with self.reader.connection(rid) as db:
            db.execute("UPDATE ev_turns SET seq=999,node=999,role='read'")
        with self.assertRaisesRegex(ValueError, "policy changed"):
            self.reader.start(rid)
        self.assertEqual(self.reader.view(rid)["calls"], 1)
        with self.reader.connection(rid) as db:
            self.assertIsNone(db.execute("SELECT mac FROM ev_turns").fetchone()[0])

    def test_unanswered_probe_retains_attestation(self):
        for fault in ("epoch", "null", "replacement"):
            rid = self.stage(1)
            with patch.object(Subscriber, "infer", side_effect=OSError("lost probe")):
                v = self.finish(rid)
            self.assertEqual((v["calls"], v["status"]), (1, "paused"))
            if fault == "epoch":
                self.reader.native[1].epoch = "new"
            else:
                with self.reader.connection(rid) as db:
                    db.execute(
                        "UPDATE ev_meta SET identity=?", (None if fault == "null" else "different",)
                    )
                self.reader.native[1].close()
                self.reader.native = None
            with patch.object(Subscriber, "infer", side_effect=AssertionError) as infer:
                if fault == "epoch":
                    result = self.finish(rid)
                    self.assertIn("epoch", result["error"])
                else:
                    with self.assertRaisesRegex(ValueError, "policy changed"):
                        self.reader.start(rid)
                infer.assert_not_called()
            self.assertEqual(self.reader.view(rid)["calls"], 1)

    def test_protected_sibling_behind_unanswered_read(self):
        original = Subscriber.infer

        def miss(worker, slot, req):
            if req["role"] == "read" and slot == 0:
                raise OSError("missing first")
            return original(worker, slot, req)

        for tamper in (True, False):
            rid = self.stage(2)
            with patch.object(Subscriber, "infer", miss):
                v = self.finish(rid)
            self.assertEqual((v["status"], v["calls"]), ("paused", 3))
            with self.reader.connection(rid) as db:
                self.assertEqual(
                    db.execute("SELECT state FROM ev_turns WHERE id=3").fetchone()[0], "accepted"
                )
                if tamper:
                    db.execute("UPDATE ev_turns SET state='sent',output=NULL,proof=NULL WHERE id=3")
            if tamper:
                with self.assertRaisesRegex(ValueError, "policy changed"):
                    self.reader.start(rid)
            else:
                self.assertEqual(self.finish(rid)["status"], "complete")
                self.logical(rid)
                with self.reader.connection(rid) as db:
                    self.assertEqual(
                        db.execute("SELECT count(*) FROM ev_turns WHERE role='read'").fetchone()[0],
                        3,
                    )

    def test_preprobe_worker_is_bound(self):
        for tamper in (True, False):
            rid = self.stage(1)
            with patch.object(Subscriber, "prepare", side_effect=OSError("before dispatch")):
                self.assertEqual(self.finish(rid)["calls"], 0)
            if tamper:
                with self.reader.connection(rid) as db:
                    db.execute("UPDATE ev_meta SET identity=NULL")
                with self.assertRaisesRegex(ValueError, "policy changed"):
                    self.reader.start(rid)
            else:
                self.reader.native[1].epoch = "changed"
                v = self.finish(rid)
                self.assertEqual(v["calls"], 0)
                self.assertIn("epoch", v["error"])

    def test_rejected_start_has_no_clock_charge(self):
        import time

        rid = self.stage(2, max_calls=5, max_seconds=10)
        with self.assertRaisesRegex(ValueError, "call limit"):
            self.reader.start(rid)
        self.assertNotIn(rid, self.reader.clock_origins)
        with patch("time.monotonic_ns", return_value=time.monotonic_ns() + 11 * 10**9):
            self.assertEqual(self.finish(rid, max_calls=100)["status"], "complete")

    def test_expiry_at_dispatch_and_native_callback(self):
        from myrmia.native_worker import check_deadline
        import time

        now = time.monotonic_ns()
        rid = self.stage(2, max_seconds=10)
        dispatch = Evidence.dispatch

        def delayed(engine, req, aid):
            nonlocal now
            if req["role"] == "probe":
                original = engine.check_worker

                def check():
                    nonlocal now
                    original()
                    now += 11 * 10**9

                engine.check_worker = check
            return dispatch(engine, req, aid)

        with (
            patch("time.monotonic_ns", side_effect=lambda: now),
            patch.object(Evidence, "dispatch", delayed),
            patch.object(Subscriber, "infer") as infer,
        ):
            v = self.finish(rid)
            infer.assert_not_called()
            self.assertIn("elapsed", v["error"])
            with self.reader.connection(rid) as db:
                req = json.loads(db.execute("SELECT request FROM ev_turns").fetchone()[0])
            self.assertLess(time.time_ns(), req["deadline_ns"])
            with self.assertRaisesRegex(ValueError, "elapsed"):
                check_deadline(req)

    def test_disk_full_resumes_do_not_grow_or_charge(self):
        for slots in (1, 2):
            rid = self.stage(slots, max_disk_bytes=1)
            size = self.reader.view(rid)["bounds"]["used_bytes"]
            for _ in range(100):
                v = self.finish(rid, max_disk_bytes=size)
                self.assertEqual((v["status"], v["calls"], v["generation"]), ("paused", 0, 0))
                self.assertEqual(v["bounds"]["used_bytes"], size)
                self.assertIn("disk limit", v["error"])
            with self.reader.connection(rid) as db:
                self.assertFalse(db.execute("SELECT 1 FROM ev_authorizations").fetchone())
            self.assertEqual(self.finish(rid, max_disk_bytes=10**7)["status"], "complete")
            self.logical(rid)

    def test_disk_refusal_at_sqlite_overflow_boundary(self):
        def stage(n):
            return self.reader.stage(
                [("p", io.BytesIO(b"Mira."))],
                goal="X" * n,
                worker="native",
                operation="evidence",
                slots=slots,
                context=8192,
                max_disk_bytes=1,
            )["id"]

        for slots in (1, 2):
            calibration = stage(1)
            with self.reader.connection(calibration) as db:
                fixed = len(db.execute("SELECT config FROM run").fetchone()[0].rstrip()) - 1
            for length in (3960, 3960 + 4092):
                rid = stage(length - fixed)
                v = self.reader.view(rid)
                size = v["bounds"]["used_bytes"]
                for _ in range(2):
                    stopped = self.finish(rid, max_disk_bytes=size)
                    self.assertEqual((stopped["status"], stopped["calls"]), ("paused", 0))
                    self.assertIn("disk limit", stopped["error"])
                    self.assertEqual(stopped["bounds"]["used_bytes"], size)

    def test_expired_read_never_commits(self):
        import time

        append = ledger.append
        for slots in (1, 2):
            for clock in ("time_ns", "monotonic_ns"):
                now = getattr(time, clock)()
                rid = self.stage(slots, max_seconds=10)

                def stall(db, key):
                    nonlocal now
                    append(db, key)
                    if db.execute(
                        "SELECT 1 FROM ev_turns WHERE state='accepted' AND role='read'"
                    ).fetchone():
                        now += 20 * 10**9

                with (
                    patch.object(ledger, "append", stall),
                    patch.object(time, clock, side_effect=lambda: now),
                ):
                    v = self.finish(rid)
                self.assertIn("elapsed", v["error"])
                self.assertEqual((v["calls"], v["credited"]), (1 + slots, 0))
                with self.reader.connection(rid) as db:
                    self.assertFalse(
                        db.execute(
                            "SELECT 1 FROM ev_turns WHERE state='accepted' AND role='read'"
                        ).fetchone()
                    )
                self.assertEqual(self.finish(rid, max_seconds=100)["status"], "complete")
                self.logical(rid)

    def test_regressing_wall_time_does_not_issue_authorization(self):
        rid = self.stage(1, max_calls=6)
        v = self.finish(rid)
        with patch("time.time_ns", return_value=10):
            with self.assertRaisesRegex(ValueError, "backwards"):
                self.reader.start(rid, max_calls=100)
        self.assertEqual(self.reader.view(rid)["calls"], v["calls"])
        self.assertEqual(self.finish(rid, max_calls=100)["status"], "complete")

    def test_expiry_during_anchor(self):
        import time

        rid = self.stage(1, max_seconds=10)
        replace = Path.replace
        now = time.time_ns()

        def delay(p, dest):
            nonlocal now
            result = replace(p, dest)
            if p.suffix == ".tmp" and dest.suffix == ".seal":
                now += 20 * 10**9
            return result

        with patch.object(Path, "replace", delay), patch("time.time_ns", side_effect=lambda: now):
            v = self.finish(rid)
            self.assertEqual((v["status"], v["answer"]), ("paused", None))
            self.assertIn("elapsed", v["error"])
            self.assertEqual(self.finish(rid, max_seconds=60)["status"], "complete")
        self.logical(rid)

    def test_cleanup_failure_keeps_final_seal(self):
        rid = self.stage(2)
        with (
            patch.object(Subscriber, "close", side_effect=OSError("cleanup")),
            self.assertLogs(level="WARNING"),
        ):
            self.assertEqual(self.finish(rid)["status"], "complete")
        self.logical(rid)
        with self.assertRaisesRegex(ValueError, "paused run"):
            self.reader.start(rid)

    def test_partial_batch_submission_drains_live_slot(self):
        rid = self.stage(2)
        active, rejected, release = (threading.Event() for _ in range(3))
        executor = self.reader.controller._executor
        submit = executor.submit

        def block(*args):
            active.set()
            release.wait(10)
            return Subscriber.infer(*args)

        def issue(fn, req, aid):
            if req["role"] == "read":
                if req["slot"] == 0:
                    return submit(block, self.reader.native[1], 0, req)
                self.assertTrue(active.wait(5))
                rejected.set()
                raise RuntimeError("second submit failed")
            return submit(fn, req, aid)

        with patch.object(executor, "submit", issue):
            self.reader.start(rid)
            try:
                self.assertTrue(rejected.wait(5))
                job = self.reader.active[rid]
                job.join(0.1)
                self.assertTrue(job.is_alive())
                with self.assertRaisesRegex(ValueError, "active reading"):
                    self.reader.start(rid)
            finally:
                release.set()
            v = self.reader.wait(rid)
        self.assertIn("second submit failed", v["error"])
        self.assertEqual(v["calls"], 3)
        self.assertEqual(self.finish(rid)["status"], "complete")
        self.logical(rid)

    def test_submit_raises_after_enqueue(self):
        for slots in (1, 2):
            rid = self.stage(slots)
            executor = self.reader.controller._executor
            submit = executor.submit
            picked_up = threading.Event()
            abandoned = []

            def issue(fn, req, aid):
                if req["role"] != "read":
                    return submit(fn, req, aid)

                def started():
                    picked_up.set()
                    return fn(req, aid)

                abandoned.append(submit(started))
                self.assertTrue(picked_up.wait(5))
                raise RuntimeError("thread startup failed after enqueue")

            original = Subscriber.infer
            roles = []

            def count(worker, slot, req):
                roles.append(req["role"])
                return original(worker, slot, req)

            with patch.object(executor, "submit", issue), patch.object(Subscriber, "infer", count):
                v = self.finish(rid)
                self.assertIn("after enqueue", v["error"])
                self.assertEqual(v["calls"], slots + 1)
                self.assertIsNone(abandoned[0].result(timeout=5))
                self.assertEqual(roles, ["probe"])
            self.assertEqual(self.finish(rid)["status"], "complete")
            self.logical(rid)

    def test_hard_exit_after_dispatch(self):
        import subprocess
        import sys

        # Deliberately terminate an isolated child with a committed, unanswered
        # batch. Neither Reader.drive nor the client's cleanup can run.
        program = """
import io,os,sys
from myrmia import Client
from tests.test_reader_recovery import Subscriber
class Exit(Subscriber):
    def infer(self,slot,request):
        if request["role"]=="read":
            os._exit(73)
        return super().infer(slot,request)
client=Client(sys.argv[1],max_workers=2)
reader=client.complete_reader
reader.native_factory=Exit
rid=reader.stage([("same",io.BytesIO(b"Mira.")) for _ in range(2)],
    slots=int(sys.argv[2]),context=1024,goal="Where?",operation="evidence",
    worker="native",max_calls=30)["id"]
print(rid,flush=True)
reader.start(rid)
reader.wait(rid)
"""
        for slots in (1, 2):
            with TemporaryDirectory() as folder:
                child = subprocess.run(
                    [sys.executable, "-c", program, folder, str(slots)],
                    stdout=subprocess.PIPE,
                    timeout=30,
                )
                self.assertEqual(child.returncode, 73)
                rid = child.stdout.decode().strip()
                with Client(folder, max_workers=2) as client:
                    reader = client.complete_reader
                    reader.native_factory = Subscriber
                    v = reader.view(rid)
                    self.assertEqual(
                        (v["status"], v["calls"], v["answer"]), ("paused", slots + 1, None)
                    )
                    reader.start(rid)
                    result = reader.wait(rid)
                    self.assertIn("attested worker exited", result["error"])
                    self.assertEqual(result["calls"], slots + 1)
                    with reader.connection(rid) as db:
                        self.assertEqual(
                            db.execute(
                                "SELECT count(*) FROM ev_turns WHERE state='discarded' AND mac IS NOT NULL"
                            ).fetchone()[0],
                            slots,
                        )
