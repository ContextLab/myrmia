"""Offline regression checks for the public interface."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from myrmia import Client, DocumentOptions, Job


class PublicAPI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = tmp.name
        self.client = Client(self.folder)
        self.addCleanup(self.client.close)

    def test_explicit_context_applies_to_preview_and_submit(self):
        with patch("myrmia.documents.context", return_value=4096):
            model = self.client.add_worker("local", endpoint="http://127.0.0.1:8899/v1")
            job = Job(
                "Summarize",
                model,
                "short",
                files={"x.txt": "test " * 1200},
                documents=DocumentOptions(context=8192),
                max_calls=2,
            )
            self.assertEqual(self.client.preview(job)["sections"], 0)
            run = self.client.submit(job)
            self.assertEqual(len(run.snapshot()["tasks"]), 1)
            run.halt()

    def test_call_limits_match_across_board_and_job(self):
        from myrmia.board import limits

        for value in (True, False, 1.9, 2.0):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    limits({"max_calls": value})
                with self.assertRaises(ValueError):
                    Job("goal", "worker", "check", max_calls=value)._body()
        for value, expected in (("8", 8), (8, 8), (None, None)):
            self.assertEqual(limits({"max_calls": value})[0], expected)

    def test_validation_before_dispatch(self):
        model = self.client.scripted("cb", lambda req: "ok")
        for name, files in [(".env", {}), ("child-info.txt", {}), ("OUT.txt", {"out.txt": "test"})]:
            with self.subTest(filename=name), self.assertRaises(ValueError):
                self.client.submit(Job("go", model, "ok", filename=name, files=files))
        for bad in (None, 1, {}):
            with self.assertRaises(ValueError):
                self.client.submit(Job("go", model, "ok", subtasks=[dict(goal=bad, check="ok")]))
        for calls in [1.8, True, 0]:
            with self.assertRaises(ValueError):
                self.client.submit_plan("go", dict(root=dict(id="a", goal="go")), max_calls=calls)
        for extra in [
            dict(digest="unknown"),
            dict(children="ab"),
            dict(repair={"goal": "no title"}),
            dict(repair={"title": "Fix", "goal": "go", "expected": {"name": "x"}}),
            dict(repair={"title": "Fix", "goal": "go", "check": False}),
        ]:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.client.submit_plan("go", dict(root=dict(id="a", goal="go", **extra)))
        root = dict(id="a", goal="go", children=["a-repair"], repair=dict(title="Fix", goal="go"))
        with self.assertRaises(ValueError):
            self.client.submit_plan("go", dict(root=root, tasks=[dict(id="a-repair", goal="go")]))
        self.assertEqual(self.client.runs(), [])

    def test_test_only_never_downloads_a_local_model(self):
        with patch("myrmia.catalog.registry.verify") as verify, self.assertRaises(ValueError):
            self.client.install("local", confirm=True, test_only=True)
        verify.assert_not_called()

    def test_rebinding_preserves_settings(self):
        w = self.client.scripted("cb", lambda req: "yes")
        self.client.configure_worker(w, tier=8, enabled=False)
        self.client.close()
        with Client(self.folder) as other:
            self.assertEqual(other.scripted("cb", lambda req: "no"), w)
            (worker,) = other.workers()
            self.assertFalse(worker["enabled"])
            self.assertEqual(worker["tier"], 8)

    def test_guidance_cannot_restart_completed_remote_job(self):
        response = {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]}
        with (
            patch.dict(os.environ, OPENAI_API_KEY="dummy"),
            patch("myrmia.workers.openai_compat._post_json", return_value=response) as post,
        ):
            model = self.client.add_worker("example", provider="openai")
            run = self.client.submit(
                Job("ok", model, "ok", filename="out.txt", allow_cloud=True)
            ).wait(5)
            self.assertEqual(run.status, "completed")
            with self.assertRaises(ValueError):
                run.guide("redo")
            with self.assertRaises(ValueError):
                run.resume("redo")
            self.assertEqual(post.call_count, 1)

    def test_child_revision_removes_obsolete_outputs(self):
        def worker(req):
            ws = Path(req.workspace)
            if req.meta["task_id"].endswith(":reader"):
                (ws / "a.txt").write_text("new")
                old = ws / "b.txt"
                if old.exists():
                    old.unlink()
                else:
                    old.write_text("old")
                return "done"
            return ",".join(sorted(p.read_text() for p in ws.glob("child-*")))

        model = self.client.scripted("cb", worker)
        plan = dict(
            root=dict(id="owner", goal="merge", worker=model, children=["reader"]),
            tasks=[dict(id="reader", goal="read", worker=model)],
        )
        run = self.client.submit_plan("read", plan).wait(5)
        self.assertEqual(run.artifacts()[0].read_text(), "new,old")
        run.resume("remove second", task=run.id + ":reader").wait(5)
        self.assertEqual(run.artifacts()[0].read_text(), "new")

    def test_cli_budget_covers_success_failure_and_timeout(self):
        for name, cmd in [
            ("ok", "/bin/echo ok"),
            ("fail", "/usr/bin/false"),
            ("timeout", "/bin/echo ok"),
        ]:
            with self.subTest(name=name):
                model = self.client.add_cli_worker(name, cmd, cost_per_call=1)
                expected = dict(name="response.txt", content="ok")
                plan = dict(
                    root=dict(
                        id="owner",
                        goal="reply",
                        worker=model,
                        children=["first"],
                        expected=expected,
                    ),
                    tasks=[dict(id="first", goal="reply", worker=model, expected=expected)],
                )
                run = self.client.submit_plan("reply", plan, cloud_budget=1)
                if name == "timeout":
                    with patch(
                        "myrmia.workers.cli_worker.subprocess.run",
                        side_effect=subprocess.TimeoutExpired(cmd, 1),
                    ):
                        run.wait(5)
                else:
                    run.wait(5)
                state = run.snapshot()
                self.assertEqual(run.status, "failed")
                self.assertEqual(state["run"]["calls_made"], 1)
                self.assertEqual(state["run"]["budget_charged"], 1)
                self.assertEqual(state["run"]["budget_reserved"], 0)
                self.assertEqual(state["attempts"][0]["actual_cost"], 1)
                if name == "ok":
                    self.assertEqual(run.artifacts(run.id + ":first")[0].read_text().strip(), "ok")
