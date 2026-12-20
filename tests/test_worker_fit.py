"""Independent offline controls for role budgets, source visibility and timing."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client, project, resources, source_views, submission
from myrmia.workers.openai_compat import local_qwen_gguf
from tests.test_models import reply


class WorkerFit(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "materials"
        self.folder.mkdir()
        self.client = Client(Path(temp.name) / "state")
        self.addCleanup(self.client.close)
        self.model = "/local/library/Qwen4-35B-A3B-Q4_K_M.gguf"
        self.worker = self.client.add_worker(self.model, endpoint="http://127.0.0.1:18623/v1")
        get = patch(
            "myrmia.documents._get_json",
            return_value=dict(
                model_alias=self.model, default_generation_settings=dict(n_ctx=32768)
            ),
        )
        get.start()
        self.addCleanup(get.stop)
        post = patch("myrmia.workers.openai_compat._post_json")
        self.post = post.start()
        self.addCleanup(post.stop)

    def trace(self):
        return self.client.trace(self.client.submissions()[0]["id"])

    def test_role_payload_and_repair(self):
        verdict = "FAIL " + ("Feedback example. " * 82) + "Check the units at the end."
        self.post.side_effect = [
            reply("bad"),
            reply(verdict),
            reply("fixed"),
            reply('PASS\n1 FIXED "fixed"'),
        ]
        result = self.client.ask("Explain the units", worker=self.worker, plan=False)
        self.assertEqual(result, "fixed")
        payloads = [c.args[1] for c in self.post.call_args_list]
        self.assertEqual([p["max_tokens"] for p in payloads], [4096, 2056, 4096, 2056])
        self.assertEqual(
            [p.get("reasoning_effort") for p in payloads], ["none", None, "none", None]
        )
        self.assertIn(verdict, payloads[2]["messages"][0]["content"])
        for endpoint, model, provider in [
            ("https://host.example/v1", self.model, None),
            ("http://localhost:4567/v1", "qwen3.gguf", None),
            ("http://127.0.0.1:4567/v1", self.model, "ssh"),
        ]:
            self.assertFalse(local_qwen_gguf(endpoint, model, provider))

    def test_views_and_immutable_originals(self):
        book = json.dumps(
            dict(
                cells=[
                    dict(cell_type="code", source=["x=215\n", "print(x)"], outputs=["large" * 5000])
                ]
            )
        ).encode()
        pdf = b"%PDF-unreadable"
        (self.folder / "study.ipynb").write_bytes(book)
        (self.folder / "article.pdf").write_bytes(pdf)
        (self.folder / "omitted.txt").write_text("omitted")
        self.post.return_value = reply(
            json.dumps(
                dict(
                    title="Read",
                    instructions="Explain code in study.ipynb",
                    check="Cite the inputs",
                    subtasks=[],
                )
            )
        )
        with patch(
            "myrmia.source_views.pdf_text",
            return_value="Header " * 1500 + "Table 12. Regional growth.",
        ):
            self.client.draft(
                "Compare study.ipynb and Table 12 in article.pdf", self.worker, project=self.folder
            )
        payload = self.post.call_args.args[1]
        self.assertEqual(payload["max_tokens"], 1800)
        msg = payload["messages"][-1]["content"]
        self.assertIn("Cell 1", msg)
        self.assertIn("x=215", msg)
        self.assertIn("Regional growth", msg)
        self.assertIn(f"original {len(pdf)} bytes", msg)
        self.assertIn("images and plots unavailable", msg)
        s = submission.load(self.client._store, self.trace()["id"])
        self.assertEqual(self.client.original(s.id, "article.pdf"), pdf)
        self.assertEqual(self.client.original(s.id, "study.ipynb"), book)
        idx = {f["path"]: f["id"] for f in s.files}
        i = idx["study.ipynb"]
        j = idx["article.pdf"]
        self.assertIn("print(x)", project.command(s, {}, dict(read=i, cells=True), {i})["text"])
        self.assertTrue(project.command(s, {}, dict(outline=i, cells=True), {i})["ranges"])
        self.assertIn(
            "Regional growth", project.command(s, {}, dict(read=j, find="Table 12"), {j})["text"]
        )
        self.assertNotIn(
            "growth", source_views.excerpts(s.root, s.files, {i}, "Table 12", 4000, {})
        )
        with self.assertRaises(ValueError):
            project.command(s, {}, dict(read=i, cells=True), {j})
        with self.assertRaisesRegex(ValueError, "Raw PDF"):
            project.read_targets(s.files, "Read article.pdf at byte offset 2", None)
        (s.root / f"{i}.view").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "view has changed"):
            project.command(s, {}, dict(read=i, cells=True), {i})

    def test_bad_views_leave_originals(self):
        entries = project.snapshot(
            self.folder / "snapshot",
            [("notes.pdf", b"%PDF-0"), ("empty.ipynb", b'{"cells":[null]}')],
        )
        with patch("myrmia.source_views.pdf_text", side_effect=OSError):
            source_views.prepare(self.folder / "snapshot", entries, 10)
        self.assertFalse(any(e.get("view") for e in entries))

    def test_document_budget_and_blocked_dependency(self):
        from contextlib import nullcontext

        goal = "Collect every date with its reported value.  \r\n"
        self.post.side_effect = TimeoutError("passage stopped")
        with patch.object(self.client._store, "transport_slot", return_value=nullcontext()):
            run = self.client.submit_prompt(
                goal,
                worker=self.worker,
                files={"taxa.txt": "Various notes. " * 6000},
                max_calls=16,
                plan=False,
            ).wait(6)
        self.assertEqual(run.status, "failed")
        self.assertEqual(self.post.call_count, 1)
        prompt = self.post.call_args.args[1]["messages"][0]["content"]
        self.assertEqual(prompt.count(goal.strip()), 1)
        self.assertIn(goal, prompt)
        if "No spare calls" in prompt:
            self.assertNotIn("Reply only MYRMIA", prompt)
        event = next(e["data"] for e in self.trace()["events"] if e["kind"] == "allowance")
        self.assertGreater(event["weights"][0], event["weights"][-1])
        self.assertEqual(len(event["weights"]), event["mandatory"])
        self.assertGreater(event["seconds"], event["remaining_s"] / event["mandatory"])
        self.assertIn("Required document work stopped", run.snapshot()["run"]["error"])

    def test_unknown_share_protects_measured_work(self):
        self.assertEqual(
            resources.service_windows(61, [0, 20, 0], protected=1, weights=[3, 2, 1]), [30, 20, 10]
        )

    def test_owner_keeps_shared_note_without_plan(self):
        (self.folder / "study.txt").write_text("The event starts at 22 seconds.")
        plan = dict(
            title="Read",
            instructions="Inspect study.txt for timing",
            check="Cite exact units",
            subtasks=[],
        )
        self.post.side_effect = [
            reply('MYRMIA {"note":"Source 0 looks relevant."}'),
            reply(json.dumps(plan)),
            reply("22 seconds"),
            reply("PASS"),
        ]
        goal = "Explain timing in study.txt."
        run = self.client.submit_prompt(goal, worker=self.worker, project=self.folder).wait(5)
        self.assertEqual(run.status, "completed")
        self.assertEqual(self.post.call_count, 4)
        for call in self.post.call_args_list[2:]:
            text = call.args[1]["messages"][-1]["content"]
            self.assertIn(goal, text)
            self.assertIn("Source 0 looks relevant.", text)
            self.assertNotIn("Tentative planner suggestions", text)
            self.assertNotIn(plan["instructions"], text)
            self.assertNotIn(plan["check"], text)
        assignment = next(
            e["data"]["fields"]
            for e in run.submission_trace()["events"]
            if e["kind"] == "assignment"
        )
        self.assertEqual(assignment["check"], goal)

    def test_no_spare_calls_on_full_passage(self):
        with patch(
            "myrmia.documents._get_json",
            return_value=dict(model_alias=self.model, default_generation_settings=dict(n_ctx=4096)),
        ):
            self.post.return_value = reply("PASS summary")
            self.client.submit_prompt(
                "Collect every date with its reported value.",
                files={"taxa.txt": "a" * 2800},
                worker=self.worker,
                plan=False,
                max_calls=5,
            ).wait(6)
        text = self.post.call_args_list[0].args[1]["messages"][0]["content"]
        self.assertNotIn("Reply only MYRMIA", text)
        self.assertIn("No spare calls", text)

    def test_bad_advice_cannot_block_owner(self):
        (self.folder / "facts.txt").write_text("total: 47")
        (self.folder / "photo.jpg").write_bytes(b"\x00")
        goal = "Read facts.txt and return the total."
        for instruction in (
            "Use only photo.jpg.",
            "Read missing.txt.",
            "Create an irrelevant web page.",
        ):
            plan = dict(
                title="Facts", instructions=instruction, check="Verify the number.", subtasks=[]
            )
            self.post.side_effect = [reply(json.dumps(plan)), reply("47"), reply("PASS")]
            self.assertEqual(self.client.ask(goal, worker=self.worker, project=self.folder), "47")
            for call in self.post.call_args_list[-2:]:
                self.assertNotIn(instruction, call.args[1]["messages"][-1]["content"])

    def test_hint_cannot_override_user_selection(self):
        (self.folder / "facts.txt").write_text("total: 47")
        (self.folder / "other.txt").write_text("old data")
        plan = dict(
            title="Facts",
            instructions="Use only other.txt.",
            check="Verify the number.",
            subtasks=[],
        )
        for advice in (
            "Use only other.txt.",
            "Compare other.txt with facts.txt.",
            "Look up the number in other.txt.",
        ):
            plan["instructions"] = advice
            self.post.side_effect = [reply(json.dumps(plan)), reply("47"), reply("PASS")]
            self.client.ask(
                "Use only facts.txt. Return the total.", worker=self.worker, project=self.folder
            )
            for call in self.post.call_args_list[-2:]:
                self.assertNotIn(advice, call.args[1]["messages"][-1]["content"])
