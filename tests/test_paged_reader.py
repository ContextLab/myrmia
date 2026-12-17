"""End-to-end coverage of the paged reader through the public job interface."""

import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from myrmia.freight import WORKER, freight, read as read_rules
from myrmia import Client, DocumentOptions, Job, WorkerRequest, pages
from myrmia.paged import Budget
from myrmia.workers.openai_compat import OpenAICompatWorker
from tests.test_models import reply


class PagedReaderTests(unittest.TestCase):
    def test_trace_accepts_unassigned_paged_task(self):
        from myrmia.board import source_locator

        span = dict(file=1, start=10, end=25)
        locate = source_locator(
            [
                dict(id="unfinished", paged=json.dumps(dict(spans=None))),
                dict(id="assigned", paged=json.dumps(dict(spans=[span]))),
            ]
        )
        self.assertEqual(list(locate(span)), ["assigned"])

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.client = Client(folder.name, max_workers=1)
        self.addCleanup(self.client.close)
        self.options = DocumentOptions(context=4096, evidence_fraction=0.6, summary_bytes=400)

    def job(self, files, responder=lambda req: "OK", options=None, expected="OK"):
        worker = self.client.scripted("reader", responder)
        return Job(
            "Read the rules",
            worker,
            expected,
            filename="result.txt",
            files=files,
            documents=options or self.options,
            max_calls=120,
        )

    def test_packing_scales_and_direct_job_is_searchable(self):
        files = freight()
        narrow = self.job(files)
        wide = self.job(files, options=DocumentOptions(context=50000, evidence_fraction=0.6))
        self.assertGreater(self.client.preview(narrow)["sections"], 1)
        self.assertEqual(self.client.preview(wide)["sections"], 0)
        run = self.client.submit(wide).wait(5)
        self.assertEqual(run.status, "completed")
        self.assertEqual(len(run.trace()["rows"]), 8)
        self.assertEqual(run.scan("Glossary")["rows"][0]["file"], "part-8.txt")
        self.assertEqual(run.snapshot()["run"]["calls_made"], 1)
        task = next(
            t for t in self.client._store.project_snapshot()["tasks"] if t["run_id"] == run.id
        )
        spans = json.loads(task["paged"])["spans"]
        self.assertEqual([s["file"] for s in spans], list(files))
        self.assertFalse(any("text" in s for s in spans))

    def test_glossary_flip_and_reference_traversal(self):
        self.client._controller.scripted_responders[WORKER] = read_rules
        for category, depot in (("A", "East"), ("B", "West")):
            run = self.client.freight(category).wait(8)
            self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
            self.assertTrue(run.artifacts()[0].read_text().startswith(depot + " can ship"))
            self.assertTrue(run.scan("Open question:", kind="summary")["rows"])
            self.assertEqual(run.lookup("glossary. chilled")[0]["file"], "part-8.txt")
            self.assertEqual(run.passage_index().search("Glossary. Chilled")[0].file, "part-8.txt")
            refs = [
                s["reference"]
                for s, _ in pages.follow(self.client._store, run.id, [], "Part 1", 20)
            ]
            self.assertEqual(
                set(refs), {"part 1", "part 3", "part 4", "part 5", "part 6", "part 8"}
            )
            self.assertEqual(refs.count("part 8"), 1)
            used = [r for r in run.trace(limit=200)["rows"] if r["detail"].get("reference")]
            self.assertIn("part 8", [r["detail"]["reference"] for r in used])
            self.assertTrue(any(e["type"] == "open_question" for e in run.events()))

    def test_reference_cycles_and_duplicate_headings(self):
        run = self.client.submit(
            self.job(
                {
                    "a": "Part 3. See part 6.",
                    "b": "Part 6. See part 3.",
                    "c": "Part 3. Second definition.",
                }
            )
        )
        refs = list(pages.follow(self.client._store, run.id, [], "Part 6", 30))
        self.assertEqual({s["file"] for s, _ in refs}, {"a", "b", "c"})
        self.assertEqual(len(refs), 3)

    def test_source_scans_are_complete_bounded_and_scoped(self):
        text = " " * 4094 + "🍏aaa" + "\r\n" * 5100 + "a" * 4100 + "done"
        files = {"first": text, "second": "end"}
        run = self.client.submit(self.job(files))
        raw = text.encode()
        stop = run.scan("done", max_pages=1)
        self.assertEqual(stop["rows"], [])
        self.assertFalse(stop["complete"])
        self.assertTrue(stop["cursor"])
        with self.assertRaises(ValueError):
            run.scan("new query", cursor=stop["cursor"])
        other = self.client.submit(self.job({"other": "blank"}))
        with self.assertRaises(ValueError):
            other.scan("done", cursor=stop["cursor"])
        result = run.scan(" 🍏a", max_pages=1)
        self.assertEqual(result["rows"][0]["start"], 4093)
        self.assertEqual(result["rows"][0]["end"], 4099)
        self.assertEqual(run.scan("doneend")["rows"], [])
        hits = run.scan("aa", limit=1)
        self.assertEqual(hits["rows"][0]["start"], 4098)
        self.assertEqual(run.scan("aa", limit=1, cursor=hits["cursor"])["rows"][0]["start"], 4099)
        data = []
        cursor = None
        while True:
            page = run.scan(max_pages=1, cursor=cursor)
            self.assertLessEqual(page["pages"], 1)
            data.extend(r["text"].encode() for r in page["rows"])
            if page["complete"]:
                break
            cursor = page["cursor"]
        self.assertEqual(b"".join(data), raw + b"end")

    def test_reinterpretation_and_historical_links(self):
        captured = []

        def read(req):
            captured.append(req)
            if not req.meta["section"]:
                self.assertIn("West receives chilled goods", req.prompt)
                self.assertTrue(req.scan("no such exception")["complete"])
                self.assertTrue(req.scan("Glossary", kind="summary")["rows"])
                return "West"
            if "Reread the original" in req.prompt and "Part 1." in req.prompt:
                self.assertIn("Glossary B", req.prompt)
                return "West receives chilled goods"
            return (
                "Glossary B"
                if "class B. Use this" in req.prompt or "Glossary B" in req.prompt
                else ""
            ) + (
                " West receives chilled goods"
                if "West receives chilled goods" in req.prompt
                else " read rules"
            )

        run = self.client.submit(self.job(freight(), read, expected="West")).wait(10)
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        with self.assertRaises(ValueError):
            captured[-1].scan("Part")
        root = run.snapshot()["run"]["root_task_id"]
        records = run.trace(consumer=root)["rows"]
        self.assertTrue(any(r["kind"] == "search" and not r["detail"]["hits"] for r in records))
        read = next(r for r in records if r["version"])
        self.assertIn(read, run.trace(producer=read["producer"])["rows"])
        self.assertEqual(run.artifacts()[0].read_text(), "West")
        cursor = run.scan(kind="summary", limit=1)["cursor"]
        self.client._controller.continue_run(run.id, read["producer"], "Recheck", 100, 120)
        with self.assertRaisesRegex(ValueError, "stale"):
            run.scan(kind="summary", limit=1, cursor=cursor)
        self.assertEqual(run.trace(consumer=root)["rows"], records)

    def test_first_publication_invalidates_negative_search(self):
        run = self.client.submit(self.job(freight()))
        store = self.client._store
        task = next(t for t in store.list_tasks(run_id=run.id) if t["document"])
        with store.atomic():
            pages.link(store._conn, task, "test", "search", dict(hits=0), revision=0)
            self.assertTrue(pages.current(store._conn, "test"))
            pages.publish(store._conn, task, "another", "A newly accepted exception")
            self.assertFalse(pages.current(store._conn, "test"))

    def test_exact_parser_streams_across_real_storage_pages(self):
        from myrmia import evaluate_expression

        def read(req):
            if req.meta["section"]:
                return "Use the original expression."

            def pieces():
                cursor = None
                while True:
                    page = req.scan(cursor=cursor, max_pages=1)
                    for row in page["rows"]:
                        yield row["text"]
                    cursor = page["cursor"]
                    if cursor is None:
                        break

            return str(evaluate_expression(text.encode() for text in pieces()))

        expression = "(" * 8191 + "12*(7-4)+2" + ")" * 8191
        job = self.job({"expr.txt": expression}, read, expected="38")
        run = self.client.submit(job).wait(10)
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        scans = [e["detail"] for e in run.events() if e["type"] == "document_scan"]
        self.assertEqual([r["complete"] for r in scans], [False] * 4 + [True])

    def test_prompt_budget_and_reviewed_answer(self):
        for value in (0, 1.01, True, float("nan")):
            with self.assertRaises(ValueError):
                DocumentOptions(evidence_fraction=value)
        with self.assertRaisesRegex(ValueError, "active context"):
            self.client.preview(
                self.job({"a": "word"}, options=DocumentOptions(evidence_fraction=0.6))
            )

        def respond(req):
            if "acceptance checker" in req.prompt:
                self.assertIn("Refrigerated goods are exempt.", req.prompt)
                return "PASS exemption is present."
            return "Exempt"

        worker = self.client.scripted("review-reader", respond)
        job = Job(
            "Is a permit required?",
            worker,
            "Check the exemption.",
            documents=self.options,
            files={"rules.txt": "Refrigerated goods are exempt."},
        )
        run = self.client.submit(job).wait(8)
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        self.assertEqual(run.artifacts()[0].read_text(), "Exempt")

    def test_recount_after_lookup_and_worker_change(self):
        row = dict(id="w", model="small", endpoint="http://127.0.0.1:18194/v1")
        cfg = dict(
            worker="w",
            model="small",
            endpoint=row["endpoint"],
            context=50000,
            fraction=0.6,
            tokenizer="llama.cpp",
        )
        with self.assertRaisesRegex(ValueError, "worker changed"):
            Budget(dict(row, id="other"), cfg)
        calls = []

        def post(url, payload, **kwargs):
            if url.endswith("apply-template"):
                return {"prompt": payload["messages"][0]["content"]}
            if url.endswith("/tokenize"):
                return {"tokens": list(payload["content"])}
            calls.append(json.dumps(payload))
            return reply('LOOKUP {"query":"term"}')

        def props(*args, **kwargs):
            return dict(
                model_alias="small",
                default_generation_settings=dict(n_ctx=4000 if calls else 50000),
            )

        with (
            patch("myrmia.paged._get_json", props),
            patch("myrmia.paged._post_json", post),
            patch("myrmia.workers.openai_compat._post_json", post),
        ):
            budget = Budget(row, cfg)
            req = WorkerRequest(
                "x" * 3200,
                max_output_tokens=512,
                lookup=lambda: None,
                scan=lambda *a, **kw: dict(
                    rows=[dict(file="a", start=0, text="x" * 500)], cursor=None
                ),
                meta=dict(
                    budget=budget,
                    document_window=50000,
                    lookups=1,
                    allow_scan=True,
                    evidence_tokens=2000,
                ),
            )
            result = OpenAICompatWorker("w", endpoint=row["endpoint"], model="small").run(req)
            self.assertFalse(result.ok)
            self.assertIn("active context", result.error)
            self.assertEqual(len(calls), 1)
