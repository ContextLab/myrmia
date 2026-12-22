"""Public submission, grouped review, cost and delivery with local transport doubles."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client, file_sets, ollama_review as review
from tests.test_file_sets import tool
from tests.test_models import reply

FILES = {"report.md": "some text", "results.csv": "item,count"}
GOAL = "Write report.md and results.csv."
PASS = "PASS " + json.dumps(FILES)
PRIVATE = "hidden analysis sentinel"
PS = {"models": [dict(name=review.MODEL, context_length=32768)]}


def response(content=PASS):
    data = reply(content)
    data["model"] = review.MODEL
    data["usage"] = dict(
        prompt_tokens=120,
        completion_tokens=97,
        total_tokens=217,
        prompt_tokens_details=dict(cached_tokens=10),
        reasoning_tokens=57,
    )
    data["choices"][0]["message"].update(role="assistant", reasoning=PRIVATE)
    return data


def writes(files=FILES):
    return [reply(tools=[tool(k, k, v) for k, v in files.items()]), reply(None)]


class Checks(unittest.TestCase):
    def setUp(self):
        offline = patch.dict(os.environ, MYRMIA_OPENJEV="off")
        offline.start()
        self.addCleanup(offline.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = self.root / "state"
        self.client = Client(self.state)
        self.addCleanup(self.client.close)
        self.post = self.mock("myrmia.workers.openai_compat._post_json")
        self.live = self.mock("myrmia.workers.openai_compat._get_json")
        self.live.return_value = PS
        self.mock("myrmia.documents._get_json").return_value = PS
        self.worker = self.client.add_worker(
            review.MODEL, endpoint=review.ENDPOINT, reasoning="medium"
        )

    def mock(self, name):
        p = patch(name)
        self.addCleanup(p.stop)
        return p.start()

    def submit(self, replies, goal=GOAL, **options):
        self.post.side_effect = replies
        args = dict(plan=False, max_calls=len(replies), worker=self.worker)
        run = self.client.submit_prompt(goal, **(args | options)).wait(6)
        trace = run.submission_trace()
        self.assertNotIn(PRIVATE, json.dumps(trace))
        self.assertEqual(trace["balance"]["discrepancies"], [])
        self.sends = [e["data"] for e in trace["events"] if e["kind"] == "send"]
        return run

    def test_review(self):
        r = self.submit([*writes(), response()])
        self.assertEqual(r.status, "completed", r.snapshot()["run"]["error"])
        self.assertEqual(len(r.artifacts()), 2)
        self.assertEqual(
            [s["payload"]["reasoning_effort"] for s in self.sends], ["none", "none", "medium"]
        )
        self.assertEqual(self.sends[-1]["payload"]["max_tokens"], 4096)
        self.assertEqual(self.sends[-1]["generation"], review.generation(1024))
        last = self.client.usage(r.id)["calls"][-1]
        self.assertEqual(
            (last["generated_tokens"], last["reasoning_tokens"], last["other_generated_tokens"]),
            (97, 57, 40),
        )
        self.client.configure_worker(self.worker, reasoning="none")
        task = self.client._store.get_task(r.snapshot()["run"]["root_task_id"])
        slot = self.sends[-1]["role"]["attempt"]
        self.assertTrue(file_sets.review_verdict(self.client._store, task, slot, PASS)[0])
        with self.assertRaises(ValueError):
            file_sets.review_verdict(self.client._store, task, slot, PASS + " ")
        r = self.submit([*writes(), reply(PASS)])
        self.assertEqual(r.status, "completed")
        self.assertEqual(self.sends[-1]["payload"]["reasoning_effort"], "none")

    def test_repair_and_nested(self):
        r = self.submit([*writes(), response("FAIL Wrong label"), *writes(), response()])
        self.assertEqual(r.status, "completed", r.snapshot()["run"]["error"])
        self.assertEqual([s["turn"] for s in self.sends if "generation" in s], [1, 1])
        files = {"nested/report.md": "some text"}
        r = self.submit(
            [*writes(files), response("PASS " + json.dumps(files))], "Write nested/report.md."
        )
        self.assertEqual(r.status, "completed", r.snapshot()["run"]["error"])
        self.assertEqual(self.sends[-1]["payload"]["reasoning_effort"], "medium")

    def test_project_reads(self):
        folder = self.root / "project"
        folder.mkdir()
        (folder / "source.txt").write_text("the evidence")
        r = self.submit(
            [*writes(), response('MYRMIA {"read":0,"offset":0}'), response()], project=folder
        )
        self.assertEqual(r.status, "completed", r.snapshot()["run"]["error"])
        self.assertEqual(self.live.call_count, 2)
        self.assertIn("the evidence", str(self.sends[-1]["payload"]))
        self.assertEqual([s["payload"]["max_tokens"] for s in self.sends[-2:]], [4096, 4096])

    def test_bad_reply(self):
        broken = response()
        broken["choices"][0]["message"]["reasoning"] = ""
        broken["usage"]["extra"] = PRIVATE
        r = self.submit([*writes(), broken])
        self.assertFalse(r.artifacts())
        self.assertEqual(len(self.sends), 3)
        self.client.close()
        with Client(self.state) as client:
            self.assertEqual(client.usage(r.id)["calls"][-1]["generated_tokens"], 97)
            self.assertFalse(client.run(r.id).artifacts())

    def test_worker_settings(self):
        with self.assertRaises(ValueError):
            self.client.configure_worker(self.worker, reasoning="high")
        for name, endpoint in [
            ("qwen4:other", review.ENDPOINT),
            (review.MODEL, "http://127.0.0.1:18543/v1"),
        ]:
            with self.assertRaises(ValueError):
                self.client.add_worker(name, endpoint=endpoint, reasoning="medium")
        with patch.dict(os.environ, MYRMIA_API_ENDPOINT=review.ENDPOINT, MYRMIA_API_KEY=PRIVATE):
            with self.assertRaises(ValueError):
                self.client.configure_worker(self.worker, reasoning="medium")

    def test_context_is_fresh(self):
        for invalid in [{}, {"models": [dict(name=review.MODEL, context_length=4096)]}]:
            self.live.return_value = invalid
            r = self.submit([*writes(), response()])
            self.assertFalse(r.artifacts())
            self.assertEqual(len(self.sends), 2)
            self.assertEqual(r.snapshot()["run"]["calls_made"], 2)

    def test_validation(self):
        for text in (
            'MYRMIA {"read":1,"read":2}',
            'MYRMIA {"note":"x"}',
            'MYRMIA {"notes":0,"read":0}',
            r'MYRMIA {"read":0,"find":"\u003cthink>"}',
            "<analysis>abc",
            "<|channel|>abc",
            "",
        ):
            with self.assertRaises(ValueError):
                review.sanitized(response(text))
        for field, value in [("reasoning", None), ("tool_calls", [{}]), ("refusal", "no")]:
            data = response()
            data["choices"][0]["message"][field] = value
            with self.assertRaises(ValueError):
                review.sanitized(data)
        for fields in [
            dict(completion_tokens_details=dict(reasoning_tokens=56)),
            dict(total_tokens=90),
            dict(reasoning_tokens=0),
        ]:
            data = response()
            data["usage"].update(fields)
            with self.assertRaises(ValueError):
                review.sanitized(data)

    def test_fronted_paths(self):
        goal = "Read source.txt. Save two plain text files. In left.txt, give the last word. In right.txt, tell me the same word."
        check = "Both entries must be identical."
        values = {"left.txt": "AMBER", "right.txt": "AMBER"}
        folder = self.root / "project"
        folder.mkdir()
        ids = []
        for large in (False, True):
            self.post.reset_mock()
            source = ("x" * 6000 + " " if large else "") + "AMBER"
            (folder / "source.txt").write_text(source)
            kwargs = dict(project=folder, plan=True, check=check)
            with self.assertRaises(ValueError):
                self.submit([], goal, max_calls=2 + large, **kwargs)
            self.assertFalse(self.post.called)
            run = self.submit(
                [
                    *([reply('MYRMIA {"read":0,"offset":5500}')] if large else []),
                    *writes(values),
                    response("PASS " + json.dumps(values)),
                ],
                goal,
                **kwargs,
            )
            self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
            self.assertEqual(len(self.sends), 3 + large)
            for turn in [self.sends[0], self.sends[-1]]:
                msg = "\n".join(m["content"] for m in turn["payload"]["messages"])
                self.assertIn(goal, msg)
                self.assertIn(check, msg)
            self.assertEqual((folder / "source.txt").read_text(), source)
            ids.append(run.id)
        self.client.close()
        with Client(self.state) as client:
            for rid in ids:
                self.assertEqual(
                    {p.name: p.read_bytes() for p in client.run(rid).artifacts()},
                    {n: v.encode() for n, v in values.items()},
                )

    def test_fronted_source_only(self):
        for goal in (
            "In log.txt, tell me the first word.",
            "Please explain whether I should save the report and put a note in notes/notes.txt.",
            "Do not extract a name and put a note in notes/notes.txt.",
            "Please tell me if I should extract the dates and put them into reports/example.csv.",
            "Read both attachments. In the second file named log.txt, tell me who signed.",
        ):
            run = self.submit(
                [reply("AMBER"), reply('PASS "AMBER"')],
                goal,
                files={"log.txt": "AMBER", "other.txt": "unrelated"},
            )
            self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
            self.assertFalse(any("tools" in s["payload"] for s in self.sends))

    def test_fronted_conflicts(self):
        for goal in [
            "Write two files. In LOG.txt, give the total. In summary.md, list the details.",
            "Write a summary in a.md with a copy to b.md or c.md.",
            "Write a note in a.md or put a note in b.md.",
            "Draft a note in a.md or put a note in b.md.",
            "Draft a note in a.md or save a copy to b.md.",
            "Draft a note in a.md or write b.md.",
            "Draft a note in a.md, then put a note in ../b.md.",
            "Save a summary in report.md and the changes to ../edited.txt.",
            "Write a note in a.md and b.md and draft a note in ../c.md.",
            "Write a note in a.md and a copy to b.md and draft a note in ../c.md.",
            "Draft a note in a.md and then put a note in ../b.md.",
            "Write a note in a.md, and then put a note in ../b.md.",
            "Write a note in a.md with a new file named ../unsafe.md containing the totals.",
            "Draft a note in a.md or put the dates into b.csv.",
            "Put the dates into out.csv. Do not put the dates into out.csv.",
            'Put the dates into "one or two.csv". Do not put the dates into "one or two.csv".',
            "Put the dates into out.csv. Only put the dates into different.csv.",
            "Draft a note in a.md and put a note in ../b.md.",
            "Write a note in a.md and put a note in ../b.md.",
            "Draft a summary in report.md and an appendix saved as ../bad.csv.",
            "Put a note in out.md with an appendix saved as ../bad.csv.",
            "Draft a note in out.md with an appendix saved as ../bad.csv.",
            "Draft a summary in report.md and a workbook.",
            "Write two files. In a.txt, list all guests. In ../unsafe.csv, list dates if known.",
            "Draft a note in out.md. Never put a note in out.md.",
            "Draft a note in out.md. Only put a note in other.md.",
            "Draft a note in a.md and b.md. Do not draft a note in b.md.",
            "Write a summary in a.md with a table as ../unsafe.csv.",
            "Extract the dates into out.txt or into report.txt.",
            "The new file should be named a.md or called b.md.",
            "Write two files. In one.txt or two.txt, give the total. In summary.md, list dates.",
            "Write two files. In ../bad.txt, give the total. In summary.md, list dates.",
            "Write two files. In é.txt, give the total. In e\u0301.txt, list dates.",
        ]:
            with self.subTest(goal=goal), self.assertRaises(ValueError):
                self.submit([], goal, files={"log.txt": "AMBER"}, max_calls=5)
            self.post.assert_not_called()

    def test_print_order_intake(self):
        case = Path(__file__).resolve().parents[1] / "plans/allocation/third-queued-results/case"
        goal = (case / "request.txt").read_text()
        source = (case / "project/paper.csv").read_text()
        values = {"order.csv": "stock,packs", "handoff.md": "Example receipt"}
        with self.assertRaises(ValueError):
            self.submit([], goal, max_calls=2, plan=True, project=case / "project")
        self.assertFalse(self.post.called)
        run = self.submit(
            [*writes(values), response("PASS " + json.dumps(values))],
            goal,
            plan=True,
            project=case / "project",
        )
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        self.assertEqual([p.name for p in run.artifacts()], list(values))
        self.assertEqual(
            [s["payload"]["reasoning_effort"] for s in self.sends], ["none", "none", "medium"]
        )
        for s in self.sends:
            messages = s["payload"]["messages"]
            self.assertTrue(any(goal in m["content"] for m in messages))
            self.assertTrue(any(json.dumps(source) in m["content"] for m in messages))
        self.client.close()
        with Client(self.state) as client:
            self.assertEqual(
                [p.read_text() for p in client.run(run.id).artifacts()], list(values.values())
            )

    def test_distinct_changes(self):
        folder = self.root / "project"
        folder.mkdir()
        (folder / "input.md").write_text("Originaal")
        for goal in (
            "Fix the spelling in input.md. Write a separate memo in out.md.",
            'Fix input.md. Write a note in "a and b.md".',
        ):
            with (
                self.subTest(goal=goal),
                self.assertRaisesRegex(ValueError, "separate project change"),
            ):
                self.submit([], goal, project=folder, max_calls=3)
        self.assertFalse(self.post.called)

    def test_source_and_alternative(self):
        folder = self.root / "project"
        (folder / "docs").mkdir(parents=True)
        src = folder / "docs/Café note.md"
        src.write_text("Original")
        for goal in (
            'Write a note in "docs/cafe\u0301 note.md".',
            'Save order.csv. Write a note in "docs/CAFÉ note.md".',
            "Write a note in handoff.md or report.md.",
            "Write a note in a.md or in b.md.",
            "Write a note in a.md, or b.md.",
            "Write a note in a.md, b.md, or c.md.",
            "Write a note in a.md and b.md or c.md.",
            'Write a note in "first note.md" or "second note.md".',
        ):
            with self.subTest(goal=goal), self.assertRaisesRegex(ValueError, "Choose"):
                self.submit([], goal, project=folder, max_calls=4)
        self.assertFalse(self.post.called)
        self.assertEqual(src.read_text(), "Original")
        (folder / "input.csv").write_text("sample")
        run = self.submit(
            [dict(reply("one"), model=review.MODEL), dict(reply("PASS"), model=review.MODEL)],
            "Write a summary for each row in input.csv as summary.md.",
            project=folder,
        )
        self.assertEqual([p.name for p in run.artifacts()], ["summary.md"])

    def test_medium_shared_read_error(self):
        run = self.submit(
            [*writes(), response('MYRMIA {"read":999}'), response()], shared_pool=True
        )
        self.assertFalse(run.artifacts())
        self.assertEqual(len(self.sends), 3)

    def test_unknown_read(self):
        for command in ('MYRMIA {"read":999}', 'MYRMIA {"notes":-1}'):
            run = self.submit([*writes(), response(command), response()])
            self.assertFalse(run.artifacts())
            self.assertEqual(len(self.sends), 3)
            pages = [
                e["data"] for e in run.submission_trace()["events"] if e["kind"] == "workspace"
            ]
            if "read" in command:
                self.assertIn("error", pages[-1]["result"])
            else:
                self.assertEqual(pages, [])
        self.assertTrue(review.check_text('MYRMIA {"read":0,"cells":true}'))
        self.assertTrue(review.check_text('MYRMIA {"outline":0,"cells":true}'))
        run = self.submit([*writes(), response('MYRMIA {"notes":0}'), response()])
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])

    def test_count_and_finish_guards(self):
        for change in ({"function_call": {}}, {"tool_calls": {}}, {"finish_reason": "length"}):
            r = response()
            r["choices"][0]["message"].update(change)
            with self.assertRaises(ValueError):
                review.sanitized(r)
        for change in (
            {"native_finish": "length"},
            {"usage": dict(prompt_tokens=999999, completion_tokens=100, total_tokens=1000099)},
            {"usage": dict(prompt_tokens=100, completion_tokens=1, total_tokens=101)},
        ):
            with self.assertRaises(ValueError):
                review.sanitized(response() | change)
        with self.assertRaises(ValueError):
            review.check_text(r'PASS {"report.md":"\u003cthink>hidden"}')
        with self.assertRaises(ValueError):
            review.active(
                lambda *a, **k: dict(
                    models=[dict(name=review.MODEL, model="other", context_length=32768)]
                ),
                1,
            )

    def test_live_capacity_boundary(self):
        # First measure the complete submitted review. Then vary only the window.
        r = self.submit([*writes(), response()])
        limit = self.sends[-1]["review_window"]["required"]
        first = self.sends[-1]["payload"]
        for size in [limit, limit - 1]:
            service = dict(models=[dict(name=review.MODEL, context_length=size)])
            self.live.return_value = service
            with patch("myrmia.documents._get_json", return_value=service):
                r = self.submit([*writes(), response()])
            self.assertEqual(bool(r.artifacts()), size == limit)
            if size == limit:
                self.assertEqual(self.sends[-1]["payload"], first)
            else:
                self.assertEqual(len(self.sends), 2)
        self.live.side_effect = [PS, {}]
        r = self.submit([*writes(), response('MYRMIA {"notes":0}'), response()])
        self.assertEqual(len(self.sends), 3)
        self.assertFalse(r.artifacts())

    def test_original_and_medium_cost_classes(self):
        for _ in range(4):
            r = self.submit([*writes(), response()], deadline=60)
        trace = r.submission_trace()
        rows = [e["data"] for e in trace["events"] if e["kind"] == "allocation"]
        self.assertIn("medium:verify", rows[-1]["profile"])
        self.assertNotEqual(rows[-1]["options"][0]["timing"], "unknown")
        self.assertEqual(
            [e["data"]["service_class"] for e in trace["events"] if e["kind"] == "allowance"][-1],
            "medium:verify",
        )

    def test_split(self):
        plan = dict(
            title="Report",
            instructions="Keep both views aligned.",
            check="Check totals.",
            subtasks=[
                dict(goal="Determine total count.", check="Check count."),
                dict(goal="Determine labels.", check="Check labels."),
            ],
        )
        r = self.submit(
            [
                reply(json.dumps(plan)),
                reply("some text"),
                reply('PASS "some text"'),
                reply("item,count"),
                reply('PASS "item,count"'),
                *writes(),
                response(),
            ],
            plan=True,
            deadline=None,
        )
        self.assertEqual(r.status, "completed", r.snapshot()["run"]["error"])
        checks = [
            s["payload"]["reasoning_effort"] for s in self.sends if s["role"]["kind"] == "verify"
        ]
        self.assertEqual(checks, ["none", "none", "medium"])
        rows = [
            e["data"]["service_class"]
            for e in r.submission_trace()["events"]
            if e["kind"] == "service" and e["data"]["operation"] == "verify"
        ]
        self.assertEqual(rows, ["plain:verify", "plain:verify", "medium:verify"])

    def test_restart(self):
        import subprocess
        import sys
        import sqlite3

        script = """
