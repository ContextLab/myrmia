"""Scripted scheduler controls. The judge is separate from worker proposals."""

import tempfile
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest

from myrmia import Client
from myrmia.admission import Pool
from myrmia.task_work import Job, Limits, Decision, Envelope


def right(frame):
    args = frame["job"]["args"]
    values = [d["value"] for d in frame["inputs"]]
    if frame["job"]["op"] == "literal":
        return args + sum(frame["updates"])
    if frame["job"]["op"] == "source":
        return frame["text"].upper()
    if frame["job"]["op"] == "lookup" and not values:
        return {"request": args}
    return sum(values)


class Judge:
    name = "test.add.1"

    def check(self, frame, reply):
        if reply != right(frame) or type(reply) is not type(right(frame)):
            return Decision("retry", "wrong")
        if isinstance(reply, dict):
            return Decision("ask", reply["request"], {"resume": "add"})
        return Decision("accept", reply)

    def change(self, job, prior, update):
        return job["op"] == "literal" and type(update) is int


def worker(frame):
    return Envelope(frame["ticket"], right(frame))


JOBS = (
    Job("result", "add", ("a", "b", "other")),
    Job("a", "lookup", args="x", parent="result"),
    Job("b", "lookup", args="x", parent="result"),
    Job("other", "literal", args=2, parent="result"),
    Job("x", "literal", args=5, parent="a"),
)


class WorkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.c = Client(self.tmp.name)
        self.c._controller.local_pool = Pool(Path(self.tmp.name) / "test.lock")
        self.addCleanup(self.c.close)

    def make(self, jobs=JOBS, **kw):
        g = self.c.stage_task("Add", [("n", b"abc")], project="p")
        return g.start_work(jobs, ("result",), Judge(), limits=Limits(**kw))

    def test_scoped_subscriptions_and_revision(self):
        for slots in (1, 2):
            q = self.make(slots=slots)
            s = q.run(worker)
            self.assertEqual(s.answers, {"result": 12})
            self.assertEqual(s.calls, 7)
            self.assertEqual(s.status, "complete")
            self.assertEqual(s.counts["x"], 1)
            graph = q.graph
            self.assertEqual(len(graph.page(s.tasks["x"], reverse=True, role="requests").edges), 2)
            old = s.results.copy()
            q.revise("x", 4)
            self.assertEqual(q.inspect().answers, {})
            for k, ref in old.items():
                if k == "other":
                    graph.get(ref)
                else:
                    with self.assertRaises(ValueError):
                        graph.get(ref)
            new = q.run(worker)
            self.assertEqual(new.answers, {"result": 20})
            self.assertEqual(new.results["other"], old["other"])
            for k in ("a", "b", "result", "x"):
                self.assertEqual(new.results[k].number, old[k].number)
                self.assertEqual(new.results[k].revision, 2)
            with self.assertRaises(ValueError):
                q.revise("a", 10)
            again = self.c.task_graph(graph.id, project="p").work(Judge())
            self.assertEqual(again.inspect(), new)

    def test_failure_and_cycle(self):
        q = self.make(retries=1)
        s = q.run(lambda f: Envelope(f["ticket"], 999))
        self.assertEqual(s.status, "unresolved")
        self.assertFalse(s.answers)
        self.assertIn("a", s.gaps)
        self.assertEqual(s.calls, 6)
        q = self.make((Job("result", "lookup", args="b"), Job("b", "lookup", args="result")))
        s = q.run(worker)
        self.assertEqual(s.status, "unresolved")
        self.assertEqual(s.gaps, {"result": "cycle", "b": "cycle"})
        self.assertEqual(s.calls, 2)

    def test_cost_stops_and_stale(self):
        for kw in ({"calls": 3}, {"traffic": 10}, {"context": 32}):
            q = self.make(**kw)
            self.assertEqual(q.run(worker).status, "budget")
            self.assertEqual(q.inspect().calls, 0)
        q = self.make(retries=1)
        seen = set()

        def stale(frame):
            key = frame["job"]["name"]
            if key not in seen:
                seen.add(key)
                if key == "b":
                    raise RuntimeError("failed instance")
                return Envelope("earlier", right(frame))
            return worker(frame)

        out = q.run(stale)
        self.assertEqual(out.answers, {"result": 12})
        self.assertEqual(out.calls, 12)
        self.assertEqual(q.inspect(), out)

    def test_resume_every_commit(self):
        class Lost(Exception):
            pass

        def halt(event):
            raise Lost()

        for slots in (1, 2):
            q = self.make(slots=slots, calls=100, retries=10)
            baseline = q.run(worker)
            for cut in range(baseline.events):
                q = self.make(slots=slots, calls=100, retries=10)
                count = 0

                def stop(event):
                    nonlocal count
                    if count == cut:
                        halt(event)
                    count += 1

                with self.assertRaises(Lost):
                    q.run(worker, after_commit=stop)
                before = q.inspect()
                ident = q.graph.id
                q.graph.close()
                again = self.c.task_graph(ident, project="p").work(Judge())
                after = again.run(worker)
                self.assertEqual(after.answers, baseline.answers)
                self.assertEqual(after.calls, baseline.calls + before.reserved)
                self.assertEqual(after.abandoned, before.reserved)

    def test_actual_concurrency_and_exclusion(self):
        q = self.make(slots=2)
        barrier = threading.Barrier(2)

        def delayed(frame):
            if frame["job"]["name"] in ("a", "b") and not frame["inputs"]:
                barrier.wait(timeout=3)
                with self.assertRaises(ValueError):
                    q.graph.work(Judge()).run(worker)
                time.sleep(0.01)
            return worker(frame)

        self.assertEqual(q.run(delayed).calls, 7)

    def test_source_handle(self):
        graph = self.c.stage_task("Uppercase", [("d", b"abc")], project="a")
        source = list(graph.sources())[-1]
        leaf = next(graph.leaves(source))
        job = Job("result", "source", source=leaf)
        q = graph.start_work((job,), ("result",), Judge())
        self.assertEqual(q.run(worker).answers, {"result": "ABC"})
        self.assertFalse(graph.coverage()["complete"])
        other = self.c.stage_task("Uppercase", [("d", b"abc")], project="a")
        with self.assertRaises(ValueError):
            other.start_work((job,), ("result",), Judge())

    def test_version_and_authority(self):
        q = self.make()
        q.run(worker)

        class Different(Judge):
            name = "other"

        class Drift(Judge):
            def check(self, frame, reply):
                return Decision("accept", "changed")

        for method in [Different(), Drift()]:
            with self.assertRaises(ValueError):
                q.graph.work(method).inspect()
        with self.assertRaises(ValueError):
            q.graph._task(q.graph.root, "injected", {})
        old = q.inspect()
        note = q.graph.page(old.tasks["a"], role="message").edges[-1].target
        q.revise("x", 1)
        with self.assertRaises(ValueError):
            q.graph.get(note)
        self.assertEqual(q.inspect().results, {"other": old.results["other"]})

    def test_already_known_cost_of_later_mandatory_work(self):
        jobs = (Job("result", "add", ("other",), args="*" * 4096), Job("other", "literal", args=5))
        for limits in (dict(context=2048), dict(traffic=3200, context=7000)):
            q = self.make(jobs, **limits)
            out = q.run(worker)
            self.assertEqual((out.status, out.calls), ("budget", 0))

    def test_traffic_and_close(self):
        q = self.make(slots=2)
        stopped = []

        def propose(frame):
            try:
                self.c.close()
            except RuntimeError:
                stopped.append(True)
            return worker(frame)

        s = q.run(propose, waves=1)
        self.assertEqual(len(stopped), 2)
        self.assertGreater(s.traffic, 0)
        self.assertEqual(q.inspect().traffic, s.traffic)
        self.assertEqual(q.run(worker).answers, {"result": 12})

    def test_late_change_removes_old_request(self):
        class Select(Judge):
            name = "test.select.1"

            def change(self, job, prior, update):
                return job["op"] == "select" and update == "new"

            def check(self, frame, reply):
                if frame["job"]["op"] == "select":
                    if not frame["inputs"]:
                        return Decision("ask", "new" if frame["updates"] else "old")
                    return Decision("accept", frame["inputs"][0]["value"])
                return super().check(frame, reply)

        g = self.c.stage_task("Which?", [], project="p")
        q = g.start_work(
            (Job("result", "select"), Job("old", "literal", args=1), Job("new", "literal", args=2)),
            ("result",),
            Select(),
            limits=Limits(calls=4),
        )
        q.run(worker, waves=1)
        q.revise("result", "new")
        after = q.run(worker)
        self.assertEqual(after.answers, {"result": 2})
        self.assertNotIn("old", after.counts)

    def test_shutdown_and_transient_faults(self):
        for fault in ("malformed", "oversized", "stale", "failure"):
            q = self.make((Job("result", "literal", args=4),), retries=0)

            def fail(f):
                if fault == "malformed":
                    return Envelope(f["ticket"], float("nan"))
                if fault == "oversized":
                    return Envelope(f["ticket"], "z" * 513)
                if fault == "stale":
                    return Envelope("not the ticket", 4)
                raise RuntimeError("synthetic fault")

            result = q.run(fail)
            self.assertEqual(result.gaps, {"result": fault})
            self.assertEqual(result.calls, 1)
            self.assertEqual(q.run(worker), result)

    def test_arbitrary_forward_reference_and_paging(self):
        jobs = tuple(
            [
                Job("result", "add", ("one", "two")),
                Job("one", "lookup", args="third", scope="v1"),
                Job("two", "lookup", args="fourth", scope="v2"),
                Job("third", "literal", args=1, parent="two", scope="v1"),
                Job("fourth", "literal", args=2, parent="third", scope="v2"),
            ]
        )
        q = self.make(jobs)
        s = q.run(worker)
        self.assertEqual(s.answers, {"result": 3})
        pages = q.graph.page(s.tasks["one"], role="message", limit=1)
        self.assertTrue(pages.cursor)
        first, pages2 = (
            pages.edges[0].target,
            q.graph.page(s.tasks["one"], role="message", cursor=pages.cursor),
        )
        self.assertEqual(q.graph.get(first).info["state"], {"resume": "add"})
        self.assertEqual(q.graph.get(pages2.edges[0].target).info["value"], 1)
        self.assertEqual(s.results["fourth"].scope, "v2")
        with q.graph._snapshot(write=True):
            q.graph._connect(s.results["result"].number, s.results["third"].number, "depends")
        with self.assertRaises(ValueError):
            q.inspect()

    def test_admission_does_not_spend_retry(self):
        q = self.make((Job("result", "literal", args=1),))
        with tempfile.TemporaryDirectory() as d, Client(d) as other:
            other._controller.local_pool = Pool(self.c._controller.local_pool.path)
            with other._controller.local_pool.reserve():
                with self.assertRaisesRegex(ValueError, "in use"):
                    q.run(worker)
            self.assertEqual(q.inspect().calls, 0)
            self.assertEqual(q.run(worker).answers, {"result": 1})

    def test_cycle_visible_under_budget(self):
        g = self.c.stage_task("cycle", [], project="p")
        q = g.start_work(
            (Job("x", "add", ("x",)), Job("y", "literal", args=1)),
            ("x", "y"),
            Judge(),
            limits=Limits(calls=1),
        )
        out = q.run(worker)
        self.assertEqual(out.gaps, {"x": "cycle", "y": "calls"})

    def test_replay_still_has_driver(self):
        q = self.make()
        inspect = q.inspect

        def concurrent():
            with self.assertRaises(ValueError):
                q.graph.work(Judge()).revise("x", 1)
            with self.assertRaises(RuntimeError):
                self.c.close()
            return inspect()

        q.inspect = concurrent
        self.assertEqual(q.run(worker).answers, {"result": 12})

    def test_bad_reply_does_not_cost_sibling(self):
        g = self.c.stage_task("Two", [], project="p")
        q = g.start_work(
            (Job("x", "literal", args=1), Job("y", "literal", args=2)),
            ("x", "y"),
            Judge(),
            limits=Limits(slots=2, context=24000, reply=21000, retries=0),
        )

        def deep(f):
            if f["job"]["name"] == "y":
                return worker(f)
            value = 1
            for _ in range(9995):
                value = [value]
            return Envelope(f["ticket"], value)

        out = q.run(deep)
        self.assertEqual(out.gaps, {"x": "malformed"})
        self.assertEqual(set(out.results), {"y"})
        self.assertEqual(out.reserved, 0)

    def test_successive_amendments(self):
        q = self.make()
        with self.assertRaises(ValueError):
            q.revise("x", 7)
        q.run(worker)
        q.revise("x", 1)
        q.revise("x", 2)
        after = q.run(worker)
        self.assertEqual(after.answers, {"result": 18})
        self.assertEqual(after.counts["x"], 2)

    def test_process_loss_during_worker(self):
        code = """
import os,sys
from pathlib import Path
from tests.test_task_work import Client, Judge, JOBS, Limits, Pool
with Client(sys.argv[1]) as client:
    client._controller.local_pool=Pool(Path(sys.argv[1])/"test.lock")
    g=client.stage_task("Add", [("n",b"abc")],project="p")
    Path(sys.argv[1],"id").write_text(g.id)
    q=g.start_work(JOBS,("result",),Judge(),limits=Limits(slots=2))
    q.run(lambda frame: os._exit(40))
"""
        with tempfile.TemporaryDirectory() as d:
            proc = subprocess.run([sys.executable, "-B", "-c", code, d], timeout=30)
            self.assertEqual(proc.returncode, 40)
            with Client(d) as client:
                client._controller.local_pool = Pool(Path(d) / "test.lock")
                q = client.task_graph(Path(d, "id").read_text(), project="p").work(Judge())
                self.assertEqual(q.inspect().reserved, 2)
                after = q.run(worker)
                self.assertEqual(
                    (after.answers, after.calls, after.abandoned), ({"result": 12}, 9, 2)
                )

    def test_close_during_active_queue(self):
        q = self.make(retries=0)

        def interrupt(kind):
            if kind == "reserve":
                with self.assertRaises(RuntimeError):
                    q.graph.close()
                with self.assertRaises(RuntimeError):
                    self.c.complete_reader.close()
                other = self.c.task_graph(q.graph.id, project="p")
                other.close()

        self.assertEqual(q.run(worker, after_commit=interrupt).answers, {"result": 12})

    def test_preflight_limits_numeric_expansion_and_depth(self):
        from myrmia.task_work import _bounded

        with self.assertRaises(OverflowError):
            _bounded([10**4095] * 10500, 21000)
        data = []
        for _ in range(63):
            data = [data]
        _bounded(data, 21000)
        with self.assertRaises(ValueError):
            _bounded([data], 21000)

    def test_handoff_expansion_is_bounded(self):
        import tracemalloc

        class Large(Judge):
            name = "test.large"

            def check(self, frame, reply):
                return Decision("accept", reply)

        g = self.c.stage_task("repeat", [], project="p")
        jobs = (Job("root", "add", ("x",) * 200), Job("x", "literal"))
        q = g.start_work(
            jobs, ("root",), Large(), limits=Limits(context=131072, reply=65536, traffic=2 << 20)
        )
        tracemalloc.start()
        try:
            s = q.run(lambda f: Envelope(f["ticket"], "!" * 65000))
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 8 << 20)
        self.assertEqual((s.status, s.calls, s.gaps), ("budget", 1, {"root": "context"}))

    def test_replay_rejects_hidden_reply(self):
        q = self.make((Job("result", "literal", args=1),), retries=0)

        def crash(event):
            raise RuntimeError("lost")

        with self.assertRaises(RuntimeError):
            q.run(worker, after_commit=crash)
        g = q.graph
        task = q.inspect().tasks["result"]
        dispatch = g.page(task, role="attempt").edges[0].target
        ticket = g.get(dispatch).info["ticket"]
        with g._snapshot(write=True):
            g._put(
                "execution",
                "finish",
                {"replies": [dict(ticket=ticket, fault="failure", value="z" * 30000)]},
                source=1,
            )
        with self.assertRaises(ValueError):
            q.inspect()

    def test_close_does_not_block_source_reopen(self):
        entered = threading.Event()
        rejected = threading.Event()
        client = self.c

        class Reopen(Judge):
            name = "test.reopen"

            def check(self, frame, reply):
                entered.set()
                if not rejected.wait(1):
                    raise ValueError("Close blocked on active graph lock")
                ref = frame["job"]["source"]
                other = client.task_graph(ref["run"], project=ref["project"])
                try:
                    source = list(other.sources())[-1]
                    if b"".join(other.stream(source)).decode() != frame["text"]:
                        raise ValueError("Changed source")
                finally:
                    other.close()
                return super().check(frame, reply)

        graph = client.stage_task("Copy", [("p", b"abc")], project="lock")
        leaf = next(graph.leaves(list(graph.sources())[-1]))
        q = graph.start_work((Job("r", "source", source=leaf),), ("r",), Reopen())

        def closing():
            if entered.wait(3):
                try:
                    graph.close()
                except RuntimeError:
                    rejected.set()

        thread = threading.Thread(target=closing, daemon=True)
        thread.start()
        try:
            self.assertEqual(q.run(worker).answers, {"r": "ABC"})
        finally:
            thread.join(3)
        self.assertTrue(rejected.is_set())

    def test_checker_source_before_sqlite_spill(self):
        graph = self.c.stage_task("Verify", [("p", b"abc")], project="spill")
        leaf = next(graph.leaves(list(graph.sources())[-1]))
        other = self.c.task_graph(graph.id, project="spill")
        graph._db.execute("PRAGMA graph.cache_size=8")
        other._db.execute("PRAGMA busy_timeout=100")

        class Reopen(Judge):
            name = "spill.1"

            def check(self, frame, reply):
                return Decision("accept", len(other.get(leaf).data))

            def change(self, job, prior, update):
                return other.get(leaf).data == b"abc"

        q = graph.start_work(
            (Job("r", "read", source=leaf),),
            ("r",),
            Reopen(),
            limits=Limits(context=800000, reply=300000),
        )

        def big(frame):
            return Envelope(frame["ticket"], "z" * 250000)

        self.assertEqual(q.run(big).answers, {"r": 3})
        q.revise("r", "z" * 250000)
        self.assertEqual(q.run(big).answers, {"r": 3})

    def test_staging_during_checks_and_replay(self):
        client = self.c
        graph = client.stage_task("copy", [("n", b"abc")], project="a")
        leaf = next(graph.leaves(list(graph.sources())[-1]))
        checks = []

        class Reopen(Judge):
            name = "reopen.2"

            def check(self, frame, reply):
                if graph._db.in_transaction:
                    raise RuntimeError("Application running in SQL transaction")
                sibling = client.stage_task("unrelated", [], project="other")
                sibling.close()
                checks.append(graph.get(leaf).data)
                return super().check(frame, reply)

        q = graph.start_work((Job("result", "source", source=leaf),), ("result",), Reopen())
        self.assertEqual(q.run(worker).answers, {"result": "ABC"})
        self.assertEqual(checks, [b"abc", b"abc"])

    def test_callback_cannot_launch_work_while_holding_slot(self):
        q = self.make()
        with self.c._controller.inference_slots:
            with self.assertRaises(ValueError):
                q.run(worker)
        self.assertEqual(q.inspect().calls, 0)
        self.assertEqual(q.run(worker).answers, {"result": 12})

    def test_program_prefix_and_record(self):
        from myrmia.task_work import _manifest, _Machine

        judge = Judge()
        spec = _manifest((Job("r", "literal", args=1),), ("r",), Limits(calls=1), judge)
        for mutation in ("dispatch", "result", "owner", "raw", "limits", "unknown"):
            g = self.c.stage_task("N", [], project="p")
            with g._snapshot(write=True):
                if mutation == "dispatch":
                    g._put("execution", "dispatch", {"hidden": "x"}, source=1)
                if mutation == "result":
                    g._put("result", "checked", {"value": 2}, source=1)
                config = spec.copy()
                if mutation == "limits":
                    config["limits"] = {}
                if mutation == "unknown":
                    config["duplicate"] = 1
                g._put(
                    "execution",
                    "program",
                    config,
                    source=99 if mutation == "owner" else 1,
                    raw=b"x" if mutation == "raw" else b"",
                )
                _Machine(g, judge).init(spec)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                g.work(judge).run(worker)

    def test_admission_spans_exceptional_drain(self):
        g = self.c.stage_task("Concurrent", [], project="p")
        q = g.start_work(
            (Job("x", "literal", args=1), Job("y", "literal", args=2)),
            ("x", "y"),
            Judge(),
            limits=Limits(slots=2),
        )
        y_started = threading.Event()
        contender = Pool(self.c._controller.local_pool.path)
        acquired = []

        def interrupted(frame):
            if frame["job"]["name"] == "x":
                y_started.wait(2)
                raise SystemExit("interrupted")
            y_started.set()
            time.sleep(0.1)
            try:
                with contender.reserve():
                    acquired.append(True)
            except ValueError:
                pass
            return worker(frame)

        with self.assertRaises(SystemExit):
            q.run(interrupted)
        self.assertEqual(acquired, [])
        self.assertEqual(q.inspect().reserved, 2)
        self.assertEqual(q.run(worker).answers, {"x": 1, "y": 2})
