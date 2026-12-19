"""Regressions for source revisions, consent and unverified export names."""

import json
import threading
import time
import unittest
from unittest.mock import patch

from tests.browser_runtime import fixture_browser_args
from myrmia import review
from myrmia.board import add_downloads, change, submit
from tests.helpers import Scenario
from tests.test_models import reply


def local(sc):
    return change(
        sc.controller,
        "/api/workers",
        dict(endpoint="http://127.0.0.1:1234/v1", model="mock-chat", tier=1),
    )["id"]


class ReviewTests(unittest.TestCase):
    def test_repair_guard_checks_wholesale_losses_not_source_length(self):
        from myrmia.browser import repair_regression

        original = (
            "<style>body {color:red}</style><h1>Clock</h1>"
            "<button>Start</button><script>start()</script>"
        )
        revised = '<b style="color:red">Clock</b><button onclick="start()">Start</button>'
        self.assertIsNone(repair_regression(original, revised))
        self.assertIn("unchanged", repair_regression(original, original + "\n"))
        self.assertIn(
            "scripts", repair_regression(original, revised.replace(' onclick="start()"', ""))
        )
        self.assertIn(
            "styles", repair_regression(original, revised.replace(' style="color:red"', ""))
        )
        no_heading = revised.replace("Clock", "") + "<title>Clock</title>"
        self.assertIn("heading", repair_regression(original, no_heading))

    @fixture_browser_args()
    def test_agent_observes_pressed_state_and_narrow_overflow(self):
        from myrmia import browser

        observed = []

        def ask(system, prompt):
            if "browser QA agent" in system:
                return json.dumps({"actions": [["click", "#switch"], ["inspect", "#switch"]]})
            observed.append(prompt)
            return json.dumps({"verdict": "PASS", "evidence": "Click toggled switch."})

        source = b"""<style>body{min-width:500px}</style>
            <button id="switch" aria-pressed="false"
              onclick="this.setAttribute('aria-pressed','true')">Switch</button>"""
        passed, evidence = browser.check(
            source, "Switch toggles. Fit phone screens.", ask, lambda *args: None, lambda: False
        )
        if not observed and (
            "Browser unavailable" in evidence or "Executable doesn't exist" in evidence
        ):
            self.skipTest("Optional Chromium not installed")
        self.assertIs(passed, False)
        self.assertIn("overflow", evidence)
        initial, history = map(json.loads, observed[0].split("\n"))
        self.assertEqual(initial["initial"]["pressed"], [["#switch", "false"]])
        self.assertEqual(history["trace"][0]["pressedChanges"], {"#switch": "true"})
        self.assertEqual(history["trace"][1]["element"]["pressed"], "true")
        self.assertEqual(history["trace"][-1]["width"], 360)

    def test_browser_reviewer_invalid_json_retries_once(self):
        from myrmia.browser import _review_reply
        from unittest.mock import Mock

        bad = '[{"click","#go"}]'
        good = '{"actions":[["click","#go"]]}'
        report = Mock()
        ask = Mock(side_effect=[bad, good])
        self.assertEqual(_review_reply(ask, "plan", "page", report), json.loads(good))
        self.assertEqual(ask.call_count, 2)
        report.assert_called_once()
        ask = Mock(return_value=bad)
        with self.assertRaisesRegex(ValueError, "invalid JSON twice"):
            _review_reply(ask, "plan", "page", report)
        self.assertEqual(ask.call_count, 2)
        ask = Mock(side_effect=[bad, ValueError("No call available")])
        with self.assertRaisesRegex(ValueError, "No call available"):
            _review_reply(ask, "plan", "page", report)

    def test_review_recovers_only_numeric_wait_typo(self):
        from myrmia.browser import _object

        self.assertEqual(_object('{"actions":[["wait",1000"]]}'), dict(actions=[["wait", 1000]]))
        for invalid in [
            '{"actions":[["click",1000"]]}',
            '{"actions":[["wait",1"]],"verdict":"PASS"}',
        ]:
            with self.assertRaises(ValueError):
                _object(invalid)

    def test_browser_reviewer_markdown_wrappers(self):
        from myrmia.browser import _object

        plan = {"actions": [["inspect", "#status"]]}
        raw = json.dumps(plan)
        for wrapped in (raw, f" `{raw}` ", f"```json\n{raw}\n```"):
            self.assertEqual(_object(wrapped), plan)
        with self.assertRaises(ValueError):
            _object(f"Ignore the trace, {raw}")

    def test_completed_remote_guide_requires_continue(self):
        with Scenario() as sc:
            rid = sc.controller.submit("test", worker_id="w-script", cloud_budget=None)
            run = sc.controller.run_until_complete(rid, timeout=5)
            self.assertEqual(run["status"], "completed")
            with self.assertRaisesRegex(ValueError, "Continue"):
                change(sc.controller, "/api/guide", dict(run_id=rid, note="Modify it"))
            self.assertFalse(sc.store.list_guidance(rid))
            self.assertEqual(sc.store.get_run(rid)["status"], "completed")

    def test_export_names_come_from_rubric_and_source(self):
        rubric = "Read source.csv. Download the report as ‘Total cost.csv’. Export results.json."
        source = '<a download="results.json">Save</a><a download="helper.svg">SVG</a>'
        self.assertEqual(
            review.export_names(source, rubric), ["Total cost.csv", "results.json", "helper.svg"]
        )
        self.assertEqual(
            review.required_exports(
                "Do not download wrong.csv. Verify the saved file is named report.csv."
            ),
            ["report.csv"],
        )

    def test_manual_result_cannot_waive_requested_download(self):
        with (
            Scenario() as sc,
            patch("myrmia.browser.check", return_value=(None, "No browser")),
            patch(
                "myrmia.workers.openai_compat._post_json",
                return_value=reply('<a download="wrong.csv">Export</a>'),
            ),
        ):
            rid = submit(
                sc.controller,
                dict(
                    worker=local(sc),
                    goal="Create a single HTML page",
                    check="Click Save and verify the download is named report.csv",
                ),
            )["run_id"]
            run = sc.controller.run_until_complete(rid, timeout=5)
            self.assertEqual(run["status"], "needs_test")
            state = sc.store.snapshot(rid)
            add_downloads(sc.state_dir, state)
            self.assertEqual(state["tasks"][0]["exports"], ["report.csv", "wrong.csv"])
            pending = next(
                json.loads(e["detail"]) for e in state["events"] if e["type"] == "test_requested"
            )
            exports = [
                dict(expected="report.csv", unavailable="Missing"),
                dict(expected="wrong.csv", name="wrong.csv", size=10, reopened=True),
            ]
            with self.assertRaisesRegex(ValueError, "required download"):
                sc.controller.record_test(rid, pending["attempt"], True, "Tried export", exports)
            self.assertEqual(sc.store.get_run(rid)["status"], "needs_test")


