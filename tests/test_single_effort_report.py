"""Public evidence checks without model access."""

from unittest import TestCase
from unittest.mock import patch
import json

from benchmarks import single_effort_report as report
from benchmarks.single_effort import ROOT, runner, service, trial


class Report(TestCase):
    def test_full_reconstruction(self):
        with patch.object(service, "request", side_effect=AssertionError("offline")):
            cases = report.guide()
        self.assertEqual(report.render(cases), (ROOT / "walkthrough.html").read_text())
        data = runner.load(ROOT / "observations.json")
        self.assertEqual(list(cases), data["order"])
        self.assertIn("absent from the output", cases["05-good-B"]["reason"])
        self.assertEqual(sum(bool(c["reason"]) for c in cases.values()), 16)
        for i, (key, c) in enumerate(cases.items()):
            self.assertEqual(bool(c["reason"]), c["status"] == "unresolved")
            self.assertEqual(cases[c["mate"]]["mate"], key)
            self.assertEqual(c["following"], data["order"][i + 1] if i + 1 < len(cases) else None)
            draft, writer, stop, live = c["steps"]
            self.assertEqual(live["payload"]["messages"], stop["payload"]["messages"])
            self.assertEqual(json.loads(live["wire"]), live["payload"])
            self.assertEqual(trial.digest(live["wire"].encode()), data["wire"][key])
            self.assertEqual(live["reply"], data["replies"][key]["reply"])
            self.assertEqual(
                live["payload"]["reasoning_effort"], "medium" if key[-1] in "BD" else "none"
            )
            self.assertEqual(live["payload"]["max_tokens"], 4096)
            self.assertEqual(len(c["votes"]), 2 if c["status"] == "reject" else 0)
            self.assertEqual(
                [s["role"] for s in c["steps"]], ["draft", "solve", "verify", "verify"]
            )
            self.assertFalse(any(s["payload"].get("tools") for s in c["steps"]))
            self.assertEqual(
                [f["path"] for f in live["samples"]], [f["path"] for f in stop["samples"]]
            )
            self.assertTrue(writer["reply"] in live["payload"]["messages"][0]["content"])
