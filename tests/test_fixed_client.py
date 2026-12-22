"""No inference. Exercise the observation boundary separately from task quality."""

import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event
import unittest
from unittest.mock import patch

from benchmarks import fixed_client as observer, fixed_pair as pair
from benchmarks.fixed_audit import operations, reconcile, summarize
from benchmarks.paired_recovery import rows
from myrmia import Client, Job
from tests.test_decisions import question
from tests.test_models import reply

GOAL = "What is the opening color?\r\nGive just the color."
PLAN = json.dumps(
    dict(title="Open", instructions="Find the color.", check="Give the right color.", subtasks=[])
)


def receipt(text):
    return dict(
        reply(text),
        model=pair.trial.MODEL,
        usage=dict(prompt_tokens=300, completion_tokens=10, total_tokens=310),
    )


class FirstCall(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for p in (
            patch.dict("os.environ", HOME=tmp.name),
            patch("myrmia.documents._get_json", return_value={}),
            patch.object(Client, "discover", return_value=[pair.trial.MODEL]),
            patch("myrmia.workers.openai_compat._post_json"),
        ):
            self.addCleanup(p.stop)
            self.post = p.start()

    def exercise(self, case, script, goal=GOAL):
        folder = self.root / case
        (folder / "input").mkdir(parents=True)
        (folder / "input/paint.txt").write_bytes(b"Opening color: red")
        (folder / "request.txt").write_bytes(goal.encode())
        self.post.side_effect = list(map(receipt, script))
        observer.observe(folder, dict(pair.OPTIONS, case=case))
        observed = [c.args[1] for c in self.post.call_args_list]
        self.post.reset_mock()
        self.post.side_effect = list(map(receipt, script))
        with Client(folder / "unobserved") as client:
            worker = client.add_worker(**pair.OPTIONS)
            options = (
                dict(project=folder / "input")
                if case == "figure"
                else dict(files={"paint.txt": "Opening color: red"})
            )
            try:
                text = client.ask(goal, worker=worker, sole_model=True, **options)
            except Exception as error:
                outcome = dict(status="exception", type=type(error).__name__, message=str(error))
            else:
                outcome = dict(status="returned", text=text)
            [listing] = client.submissions()
            ref = client.trace(listing["id"])
            if listing["run_id"]:
                run = client.run(listing["run_id"])
                self.assertEqual(
                    [p.read_bytes() for p in run.artifacts()],
                    [
                        (folder / "initial/files" / f).read_bytes()
                        for f in pair.load(folder / "initial/current.json")
                    ],
                )
        self.assertEqual([c.args[1] for c in self.post.call_args_list], observed)
        self.post.reset_mock()
        result = pair.load(folder / "outcome.json")
        actual = {k: result[k] for k in outcome}
        if result.get("type") == "PromptError":
            actual["message"] = actual["message"].replace(
                result["details"]["run_id"], ref["run_id"]
            )
        self.assertEqual(actual, outcome)
        expected = dict(goal=goal, files=observer.inventory(folder / "input"))
        with patch.object(pair, "inputs", return_value=expected):
            check = pair.verify(folder, case, expected)
            self.assertEqual(check["calls"], len(script))
            self.assertFalse(check["late_change"])
        trace = pair.load(folder / "settled.json")
        self.assertEqual(trace, pair.load(folder / "reopened/trace.json"))
        self.assertEqual(trace["status"], ref["status"])
        self.assertEqual(trace["balance"], ref["balance"])
        self.assertEqual(trace["request"]["goal"], goal)
        self.assertEqual(
            pair.load(folder / "reopened/archived.json"), observer.inventory(folder / "input")
        )
        self.assertEqual(
            pair.audit(
                trace,
                pair.load(folder / "reopened/usage.json"),
                pair.load(folder / "setup.json")["worker"],
                goal,
                case,
            ),
            len(script),
        )
        return trace

    def test_answer_and_lookup_error(self):
        one = self.exercise("tram", [PLAN, "red", 'PASS "red"'])
        self.assertEqual(len(one["tasks"]), 1)
        other = self.exercise(
            "figure", [PLAN, 'MYRMIA {"read":99,"offset":0}', "red", 'PASS "red"']
        )
        self.assertIn("Unknown file id", str(rows(other, "workspace")))
        usage = pair.load(self.root / "figure/reopened/usage.json")
        w = pair.load(self.root / "figure/setup.json")["worker"]
        rows(other, "receive")[0]["identity"] = "missing"
        with self.assertRaisesRegex(ValueError, "Identity"):
            pair.audit(other, usage, w, GOAL, "figure")

    def test_cancel_after_deadline(self):
        t = self.exercise("tram", [PLAN, "red", 'PASS "red"'])
        sent = next(e for e in t["events"] if e["kind"] == "send")
        worker = sent["data"]["role"]["worker"]
        sent["ts"] = t["created"] + 601
        with self.assertRaisesRegex(ValueError, "Late dispatch"):
            operations(t, worker)
        t["events"] = [
            sent,
            dict(
                kind="not_sent",
                data=dict(call=sent["data"]["call"], role=sent["data"]["role"], planning=True),
            ),
        ]
        operations(t, worker)

    def test_no_recovery_dispatch(self):
        with Client(self.root / "state") as client:
            worker = client.add_worker(**pair.OPTIONS)
            client.submit_prompt(
                "Tell me about drawing", worker=worker, sole_model=True, plan=False
            )
        with self.assertRaisesRegex(ValueError, "Cannot restart active"):
            observer.reopen(self.root)
        self.assertTrue((self.root / "settled.json").exists())
        self.assertFalse((self.root / "restart").exists())
        self.post.assert_not_called()

    def test_guidance_and_busy_lease(self):
        t = self.exercise("tram", [PLAN, "red", 'PASS "red"'])
        usage = pair.load(self.root / "tram/reopened/usage.json")
        w = pair.load(self.root / "tram/setup.json")["worker"]
        t["segments"].append(dict(kind="guidance"))
        with self.assertRaisesRegex(ValueError, "Intervention"):
            pair.audit(t, usage, w, GOAL, "tram")
        t["segments"].pop()
        t["events"].append(
            dict(
                kind="queue_stop",
                data=dict(
                    error="OccupancyError",
                    reason="Stopped while queued for inference",
                    busy_observations=3,
                    unknown_occupancy=False,
                    idle_confirmed=False,
                ),
            )
        )
        with self.assertRaisesRegex(ValueError, "Incomplete service"):
            pair.audit(t, usage, w, GOAL, "tram")

    def test_no_run(self):
        trace = self.exercise("figure", [], "Read the attached missing.txt. What date?")
        self.assertIsNone(trace["run_id"])
        self.assertEqual(trace["status"], "stopped")

    def test_failed_review_and_evidence(self):
        case = "figure"
        t = self.exercise(case, [PLAN, "red", "NEEDS_TEST"])
        root = self.root / case
        self.assertEqual(pair.load(root / "outcome.json")["type"], "PromptError")
        self.assertEqual(pair.load(root / "initial/current.json"), [])
        self.assertTrue(pair.load(root / "initial/candidates.json"))
        stage = root / "reopened"
        for key in ("manifest", "usage", "current", "candidates", "publications", "snapshot"):
            with self.subTest(key=key), self.assertRaises((TypeError, ValueError)):
                pair.views(
                    t,
                    lambda name: None if name == key else pair.load(stage / (name + ".json")),
                    observer.inventory(stage / "files"),
                )
        for key in (
            "payload",
            "operation",
            "worker",
            "role",
            "order",
            "window",
            "price",
            "budget",
            "deadline",
            "calls",
        ):
            data = deepcopy(t)
            send = rows(data, "send")[0]
            if key == "payload":
                send["payload"] = dict(model=pair.trial.MODEL, omitted="image")
            elif key == "operation":
                rows(data, "service")[0]["operation"] = "helper"
            elif key == "worker":
                data["attempts"][0]["worker_id"] = "other"
            elif key == "role":
                for k in ("send", "receive"):
                    rows(data, k)[0]["role"]["kind"] = "helper"
            elif key == "order":
                events = data["events"]
                i = next(i for i, e in enumerate(events) if e["kind"] == "receive")
                events[i], events[i - 1] = events[i - 1], events[i]
            elif key == "window":
                rows(data, "window")[0]["window"] = 8192
            elif key == "price":
                data["transport_turns"][0]["price"] = 0.10
            elif key == "budget":
                data["run"].update(cloud_budget=0.10, budget_charged=0.10)
            elif key == "deadline":
                data["run"]["deadline"] += 600
            else:
                data["run"]["max_calls"] = 40

            data["balance"] = reconcile(data)
            with self.subTest(key=key), self.assertRaises(ValueError):
                pair.audit(data, summarize(data["events"]), send["role"]["worker"], GOAL, case)

    def series(self, bad=False, crash=False):
        base = self.root / "source"
        out = self.root / "series"
        out.mkdir()

        def inspect(folder, case):
            return dict(goal=GOAL, files=observer.inventory(folder / "input"))

        for case in pair.ORDER:
            folder = base / case
            (folder / "input").mkdir(parents=True)
            (folder / "request.txt").write_bytes(GOAL.encode())
            (folder / "input/paint.txt").write_text("Opening color: red")
        freeze = dict(cases={case: inspect(base / case, case) for case in pair.ORDER})
        observer.save(out, "freeze", freeze)

        def launch(args, *, cwd, **kwargs):
            if crash:
                raise RuntimeError("child")
            replies = list(map(receipt, [PLAN, "red", "NEEDS_TEST"]))
            if bad:
                replies[-1]["model"] = "other"
            self.post.side_effect = replies
            observer.observe(cwd, json.loads(args[-1]))

        def metadata(folder, name):
            if crash and name == "after":
                raise OSError("service")

        with (
            patch.object(pair, "freeze", return_value=freeze),
            patch.object(pair, "inputs", inspect),
            patch.object(pair, "service", metadata),
            patch.object(pair.subprocess, "run", launch),
        ):
            pair.run(base, self.root, out)
            with self.assertRaises(FileExistsError):
                pair.run(base, self.root, out)

    def test_product_error_continues(self):
        self.series()
        results = pair.load(self.root / "series/complete.json")["finished"]
        self.assertEqual([r["status"] for r in results.values()], ["exception"] * 2)

    def test_bad_receipt_stops(self):
        with self.assertRaises(ValueError):
            self.series(bad=True)
        self.assertFalse((self.root / "series/tram").exists())
        self.assertEqual(pair.load(self.root / "series/stop.json")["stage"], "figure/verify")

    def test_preserve_both_errors(self):
        with self.assertRaisesRegex(RuntimeError, "child"):
            self.series(crash=True)
        stop = pair.load(self.root / "series/stop.json")
        self.assertEqual((stop["message"], stop["secondary"]["message"]), ("child", "service"))
        self.assertFalse((self.root / "series/tram").exists())

    def test_pause_and_late_sibling(self):
        gate = Barrier(2)
        release = Event()

        def send(*args, **kwargs):
            position = gate.wait(5)
            if position:
                release.wait(5)
            return receipt(question("permission", f"Group {position}?"))

        self.post.side_effect = send
        (self.root / "input").mkdir()
        with Client(self.root / "state", service_slots=2) as client:
            w = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            try:
                run = client.submit(
                    Job(
                        "List schools and parks",
                        w,
                        "Complete",
                        max_calls=8,
                        subtasks=[
                            dict(goal="List " + k, check="Correct") for k in ("schools", "parks")
                        ],
                    )
                ).wait(6)
                observer.snapshot(client, self.root, "initial")
                first = run.submission_trace()
                self.assertEqual(first["pending"][0]["question"], "Group 0?")
            finally:
                release.set()
        observer.reopen(self.root)
        settled = pair.load(self.root / "settled.json")
        self.assertEqual(settled, pair.load(self.root / "reopened/trace.json"))
        self.assertEqual(settled["pending"], first["pending"])
        self.assertEqual(rows(settled, "limits"), rows(first, "limits"))
        self.assertIn("late", [a["status"] for a in settled["attempts"]])
        self.assertEqual(settled["balance"]["dispatched"], 2)
        self.assertEqual(self.post.call_count, 2)
