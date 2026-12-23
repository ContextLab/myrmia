"""The short walkthrough must stay reproducible from the public studies."""

import json
import unittest
from copy import deepcopy

from benchmarks import guided


class Guided(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = guided.build()
        cls.source = guided.line_report.record()

    def test_rebuild(self):
        self.assertEqual(guided.PAGE.read_bytes(), guided.render().encode())
        self.assertEqual(len(self.reader), 45)
        self.assertEqual(sum(len(r["steps"]) for r in self.reader.values()), 139)

    def test_faithful(self):
        writers = guided.handoff_report.record()
        self.assertEqual(len(writers["records"]), 40)
        for key, guide in self.reader.items():
            if key.startswith("writer-"):
                original = key.removeprefix("writer-")
                row = writers["records"][original]
                self.assertEqual(guide["assessment"], writers["scores"][original])
            else:
                study = guided.CASES[key][0].record()
                row = study["records"][key]
                self.assertEqual(guide["assessment"], study["scores"][key])
            self.assertEqual(len(guide["assessment"]["votes"]), 2)
            trace = row["trace"]
            terminal = next(
                json.loads(e["detail"])
                for e in reversed(trace["run_events"])
                if e["type"] == "run_status"
            )
            self.assertEqual(guide["error"], terminal.get("error"))
            self.assertEqual(guide["prompt"], trace["request"]["goal"])
            self.assertEqual(guide["questions"], trace["pending"])
            self.assertEqual(guide["files"], row["files"])
            self.assertEqual(
                guide["intake"] + [e for s in guide["steps"] for e in s["events"]], trace["events"]
            )
            for kind, field in (("send", "send"), ("receive", "reply")):
                self.assertEqual(
                    [e["data"] for e in trace["events"] if e["kind"] == kind],
                    [s[field] for s in guide["steps"]],
                )
            self.assertEqual(
                [
                    e
                    for s in guide["steps"]
                    for e in s["run"]
                    if e["type"]
                    in {
                        "artifact_version",
                        "check",
                        "artifact_published",
                        "blocked",
                        "task_created",
                        "release",
                        "attempt_failed",
                    }
                ],
                [
                    e
                    for e in trace["run_events"]
                    if e["type"]
                    in {
                        "artifact_version",
                        "check",
                        "artifact_published",
                        "blocked",
                        "task_created",
                        "release",
                        "attempt_failed",
                    }
                ],
            )

    def test_writer_records(self):
        data = guided.handoff_report.record()
        for key, row in data["records"].items():
            guide = self.reader["writer-" + key]
            for step in guide["steps"]:
                refs = data["timeline"][key][step["send"]["call"]]["drafts"]
                self.assertEqual(
                    step.get("drafts", {}),
                    {f.split("/", 2)[2]: row["drafts"][f] for f in refs},
                )
        self.assertEqual(self.reader["writer-r5A"]["files"].keys(), {"pilot.txt"})
        self.assertFalse(self.reader["writer-r5A"]["assessment"]["passed"])
        self.assertIn("—", self.reader["writer-r8A"]["attachments"]["photographers.txt"])
        for key in ("r10A", "r10B", "r11B"):
            self.assertEqual(self.reader["writer-" + key]["steps"][-1]["publication"], "root")
        self.assertEqual(self.reader["e3A"]["steps"][-1]["publication"], "staff")
        data["records"]["r10A"]["files"]["response.txt"] = "wrong"
        with self.assertRaisesRegex(ValueError, "delivered text"):
            guided.example("r10A", data, writer=True)

    def test_reject_wrong_turn(self):
        data = guided.handoff_report.record()
        trace = data["records"]["h6B"]["trace"]
        trace["segments"][0]["kind"] = "resume"
        with self.assertRaisesRegex(ValueError, "unattended"):
            guided.example("h6B", data, writer=True)
        trace["segments"][0]["kind"] = "initial"
        trace["pending"].clear()
        with self.assertRaisesRegex(ValueError, "pending question"):
            guided.example("h6B", data, writer=True)
        guided.one(trace["events"], "question")["call"] = "unrelated"
        with self.assertRaisesRegex(ValueError, "question attribution"):
            guided.example("h6B", data, writer=True)

    def test_reject_bad_evidence(self):
        for kind, field in (
            ("receive", "call"),
            ("workspace", "command"),
            ("send", "role"),
            ("service", "call"),
        ):
            with self.subTest(kind=kind):
                data = deepcopy(self.source)
                events = data["records"]["r2A"]["trace"]["events"]
                guided.one([next(e for e in events if e["kind"] == kind)], kind)[field] = "mismatch"
                with self.assertRaises(ValueError):
                    guided.example("r2A", data)
        data = deepcopy(self.source)
        data["records"]["r2A"]["files"]["carousel.txt"] = "wrong"
        with self.assertRaisesRegex(ValueError, "delivered text"):
            guided.example("r2A", data)

    def test_wrong_child(self):
        data = guided.route_report.record()
        events = data["records"]["e3A"]["trace"]["run_events"]
        checks = [e for e in events if e["type"] == "check"]
        checks[1]["task_id"] = checks[0]["task_id"]
        with self.assertRaisesRegex(ValueError, "task or attempt"):
            guided.example("e3A", data)

    def test_write_receipt(self):
        data = guided.assignment_report.record()
        events = data["records"]["theater"]["trace"]["events"]
        receipt = next(e for e in events if e["kind"] == "tool_result")
        receipt["data"]["write"]["sha256"] = "mismatch"
        with self.assertRaisesRegex(ValueError, "write mismatch"):
            guided.example("theater", data)
