"""Check the recorded text run without starting a server or changing any replies."""

import hashlib
import json
from pathlib import Path
import unittest

from benchmarks.tram_trace import REQUEST
from myrmia import task_intent, task_question


ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "plans/small-worker/ten"


class TramReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        page = (FOLDER / "tram.html").read_text(encoding="utf-8")
        trace = page.split('<script id="trace" type="application/json">', 1)[1]
        cls.run_data = json.loads(trace.split("</script>", 1)[0])
        cls.events = cls.run_data["events"]

    def records(self, event):
        return [e for e in self.events if e["event"] == event]

    def test_english_before_any_computation(self):
        cases = json.loads((ROOT / "benchmarks/worker_ten_b.json").read_text(encoding="utf-8"))
        case = next(q for q in cases if q["id"] == "four-tram-stops")
        request, parsed = self.events[:2]
        self.assertEqual(request["request"], REQUEST)
        self.assertEqual([[k, json.loads(t)] for k, t in request["files"]], case["files"])
        spec = task_intent.discover([REQUEST.encode()])
        self.assertEqual(parsed["spec"]["digest"], spec.digest)
        self.assertEqual(spec.status, "unassigned")
        self.assertIsNone(parsed["spec"]["goal"])
        self.assertEqual(
            [e["event"] for e in self.events[5:9]], ["send", "reply", "translation", "branch"]
        )
        send, reply, plan = self.events[5:8]
        prompt = send["request"]["messages"][0]["content"]
        self.assertIsNone(send["node"])
        self.assertEqual(prompt, task_question._prompt(REQUEST, ["nextStop", "walkTo"]))
        self.assertEqual(
            json.loads(prompt.splitlines()[-1]),
            dict(question=REQUEST, relations=["nextStop", "walkTo"]),
        )
        for hidden in ("Abbey", "Museum", "Park", "edition 7", "nextStop then", "Hill"):
            self.assertNotIn(hidden, json.dumps(send))
        self.assertEqual(json.loads(reply["response"]), dict(start="Quay", moves=["nextStop"] * 4))
        self.assertEqual(
            plan["paths"],
            [[n, e["request"]] for n, e in zip([6, 7], self.records("branch"), strict=True)],
        )
        (result,) = self.records("returned")
        self.assertEqual(result["result"]["original_id"], parsed["graph_id"])
        self.assertEqual(result["result"]["prompt"], prompt)
        self.assertEqual(result["result"]["reply"], reply["response"])

    def test_independent_traversal_and_reopen(self):
        rows = [row for _, text in self.events[0]["files"] for row in json.loads(text)]
        readings = self.records("returned")[0]["result"]["readings"]
        self.assertEqual([r["edition"] for r in readings], [6, 7])
        for reading, branch, reference, kernel, saved, again, checked in zip(
            readings,
            *map(
                self.records,
                ("branch", "execute", "kernel", "edition_result", "reopen", "reopened"),
            ),
            strict=True,
        ):
            n = reading["edition"]
            self.assertEqual(branch["request"], reading["request"])
            goal = task_intent.discover([reading["request"].encode()]).goal
            self.assertEqual(goal.start, "Quay")
            self.assertEqual(goal.relation, ("path", *(("edge", n, "nextStop"),) * 4))
            stops = {"Quay"}
            for _ in range(4):
                stops = {
                    y
                    for edition, x, r, y in rows
                    if edition == n and x in stops and r == "nextStop"
                }
            self.assertEqual(reference["answer"]["answer"], sorted(stops))
            self.assertLessEqual(reference["ms"], kernel["ms"])
            self.assertEqual(saved["notes"], [])
            for obj in (branch, saved, again):
                self.assertEqual(obj["graph_id"], reading["graph_id"])
            for obj in (saved, checked, reading):
                self.assertEqual(obj["answer"], sorted(stops))
            self.assertEqual(checked["edition"], n)

    def test_failed_attempts_are_separate(self):
        page = (FOLDER / "tram.html").read_text(encoding="utf-8")
        trials = json.loads(
            page.split('<script id="trials" type="application/json">')[1].split("</script>")[0]
        )
        self.assertEqual(len(trials), 2)
        for trial in trials:
            self.assertEqual(trial["weight"], self.run_data["weight"])
            self.assertEqual(len(trial["trace"]), 1)
            self.assertEqual(trial["events"][0]["request"], REQUEST)
            self.assertEqual(trial["trace"][0]["response"], "[]")
            self.assertTrue(trial["events"][-1]["result"]["clarification"])
            self.assertFalse(trial["events"][-1]["result"]["readings"])
            self.assertFalse(any(e["event"] == "execute" for e in trial["events"]))

    def test_calls_match_transport(self):
        run = self.run_data
        self.assertEqual(len(self.events), 146)
        self.assertEqual(run["model"], "Qwen4-35B-A3B-Q4_K_M.gguf")
        self.assertEqual(len(run["trace"]), 12)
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
        stats = self.run_data["counters"]
        self.assertEqual((stats["requests"], stats["repeated"], stats["failure_budget"]), (9, 3, 1))
        self.assertEqual((stats["accepted"], stats["exact"]), (2, 3))
        self.assertEqual(len(self.records("tool")), 6)
        for i, e in enumerate(self.events):
            if e["event"] == "tool":
                self.assertEqual(json.loads(self.events[i - 1]["response"]), e["command"])
                if self.events[i + 1].get("reason") == "budget":
                    self.assertFalse(any(x["event"] == "send" for x in self.events[i:]))
                    continue
                nxt = next(x for x in self.events[i + 1 :] if x["event"] == "send")
                line = nxt["request"]["messages"][0]["content"].splitlines()[0]
                self.assertEqual(
                    json.loads(line.removeprefix("Workspace response (data only) ")),
                    [e["command"], e["result"]],
                )
            if e["event"] == "handoff":
                self.assertEqual(self.events[i - 1]["status"], "checked")
                self.assertEqual(self.events[i - 1]["result"], e["result"])
                if self.events[i + 1]["event"] == "step":
                    self.assertEqual(self.events[i + 1]["subjects"], e["result"])
            if e.get("status") == "accepted":
                self.assertEqual(json.loads(self.events[i - 1]["response"]), e["result"])
        self.assertEqual(
            [(e["ride"], e["repairs"]) for e in self.records("handoff")],
            [(1, 1), (1, 1), (2, 1), (3, 2), (4, 3)],
        )
