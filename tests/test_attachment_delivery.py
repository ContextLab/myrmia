"""Reconcile the frozen reports, including failures and separate source paths."""

import json
from copy import deepcopy
from unittest import TestCase

from benchmarks.field_return import delivery, flow, report


def calls(row, kind):
    return report.rows(row["trace"]["events"], kind)


class Delivery(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = delivery.replay()
        cls.records = cls.data["rows"]
        cls.case = cls.data["cases"][2]

    def test_first_attempts(self):
        summary = delivery.summarize(self.data)
        self.assertEqual(
            [k for k, r in self.records.items() if r["passed"]],
            ["A1", "A2", "A4", "A6", "B1", "B4", "B6"],
        )
        t = summary["total"]
        self.assertEqual((t["calls"], t["input_tokens"], t["generated_tokens"]), (61, 90879, 4193))
        self.assertFalse(t["paired_attachment"])
        self.assertEqual(t["attachments"], {"passed": 1, "attempts": 4})
        for row in self.records.values():
            self.assertTrue(all(g["pass"] == row["passed"] for g in row["votes"]))
            self.assertFalse(row["trace"]["balance"]["held"])
            self.assertFalse(row["trace"]["balance"]["discrepancies"])
            self.assertNotIn("response", [e["kind"] for e in row["trace"]["events"]])
            self.assertTrue(
                all(c["payload"]["reasoning_effort"] == "none" for c in calls(row, "send"))
            )

    def test_floor_and_observed_spend(self):
        for key, n, outputs, commands in [("A3", 15, 11, 7), ("B3", 13, 9, 8)]:
            r = self.records[key]
            self.assertFalse(r["files"])
            self.assertEqual(len(r["drafts"]), outputs)
            self.assertEqual(len(delivery.account(r)["command_shaped"]), commands)
            self.assertEqual(
                calls(r, "preview")[0]["estimate"],
                {"sections": 8, "merges": 3, "levels": 2, "minimum": 13},
            )
            self.assertEqual([a["selected"] for a in calls(r, "allocation")], [0, 0])
            self.assertEqual(r["flow"][-1]["spent"], n)
            self.assertIn('"samples":[]', calls(r, "send")[0]["payload"]["messages"][1]["content"])
            self.assertEqual(len({p["passage"]["start"] for p in r["flow"] if p["passage"]}), 8)
            self.assertTrue(all(p["passage"]["message"] == 1 for p in r["flow"] if p["passage"]))
            self.assertTrue(all(c["message"] for step in r["flow"] for c in step["children"]))
            self.assertEqual(
                len([e for e in r["trace"]["run_events"] if e["type"] == "check"]), outputs
            )
            self.assertFalse(any(s["role"]["kind"] == "verify" for s in calls(r, "send")))
        last = calls(self.records["B3"], "send")[-1]["balance"]
        self.assertEqual(
            (last["uncommitted"], last["required"], last["optional"], last["held"]), (3, 3, 0, 0)
        )

    def test_root_download_with_children(self):
        from tests.test_summary_command import GOOD, SummaryCommands

        t = SummaryCommands().run_trial(GOOD)
        publications = [e for e in t["run_events"] if e["type"] == "artifact_published"]
        self.assertEqual(len(publications), 10)
        [root] = report.root_publications(t)
        self.assertEqual(json.loads(root["detail"])["files"], report.published(t))
        self.assertEqual(len(report.published(t)), 1)
        for key in ("A3", "B3"):
            failed = self.records[key]["trace"]
            self.assertFalse(report.root_publications(failed))
            self.assertFalse(report.published(failed))

    def test_command_and_candidate_paths(self):
        row = self.records["B3"]
        for child in row["flow"][-1]["children"]:
            self.assertEqual(row["drafts"][child["path"]], '{"list":0}')
        self.assertFalse(calls(row, "note"))
        self.assertEqual(len(calls(self.records["B4"], "note")), 1)
        b = self.records["B2"]
        self.assertEqual(
            [x["candidate"] for x in b["flow"]],
            [None, None, *[p for p in b["drafts"] for _ in range(2)]],
        )
        self.assertEqual(len(set(b["drafts"].values())), 1)

    def test_independent_source_paths(self):
        r = deepcopy(self.records["A3"])
        root = r["flow"][-1]
        [child] = root["children"]
        self.assertIn("14 crates", r["drafts"][child["path"]])
        msg = calls(r, "send")[-1]["payload"]["messages"][0]
        msg["content"] = msg["content"].replace(r["drafts"][child["path"]], "Incomplete summary")
        altered = flow.link(r, self.case)[-1]
        self.assertIsNone(altered["children"][0]["message"])
        [excerpt] = [e for e in altered["ranked"] if "14 crates" in e["text"]]
        self.assertEqual((excerpt["line"], excerpt["physical_line"]), (965, 967))
        a, b = excerpt["range"]
        self.assertEqual(
            self.case["inputs"]["orchard-log.txt"].encode()[a:b], excerpt["text"].encode()
        )

    def test_reject_drift(self):
        def change(path):
            row = deepcopy(self.records["A3"])
            obj = row
            for k in path[:-1]:
                obj = obj[k]
            obj[path[-1]] = None
            return row

        for key in ("start", "message", "end"):
            row = change(["flow", 1, "passage", key])
            self.assertNotEqual(row["flow"], flow.link(row, self.case))
        row = deepcopy(self.records["A3"])
        task = next(task for task in row["trace"]["tasks"] if task["id"].endswith(":doc-000009"))
        spec = json.loads(task["document"])
        spec["children"].reverse()
        task["document"] = json.dumps(spec)
        self.assertFalse(any(c["message"] for c in flow.link(row, self.case)[8]["children"]))
        row = deepcopy(self.records["A3"])
        version = row["flow"][8]["children"][0]["path"]
        row["drafts"][version] = "Invented answer"
        with self.assertRaises(ValueError):
            flow.link(row, self.case)
        for part in ("prompt", "usage", "verdict", "download", "publication", "source"):
            with (
                self.subTest(part=part),
                self.assertRaises((AssertionError, ValueError, RuntimeError)),
            ):
                data = deepcopy(self.data)
                r = data["rows"]["A2"]
                if part == "prompt":
                    calls(r, "send")[0]["payload"]["messages"][1]["content"] = "other"
                elif part == "usage":
                    calls(r, "receive")[0]["usage"]["total_tokens"] += 1
                elif part == "verdict":
                    r["votes"][0]["pass"] = False
                elif part == "download":
                    r["recovery"]["390"]["downloads"] = {}
                elif part == "publication":
                    data["rows"]["A3"]["files"] = {"pickup.txt": "not delivered"}
                else:
                    data["cases"][2]["inputs"]["orchard-log.txt"] = "missing"
                delivery.check(data)
