"""The gallery benchmark uses the public prompt path, including failed attempts."""

import hashlib
import io
import json
import tempfile
import unittest
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from examples.gallery import automatic, compare
from examples.gallery.briefs import BRIEFS
from myrmia import LM_STUDIO
from tests.test_models import reply

PLAN = json.dumps(dict(functions=[], checks="Click Play."))
PAGE = "<!doctype html><html><body><button>Play</button></body></html>"


class Automatic(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.out = Path(root.name) / "new"
        self.model = self.mock("myrmia.workers.openai_compat._post_json")
        self.mock("myrmia.visual.supports_images").return_value = False
        self.review = self.mock("myrmia.browser.check")
        self.checks = self.mock("examples.gallery.check.evaluate")
        self.browser = self.mock("examples.gallery.automatic._browser")
        self.browser.return_value = nullcontext("sandbox")

    def mock(self, target):
        p = patch(target)
        self.addCleanup(p.stop)
        return p.start()

    def bench(self, name, scores):
        results = iter(scores)

        def evaluate(browser, task, source, preview):
            self.assertEqual((browser, task), ("sandbox", name))
            self.assertEqual(preview.with_suffix(".html").read_bytes(), source)
            self.assertTrue((self.out / "manifest.json").exists())
            score = next(results)
            if isinstance(score, Exception):
                raise score
            return dict(
                task=task,
                suite="fixture",
                sha256=hashlib.sha256(source).hexdigest(),
                checks=[["independent", score]],
            )

        self.checks.side_effect = evaluate
        with redirect_stdout(io.StringIO()):
            status = automatic.main([name, str(self.out), "--model", "test-chat"])
        return status, json.loads((self.out / "manifest.json").read_text())

    def test_every_revision_and_agent_verdict_preserved(self):
        edit = '[{"before":"Play","after":"Start"}]'
        self.model.side_effect = [reply(PLAN), reply(PAGE), reply(edit)]
        self.review.side_effect = [(False, "Replace Play"), (True, "Now correct")]
        status, result = self.bench("sound", [False, True])
        self.assertEqual(status, 0)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["calls"], 3)
        self.assertEqual(result["max_calls"], 16)
        self.assertEqual(result["page_plan"]["checks"], "Click Play.")
        self.assertEqual(result["prompt"], BRIEFS["sound"])
        self.assertEqual(result["model"], "test-chat")
        self.assertEqual(self.model.call_count, 3)
        for call in self.model.call_args_list:
            self.assertTrue(call.args[0].startswith(LM_STUDIO + "/"))
        self.assertEqual(self.review.call_args.args[1], BRIEFS["sound"])
        versions = result["versions"]
        self.assertEqual([v["verdict"] for v in versions], ["FAIL", "PASS"])
        self.assertEqual([v["independent"]["passed"] for v in versions], [0, 1])
        self.assertEqual((self.out / "v0.html").read_text(), PAGE)
        self.assertIn("Start", (self.out / "v1.html").read_text())
        for v in versions:
            report = compare.load(self.out, v["version"])
            self.assertEqual(report["sha256"], v["sha256"])
        events = json.loads((self.out / "trace.json").read_text())
        self.assertEqual(
            [e["detail"]["sha256"] for e in events if e["type"] == "page_saved"],
            [v["sha256"] for v in versions],
        )

    def test_atlas_keeps_unaccepted_page_and_uses_runtime_data(self):
        self.mock("myrmia.documents.context").return_value = 32768
        self.model.side_effect = [reply(PLAN), reply(PAGE)]
        self.review.return_value = (None, "No verdict")
        status, result = self.bench("atlas", [True])
        self.assertEqual(status, 1)
        self.assertEqual(result["status"], "needs_test")
        self.assertEqual(result["versions"][0]["verdict"], "INCOMPLETE")
        self.assertEqual(result["versions"][0]["evidence"], "No verdict")
        self.assertEqual(self.checks.call_count, 1)
        html = (self.out / "v0.html").read_text()
        self.assertIn("data-myrmia-input", html)
        self.assertIn("eventsData", html)
        self.assertIn("ci38443095", html)
        self.assertNotIn("ci38443095", str(self.model.call_args_list))

    def test_failure_before_first_page_has_no_spurious_version(self):
        self.model.side_effect = [reply("", finish="content_filter")]
        status, result = self.bench("sound", [])
        self.assertEqual(status, 1)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["versions"], [])
        self.checks.assert_not_called()

    def test_independent_failure_does_not_edit_agent_result(self):
        self.model.side_effect = [reply(PLAN), reply(PAGE)]
        self.review.return_value = (True, "Looks good")
        status, result = self.bench("sound", [False])
        self.assertEqual(status, 1)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["versions"][0]["verdict"], "PASS")
        self.assertEqual(self.model.call_count, 2)

    def test_existing_folder_rejected_before_model_or_browser(self):
        self.out.mkdir()
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            automatic.main(["atlas", str(self.out), "--model", "test-chat"])
        self.model.assert_not_called()
        self.browser.assert_not_called()

    def test_browser_error_preserves_both_revisions_and_checks_next(self):
        edit = '[{"before":"Play","after":"Start"}]'
        self.model.side_effect = [reply(PLAN), reply(PAGE), reply(edit)]
        self.review.side_effect = [(False, "Replace Play"), (True, "Now correct")]
        status, result = self.bench("sound", [RuntimeError("Context closed"), True])
        self.assertEqual(status, 1)
        first, second = result["versions"]
        self.assertEqual(first["check_error"], "Context closed")
        self.assertNotIn("independent", first)
        self.assertTrue((self.out / "v0.html").is_file())
        self.assertEqual(second["independent"]["passed"], 1)
