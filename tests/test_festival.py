"""The festival collector exercises the public attachment path, no live requests."""

from contextlib import contextmanager, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks.long_papers import festival
from benchmarks.field_return.report import record
from myrmia import planning
from tests.test_capacity_trial import ANSWER, cap, fake
from tests.test_models import reply


@contextmanager
def rehearsal(root, *, interrupt=False, read_pages=False, case=festival.CASE):
    @contextmanager
    def isolated(folder):
        with fake(folder) as server:
            yield server

    arm = cap.run_arm

    def run_one(server, path, packet, key):
        if read_pages and key != "D":
            offsets = iter(range(0, 16530, 1024))

            def read(*args, **kwargs):
                value = reply('MYRMIA {"read":0,"offset":%d}' % next(offsets))
                value["choices"][0]["message"]["role"] = "assistant"
                return dict(
                    value,
                    model=cap.trial.MODEL,
                    done=True,
                    usage=dict(prompt_tokens=120, completion_tokens=10, total_tokens=130),
                )

            with patch.object(cap.smoke.adapter, "_post_json", side_effect=read):
                return arm(server, path, packet, key)
        result = arm(server, path, packet, key)
        if interrupt and key == "D":
            raise ValueError("Direct interrupted")
        return result

    def command(*args):
        return {"--porcelain": "", "HEAD:myrmia": case.product, "HEAD": "test"}[args[-1]]

    with (
        patch.object(festival, "ROOT", root),
        patch.object(cap.service, "isolated", isolated),
        patch.object(cap, "run_arm", run_one),
        patch.object(cap.trial, "command", command),
        patch.object(
            cap.service,
            "resources",
            return_value=dict(memory=90, disk=80 * 2**30, unwired=60 * 2**30),
        ),
        redirect_stdout(StringIO()),
    ):
        yield


class Festival(TestCase):
    def test_closed(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "festival"
            folder = root / "series"
            with rehearsal(root):
                festival.run()
                with self.assertRaisesRegex(ValueError, "Attempt exists"):
                    festival.run()
            data = festival.report(folder)
            self.assertEqual(data, festival.report(folder))
            self.assertFalse(data["stopped"])
            self.assertEqual("".join(data["arms"]), "ADP")
            for entry in data["arms"].values():
                self.assertEqual(entry["state"], "closed")
                self.assertEqual(entry["reply"], cap.trial.digest(ANSWER.encode()))
            blind = cap.read(root / "blind.json")
            self.assertEqual(list(blind["replies"].values()), [ANSWER])
            html = (root / "walkthrough.html").read_text()
            self.assertNotIn("QASPER training", html)
            self.assertIn("Festival desk", html)
            self.assertEqual(set(record(html)), {"0-A", "0-P", "0-D"})
            for k in "AP":
                tr = cap.read(folder / "0" / k / "capture.json")["trace"]
                self.assertEqual(tr["request"]["goal"], blind["prompt"])
                self.assertEqual(
                    tr["files"][0]["sha256"], cap.trial.digest(blind["attachment"].encode())
                )
                self.assertEqual(data["arms"][k]["assignment"], [0])
                self.assertNotIn(blind["key"], str(tr))
            msg = cap.read(folder / "0/D/capture.json")["record"]["payload"]["messages"]
            self.assertEqual(
                msg, [dict(role="user", content=blind["prompt"] + "\n\n" + blind["attachment"])]
            )
            (folder / "0/P/capture.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "Changed series"):
                festival.report(folder)

    def test_planner_failure_and_continued_collection(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "festival"
            with rehearsal(root, read_pages=True):
                festival.run()
            data = festival.report(root / "series")
            self.assertFalse(data["stopped"])
            self.assertEqual(data["arms"]["D"]["eligible"], True)
            for k in ("A", "P"):
                row = data["arms"][k]
                self.assertEqual(row["state"], "closed")
                self.assertFalse(row["eligible"])
                self.assertEqual(row["status"], "planning_stop")
                self.assertEqual((row["calls"], row["remaining"]), (11, 5))
                self.assertEqual(row["assignment"], [])
            folder = root / "series/0/A"
            capture = cap.read(folder / "capture.json")
            trace = capture["trace"]
            self.assertEqual(len([e for e in trace["events"] if e["kind"] == "workspace"]), 10)
            sends = [
                e["data"]["payload"]["messages"] for e in trace["events"] if e["kind"] == "send"
            ]
            self.assertIn(planning.TREE_PLAN, sends[0][0]["content"])
            self.assertIn(planning.FINAL_PLAN, sends[-1][0]["content"])
            self.assertNotIn(planning.TREE_PLAN, sends[-1][0]["content"])
            original = cap.read(folder / "wire.json")

            def audit(data, wire=original):
                cap.smoke.audit(
                    data,
                    wire,
                    cap.controls.ENDPOINT,
                    festival.assignment()[1],
                    paragraph_labels=False,
                )

            audit(capture)
            for field, value in (("returned", "forged"), ("usd", 1), ("error", "PromptError")):
                with self.assertRaises(ValueError):
                    audit(dict(capture, **{field: value}))
            for change in ("publication", "price", "failure", "stop", "call", "task"):
                damaged = deepcopy(capture)
                t = damaged["trace"]
                if change == "publication":
                    t["result_manifest"]["publication"] = {"file": "forged"}
                elif change == "price":
                    next(e for e in t["events"] if e["kind"] == "selected")["data"][
                        "est_cost_per_call"
                    ] = 0.1
                elif change == "failure":
                    t["events"][-1]["data"]["message"] = "Other failure"
                elif change == "stop":
                    t["events"][-3]["data"]["call"] = "other"
                elif change == "task":
                    t["tasks"].append({"id": "other"})
                else:
                    t["events"].pop(-4)
                with self.assertRaises(ValueError, msg=change):
                    audit(damaged)
            for wire in (
                original[:-1],
                original + [original[-2], original[-1]],
                original[:-1] + [dict(original[-1], model="other")],
            ):
                with self.assertRaises(ValueError):
                    audit(capture, wire)
            with self.assertRaisesRegex(ValueError, "Different interruption"):
                (root / "series/stop.json").write_text("{}")
                festival.diagnostic(root / "series")

    def test_unexpected_planning_error_blocks_the_next_assignment(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "festival"
            collect = cap.collect

            def altered(server, folder, source, key):
                collect(server, folder, source, key)
                path = folder / "capture.json"
                record = cap.read(path)
                record["trace"]["events"][-1]["data"]["message"] = "Unrelated ValueError"
                path.write_text(json.dumps(record))

            with (
                rehearsal(root, read_pages=True),
                patch.object(cap, "collect", altered),
                self.assertRaisesRegex(ValueError, "Unexpected planning error"),
            ):
                festival.run()
            data = festival.report(root / "series")
            self.assertTrue(data["stopped"])
            self.assertEqual(data["arms"]["D"]["state"], "unstarted")
            self.assertFalse(cap.read(root / "blind.json")["replies"])

    def test_interruption(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "festival"
            with (
                rehearsal(root, interrupt=True),
                self.assertRaisesRegex(ValueError, "Direct interrupted"),
            ):
                festival.run()
            data = festival.report(root / "series")
            self.assertTrue(data["stopped"])
            self.assertEqual(
                [a["state"] for a in data["arms"].values()], ["closed", "interrupted", "unstarted"]
            )
            self.assertEqual(set(record((root / "walkthrough.html").read_text())), {"0-A"})
