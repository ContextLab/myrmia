"""Overlapping document coverage, hierarchical dependencies and preservation of evidence."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from myrmia import documents
from myrmia.board import submit
from tests.helpers import Scenario
from tests.test_models import reply


class DocumentTests(unittest.TestCase):
    def test_unicode_overlap_and_complete_coverage(self):
        source = ("行 😀 paragraph\n\n" * 500) + "終"
        sections = list(documents.sections(source, 1200))
        self.assertEqual(sections[0][0], 0)
        self.assertEqual(sections[-1][1], len(source.encode()))
        for i, (start, end, piece) in enumerate(sections):
            self.assertEqual(source.encode()[start:end].decode(), piece)
            self.assertLessEqual(end - start, 1200)
            if i:
                self.assertTrue(sections[i - 1][0] < start < sections[i - 1][1])

    def test_multilevel_tree_and_manual_subtask_share_digest(self):
        def answer(url, payload, **kwargs):
            prompt = payload["messages"][-1]["content"]
            if "<source>" in prompt:
                self.assertLess(len(prompt.encode()) + payload["max_tokens"], 4096)
                self.assertNotIn("tools", payload)
                return reply("section digest")
            if "acceptance checker" in prompt:
                return reply(
                    'PASS "chart result"'
                    if "chart result" in prompt.split("OUTPUT:")[-1]
                    else 'PASS "final"'
                )
            self.assertIn("section digest", prompt)
            self.assertNotIn("SECRET-FULL-INPUT" * 10, prompt)
            if "Make a chart" in prompt:
                return reply("chart result")
            self.assertIn("chart result", prompt)
            return reply("final")

        with (
            Scenario() as sc,
            patch("myrmia.documents.context", return_value=4096),
            patch("myrmia.workers.openai_compat._post_json", side_effect=answer),
        ):
            worker = sc.store.upsert_worker(
                "w",
                "openai",
                "Text",
                endpoint="http://127.0.0.1:1234/v1",
                model="reader",
                est_cost_per_call=0,
            )
            content = "SECRET-FULL-INPUT" * 1200
            args = dict(
                worker=worker,
                goal="Compile material",
                check="final",
                mode="exact",
                filename="summary.txt",
                files=[dict(name="source.txt", content=content)],
                subtasks=[dict(goal="Make a chart", check="chart")],
            )
            with self.assertRaisesRegex(ValueError, "at least"):
                submit(sc.controller, args)
            self.assertEqual(sc.store.list_runs(), [])
            rid = submit(sc.controller, dict(args, max_calls=80))["run_id"]
            run = sc.controller.run_until_complete(rid, timeout=10, poll_interval=0.01)
            self.assertEqual(run["status"], "completed", run["error"])
            tasks = sc.store.list_tasks(run_id=rid)
            nodes = [documents.summary_task(t) for t in tasks if t["document"]]
            self.assertGreater(max(n["level"] for n in nodes), 1)
            self.assertEqual(run["calls_made"], len(nodes) + 3)
            self.assertEqual(
                Path(
                    sc.state_dir, "runs", rid, "inputs", run["root_task_id"], "source.txt"
                ).read_text(),
                content,
            )
            self.assertTrue(all(t["worker_id"] == worker for t in tasks))

    def test_small_input_and_facts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "manual.md")
            path.write_text("Run unit tests.\npython -m unittest discover -v\n")
            self.assertIsNone(documents.build([path], {}, "summary", "brief", tmp))
            notes = documents.excerpts([path], "unit tests")
            task = dict(source_notes=notes, goal="Include exact commands")
            self.assertIsNone(documents.exact_commands(task, "python -m unittest discover -v"))
            self.assertTrue(
                documents.exact_commands(task, "python -m unittest discover -v --unrelated")
            )
            self.assertTrue(documents.exact_commands(task, "Use `npm test`"))
        for output in ("## input.md\n", "x" * 1000):
            self.assertFalse(documents.check_summary(output, dict(limit=600))[0])

    def test_review_evidence_must_quote_the_output(self):
        task = dict(source_notes="Manual: Version 3.10", check_spec="State the version and port")
        self.assertTrue(documents.needs_quotes(task))
        content = "## Python 3.10\nDefault port 8377."
        for verdict in [
            "PASS",
            'PASS "report.txt" "8377"',
            'PASS "3.10" "3.10"',
            'PASS "3.11" "8377"',
        ]:
            with self.subTest(verdict=verdict):
                self.assertTrue(documents.quote_error(verdict, content))
        self.assertIsNone(documents.quote_error('PASS "Python 3.10" “port 8377”', content))

        evidence = 'PASS "Python 3.10" "port 8377" matches manual.md:3 "Listen on 8377."'
        self.assertIsNone(documents.quote_error(evidence, content, "manual.md:3 Listen on 8377."))
        self.assertTrue(documents.quote_error(evidence, content, "manual.md:3 Listen on 8378."))
        self.assertTrue(
            documents.quote_error(
                'PASS "3.10" matches manual.md:3 "Listen on 8377."',
                content,
                "manual.md:3 Listen on 8377.",
            )
        )

        self.assertIsNone(
            documents.quote_error(
                'PASS "Python 3.10" (manual.md:3) "port 8377"', content, "manual.md:3 port 8377"
            )
        )
        self.assertTrue(documents.quote_error(evidence, content, "manual.md:4 Listen on 8377."))
        self.assertIsNone(
            documents.quote_error(
                'PASS "Python 3.10" "port 8377" matches manual.md:3 ("Listen on 8377.")',
                content,
                "manual.md:3 Listen on 8377.",
            )
        )

    def test_document_review_cannot_quote_filename_as_proof(self):
        from myrmia import Client, Job

        def answer(req):
            if "<source>" in req.prompt:
                return "Python and port"
            if "acceptance checker" in req.prompt:
                return 'PASS "Python" "Port"'
            Path(req.workspace, "Python-Port").write_text("Unknown")
            return "done"

        with tempfile.TemporaryDirectory() as tmp, Client(tmp) as client:
            model = client.scripted("reader", answer)
            run = client.submit(
                Job(
                    "Write a report",
                    model,
                    "Python and Port",
                    files={"guide.txt": "Python and port. " * 350},
                    max_calls=18,
                )
            ).wait(5)
            self.assertEqual(run.status, "failed")
            self.assertIn("absent from the output", run.snapshot()["run"]["error"])
            self.assertEqual(run.artifacts(), [])

    def test_excerpt_budget_preserves_quantities_and_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            manual = Path(tmp, "manual.txt")
            manual.write_text(
                "Opening remarks. " * 35
                + "Use Python 3.10 or newer. "
                + "Closing remarks. " * 35
                + "\nThe default board port is 8377.\n"
                + "A took 2 seconds, B took 1,500 milliseconds. Normalize before merging. "
                + "More details. " * 35
            )
            notes = documents.excerpts(
                [manual], "Compare time units, minimum Python version and default board port", 320
            )
            self.assertLessEqual(len(notes.encode()), 320)
            for fact in ("2 seconds", "1,500 milliseconds", "3.10", "8377"):
                self.assertIn(fact, notes)

    def test_window_changes_tree_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "data.txt")
            path.write_text("sample. " * 5000)

            def plan(window):
                return documents.build([path], dict(id="worker"), "digest", "brief", tmp, window)

            self.assertGreater(len(plan(4096)["tasks"]), len(plan(16384)["tasks"]))

    def test_preview_and_direct_submission_use_same_tree(self):
        with Scenario() as sc, patch("myrmia.documents.context", return_value=4096):
            wid = sc.store.upsert_worker(
                "w",
                "openai",
                "Chat",
                endpoint="http://127.0.0.1:1234/v1",
                model="reader",
                est_cost_per_call=0,
            )
            path = Path(sc.state_dir, "sample.md")
            path.write_text("First line.\n" * 2000)
            body = dict(
                worker=wid,
                goal="Summarize",
                check="Covers the main idea",
                files=[dict(name=path.name, content=path.read_text())],
            )
            preview = submit(sc.controller, body, preview=True)
            self.assertGreater(preview["levels"], 1)
            self.assertFalse(sc.store.list_runs())
            rid = sc.controller.submit(
                body["goal"],
                worker_id=wid,
                check_spec=body["check"],
                inputs=[str(path)],
                max_calls=preview["minimum"],
            )
            tasks = sc.store.list_tasks(run_id=rid)
            self.assertEqual(len(tasks) + 1, preview["minimum"])
            self.assertEqual(len(tasks) - 1, preview["sections"] + preview["merges"])

    def test_ssh_window_and_fallback(self):
        worker = dict(provider="ssh", endpoint="ssh://lab:21434/v1", model="reader")
        with patch(
            "myrmia.servers.ssh_json",
            return_value=dict(models=[dict(name="reader", context_length=8192)]),
        ):
            self.assertEqual(documents.context(worker), 8192)
        with patch("myrmia.servers.ssh_json", side_effect=OSError("offline")):
            self.assertEqual(documents.context(worker), documents.DEFAULT_CONTEXT)

    def test_promoted_singleton_retains_original_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for i in range(5):
                path = Path(tmp, f"source-{i}.txt")
                path.write_text(str(i) * 1240)
                paths.append(path)
            tree = documents.build(paths, dict(id="reader"), "summarize", "brief", tmp, window=4096)
            root = tree["tasks"][-1]
            keys = root["children"]
            self.assertGreater(keys[0], keys[1])
            task = dict(
                run_id="sample",
                workspace=tmp,
                goal=root["goal"],
                document=json.dumps(root["document"]),
            )
            Path(tmp, f"child-sample__{keys[1]}-0.txt").write_text("last")
            with self.assertRaisesRegex(ValueError, "Missing"):
                documents.prompt(task, [])
            Path(tmp, f"child-sample__{keys[0]}-0.txt").write_text("first")
            self.assertIn("first\n\nlast", documents.prompt(task, []))
