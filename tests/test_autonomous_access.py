import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from benchmarks.spending import autonomous_access as study, measured_access, scripted_access as sim


class Trial(unittest.TestCase):
    def setUp(self):
        # Reconstruct the archived version-zero control on either build.
        guide = patch("myrmia.project.GUIDE_VERSION", 0)
        self.addCleanup(guide.stop)
        guide.start()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        for mocked in (
            patch.object(Path, "home", return_value=self.folder),
            patch.object(study.probe, "owns_port", return_value=True),
        ):
            self.addCleanup(mocked.stop)
            mocked.start()
        self.log = self.folder / "log"
        self.fault = None
        self.server = measured_access.TestServer([], True)

    def rpc(self, path, data=None):
        if path != "/v1/chat/completions":
            result = self.server.rpc(path, data)
            if self.fault == "tokens" and path == "/tokenize":
                result["tokens"].append(1)
            return result
        self.server.timeout = 120
        self.server.history.append({})
        response = self.server.rpc(path, data)
        key = len(self.server.sent)
        count = response["usage"]["prompt_tokens"]
        with self.log.open("a") as f:
            f.write(f"""slot launch_slot_: id  0 | task {key} | start
slot print_timing: id  0 | task {key} | prompt eval time =  8.0 ms / {count} tokens
slot print_timing: id  0 | task {key} | eval time = 1.2 ms / 1 tokens
slot release: id  0 | task {key} | truncated = 0
""")
        if self.fault == "reasoning":
            response["choices"][0]["message"]["reasoning_content"] = "invalid"
        if self.fault == "missing":
            del response["usage"]["total_tokens"]
        if self.fault == "length":
            response["choices"][0]["finish_reason"] = "length"
        return response

    def observe(self, client, replies, *, expires=40):
        self.server.replies = iter(replies)
        name = "client" if client else "direct-full"
        obs = study.Live(name, self.folder, self.rpc, 1, time.monotonic() + expires, self.log)
        first = measured_access.client(sim.TOOLS)["sent"][0]
        _, sample = sim.view(first)
        if not client:
            first = sim.direct([], sim.project.HELP, sample, True)["sent"][0]
        self.assertEqual(obs.first, study.digest(first["messages"]))
        return obs, sample

    def direct(self, obs, sample):
        with measured_access.metadata(self.server), obs.capture():
            return sim.direct(None, sim.project.HELP, sample, True, measured=obs)

    def test_client_ledger(self):
        obs, _ = self.observe(True, [sim.DRAFT, *sim.TOOLS, sim.ANSWER, sim.TOOLS[2], sim.APPROVE])
        with measured_access.metadata(self.server):
            case = study.control.workflow(obs, None, None, None)
        study.verify(case, obs)
        self.assertEqual(len(obs.sent), 9)
        receive = next(e["data"] for e in case["trace"]["events"] if e["kind"] == "receive")
        for k, v in [("model", "other"), ("finish", "length")]:
            with patch.dict(receive, {k: v}), self.assertRaisesRegex(ValueError, "observation"):
                study.verify(case, obs)
        with (
            patch.dict(case["trace"]["balance"], charged=42),
            self.assertRaisesRegex(ValueError, "Ledger"),
        ):
            study.verify(case, obs)
        case["trace"]["balance"]["recorded"] -= 1
        with self.assertRaisesRegex(ValueError, "Ledger"):
            study.verify(case, obs)

    def test_checker_bounds_repeat_errors(self):
        obs, _ = self.observe(True, [sim.DRAFT, *sim.TOOLS, sim.ANSWER, *([sim.TOOLS[0]] * 9)])
        with measured_access.metadata(self.server):
            case = study.control.workflow(obs, None, None, None)
        self.assertEqual(case["trace"]["balance"]["dispatched"], 10)
        self.assertIn("two failed project operations", case["trace"]["run"]["error"])
        study.verify(case, obs)

    def test_checker_spends_full_budget(self):
        reads = ['MYRMIA {"read":0,"offset":%d}' % i for i in range(9)]
        obs, _ = self.observe(True, [sim.DRAFT, *sim.TOOLS, sim.ANSWER, *reads])
        with measured_access.metadata(self.server):
            case = study.control.workflow(obs, None, None, None)
        self.assertEqual(case["trace"]["balance"]["dispatched"], 16)
        self.assertEqual(case["trace"]["run"]["error"], "verifier failed: No spare project calls")
        study.verify(case, obs)

    def test_repeated_planner(self):
        self.repeated([], 3)

    def test_both_writers_fail(self):
        self.check_split("both")

    def test_sibling_finishes_after_writer_failure(self):
        self.check_split("writer")

    def test_sibling_finishes_after_verifier_failure(self):
        self.check_split("verifier")

    def test_sibling_needs_decision(self):
        self.check_split("question")

    def test_sibling_lacks_evidence(self):
        self.check_split("evidence")

    def test_sibling_exhausts_budget(self):
        self.check_split("limit")

    def test_limit_before_sibling(self):
        self.check_split("earlier-limit")

    def test_both_siblings_limited(self):
        self.check_split("both-limited")

    def check_split(self, failure):
        draft = json.dumps(
            dict(
                title="Analyze",
                instructions="Identify both counts.",
                check="All requested counts",
                subtasks=[
                    dict(goal=f"Read log.txt for July {i}.", check="Find the entry.")
                    for i in (1, 19)
                ],
            )
        )
        bad = ['MYRMIA {"write":0}'] * 2
        answer = [sim.TOOLS[3], sim.ANSWER, sim.APPROVE]
        first = answer[:-1] + bad if failure == "verifier" else bad
        second = {
            "both": bad,
            "question": ['MYRMIA {"question":"What context?"}'],
            "evidence": ["No info"],
            "limit": ['MYRMIA {"read":0,"find":"room %d"}' % i for i in range(22)],
        }.get(failure, answer)
        if failure in ("earlier-limit", "both-limited"):
            first = ['MYRMIA {"read":0,"find":"room %d"}' % i for i in range(8)]
            second = bad if failure == "earlier-limit" else first
        obs, _ = self.observe(True, [draft, *first, *second])
        with measured_access.metadata(self.server):
            case = study.control.workflow(obs, None, None, None)
        trace = case["trace"]
        self.assertEqual(case["sent"], [h["request"]["wire"] for h in case["requests"]])
        if failure == "question":
            self.assertEqual(trace["run"]["error"], "Decision required: What context?")
        else:
            self.assertTrue(trace["run"]["error"].startswith("A dependency did not finish."))
        if failure in ("earlier-limit", "both-limited"):
            self.assertIn("Tool loop stopped by run limits", trace["run"]["error"])
            self.assertGreater(len(obs.history[9]["measurements"]), 1)
            self.assertEqual(bool(obs.measurements), failure == "both-limited")
        if failure == "limit":
            self.assertIn("Tool loop stopped by run limits", trace["run"]["error"])
            self.assertTrue(obs.measurements)
            self.assertEqual(trace["balance"]["uncommitted"], 4)
        if failure == "evidence":
            self.assertIn("Required project evidence was not retrieved.", trace["run"]["error"])
        self.assertEqual(
            sum(task["status"] == "done" for task in trace["tasks"]),
            int(failure in ("writer", "verifier")),
        )
        study.verify(case, obs)

    def test_repeated_writer(self):
        self.repeated([sim.DRAFT], 4)

    def repeated(self, prefix, n):
        obs, _ = self.observe(True, prefix + [sim.TOOLS[0]] * 20)
        with measured_access.metadata(self.server):
            case = study.control.workflow(obs, None, None, None)
        t = case["trace"]
        self.assertEqual(t["balance"]["dispatched"], n)
        self.assertIn("two failed", case["result"]["detail"])
        if t["run"]:
            reason = t["run"]["error"]
            with (
                patch.dict(case["result"], detail="verifier failed: " + reason),
                self.assertRaisesRegex(ValueError, "Client protocol stop"),
            ):
                study.verify(case, obs)
            with (
                patch.dict(t["run"], error="No spare project calls"),
                self.assertRaisesRegex(ValueError, "Client protocol stop"),
            ):
                study.verify(case, obs)
            error = next(e["data"] for e in t["events"] if e["kind"] == "error")
            for variant in (
                "verifier failed: " + reason,
                reason + ". A dependency did not finish",
                "repeated worker failure: " + reason,
            ):
                with (
                    patch.dict(t["run"], error=variant),
                    patch.dict(case["result"], detail=f"{t['run']['id']} (failed) — {variant}"),
                    patch.dict(error, message=case["result"]["detail"]),
                    self.assertRaisesRegex(ValueError, "Unconfirmed project"),
                ):
                    study.verify(case, obs)
        study.verify(case, obs)
        with (
            patch.object(obs, "measurements", [("extra", 1)]),
            self.assertRaisesRegex(ValueError, "Unused measurements"),
        ):
            study.verify(case, obs)
        first, last = [e["data"] for e in t["events"] if e["kind"] == "workspace"][-2:]
        with (
            patch.dict(first, result={"error": "different from the actual correction"}),
            self.assertRaisesRegex(ValueError, "Unconfirmed project"),
        ):
            study.verify(case, obs)
        for changes in [dict(command="different"), dict(result={}), dict(role={"kind": "solve"})]:
            with (
                patch.dict(last, **changes),
                self.assertRaisesRegex(ValueError, "Unconfirmed project"),
            ):
                study.verify(case, obs)
        with (
            patch.dict(t, events=[e for e in t["events"] if e["data"] is not last]),
            self.assertRaisesRegex(ValueError, "Unconfirmed project"),
        ):
            study.verify(case, obs)

    def test_planner_limit(self):
        obs, _ = self.observe(True, ['MYRMIA {"read":0,"offset":%d}' % i for i in range(20)])
        with measured_access.metadata(self.server):
            case = study.control.workflow(obs, None, None, None)
        self.assertIsNone(case["trace"]["run"])
        trace = case["trace"]
        self.assertEqual(trace["balance"]["dispatched"], 13)
        self.assertEqual(trace["balance"]["uncommitted"], 3)
        self.assertEqual(sum(e["kind"] == "workspace" for e in trace["events"]), 12)
        study.verify(case, obs)

    def test_writer_limit(self):
        obs, _ = self.observe(
            True, [sim.DRAFT] + ['MYRMIA {"read":0,"find":"room %d"}' % i for i in range(22)]
        )
        with measured_access.metadata(self.server):
            case = study.control.workflow(obs, None, None, None)
        self.assertEqual(case["trace"]["run"]["error"], "Tool loop stopped by run limits")
        trace = case["trace"]
        self.assertEqual(trace["balance"]["dispatched"], 14)
        self.assertEqual(trace["balance"]["uncommitted"], 2)
        self.assertEqual(sum(e["kind"] == "workspace" for e in trace["events"]), 13)
        study.verify(case, obs)
        last = [e["data"] for e in case["trace"]["events"] if e["kind"] == "allowance"][-1]
        last["remaining_s"] = 0
        with self.assertRaisesRegex(ValueError, "Unconfirmed call limit"):
            study.verify(case, obs)

    def test_question_about_error(self):
        obs, _ = self.observe(
            True, [sim.DRAFT, 'MYRMIA {"question":"Stopped after two failed project operations"}']
        )
        with measured_access.metadata(self.server):
            case = study.control.workflow(obs, None, None, None)
        study.verify(case, obs)

    def test_question_and_unexpected_stop(self):
        obs, _ = self.observe(True, [sim.DRAFT, 'MYRMIA {"question":"What context?"}'])
        with measured_access.metadata(self.server):
            case = study.control.workflow(obs, None, None, None)
        study.verify(case, obs)
        case["result"] = {"error": "OSError", "detail": "unknown state"}
        with self.assertRaisesRegex(ValueError, "Client protocol stop"):
            study.verify(case, obs)

    def test_earlier_measurement_conflict(self):
        obs, sample = self.observe(False, ["text"])
        obs.seen[obs.first] = "other"
        case = self.direct(obs, sample)
        self.assertIn("Repeated measurement changed", obs.failure)
        self.assertEqual(obs.sent, [])
        self.assertNotIn("text", case["result"])

    def test_identity_latched(self):
        obs, _ = self.observe(False, [])
        with (
            patch.object(study.probe, "owns_port", return_value=False),
            self.assertRaises(ValueError),
        ):
            obs.check()
        with self.assertRaisesRegex(ValueError, "Stopped trial"):
            obs.check()
        self.assertIn("Service stopped", obs.failure)

    def test_no_rewrite(self):
        obs, sample = self.observe(False, ["wrong"])
        case = self.direct(obs, sample)
        study.verify(case, obs)
        self.assertEqual(case["result"], dict(text="wrong"))

    def test_tool(self):
        obs, sample = self.observe(False, [sim.TOOLS[0], "done"])
        case = self.direct(obs, sample)
        study.verify(case, obs)
        self.assertIn("log.txt", obs.sent[1]["messages"][-1]["content"])

    def test_expired(self):
        obs, _ = self.observe(False, [], expires=-1)
        with self.assertRaises(ValueError):
            obs.check()
        self.assertEqual(obs.sent, [])

    def test_faults(self):
        for fault in ("tokens", "reasoning", "length", "opening", "missing"):
            with self.subTest(fault=fault):
                self.fault = fault
                self.folder = self.folder / fault
                self.folder.mkdir()
                self.server = measured_access.TestServer([], True)
                obs, sample = self.observe(False, ["text"])
                if fault == "opening":
                    obs.first = "bad"
                try:
                    case = self.direct(obs, sample)
                except KeyError:
                    self.assertEqual(fault, "missing")
                    case = {}
                self.assertIsNotNone(obs.failure)
                with self.assertRaisesRegex(ValueError, "Stopped trial"):
                    study.verify(case, obs)
                self.assertEqual(len(obs.sent), int(fault in ("reasoning", "length", "missing")))

    def test_dispatch_refusal_returns_the_reserved_call(self):
        from myrmia import admission

        obs, _ = self.observe(
            True, [sim.DRAFT] + ['MYRMIA {"read":0,"find":"room %d"}' % i for i in range(22)]
        )
        transmit = admission.transmit

        def expire(operation, cutoff, *args, **kwargs):
            if len(obs.sent) == 4:
                cutoff = time.monotonic() - 1
            return transmit(operation, cutoff, *args, **kwargs)

        with measured_access.metadata(self.server), patch.object(admission, "transmit", expire):
            case = study.control.workflow(obs, None, None, None)
        trace = case["trace"]

        def rows(kind):
            return [e["data"] for e in trace["events"] if e["kind"] == kind]

        # Three fast tool samples, followed by one proven non-send.
        last = rows("allowance")[-1]
        self.assertEqual(last["service_class"], "tool")
        self.assertGreaterEqual(last["seconds"], 0.25)
        self.assertEqual(trace["run"]["error"], "Stopped before send at the dispatch deadline")
        (cancelled,) = rows("not_sent")
        self.assertEqual(cancelled["call"], rows("send")[-1]["call"])
        self.assertEqual(len(obs.sent), 4)
        for kind in ("receive", "service"):
            self.assertEqual(len(rows(kind)), 4)
            self.assertNotIn(cancelled["call"], [r["call"] for r in rows(kind)])
        balance = trace["balance"]
        self.assertEqual(balance["dispatched"], 4)
        self.assertEqual(balance["cancelled"], 1)
        self.assertEqual(balance["uncommitted"], 12)
        self.assertEqual(balance["held"], 0)
        self.assertFalse(balance["discrepancies"])
