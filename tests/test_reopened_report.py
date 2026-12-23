"""Rebuild observed outcomes without resubmitting any requests."""

from unittest import TestCase
from unittest.mock import patch

from benchmarks import reopened_report as report


class Replay(TestCase):
    def test_late_check_cannot_appear_on_an_earlier_turn(self):
        data = report.record()
        row = data["records"]["r1B"]
        trace = row["trace"]
        first = next(e for e in trace["run_events"] if e["type"] == "check")
        first["ts"] = trace["run"]["updated_at"]
        with self.assertRaises(AssertionError):
            report.verify_steps(row, data["versions"]["r1B"])

    def test_whole_batch(self):
        with patch(
            "myrmia.workers.openai_compat._post_json", side_effect=AssertionError("offline")
        ):
            data = report.record()
            count = report.verify(data)
        self.assertEqual(report.PAGE.read_text(), report.render(data))
        self.assertEqual(count, sum(len(v["usage"]["calls"]) for v in data["records"].values()))
        self.assertEqual(len(data["records"]), 24)
        for k, r in data["records"].items():
            trace = r["trace"]
            sends = {s["call"]: s for s in report.rows(trace, "send")}
            for call in data["scores"][k]["medium"]:
                self.assertEqual(k[-1], "B")
                self.assertEqual(sends[call]["payload"]["reasoning_effort"], "medium")
                self.assertEqual(sends[call]["payload"]["max_tokens"], 4096)
            self.assertEqual(set(data["versions"][k]), set(r["drafts"]))
            for ref, v in data["versions"][k].items():
                info = data["scores"][k]["links"][ref]
                self.assertEqual(
                    len(v["votes"]), 2 if info["task"] == trace["run"]["root_task_id"] else 0
                )
                for slot, kind in (
                    (info["version"], "writers"),
                    (info["version"] + "-review", "reviews"),
                ):
                    self.assertEqual(
                        v[kind],
                        [
                            s
                            for s, event in sends.items()
                            if event["role"].get("attempt") == slot
                            and event["role"].get("task") == info["task"]
                        ],
                    )
        self.assertEqual(data, report.record())
        data["draft_votes"].clear()
        if report.record()["draft_votes"]:
            with self.assertRaises(AssertionError):
                report.verify(data)
