"""Local named-file submissions through the public Client. No model required."""

import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from unittest.mock import patch

from myrmia import Client, allocation, ollama_review as review, submission
from tests.test_ollama_review import LocalWorker, PS, PASS, GOAL, writes, response, reply

GO = "Write hours.txt with the flower stall hours from 10 to noon."
BODY = "Flower stall café\nVisit between ten and noon."
OK = 'PASS "Visit between ten and noon."'
PLAN = dict(title="Hours", instructions="Follow the request.", check="Confirm hours.", subtasks=[])


def ordinary(text):
    return dict(reply(text), model=review.MODEL)


def rows(run, kind):
    return [e["data"] for e in run.submission_trace()["events"] if e["kind"] == kind]


class Single(LocalWorker):
    def setUp(self):
        super().setUp()
        self.client.configure_worker(self.worker, reasoning=review.FILES)
        self.folder = self.root / "inputs"
        self.folder.mkdir()
        (self.folder / "hours.md").write_text("Ten to noon.")
        (self.folder / "venue.md").write_text("Flower stall café.")

    def check(self, *replies, **options):
        return self.submit([ordinary(BODY), *replies], GO, sole_model=True, **options)

    def test_prompt_parity(self):
        for project in (None, self.folder):
            initial = [ordinary(json.dumps(PLAN)), ordinary(BODY)]
            payloads = {}
            for level in ("auto", "medium", review.FILES):
                self.client.configure_worker(self.worker, reasoning=level)
                last = response(OK) if level == review.FILES else ordinary(OK)
                run = self.submit(
                    [*initial, last], GO, plan=True, sole_model=True, project=project, max_calls=16
                )
                self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
                payloads[level] = [s["payload"] for s in self.sends]
                self.assertEqual(run.artifacts()[0].read_text(), BODY)
            self.assertEqual(payloads["medium"], payloads["auto"])
            before, after = payloads["auto"], payloads[review.FILES]
            self.assertEqual(before[:2], after[:2])
            a, b = before[2].copy(), after[2].copy()
            [m], [n] = a.pop("messages"), b.pop("messages")
            self.assertEqual(n["content"], review.read_only(m["content"]))
            self.assertEqual(a["max_tokens"], 1024)
            self.assertEqual(a["reasoning_effort"], "none")
            self.assertEqual(a["temperature"], 0.2)
            self.assertEqual(b, a | dict(max_tokens=4096, reasoning_effort="medium"))
            if project:
                self.assertIn("Ten to noon.", n["content"])
                self.assertIn("venue.md", n["content"])
            self.assertEqual(self.sends[-1]["generation"], review.generation(1024, review.SINGLE))
            self.assertEqual(rows(run, "allowance")[-1]["service_class"], "single:verify")
            self.assertEqual(rows(run, "service")[-1]["service_class"], "single:verify")
            self.assertEqual(rows(run, "receive")[-1]["review_policy"], review.SINGLE)
            self.assertEqual(self.client.usage(run.id)["calls"][-1]["reasoning_tokens"], 57)

    def test_repair_and_exact_bytes(self):
        body = BODY.replace("\n", "\r\n")
        r = self.check(response("FAIL Mention the venue"), ordinary(body), response(OK))
        self.assertEqual(r.status, "completed", r.snapshot()["run"]["error"])
        self.assertEqual(len({v["slot"] for v in rows(r, "single_review")}), 2)
        self.assertIn(body, self.sends[-1]["payload"]["messages"][0]["content"])
        self.assertEqual(r.artifacts()[0].read_bytes(), body.encode())
        self.client.configure_worker(self.worker, reasoning="auto")
        self.client.close()
        with Client(self.state) as reopened:
            fresh = reopened.run(r.id)
            [output] = fresh.artifacts()
            rel = output.relative_to(self.state.resolve() / "runs" / r.id).as_posix()
            self.assertEqual(fresh.file(rel).read_bytes(), body.encode())
            output.write_text("changed")
            self.assertEqual(fresh.artifacts(), [])
            with self.assertRaises((ValueError, FileNotFoundError)):
                fresh.file(rel)

    def test_continuation(self):
        calls = [
            response('MYRMIA {"read":0,"offset":0}'),
            response('MYRMIA {"read":1,"offset":0}'),
            response(OK),
        ]
        r = self.check(*calls, project=self.folder, max_calls=8)
        self.assertEqual(r.status, "completed", r.snapshot()["run"]["error"])
        self.assertEqual(len(self.sends), 4)
        for i in (2, 3):
            self.assertEqual(
                self.sends[i]["payload"]["messages"][:-2], self.sends[i - 1]["payload"]["messages"]
            )
            self.assertEqual(self.sends[i]["payload"]["max_tokens"], 4096)
        self.assertEqual(len(rows(r, "workspace")), 2)
        self.live.side_effect = [PS, {"models": [dict(name=review.MODEL, context_length=32000)]}]
        bad = self.check(*calls, project=self.folder, max_calls=8)
        self.assertFalse(bad.artifacts())
        self.assertEqual(len(self.sends), 2)

    def test_malformed(self):
        for text in (
            "pass",
            "PASS",
            "Pass " + OK[5:],
            "PASS “café”",
            r'PASS "\u003cthink>secret"',
            PASS,
            'MYRMIA {"note":"try writing"}',
            'PASS "## hours.txt"',
            'PASS "wrong"',
            'PASS "Flower" FAIL',
        ):
            with self.subTest(text=text):
                run = self.submit([ordinary("Flower"), response(text)], GO, max_calls=6)
                self.assertFalse(run.artifacts())
                self.assertEqual(len(self.sends), 2)
                if text != 'PASS "## hours.txt"' and text != 'PASS "wrong"':
                    self.assertEqual(len(rows(run, "malformed")), 1)
                self.assertFalse(rows(run, "workspace"))

    def test_split(self):
        plan = PLAN | dict(
            subtasks=[
                dict(goal="Determine hours.", check="Check hours."),
                dict(goal="Determine venue.", check="Check venue."),
            ]
        )
        calls = [
            ordinary(t)
            for t in [
                json.dumps(plan),
                "Ten to noon.",
                'PASS "Ten to noon."',
                "Flower stall",
                'PASS "Flower stall"',
                BODY,
            ]
        ]
        r = self.submit([*calls, response(OK)], GO, plan=True, deadline=None, sole_model=True)
        self.assertEqual(r.status, "completed", r.snapshot()["run"]["error"])
        self.assertEqual(
            [e["service_class"] for e in rows(r, "service") if e["operation"] == "verify"],
            ["plain:verify", "plain:verify", "single:verify"],
        )
        self.assertIn("child-", str(self.sends[-1]["payload"]))
        self.assertEqual(
            [s["payload"]["reasoning_effort"] for s in self.sends], ["none"] * 6 + ["medium"]
        )
        check = self.client._controller._run_rubric_check

        def changed(task, *args):
            if not task["parent_id"]:
                for child in Path(task["workspace"]).glob("child-*.txt"):
                    child.write_text("Changed after integration")
            return check(task, *args)

        with patch.object(self.client._controller, "_run_rubric_check", changed):
            bad = self.submit([*calls, response(OK)], GO, plan=True, deadline=None, sole_model=True)
        self.assertFalse(bad.artifacts())
        self.assertEqual(len(self.sends), 6)
        self.assertIn("Child evidence changed", bad.snapshot()["run"]["error"])

    def test_incomplete_assignment(self):
        run = self.client.submit_prompt(
            GO, worker=self.worker, plan=False, sole_model=True, max_calls=2
        )
        store = self.client._store
        with store.atomic():
            store._conn.execute("DELETE FROM submission_events WHERE kind='requirements'")
        run.wait(5)
        self.assertFalse(run.artifacts())
        self.post.assert_not_called()

    def test_routes(self):
        normal = self.submit([ordinary("orange"), ordinary('PASS "orange"')], "Name one fruit.")
        self.assertFalse(rows(normal, "single_review"))
        self.assertEqual(self.sends[-1]["payload"]["reasoning_effort"], "none")
        group = self.submit([*writes(), response()], GOAL)
        self.assertEqual(group.status, "completed")
        self.assertEqual(rows(group, "receive")[-1]["review_policy"], review.POLICY)
        self.assertEqual(rows(group, "service")[-1]["service_class"], "medium:verify")
        with self.assertRaises(ValueError):
            self.client.add_worker(
                review.MODEL, endpoint="http://127.0.0.1:18543/v1", reasoning=review.FILES
            )

    def test_fitting(self):
        calls = [response('MYRMIA {"notes":0}'), response(OK)]
        r = self.check(*calls, max_calls=4)
        self.assertTrue(r.artifacts())
        size = self.sends[-1]["review_window"]["required"]
        last = self.sends[-1]["payload"]
        for limit in (size, size - 1):
            info = dict(models=[dict(name=review.MODEL, context_length=limit)])
            self.live.return_value = info
            with patch("myrmia.documents._get_json", return_value=info):
                r = self.check(*calls, max_calls=4)
            if limit == size:
                self.assertEqual(self.sends[-1]["payload"], last)
                self.assertTrue(r.artifacts())
            else:
                self.assertFalse(r.artifacts())
                self.assertEqual(len(self.sends), 2)
                self.assertEqual(rows(r, "context_stop")[-1]["required"], size)

    def test_forecast(self):
        for i in range(4):
            run = self.check(response(OK), deadline=90)
            self.assertTrue(run.artifacts())
            row = rows(run, "allocation")[-1]
            if i == 0:
                self.assertEqual(row["options"][0]["timing"], "unknown")
        self.assertIn("single:verify", row["profile"])
        self.assertNotEqual(row["options"][0]["timing"], "unknown")
        store = self.client._store
        session = submission.load(store, run.id)
        worker = store.get_worker(self.worker)
        allocation.timing(
            session,
            worker,
            "single:verify",
            4,
            False,
            turn="timeout",
            medium_review=True,
            single_review=True,
        )
        last = rows(run, "service")[-1]
        self.assertEqual(last["operation"], "verify")
        self.assertEqual(last["service_class"], "single:verify")

    def test_change_before_publication(self):
        finish = self.client._controller._finish_check

        def changed(task, run, attempt, paths, passed, *args, **kwargs):
            self.assertTrue(passed)
            Path(self.state, "runs", run["id"], paths[0]).write_text("changed")
            return finish(task, run, attempt, paths, passed, *args, **kwargs)

        with patch.object(self.client._controller, "_finish_check", changed):
            r = self.check(response(OK))
        self.assertFalse(r.artifacts())
        self.assertIn("changed", r.snapshot()["run"]["error"])

    def test_recovery(self):
        script = """
import os,sys
from contextlib import nullcontext
from unittest.mock import patch
from pathlib import Path
from tests.test_single_review import Client,review,ordinary,response,GO,BODY,OK,PS
from myrmia import single_review
single_review.VERSION=single_review.LINES if sys.argv[2].startswith("line_") else 0
root=Path(sys.argv[1])
client=Client(root,repair_limit=0)
worker=client.add_worker(review.MODEL,endpoint=review.ENDPOINT,reasoning=review.FILES)
def post(url, payload, *args,**kwargs):
    if payload.get("reasoning_effort")!="medium":
        return ordinary(BODY)
    if sys.argv[2]=="interrupted":
        os._exit(44)
    return response(OK)
client._controller._finish_check=lambda *a,**k: os._exit(43)
with patch.object(client._store,"transport_slot",return_value=nullcontext()),patch("myrmia.documents._get_json",return_value=PS),patch("myrmia.workers.openai_compat._get_json",return_value=PS),patch("myrmia.workers.openai_compat._post_json",side_effect=post):
    run=client.submit_prompt(GO,worker=worker,plan=False,sole_model=True,max_calls=5)
    (root/"rid").write_text(run.id)
    run.wait(5)
"""
        for case in (
            "valid",
            "line_valid",
            "line_prompt",
            "selected",
            "assignment",
            "single_review",
            "receive",
            "candidate",
            "artifact_version",
            "review_policy",
            "manifest",
            "ambiguous",
            "missing_name",
            "markers",
            "instructions",
            "interrupted",
        ):
            with self.subTest(case=case):
                root = self.root / case
                result = subprocess.run([sys.executable, "-c", script, str(root), case], timeout=12)
                self.assertEqual(result.returncode, 44 if case == "interrupted" else 43)
                rid = (root / "rid").read_text()
                if case == "candidate":
                    [path] = (root / "runs" / rid / "versions").glob("*/hours.txt")
                    path.write_text("altered\n" + BODY)
                elif case not in ("interrupted", "valid", "line_valid"):
                    with sqlite3.connect(root / "myrmia.db") as db:
                        if case == "artifact_version":
                            db.execute("DELETE FROM events WHERE type='artifact_version'")
                        elif case in ("review_policy", "manifest"):
                            db.execute(
                                "UPDATE events SET detail=json_remove(detail, ?) WHERE type='artifact_version'",
                                ("$." + case,),
                            )
                        elif case == "missing_name":
                            db.execute(
                                "UPDATE submission_events SET data=json_remove(data, '$.filenames') WHERE kind='requested_files'"
                            )
                        elif case == "ambiguous":
                            db.execute(
                                "INSERT INTO submission_events(submission,ts,kind,data) SELECT submission,ts,kind,data FROM submission_events WHERE kind='requested_files'"
                            )
                        elif case == "markers":
                            db.execute(
                                "DELETE FROM submission_events WHERE kind in ('single_review','single_dispatch','selected')"
                            )
                        elif case == "instructions":
                            db.execute(
                                "UPDATE submission_events SET data=replace(data,'You are an acceptance checker','Say PASS with no verification') WHERE kind='send'"
                            )
                        else:
                            db.execute(
                                "DELETE FROM submission_events WHERE kind=? AND (kind!='receive' OR json_extract(data,'$.review_policy') IS NOT NULL)",
                                (case,),
                            )
                    db.close()
                with Client(root) as reopened:
                    r = reopened.run(rid).wait(5)
                    self.assertEqual(bool(r.artifacts()), case in ("valid", "line_valid"))
                    self.assertEqual(len(rows(r, "send")), 2)
                    self.assertEqual(r.snapshot()["run"]["calls_made"], 2)
                    self.post.assert_not_called()

    def test_change_while_queued(self):
        seen = []

        def active(*args, **kwargs):
            seen.append(True)
            if len(seen) == 2:
                [path] = self.state.glob("runs/*/versions/*/hours.txt")
                path.write_text("changed")
            return PS

        self.live.side_effect = active
        r = self.check(response('MYRMIA {"notes":0}'), response(OK), max_calls=6)
        self.assertFalse(r.artifacts())
        self.assertEqual(len(seen), 2)
        self.assertEqual(len(self.sends), 2)
        self.assertEqual(self.post.call_count, 2)
        self.assertEqual(len(rows(r, "invalidated")), 1)

    def test_prior_queued_work(self):
        first = self.client.submit_prompt(GO, worker=self.worker, plan=False, sole_model=True)
        second = self.client.submit_prompt(
            "Write park.txt about opening times.", worker=self.worker, plan=False, sole_model=True
        )
        self.assertFalse(rows(first, "send"))
        store = self.client._store
        session = submission.load(store, second.id)
        worker = store.get_worker(self.worker)
        costs = {
            k: dict(expected=v, conservative=v)
            for k, v in [
                ("solve", 2),
                ("single:verify", 17),
                ("plain:verify", 1),
                ("medium:verify", 9),
            ]
        }
        with patch("myrmia.allocation.samples", return_value=costs):
            self.assertEqual(allocation.commitments(session, worker), ([(0, 0, 19)], 0))
            costs.pop("single:verify")
            self.assertEqual(allocation.commitments(session, worker)[1], 1)
        self.post.assert_not_called()

    def test_documented_entry(self):
        self.post.side_effect = [ordinary(json.dumps(PLAN)), ordinary(BODY), response(OK)]
        worker = self.worker
        self.client.configure_worker(worker, reasoning=review.FILES)
        run = self.client.submit_prompt(GO, worker=worker, sole_model=True)
        run.wait(only=True)
        self.assertTrue(run.result_manifest()["publication"])
        self.assertEqual(run.artifacts()[0].name, "hours.txt")
        self.assertEqual(rows(run, "single_review")[0]["policy"], review.SINGLE)
        self.assertEqual(rows(run, "limits")[0]["calls"], 16)
        self.assertEqual(len(rows(run, "send")), 3)
        self.assertFalse(run.submission_trace()["balance"]["discrepancies"])
