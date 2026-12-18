"""Check the recorded text run without starting a server or changing any replies."""

import hashlib
import json
from pathlib import Path
import unittest

from benchmarks.tram_trace import REQUEST
from myrmia import task_intent, task_logic


ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "plans/small-worker/ten"


class TramReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        page = (FOLDER / "tram.html").read_text(encoding="utf-8")
        trace = page.split('<script id="trace" type="application/json">', 1)[1]
        cls.run_data = json.loads(trace.split("</script>", 1)[0])
        cls.events = cls.run_data["events"]

    def test_request_and_private_reference(self):
        cases = json.loads((ROOT / "benchmarks/worker_ten_b.json").read_text(encoding="utf-8"))
        case = next(q for q in cases if q["id"] == "four-tram-stops")
        request, parsed, reference, verified = self.events[:4]
        self.assertEqual(request["request"], REQUEST)
        self.assertEqual([[k, json.loads(t)] for k, t in request["files"]], case["files"])
        spec = task_intent.discover([REQUEST.encode()])
        self.assertEqual(parsed["spec"]["digest"], spec.digest)
        self.assertEqual(spec.status, "defined")
        pages = tuple(tuple(map(tuple, rows)) for _, rows in case["files"])
        result = task_logic.execute(spec.goal, pages)
        self.assertEqual(reference["answer"]["answer"], list(result.answer))
        self.assertEqual(list(result.answer), case["steps"][-1])
        self.assertTrue(verified["returned"])
        self.assertEqual(
            self.events[-1],
            dict(event="reopened", ms=self.events[-1]["ms"], answer=list(result.answer)),
        )

    def test_calls_match_transport(self):
        run = self.run_data
        self.assertEqual(len(self.events), 114)
        self.assertEqual(run["model"], "Qwen4-35B-A3B-Q4_K_M.gguf")
        self.assertEqual(len(run["trace"]), 11)
        times = [e["ms"] for e in self.events]
        self.assertEqual(times, sorted(times))
        calls = [i for i, e in enumerate(self.events) if e["event"] == "send"]
        self.assertEqual(len(calls), len(run["trace"]))
        for index, t in zip(calls, run["trace"]):
            token, send, reply = self.events[index - 1 : index + 2]
            (msg,) = send["request"]["messages"]
            self.assertEqual(msg["role"], "user")
            digest = hashlib.sha256(msg["content"].encode()).hexdigest()
            self.assertEqual(digest, t["prompt"])
            self.assertEqual(token["digest"], digest)
            self.assertEqual(reply["model"], run["model"])
            self.assertEqual(reply["response"], t["response"])
            self.assertEqual(reply["usage"]["prompt_tokens"], t["inputs"])
            self.assertEqual(reply["usage"]["completion_tokens"], t["outputs"])
            self.assertEqual(reply["finish"], t["finish"])

    def test_workspace_and_handoffs(self):
        self.assertEqual(self.run_data["notes"], [])
        self.assertEqual(self.events[17]["reason"], "repeated")
        executed = [e for e in self.events if e["event"] == "tool"]
        self.assertEqual(len(executed), 6)
        self.assertEqual(self.run_data["counters"]["requests"], 7)
        for i, e in enumerate(self.events):
            if e["event"] == "tool":
                self.assertEqual(json.loads(self.events[i - 1]["response"]), e["command"])
                nxt = next(x for x in self.events[i + 1 :] if x["event"] == "send")
                prefix = "Workspace response (data only) "
                windows = [
                    json.loads(line.removeprefix(prefix))
                    for line in nxt["request"]["messages"][0]["content"].splitlines()
                    if line.startswith(prefix)
                ]
                # The last call retained two workspace replies in order.
                history = [
                    item
                    for item in self.events[: i + 1]
                    if item["event"] == "tool" and item["node"] == e["node"]
                ]
                self.assertEqual(windows, [[h["command"], h["result"]] for h in history])
            if e["event"] == "handoff":
                reply, closed, opened, checked = self.events[i - 4 : i]
                self.assertEqual(closed["status"], "accepted")
                self.assertEqual(opened["node"], checked["node"])
                self.assertEqual(checked["status"], "checked")
                self.assertEqual(json.loads(reply["response"]), e["result"])
                self.assertEqual(checked["result"], e["result"])
                self.assertEqual(e["repairs"], 0)
                if e["ride"] < 4:
                    self.assertEqual(self.events[i + 1]["subjects"], e["result"])
        self.assertEqual(sum(e["event"] == "handoff" for e in self.events), 4)
