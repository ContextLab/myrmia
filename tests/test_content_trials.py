"""The stored comparison must be reproducible without any model access."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.content.audit import evaluate
from examples.content.replay import restore, MANAGEMENT
from examples.content.serve import catalogue, challenge, passages, read_run
from examples.content.trials import SMALL, requests
from examples.content.window import fresh
from examples.content.links import cases


class TrialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = TemporaryDirectory()
        cls.addClassCleanup(root.cleanup)
        cls.folder = Path(root.name) / "recordings"
        restore(cls.folder, MANAGEMENT)
        cls.audit = evaluate(cls.folder)
        cls.runs = {v["name"]: v for v in catalogue(cls.folder)}

    def test_every_case_and_window(self):
        self.assertEqual(len(self.audit), 58)
        self.assertEqual(len({tuple(v["model"]) for v in self.audit.values()}), 1)
        for case in requests():
            key = case["id"]
            full = self.audit["single-" + key]
            managed = self.audit["team-" + key]
            self.assertTrue(full["finished"])
            self.assertEqual(full["input_bytes"], managed["input_bytes"])
            self.assertLess(managed["max_input"], SMALL)
            if key in {"questions", "fresh", "readingguide", "workshop"}:
                self.assertGreater(full["max_input"], SMALL)
                if managed["finished"]:
                    self.assertGreater(managed["read_bytes"], 70000)

    def test_measured_windows_and_reused_controls(self):
        for case in [*requests(), *fresh(), *cases()]:
            key = case["id"]
            full = self.audit["single-" + key]
            bounded = self.audit["window-" + key]
            self.assertEqual(full["input_bytes"], bounded["input_bytes"])
            self.assertLess(bounded["max_input"], SMALL)
            if key in {r["id"] for r in [*fresh(), *cases()]}:
                self.assertGreater(full["max_input"], SMALL)
            if not bounded["finished"]:
                continue
            if full["max_input"] > SMALL:
                self.assertGreater(bounded["excerpt_bytes"], 0)
            else:

                def prompt(prefix):
                    return next(
                        e["prompt"]
                        for e in read_run(self.folder, prefix + key)
                        if e["action"] == "work"
                    )

                self.assertEqual(prompt("single-"), prompt("window-"))

    def test_results_link_to_real_events(self):
        report = challenge(self.folder)
        self.assertCountEqual(
            [t["id"] for t in report["trials"]],
            [r["id"] for r in [*requests(), *fresh(), *cases()]],
        )
        self.assertEqual(set(report["recordings"]), set(self.runs))
        for name, run in self.runs.items():
            events = read_run(self.folder, name)
            steps = run["steps"]
            request = events[steps["goal"] - 1]
            self.assertEqual((request["kind"], request["action"]), ("prompt", "append"))
            self.assertEqual(self.audit[name]["calls"], run["calls"])
            if self.audit[name]["finished"]:
                self.assertEqual(run["result"], events[steps["last"] - 1]["reply"]["text"].strip())
            if "gather" in steps:
                first = steps["gather"] - 1
                texts = passages(self.folder, name, first - 1)
                self.assertTrue(all(text in events[first]["prompt"] for text in texts))

    def test_same_rows_reach_both_link_trials(self):
        for key in ["dispatch", *[c["id"] for c in cases()]]:

            def trial(mode):
                events = read_run(self.folder, mode + "-" + key)
                selected = next(e for e in events if e["action"] == "ranges")
                reply = next(e["reply"] for e in events if e["action"] == "work")
                return selected["links"], reply

            links, a = trial("linked")
            rows, b = trial("focused")
            self.assertTrue(links)
            self.assertEqual(links, rows)
            self.assertEqual(a["request"]["options"], b["request"]["options"])
            self.assertLess(b["input_tokens"], a["input_tokens"])

    def test_unrelated_playback_gets_no_assessment(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "team-gaps.jsonl").write_text(json.dumps(dict(action="append")) + "\n")
            self.assertEqual(challenge(p), dict(trials=[]))
