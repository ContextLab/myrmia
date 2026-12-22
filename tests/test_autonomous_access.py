from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from benchmarks.spending import autonomous_access as study, measured_access, scripted_access as sim


class Trial(unittest.TestCase):
    def setUp(self):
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

    def test_planner_limit(self):
        obs, _ = self.observe(True, [sim.TOOLS[0]] * 20)
        with measured_access.metadata(self.server):
            case = study.control.workflow(obs, None, None, None)
        self.assertIsNone(case["trace"]["run"])
        study.verify(case, obs)

    def test_writer_limit(self):
        obs, _ = self.observe(True, [sim.DRAFT] + [sim.TOOLS[0]] * 22)
        with measured_access.metadata(self.server):
            case = study.control.workflow(obs, None, None, None)
        self.assertEqual(case["trace"]["run"]["error"], "Tool loop stopped by run limits")
        study.verify(case, obs)
        last = [e["data"] for e in case["trace"]["events"] if e["kind"] == "allowance"][-1]
        last["remaining_s"] = 0
        with self.assertRaisesRegex(ValueError, "Unconfirmed call limit"):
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
