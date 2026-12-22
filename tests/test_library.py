"""Offline checks for the document tree, cross-branch reads and paid lookup turns."""

import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from myrmia import Client, DocumentOptions, Job, WorkerRequest
from myrmia.workers.openai_compat import lookup_message
from tests.test_models import reply


def book_job(worker, **options):
    # Each chapter fits on its own, but the book needs a merge.
    text = "Chapter I\n" + "Alpha " * 270 + "\nChapter II\n" + "Beta " * 320
    return Job(
        "Summarize",
        worker,
        "Concise",
        files={"book.txt": text},
        documents=DocumentOptions(context=4096),
        **options,
    )


class DocumentLibrary(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.client = Client(folder.name, max_workers=1)
        self.addCleanup(self.client.close)
        self.worker = self.client.scripted("reader", lambda req: "Short.")

    def test_chapter_file_and_collection_order_and_utf8_ranges(self):
        files = {
            "book.txt": (
                "# Chapter I\r\n~~~\r\nChapter 99\r\n~~~\r\n"
                + "🚲章\r\n" * 400
                + "# Chapter II\r\n"
                + "Résumé. " * 300
            ),
            "appendix.txt": "Short appendix.",
        }
        run = self.client.submit(replace(book_job(self.worker), files=files, max_calls=None))
        (collection,) = run.lookup(kind="outline", scope="collection")
        books = run.lookup(kind="outline", scope="file")
        self.assertEqual(collection["children"], [b["node"] for b in books])
        chapters = run.lookup(kind="outline", scope="chapter")
        self.assertEqual(len(chapters), 2)
        self.assertEqual(books[0]["children"], [ch["node"] for ch in chapters])
        self.assertEqual(run.lookup(kind="outline", scope="chapter", skip=1), chapters[1:])
        self.assertEqual(run.lookup(kind="summary"), [])
        # Pages must advance by whole UTF-8 characters and preserve original CRLF bytes.
        for leaf in run.lookup(kind="outline", scope="section", limit=12):
            offset = 0
            while offset is not None:
                (page,) = run.lookup(node=leaf["node"], offset=offset)
                start, end = page["bytes"]
                self.assertEqual(page["text"].encode(), files[page["file"]].encode()[start:end])
                self.assertLessEqual(end - start, 1024)
                self.assertGreater(end, start)
                self.assertIn(page["next"], (None, offset + end - start))
                offset = page["next"]

    def test_casefold_expansion_does_not_shift_the_match(self):
        job = replace(book_job(self.worker), files={"book.txt": "ß" * 500 + "Needle!" + "α" * 1700})
        (row,) = self.client.submit(job).lookup("needle!")
        self.assertIn("Needle!", row["text"])

    def test_small_input_has_no_document_tree(self):
        job = replace(book_job(self.worker), files={"note.txt": "Direct text."})
        run = self.client.submit(job)
        for kind in ("source", "summary", "outline"):
            self.assertEqual(run.lookup(kind=kind), [])

    def test_table_of_contents_does_not_schedule_a_worker_per_line(self):
        for line in ("Chapter I\n", "Chapter I\nX\n"):
            with self.subTest(line=line):
                job = replace(book_job(self.worker), files={"index.txt": line * 800})
                self.assertLess(self.client.preview(job)["sections"], 10)

    def test_source_is_bound_to_the_run_and_saved_input(self):
        job = book_job(self.worker)
        first = self.client.submit(job)
        second = self.client.submit(replace(job, files={"book.txt": "Private " * 500}))
        self.assertFalse(first.lookup("Private"))
        row = second.lookup("Private")[0]
        self.assertNotIn("Private", first.lookup(node=row["node"])[0]["text"])
        for args in [
            dict(node=second.id + ":" + row["node"]),
            dict(node="../book.txt"),
            dict(offset=-1),
            dict(limit=13),
            dict(skip=True),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                first.lookup(**args)
        root = first.snapshot()["run"]["root_task_id"]
        original = next(
            e["detail"]["files"][0]
            for e in first.events()
            if e["type"] == "inputs" and e["task_id"] == root
        )
        first.file(original).write_text("Changed")
        with self.assertRaisesRegex(ValueError, "changed"):
            first.lookup()

    def test_inflight_summary_read_is_revised_before_publication(self):
        reads = []
        merges = []

        def respond(req):
            if "acceptance checker" in req.prompt:
                return "PASS"
            if "Alpha " in req.prompt:
                # Scratch files must never replace a checked summary for the parent.
                Path(req.workspace, "a.tmp").write_text("Scratch")
                return "Corrected" if "revise" in req.prompt else "Original"
            if "Beta " in req.prompt:
                (row,) = req.lookup(kind="summary", node=producer)
                reads.append((row["text"], req.lookup))
                if len(reads) == 1:
                    # Revise the producer after the read but before this worker returns.
                    run.guide("revise", task=run.id + ":" + producer)
                return "Borrowed " + row["text"]
            if "<source>" in req.prompt:
                merges.append(req.prompt)
            return "Short."

        worker = self.client.scripted("observer", respond)
        # A single slot ensures that the first chapter finishes before its sibling.
        run = self.client.submit(book_job(worker, max_calls=20))
        first, second = run.lookup(kind="outline", scope="chapter")
        producer = first["node"]
        consumer = run.id + ":" + second["node"]
        run.wait(5)
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        self.assertEqual([text for text, _ in reads], ["Original", "Corrected"])
        with self.assertRaisesRegex(ValueError, "closed"):
            reads[0][1]()
        self.assertEqual(len(merges), 1)
        self.assertIn("Corrected\n\nBorrowed Corrected", merges[0])
        publications = [
            e
            for e in run.events()
            if e["type"] == "artifact_published" and e["task_id"] == consumer
        ]
        self.assertEqual(len(publications), 1)
        run.resume("revise again", task=run.id + ":" + producer).wait(5)
        self.assertEqual(run.status, "completed")
        self.assertEqual(len(reads), 3)


class ModelLookup(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.client = Client(folder.name, max_workers=2, service_slots=2)
        self.addCleanup(self.client.close)
        self.job = book_job(self.client.add_worker("local", endpoint="http://127.0.0.1:8111/v1"))

    def test_model_cannot_select_a_run_path_or_override_retrieval_bounds(self):
        lookup = Mock()
        request = WorkerRequest(prompt="Summarize", lookup=lookup)
        for args in ('{"rid":"another"}', '{"path":"book.txt"}', '{"size":9000}', '{"limit":99}'):
            with self.subTest(args=args), self.assertRaises(ValueError):
                lookup_message(request, "LOOKUP " + args, 1024)
        lookup.assert_not_called()

    def test_parallel_workers_only_spend_spare_calls(self):
        minimum = self.client.preview(self.job)["minimum"]
        for spare in (0, 1, 2):
            with self.subTest(spare=spare):
                # Hold both first responses until both workers have seen their offers.
                leaves = threading.Barrier(2, timeout=5)

                def answer(url, payload, **kwargs):
                    prompt = payload["messages"][-1]["content"]
                    if "acceptance checker" in prompt:
                        return reply("PASS")
                    if "Summarize this passage" in prompt and "Retrieved evidence" not in prompt:
                        leaves.wait()
                        if "LOOKUP {" in prompt:
                            return reply('LOOKUP {"query":"Beta"}')
                    return reply("Brief.")

                with patch("myrmia.workers.openai_compat._post_json", side_effect=answer) as post:
                    run = self.client.submit(replace(self.job, max_calls=minimum + spare)).wait(8)
                self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
                self.assertEqual(post.call_count, minimum + spare)
                self.assertEqual(run.snapshot()["run"]["calls_made"], post.call_count)

    def test_narrow_followup_contains_the_matching_source(self):
        text = (
            "Chapter I\n"
            + "Alpha " * 180
            + "FindThis answer42 "
            + "Z" * 740
            + "\nChapter II\n"
            + "Beta " * 216
            + "FindThis answer42 "
            + "A" * 740
        )
        job = replace(self.job, files={"book.txt": text}, max_calls=7)
        retrieved = []
        store = self.client._store
        observed = {}

        def remaining(event):
            tid = event["task_id"]
            if event["type"] == "charge" and ":doc-" in tid:
                observed[tid] = tid + "/produce" in store.unfinished(event["run_id"])

        store.subscribe(remaining)
        self.addCleanup(store.unsubscribe, remaining)

        def answer(url, payload, **kwargs):
            prompt = payload["messages"][-1]["content"]
            if "acceptance checker" in prompt:
                return reply("PASS")
            if "Retrieved evidence" in prompt:
                retrieved.append(prompt.split("Retrieved evidence")[-1])
            elif "Summarize this passage" in prompt and "LOOKUP {" in prompt:
                return reply('LOOKUP {"query":"FindThis"}')
            return reply("Brief.")

        with patch("myrmia.workers.openai_compat._post_json", side_effect=answer):
            run = self.client.submit(job).wait(5)
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        documents = {t["id"] for t in store.list_tasks(run_id=run.id) if ":doc-" in t["id"]}
        self.assertEqual(len(documents), 3)
        self.assertEqual(observed, dict.fromkeys(documents, False))
        self.assertEqual(run.snapshot()["run"]["calls_made"], 7)
        self.assertEqual(len(retrieved), 2)
        for excerpt in retrieved:
            self.assertIn("FindThis answer42", excerpt)

    def test_literal_lookup_prose_is_a_valid_final_result(self):
        job = replace(self.job, check="LOOKUP ORDER", filename="result.txt", max_calls=4)
        with patch("myrmia.workers.openai_compat._post_json", return_value=reply("LOOKUP ORDER")):
            run = self.client.submit(job).wait(5)
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        self.assertEqual(run.artifacts()[0].read_text(), "LOOKUP ORDER")
