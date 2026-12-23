"""The short walkthrough must stay reproducible from the public studies."""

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
        self.assertEqual(sum(len(r["steps"]) for r in self.reader.values()), 24)

    def test_faithful(self):
        for key, (module, _, _) in guided.CASES.items():
            row = module.record()["records"][key]
            trace = row["trace"]
            guide = self.reader[key]
            self.assertEqual(guide["prompt"], trace["request"]["goal"])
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
                    }
                ],
            )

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