import os,sys
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch
from tests.test_ollama_review import Client,review,writes,response,PS,GOAL
root=Path(sys.argv[1])
client=Client(root,repair_limit=0)
worker=client.add_worker(review.MODEL, endpoint=review.ENDPOINT,reasoning="medium")
client._controller._finish_check=lambda *a,**k: os._exit(43)
with patch.object(client._store,"transport_slot",return_value=nullcontext()),patch("myrmia.documents._get_json",return_value=PS),patch("myrmia.workers.openai_compat._get_json",return_value=PS),patch("myrmia.workers.openai_compat._post_json",side_effect=[*writes(),response()]):
    run=client.submit_prompt(GOAL,worker=worker,plan=False,max_calls=3)
    (root/"rid").write_text(run.id)
    run.wait(5)
"""
        for valid in (True, False):
            root = self.root / str(valid)
            result = subprocess.run([sys.executable, "-c", script, str(root)], timeout=12)
            self.assertEqual(result.returncode, 43)
            if not valid:
                with sqlite3.connect(root / "myrmia.db") as db:
                    db.execute(
                        "DELETE FROM submission_events WHERE kind='receive' AND json_extract(data,'$.review_policy') IS NOT NULL"
                    )
                db.close()
            with Client(root) as reopened:
                r = reopened.run((root / "rid").read_text()).wait(5)
                self.assertEqual(bool(r.artifacts()), valid)
            self.post.assert_not_called()

    def test_warm_planner(self):
        from unittest.mock import patch

        plan = reply(
            json.dumps(dict(title="Totals", instructions="Report", check="Both files", subtasks=[]))
        )
        self.client._store.service_slots = 2
        observations = {
            k: dict(expected=0.2, conservative=0.3)
            for k in ("draft", "plan", "write", "ack", "solve", "medium:verify", "plain:verify")
        }
        with patch("myrmia.allocation.samples", return_value=observations):
            r = self.submit([plan, *writes(), response()], plan=True, deadline=120)
        self.assertEqual(r.status, "completed", r.snapshot()["run"]["error"])
        self.assertEqual(len(self.sends), 4)

    def test_request_parity(self):
        first = self.submit([*writes(), response()])
        self.assertEqual(first.status, "completed")
        medium = [s["payload"] for s in self.sends]
        self.client.configure_worker(self.worker, reasoning="auto")
        second = self.submit([*writes(), reply(PASS)])
        self.assertEqual(second.status, "completed")
        ordinary = [s["payload"] for s in self.sends]
        self.assertEqual(medium[:2], ordinary[:2])
        for key in ("model", "temperature", "stream"):
            self.assertEqual(medium[-1][key], ordinary[-1][key])
        for group in (medium, ordinary):
            self.assertIn(GOAL, group[-1]["messages"][0]["content"])
            self.assertIn(
                file_sets.review_prompt({k: v.encode() for k, v in FILES.items()}),
                group[-1]["messages"][0]["content"],
            )
