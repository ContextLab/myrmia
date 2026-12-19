"""Fault injection and reconstruction from the prompts actually passed to inference."""

import io
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from myrmia import Client
from myrmia.delivery import Llama, digest, canonical
from myrmia.instances import BLOCK, Execution, extend


class Recording:
    before = after = ""
    template = "recording"

    def __init__(self, cfg, calls, respond):
        self.cfg, self.calls, self.respond = cfg, calls, respond
        cfg["identity"] = "test"

    def check(self):
        pass

    def count(self, text):
        return len(text.encode())

    def prepare(self, prompt, limit):
        if self.count(prompt) + limit > self.cfg["context"]:
            raise AssertionError("Unexpected overflow")
        return dict(prompt=list(prompt.encode()), limit=limit)

    def infer(self, prompt, req):
        data = bytes(req["prompt"])
        assert data == prompt.encode()
        self.calls.append(data)
        out = self.respond(prompt)
        return out, dict(
            model=self.cfg["model"],
            backend="test",
            template=self.template,
            echo=digest(data),
            prompt=digest(data),
            request=digest(canonical(req)),
            prefill=len(data),
            generated=8,
        )


class Instances(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.calls = []
        self.respond = lambda prompt: "Done"
        self.open_client()
        self.w = self.c.add_worker("local", endpoint="http://localhost:18888/v1")

    def open_client(self):
        self.c = Client(self.path, max_workers=3, service_slots=2)
        self.addCleanup(self.c.close)
        self.reader = self.c.complete_reader
        self.reader.engine = lambda cfg: Recording(cfg, self.calls, self.respond)

    def stage(self, *items, **kwargs):
        cfg = dict(worker=self.w, context=4096, goal="Summarize", max_calls=200)
        cfg.update(kwargs)
        job = self.reader.stage([("same.txt", io.BytesIO(b)) for b in items], **cfg)
        return job["id"]

    def finish(self, rid, **kw):
        self.reader.start(rid, **kw)
        return self.reader.wait(rid)

    def test_stop_while_waiting_for_service(self):
        controller = self.c._controller
        capacity = controller.capacity
        capacity.directory = self.path / "leases"
        endpoint = "http://127.0.0.1:18888/v1"
        queued = threading.Event()
        slot = controller.transport_slot

        def enter(*args):
            queued.set()
            return slot(*args)

        rid = self.stage(b"alpha")
        with (
            capacity.lease(endpoint, 5, lambda: False),
            capacity.lease(endpoint, 5, lambda: False),
            patch.object(controller, "transport_slot", side_effect=enter),
            patch.object(Recording, "check") as check,
        ):
            self.reader.start(rid)
            self.assertTrue(queued.wait(3))
            check.reset_mock()
            self.reader.stop(rid)
            waiter = threading.Thread(target=self.reader.wait, args=(rid,))
            waiter.start()
            waiter.join(2)
            self.assertFalse(waiter.is_alive())
            self.assertEqual(self.reader.view(rid)["calls"], 0)
            self.assertFalse(self.calls)
            check.assert_not_called()
        self.assertEqual(self.finish(rid)["status"], "complete")

    def test_reconstruct_duplicate_empty_and_unicode_inputs(self):
        docs = ["🏠\r\n<|eot_id|> ".encode() * 450, b"", b" \t\r\n", b"duplicate", b"duplicate"]
        for slots in (1, 3):
            self.calls.clear()
            rid = self.stage(*docs, slots=slots)
            self.assertFalse(self.calls)
            view = self.finish(rid)
            self.assertEqual(view["status"], "complete", view["error"])
            self.assertEqual(view["credited"], sum(map(len, docs)))
            self.assertEqual(view["covered"], len(docs))
            recovered = [bytearray() for _ in docs]
            with self.reader.connection(rid) as db:
                self.assertEqual(view["calls"], len(self.calls))
                for n in db.execute("SELECT * FROM nodes WHERE role='read' ORDER BY id"):
                    proof = json.loads(n["receipt"])
                    raw = next(c for c in self.calls if digest(c) == proof["prompt"])
                    key, start, end, h = proof["slices"][0]
                    self.assertEqual(n["id"], key)
                    self.assertEqual(digest(raw[start:end]), h)
                    recovered[n["file"]].extend(raw[start:end])
            self.assertEqual(recovered, docs)

    def test_parallel_max_and_one_slot(self):
        lock = threading.Lock()
        active = 0
        peak = 0

        def work(prompt):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            time.sleep(0.012)
            with lock:
                active -= 1
            return "note"

        self.respond = work
        for slots in (1, 2):
            peak = 0
            result = self.finish(self.stage(*[b"note"] * 6, slots=slots))
            self.assertEqual(result["answer"], "note", result["error"])
            self.assertEqual(peak, slots)

    def test_scratchpad_and_recovery(self):
        def reply(prompt):
            if "Document 0 " in prompt and "Scratchpad" not in prompt:
                return "READ 1 0"
            if "Answer the task" in prompt and "Scratchpad" not in prompt:
                return "NOTE 1"
            return "Read successfully"

        self.respond = reply
        rid = self.stage(b"x" * 2350, b"Last document")
        result = self.finish(rid)
        self.assertEqual(result["status"], "complete", result["error"])
        leaf = self.reader.view(rid, node=1)["nodes"][0]
        self.assertIn("Last document", leaf["messages"][0])
        self.assertIn(1, result["nodes"][0]["links"])
        self.assertEqual(len(result["overview"]), result["total"])
        self.assertIn(1, result["overview"][-1]["links"])
        self.assertGreater(result["calls"], result["done"])

    def test_budget_pause_and_resume(self):
        rid = self.stage(b"a" * 8000, max_calls=2)
        self.assertEqual(self.finish(rid)["status"], "paused")
        self.assertFalse(self.calls)
        self.c.close()
        self.open_client()
        self.assertEqual(self.finish(rid, max_calls=30)["status"], "complete")

    def test_drop_or_normalize_source_or_omit_child(self):
        original = Execution.render
        for target in ("SECRET ", "Note 2:\nDone", " \r\n"):

            def bad(ex, n):
                text, tokens = original(ex, n)
                return text.replace(target, ""), tokens

            rid = self.stage(b"SECRET \r\n", b"REPLY")
            with patch.object(Execution, "render", bad):
                result = self.finish(rid)
            self.assertIsNone(result["answer"])
            self.assertIn("omitted", result["error"])

    def test_truncated_turn_no_credit_or_fallback(self):
        rid = self.stage(b"only input")
        initial = Recording.infer
        for key, value in (
            ("prefill", 0),
            ("echo", "wrong"),
            ("generated", 0),
            ("template", "wrong"),
        ):

            def bad(*args):
                output, receipt = initial(*args)
                receipt[key] = value
                return output, receipt

            with patch.object(Recording, "infer", bad):
                result = self.finish(rid)
            self.assertEqual(result["credited"], 0)
            self.assertIsNone(result["answer"])
        self.assertEqual(self.finish(rid)["status"], "complete")

    def test_queued_cancellation_and_late_return(self):
        blocked = threading.Event()
        release = threading.Event()

        def slow(prompt):
            blocked.set()
            release.wait(5)
            return "late"

        self.respond = slow
        rid = self.stage(b"content")
        self.reader.start(rid)
        self.assertTrue(blocked.wait(5))
        self.reader.stop(rid)
        release.set()
        result = self.reader.wait(rid)
        self.assertEqual(result["credited"], 0)
        self.assertEqual(result["calls"], 1)
        self.assertEqual(self.finish(rid)["status"], "complete")
        release.clear()
        futures = [self.c._controller._executor.submit(release.wait, 5) for _ in range(3)]
        rid = self.stage(b"not dispatched")
        self.reader.start(rid)
        for _ in range(100):
            if self.reader.view(rid)["active"]:
                break
            time.sleep(0.01)
        self.reader.stop(rid)
        release.set()
        self.assertEqual(self.reader.wait(rid)["calls"], 0)
        for f in futures:
            f.result()

    def test_stop_before_publication_and_no_call_resume(self):
        rid = self.stage(b"hello", max_calls=2)
        with patch.object(Execution, "publish", side_effect=ValueError("interrupt")):
            result = self.finish(rid)
        self.assertIsNone(result["answer"])
        self.assertIsNone(result["nodes"][0]["summary"])
        self.assertEqual(result["calls"], 2)
        self.c.close()
        self.open_client()
        resumed = self.finish(rid)
        self.assertEqual(resumed["answer"], "Done", resumed["error"])
        self.assertEqual(resumed["calls"], 2)

    def test_disconnected_or_deleted_input_blocks_publication(self):
        original = Execution.publish
        for sql in (
            "DELETE FROM files WHERE id=1",
            "DELETE FROM nodes WHERE id=1",
            "UPDATE nodes SET parent=NULL WHERE id=1",
            "UPDATE nodes SET end=end-1 WHERE id=1",
            "UPDATE nodes SET summary='replacement' WHERE id=1",
            "UPDATE attempts SET status='discarded' WHERE id=1",
        ):

            def corrupt(ex):
                with ex.db:
                    ex.db.execute(sql)
                original(ex)

            with patch.object(Execution, "publish", corrupt):
                result = self.finish(self.stage(b"hello", b"world"))
            self.assertIsNone(result["answer"], sql)
            self.assertEqual(result["status"], "paused")

    def test_corrupt_database_isolated(self):
        self.c.close()
        folder = self.path / "complete"
        folder.mkdir(exist_ok=True)
        with sqlite3.connect(folder / ("0" * 32 + ".db")):
            pass
        with self.assertLogs(level="WARNING"):
            self.open_client()
            self.reader.list()
        self.assertEqual(self.finish(self.stage(b"x"))["answer"], "Done")

    def test_mutable_input_and_block_replay(self):
        class Changed(io.BytesIO):
            def read(self, n):
                data = super().read(n)
                if self.tell() == BLOCK:
                    self.seek(0)
                    self.write(b"b" * BLOCK)
                return data

        with self.assertRaisesRegex(ValueError, "changed"):
            self.reader.stage([("file", Changed(b"a" * (BLOCK + 1)))], goal="read", worker=self.w)
        ticket = self.reader.begin([dict(name="test", size=2)], "read", self.w)
        with self.assertRaises(ValueError):
            self.reader.seal(**ticket, chain=extend(extend("", 0, "test", 2), 0, 0, digest(b"hi")))
        for _ in range(2):
            self.reader.block(**ticket, file=0, offset=0, data=b"hi", sha256=digest(b"hi"))
        with self.assertRaises(ValueError):
            self.reader.block(**ticket, file=0, offset=0, data=b"ok", sha256=digest(b"ok"))
        self.reader.seal(**ticket, chain=extend(extend("", 0, "test", 2), 0, 0, digest(b"hi")))
        with self.assertRaises(ValueError):
            self.reader.block(**ticket, file=0, offset=0, data=b"hi", sha256=digest(b"hi"))

    def test_strict_server(self):
        server = object.__new__(Llama)
        server.cfg = dict(model="local", identity="test")
        server.check = lambda: None
        reply = dict(
            model="local",
            prompt=Llama.before + "input" + Llama.after,
            truncated=False,
            stop=True,
            tokens_evaluated=2,
            timings=dict(cache_n=0, prompt_n=2),
            stop_type="eos",
            tokens_predicted=1,
            content="ok",
        )
        req = dict(prompt=[1, 2], n_predict=2)
        for field, value in (
            ("truncated", True),
            ("prompt", "wrong"),
            ("stop_type", "limit"),
            ("timings", dict(cache_n=1, prompt_n=1)),
            ("model", "other"),
        ):
            server.call = lambda *a, **kw: dict(reply, **{field: value})
            with self.assertRaises(ValueError):
                server.infer("input", req)
        server.call = lambda *a, **kw: reply
        self.assertEqual(server.infer("input", req)[0], "ok")
        reply["content"] = "    **literal**\n    next\n"
        self.assertEqual(server.infer("input", req)[0], reply["content"])

    def test_cross_file_swap_and_changed_later_file(self):
        original = self.reader.block

        def swap(**kwargs):
            kwargs["file"] = 1 - kwargs["file"]
            return original(**kwargs)

        with (
            patch.object(self.reader, "block", swap),
            self.assertRaisesRegex(ValueError, "changed"),
        ):
            self.stage(b"one", b"two")
        second = self.path / "second.txt"
        second.write_bytes(b"original")

        class Rewrite(io.BytesIO):
            def read(self, n):
                second.write_bytes(b"replaced")
                return super().read(n)

        with self.assertRaisesRegex(ValueError, "changed"):
            self.reader.stage([("one", Rewrite(b"text")), second], worker=self.w, goal="read")

    def test_stop_fences_subsequent_tokenization(self):
        started = threading.Event()
        release = threading.Event()
        seen = []

        def count(engine, text):
            seen.append(text)
            started.set()
            release.wait(3)
            return len(text)

        with patch.object(Recording, "count", count):
            rid = self.stage(b"source" * 10000, b"more")
            self.reader.start(rid)
            self.assertTrue(started.wait(3))
            self.reader.stop(rid)
            release.set()
            self.assertEqual(self.reader.wait(rid)["status"], "paused")
        self.assertEqual(len(seen), 1)
        self.assertFalse(self.calls)

    def test_late_mutation_invalidates_publication(self):
        rid = self.stage(b"hello")
        original = self.reader.authorized

        def race(cfg):
            with self.reader.connection(rid) as db:
                if db.execute("SELECT status FROM run").fetchone()[0] == "checking":
                    db.execute("UPDATE nodes SET summary='forged' WHERE role='write'")
            original(cfg)

        with patch.object(self.reader, "authorized", race):
            result = self.finish(rid)
        self.assertIsNone(result["answer"])
        self.assertIn("changed during validation", result["error"])

    def test_multi_turn_scratchpad_and_incomplete_literal(self):
        def reply(text):
            if "Document 0 " in text:
                if "Scratchpad READ 1 0" not in text:
                    return "READ 1 0"
                if "Scratchpad READ 1 500" not in text:
                    return "READ 1 500"
            return "Done"

        self.respond = reply
        rid = self.stage(b"a" * 2300, b"b" * 1200)
        result = self.finish(rid)
        self.assertEqual(result["status"], "complete", result["error"])
        self.assertIn(
            "Continue with READ", self.reader.view(rid, node=1)["nodes"][0]["messages"][0]
        )
        self.respond = lambda p: "FIND " + "A" * 150
        result = self.finish(self.stage(b"A" * 500, context=2048, fraction=0.15))
        self.assertIn("does not fit", result["error"])
        self.assertIsNone(result["answer"])

    def test_pins_are_additional_and_traceable(self):
        rid = self.stage(b"log line\nPart one\nignored?\n", b"Part two", pin="Part ")
        result = self.finish(rid)
        self.assertEqual(result["status"], "complete", result["error"])
        self.assertIn(b"log line\nPart one\nignored?\n", self.calls[0])
        self.assertIn(b"Part one\nPart two", self.calls[-1])
        self.assertEqual(result["nodes"][0]["links"], [1, 2])

    def test_path_over_legacy_limit_without_model_traffic(self):
        path = self.path / "long.txt"
        with path.open("wb") as stream:
            for _ in range(49):
                stream.write(b" " * BLOCK)
        cfg = self.reader.stage([path], worker=self.w, goal="read")
        self.assertEqual(cfg["bytes"], 49 * BLOCK)
        self.assertFalse(self.calls)

    def test_tampered_required_questions_fail_closed(self):
        original = Execution.resolve
        for sql in (
            "DELETE FROM waits",
            "UPDATE pad SET reply='forged',source=123",
            "DELETE FROM attempts WHERE status='question'",
        ):

            def corrupt(ex, level):
                original(ex, level)
                with ex.db:
                    ex.db.execute(sql)

            self.respond = lambda p: (
                "READ 1 0"
                if "Read the whole passage" in p and "Document 0 " in p and "Scratchpad" not in p
                else "Done"
            )
            with patch.object(Execution, "resolve", corrupt):
                result = self.finish(self.stage(b"one", b"two"))
            self.assertIsNone(result["answer"], sql)
            self.assertEqual(result["status"], "paused")

    def test_required_replies_and_pins_reach_prompt(self):
        render = Execution.render

        def drop(ex, n, *args, **kwargs):
            prompt, evidence = render(ex, n, *args, **kwargs)
            i = prompt.find("\nScratchpad READ")
            if i >= 0:
                prompt = prompt[:i] + prompt[prompt.rindex("\nEnd of evidence.") :]
            return prompt, evidence

        self.respond = lambda p: (
            "READ 1 0"
            if "Read the whole passage" in p and "Document 0 " in p and "Scratchpad" not in p
            else "Done"
        )
        with patch.object(Execution, "render", drop):
            result = self.finish(self.stage(b"left", b"right"))
        self.assertIsNone(result["answer"])
        self.assertIn("omitted", result["error"])
        self.respond = lambda p: "Done"
        plan = Execution.plan

        def corrupt(ex):
            plan(ex)
            with ex.db:
                ex.db.execute("DELETE FROM pins")

        with patch.object(Execution, "plan", corrupt):
            result = self.finish(self.stage(b"Fact one", pin="Fact"))
        self.assertIsNone(result["answer"])
        self.assertIn("Pinned evidence changed", result["error"])

    def test_reused_stream_cannot_change_an_earlier_document(self):
        def docs():
            stream = io.BytesIO(b"old")
            yield "old", stream
            stream.seek(0)
            stream.write(b"new")
            yield "new", stream

        with self.assertRaisesRegex(ValueError, "changed"):
            self.reader.stage(docs(), worker=self.w, goal="read")

    def test_round_funding_independent_of_slot_count(self):
        self.respond = lambda p: (
            "READ 1 0"
            if "Read the whole passage" in p and "Document 0 " in p and "Scratchpad" not in p
            else "Done"
        )
        for slots in (1, 2):
            rid = self.stage(b"aa", b"bb", max_calls=3, slots=slots)
            result = self.finish(rid)
            self.assertEqual(
                (result["calls"], result["credited"], result["status"]), (2, 2, "paused")
            )
            self.assertEqual(self.finish(rid, max_calls=4)["status"], "complete")

    def test_planning_obeys_shared_controller_limit(self):
        entered = threading.Event()

        def check():
            entered.set()
            raise RuntimeError("test draft")

        def plan():
            with self.assertRaisesRegex(RuntimeError, "test draft"):
                self.c.ask("test", worker=self.w, format="text")

        slots = self.c._controller.inference_slots
        # The lease now covers each physical send, including planner continuations.
        with patch("myrmia.workers.openai_compat._post_json", side_effect=lambda *a, **kw: check()):
            with slots, slots, slots:
                t = threading.Thread(target=plan)
                t.start()
                self.assertFalse(entered.wait(0.1))
            t.join(2)
            self.assertTrue(entered.is_set())

    def test_submission_membership_frozen_before_callbacks(self):
        class Popping(io.BytesIO):
            def read(self, n):
                if len(files) == 2:
                    files.pop()
                return super().read(n)

        files = [("first", Popping(b"first")), ("second", io.BytesIO(b"second"))]
        cfg = self.reader.stage(files, worker=self.w, goal="read")
        result = self.finish(cfg["id"])
        self.assertEqual(
            (result["status"], result["documents"], result["credited"]), ("complete", 2, 11)
        )

    def test_scratchpad_links_every_intersecting_leaf(self):
        def reply(prompt):
            if (
                "Read the whole passage" in prompt
                and "Document 1 " in prompt
                and "Scratchpad" not in prompt
            ):
                return "READ 0 2072"
            return "Done"

        self.respond = reply
        rid = self.stage(b"x" * 5073, b"question")
        result = self.finish(rid)
        self.assertEqual(result["status"], "complete", result["error"])
        question = self.reader.view(rid, node=4)["nodes"][0]
        self.assertEqual(question["links"], [1, 2])
        self.assertEqual([r[0] for r in question["receipt"]["accesses"]], [1, 2])
        self.assertIn(4, self.reader.view(rid, node=2)["nodes"][0]["links"])

    def test_preflight_writer_and_stream_mutation(self):
        job = self.reader.stage(
            [("small", io.BytesIO(b"hi"))], worker=self.w, goal="a" * 1250, context=4096
        )
        result = self.finish(job["id"])
        self.assertEqual(result["calls"], 0)
        self.assertIsNone(result["answer"])
        second = io.BytesIO(b"original")

        class Mutate(io.BytesIO):
            def read(self, n):
                second.seek(0)
                second.write(b"replaced")
                return super().read(n)

        with self.assertRaisesRegex(ValueError, "changed"):
            self.reader.stage([("one", Mutate(b"hi")), ("two", second)], worker=self.w, goal="read")

    def test_deep_ordered_composition(self):
        from tests.study_fixtures import archived_functions

        archived_functions(self, "deep_reader.audit")
        from benchmarks.deep_reader import audit, logs, GOAL
        from myrmia import transfers

        a, b = list(logs(False)), list(logs(True))
        self.assertEqual([i for i in range(16) if a[i][1].getvalue() != b[i][1].getvalue()], [15])
        for variant, expected in [(False, "BACD"), (True, "BCAD")]:

            class Small(Recording):
                def count(self, text):
                    return (len(text.encode()) + 3) // 4

                def prepare(self, prompt, limit):
                    return dict(prompt=[0] * self.count(prompt), limit=limit)

                def infer(self, prompt, req):
                    payload = prompt.encode()
                    self.calls.append(payload)
                    return "Transfer: ABCD", dict(
                        template=self.template,
                        model="local",
                        backend="test",
                        prompt=digest(payload),
                        echo=digest(payload),
                        prefill=self.count(prompt),
                        request=digest(canonical(req)),
                        generated=4,
                    )

            self.reader.engine = lambda cfg: Small(cfg, self.calls, self.respond)
            run = self.reader.stage(
                logs(variant),
                worker=self.w,
                goal=GOAL,
                operation="transfers",
                context=1024,
                slots=2,
                max_calls=31,
            )
            rid = run["id"]
            result = self.finish(rid)
            self.assertEqual(result["status"], "complete", result["error"])
            outcome = audit(self.reader, rid, variant)
            self.assertEqual(outcome["checked"], expected)
            self.assertEqual(outcome["calls"], 31)
            self.assertIn("corrected", result["answer"])
            self.assertEqual(outcome["raw_writer"], "ABCD")
        with self.assertRaises(ValueError):
            transfers.compose(["AAAB"])

    def test_file_backed_streams_are_identified_before_first_read(self):
        with tempfile.TemporaryFile() as other:
            other.write(b"original")
            other.flush()

            class Mutating(io.BytesIO):
                def read(self, n):
                    other.seek(0)
                    other.write(b"replaced")
                    other.flush()
                    return super().read(n)

            with self.assertRaisesRegex(ValueError, "changed"):
                self.reader.stage(
                    [("one", Mutating(b"hi")), ("two", other)], worker=self.w, goal="read"
                )

    def test_unpublished_transfer_writer_receipt_is_private(self):
        self.respond = lambda prompt: "Transfer: ABCD"
        rid = self.stage(b"Transfer: ACBD", operation="transfers")
        with patch.object(Execution, "publish", side_effect=ValueError("interrupt")):
            result = self.finish(rid)
        self.assertEqual(result["status"], "paused")
        self.assertIsNone(result["nodes"][0]["receipt"])
        self.assertIsNone(self.reader.view(rid, node=1)["nodes"][1]["receipt"])
        self.assertEqual(self.finish(rid)["nodes"][0]["receipt"]["transfer"]["verified"], "ACBD")

    def test_resume_midway_through_barrier_does_not_overspend(self):
        self.respond = lambda p: (
            "READ 1 0" if "Read the whole passage" in p and "Scratchpad" not in p else "Done"
        )
        rid = self.stage(b"a", b"b", max_calls=4)
        original = Execution.reply

        def interrupt(ex, *args):
            if (
                ex.db.execute("SELECT COUNT(*) FROM nodes WHERE status='waiting'").fetchone()[0]
                == 1
            ):
                raise ValueError("interrupt")
            return original(ex, *args)

        with patch.object(Execution, "reply", interrupt):
            self.assertIn("interrupt", self.finish(rid)["error"])
        resumed = self.finish(rid)
        self.assertEqual((resumed["calls"], resumed["credited"]), (2, 0))
        self.assertIn("5 calls", resumed["error"])
        self.assertEqual(self.finish(rid, max_calls=5)["answer"], "Done")

    def test_short_reads_and_unflushed_buffered_inputs(self):
        class Short(io.BytesIO):
            def read(self, n):
                return super().read(min(n, 2))

        with tempfile.TemporaryFile() as f:
            f.write(b"the story")
            rid = self.reader.stage(
                [("first", f), ("second", Short(b"full text"))], worker=self.w, goal="read"
            )["id"]
            self.assertEqual(self.finish(rid)["credited"], 18)
            self.assertTrue(any(b"full text" in p for p in self.calls))

    def test_role_directions_are_replayed_during_validation(self):
        directions = dict(
            read="Extract catalog facts.",
            merge="Join every catalog fact.",
            first_write="Look up release",
        )
        self.respond = lambda p: "FIND release" if p.endswith("Look up release") else "Done"
        rid = self.stage(
            b"release: blue", b"two", b"three", b"four", directions=directions, context=2048
        )
        result = self.finish(rid)
        self.assertEqual(result["answer"], "Done", result["error"])
        self.assertEqual(sum(p.endswith(b"Extract catalog facts.") for p in self.calls), 4)
        self.assertTrue(any(p.endswith(b"Join every catalog fact.") for p in self.calls))
        self.assertIn(b"Scratchpad FIND release", self.calls[-1])
        self.assertEqual(result["covered"], 4)
        with self.assertRaises(ValueError):
            self.stage(b"a", directions={"unknown": "never"})

    def test_unused_merge_directions_need_no_space(self):
        rid = self.stage(b"a", directions={"merge": "x" * 3600})
        self.assertEqual(self.finish(rid)["calls"], 2)

    def test_find_keeps_literal_trailing_space(self):
        self.respond = lambda p: (
            "FIND FOX \r\n" if "Answer the task" in p and "Scratchpad" not in p else "Done"
        )
        result = self.finish(self.stage(b"FOXGLOVE", b"FOX is the term"))
        self.assertEqual(result["status"], "complete", result["error"])
        self.assertIn("FOX is the term", result["nodes"][0]["messages"][0])
        self.assertNotIn("FOXGLOVE", result["nodes"][0]["messages"][0])

    def test_optional_reconciliation_leaves_room_for_writer_reply(self):
        self.respond = lambda p: "FIND release" if p.endswith("request") else "Done"
        for slots in (1, 3):
            rid = self.stage(
                *[b"case %d" % i for i in range(15)],
                b"release is the term",
                directions=dict(read="extract", merge="combine", first_write="request"),
                context=2048,
                slots=slots,
            )
            result = self.finish(rid)
            self.assertEqual(result["answer"], "Done", result["error"])
            self.assertEqual(result["calls"], 32)
            self.assertFalse(result["reconcile"])

    def test_trace_includes_direct_verification_of_originals(self):
        rid = self.stage(*[b"hi"] * 8)
        result = self.finish(rid)
        self.assertTrue(result["reconcile"])
        self.assertEqual(result["overview"][-1]["links"], list(range(1, 9)))
        self.assertEqual(result["nodes"][0]["links"], list(range(1, 9)))
        self.assertIn(result["root"], self.reader.view(rid, node=1)["nodes"][0]["links"])

    def test_buffered_aliases_share_the_flushed_snapshot(self):
        path = self.path / "input.txt"
        for graph in (False, True):
            with path.open("w+b") as writer, path.open("rb") as reader:
                writer.write(b"sample")
                docs = [path, ("reader", reader), ("writer", writer)]
                if graph:
                    run = self.c.stage_task("read", docs, project="inputs")
                    self.assertEqual(
                        [b"".join(run.stream(s)) for s in run.sources()],
                        [b"read"] + [b"sample"] * 3,
                    )
                else:
                    rid = self.reader.stage(docs, worker=self.w, goal="read")["id"]
                    self.assertEqual(self.finish(rid)["credited"], 18)

    def test_buffered_wrapper_and_path_share_the_flushed_snapshot(self):
        for graph in (False, True):
            with tempfile.NamedTemporaryFile(mode="w+b") as writer:
                writer.write(b"sample")
                docs = [writer.name, ("writer", writer)]
                if graph:
                    run = self.c.stage_task("read", docs, project="inputs")
                    self.assertEqual(
                        [b"".join(run.stream(s)) for s in run.sources()],
                        [b"read"] + [b"sample"] * 2,
                    )
                else:
                    rid = self.reader.stage(docs, worker=self.w, goal="read")["id"]
                    self.assertEqual(self.finish(rid)["credited"], 12)

    def test_buffered_subclass_and_path(self):
        class Writer(io.BufferedRandom):
            pass

        path = self.path / "file.txt"
        for graph in (False, True):
            with Writer(io.FileIO(path, "w+b")) as writer:
                writer.write(b"held")
                docs = [path, ("writer", writer)]
                if graph:
                    run = self.c.stage_task("read", docs, project="input")
                    self.assertEqual(
                        [b"".join(run.stream(s)) for s in run.sources()],
                        [b"read", b"held", b"held"],
                    )
                else:
                    rid = self.reader.stage(docs, worker=self.w, goal="read")["id"]
                    self.assertEqual(self.finish(rid)["credited"], 8)

    def test_delegated_writer_and_path(self):
        class Writer(io.BufferedIOBase):
            def __init__(self, handle):
                self.handle = handle

            def flush(self):
                if not self.handle.closed:
                    self.handle.flush()

            def writable(self):
                return True

            def seek(self, *args):
                return self.handle.seek(*args)

            def tell(self):
                return self.handle.tell()

            def read(self, n):
                return self.handle.read(n)

        class WithDescriptor(Writer):
            def fileno(self):
                return self.handle.fileno()

        path = self.path / "file.txt"

        class NoWritable(Writer):
            writable = io.IOBase.writable

        class Plain:
            def __init__(self, handle):
                self.read, self.write = handle.read, handle.write
                self.seek, self.tell, self.flush = handle.seek, handle.tell, handle.flush

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                pass

        for factory in (Writer, WithDescriptor, Plain, NoWritable):
            for graph in (False, True):
                with path.open("w+b") as f, factory(f) as writer:
                    f.write(b"held")
                    docs = [path, ("writer", writer)]
                    if graph:
                        run = self.c.stage_task("read", docs, project="input")
                        self.assertEqual(
                            [b"".join(run.stream(s)) for s in run.sources()],
                            [b"read", b"held", b"held"],
                        )
                    else:
                        rid = self.reader.stage(docs, worker=self.w, goal="read")["id"]
                        self.assertEqual(self.finish(rid)["credited"], 8)

    def test_memory_and_buffered_aliases(self):
        for graph in (False, True):
            with io.BytesIO() as base, io.BufferedRandom(base) as writer:
                writer.write(b"held")
                docs = [("base", base), ("writer", writer)]
                if graph:
                    run = self.c.stage_task("read", docs, project="input")
                    self.assertEqual(
                        [b"".join(run.stream(s)) for s in run.sources()],
                        [b"read", b"held", b"held"],
                    )
                else:
                    rid = self.reader.stage(docs, worker=self.w, goal="read")["id"]
                    self.assertEqual(self.finish(rid)["credited"], 8)

    def test_outer_provider_flushes_its_own_buffer(self):
        class Wrapper:
            def __init__(self, raw):
                self.file = raw
                self.buffer = io.BufferedRandom(raw)

            def __getattr__(self, name):
                return getattr(self.buffer, name)

        path = self.path / "file.txt"
        for graph in (False, True):
            writer = Wrapper(io.FileIO(path, "w+b"))
            with writer.buffer:
                writer.write(b"held")
                docs = [path, ("writer", writer)]
                if graph:
                    run = self.c.stage_task("read", docs, project="input")
                    self.assertEqual(
                        [b"".join(run.stream(s)) for s in run.sources()],
                        [b"read", b"held", b"held"],
                    )
                else:
                    rid = self.reader.stage(docs, worker=self.w, goal="read")["id"]
                    self.assertEqual(self.finish(rid)["credited"], 8)
