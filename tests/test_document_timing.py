"""Offline mixed-size scheduling, dependency stops and intake clocks."""

from contextlib import contextmanager, nullcontext
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from myrmia import Client, Job, resources, submission
from tests.test_models import reply


class DocumentTiming(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "project"
        self.folder.mkdir()
        self.client = Client(Path(tmp.name) / "state")
        self.addCleanup(self.client.close)
        self.worker = self.client.add_worker("mock", endpoint="http://127.0.0.1:18609/v1")
        for replacement in (
            patch(
                "myrmia.documents._get_json",
                return_value=dict(
                    model_alias="mock", default_generation_settings=dict(n_ctx=32768)
                ),
            ),
            patch.object(self.client._store, "transport_slot", return_value=nullcontext()),
            patch("myrmia.workers.openai_compat._post_json"),
        ):
            self.post = replacement.start()
            self.addCleanup(replacement.stop)
        self.goal = "Collect the dates mentioned in the sources."
        self.files = {f"{i}.txt": f"Short date 00{i}." for i in range(3)}
        self.files["book.txt"] = "The region was formed in 1912. " * 1200

    def test_sizes_survive_intake_and_actual_sends(self):
        self.post.side_effect = lambda url, payload, **kwargs: reply(
            'PASS "summary"' if "acceptance checker" in str(payload) else "summary"
        )
        run = self.client.submit_prompt(
            self.goal, files=self.files, worker=self.worker, deadline=600, max_calls=12
        ).wait(6)
        self.assertEqual(run.status, "completed")
        events = run.submission_trace()["events"]
        self.assertFalse(any(e["kind"] == "planning_call" for e in events))
        windows = [e["data"] for e in events if e["kind"] == "allowance"]
        classes = [e["data"].get("service_class") for e in events if e["kind"] == "service"]
        self.assertEqual(len(set(classes[:3])), 1)
        self.assertNotEqual(classes[0], classes[3])
        self.assertGreater(windows[3]["seconds"], windows[0]["seconds"])
        merge = next(i for i, role in enumerate(classes) if role and role.startswith("read:merge:"))
        self.assertEqual(windows[merge]["floors"][0], 0)
        self.assertGreater(windows[merge]["seconds"], 1)
        self.assertEqual(len(windows), self.post.call_count)
        # Repeating the same tree reuses only matched service times.
        second = self.client.submit_prompt(
            self.goal, files=self.files, worker=self.worker, deadline=600, max_calls=12
        ).wait(6)
        events = second.submission_trace()["events"]
        allocations = [e["data"] for e in events if e["kind"] == "allocation"]
        self.assertTrue(allocations)
        for decision in allocations:
            self.assertGreater(decision["options"][0]["known_seconds"], 0)
        first = next(e["data"] for e in events if e["kind"] == "allowance")
        self.assertGreater(first["floors"][0], 0)
        self.assertIn(0, first["floors"])

    def test_partial_failure_keeps_completed_work_and_stops_unsent_reads(self):
        self.post.side_effect = [reply("summary")] * 3 + [TimeoutError("passage stopped")]
        run = self.client.submit_prompt(
            self.goal, files=self.files, worker=self.worker, deadline=600, max_calls=12
        ).wait(6)
        self.assertEqual(run.status, "failed")
        self.assertEqual(self.post.call_count, 4)
        trace = run.submission_trace()
        self.assertEqual(trace["run"]["calls_made"], 4)
        self.assertEqual(sum(t["status"] == "done" for t in trace["tasks"]), 3)
        self.assertIn("passage stopped", trace["run"]["error"])
        self.assertIn("Required document work stopped", trace["run"]["error"])

    def test_paged_inputs_include_the_digest_only_on_revisit(self):
        spans = [dict(start=30, end=120), dict(start=1000, end=1200)]
        meta = dict(spans=spans, limit=500)
        initial, size = resources.document_service(dict(meta, stage="Extract"))
        later, revised_size = resources.document_service(dict(meta, stage="Revisit"))
        self.assertEqual((size, revised_size), (290, 790))
        self.assertNotEqual(initial, later)

    def test_waiting_lane_stops_before_transport(self):
        first = threading.Lock()
        blocked = threading.Event()
        self.post.side_effect = TimeoutError("passage timeout")
        with Client(self.folder.parent / "parallel", service_slots=2) as client:
            worker = client.add_worker("mock", endpoint="http://127.0.0.1:18609/v1")
            block = client._controller._block

            def record_failure(task, run, reason):
                block(task, run, reason)
                blocked.set()

            @contextmanager
            def wait_on_lane(*args):
                if first.acquire(blocking=False):
                    if not blocked.wait(3):
                        raise TimeoutError("Missing sibling failure")
                yield

            with (
                patch.object(client._controller, "_block", side_effect=record_failure),
                patch.object(client._store, "transport_slot", side_effect=wait_on_lane),
            ):
                run = client.submit_prompt(
                    self.goal, files=self.files, worker=worker, plan=False, max_calls=12
                ).wait(6)
            self.assertEqual(run.status, "failed")
            self.assertTrue(first.locked())
            self.assertIn("passage timeout", run.snapshot()["run"]["error"])
            self.assertEqual(self.post.call_count, 1)
            self.assertEqual(run.snapshot()["run"]["calls_made"], 1)

    def test_pdf_extraction_respects_intake_clock(self):
        raw = b"%PDF-original"
        (self.folder / "book.pdf").write_bytes(raw)
        with patch("myrmia.source_views.pdf_text", return_value="date 1912") as convert:
            self.client.preview(
                Job(self.goal, self.worker, "check", project=self.folder, deadline=2)
            )
        self.assertGreater(convert.call_args.args[1], 0)
        self.assertLessEqual(convert.call_args.args[1], 2)
        with submission.intake(self.client._store, "fixture", self.goal, has_project=True) as s:
            s.capture([("book.pdf", raw)])
            s.started -= 5
            with patch("myrmia.source_views.pdf_text") as convert:
                with self.assertRaisesRegex(ValueError, "deadline expired"):
                    s.limits(8, 1)
                convert.assert_not_called()
            self.assertEqual(self.client.original(s.id, "book.pdf"), raw)
        self.post.assert_not_called()

    def test_pdf_extraction_respects_inherited_draft_clock(self):
        (self.folder / "book.pdf").write_bytes(b"%PDF-source")
        self.post.return_value = reply(
            '{"title":"Dates","instructions":"Read book.pdf","check":"Cite dates","subtasks":[]}'
        )
        with patch("myrmia.source_views.pdf_text", return_value="date 1912") as convert:
            fields = self.client.draft(self.goal, self.worker, project=self.folder, deadline=3)
            self.client.preview(
                Job(
                    self.goal,
                    self.worker,
                    fields["check"],
                    project=self.folder,
                    deadline=60,
                    draft_id=fields["draft_id"],
                )
            )
        self.assertEqual(convert.call_count, 2)
        first, second = (call.args[1] for call in convert.call_args_list)
        self.assertLessEqual(first, 3)
        self.assertLess(second, first)

    def test_only_queue_acquisition_uses_initial_share(self):
        from contextlib import contextmanager
        import time

        @contextmanager
        def delayed(*args):
            time.sleep(0.12)
            yield

        self.post.side_effect = TimeoutError("passage stopped")
        with patch.object(self.client._store, "transport_slot", side_effect=delayed):
            run = self.client.submit_prompt(
                self.goal, files=self.files, worker=self.worker, deadline=35, max_calls=12
            ).wait(6)
        events = run.submission_trace()["events"]
        window = next(e["data"]["seconds"] for e in events if e["kind"] == "allowance")
        send = next(e["data"] for e in events if e["kind"] == "send")
        self.assertGreater(send["queue_s"], 0.1)
        self.assertAlmostEqual(send["timeout_s"], window, delta=0.05)

    def test_exact_brief_through_writer_and_check(self):
        goal = self.goal + "  \r\n"
        self.post.side_effect = lambda url, payload, **kwargs: reply(
            'PASS "summary"' if "acceptance checker" in str(payload) else "summary"
        )
        run = self.client.submit_prompt(
            goal, files=self.files, worker=self.worker, deadline=600, max_calls=12
        ).wait(6)
        self.assertEqual(run.status, "completed")
        for call in self.post.call_args_list:
            text = call.args[1]["messages"][-1]["content"]
            self.assertIn(goal, text, text[:130])

    def test_last_reader_offer_is_not_shared(self):
        import threading

        barrier = threading.Barrier(2)
        pair = []

        def receive(url, payload, *args, **kwargs):
            if len(pair) < 2:
                pair.append(payload["messages"][-1]["content"])
                barrier.wait(4)
            return reply('PASS "summary"' if "acceptance checker" in str(payload) else "summary")

        self.post.side_effect = receive
        with Client(self.folder.parent / "offers", service_slots=2) as client:
            worker = client.add_worker("mock", endpoint="http://127.0.0.1:18609/v1")
            with patch.object(client._store, "transport_slot", return_value=nullcontext()):
                run = client.submit_prompt(
                    self.goal, files=self.files, worker=worker, plan=False, max_calls=12
                ).wait(8)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(sum("Reply only MYRMIA" in text for text in pair), 1)
        self.assertEqual(sum("No spare calls" in text for text in pair), 1)

    def test_sibling_stops_at_final_post_gate(self):
        import threading
        from myrmia.admission import before_post

        waiting = threading.Event()
        failed = threading.Event()
        sent = []

        def transport(url, payload, headers=None, timeout=120):
            if not waiting.is_set():
                waiting.set()
                if not failed.wait(3):
                    raise RuntimeError("Sibling did not fail")
                before_post(timeout)
                sent.append("late")
                return reply("answer")
            before_post(timeout)
            sent.append("failure")
            raise TimeoutError("first failure")

        self.post.side_effect = transport
        with Client(self.folder.parent / "prepost", service_slots=2) as client:
            worker = client.add_worker("mock", endpoint="http://127.0.0.1:18609/v1")
            block = client._controller._block

            def record_failure(*args):
                block(*args)
                failed.set()

            with (
                patch.object(client._store, "transport_slot", return_value=nullcontext()),
                patch.object(client._controller, "_block", side_effect=record_failure),
            ):
                run = client.submit_prompt(
                    self.goal, files=self.files, worker=worker, plan=False, max_calls=12
                ).wait(7)
            self.assertEqual(run.status, "failed")
            self.assertEqual(sent, ["failure"])
            self.assertEqual(run.snapshot()["run"]["calls_made"], 1)
            self.assertEqual(len(client.usage(run.id)["calls"]), 1)

    def test_failure_during_final_clock_check(self):
        import time
        from myrmia.admission import before_post, transmit, NotSent

        events = []

        def remaining():
            if events and events[-1] == "serialize":
                events.append("failed")
            return 10

        def send(timeout):
            events.append("serialize")
            before_post(timeout)
            events.append("sent")

        with self.assertRaises(NotSent):
            transmit(
                send,
                time.monotonic() + 3,
                remaining,
                lambda: False,
                lambda: events.append("cancelled"),
                blocked=lambda: "failed" in events,
            )
        self.assertEqual(events, ["serialize", "failed", "cancelled"])

    def test_final_gate_does_not_extend_the_deadline(self):
        import time
        import threading
        from myrmia.admission import transmit, before_post, NotSent

        serializing = threading.Event()
        finished = threading.Event()
        sent = []

        def blocked():
            if serializing.is_set():
                time.sleep(0.18)
            return False

        def operation(timeout):
            serializing.set()
            try:
                before_post(timeout)
                sent.append(True)
            finally:
                finished.set()

        with self.assertRaises((TimeoutError, NotSent)):
            transmit(
                operation,
                time.monotonic() + 0.1,
                lambda: 1,
                lambda: False,
                lambda: None,
                blocked=blocked,
            )
        self.assertTrue(finished.wait(2))
        self.assertFalse(sent)

    def test_waiting_for_admission_cannot_reset_share(self):
        from contextlib import contextmanager
        import time
        from myrmia.workers import WorkerRequest, OpenAICompatWorker

        @contextmanager
        def slow():
            time.sleep(0.12)
            yield

        worker = OpenAICompatWorker("local", model="mock")
        request = WorkerRequest(
            "Return one",
            timeout_s=1,
            meta=dict(admission=slow, remaining=lambda: 2, allowance=lambda: 0.06),
        )
        self.assertFalse(worker.run(request).ok)
        self.post.assert_not_called()
