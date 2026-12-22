"""Exercise adaptive page planning through the public API without a model server."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from myrmia import Client, PromptError, webplan
from tests.test_models import reply

BRIEF = "Build a single offline HTML file that converts distances."
PAGE = '<!doctype html><html><button onclick="convert(2)">Go</button></html>'
PART = dict(signature="convert(km)", contract="Convert km to m.")
CODE = "function convert(km){return km*1000}"
PLAN = json.dumps(dict(functions=[PART], checks="Click Go and check meters."))


class WebPlanTests(unittest.TestCase):
    def test_planner_notes_leave_page_budget(self):
        self.check_page_budget(False)

    def test_pooled_page_budget(self):
        self.check_page_budget(True)

    def test_pooled_page_budget_tight_context(self):
        self.check_page_budget(True, tight=True)

    def check_page_budget(self, pooled, tight=False):
        from myrmia import browser

        def check(source, criterion, ask, *args, **kw):
            ask(browser.PLAN, "actions")
            ask(browser.JUDGE, "Clicked Go")
            return True, "Tested"

        self.review.side_effect = check
        for limit in (4, 12):
            self.model.reset_mock()
            self.model.side_effect = [
                reply(f'MYRMIA {{"note":"note {i}"}}') for i in range(limit - 3)
            ] + [reply(PAGE), reply("actions"), reply("PASS")]
            server = (
                {}
                if not pooled or tight
                else dict(models=[dict(name="local", model="local", context_length=32768)])
            )
            with patch("myrmia.documents._get_json", return_value=server):
                run = self.client.submit_prompt(
                    BRIEF, worker=self.worker, max_calls=12, shared_pool=pooled
                )
                if limit == 4:
                    run.halt()
                    run.resume(max_calls=limit, deadline=60)
                run.wait(6)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            self.assertEqual(self.model.call_count, limit)
            if tight and limit == 12:
                # Full history hits the fallback window before the call ceiling.
                trace = run.submission_trace()
                self.assertTrue(
                    any(
                        e["kind"] == "pool" and e["data"].get("reason") == "insufficient context"
                        for e in trace["events"]
                    )
                )
                self.assertTrue(any(e["type"] == "plan_fallback" for e in trace["run_events"]))
                continue
            self.assertEqual(
                sum(
                    e["kind"] == "send" and e["data"]["role"]["kind"] == "plan"
                    for e in run.submission_trace()["events"]
                ),
                limit - 3,
            )

    def test_retry_preserves_page(self):
        from myrmia import browser

        def check(source, criterion, ask, *args, **kw):
            ask(browser.PLAN, "actions")
            ask(browser.JUDGE, "Clicked Go")
            return True, "Tested"

        self.review.side_effect = check
        self.model.side_effect = [
            OSError("temporary failure"),
            reply(PAGE),
            reply("actions"),
            reply("PASS"),
        ]
        with patch("myrmia.documents._get_json", return_value={}):
            run = self.client.submit_prompt(BRIEF, worker=self.worker, max_calls=12)
            run.halt()
            run.resume(max_calls=4, deadline=60).wait(4)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(self.model.call_count, 4)
        self.assertEqual(
            sum(
                e["kind"] == "send" and e["data"]["role"]["kind"] == "plan"
                for e in run.submission_trace()["events"]
            ),
            1,
        )

    def test_optional_plan_protocol_stop(self):
        from myrmia import browser, diagnostics

        def check(source, criterion, ask, *args, **kw):
            ask(browser.PLAN, "actions")
            ask(browser.JUDGE, "Clicked Go")
            return True, "Tested"

        self.review.side_effect = check
        bad = reply('MYRMIA {"write":"x"}')
        self.model.side_effect = [bad, bad, reply(PAGE), reply("actions"), reply("PASS")]
        with patch("myrmia.documents._get_json", return_value={}):
            run = self.client.submit_prompt(BRIEF, worker=self.worker, max_calls=12).wait(6)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(self.model.call_count, 5)
        self.assertTrue(
            any(
                e["type"] == "plan_fallback" and e["detail"]["reason"] == diagnostics.PROJECT_STOP
                for e in run.events()
            )
        )

    def test_optional_plan_timeout(self):
        from myrmia import browser
        from pathlib import Path

        def check(source, criterion, ask, *args, **kw):
            ask(browser.PLAN, "actions")
            ask(browser.JUDGE, "Clicked Go")
            return True, "Tested"

        self.review.side_effect = check
        capacity = self.client._controller.capacity
        for idle in (True, None):
            capacity.directory = Path(self.client._store.state_dir) / f"leases-{idle}"
            self.model.reset_mock()
            self.model.side_effect = [
                TimeoutError("slow"),
                reply(PAGE),
                reply("actions"),
                reply("PASS"),
            ]
            with (
                patch("myrmia.documents._get_json", return_value={}),
                patch.object(capacity, "_idle", return_value=idle) as probe,
            ):
                run = self.client.submit_prompt(
                    BRIEF, worker=self.worker, max_calls=12, deadline=10
                ).wait(5)
                self.assertTrue(probe.called)
                self.assertEqual(
                    run.status, "completed" if idle else "failed", run.snapshot()["run"]
                )
                self.assertEqual(self.model.call_count, 4 if idle else 1)
                self.assertEqual(run.snapshot()["run"]["calls_made"], self.model.call_count)
                self.assertTrue(any(e["type"] == "plan_fallback" for e in run.events()))

    def test_optional_page_plan_too_large(self):
        from myrmia import browser, DocumentOptions

        def check(source, criterion, ask, *args, **kw):
            ask(browser.PLAN, criterion + " Initial snapshot: button#go")
            ask(browser.JUDGE, criterion + " Clicked Go, result 4")
            return True, "Tested"

        self.review.side_effect = check
        goal = BRIEF + " Consider these values for inspiration: " + ", ".join(map(str, range(420)))
        # The final reviewer now receives the original goal as well as the
        # check. At 4096 neither route fits. At 4608 only the direct route fits.
        for window in (4096, 4608):
            for planning in (False, True):
                with (
                    self.subTest(window=window, planning=planning),
                    patch("myrmia.documents._get_json", return_value={}),
                ):
                    self.model.reset_mock()
                    self.model.side_effect = [reply(x) for x in (PAGE, "actions", "PASS")]
                    run = self.client.submit_prompt(
                        goal,
                        worker=self.worker,
                        check="Verify Go triggers conversion",
                        plan=planning,
                        max_calls=16,
                        documents=DocumentOptions(context=window),
                    ).wait(5)
                    stops = [
                        e["data"]["role"]["kind"]
                        for e in run.submission_trace()["events"]
                        if e["kind"] == "context_stop"
                    ]
                    self.assertEqual(
                        stops,
                        (["plan"] if planning else []) + (["verify"] if window == 4096 else []),
                    )
                    self.assertEqual(run.status, "failed" if window == 4096 else "completed")
                    self.assertEqual(
                        run.snapshot()["run"]["calls_made"], 2 if window == 4096 else 3
                    )
                    for call in self.model.call_args_list:
                        self.assertIn(goal, str(call.args[1]))

    def test_screenshot_window(self):
        from myrmia import browser, DocumentOptions

        image = "PRIVATE_FRAME" * 2000

        def check(source, criterion, ask, *args, **kw):
            ask(browser.PLAN, "T " * 3000, screenshot=image)
            ask("Judge", "Evaluate")
            return True, "observed"

        self.review.side_effect = check
        worker = self.client.add_worker("vision", endpoint="http://127.0.0.1:1234/v1")
        with (
            patch("myrmia.visual.supports_images", return_value=True),
            patch("myrmia.documents._get_json", return_value={}),
        ):
            for cap in (4096, 16384):
                self.model.reset_mock()
                self.model.side_effect = [
                    reply(x)
                    for x in (json.dumps(dict(functions=[], checks="Click")), PAGE, "plan", "PASS")
                ]
                run = self.client.submit_prompt(
                    BRIEF, worker=worker, max_calls=12, documents=DocumentOptions(context=cap)
                ).wait(5)
                trace = run.submission_trace()
                self.assertNotIn("PRIVATE_FRAME", json.dumps(trace))
                if cap == 4096:
                    self.assertEqual(self.model.call_count, 2)
                    self.assertFalse(run.artifacts())
                    self.assertTrue(any(e["kind"] == "context_stop" for e in trace["events"]))
                else:
                    self.assertEqual(run.status, "completed", run.snapshot()["run"])
                    self.assertIn(image, str(self.model.call_args_list[2].args[1]))

    def test_browser_wait_cannot_outlive_vision_probe(self):
        import threading

        entered, finish = threading.Event(), threading.Event()

        def probe(url, timeout):
            self.assertLessEqual(timeout, 1)
            entered.set()
            finish.wait(4)

        worker = self.client.add_worker("vision", endpoint="http://127.0.0.1:1234/v1")
        with (
            patch("myrmia.visual.supports_images", self.probe_images),
            patch("myrmia.visual._get_json", side_effect=probe),
            patch("myrmia.documents._get_json", return_value={}),
        ):
            try:
                self.model.side_effect = [
                    reply(json.dumps(dict(functions=[], checks="Click"))),
                    reply(PAGE),
                ]
                run = self.client.submit_prompt(BRIEF, worker=worker, deadline=1, max_calls=16)
                run.wait(4)
                self.assertTrue(entered.is_set())
                self.client.close()
                self.review.assert_not_called()
            finally:
                finish.set()

    def test_resume_pending_page_after_expiry(self):
        import time

        with patch("myrmia.documents._get_json", return_value={}):
            self.model.side_effect = [reply(x) for x in (PLAN, CODE, "PASS", PAGE)]
            run = self.client.submit_prompt(BRIEF, worker=self.worker, deadline=1, max_calls=16)
            with patch("time.time", return_value=time.time() + 2):
                run.wait(4)
                self.model.assert_not_called()
                run.resume(max_calls=16, deadline=60).wait(5)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.client = Client(folder.name, max_workers=1)
        self.addCleanup(self.client.close)
        self.worker = self.client.add_worker("local")
        api = patch("myrmia.workers.openai_compat._post_json")
        self.model = api.start()
        self.addCleanup(api.stop)
        from myrmia import visual

        self.probe_images = visual.supports_images
        vision = patch("myrmia.visual.supports_images", return_value=False)
        vision.start()
        self.addCleanup(vision.stop)
        reviewer = patch("myrmia.browser.check", return_value=(True, "Observed conversion"))
        self.review = reviewer.start()
        self.addCleanup(reviewer.stop)

    def test_planned_function_is_checked_and_relinked_when_continued(self):
        self.model.side_effect = [
            reply(x)
            for x in (PLAN, CODE, "PASS", PAGE, CODE.replace("km*1000", "1000*km"), "PASS", PAGE)
        ]
        result = self.client.ask(BRIEF, check="Use exact meters")
        self.assertIn(CODE, result)
        self.assertIn(
            "Use exact meters", self.model.call_args_list[1].args[1]["messages"][-1]["content"]
        )
        run = self.client.run(self.client.runs()[0]["id"])
        root, child = run.snapshot()["tasks"]
        self.assertEqual(child["parent_id"], root["id"])
        self.assertEqual(child["worker_id"], self.worker)
        self.assertEqual(run.snapshot()["run"]["calls_made"], 4)
        self.assertEqual(json.loads(root["page_plan"])["functions"], [PART])
        Path(child["workspace"], "function.js").write_text("modified")
        run.resume("Reverse the multiplication", task=child["id"]).wait(5)
        new = run.artifacts()[0].read_text()
        self.assertIn("1000*km", new)
        self.assertNotIn(CODE, new)
        self.assertEqual(new.count("function convert"), 1)
        self.assertEqual(self.review.call_count, 2)

    def test_integration_repaired_before_browser_review(self):
        no_call = PAGE.replace("convert(2)", "void 0")
        patch_text = json.dumps([dict(before="void 0", after="convert(2)")])
        self.model.side_effect = [reply(x) for x in (PLAN, CODE, "PASS", no_call, patch_text)]
        page = self.client.ask(BRIEF)
        self.assertEqual(page, webplan.link(PAGE, [CODE]))
        self.assertIn("unused", self.model.call_args.args[1]["messages"][-1]["content"])
        self.review.assert_called_once()

    def test_automatic_repair_of_linked_page_preserves_unrelated_code(self):
        original = PAGE.replace("</html>", "<script>function tick(){return 1}</script></html>")
        replacement = PAGE.replace("Go", "Start")
        edit = '[{"before":"Go","after":"Start"}]'
        self.model.side_effect = [
            reply(x) for x in (PLAN, CODE, "PASS", original, replacement, edit)
        ]
        self.review.side_effect = [(False, "Rename Go"), (True, "Correct")]
        result = self.client.ask(BRIEF)
        self.assertIn("function tick()", result)
        self.assertIn("Start", result)
        self.assertIn("preserving unrelated code", str(self.model.call_args.args[1]))
        self.assertEqual(self.review.call_count, 2)

    def test_measured_projection_failure_reopens_owner_then_retests_same_shell(self):
        correction = CODE.replace("convert", "project").replace("1000", "1")
        self.model.side_effect = [
            reply(x.replace("convert", "project"))
            for x in (PLAN, CODE, "PASS", PAGE, correction, "PASS")
        ]
        problem = "The requested point cloud collapses into a narrow line. Check units."
        self.review.side_effect = [(False, problem), (True, "Visible")]
        result = self.client.ask("Build a single offline HTML file with a point cloud.")
        self.assertEqual(result, webplan.link(PAGE.replace("convert", "project"), [correction]))
        run = self.client.run(self.client.runs()[0]["id"])
        self.assertEqual(self.review.call_count, 2)
        self.assertEqual(self.model.call_count, 6)
        self.assertEqual(run.snapshot()["run"]["calls_made"], 6)
        self.assertIn(problem, str(self.model.call_args_list[4]))
        saved = [e["detail"] for e in run.events() if e["type"] == "page_saved"]
        self.assertEqual(len(saved), 2)
        self.assertTrue(saved[-1]["relinked"])
        self.assertNotEqual(saved[0]["sha256"], saved[1]["sha256"])

    def test_projection_retry_retains_measurement_and_falls_back_to_shell(self):
        problem = "The requested point cloud collapses into a narrow line. Check camera."
        replies = [
            reply(x.replace("convert", "projectPoints"))
            for x in (
                PLAN,
                CODE,
                "PASS",
                PAGE,
                CODE,
                "PASS",
                '[{"before":"projectPoints(2)","after":"projectPoints(3)"}]',
            )
        ]
        bad = reply("")
        bad.pop("choices")
        replies.insert(4, bad)
        self.model.side_effect = replies
        self.review.side_effect = [(False, problem), (True, "Visible")]
        result = self.client.ask("Build a single offline HTML file with a point cloud.")
        self.assertIn("projectPoints(3)", result)
        self.assertIn(problem, str(self.model.call_args_list[5]))
        self.assertIn(problem, str(self.model.call_args_list[7]))
        self.assertEqual(self.review.call_count, 2)

    def test_clear_choice_distinguished_from_fallback(self):
        for plan, decision in [
            (dict(functions=[], checks="", reason="Just layout"), "single"),
            (dict(functions=[], checks="", decision="split"), "fallback"),
        ]:
            self.model.side_effect = [reply(json.dumps(plan)), reply(PAGE)]
            previous = {r["id"] for r in self.client.runs()}
            self.client.ask(BRIEF)
            run = self.client.run(
                next(r["id"] for r in self.client.runs() if r["id"] not in previous)
            )
            saved = next(e["detail"] for e in run.events() if e["type"] == "page_plan")
            self.assertEqual(saved["decision"], decision)
            self.assertEqual(saved.get("reason"), plan.get("reason"))

    def test_non_authoritative_plan(self):
        for failure in (reply("{}", finish="length"), reply('{"check_cmd":"ls"}'), reply("")):
            self.model.side_effect = [failure, reply(PAGE)]
            self.assertEqual(self.client.ask(BRIEF), PAGE)
        for bad in ["eval(x)", "for(name)", "f(x, x)", "f(x); go()", "f(a.b)"]:
            with self.assertRaises(ValueError):
                webplan.parse(json.dumps(dict(functions=[dict(PART, signature=bad)], checks="")))
        self.assertEqual(self.review.call_count, 3)

    def test_fallback_does_not_override_provider_filter(self):
        self.model.side_effect = [reply("{}", finish="content_filter")]
        with self.assertRaises(PromptError):
            self.client.ask(BRIEF)
        self.review.assert_not_called()

    def test_retry_preserves_finding_and_excludes_cancelled_review_slots(self):
        failed = reply("malformed")
        failed.pop("choices")
        self.model.side_effect = [
            reply('{"functions":[],"checks":""}'),
            failed,
            reply(PAGE),
            reply("[invalid"),
            reply('[{"before":"Go","after":"Start"}]'),
        ]
        self.review.side_effect = [(False, "Label should be Start"), (True, "Now correct")]
        self.assertIn("Start", self.client.ask(BRIEF))
        retry = self.model.call_args.args[1]["messages"][0]["content"]
        self.assertIn("Label should be Start", retry)
        self.assertIn(PAGE, retry)
        run = self.client.runs()[0]
        self.assertEqual(run["calls_made"], 5)
        self.assertEqual(run["calls_reserved"], 5)

    def test_runtime_data_excluded_from_repairs_and_relinked(self):
        data = {"readings": ["</script><script>bad()</script>", "sample" * 20000]}
        self.model.side_effect = [
            reply(PLAN),
            reply(CODE),
            reply("PASS"),
            reply(PAGE),
            reply('[{"before":"Go","after":"Start"}]'),
        ]
        self.review.side_effect = [(False, "Button"), (True, "OK")]
        result = self.client.ask(BRIEF, page_data=data)
        self.assertEqual(result.count("data-myrmia-input"), 1)
        self.assertEqual(result.count("function convert("), 1)
        self.assertNotIn("<script>bad()", result)
        self.assertIn("samplesample", result)
        for call in self.model.call_args_list:
            self.assertNotIn("samplesample", str(call.args[1]))
        for i in [0, 1, 3, 4]:
            self.assertIn("window.readings", str(self.model.call_args_list[i].args[1]))
        self.assertIn("Start", result)

    def test_reopen_page_data_after_rejection_and_delivery(self):
        data = {"readings": [23.22467, 15.7]}
        with self.assertRaisesRegex(ValueError, "at least 3") as refused:
            self.client.submit_prompt(
                BRIEF, worker=self.worker, page_data=data, max_calls=2, plan=False
            )
        self.model.assert_not_called()
        self.model.return_value = reply(PAGE)
        run = self.client.submit_prompt(
            BRIEF, worker=self.worker, page_data=data, max_calls=3, plan=False
        ).wait(4)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertNotIn("23.22467", str(self.model.call_args_list))
        state = self.client._store.state_dir
        self.client.close()
        with Client(state) as client:
            for key in (refused.exception.submission_id, run.id):
                self.assertEqual(client.trace(key)["files"][0]["purpose"], "page_data")
                self.assertEqual(client.original(key, "page-data.json"), webplan.encode_data(data))

    def test_runtime_data_preserves_short_budget_handoffs(self):
        self.model.side_effect = [
            reply(x) for x in ("Use ochre", "PASS", "Use meters", "PASS", PAGE)
        ]
        self.client.ask(BRIEF, page_data={"readings": [2]}, max_calls=7)
        request = str(self.model.call_args.args[1])
        self.assertIn("Use ochre", request)
        self.assertIn("Use meters", request)

    def test_integration_detects_missing_reference_and_name_conflicts(self):
        layout = webplan.parse(PLAN)
        for source in [
            "<p>convert()</p>",
            "<script>obj.convert(1)</script>",
            "<script>const convert = x=>x</script>",
        ]:
            self.assertTrue(webplan.integration_errors(source, layout))
        for js in ["window.convert(1)", "convert(1)", "[1].map(convert)"]:
            self.assertFalse(webplan.integration_errors(f"<script>{js}</script>", layout))
        with self.assertRaises(ValueError):
            webplan.parse(PLAN, ["convert"])
        for key in ["history", "status", "onerror"]:
            with self.assertRaises(ValueError):
                webplan.encode_data({key: [1]})

    def test_invalid_data_never_calls_provider(self):
        for data in ({"location": "bad"}, {"__proto__": 1}, {"x": float("nan")}, {"x": object()}):
            with self.assertRaises(ValueError):
                self.client.ask(BRIEF, page_data=data)
        self.model.assert_not_called()

    def test_expensive_optional_plan_with_unknown_execution(self):
        from myrmia import allocation
        from myrmia.submission import intake

        with intake(self.client._store, "fixture", BRIEF) as s:
            w = self.client._store.get_worker(self.worker)
            for _ in range(3):
                allocation.timing(s, w, "plan", 80, True)
            s.finish("fixture")
        self.model.side_effect = [reply(PAGE)]
        run = self.client.submit_prompt(BRIEF, worker=self.worker, max_calls=12, deadline=60).wait(
            4
        )
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(self.model.call_count, 1)
        self.review.assert_called_once()

    def test_adaptive_plan_preserves_affordable_page(self):
        from myrmia import allocation
        from myrmia.submission import intake

        with intake(self.client._store, "fixture", BRIEF) as s:
            w = self.client._store.get_worker(self.worker)
            for _ in range(3):
                for role in ("plan", "solve", "verify"):
                    allocation.timing(s, w, role, 5 if role == "plan" else 30, True)
            s.finish("fixture")
        self.model.side_effect = [reply(PLAN), reply(PAGE)]
        run = self.client.submit_prompt(
            BRIEF, worker=self.worker, max_calls=16, deadline=150
        ).wait()
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(len(run.snapshot()["tasks"]), 1)
        self.assertEqual(self.model.call_count, 2)
        self.review.assert_called_once()

    def test_interrupted_retest_preserves_candidate(self):
        from concurrent.futures import Future

        self.model.return_value = reply(PAGE)
        self.review.return_value = (None, "Waiting")
        run = self.client.submit_prompt(BRIEF, worker=self.worker, plan=False, max_calls=3).wait(4)
        attempt = next(
            e["detail"]["attempt"] for e in run.events() if e["type"] == "test_requested"
        )
        with patch.object(self.client._controller._executor, "submit", return_value=Future()):
            run.retest(attempt)
        path = self.client._store.state_dir
        self.client.close()
        with Client(path) as client:
            run = client.run(run.id)
            self.assertEqual(run.status, "needs_test")
            self.assertEqual(run.snapshot()["run"]["calls_reserved"], 1)
            self.review.return_value = (True, "Tested")
            run.retest(attempt).wait(4)
            self.assertEqual(run.status, "completed")
            self.assertEqual(self.model.call_count, 1)
            self.assertIn(attempt, str(run.artifacts()[0]))

    def test_retest_reserves_verdict(self):
        from myrmia import browser

        def check(source, criterion, ask, *args, **kwargs):
            ask(browser.PLAN, "actions")
            with self.assertRaisesRegex(ValueError, "retry"):
                ask(browser.PLAN, "retry")
            ask("Evaluate", "verdict")
            return True, "checked"

        self.review.return_value = (None, "Waiting for browser")
        self.model.side_effect = [reply(PAGE), reply("actions"), reply("verdict")]
        run = self.client.submit_prompt(
            BRIEF, plan=False, worker=self.worker, max_calls=3, deadline=60
        ).wait()
        self.assertEqual(run.status, "needs_test")
        attempt = next(
            json.loads(e["detail"])["attempt"]
            for e in run.submission_trace()["run_events"]
            if e["type"] == "test_requested"
        )
        self.review.side_effect = check
        run.retest(attempt).wait()
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(
            [
                e["data"]["mandatory"]
                for e in run.submission_trace()["events"]
                if e["kind"] == "allowance"
            ],
            [3, 2, 1],
        )

    def test_relink_without_regeneration_fits_four_remaining_calls(self):
        self.exercise_relink(True)

    def test_relink_candidate_awaiting_review(self):
        self.exercise_relink(None)

    def exercise_relink(self, final):
        from myrmia import browser

        projection = CODE.replace("convert", "project")
        correction = projection.replace("1000", "1")
        helper = "function toXYZ(val){return val}"
        plan = json.dumps(
            dict(
                functions=[
                    dict(signature="project(km)", contract="Identity"),
                    dict(signature="toXYZ(val)", contract="Identity"),
                ],
                checks="Check the plot.",
            )
        )
        page = PAGE.replace("convert(2)", "project(toXYZ(2))")
        self.model.side_effect = [
            reply(x)
            for x in (
                plan,
                projection,
                "PASS",
                helper,
                "PASS",
                page,
                "plan",
                "verdict",
                correction,
                "PASS",
                "plan",
                "verdict",
            )
        ]
        problems = iter(
            [
                (False, "The requested point cloud collapses into a narrow line. Check units."),
                (final, "Visible" if final else "Need browser support"),
            ]
        )

        def check(source, criterion, ask, *args, **kw):
            ask(browser.PLAN, "actions")
            ask("Evaluate", "verdict")
            return next(problems)

        self.review.side_effect = check
        run = self.client.submit_prompt(
            "Build a single offline HTML file with a point cloud.", worker=self.worker, max_calls=12
        ).wait()
        self.assertEqual(run.status, "completed" if final else "needs_test", run.snapshot()["run"])
        self.assertEqual(run.snapshot()["run"]["calls_made"], 12)
        self.assertTrue(
            [e["detail"] for e in run.events() if e["type"] == "page_saved"][-1]["relinked"]
        )
        relinked = [e["detail"] for e in run.events() if e["type"] == "page_saved"][-1]
        self.assertIn(run.file(relinked["files"][0]), run.candidates())
        self.assertTrue(
            any(
                r["event"] == "artifact_version" and r["version"] == relinked["attempt"]
                for r in run.submission_trace()["results"]
            )
        )