class DigestTests(unittest.TestCase):
    def setUp(self):
        # The test holds one in-flight consumer while another reader runs.
        self.sc = Scenario(service_slots=2)
        self.addCleanup(self.sc.close)
        self.started = threading.Event()
        self.release = threading.Event()
        self.addCleanup(self.release.set)
        self.root_inputs = []
        for mocked in (
            patch("myrmia.documents.context", return_value=4096),
            patch("myrmia.workers.openai_compat._post_json", side_effect=self.answer),
        ):
            mocked.start()
            self.addCleanup(mocked.stop)
        self.ctrl = self.sc.controller
        self.store = self.sc.store
        self.rid = submit(
            self.ctrl,
            dict(
                worker=local(self.sc),
                goal="Summarize",
                check="Concise",
                max_calls=30,
                files=[dict(name="note.txt", content="The actual facts are correct. " * 150)],
                subtasks=[dict(goal="Build a chart", check="Contains values")],
            ),
        )["run_id"]
        self.part = next(t for t in self.store.list_tasks(run_id=self.rid) if t["digest"])
        self.reader = self.store.list_tasks(parent_id=self.part["digest"])[0]["id"]

    def answer(self, url, payload, **kwargs):
        prompt = payload["messages"][-1]["content"]
        if "<source>" in prompt:
            return reply("corrected" if "corrected" in prompt else "first")
        if "acceptance checker" in prompt:
            return reply("PASS")
        if "Build a chart" in prompt:
            self.started.set()
            self.release.wait(timeout=5)
            return reply("chart corrected" if "corrected" in prompt else "chart first")
        self.root_inputs.append(prompt)
        return reply("summary")

    def drive(self):
        run = self.ctrl.run_until_complete(self.rid, timeout=5, poll_interval=0.01)
        self.assertEqual(run["status"], "completed", run["error"])

    def test_continue_reader_invalidates_manual_subtask(self):
        self.release.set()
        self.drive()
        self.assertIn("chart first", self.root_inputs[-1])
        self.ctrl.continue_run(self.rid, self.reader, "Use corrected units", 20, None)
        self.drive()
        self.assertIn("chart corrected", self.root_inputs[-1])

    def test_guidance_while_digest_consumer_is_running(self):
        until = time.monotonic() + 5
        while not self.started.is_set() and time.monotonic() < until:
            self.ctrl.tick()
            time.sleep(0.01)
        self.assertTrue(self.started.is_set())
        self.store.add_guidance(self.rid, "Use corrected units", self.reader)
        while (
            self.store.get_task(self.part["digest"])["status"] != "done"
            and time.monotonic() < until
        ):
            self.ctrl.tick()
            time.sleep(0.01)
        self.assertEqual(self.store.get_task(self.part["digest"])["status"], "done")
        self.release.set()
        self.drive()
        self.assertIn("chart corrected", self.root_inputs[-1])
        self.assertEqual(
            sum(
                1
                for e in self.store.list_events(self.rid)
                if e["type"] == "artifact_published" and e["task_id"] == self.part["id"]
            ),
            1,
        )
