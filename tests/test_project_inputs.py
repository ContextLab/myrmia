"""Exercise public intake and the actual worker transport with offline responses."""

import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from myrmia import Client, PromptError
from myrmia import project
from tests.test_models import reply

PLAN = json.dumps(
    dict(title="Compare", instructions="Compare the sources", check="Check both", subtasks=[])
)


def nested_outputs(client, worker, folder, post):
    from myrmia import Job

    results = {"a/main.py": "FIRST", "b/main.py": "SECOND"}
    tools = []
    for name, content in results.items():
        (folder / name).parent.mkdir(parents=True)
        (folder / name).write_text("original")
        args = json.dumps(dict(path=name, content=content))
        tools.append(
            dict(id=name, type="function", function=dict(name="write_file", arguments=args))
        )
    post.side_effect = [reply(tools=tools), reply(None), reply('PASS "FIRST" "SECOND"')]
    run = client.submit(
        Job(
            "Edit a/main.py and b/main.py. Change the former to FIRST and the latter to SECOND.",
            worker,
            "Check both paths and values.",
            project=folder,
            max_calls=3,
        )
    ).wait(5)
    return run, results


class ProjectTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name) / "state"
        self.root = Path(tmp.name) / "source"
        for folder in ("a", "b"):
            (self.root / folder).mkdir(parents=True)
            (self.root / folder / "notes").write_bytes(
                b"x" * 17000 + folder.encode() + b" ending\r\n"
            )
        (self.root / "sample.bin").write_bytes(b"\xff\x00\x03")
        self.client = Client(self.state, repair_limit=0)
        self.addCleanup(self.client.close)
        self.worker = self.client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
        for target in ("myrmia.workers.openai_compat._post_json", "myrmia.documents._get_json"):
            p = patch(target)
            self.addCleanup(p.stop)
            if target.endswith("_post_json"):
                self.post = p.start()
            else:
                self.get = p.start()
                self.get.return_value = dict(
                    model_alias="mock", default_generation_settings=dict(n_ctx=32768)
                )

    def ask(self, **kw):
        return self.client.ask(" Compare both sources.\r\n", worker=self.worker, **kw)

    def trace(self):
        return self.client.trace(self.client.submissions()[0]["id"])

    def test_invalid_job_intake(self):
        from myrmia import Job

        for action in (self.client.preview, self.client.submit):
            for inputs in (dict(project=self.root), dict(files={"sample.txt": "ORIGINAL"})):
                job = Job(
                    "Return letter",
                    self.worker,
                    "letter",
                    instructions="Keep the first one",
                    max_calls=1.5,
                    **inputs,
                )
                with self.assertRaises(ValueError) as exc:
                    action(job)
                trace = self.client.trace(exc.exception.submission_id)
                self.assertEqual(trace["request"]["options"]["max_calls"], 1.5)
                self.assertEqual(trace["request"]["options"]["check"], "letter")
                self.assertEqual(trace["request"]["options"]["instructions"], job.instructions)
                self.assertEqual(len(trace["files"]), 3 if job.project else 1)
                self.assertEqual(trace["status"], "stopped")
                self.assertFalse(trace["run"])
        self.post.assert_not_called()

    def test_rejected_route_preserves_attachments(self):
        ids = []
        for goal, inputs in (
            ("Write report.md and results.csv.", dict(project=self.root, max_calls=2)),
            ("Build a single HTML page from the attached data.", dict(project=self.root)),
            ("What was charged?", dict(files={"charge.txt": "$2"}, max_calls=1)),
        ):
            with self.assertRaises(ValueError) as stopped:
                self.client.submit_prompt(goal, worker=self.worker, **inputs)
            ids.append(stopped.exception.submission_id)
        self.client.close()
        with Client(self.state) as client:
            for sid in ids:
                self.assertEqual(client.trace(sid)["status"], "stopped")
            for sid in ids[:2]:
                for name in ("a/notes", "b/notes", "sample.bin"):
                    self.assertEqual(client.original(sid, name), (self.root / name).read_bytes())
            self.assertEqual(client.original(ids[2], "charge.txt"), b"$2")
        self.post.assert_not_called()

    def test_project_reopens_after_original_changes(self):
        self.post.side_effect = [
            reply(PLAN),
            reply('MYRMIA {"read":1,"offset":17000}'),
            reply('MYRMIA {"read":2,"offset":17000}'),
            reply("result"),
            reply("PASS"),
        ]
        self.assertEqual(self.ask(project=self.root), "result")
        trace = self.trace()
        self.assertEqual(trace["request"]["goal"], " Compare both sources.\r\n")
        self.assertEqual(len(trace["files"]), 3)
        run = self.client.run(trace["run_id"])
        self.assertEqual(run.submission_trace()["id"], trace["id"])
        self.assertEqual(run.artifacts()[0].read_text(), "result")
        self.client.close()
        with Client(self.state) as client:
            for f in trace["files"]:
                source = self.root / f["path"]
                raw = source.read_bytes()
                source.unlink()
                self.assertEqual(client.original(run.id, f["path"]), raw)
            with self.assertRaises(ValueError):
                client.original(run.id, "../other")

    def test_source_line_endings(self):
        goal = "Is the last line of sample.txt terminated with CRLF or LF?"
        source = "x" * 2600 + "TAIL\r\n"
        self.post.side_effect = [reply("CRLF"), reply("PASS")]
        run = self.client.submit_prompt(
            goal, worker=self.worker, files={"sample.txt": source}, plan=False, max_calls=2
        ).wait(5)
        self.assertEqual(run.status, "completed")
        for call in self.post.call_args_list:
            self.assertIn(source, call.args[1]["messages"][-1]["content"])
        self.post.reset_mock()
        self.post.side_effect = lambda *a, **kw: reply(
            "PASS" if "acceptance checker" in str(a) else "CRLF"
        )
        run = self.client.submit_prompt(
            goal, worker=self.worker, files={"sample.txt": source * 14}, plan=False, max_calls=16
        ).wait(8)
        excerpts = [
            call.args[1]["messages"][-1]["content"]
            for call in self.post.call_args_list
            if "<source>" in str(call)
        ]
        self.assertTrue(any("TAIL\r\n" in text for text in excerpts))

    def test_document_goals_keep_late_questions(self):
        from myrmia import documents

        source = self.root / "a" / "notes"
        goal = "Background. " * 65 + "What challenge did the reviewer raise?"
        check = "Details. " * 28 + "Include the public response."
        tree = documents.build(
            [source], self.client._store.get_worker(self.worker), goal, check, self.root
        )
        self.assertGreater(len(tree["tasks"]), 1)
        for node in tree["tasks"]:
            self.assertIn(goal, node["goal"])
            self.assertIn(check, node["goal"])

    def test_claim_history_and_final_draft(self):
        self.post.side_effect = [reply(PLAN), reply("result"), reply("PASS")]
        self.assertEqual(self.ask(files={"a": "facts"}, max_calls=3), "result")
        payload = str(self.post.call_args_list[0].args[1]["messages"])
        self.assertNotIn("MYRMIA", payload)
        self.assertIn("No further planning calls", payload)
        run = self.client.run(self.trace()["run_id"])
        claim = next(e for e in run.events() if e["type"] == "task_claimed")
        self.assertEqual(claim["run_id"], run.id)
        store = self.client._store
        with store.atomic():
            store._conn.execute("UPDATE events SET run_id=NULL WHERE id=?", (claim["id"],))
        self.client.close()
        with Client(self.state) as client:
            old = client.run(run.id)
            self.assertIn(claim["id"], [e["id"] for e in old.events()])
            self.assertIn(claim["id"], [e["id"] for e in old.submission_trace()["run_events"]])
            self.assertNotIn(claim["id"], [e["id"] for e in old.events(claim["id"])])
            self.assertFalse(client._store.list_events("another-run"))

    def test_planner_pages_notes_solver_and_verifier_count_once(self):
        self.post.side_effect = [
            reply(x)
            for x in (
                'MYRMIA\n{"outline":1}',
                'MYRMIA {"read":1,"find":"a ending"}',
                'MYRMIA {"note":"A checked"}',
                PLAN,
                'MYRMIA {"read":2,"offset":17000}',
                'MYRMIA {"notes":0}',
                "a and b",
                'MYRMIA {"read":1,"offset":17000}',
                "PASS",
            )
        ]
        self.assertEqual(self.ask(project=self.root, max_calls=9), "a and b")
        trace = self.trace()
        sent = [e["data"] for e in trace["events"] if e["kind"] == "send"]
        self.assertEqual(
            [s["role"]["kind"] for s in sent], ["draft"] * 4 + ["solve"] * 3 + ["verify"] * 2
        )
        self.assertIn("a/notes", str(sent[0]))
        self.assertIn("ranges", str(sent[1]))
        self.assertIn("a ending", str(sent[2]))
        self.assertIn("A checked", str(sent[4]))
        self.assertIn("b ending", str(sent[6]))
        self.assertIn("a ending", str(sent[8]))
        self.assertEqual(trace["run"]["max_calls"], 5)
        self.assertEqual(trace["run"]["calls_made"], 5)
        self.assertLessEqual(trace["run"]["deadline"], trace["created"] + 600.02)
        self.assertEqual(len([e for e in trace["events"] if e["kind"] == "receive"]), 9)
        self.assertNotIn("A checked", str(self.client.submissions()))
        self.post.side_effect = [reply(PLAN), reply("other"), reply("PASS")]
        self.ask(files={"z": "other"})
        self.assertNotIn("A checked", str(self.trace()))

    def test_split_inherits_criteria(self):
        from myrmia import Job

        goal = "Calculate the gap"
        files = {"a.txt": "Site A 1.5s, Site B 950ms"}
        check = "Subtract Site A from Site B in milliseconds"
        notes = "Preserve the sign in every calculation."
        parts = [dict(goal="Calculate the difference", check="Compute the gap")]
        plan = json.dumps(dict(json.loads(PLAN), subtasks=parts))
        self.post.side_effect = [reply(x) for x in (plan, "-550", "PASS", "-550", "PASS")]
        self.assertEqual(
            self.client.ask(goal, worker=self.worker, files=files, check=check, max_calls=5), "-550"
        )
        self.assertEqual(self.post.call_count, 5)
        for call in self.post.call_args_list:
            self.assertIn(check, str(call))
        for exact in (True, False):
            self.post.reset_mock()
            self.post.side_effect = [reply(x) for x in ("-550", "PASS", "-550", "PASS")]
            job = Job(
                goal,
                self.worker,
                "-550" if exact else check,
                files=files,
                instructions=notes,
                subtasks=parts,
                max_calls=4,
                filename="answer.txt" if exact else None,
            )
            self.client.submit(job).wait(4)
            self.assertNotIn("-550", str(self.post.call_args_list[0]))
            for call in self.post.call_args_list[:2]:
                self.assertIn(notes, str(call))
                if not exact:
                    self.assertIn(check, str(call))

    def test_direct_notes_without_files(self):
        goal = "Compare 40m to 10 m, state which is taller and explain."
        self.post.side_effect = [
            reply(t)
            for t in (
                'MYRMIA {"note":"compare metres"}',
                PLAN,
                'MYRMIA {"note":"check 40 > 10"}',
                "40 m is taller.",
                'MYRMIA {"notes":0}',
                "PASS",
            )
        ]
        run = self.client.submit_prompt(goal, worker=self.worker, max_calls=6).wait(5)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(run.artifacts()[0].read_text().strip(), "40 m is taller.")
        self.assertEqual(self.post.call_count, 6)
        for idx in [0, 2, 4]:
            self.assertIn("MYRMIA", str(self.post.call_args_list[idx]))
        self.assertIn("compare metres", str(self.post.call_args_list[2]))
        self.assertIn("check 40 > 10", str(self.post.call_args_list[4]))
        self.assertIn("compare metres", str(self.post.call_args_list[5]))
        events = run.submission_trace()["events"]
        self.assertEqual(sum(e["kind"] == "note" for e in events), 2)
        self.assertEqual(sum(e["kind"] == "workspace" for e in events), 3)
        self.post.reset_mock()
        self.post.side_effect = [reply('MYRMIA {"note":"no spare calls"}'), reply("PASS")]
        run = self.client.submit_prompt(goal, worker=self.worker, plan=False, max_calls=2).wait(5)
        self.assertFalse(run.artifacts())
        self.assertEqual(self.post.call_count, 1)

    def test_child_uses_parent_question_and_notes_without_files(self):
        draft = json.loads(PLAN)
        draft["subtasks"] = [dict(goal="List one comparison", check="one")]
        self.post.side_effect = [
            reply(x)
            for x in (
                json.dumps(draft),
                'MYRMIA {"note":"can compare"}',
                "child",
                "PASS",
                "end",
                "PASS",
            )
        ]
        self.assertEqual(self.ask(), "end")
        sent = [e["data"] for e in self.trace()["events"] if e["kind"] == "send"]
        self.assertIn("Compare both sources.", str(sent[1]))
        self.assertIn("can compare", str(sent[-2]))
        self.assertNotEqual(sent[1]["role"]["task"], sent[-2]["role"]["task"])

    def test_no_unbudgeted_project_call(self):
        self.post.side_effect = [reply('MYRMIA {"list":0}')]
        with self.assertRaises(ValueError):
            self.ask(project=self.root, max_calls=4)
        self.assertEqual(self.post.call_count, 1)
        self.assertIsNone(self.trace()["run"])

    def test_document_failure_observable_before_planning(self):
        self.get.return_value = dict(
            model_alias="some other worker", default_generation_settings=dict(n_ctx=32768)
        )
        with self.assertRaisesRegex(ValueError, "Shorten") as exc:
            self.client.ask("a" * 1740 + "\r\n", worker=self.worker, files={"paper": "x" * 80000})
        trace = self.client.trace(exc.exception.submission_id)
        self.assertEqual(trace["status"], "stopped")
        events = {e["kind"]: e["data"] for e in trace["events"]}
        self.assertEqual(events["window"]["source"], "fallback")
        self.assertEqual(events["document_estimate"]["budget"], 820)
        self.post.assert_not_called()

    def test_failed_review_exposes_candidate_separately(self):
        self.post.side_effect = [reply(PLAN), reply("unverified"), reply("", finish="length")]
        with self.assertRaises(PromptError):
            self.ask(files={"source": "original"})
        trace = self.trace()
        self.assertEqual(trace["run"]["status"], "failed")
        self.assertIn("unverified", str(trace["events"]))
        self.assertEqual(self.client.run(trace["run_id"]).artifacts(), [])
        self.assertEqual(trace["attempts"][-1]["status"], "failed")

    def test_originals_survive_denial_before_dispatch(self):
        self.client.configure_worker(self.worker, enabled=False)
        with self.assertRaises(ValueError):
            self.ask(files={"raw": "a\r\nb"})
        self.assertEqual(self.client.original(self.trace()["id"], "raw"), b"a\r\nb")
        self.post.assert_not_called()

    def test_conflicts_links_and_overlapping_state(self):
        for paths in (["../a"], ["/a"], ["a", "A"], ["a", "a/b"], ["a/b", "a"], ["a\\b"]):
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                self.client._change(
                    "draft",
                    worker=self.worker,
                    goal="x",
                    project=[dict(path=p, data="") for p in paths],
                )
        (self.root / "alias").symlink_to(self.root / "a")
        for folder in (self.root, self.state.parent):
            with self.assertRaises(ValueError):
                self.ask(project=folder)
        self.assertFalse(any((self.state / "submissions").iterdir()))
        self.post.assert_not_called()

    def test_board_draft_link_edit_and_duplicate(self):
        self.post.side_effect = [reply(PLAN), reply(PLAN), reply("answer"), reply("PASS")]
        body = dict(
            worker=self.worker,
            goal="compare",
            trace=True,
            max_calls=5,
            deadline="5m",
            project=[dict(path="x/a", data=base64.b64encode(b"source").decode())],
        )
        first = self.client._change("draft", **body)
        body.update(draft_id=first["submission_id"], goal="Compare in detail")
        second = self.client._change("draft", **body)
        body.update(draft_id=second["submission_id"], instructions="Edited", check="specific")
        self.assertEqual(second["planning_calls"], 2)
        for override in (dict(max_calls=6), dict(goal="wrong"), dict(project=[])):
            with self.assertRaises(ValueError):
                self.client._change("submit", **(body | override))
        rid = self.client._change("submit", **body)["run_id"]
        with self.assertRaises(ValueError):
            self.client._change("submit", **body)
        self.client.run(rid).wait()
        trace = self.client.trace(rid)
        self.assertEqual(trace["run"]["max_calls"], 3)
        self.assertEqual(trace["run"]["status"], "completed")
        self.assertEqual(len(trace["prior"]), 2)
        self.assertIn("Edited", trace["run"]["goal"])
        self.assertEqual(
            [e["request"]["goal"] for e in trace["requests"]],
            ["compare", "Compare in detail", "Compare in detail"],
        )
        self.assertEqual(
            [e["id"] for e in trace["requests"]],
            [first["submission_id"], second["submission_id"], trace["id"]],
        )
        ids = [e["id"] for e in trace["events"]]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual(
            [e["submission"] for e in trace["events"] if e["kind"] == "send"][:2],
            [first["submission_id"], second["submission_id"]],
        )

    def test_height_and_utf8(self):
        raw = "é世界".encode() * 700
        offset = 0
        values = []
        while offset is not None:
            part = project.page(raw, offset, 103)
            values.append(part["text"])
            offset = part["next"]
        self.assertEqual("".join(values).encode(), raw)

    def test_4k_worker_and_planner_receive_page_and_tool_schema(self):
        self.get.return_value = {}
        self.post.side_effect = [
            reply(x)
            for x in ('MYRMIA {"read":1}', PLAN, 'MYRMIA {"read":2,"offset":16500}', "both", "PASS")
        ]
        fields = self.client.draft("Compare", self.worker, project=self.root)
        from myrmia import Job

        job = Job("Compare", self.worker, project=self.root, **fields)
        run = self.client.submit(job).wait()
        trace = run.submission_trace()
        self.assertEqual(run.status, "completed", trace["run"]["error"])
        sent = [e["data"]["payload"] for e in trace["events"] if e["kind"] == "send"]
        self.assertEqual(len(sent), 5)
        self.assertIn("xxxx", sent[1]["messages"][-1]["content"])
        self.assertIn("tools", sent[2])
        self.assertIn("b ending", sent[3]["messages"][-1]["content"])

    def test_stopped_board_draft_can_resume_with_remaining_balance(self):
        self.post.side_effect = [reply("invalid"), reply(PLAN), reply("result"), reply("PASS")]
        body = dict(worker=self.worker, goal="Compare", max_calls=4, trace=True)
        with self.assertRaises(ValueError) as exc:
            self.client._change("draft", **body)
        body["draft_id"] = exc.exception.submission_id
        self.assertEqual(exc.exception.planning_calls, 1)
        draft = self.client._change("draft", **body)
        self.assertEqual(draft["planning_calls"], 2)
        body.update(check="Check", draft_id=draft["submission_id"])
        rid = self.client._change("submit", **body)["run_id"]
        self.assertEqual(self.client.run(rid).wait().status, "completed")
        self.assertEqual(self.client.trace(rid)["run"]["max_calls"], 2)

    def test_sole_model_rejects_substitution(self):
        self.post.side_effect = [reply(PLAN) | {"model": "mock"}, reply("bad") | {"model": "other"}]
        with patch("myrmia.openjev.assess") as helper, self.assertRaises(PromptError):
            self.ask(sole_model=True)
        helper.assert_not_called()
        self.assertEqual(
            [e["data"]["identity"] for e in self.trace()["events"] if e["kind"] == "receive"],
            ["match", "different"],
        )

    def test_preflight_stops_do_not_consume_calls(self):
        self.get.return_value = {}
        with self.assertRaises(PromptError):
            self.client.ask("A" * 4000, worker=self.worker, project=self.root, plan=False)
        self.post.assert_not_called()
        self.assertEqual(self.trace()["run"]["calls_made"], 0)

    def test_direct_failure_retains_estimate(self):
        from myrmia import Job

        self.get.return_value = {}
        with self.assertRaisesRegex(ValueError, "Shorten"):
            self.client.submit(Job("x" * 850, self.worker, "z" * 850, files={"a": "a" * 5000}))
        self.assertIn("document_estimate", [e["kind"] for e in self.trace()["events"]])

    def test_expired_redraft_cannot_restart_the_clock(self):
        self.post.return_value = reply(PLAN)
        body = dict(worker=self.worker, goal="question", trace=True, deadline=1)
        body.update(draft_id=self.client._change("draft", **body)["submission_id"])
        import time

        with patch("myrmia.submission.time.time", return_value=time.time() + 5):
            with self.assertRaises(ValueError) as expired:
                self.client._change("draft", **body)
        self.assertEqual(self.client.trace(expired.exception.submission_id)["status"], "stopped")
        with self.assertRaises(ValueError):
            self.client._change("draft", **(body | dict(draft_id=expired.exception.submission_id)))
        self.assertEqual(self.post.call_count, 1)

    def test_mismatched_draft_is_terminal(self):
        self.post.return_value = reply(PLAN) | dict(model="unselected")
        body = dict(worker=self.worker, goal="question", trace=True, sole_model=True)
        with self.assertRaises(ValueError) as exc:
            self.client._change("draft", **body)
        self.assertEqual(
            self.client.trace(exc.exception.submission_id)["status"], "identity_failed"
        )
        self.assertEqual(exc.exception.planning_calls, 1)
        self.assertTrue(exc.exception.terminal_draft)
        with self.assertRaises(ValueError):
            self.client._change("submit", check="ok", draft_id=exc.exception.submission_id, **body)

    def test_file_tool_and_project_exchange_share_history(self):
        from myrmia import Job

        tool = dict(id="a", type="function", function=dict(name="list_files", arguments="{}"))
        first = reply(tools=[tool])
        first["choices"][0]["message"].update(
            role="assistant", reasoning_content="provider-private"
        )
        self.post.side_effect = [
            first,
            reply('MYRMIA {"read":1}'),
            reply("candidate"),
            reply("PASS"),
        ]
        run = self.client.submit(Job("read", self.worker, "check", project=self.root)).wait()
        trace = run.submission_trace()
        sent = [e["data"]["payload"] for e in trace["events"] if e["kind"] == "send"]
        self.assertIn("tool", [m["role"] for m in sent[2]["messages"]])
        self.assertNotIn("provider-private", str(trace))
        self.assertEqual(run.status, "completed")

    def test_prefixed_draft_is_recorded_verbatim_and_not_executed(self):
        self.post.return_value = reply("MYRMIA " + PLAN)
        fields = self.client.draft("Compare", self.worker, project=self.root)
        self.assertEqual(fields["title"], "Compare")
        trace = self.client.trace(fields["draft_id"])
        events = {e["kind"]: e["data"] for e in trace["events"]}
        self.assertEqual(events["receive"]["content"], "MYRMIA " + PLAN)
        self.assertIn("draft_prefix", events)
        self.assertEqual(events["service"]["service_class"], "draft")
        self.assertNotIn("workspace", events)
        self.assertEqual(self.post.call_count, 1)

    def test_short_attachment_keeps_explicit_window_after_preview(self):
        from myrmia import DocumentOptions

        self.get.return_value = {}  # Unknown capacity retains the explicit window.
        self.post.side_effect = [reply(PLAN), reply("candidate"), reply("PASS")]
        self.assertEqual(
            self.ask(files={"a": "x" * 5000}, documents=DocumentOptions(context=16384)), "candidate"
        )
        contexts = [e["data"] for e in self.trace()["events"] if e["kind"] == "context"]
        self.assertEqual(
            [(e["role"]["kind"], e["window"]) for e in contexts],
            [(r, 16384) for r in ("draft", "solve", "verify")],
        )

    def test_plain_text_job(self):
        from myrmia import Job

        for project_dir in (None, self.selection_folder()):
            self.post.reset_mock()
            self.post.side_effect = [reply("2"), reply("PASS")]
            job = Job(
                "Answer in plain text. What is 1 + 1?",
                self.worker,
                "reply 2",
                project=project_dir,
                max_calls=2,
            )
            self.assertEqual(self.client.preview(job)["minimum"], 2)
            run = self.client.submit(job).wait(4)
            self.assertEqual(run.artifacts()[0].read_text(), "2")
            payload = self.post.call_args_list[0].args[1]
            self.assertFalse(payload.get("tools"))
            self.assertNotIn("Use relative paths to write", str(payload))

    def test_restart_before_repair(self):
        import subprocess
        import sys

        self.client.close()
        code = """
import os,sys
from unittest.mock import patch
from myrmia import Client
from tests.test_models import reply
client=Client(sys.argv[1],repair_limit=1)
controller=client._controller
worker=client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
stage=sys.argv[2]
original=getattr(controller,stage)
def interrupt(*args):
    kind=args[2] if stage=="_dispatch" else args[1].meta["kind"]
    if kind=="repair":
        os._exit(47)
    return original(*args)
setattr(controller,stage,interrupt)
with patch("myrmia.workers.openai_compat._post_json",side_effect=[reply("bad"),reply("FAIL Must include UNIQUE_FEEDBACK")]),patch("myrmia.documents._get_json",return_value={}):
    client.submit_prompt("Say A",worker=worker,plan=False,max_calls=4,deadline=60).wait(5)
"""
        for stage in ("_dispatch", "_execute"):
            state = self.root.parent / stage
            process = subprocess.run([sys.executable, "-c", code, str(state), stage], timeout=12)
            self.assertEqual(process.returncode, 47)
            self.post.reset_mock()
            self.post.side_effect = [reply("A"), reply('PASS\n1 FIXED "A"')]
            with Client(state, repair_limit=1) as client:
                run = client.run(client.submissions()[0]["run_id"]).wait(5)
                self.assertEqual(run.status, "completed", run.snapshot()["run"])
                self.assertEqual(run.snapshot()["run"]["calls_made"], 4)
                self.assertEqual(self.post.call_count, 2)
                self.assertIn("UNIQUE_FEEDBACK", str(self.post.call_args_list[0]))
                self.assertEqual(
                    client._store.attempts_since_continue(
                        run.snapshot()["run"]["root_task_id"], "repair"
                    ),
                    1,
                )
                self.assertEqual(
                    [
                        e["data"]["role"]["kind"]
                        for e in run.submission_trace()["events"]
                        if e["kind"] == "send"
                    ],
                    ["solve", "verify", "repair", "verify"],
                )

    def test_restart_after_settled_failure(self):
        controller = self.client._controller
        directory = self.root.parent / "interrupted-leases"
        controller.capacity.directory = directory
        self.post.side_effect = ConnectionResetError("reset")
        run = self.client.submit_prompt("Say ALPHA", worker=self.worker, plan=False, max_calls=3)
        with patch.object(controller, "_block", side_effect=SystemExit(45)):
            self.client.step()
            self.client.close()
        self.assertEqual(self.post.call_count, 1)
        self.post.side_effect = [reply("ALPHA"), reply("PASS")]
        with Client(self.state) as client:
            client._controller.capacity.directory = directory
            with patch.object(client._controller.capacity, "_idle", return_value=True):
                reopened = client.run(run.id).wait(5)
                self.assertEqual(reopened.status, "failed")
                self.assertIn("Interrupted transport", reopened.snapshot()["run"]["error"])
                self.assertEqual(self.post.call_count, 1)
                self.assertEqual(reopened.resume("Retry", max_calls=2).wait(5).status, "completed")
                self.assertEqual(self.post.call_count, 3)

    def test_resume_interrupted_local_dispatch(self):
        import sys
        import subprocess

        code = """
import sys,os
from pathlib import Path
from unittest.mock import patch
from myrmia import Client
with Client(sys.argv[1]) as client:
    client._controller.capacity.directory = Path(sys.argv[1]) / "leases"
    worker=client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
    with patch("myrmia.workers.openai_compat._post_json",side_effect=lambda *a,**k:os._exit(45)),patch("myrmia.documents._get_json",return_value={}):
        client.submit_prompt("Say HELLO",worker=worker,plan=False,max_calls=4).wait(5)
"""
        state = self.root.parent / "interrupt"
        process = subprocess.run([sys.executable, "-c", code, str(state)], timeout=12)
        self.assertEqual(process.returncode, 45)
        with Client(state) as client:
            capacity = client._controller.capacity
            capacity.directory = state / "leases"
            run = client.run(client.submissions()[0]["run_id"]).wait(4)
            self.assertEqual(run.status, "failed")
            self.assertEqual(run.snapshot()["run"]["calls_made"], 1)
            self.post.assert_not_called()
            self.post.side_effect = [reply("HELLO"), reply("PASS")]
            with patch.object(capacity, "_idle", return_value=True) as idle:
                run.resume("Finish the answer.", max_calls=2).wait(4)
                self.assertTrue(idle.called)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            self.assertEqual(run.snapshot()["run"]["calls_made"], 3)
            self.assertEqual(self.post.call_count, 2)

    def test_interrupted_writer_partial(self):
        import subprocess
        import sys

        self.client.close()
        code = """
import json, os, sys
from pathlib import Path
from unittest.mock import patch
from myrmia import Client, Job
from tests.test_models import reply
with Client(sys.argv[1]) as client:
    client._controller.capacity.directory = Path(sys.argv[1]) / "leases"
    worker = client.add_worker("mock",endpoint="http://127.0.0.1:18543/v1")
    args=json.dumps(dict(path="app.py",content="print(2)"))
    tool=dict(id="write",type="function",function=dict(name="write_file",arguments=args))
    def send(*args, **kwargs):
        if post.call_count==1:
            return reply(tools=[tool])
        if sys.argv[2]=="crash":
            os._exit(45)
        run.halt()
        return reply(None)
    with patch("myrmia.workers.openai_compat._post_json",side_effect=send) as post, patch("myrmia.documents._get_json",return_value={}):
        run=client.submit(Job("Build an app",worker,"prints 2",max_calls=3))
        run.wait(5)
"""
        for mode in ("crash", "halt"):
            state = self.root.parent / mode
            process = subprocess.run([sys.executable, "-c", code, str(state), mode], timeout=12)
            self.assertEqual(process.returncode, 45 if mode == "crash" else 0)
            for _ in range(2):
                with Client(state, repair_limit=0) as client:
                    run = client.run(client.submissions()[0]["run_id"]).wait(4)
                    self.assertEqual(run.status, "failed" if mode == "crash" else "halted")
                    self.assertFalse(run.artifacts())
                    self.assertEqual(
                        [(p.name, p.read_text()) for p in run.candidates()],
                        [("app.py", "print(2)")],
                    )
                    manifest = run.result_manifest()
                    self.assertIsNone(manifest["publication"])
                    self.assertEqual(len(manifest["candidates"]), 1)
                    self.assertEqual(run.snapshot()["run"]["calls_made"], 2)
                    self.post.assert_not_called()

    def test_halt_before_workspace_operation(self):
        from myrmia import Job
        from myrmia.submission import Submission

        original = Submission.event

        def halt_after(session, kind, **data):
            result = original(session, kind, **data)
            if kind == trigger:
                run.halt()
            return result

        tools = [
            dict(
                id=name,
                type="function",
                function=dict(
                    name="write_file", arguments=json.dumps(dict(path=name, content="WROTE"))
                ),
            )
            for name in ("a.py", "b.py")
        ]
        with patch.object(Submission, "event", halt_after):
            trigger = "tool_result"
            self.post.return_value = reply(tools=tools)
            run = self.client.submit(
                Job(
                    "Edit a.py and b.py.",
                    self.worker,
                    "Check both paths.",
                    files={"a.py": "first", "b.py": "second"},
                    max_calls=3,
                )
            )
            run.wait(5)
            self.assertEqual(run.status, "halted")
            self.assertEqual(
                [p.name for p in run.candidates() if p.read_text() == "WROTE"], ["a.py"]
            )
            self.assertEqual(
                {item["target"]: item["status"] for item in run.result_manifest()["items"]},
                {"a.py": "candidate_only", "b.py": "missing"},
            )
            trigger = "receive"
            self.post.return_value = reply('MYRMIA {"note":"too late"}')
            run = self.client.submit_prompt(
                "Find the word.",
                worker=self.worker,
                project=self.selection_folder(),
                plan=False,
                max_calls=3,
            )
            run.wait(5)
            self.assertEqual(run.status, "halted")
            self.assertFalse(
                any(e["kind"] in {"workspace", "note"} for e in run.submission_trace()["events"])
            )

    def test_final_write_has_a_result_even_when_next_call_is_denied(self):
        from myrmia import Job

        args = json.dumps(dict(path="result.txt", content="draft"))
        tool = dict(id="last", type="function", function=dict(name="write_file", arguments=args))
        self.post.return_value = reply(tools=[tool])
        run = self.client.submit(Job("write", self.worker, "check", max_calls=2)).wait()
        events = {e["kind"]: e["data"] for e in run.submission_trace()["events"]}
        self.assertEqual(events["tool_result"]["call"], events["send"]["call"])
        self.assertEqual(events["tool_result"]["tool_call_id"], "last")
        self.assertEqual(events["tool_result"]["content"], "wrote result.txt")
        self.assertEqual(run.candidates()[0].read_text(), "draft")
        self.assertFalse(run.artifacts())
        self.assertEqual(self.post.call_count, 1)

    def test_draft_includes_discovery_time_and_rejects_late_response(self):
        import time

        now = time.time()

        def discover(*args, **kwargs):
            nonlocal now
            now += 2
            return self.get.return_value

        def send(*args, **kwargs):
            nonlocal now
            now += 2
            return reply(PLAN)

        self.get.side_effect = discover
        self.post.side_effect = send
        with patch("myrmia.submission.time.time", side_effect=lambda: now):
            with self.assertRaisesRegex(ValueError, "deadline expired"):
                self.client.draft("compare", self.worker, project=self.root, deadline=3)
        self.assertGreater(self.post.call_args.kwargs["timeout"], 0)
        self.assertLessEqual(self.post.call_args.kwargs["timeout"], 1 / 3)
        self.assertEqual(self.trace()["status"], "draft_failed")
        self.assertIn("receive", [e["kind"] for e in self.trace()["events"]])

    def test_paged_draft_uses_smaller_of_server_and_override(self):
        self.post.return_value = reply(PLAN)
        props = dict(model_alias="mock", default_generation_settings=dict(n_ctx=8192))

        def count(url, payload, **kw):
            if url.endswith("/apply-template"):
                return dict(prompt="".join(m["content"] for m in payload["messages"]))
            return dict(tokens=list(payload["content"]))

        with (
            patch("myrmia.paged._post_json", side_effect=count),
            patch("myrmia.paged._get_json", return_value=props) as lookup,
        ):
            for limit, expected in [(16384, 8192), (4096, 4096)]:
                self.client._change(
                    "draft",
                    worker=self.worker,
                    goal="compare",
                    attachments=[dict(name="data", content="A")],
                    paged=True,
                    accounting="llama.cpp",
                    active_context=str(limit),
                )
                windows = [
                    e["data"]["window"] for e in self.trace()["events"] if e["kind"] == "context"
                ]
                self.assertEqual(windows, [expected])
            # Initial estimate, actual request, and post-draft estimate per window.
            self.assertEqual(lookup.call_count, 6)

    def test_python_paged_draft_respects_server_limit(self):
        from myrmia import DocumentOptions

        def count(url, payload, **kwargs):
            if url.endswith("/apply-template"):
                return dict(prompt="".join(m["content"] for m in payload["messages"]))
            return dict(tokens=list(payload["content"]))

        props = dict(model_alias="mock", default_generation_settings=dict(n_ctx=4096))
        with (
            patch("myrmia.paged._get_json", return_value=props),
            patch("myrmia.paged._post_json", side_effect=count),
        ):
            self.post.side_effect = [reply(PLAN), reply("candidate"), reply("PASS")]
            options = DocumentOptions(context=16384, tokenizer="llama.cpp", evidence_fraction=0.6)
            self.assertEqual(self.ask(files={"data": "x" * 600}, documents=options), "candidate")
            windows = [
                e["data"]["window"] for e in self.trace()["events"] if e["kind"] == "context"
            ]
            self.assertEqual(windows, [4096, 4096, 4096])

    def test_ordinary_queued_prompt_protects_final_review(self):
        self.post.side_effect = [reply("A"), reply("PASS")]
        run = self.client.submit_prompt(
            "Which source says A?",
            files={"north": "A", "south": "B"},
            worker=self.worker,
            deadline=60,
        )
        self.post.assert_not_called()
        run.wait()
        self.assertEqual(run.status, "completed")
        history = run.submission_trace()["events"]
        allowances = [row["data"] for row in history if row["kind"] == "allowance"]
        self.assertEqual([r["mandatory"] for r in allowances], [2, 1])
        self.assertLess(allowances[0]["seconds"], 30)
        self.assertEqual(self.post.call_count, 2)
        self.assertIn("direct", [e["kind"] for e in history])
        self.assertEqual(run.artifacts()[0].read_text(), "A")

    def test_ordinary_patch_is_not_a_text_reply(self):
        with self.assertRaisesRegex(ValueError, "Unmet requirement"):
            self.client.ask(
                "Return a patch for this application", project=self.root, worker=self.worker
            )
        self.post.assert_not_called()
        self.assertEqual(self.trace()["status"], "stopped")
        self.post.side_effect = [reply('MYRMIA {"read":1}'), reply("A suggestion"), reply("PASS")]
        self.assertEqual(
            self.client.ask(
                "Explain this patch", project=self.root, worker=self.worker, plan=False
            ),
            "A suggestion",
        )

    def test_recorded_timing_changes_actual_route(self):
        from myrmia import allocation
        from myrmia.submission import intake

        with intake(self.client._store, "ask", "Compare") as session:
            session.limits(10, 464)
            worker = self.client._store.get_worker(self.worker)
            for i in range(3):
                allocation.timing(session, worker, "solve", 60, True)
                allocation.timing(session, worker, "verify", 40, True)
            self.assertEqual(allocation.decide(session, worker, parts=3), 0)
            with self.assertRaisesRegex(ValueError, "forecast_miss"):
                allocation.decide(session, worker, parts=3, manual=True)
            self.client._store.service_slots = 2
            for i in range(3):
                allocation.timing(session, worker, "solve", 60, True)
                allocation.timing(session, worker, "verify", 40, True)
            self.assertEqual(allocation.decide(session, worker, parts=3, manual=True), 3)
            self.assertEqual(allocation.decide(session, worker, parts=3, eligible=False), 3)

    def test_failed_run_is_reopenable_without_accepted_artifacts(self):
        self.post.side_effect = [reply("candidate"), reply("FAIL incorrect")]
        run = self.client.submit_prompt("Say B", worker=self.worker, plan=False).wait()
        self.assertEqual(run.artifacts(), [])
        self.client.close()
        with Client(self.state) as client:
            self.assertEqual(
                [p.read_text() for p in client.run(run.id).candidates()], ["candidate"]
            )

    def test_clarification_reaches_reopened_siblings(self):
        from myrmia import Job

        with Client(self.root.parent / "clarification", max_workers=1) as client:
            worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            self.post.side_effect = [
                reply('MYRMIA {"question":"Which county?"}'),
                reply("Initial"),
                reply("PASS"),
            ]
            job = Job(
                "List local parks and schools",
                worker,
                "Complete",
                max_calls=6,
                subtasks=[
                    dict(goal="Local " + key, check="Correct") for key in ("parks", "schools")
                ],
            )
            run = client.submit(job).wait()
            q = run.submission_trace()["pending"][0]
            before = self.post.call_count
            self.assertEqual(before, 1)
            self.post.side_effect = [
                reply(x) for x in ("park", "PASS", "school", "PASS", "both", "PASS")
            ]
            with self.assertRaisesRegex(ValueError, "6 calls"):
                run.respond(q["id"], "County Alpha for both parts")
            self.assertEqual(run.submission_trace()["pending"], [q])
            self.assertEqual(run.status, "failed")
            self.assertEqual(self.post.call_count, before)
            run.resume(max_calls=6)
            run.respond(q["id"], "County Alpha for both parts").wait()
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            self.assertEqual(self.post.call_count - before, 6)
            for call in self.post.call_args_list[before:]:
                self.assertIn("County Alpha for both parts", str(call.args[1]))
                self.assertIn(q["task"], str(call.args[1]))

    def test_resuming_requires_room_for_integration_and_check(self):
        from myrmia import Job

        run = self.client.submit(
            Job(
                "Write the two reports",
                self.worker,
                "Complete",
                max_calls=6,
                subtasks=[
                    dict(goal="Local " + key, check="Correct") for key in ("parks", "schools")
                ],
            )
        )
        run.halt()
        before = run.snapshot()["run"]
        with self.assertRaisesRegex(ValueError, "6 calls"):
            run.resume(max_calls=4)
        self.assertEqual(run.snapshot()["run"], before)
        self.post.assert_not_called()
        self.post.side_effect = [reply("X"), reply("PASS")] * 3
        self.assertEqual(run.resume(max_calls=6).wait(4).status, "completed")

    def test_interactive_stop_reopen_and_reply(self):
        self.post.side_effect = [
            reply('MYRMIA\n{"question":"Which county?"}'),
            reply("A"),
            reply("PASS"),
        ]
        run = self.client.submit_prompt(
            "List local options", worker=self.worker, max_calls=3, plan=False
        ).wait()
        self.assertEqual(run.status, "failed")
        first = run.submission_trace()
        q = first["pending"][0]
        self.assertEqual(q["question"], "Which county?")
        self.client.close()
        with Client(self.state) as client:
            run = client.run(run.id)
            with self.assertRaisesRegex(ValueError, "stale"):
                run.respond("wrong", "A")
            run.respond(q["id"], "County Alpha").wait()
            self.assertEqual(run.status, "completed")
            history = run.submission_trace()
            self.assertEqual(history["run"]["deadline"], first["run"]["deadline"])
            self.assertEqual(history["run"]["calls_made"], 3)
            self.assertEqual(history["pending"], [])
            self.assertEqual([s["kind"] for s in history["segments"]], ["initial", "response"])
            for turn in self.post.call_args_list[1:]:
                self.assertIn("Which county?", str(turn))
                self.assertIn("County Alpha", str(turn))
            self.assertEqual(history["results"][-1]["fulfillment"], "unassessed")
            with self.assertRaisesRegex(ValueError, "stale"):
                run.respond(q["id"], "B")

    def test_reply_expiry_extension_and_denial(self):
        self.post.return_value = reply('MYRMIA {"question":"Which county?"}')
        run = self.client.submit_prompt(
            "List local options", worker=self.worker, max_calls=3, plan=False, deadline=60
        ).wait()
        q = run.submission_trace()["pending"][0]["id"]
        import time

        with patch("myrmia.store.time.time", return_value=time.time() + 65):
            with self.assertRaisesRegex(ValueError, "expired"):
                run.respond(q, "County Alpha")
        run.resume(max_calls=2, deadline=120)
        self.assertEqual(run.status, "failed")
        run.respond(q, "Do not proceed", deny=True)
        with self.assertRaisesRegex(ValueError, "denied"):
            run.resume()
        self.assertEqual(self.post.call_count, 1)

    def test_direct_control_pages_originals_under_same_limits(self):
        from benchmarks.project_comparison import direct, exact_text, Family, validate

        with self.assertRaisesRegex(ValueError, "partition overlap"):
            validate([Family("one", "a", "final"), Family("two", "A", "development")])
        self.assertEqual(
            [exact_text(r, "a") for r in ["a", "b", None]], ["correct", "incorrect", "missing"]
        )
        self.assertEqual(exact_text("a", None), "ungradable")

        def send(text):
            return dict(reply(text), model="mock")

        self.post.side_effect = [send('MYRMIA {"read":0,"offset":16990}'), send("answer")]
        result = direct(self.client, self.worker, "Read the ending", self.root, calls=2)
        self.assertEqual(result, "answer")
        self.assertIn("ending", str(self.post.call_args.args[1]["messages"]))
        self.assertEqual(len([e for e in self.trace()["events"] if e["kind"] == "send"]), 2)
        self.assertFalse(self.client.runs())

    def test_cli_queued_question_and_answer(self):
        from myrmia.cli import main
        from contextlib import redirect_stdout
        import io

        def invoke(*args):
            with redirect_stdout(io.StringIO()) as out:
                main(["--state-dir", str(self.state), *args])
            return out.getvalue().strip()

        self.post.side_effect = [
            reply('MYRMIA {"question":"Which county?"}'),
            reply("A"),
            reply("PASS"),
        ]
        self.client.close()
        rid = invoke("ask", "List local options", "--worker", self.worker, "--queue", "--no-plan")
        self.post.assert_not_called()
        with self.assertRaises(SystemExit) as failed:
            invoke("wait", rid)
        self.assertEqual(failed.exception.code, 1)
        q = json.loads(invoke("trace", rid))["pending"][0]["id"]
        self.assertEqual(
            invoke("resume", rid, "--additional-calls", "2", "--deadline", "2m"), "failed"
        )
        self.assertEqual(invoke("respond", rid, q, "County Alpha"), "running")
        self.assertEqual(invoke("wait", rid), "completed")
        self.assertIn("versions/", invoke("artifacts", rid))

    def test_queued_failure_stops_even_without_deadline(self):
        with patch.object(
            self.client._store, "transport_slot", side_effect=ValueError("unconfirmed occupancy")
        ):
            run = self.client.submit_prompt(
                "Say A", worker=self.worker, plan=False, deadline=None, max_calls=2
            ).wait(3)
        self.assertEqual(run.status, "failed")
        self.assertIn("occupancy", run.snapshot()["run"]["error"])
        self.assertEqual(run.snapshot()["run"]["calls_reserved"], 0)
        self.assertEqual(len(run.snapshot()["attempts"]), 2)
        self.post.assert_not_called()
        self.post.side_effect = [reply("A"), reply("PASS")]
        self.assertEqual(run.resume(max_calls=2).wait().status, "completed")

    def test_declared_text_and_output_boundaries(self):
        from myrmia.allocation import brief

        for prompt in (
            "Return 1.5 in decimal form.",
            "How do I create a spreadsheet?",
            "Explain how to build an app",
            "Do not create a patch. Explain the bug.",
            "How do I provide a patch for this application?",
        ):
            self.assertEqual(brief(prompt, [{"text": True}])[0], "text")
        for prompt in (
            "Could you patch the attached source?",
            "Write a program and save it as hello.py",
        ):
            self.assertEqual(brief(prompt, [{"text": True}])[0], "artifact")
        self.assertEqual(brief("What does the attached PDF say?", [{"text": False}])[0], "binary")

    def test_preserve_affordable_review_after_short_draft(self):
        self.post.side_effect = [reply("partial", finish="length"), reply("ABC"), reply("PASS")]
        self.assertEqual(self.client.ask("Return initials", worker=self.worker, max_calls=3), "ABC")
        self.assertEqual(self.trace()["run"]["calls_made"], 2)
        self.assertIn("discarded_plan", [e["kind"] for e in self.trace()["events"]])

    def test_one_slot_or_two_keep_manual_children(self):
        from myrmia import Job, allocation
        from myrmia.submission import intake
        from threading import Lock

        for slots in [1, 2]:
            with tempfile.TemporaryDirectory() as d, Client(d, service_slots=slots) as client:
                wid = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
                goal = "Compare both lists"
                with intake(client._store, "fixture", goal) as s:
                    s.limits(8, 464)
                    w = client._store.get_worker(wid)
                    for _ in range(3):
                        allocation.timing(s, w, "solve", 60, True)
                        allocation.timing(s, w, "verify", 40, True)
                    s.finish("fixture")
                job = Job(
                    goal,
                    wid,
                    "verify",
                    max_calls=8,
                    deadline=464,
                    subtasks=[dict(goal="Read " + i, check="accurate") for i in "abc"],
                )
                if slots == 1:
                    with self.assertRaisesRegex(ValueError, "forecast_miss"):
                        client.submit(job)
                    continue
                lock = Lock()

                def send(url, payload, **options):
                    with lock:
                        return reply("PASS" if "acceptance checker" in str(payload) else "Both")

                self.post.side_effect = send
                run = client.submit(job).wait(6)
                self.assertEqual(run.status, "completed", run.snapshot()["run"])
                self.assertEqual(self.post.call_count, 8)

    def test_draft_holds_manual_work_and_redraft_preserves_ledger(self):
        body = dict(
            goal="Compare",
            worker=self.worker,
            trace=True,
            subtasks=[dict(goal="read", check="yes")],
        )
        with self.assertRaisesRegex(ValueError, "Reserve"):
            self.client._change("draft", max_calls=4, **body)
        self.post.assert_not_called()
        self.post.return_value = reply(PLAN)
        data = self.client._change("draft", max_calls=5, **body)
        with self.assertRaisesRegex(ValueError, "Reserve"):
            self.client._change(
                "draft", max_calls=5, draft_id=data["submission_id"], **dict(body, goal="Compare!")
            )
        self.assertEqual(self.post.call_count, 1)

    def test_short_index_does_not_imply_complete_evidence(self):
        p = self.root.parent / "many"
        p.mkdir()
        for i in range(80):
            (p / str(i)).write_text("a")
        with self.assertRaisesRegex(ValueError, "ranges"):
            self.client.ask("Which sources say A?", worker=self.worker, project=p, max_calls=2)
        self.post.assert_not_called()

    def test_empty_project_still_honors_explicit_context(self):
        from myrmia import DocumentOptions

        run = self.client.submit_prompt(
            "Say " + "a" * 1400,
            worker=self.worker,
            plan=False,
            documents=DocumentOptions(context=1024),
        ).wait()
        self.assertEqual(run.status, "failed")
        self.post.assert_not_called()

    def test_board_requires_browser_and_rejects_late_manual_approval(self):
        import time
        from myrmia import Job

        job = Job("Create a single HTML page", self.worker, "One button", max_calls=2)
        self.assertEqual(self.client.preview(job)["minimum"], 3)
        with self.assertRaisesRegex(ValueError, "insufficient calls"):
            self.client.submit(job)
        self.post.return_value = reply("<html>hi</html>")
        with patch("myrmia.browser.check", return_value=(None, "missing")):
            run = self.client.submit_prompt(
                "Create a single HTML page", worker=self.worker, plan=False, deadline=60
            ).wait()
        self.assertEqual(run.status, "needs_test")
        aid = next(e["detail"]["attempt"] for e in run.events() if e["type"] == "test_requested")
        with (
            patch("myrmia.store.time.time", return_value=time.time() + 120),
            self.assertRaisesRegex(ValueError, "expiry"),
        ):
            run.record_test(aid, True, "Clicked")
        self.assertFalse(run.artifacts())
        self.assertEqual(len(run.candidates()), 1)

    def test_literal_file_free_brief(self):
        goal = "How many spaces are at the end of this prompt?   "
        self.post.side_effect = [reply("3"), reply("PASS")]
        run = self.client.submit_prompt(goal, worker=self.worker, plan=False, max_calls=2).wait(5)
        self.assertEqual(run.status, "completed")
        for call in self.post.call_args_list:
            self.assertIn(goal, call.args[1]["messages"][-1]["content"])

    def test_guide_completed_child(self):
        from myrmia import Job
        import time

        for limit in (4, 6):
            self.post.reset_mock()
            self.post.side_effect = [reply("first"), reply("PASS")] + [
                reply("with units"),
                reply("PASS"),
            ] * 2
            run = self.client.submit(
                Job(
                    "Compare the two rows.",
                    self.worker,
                    "Check accuracy",
                    max_calls=limit,
                    subtasks=[dict(goal="Check the first row.", check="Correct")],
                )
            )
            self.client.step()
            child = run.id + ":part-1"
            end = time.monotonic() + 3
            while self.client._store.get_task(child)["status"] != "done" and time.monotonic() < end:
                time.sleep(0.01)
            self.assertEqual(self.client._store.get_task(child)["status"], "done")
            if limit == 4:
                with self.assertRaisesRegex(ValueError, "4 calls"):
                    run.guide("Include the units.", task=child)
                self.assertFalse(self.client._store.list_guidance(run.id))
                self.assertEqual(self.client._store.get_task(child)["status"], "done")
            else:
                run.guide("Include the units.", task=child)
            self.assertEqual(run.wait(5).status, "completed", run.snapshot()["run"])
            self.assertEqual(self.post.call_count, limit)

    def test_board_test_waits_for_review(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor

        with (
            Client(self.root.parent / "serial", max_workers=1) as client,
            ThreadPoolExecutor(1) as pool,
        ):
            worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            controller = client._controller
            check = controller._run_rubric_check
            lease = controller.capacity.lease
            in_gap, waiting = threading.Event(), threading.Event()

            def queued(*a, **kw):
                if in_gap.is_set():
                    waiting.set()
                return lease(*a, **kw)

            def review(*a, **kw):
                in_gap.set()
                self.assertTrue(waiting.wait(2))
                return check(*a, **kw)

            self.post.side_effect = [reply("Alpha"), reply("PASS"), reply("OK")]
            with (
                patch.object(controller, "_run_rubric_check", side_effect=review),
                patch.object(controller.capacity, "lease", side_effect=queued),
            ):
                run = client.submit_prompt(
                    "Say Alpha", worker=worker, plan=False, max_calls=2, deadline=2
                )
                first = pool.submit(run.wait, 5)
                self.assertTrue(in_gap.wait(2))
                result = client._change("test", id=worker)
                self.assertEqual(first.result().status, "completed", run.snapshot()["run"])
                self.assertTrue(result["ok"])
            self.assertEqual(self.post.call_count, 3)
            self.assertIn("acceptance checker", str(self.post.call_args_list[1]))

    def test_review_handoff_across_profiles(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor

        controller = self.client._controller
        original = controller._run_rubric_check
        in_gap, waiting, second_sent = threading.Event(), threading.Event(), threading.Event()
        with Client(self.root.parent / "second") as second, ThreadPoolExecutor(1) as pool:
            b = second.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            controller.capacity.directory = second._controller.capacity.directory = (
                self.root.parent / "shared-leases"
            )
            other = second._controller.capacity.lease

            def queued(*a, **kw):
                waiting.set()
                return other(*a, **kw)

            def send(url, payload, **kw):
                if "Bravo" in str(payload):
                    second_sent.set()
                return reply("PASS" if "acceptance checker" in str(payload) else "Done")

            def check(*a, **kw):
                in_gap.set()
                self.assertTrue(waiting.wait(3))
                self.assertFalse(second_sent.wait(0.15))
                return original(*a, **kw)

            self.post.side_effect = send
            with (
                patch.object(controller, "_run_rubric_check", side_effect=check),
                patch.object(second._controller.capacity, "lease", side_effect=queued),
            ):
                first = pool.submit(
                    self.client.ask,
                    "Say Alpha",
                    worker=self.worker,
                    plan=False,
                    max_calls=2,
                    deadline=5,
                )
                self.assertTrue(in_gap.wait(3))
                self.assertEqual(
                    second.ask("Say Bravo", worker=b, plan=False, max_calls=2, deadline=8), "Done"
                )
                self.assertEqual(first.result(timeout=5), "Done")
            self.assertEqual(self.post.call_count, 4)
            self.assertIn("Alpha", str(self.post.call_args_list[1]))

    def test_owner_note_inflight_cost(self):
        from myrmia import Job

        for position in (1, 2):
            for limit in (3 + position, 4 + position):
                self.post.reset_mock()
                accepted = []

                def send(url, payload, **kw):
                    if self.post.call_count == position:
                        try:
                            run.guide("Use a town in Somerset.")
                            accepted.append(True)
                        except ValueError as exc:
                            self.assertIn("calls", str(exc))
                            accepted.append(False)
                    return reply("PASS" if "acceptance checker" in str(payload) else "Taunton")

                self.post.side_effect = send
                run = self.client.submit(
                    Job(
                        "Name a town.",
                        self.worker,
                        "Check",
                        subtasks=[dict(goal="Find a town", check="Check it")],
                        max_calls=limit,
                    )
                )
                run.wait(5)
                self.assertEqual(accepted, [limit == 4 + position])
                self.assertEqual(run.status, "completed", run.snapshot()["run"])
                self.assertEqual(self.post.call_count, limit if accepted[0] else 4)

    def test_guide_inflight_cost(self):
        for limit in (2, 3):
            self.post.reset_mock()
            run = self.client.submit_prompt(
                "Name a town", worker=self.worker, max_calls=limit, plan=False
            )

            def send(*a, **kw):
                if self.post.call_count == 1:
                    if limit == 2:
                        with self.assertRaises(ValueError):
                            run.guide("Use a town in Somerset")
                    else:
                        run.guide("Use a town in Somerset")
                return reply("PASS" if self.post.call_count == limit else "Taunton")

            self.post.side_effect = send
            self.assertEqual(run.wait(5).status, "completed", run.snapshot()["run"])
            self.assertEqual(self.post.call_count, limit)

    def test_guide_rejects_short_revision(self):
        self.post.side_effect = [reply("Hello."), reply("PASS")]
        run = self.client.submit_prompt(
            "Say hello.", worker=self.worker, max_calls=3, plan=False
        ).wait()
        with self.assertRaisesRegex(ValueError, "2 calls"):
            run.guide("Say it more formally.")
        self.assertEqual(run.status, "completed")
        self.assertEqual(run.artifacts()[0].read_text(), "Hello.")

    def test_cli_guide_preserves_delivery(self):
        from myrmia.cli import main

        run = self.client.submit_prompt(
            "Explain the bug.", worker=self.worker, plan=False, max_calls=2
        )
        for target in ([], ["--task", run.snapshot()["run"]["root_task_id"]]):
            with self.assertRaisesRegex(SystemExit, "new request"):
                main(
                    [
                        "--state-dir",
                        str(self.state),
                        "guide",
                        run.id,
                        "--note",
                        "Provide a patch.",
                        *target,
                    ]
                )
        self.assertEqual(self.client._store.list_guidance(run.id), [])

    def cli(self, *args):
        from myrmia.cli import main
        from contextlib import redirect_stdout
        import io

        with redirect_stdout(io.StringIO()) as out:
            main(["--state-dir", str(self.state), *args])
        return out.getvalue().strip()

    def test_cli_default_service_slot(self):
        import threading
        import time

        runs = []
        for name, opts in (
            ("implicit", []),
            ("explicit", ["--endpoint", "http://127.0.0.1:1234/v1"]),
        ):
            self.cli("workers", "add", "--id", name, "--model", "mock", "--cost", "0", *opts)
            rid = self.cli(
                "submit", "Say A", "--worker", name, "--check", "Correct", "--max-calls", "2"
            )
            runs.append(self.client.run(rid))
        busy = threading.Lock()
        overlaps = []

        def send(url, payload, *args, **kwargs):
            if not busy.acquire(blocking=False):
                overlaps.append(url)
                busy.acquire()
            try:
                time.sleep(0.04)
                return reply("PASS" if "acceptance checker" in str(payload) else "A")
            finally:
                busy.release()

        self.post.side_effect = send
        for run in runs:
            self.assertEqual(run.wait(5).status, "completed")
            self.assertEqual(self.client.usage(run.id)["estimated_usd"], 0)
        self.assertEqual(overlaps, [])
        self.assertEqual(self.post.call_count, 4)
        self.post.side_effect = [reply("OK")]
        self.cli("workers", "test", "--id", "implicit")

    def test_queued_adapter_change(self):
        from unittest.mock import Mock

        substitute = Mock(
            side_effect=lambda req: "PASS" if "acceptance checker" in req.prompt else "Other"
        )
        other = self.client.scripted("review", substitute)

        def switch(*args, **kwargs):
            self.cli(
                "workers",
                "add",
                "--id",
                worker,
                "--kind",
                "scripted",
                "--model",
                other,
                "--cost",
                "0",
            )
            return reply("A") | {"model": "mock"}

        for preflight in (True, False):
            worker = "local" + str(preflight)
            self.cli(
                "workers",
                "add",
                "--id",
                worker,
                "--model",
                "mock",
                "--cost",
                "0",
                "--endpoint",
                "http://127.0.0.1:18543/v1",
            )
            run = self.client.submit_prompt(
                "Say A", worker=worker, sole_model=True, max_calls=2, plan=False
            )
            self.post.side_effect = switch
            if preflight:
                switch()
            run.wait(4)
            substitute.assert_not_called()
            self.assertNotEqual(run.status, "completed")
            self.assertEqual(run.snapshot()["run"]["calls_made"], int(not preflight))

    def test_cli_preserves_cost(self):
        from myrmia.cli import main
        from contextlib import redirect_stdout
        import io

        def invoke(*args):
            with redirect_stdout(io.StringIO()) as out:
                main(["--state-dir", str(self.state), *args])
            return out.getvalue().strip()

        invoke(
            "workers",
            "add",
            "--id",
            "priced",
            "--endpoint",
            "http://127.0.0.1:18543/v1",
            "--model",
            "mock",
            "--cost",
            "0.01",
        )
        with self.assertRaisesRegex(ValueError, "enabled local"):
            self.client._change(
                "submit", worker="priced", goal="Answer", check="Correct", cloud_budget=0.02
            )
        args = (
            "submit",
            "Answer",
            "--worker",
            "priced",
            "--check",
            "Correct",
            "--max-calls",
            "2",
            "--cloud-budget",
        )
        with self.assertRaisesRegex(SystemExit, "Invalid cloud budget"):
            invoke(*args, "-1")
        with self.assertRaisesRegex(SystemExit, "budget"):
            invoke(*args, "0.01")
        rid = invoke(*args, "0.02")
        self.post.side_effect = [reply("A"), reply("PASS")]
        run = self.client.run(rid).wait(4)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(run.snapshot()["run"]["cloud_budget"], 0.02)
        self.assertEqual(run.snapshot()["run"]["budget_charged"], 0.02)
        with self.assertRaisesRegex(ValueError, "budget"):
            run.resume("Say more", max_calls=2)
        self.assertEqual(run.status, "completed")

        from myrmia import browser

        def check(source, criterion, ask, report, *args, **kw):
            try:
                browser._review_reply(ask, browser.PLAN, "plan", report)
            except ValueError as error:
                return None, str(error)
            ask("Evaluate", "verdict")
            return True, "OK"

        rid = invoke(
            "submit",
            "Create a single HTML page",
            "--worker",
            "priced",
            "--check",
            "Shows hello",
            "--max-calls",
            "8",
            "--cloud-budget",
            "0.03",
        )
        self.post.side_effect = [
            reply("<html>hello</html>"),
            reply("invalid"),
            reply('{"actions":[]}'),
            reply("PASS"),
        ]
        with patch("myrmia.browser.check", side_effect=check):
            run = self.client.run(rid).wait(4)
            self.assertEqual(run.snapshot()["run"]["budget_charged"], 0.02)
            self.assertEqual(run.status, "needs_test")
            aid = next(
                e["detail"]["attempt"] for e in run.events() if e["type"] == "test_requested"
            )
            with self.assertRaisesRegex(ValueError, "Two remaining"):
                self.client._controller.test_candidate(run.id, aid)

    def test_unpinned_cli_uses_selected_worker(self):
        from myrmia.cli import main

        with self.assertRaisesRegex(SystemExit, "insufficient calls"):
            main(
                [
                    "--state-dir",
                    str(self.state),
                    "submit",
                    "Write a single HTML page.",
                    "--check",
                    "Test in a browser",
                    "--max-calls",
                    "2",
                ]
            )
        self.assertEqual(self.trace()["request"]["goal"], "Write a single HTML page.")
        self.post.assert_not_called()

    def test_advice_preserves_timed_board_draft(self):
        from myrmia import allocation
        from myrmia.submission import intake

        wid = self.client.add_worker("mock-local", endpoint="http://127.0.0.1:1234/v1")
        goal = "List two colors"
        with intake(self.client._store, "fixture", goal) as s:
            w = self.client._store.get_worker(wid)
            for op in ("draft", "solve", "verify"):
                for _ in range(3):
                    allocation.timing(s, w, op, 24, True)
        self.post.return_value = reply(PLAN)
        with patch("myrmia.openjev.assess", return_value=("", None, False)) as advice:
            result = self.client.draft(goal, wid, max_calls=4, deadline=100)
            self.assertEqual(result["title"], "Compare")
            advice.assert_not_called()
        self.assertEqual(self.post.call_count, 1)

    def selection_folder(self):
        folder = self.root.parent / "switch"
        folder.mkdir()
        (folder / "a.txt").write_text("ALPHAMARKER")
        (folder / "b.txt").write_text("BETAMARKER")
        return folder

    def test_queued_selection_budget(self):
        folder = self.selection_folder()
        (folder / "b.txt").write_text("b" * 17000 + "BANANA")
        for limit in (2, 3):
            run = self.client.submit_prompt(
                "Use only a.txt. What is its final word?",
                worker=self.worker,
                project=folder,
                plan=False,
                max_calls=limit,
            )
            self.post.reset_mock()
            if limit == 2:
                with self.assertRaisesRegex(ValueError, "needs 3 calls"):
                    run.guide("Use only b.txt instead.")
                self.assertFalse(self.client._store.list_guidance(run.id))
                turns = ["ALPHAMARKER", "PASS"]
            else:
                run.guide("Use only b.txt instead.")
                turns = ['MYRMIA {"read":1,"offset":17000}', "BANANA", "PASS"]
            self.post.assert_not_called()
            self.post.side_effect = [reply(t) for t in turns]
            run.wait(4)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            self.assertEqual(run.artifacts()[0].read_text(), turns[-2])
            self.assertEqual(self.post.call_count, limit)

    def test_recipient_reread(self):
        folder = self.root.parent / "tiny"
        folder.mkdir()
        raw = "data " * 172 + "MARKER"
        (folder / "src").write_text(raw)
        self.get.return_value["default_generation_settings"]["n_ctx"] = 4096
        for command, expected, pooled in [
            ('{"read":0,"offset":0}', True, False),
            ('{"read":0,"offset":0}', True, True),
            ('{"read":0,"offset":858}', False, False),
            ('{"list":0}', False, False),
            ('{"read":0,"offset":858}', False, True),
            ('{"list":0}', False, True),
        ]:
            with self.subTest(command=command):
                self.post.side_effect = [reply(t) for t in (raw * 2, "MYRMIA " + command, "PASS")]
                run = self.client.submit_prompt(
                    "Repeat the complete contents of src twice with no separator.",
                    worker=self.worker,
                    project=folder,
                    plan=False,
                    max_calls=5,
                    shared_pool=pooled,
                ).wait(4)
                self.assertEqual(bool(run.artifacts()), expected, run.snapshot()["run"])

    def test_child_artifact(self):
        from myrmia import Job

        goal = "Return a plain text answer."
        child = dict(goal="Save a table as evidence.csv.", check="Delivers evidence.csv")
        job = Job(goal, self.worker, "Correct", max_calls=4, subtasks=[child])
        for action in (self.client.preview, self.client.submit):
            with self.assertRaisesRegex(ValueError, "evidence.csv"):
                action(job)
        self.post.assert_not_called()
        self.post.side_effect = [
            reply(json.dumps(dict(json.loads(PLAN), subtasks=[child]))),
            reply("Okay"),
            reply("PASS"),
        ]
        run = self.client.submit_prompt(goal, worker=self.worker, max_calls=5).wait(5)
        self.assertEqual(run.status, "completed")
        self.assertTrue(
            any(
                e["kind"] == "discarded_plan" and "evidence.csv" in e["data"]["reason"]
                for e in run.submission_trace()["events"]
            )
        )
        self.post.side_effect = [reply(t) for t in ("yes", "PASS", "Okay", "PASS")]
        text = Job(
            goal,
            self.worker,
            "Correct",
            max_calls=4,
            subtasks=[dict(goal="List the columns.", check="Complete")],
        )
        self.assertEqual(self.client.submit(text).wait(5).status, "completed")

    def test_completed_wait_and_resume_share_cleanup_boundary(self):
        from concurrent.futures import Future
        from threading import Event, Thread
        from myrmia import Job

        self.post.side_effect = [reply("AMBER"), reply("PASS")]
        run = self.client.submit(Job("Find the word.", self.worker, "Accurate", max_calls=2))
        controller = self.client._controller
        self.assertEqual(run.wait(5).status, "completed")
        # The synchronous check has no producer callback that could remove our stand-in.
        attempts = self.client._store.list_attempts(run_id=run.id)
        aid = next(a["id"] for a in attempts if a["kind"] == "verify")
        pending = Future()
        with controller._inflight_lock:
            controller._inflight.update({aid: pending, "other": Future()})
        try:
            with self.assertRaises(TimeoutError):
                run.wait(0)
            with self.assertRaisesRegex(ValueError, "outstanding calls"):
                run.resume("Be concise.")
            pending.set_result(None)
            self.assertIs(run.wait(0), run)
            with self.assertRaisesRegex(ValueError, "Describe what"):
                run.resume("")
        finally:
            controller._forget(aid)
            controller._forget("other")

        # Model a board thread registering an already finished worker.
        entered, release = Event(), Event()

        def delayed(*args):
            entered.set()
            release.wait(5)
            return pending

        with patch.object(controller._executor, "submit", delayed):
            task = Thread(target=controller._submit_attempt, args=(aid, lambda: None), daemon=True)
            task.start()
            try:
                self.assertTrue(entered.wait(2))
                with self.assertRaises(TimeoutError):
                    run.wait(0)
            finally:
                release.set()
            task.join(timeout=2)
            self.assertFalse(task.is_alive())
        self.assertNotIn(aid, controller._inflight)
        self.assertIs(run.wait(0), run)

    def test_child_revision(self):
        from myrmia import Job

        folder = self.root.parent / "brief"
        folder.mkdir()
        files = {"a.txt": "AMBER", "b.txt": "BLUE"}
        for name, value in files.items():
            (folder / name).write_text(value)
        for inputs in (dict(files=files), dict(project=folder)):
            run = self.client.submit(
                Job(
                    "Find the word.",
                    self.worker,
                    "Accurate",
                    subtasks=[dict(goal="Use only a.txt. Read it.", check="Check.")],
                    max_calls=4,
                    **inputs,
                )
            )
            child = run.id + ":part-1"
            for text in ("Use only b.txt instead.", "Use b.txt instead.", "Return a patch."):
                with self.assertRaisesRegex(ValueError, "new request"):
                    run.guide(text, task=child)
            self.assertEqual(self.client._store.list_guidance(run.id), [])
            run.guide("Use only a.txt. Be concise.", task=child)
            self.post.side_effect = [reply(t) for t in ("AMBER", "PASS", "AMBER", "PASS")]
            self.assertEqual(run.wait(5).status, "completed")
            with self.assertRaisesRegex(ValueError, "new request"):
                run.resume("Use only b.txt instead.", task=child)
            self.assertEqual(run.status, "completed")
            self.assertEqual(run.artifacts()[0].read_text(), "AMBER")

    def test_failed_sample_keeps_forecast(self):
        from myrmia import allocation
        from myrmia.submission import intake

        goal = "List two colors"
        worker = self.client._store.get_worker(self.worker)
        with intake(self.client._store, "fixture", goal) as sample:
            for role, n in (("solve", 40), ("verify", 10)):
                for _ in range(3):
                    allocation.timing(sample, worker, role, n, True)
            allocation.timing(sample, worker, "solve", 45, False)
        with self.assertRaisesRegex(ValueError, "forecast_miss"):
            self.client.submit_prompt(
                goal, worker=self.worker, deadline=30, max_calls=2, plan=False
            )
        self.post.assert_not_called()

    def test_retry_after_clock_change(self):
        import time
        from unittest.mock import patch

        self.client.close()
        with Client(self.state, repair_limit=1, task_attempt_limit=1) as client:
            for replies, count in (
                ([reply("C"), reply("FAIL wrong")] * 3, 4),
                ([ConnectionRefusedError("down")] * 2, 1),
            ):
                self.post.side_effect = [
                    reply("A"),
                    reply("PASS"),
                    *replies,
                    reply("B"),
                    reply("PASS"),
                ]
                run = client.submit_prompt("Say A", worker=self.worker, plan=False).wait(5)
                self.assertEqual(run.status, "completed")
                self.post.reset_mock()
                run.resume("Say B", max_calls=None, deadline=None)
                now = time.time
                with patch("time.time", side_effect=lambda: now() - 5):
                    run.wait(5)
                self.assertEqual(self.post.call_count, count)
                self.assertNotEqual(run.status, "completed")

    def test_flat_child_scope(self):
        from myrmia import Job

        def job(extra):
            return Job(
                "Report both.",
                self.worker,
                "Accurate",
                files={"a.txt": "AMBER", "b.txt": "EXCLUDED" + extra},
                subtasks=[dict(goal="Use only a.txt. Read it.", check="Check.")],
                max_calls=12,
            )

        for method in (self.client.preview, self.client.submit):
            with self.assertRaisesRegex(ValueError, "shared document digest"):
                method(job("z" * 12000))
        self.post.assert_not_called()
        self.post.side_effect = [reply(t) for t in ("AMBER", "PASS", "AMBER and EXCLUDED", "PASS")]
        run = self.client.submit(job("")).wait(4)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        for call in self.post.call_args_list[:2]:
            self.assertIn("AMBER", str(call))
            self.assertNotIn("EXCLUDED", str(call))
        self.assertIn("EXCLUDED", str(self.post.call_args_list[2]))

    def test_only_list_ends_before_purpose(self):
        files = {"a.txt": "AMBER", "b.txt": "EXCLUDED"}
        goal = "Use only a.txt to determine whether b.txt is needed."
        self.post.side_effect = [reply(t) for t in (PLAN, "No", "PASS")]
        self.client.draft(goal, self.worker, files=files)
        self.assertEqual(self.client.ask(goal, worker=self.worker, files=files, max_calls=2), "No")
        for call in self.post.call_args_list:
            self.assertIn("AMBER", str(call))
            self.assertNotIn("EXCLUDED", str(call))
        entries = self.trace()["files"]
        self.assertEqual(project.exclusive(entries, "Use only a.txt and b.txt to compare."), {0, 1})
        self.assertEqual(project.exclusive(entries, "Use only a.txt when discussing b.txt."), {0})

    def test_desired_output_form(self):
        from myrmia import Job

        files = {"main.py": "print(1)"}
        patch_request = "Return the fix as a unified diff for main.py."
        edit = "Return a corrected main.py."
        for goal in (patch_request, edit):
            with self.assertRaisesRegex(ValueError, "Unmet requirement"):
                self.client.ask(goal, worker=self.worker, files=files, max_calls=2)
        with self.assertRaisesRegex(ValueError, "insufficient calls"):
            self.client.submit(Job(edit, self.worker, "Correct", files=files, max_calls=2))
        self.post.assert_not_called()
        self.post.side_effect = [reply("I recommend a fix."), reply("PASS")]
        self.assertFalse(
            self.client.submit(Job(patch_request, self.worker, "Correct", files=files, max_calls=2))
            .wait(4)
            .artifacts()
        )
        self.post.side_effect = [reply("It prints 1."), reply("PASS")]
        self.assertEqual(
            self.client.ask(
                "What does main.py do? No need to write a patch.",
                worker=self.worker,
                files=files,
                max_calls=2,
            ),
            "It prints 1.",
        )

    def test_modified_artifact_requests(self):
        for goal in (
            "Can you build a complicated app from these requirements?",
            "Please build a simple website.",
            "Create an updated patch for main.py.",
        ):
            with self.assertRaisesRegex(ValueError, "Unmet requirement"):
                self.client.ask(goal, files={"main.py": "print(2)"}, worker=self.worker)
        self.post.assert_not_called()
        for goal in (
            "How do I build a complicated app?",
            "Write a summary of the proposed website.",
            "Give me suggestions for a simple website.",
        ):
            self.post.side_effect = [reply("Advice"), reply("PASS")]
            self.assertEqual(self.client.ask(goal, worker=self.worker, max_calls=2), "Advice")

    def test_no_inventory_selection(self):
        from myrmia import Job

        goal = "Use only main.py. What does it do?"
        for action in (self.client.submit, self.client.preview):
            for fields in (
                dict(instructions=goal),
                dict(subtasks=[dict(goal=goal, check="Check")]),
            ):
                with self.assertRaisesRegex(ValueError, "source selection"):
                    action(Job("Summarize", self.worker, "Check", **fields))
        with self.assertRaisesRegex(ValueError, "source selection"):
            self.client.ask(goal, worker=self.worker)
        with self.assertRaisesRegex(ValueError, "source selection"):
            self.client.draft(goal, self.worker)
        with self.assertRaisesRegex(ValueError, "source selection"):
            self.client.ask("What does it do?", worker=self.worker, check=goal)
        self.post.assert_not_called()

    def test_patch_response_forms(self):
        for goal in (
            "What went wrong? Respond with a patch.",
            "Review the source. Deliverable: a patch for main.py.",
            "Can you reply with a unified diff?",
        ):
            with self.assertRaisesRegex(ValueError, "Unmet requirement"):
                self.client.ask(goal, worker=self.worker, files={"main.py": "pass"})
        self.post.assert_not_called()
        self.post.side_effect = [reply("Advice"), reply("PASS")]
        self.assertEqual(
            self.client.ask("How should I respond with a patch?", worker=self.worker, max_calls=2),
            "Advice",
        )

    def test_flat_source_selection(self):
        from myrmia import Job

        goal = "Use only a.txt. What is its last word?"
        for size in (0, 12000):
            files = {"a.txt": "AMBER", "b.txt": "EXCLUDED" + "z" * size}
            job = Job(goal, self.worker, "Check", files=files, max_calls=2)
            self.assertEqual(self.client.preview(job)["minimum"], 2)
            self.post.reset_mock()
            self.post.side_effect = [reply(t) for t in ("AMBER", "PASS", PLAN, "AMBER", "PASS")]
            self.assertEqual(
                self.client.ask(goal, worker=self.worker, files=files, max_calls=2), "AMBER"
            )
            self.assertEqual(
                self.client.original(self.trace()["id"], "b.txt"), files["b.txt"].encode()
            )
            self.client.draft(goal, self.worker, files=files, max_calls=3)
            self.assertEqual(self.client.submit(job).wait(5).status, "completed")
            for call in self.post.call_args_list:
                self.assertNotIn("EXCLUDED", str(call))
                self.assertIn("AMBER", str(call))
        self.post.reset_mock()
        with self.assertRaisesRegex(ValueError, "source selection"):
            self.client.ask("Use only missing.txt.", worker=self.worker, files=files)
        self.post.assert_not_called()

    def test_selection_reprices_children(self):
        from myrmia import Job

        self.post.side_effect = [
            reply(t) for t in ("ALPHAMARKER", "PASS") * 2 + ("BETAMARKER", "PASS") * 2
        ]
        job = Job(
            "Use only a.txt. What is its last word?",
            self.worker,
            "Accurate",
            subtasks=[dict(goal="Extract first line", check="Confirm")],
            project=self.selection_folder(),
            max_calls=4,
        )
        run = self.client.submit(job).wait(4)
        self.assertEqual(run.status, "completed")
        with self.assertRaisesRegex(ValueError, "needs 4 calls"):
            run.resume("Use only b.txt instead.", max_calls=2)
        self.assertEqual(run.artifacts()[0].read_text(), "ALPHAMARKER")
        old = run.submission_trace()["events"][-1]["id"]
        run.resume("Use only b.txt instead.", max_calls=4).wait(4)
        history = run.submission_trace()
        self.assertEqual(history["segments"][-1]["boundary"]["previous_submission_event"], old)
        self.assertTrue(
            any(e["kind"] == "source_selection" and e["id"] > old for e in history["events"])
        )
        self.assertEqual(run.status, "completed")
        self.assertEqual(self.post.call_count, 8)
        for call in self.post.call_args_list[4:]:
            self.assertIn("BETAMARKER", str(call))
            self.assertNotIn("ALPHAMARKER", str(call))

    def test_child_selection_notes(self):
        from myrmia import Job

        self.post.side_effect = [
            reply(t)
            for t in (
                'MYRMIA {"note":"shared ALPHAMARKER"}',
                "AMBER",
                "PASS",
                'MYRMIA {"notes":0}',
                "BETA",
                "PASS",
                "AMBER and BETA",
                "PASS",
            )
        ]
        run = self.client.submit(
            Job(
                "List both words.",
                self.worker,
                "Check both.",
                project=self.selection_folder(),
                subtasks=[
                    dict(goal=f"Use only {name}.txt. Read it.", check="Check.") for name in "ab"
                ],
                max_calls=8,
            )
        ).wait(5)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        sent = self.post.call_args_list
        self.assertIn("shared ALPHAMARKER", str(sent[2]))
        for call in sent[3:6]:
            self.assertNotIn("ALPHAMARKER", str(call))
        self.assertIn("shared ALPHAMARKER", str(sent[6]))
        self.assertTrue(any(e["kind"] == "note" for e in run.submission_trace()["events"]))

    def test_selection_notes(self):
        self.post.side_effect = [
            reply(t)
            for t in (
                'MYRMIA {"note":"ALPHAMARKER"}',
                'MYRMIA {"question":"Which source?"}',
                'MYRMIA {"notes":0}',
                "BETAMARKER",
                "PASS",
            )
        ]
        run = self.client.submit_prompt(
            "Use only a.txt. What is its last word?",
            project=self.selection_folder(),
            worker=self.worker,
            plan=False,
            max_calls=5,
        ).wait(4)
        q = run.submission_trace()["pending"][0]["id"]
        run.respond(q, "Use only b.txt instead.").wait(4)
        self.assertEqual(run.status, "completed")
        self.assertTrue(any(e["kind"] == "note" for e in run.submission_trace()["events"]))
        for call in self.post.call_args_list[2:]:
            self.assertNotIn("ALPHAMARKER", str(call))

    def test_reprice_attached_page(self):
        goal = "Build a single HTML page from the attached data."
        kwargs = dict(worker=self.worker, files={"data.txt": "word " * 460}, plan=False)
        for windows in ((4096, 4096), (32768, 4096)):
            with (
                self.subTest(windows=windows),
                patch("myrmia.documents.active_window", side_effect=windows),
            ):
                with self.assertRaisesRegex(ValueError, "at least 6|insufficient calls"):
                    self.client.submit_prompt(goal, max_calls=5, **kwargs)
        self.post.assert_not_called()
        from myrmia import browser

        def check(source, criterion, ask, *args, **kw):
            ask(browser.PLAN, "actions")
            ask(browser.JUDGE, "evaluate")
            return True, "Tested"

        self.get.return_value["default_generation_settings"]["n_ctx"] = 4096
        for limit in (6, 7):
            self.post.reset_mock()
            self.post.side_effect = [
                reply(t) for t in ("facts", "facts", "facts", "<html>Hi</html>", "actions", "PASS")
            ]
            with patch("myrmia.browser.check", side_effect=check):
                run = self.client.submit_prompt(
                    goal, max_calls=limit, **dict(kwargs, plan=limit == 7)
                )
                self.assertEqual(len(self.client._store.unfinished(run.id)), 6)
                self.assertEqual(run.wait(5).status, "completed", run.snapshot()["run"])
            self.assertEqual(self.post.call_count, 6)

    def test_selected_text_question_about_pdf(self):
        folder = self.selection_folder()
        (folder / "b.pdf").write_bytes(b"%PDF-1.7\x00")
        for goal in (
            "Use only a.txt to decide whether b.pdf is needed.",
            "Use only a.txt. Which PDF does it cite?",
        ):
            self.post.side_effect = [reply("No citation."), reply("PASS")]
            self.assertEqual(
                self.client.ask(goal, worker=self.worker, project=folder, max_calls=2),
                "No citation.",
            )
        self.post.reset_mock()
        with self.assertRaisesRegex(ValueError, "binary"):
            self.client.ask(
                "Use only a.txt. Also summarize b.pdf.", worker=self.worker, project=folder
            )
        self.post.assert_not_called()

    def test_comparison_and_destination(self):
        from myrmia import allocation

        self.assertFalse(
            allocation.outputs("Provide a comparison of the app and the website.", [])[3]
        )
        for goal in ("Save the changes to result.txt.", "Write the changes to updated.py."):
            self.assertEqual(allocation.outputs(goal, [])[2], goal.split()[-1][:-1])

    def test_source_mentions_and_outputs(self):
        from myrmia import Job

        files = {"main.py": "print(2)", "report.txt": "$4"}
        for goal in (
            "Give me a summary of the changes to main.py.",
            "Return the price according to report.txt, in dollars.",
        ):
            self.assertEqual(
                self.client.preview(Job(goal, self.worker, "Check", files=files))["minimum"], 2
            )
            self.post.side_effect = [reply("Answer"), reply("PASS")]
            self.assertEqual(
                self.client.ask(goal, worker=self.worker, files=files, max_calls=2), "Answer"
            )
        self.post.reset_mock()
        for goal in (
            "Provide a summary of this bug and a patch.",
            "Save the summary to report.txt.",
        ):
            with self.assertRaisesRegex(ValueError, "Unmet requirement"):
                self.client.ask(goal, worker=self.worker, files=files, max_calls=2)
        self.post.assert_not_called()

    def test_coordinated_deliverables(self):
        from myrmia import Job

        with self.assertRaisesRegex(ValueError, "Unmet requirement"):
            self.client.ask(
                "Could you write a short explanation and a patch?", worker=self.worker, max_calls=2
            )
        job = Job("Write report.md and results.csv.", self.worker, "Correct", max_calls=2)
        self.assertEqual(self.client.preview(job)["minimum"], 3)
        with self.assertRaises(ValueError):
            self.client.submit(job)
        for action in (self.client.preview, self.client.submit):
            with self.assertRaisesRegex(ValueError, "Unmet requirement"):
                action(
                    Job("Return a patch and an updated PDF.", self.worker, "Correct", max_calls=2)
                )
        self.post.assert_not_called()
        self.post.side_effect = [reply("Summary"), reply("PASS")]
        self.assertEqual(
            self.client.ask(
                "Write a summary of a.txt and b.txt.",
                worker=self.worker,
                files={"a.txt": "A", "b.txt": "B"},
                max_calls=2,
            ),
            "Summary",
        )

    def test_excluded_name_cannot_claim_read(self):
        folder = self.selection_folder()
        (folder / "a.txt").write_text("x" * 6000 + "LAST")
        self.post.side_effect = [
            reply('MYRMIA {"read":0,"offset":5500}'),
            reply("LAST"),
            reply("PASS"),
        ]
        run = self.client.submit_prompt(
            "Do not read b.txt. What is the last word?",
            worker=self.worker,
            project=folder,
            plan=False,
            max_calls=3,
        ).wait(4)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(self.post.call_count, 3)
        self.assertNotIn("BETAMARKER", str(self.post.call_args_list))
        self.assertIn("LAST", str(self.post.call_args_list[1]))

    def test_nested_exclusion_does_not_add_files(self):
        from myrmia import Job

        folder = self.selection_folder()
        (folder / "c.txt").write_text("OMITTED" * 3000)
        job = Job(
            "Use only a.txt and b.txt. Report both words.",
            self.worker,
            "Accurate",
            project=folder,
            subtasks=[
                dict(goal="Do not read b.txt. Identify the first word.", check="Check accuracy")
            ],
            max_calls=4,
        )
        self.assertEqual(self.client.preview(job)["minimum"], 4)
        self.post.side_effect = [reply(t) for t in ("first", "PASS", "both", "PASS")]
        run = self.client.submit(job).wait(5)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(self.post.call_count, 4)
        self.assertNotIn("OMITTED", str(self.post.call_args_list))
        self.assertNotIn("BETAMARKER", str(self.post.call_args_list[:2]))

    def test_excluded_source_instruction(self):
        folder = self.selection_folder()
        goal = "Read a.txt. Do not read b.txt. Summarize the allowed source."
        for inputs in (
            dict(project=folder),
            dict(files={"a.txt": "ALPHAMARKER", "b.txt": "BETAMARKER"}),
        ):
            self.post.reset_mock()
            self.post.side_effect = [reply(PLAN), reply("answer"), reply("PASS")]
            run = self.client.submit_prompt(goal, worker=self.worker, max_calls=3, **inputs).wait(4)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            self.assertEqual(self.post.call_count, 3)
            for call in self.post.call_args_list:
                self.assertNotIn("BETAMARKER", str(call))
                self.assertIn("ALPHAMARKER", str(call))
        self.post.reset_mock()
        with self.assertRaisesRegex(ValueError, "source selection"):
            self.client.submit_prompt(
                "Read a.txt. Do not read a.txt.", worker=self.worker, project=folder
            )
        self.post.assert_not_called()
        self.post.side_effect = [
            reply('MYRMIA {"read":1,"offset":0}'),
            reply("answer"),
            reply("PASS"),
        ]
        run = self.client.submit_prompt(
            goal, worker=self.worker, project=folder, plan=False, max_calls=3
        ).wait(4)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertIn("outside the requested source selection", str(self.post.call_args_list[1]))
        self.assertNotIn("BETAMARKER", str(self.post.call_args_list))

    def test_excluded_binary(self):
        from myrmia import Job

        folder = self.selection_folder()
        (folder / "b.pdf").write_bytes(b"%PDF-\x01\x02")
        goal = "Use only a.txt, not b.pdf. What is its last word?"
        job = Job(goal, self.worker, "Check", project=folder, max_calls=2)
        self.post.side_effect = [reply("ALPHAMARKER"), reply("PASS")]
        self.assertEqual(self.client.preview(job)["minimum"], 2)
        self.assertEqual(self.client.submit(job).wait(4).status, "completed")
        for call in self.post.call_args_list:
            self.assertIn("ALPHAMARKER", str(call))
            self.assertNotIn("BETAMARKER", str(call))

    def test_paged_workspace_write(self):
        from myrmia import Job, DocumentOptions

        goal = "Modify main.py to print 2."
        job = Job(
            goal,
            self.worker,
            "Changes implemented.",
            files={"main.py": "print(1)"},
            max_calls=3,
            documents=DocumentOptions(evidence_fraction=0.6, context=32768),
        )
        for action in (self.client.preview, self.client.submit):
            with self.assertRaisesRegex(ValueError, "workspace"):
                action(job)
        with self.assertRaisesRegex(ValueError, "workspace"):
            self.client._change(
                "draft",
                worker=self.worker,
                goal=goal,
                paged=True,
                attachments=[dict(name="main.py", content="print(1)")],
            )
        self.post.assert_not_called()

    def test_project_lookups_and_notes_share_spare_calls(self):
        folder = self.root.parent / "values"
        folder.mkdir()
        (folder / "values.txt").write_text("x" + "".join("x" * 2999 + letter for letter in "ABCD"))
        for required, pooled in ((False, False), (True, False), (False, True), (True, True)):
            self.post.reset_mock()
            goal = "Which four letters are hidden in values.txt?"
            turns = []
            if required:
                goal = "Read values.txt at byte offsets 3000, 6000, 9000 and 12000. " + goal
                turns.append('MYRMIA {"note":"single letters"}')
            turns += [f'MYRMIA {{"read":0,"offset":{pos}}}' for pos in (3000, 6000, 9000, 12000)]
            turns += ["ABCD", "PASS"]
            self.post.side_effect = [reply(t) for t in turns]
            run = self.client.submit_prompt(
                goal,
                worker=self.worker,
                project=folder,
                plan=False,
                max_calls=len(turns),
                shared_pool=pooled,
            ).wait(5)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            self.assertEqual(self.post.call_count, len(turns))
            if pooled and required:
                messages = [
                    e["data"]["payload"]["messages"][-1]["content"]
                    for e in run.submission_trace()["events"]
                    if e["kind"] == "send"
                ]
                for message in messages[1:5]:
                    self.assertIn("outstanding required evidence", message)
                    self.assertNotIn("Final call", message)
                self.assertIn("Final call", messages[5])

    def test_write_at_page_limit(self):
        from myrmia import Job

        self.get.return_value["default_generation_settings"]["n_ctx"] = 65536
        folder = self.root.parent / "code"
        folder.mkdir()
        (folder / "main.py").write_text("x" * 55000)
        positions = range(5000, 35000, 2000)
        goal = (
            "Read main.py at byte offsets "
            + ", ".join(map(str, positions))
            + ". Modify main.py to print 2."
        )

        def job(limit):
            return Job(goal, self.worker, "Updated main.py", project=folder, max_calls=limit)

        self.assertEqual(self.client.preview(job(18))["minimum"], 18)
        with self.assertRaises(ValueError):
            self.client.submit(job(17))
        args = json.dumps(dict(path="main.py", content="print(2)"))
        tool = dict(id="last", type="function", function=dict(name="write_file", arguments=args))
        self.post.side_effect = [
            reply(f'MYRMIA {{"read":0,"offset":{pos}}}') for pos in positions
        ] + [reply(tools=[tool]), reply(None), reply("PASS")]
        run = self.client.submit(job(18)).wait(6)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(self.post.call_count, 18)
        self.assertEqual(run.artifacts()[0].read_text(), "print(2)")
        self.assertNotIn("Finish now without another request", str(self.post.call_args_list[15]))
        self.post.reset_mock()
        self.post.side_effect = [reply('MYRMIA {"note":"unnecessary"}'), reply("extra")]
        run = self.client.submit(job(19)).wait(5)
        self.assertEqual(run.status, "failed")
        self.assertEqual(self.post.call_count, 1)
        self.assertIn("required reads", run.snapshot()["run"]["error"])

    def test_long_workspace_write(self):
        from myrmia import Job

        goal = "Modify the logic in the summary function."
        job = Job(
            goal,
            self.worker,
            "Changes implemented.",
            files={"main.py": "print(1)\n" + "#" * 9500},
            max_calls=4,
        )
        args = json.dumps(dict(path="main.py", content="print(2)"))
        tool = dict(id="file", type="function", function=dict(name="write_file", arguments=args))
        self.post.side_effect = [reply("facts"), reply(tools=[tool]), reply(None), reply("PASS")]
        run = self.client.submit(job).wait(4)
        self.assertIn("tools", self.post.call_args_list[1].args[1])
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual([f.name for f in run.artifacts()], ["main.py"])

    def test_distinct_ranges(self):
        from myrmia import Job

        folder = self.root.parent / "ranges"
        folder.mkdir()
        (folder / "a.txt").write_text("x" * 6000 + "APPLE" + "x" * 4995 + "BANANA")
        for other in (6010, 11000):
            goal = f"Read a.txt at byte offset 6000. Read a.txt at byte offset {other}. Return both words."
            calls = 3 if other == 6010 else 4
            job = Job(goal, self.worker, "Correct", project=folder, max_calls=calls)
            self.assertEqual(self.client.preview(job)["minimum"], calls)
            for valid in (False, True):
                turns = (
                    [f'MYRMIA {{"read":0,"offset":{other}}}']
                    if not valid
                    else ['MYRMIA {"read":0,"offset":6000}']
                )
                if valid and calls == 4:
                    turns.append('MYRMIA {"read":0,"offset":11000}')
                self.post.side_effect = [reply(t) for t in turns + ["Answer", "PASS"]]
                run = self.client.submit_prompt(
                    goal, worker=self.worker, project=folder, max_calls=calls, plan=False
                ).wait(5)
                self.assertEqual(bool(run.artifacts()), valid, run.snapshot()["run"])

    def test_job_and_revised_ranges(self):
        from myrmia import Job

        folder = self.root.parent / "ranges"
        folder.mkdir()
        for name in ("LICENSE", "README"):
            (folder / name).write_text("x" * 6000 + "FIRST" + "x" * 4995 + "LAST")
        both = "Read LICENSE and README at byte offset 6000."

        def job(goal):
            return Job(goal, self.worker, "Check the words", project=folder, max_calls=4)

        for question in (both, "Read LICENSE at byte offset 6000 and README at byte offset 11000."):
            self.assertEqual(self.client.preview(job(question))["minimum"], 4)
        run = self.client.submit_prompt(
            "What are their last words?",
            worker=self.worker,
            project=folder,
            plan=False,
            max_calls=3,
        )
        with self.assertRaisesRegex(ValueError, "4 calls"):
            run.guide(both)
        self.assertFalse(self.client._store.list_guidance(run.id))
        run.halt()
        self.post.side_effect = [
            reply('MYRMIA {"read":0,"offset":11000}'),
            reply("LAST"),
            reply("PASS"),
        ]
        run = self.client.submit(job("Read LICENSE at byte offset 11000.")).wait(5)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        note = "Read LICENSE at byte offset 6000. List that word too."
        with self.assertRaisesRegex(ValueError, "3 calls"):
            run.resume(note, max_calls=2)
        self.post.side_effect = [
            reply('MYRMIA {"read":0,"offset":6000}'),
            reply("FIRST LAST"),
            reply("PASS"),
        ]
        self.assertEqual(run.resume(note, max_calls=3).wait(5).status, "completed")
        self.assertIn("FIRST", str(self.post.call_args.args[1]))

    def test_retained_read_positions(self):
        folder = self.selection_folder()
        for name in ("a.txt", "b.txt"):
            (folder / name).write_text("x" * 6000 + "FIRST" + "x" * 4995 + "LAST")
        goal = "Read a.txt and b.txt at byte offset 6000."
        for initial in (True, False):
            run = self.client.submit_prompt(
                goal if initial else "Compare the two words.",
                worker=self.worker,
                project=folder,
                plan=False,
                max_calls=4,
            )
            if not initial:
                run.guide(goal)
            run.guide("Use only a.txt and b.txt.")
            due = self.client._store.reads_due(run.id)
            self.assertEqual(
                sorted((item["files"], item["offsets"]) for item in due.values()),
                [([0], [6000]), ([1], [6000])],
            )
            self.post.side_effect = [
                reply('MYRMIA {"read":0,"offset":11000}'),
                reply("wrong"),
                reply("PASS"),
            ]
            self.assertFalse(run.wait(4).artifacts())

    def test_sampled_offset(self):
        from myrmia import Job

        folder = self.root.parent / "sampled"
        folder.mkdir()
        (folder / "a.txt").write_text("A" + "x" * 1399 + "A" + "x" * 8000)
        goal = "Read a.txt at byte offset 0. Which letter is at this position?"
        self.assertEqual(
            self.client.preview(Job(goal, self.worker, "Correct", project=folder))["minimum"], 2
        )
        self.post.side_effect = [reply("A"), reply("PASS")]
        self.assertEqual(
            self.client.ask(goal, worker=self.worker, project=folder, plan=False, max_calls=2), "A"
        )
        self.post.reset_mock()
        self.get.return_value["default_generation_settings"]["n_ctx"] = 3600
        self.post.side_effect = [
            reply('MYRMIA {"read":0,"offset":6000}'),
            reply("X"),
            reply("PASS"),
        ]
        run = self.client.submit_prompt(
            goal.replace("offset 0", "offset 1400"),
            worker=self.worker,
            project=folder,
            plan=False,
            max_calls=4,
        ).wait(5)
        self.assertFalse(run.artifacts())
        self.assertNotIn("xxxAxxx", str(self.post.call_args_list))

    def test_mixed_sampled_offset(self):
        folder = self.selection_folder()
        (folder / "a.txt").write_text("x" * 700 + "MARKER")
        (folder / "b.txt").write_text("x" * 8000 + "SECOND" + "x" * 2000)
        goal = "Read a.txt at byte offset 700. Read b.txt at byte offset 8000. Which words do you find?"
        for size in (4096, 32768):
            self.get.return_value["default_generation_settings"]["n_ctx"] = size
            self.post.reset_mock()
            self.post.side_effect = [
                reply('MYRMIA {"read":1,"offset":8000}'),
                reply("Answer"),
                reply("PASS"),
            ]
            run = self.client.submit_prompt(
                goal, worker=self.worker, project=folder, plan=False, max_calls=3
            ).wait(5)
            self.assertEqual(bool(run.artifacts()), size == 32768, run.snapshot()["run"])
            if size == 32768:
                self.assertIn("MARKER", str(self.post.call_args.args[1]))
                self.assertIn("SECOND", str(self.post.call_args.args[1]))

    def test_directory_timing(self):
        folder = self.root.parent / "directory"
        folder.mkdir()
        (folder / "a.txt").write_text("x" * 6000 + "BANANA")
        goal = "Read a.txt at byte offset 6000. Which word do you find?"

        def job(seconds):
            return self.client.submit_prompt(
                goal, worker=self.worker, project=folder, max_calls=3, plan=False, deadline=seconds
            )

        for _ in range(3):
            self.post.side_effect = [
                reply('MYRMIA {"read":0,"offset":6000}'),
                reply("BANANA"),
                reply("PASS"),
            ]
            run = job(4).wait(5)
            self.assertEqual(run.status, "completed")
            self.assertEqual(
                [
                    e["data"]["operation"]
                    for e in run.submission_trace()["events"]
                    if e["kind"] == "service"
                ],
                ["solve", "read", "verify"],
            )
        self.post.reset_mock()
        with self.assertRaisesRegex(ValueError, "forecast_miss"):
            job(0.27)
        self.post.assert_not_called()

    def test_exclusive_read_list(self):
        from myrmia import Job

        folder = self.selection_folder()
        for name in "ab":
            (folder / f"{name}.txt").write_text("z" * 17000 + name)
        goal = "Read only a.txt and b.txt. List the last word of each file."
        for parts, minimum in (([], 4), ([dict(goal=goal, check="Both words")], 6)):
            job = Job(goal, self.worker, "Both words", project=folder, subtasks=parts)
            self.assertEqual(self.client.preview(job)["minimum"], minimum)
        with self.assertRaises(ValueError):
            self.client.submit_prompt(
                goal, worker=self.worker, project=folder, plan=False, max_calls=3
            )
        self.post.assert_not_called()

    def test_utf8_read_prices(self):
        from myrmia import Job

        folder = self.selection_folder()
        (folder / "a.txt").write_text("x" * 5000 + "🏡" + "x" * 1018 + "🏡TAIL")
        for start, end, cost in ((5000, 6021, 3), (5000, 6022, 4), (5003, 6024, 4)):
            goal = f"Read a.txt at byte offsets {start} and {end}. Identify both characters."
            job = Job(goal, self.worker, "Both characters", project=folder)
            self.assertEqual(self.client.preview(job)["minimum"], cost)
            turns = [f'MYRMIA {{"read":0,"offset":{start}}}']
            if cost == 4:
                turns.append(f'MYRMIA {{"read":0,"offset":{end}}}')
            self.post.side_effect = [
                reply(t) for t in turns + ["🏡 and " + ("x" if cost == 3 else "🏡"), "PASS"]
            ]
            run = self.client.submit_prompt(
                goal, worker=self.worker, project=folder, plan=False, max_calls=cost
            ).wait(5)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_multiple_named_reads(self):
        from myrmia import Job

        folder = self.selection_folder()
        for name, word in zip("ab", ("APPLE", "BANANA")):
            (folder / f"{name}.txt").write_text("z" * 17000 + word)
        goal = "Read a.txt and b.txt at byte offset 17000. List the last word of each file."
        for split in (False, True):
            parts = [dict(goal=goal, check="Both words")] if split else []
            limit = 6 if split else 4

            def job(calls):
                return Job(
                    goal, self.worker, "Both words", project=folder, subtasks=parts, max_calls=calls
                )

            self.assertEqual(self.client.preview(job(limit))["minimum"], limit)
            with self.assertRaises(ValueError):
                self.client.submit(job(limit - 1))
            with self.assertRaises(ValueError):
                self.client.submit_prompt(
                    goal, project=folder, worker=self.worker, max_calls=3, plan=False
                )
            for offset in (None, 5000, 17000):
                turns = ['MYRMIA {"read":0,"offset":17000}']
                if offset:
                    turns.append(f'MYRMIA {{"read":1,"offset":{offset}}}')
                valid = offset == 17000
                turns += ["APPLE and BANANA" if valid else "APPLE and ORANGE", "PASS"] * (1 + split)
                self.post.side_effect = [reply(t) for t in turns]
                run = (
                    self.client.submit(job(limit))
                    if split
                    else self.client.submit_prompt(
                        goal, project=folder, worker=self.worker, max_calls=4, plan=False
                    )
                ).wait(5)
                self.assertEqual(bool(run.artifacts()), valid, run.snapshot()["run"])
                reads = [
                    e["data"]["file"]
                    for e in run.submission_trace()["events"]
                    if e["kind"] == "source_read"
                ]
                self.assertEqual(reads, [0, 1] if valid else [0])
                if valid:
                    self.assertIn("BANANA", str(self.post.call_args.args[1]))

    def test_independent_child_discovery(self):
        from myrmia import Job

        folder = self.selection_folder()
        for name, word in zip("ab", ("APPLE", "BANANA")):
            (folder / f"{name}.txt").write_text("x" * 17000 + word)
        goal = "Read both a.txt and b.txt at byte offset 17000. List the last word of each file."
        parts = [
            dict(goal=f"Use only {name}.txt. Read byte offset 17000.", check="Correct final word")
            for name in "ab"
        ]

        def job(limit):
            return Job(
                goal, self.worker, "Accurate", project=folder, max_calls=limit, subtasks=parts
            )

        self.assertEqual(self.client.preview(job(7))["minimum"], 8)
        with self.assertRaisesRegex(ValueError, "insufficient calls"):
            self.client.submit(job(7))
        self.post.assert_not_called()
        # Exercise automatic splitting cold. Completed manual runs provide
        # execution timings that can suppress an unmeasured optional draft.
        for manual in (False, True):
            turns = [] if manual else [json.dumps(dict(json.loads(PLAN), subtasks=parts))]
            turns += [
                'MYRMIA {"read":0,"offset":17000}',
                "APPLE",
                "PASS",
                'MYRMIA {"read":1,"offset":17000}',
                "BANANA",
                "PASS",
                "APPLE and BANANA",
                "PASS",
            ]
            self.post.side_effect = [reply(t) for t in turns]
            run = (
                self.client.submit(job(8))
                if manual
                else self.client.submit_prompt(
                    goal, worker=self.worker, project=folder, max_calls=9
                )
            )
            run.wait(5)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            self.assertEqual(
                [
                    e["data"]["file"]
                    for e in run.submission_trace()["events"]
                    if e["kind"] == "source_read"
                ],
                [0, 1],
            )
            if manual:
                with self.assertRaisesRegex(ValueError, "needs 8 calls"):
                    run.resume("Use only a.txt and b.txt.", max_calls=7)
                self.post.side_effect = [reply(t) for t in turns]
                run.resume("Use only a.txt and b.txt.", max_calls=8).wait(5)
                self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.post.side_effect = [
            reply(t)
            for t in (
                'MYRMIA {"read":0,"offset":17000}',
                "APPLE",
                "PASS",
                "WRONG",
                "PASS",
                "APPLE and WRONG",
                "PASS",
            )
        ]
        run = self.client.submit(job(8)).wait(5)
        self.assertFalse(run.artifacts())

    def test_parent_discovery_with_child_scope(self):
        from myrmia import Job

        folder = self.selection_folder()
        for name, color in (("a.txt", "RED"), ("b.txt", "AMBER")):
            (folder / name).write_text("x" * 6000 + color)
        goal = "What is the last word of b.txt?"
        for manual in (False, True):
            for i, name in enumerate(("a.txt", "b.txt")):
                with self.subTest(manual=manual, name=name):
                    parts = [
                        dict(goal=f"Use only {name}. Find the last word.", check="Check the word.")
                    ]
                    color = "AMBER" if i else "RED"
                    turns = [] if manual else [json.dumps(dict(json.loads(PLAN), subtasks=parts))]
                    turns += [f'MYRMIA {{"read":{i},"offset":6000}}', color, "PASS", color, "PASS"]
                    self.post.side_effect = [reply(t) for t in turns]
                    if manual:
                        run = self.client.submit(
                            Job(
                                goal,
                                self.worker,
                                "Check",
                                subtasks=parts,
                                project=folder,
                                max_calls=6 - i,
                            )
                        )
                    else:
                        run = self.client.submit_prompt(
                            goal, worker=self.worker, project=folder, max_calls=7 - i
                        )
                    run.wait(4)
                    reads = [
                        e["data"]["file"]
                        for e in run.submission_trace()["events"]
                        if e["kind"] == "source_read"
                    ]
                    self.assertEqual(reads, [i])
                    self.assertEqual(self.client._store.discovery_pending(run.id), not i)
                    self.assertEqual(bool(run.artifacts()), bool(i), run.snapshot()["run"])

    def test_child_selection(self):
        from myrmia import Job

        folder = self.selection_folder()
        parts = [dict(goal="Use only a.txt. What is the word?", check="Check word from file.")]
        job = Job(
            "Use only b.txt. List code words.",
            self.worker,
            "Check",
            project=folder,
            subtasks=parts,
            max_calls=5,
        )
        for action in (self.client.preview, self.client.submit):
            with self.assertRaisesRegex(ValueError, "source selection"):
                action(job)
        self.post.assert_not_called()
        self.post.side_effect = [
            reply(x)
            for x in ('MYRMIA {"read":1,"offset":0}', "ALPHAMARKER", "PASS", "ALPHAMARKER", "PASS")
        ]
        run = self.client.submit(
            Job(
                "List code words.",
                self.worker,
                "Check",
                project=folder,
                subtasks=parts,
                max_calls=5,
            )
        ).wait(4)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        for call in self.post.call_args_list[:3]:
            self.assertNotIn("BETAMARKER", str(call))
            self.assertIn("ALPHAMARKER", str(call))
        self.assertIn("outside the requested source selection", str(self.post.call_args_list[1]))
        self.assertIn("BETAMARKER", str(self.post.call_args_list[-1]))

    def test_proposed_source_selection(self):
        from myrmia import Job

        folder = self.selection_folder()
        (folder / "b.txt").write_text("x" * 10000)
        goal = "What is the color?"
        proposal = dict(
            json.loads(PLAN),
            instructions="Use only a.txt.",
            subtasks=[dict(goal="Read the color", check="Color")],
        )
        self.post.side_effect = [
            reply(json.dumps(proposal)),
            reply("alpha"),
            reply("PASS"),
            reply("alpha"),
            reply("PASS"),
        ]
        fields = self.client.draft(goal, self.worker, project=folder, max_calls=5)
        data = self.trace()
        cost = next(e["data"] for e in data["events"] if e["kind"] == "proposal_cost")
        self.assertEqual(cost["minimum"] + cost["used"], 5)
        self.assertIsNone(data["request"]["options"]["instructions"])
        job = Job(goal, self.worker, project=folder, **fields)
        self.assertEqual(self.client.preview(job)["minimum"], 5)
        self.assertEqual(self.client.submit(job).wait(4).status, "completed")
        self.assertEqual(self.post.call_count, 5)

    def test_unresolved_source_selection(self):
        from myrmia import Job

        folder = self.selection_folder()
        for restriction, instructions in [
            ("missing.txt", ""),
            ("sub/a.txt", ""),
            ("a.txt and missing.txt", ""),
            ("a.txt", "Use only b.txt."),
        ]:
            job = Job(
                f"Use only {restriction}. What is its last word?",
                self.worker,
                "Correct",
                instructions=instructions,
                project=folder,
                max_calls=2,
            )
            for action in (self.client.preview, self.client.submit):
                with self.assertRaisesRegex(ValueError, "source selection"):
                    action(job)
        self.post.assert_not_called()

    def test_selection_control(self):
        from benchmarks.project_comparison import direct

        self.post.return_value = dict(reply("ALPHAMARKER"), model="mock")
        direct(
            self.client,
            self.worker,
            "Use only a.txt. What is its last word?",
            self.selection_folder(),
            calls=2,
        )
        self.assertIn("ALPHAMARKER", str(self.post.call_args))
        self.assertNotIn("BETAMARKER", str(self.post.call_args))

    def test_cold_multislot(self):
        import threading

        from myrmia import Job

        with Client(self.root.parent / "multislot", service_slots=2) as client:
            wid = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            a = client.submit(
                Job(
                    "Say Alpha",
                    wid,
                    "ok",
                    subtasks=[dict(goal=i, check="ok") for i in "xy"],
                    deadline=2,
                    max_calls=6,
                )
            )
            with self.assertRaisesRegex(ValueError, "earlier"):
                client.ask("Say Bravo", worker=wid, deadline=4, plan=False, max_calls=2)
            b = client.submit_prompt("Say Bravo", worker=wid, deadline=4, max_calls=3)
            self.post.assert_not_called()
            occupied = threading.Barrier(3, timeout=2)
            release = threading.Event()

            def send(url, payload, **kw):
                if not release.is_set():
                    occupied.wait()
                    self.assertTrue(release.wait(2))
                return reply("PASS" if "acceptance checker" in str(payload) else "answer")

            self.post.side_effect = send
            try:
                client._controller.tick()
                occupied.wait()
                self.assertEqual(self.post.call_count, 2)
                self.assertFalse(client._store.list_attempts(b.id))
            finally:
                release.set()

            # Bravo can finish in a spare slot while Alpha still needs integration.
            for run, calls in ((b, 2), (a, 6)):
                self.assertEqual(run.wait(4).status, "completed", run.snapshot()["run"])
                self.assertEqual([f.read_text() for f in run.artifacts()], ["answer"])
                row = run.snapshot()["run"]
                self.assertEqual((row["calls_made"], row["calls_reserved"]), (calls, calls))
                self.assertEqual((row["budget_charged"], row["budget_reserved"]), (0, 0))

    def test_cold_queue(self):
        self.post.side_effect = [reply("Alpha"), reply("PASS"), reply("Bravo"), reply("PASS")]
        a = self.client.submit_prompt(
            "Say Alpha", worker=self.worker, max_calls=2, plan=False, deadline=2
        )
        with self.assertRaisesRegex(ValueError, "earlier"):
            self.client.ask("Say Bravo", worker=self.worker, max_calls=2, plan=False, deadline=4)
        with self.assertRaisesRegex(ValueError, "earlier"):
            self.client.draft("Say Bravo", self.worker, max_calls=3, deadline=4)
        b = self.client.submit_prompt(
            "Say Bravo", worker=self.worker, max_calls=2, plan=False, deadline=4
        )
        with self.assertRaisesRegex(ValueError, "earlier"):
            b.wait(only=True)
        self.post.assert_not_called()
        self.assertEqual(b.wait(4).status, "completed")
        self.assertEqual(a.status, "completed")
        self.assertIn("Alpha", str(self.post.call_args_list[0]))

    def test_missing_named_input(self):
        from myrmia import Job

        self.post.side_effect = [reply("Prints 23"), reply("PASS")]
        for text in (
            "Read a.txt, b.txt, and c.txt. Which date changed?",
            "Use only a.txt. Read b.txt. What date does it give?",
        ):
            with self.assertRaisesRegex(ValueError, "source selection"):
                self.client.ask(
                    text, worker=self.worker, files={"a.txt": "A", "b.txt": "B"}, max_calls=2
                )
        goal = "Read the attached main.py. What does it print?"
        for files in ({}, {"other.py": "print(23)"}):
            for action in (self.client.ask, self.client.draft):
                with self.assertRaisesRegex(ValueError, "main.py"):
                    action(goal, worker=self.worker, files=files)
            with self.assertRaisesRegex(ValueError, "main.py"):
                self.client.submit(Job(goal, self.worker, "Correct", files=files))
            with self.assertRaisesRegex(ValueError, "main.py"):
                self.client.submit(
                    Job(
                        "Report the result.",
                        self.worker,
                        "Correct",
                        files=files,
                        subtasks=[dict(goal="Read main.py.", check="Correct")],
                    )
                )
        self.post.assert_not_called()
        self.assertEqual(
            self.client.ask("How do I read main.py?", worker=self.worker, plan=False), "Prints 23"
        )
        self.post.side_effect = [reply("Prints 23"), reply("PASS")]
        self.assertEqual(
            self.client.ask(goal, worker=self.worker, files={"main.py": "print(23)"}, plan=False),
            "Prints 23",
        )

    def test_cross_endpoint_capacity(self):
        from myrmia import allocation
        from myrmia.submission import intake

        goal = "List two colors"
        for threads in (1, 2):
            with tempfile.TemporaryDirectory() as d, Client(d, max_workers=threads) as client:
                for i in range(threads + 1):
                    wid = client.add_worker("mock", endpoint=f"http://127.0.0.1:{18543 + i}/v1")
                    with intake(client._store, "fixture", goal) as s:
                        for role in ("solve", "verify"):
                            for _ in range(3):
                                allocation.timing(s, client._store.get_worker(wid), role, 0.6, True)
                    if i == threads:
                        with self.assertRaisesRegex(ValueError, "forecast_miss"):
                            client.submit_prompt(
                                goal, worker=wid, plan=False, max_calls=2, deadline=2
                            )
                    else:
                        client.submit_prompt(goal, worker=wid, plan=False, max_calls=2, deadline=2)
        self.post.assert_not_called()

    def test_unknown_operation_gets_slack(self):
        from myrmia import allocation
        from myrmia.submission import intake

        goal = "List two colors"
        for measured in ("solve", "verify"):
            with tempfile.TemporaryDirectory() as d, Client(d) as client:
                wid = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
                with intake(client._store, "fixture", goal) as s:
                    for _ in range(3):
                        allocation.timing(s, client._store.get_worker(wid), measured, 0.16, True)
                self.post.side_effect = [reply("red blue"), reply("PASS")]
                run = client.submit_prompt(
                    goal, worker=wid, plan=False, max_calls=2, deadline=2
                ).wait(4)
                self.assertEqual(run.status, "completed")
                window = next(
                    e["data"] for e in run.submission_trace()["events"] if e["kind"] == "allowance"
                )
                # Protect the 2% save reserve and the measured operation.
                # Only a measured current operation can borrow for dispatch.
                spare = window["remaining_s"] * 0.98 - 0.2
                if measured == "solve":
                    self.assertAlmostEqual(window["seconds"], 0.2 + 0.01 * spare)
                    left = window["remaining_s"] * 0.98 - window["seconds"]
                    self.assertAlmostEqual(left, 0.99 * spare)
                else:
                    self.assertAlmostEqual(window["seconds"], spare)

    def test_partial_history(self):
        from myrmia import Job, allocation
        from myrmia.submission import intake

        goal = "List two colors"
        parts = [dict(goal="Name one", check="color")] * 2
        with Client(self.root.parent / "two-slots", service_slots=2) as client:
            wid = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            with intake(client._store, "fixture", goal) as s:
                for _ in range(3):
                    allocation.timing(s, client._store.get_worker(wid), "solve", 0.8, True)
            self.post.side_effect = [
                reply(json.dumps(dict(json.loads(PLAN), subtasks=parts))),
                reply("red, blue"),
                reply("PASS"),
            ]
            with self.assertRaisesRegex(ValueError, "forecast_miss"):
                client.submit(
                    Job(goal, wid, "Two colors", subtasks=parts, deadline=2.6, max_calls=7)
                )
            self.assertEqual(client.ask(goal, worker=wid, max_calls=7, deadline=2.6), "red, blue")
            self.assertEqual(self.post.call_count, 3)

    def test_conflicting_draft(self):
        self.check_conflicting_draft(self.worker)

    def test_isolated_on_another_service(self):
        self.check_conflicting_draft(
            self.client.add_worker("mock", endpoint="http://127.0.0.1:18544/v1")
        )

    def check_conflicting_draft(self, second):
        from myrmia import allocation
        from myrmia.submission import intake

        with intake(self.client._store, "fixture", "Say Alpha") as sample:
            worker = self.client._store.get_worker(self.worker)
            for role in ("solve", "verify", "draft"):
                for _ in range(3):
                    allocation.timing(sample, worker, role, 0.3, True)

        def send(url, payload, **kw):
            if "acceptance checker" in str(payload):
                return reply("PASS")
            return reply("Alpha" if "Alpha" in str(payload) else "Bravo")

        self.post.side_effect = send
        a = self.client.submit_prompt(
            "Say Alpha", worker=self.worker, max_calls=2, plan=False, deadline=3
        )
        with self.assertRaisesRegex(ValueError, "earlier"):
            self.client.ask("Say Bravo", worker=second, plan=False, max_calls=2, deadline=6)
        with self.assertRaisesRegex(ValueError, "earlier"):
            self.client.draft("Say Bravo", second, max_calls=3, deadline=6)
        b = self.client.submit_prompt("Say Bravo", worker=second, max_calls=3, deadline=6)
        with self.assertRaisesRegex(ValueError, "earlier"):
            b.wait(only=True)
        self.post.assert_not_called()
        for run in (a, b):
            self.assertEqual(run.wait(5).status, "completed")
        if second == self.worker:
            self.assertIn("Alpha", str(self.post.call_args_list[0]))
        self.assertEqual([r.artifacts()[0].read_text() for r in (a, b)], ["Alpha", "Bravo"])

    def test_replace_selected_source(self):
        for pick in (1, 2):
            self.post.side_effect = [
                reply('MYRMIA {"read":2,"offset":17000}'),
                reply('MYRMIA {"question":"Which file?"}'),
                reply(f'MYRMIA {{"read":{pick},"offset":17000}}'),
                reply("a ending" if pick == 1 else "b ending"),
                reply("PASS"),
            ]
            run = self.client.submit_prompt(
                "Use only b/notes. What is its last line?",
                project=self.root,
                worker=self.worker,
                max_calls=5,
                plan=False,
            ).wait()
            q = run.submission_trace()["pending"][0]["id"]
            with self.assertRaisesRegex(ValueError, "selection"):
                run.respond(q, "Also read a/notes.")
            run.respond(q, "Use a/notes instead.").wait()
            self.assertEqual(bool(run.artifacts()), pick == 1)
            self.assertEqual(
                [
                    e["data"]["file"]
                    for e in run.submission_trace()["events"]
                    if e["kind"] == "source_read"
                ],
                [2, 1] if pick == 1 else [2],
            )

    def test_revised_source(self):
        self.post.side_effect = [
            reply('MYRMIA {"read":2,"offset":17000}'),
            reply('MYRMIA {"question":"Which source?"}'),
            reply('MYRMIA {"read":1,"offset":17000}'),
            reply("a ending"),
            reply("PASS"),
        ]
        run = self.client.submit_prompt(
            "What does the source end with?",
            worker=self.worker,
            project=self.root,
            max_calls=4,
            plan=False,
        ).wait()
        q = run.submission_trace()["pending"][0]["id"]
        note = "Use only a/notes to answer. Find its last line."
        with self.assertRaisesRegex(ValueError, "needs 3 calls"):
            run.respond(q, note)
        run.resume(max_calls=3)
        self.assertEqual(run.respond(q, note).wait().status, "completed")
        self.assertEqual(
            [
                e["data"]["file"]
                for e in run.submission_trace()["events"]
                if e["kind"] == "source_read"
            ],
            [2, 1],
        )

    def test_accepted_source(self):
        from myrmia import Job

        for field in ("instructions", "check"):
            fields = dict(check="Correct.")
            fields[field] = "Use only a/notes to answer. Find its last line."
            self.post.side_effect = [
                reply('MYRMIA {"read":2,"offset":17000}'),
                reply("b ending"),
                reply("PASS"),
            ]
            job = Job("What is the answer?", self.worker, project=self.root, max_calls=3, **fields)
            run = self.client.submit(job).wait()
            self.assertFalse(run.artifacts())
            self.assertFalse(
                any(e["kind"] == "source_read" for e in run.submission_trace()["events"])
            )

    def test_source_and_separate_output(self):
        from myrmia import Job

        files = {"main.py": "print(1)"}
        goal = "Fix main.py. Build a single HTML page explaining the fix."
        with self.assertRaisesRegex(ValueError, "Unmet"):
            self.client.submit_prompt(
                goal, worker=self.worker, files=files, max_calls=3, plan=False
            )
        for text in (goal, "Fix main.py in place. Save the test results as tests.json."):
            job = Job(text, self.worker, "Verify both", files=files, max_calls=3)
            for action in (self.client.preview, self.client.submit):
                with self.assertRaisesRegex(ValueError, "Unmet"):
                    action(job)
        with self.assertRaisesRegex(ValueError, "Unmet"):
            self.client.submit(
                Job(
                    "Update the source files.",
                    self.worker,
                    "Correct",
                    files=files,
                    instructions="Save your explanation as report.txt.",
                )
            )
        self.post.assert_not_called()
        self.client.preview(
            Job(
                "Modify main.py and return the modified source as result.py.",
                self.worker,
                "Correct",
                files=files,
                max_calls=2,
            )
        )
        self.client.preview(
            Job(
                "Build a single HTML page. Add a button to filter the data.",
                self.worker,
                "Correct",
                files=files,
                max_calls=3,
            )
        )

    def test_duplicate_source_name(self):
        folder = self.root.parent / "paths"
        (folder / "sub").mkdir(parents=True)
        (folder / "a.txt").write_text("x" * 10000 + "AMBER")
        (folder / "sub" / "a.txt").write_text("x" * 10000 + "BLUE")
        for pick in (0, 1):
            self.post.side_effect = [
                reply(f'MYRMIA {{"read":{pick},"offset":10000}}'),
                reply("BLUE" if pick else "AMBER"),
                reply("PASS"),
            ]
            run = self.client.submit_prompt(
                "Use only sub/a.txt. What is its last word?",
                project=folder,
                worker=self.worker,
                max_calls=3,
                plan=False,
            ).wait()
            self.assertEqual(bool(run.artifacts()), pick == 1)
            self.assertEqual(
                [
                    e["data"]["file"]
                    for e in run.submission_trace()["events"]
                    if e["kind"] == "source_read"
                ],
                [1] if pick else [],
            )

    def test_selected_source_before_unrelated_index(self):
        from myrmia import Job

        folder = self.root.parent / "many"
        folder.mkdir()
        (folder / "z.txt").write_text("AMBER")
        (folder / "b.txt").write_text("EXCLUDED")
        for count, goal in [(0, "Use only z.txt, not b.txt."), (100, "Use only z.txt.")]:
            with self.subTest(count=count):
                for n in range(count):
                    (folder / f"other_{n:04d}.txt").write_text("EXCLUDED")
                prompt = goal + " What is its last word?"
                job = Job(prompt, self.worker, "Correct", project=folder, max_calls=2)
                self.assertEqual(self.client.preview(job)["minimum"], 2)
                self.post.reset_mock()
                self.post.side_effect = [reply("AMBER"), reply("PASS")]
                self.assertEqual(
                    self.client.ask(
                        prompt, project=folder, worker=self.worker, max_calls=2, plan=False
                    ),
                    "AMBER",
                )
                for call in self.post.call_args_list:
                    self.assertIn("AMBER", str(call))
                    self.assertNotIn("EXCLUDED", str(call))
                if count:
                    selections = {101}
                    from myrmia import submission

                    s = submission.load(self.client._store, self.trace()["id"])
                    view = json.loads(project.overview(s.root, s.files, 1800, selections))
                    self.assertEqual(view["samples"][0]["id"], 101)
                    self.assertEqual(view["next"], 0)

    def test_exclusive_discovery(self):
        from myrmia import Job

        folder = self.root.parent / "single"
        folder.mkdir()
        (folder / "a.txt").write_text("AMBER")
        (folder / "b.txt").write_text("EXCLUDED" + "x" * 10000 + "BLUE")
        goal = "Use only a.txt. What is its last word?"
        for name, minimum in (("a.txt", 2), ("b.txt", 3)):
            job = Job(
                goal.replace("a.txt", name), self.worker, "Correct", project=folder, max_calls=2
            )
            self.assertEqual(self.client.preview(job)["minimum"], minimum)
        self.post.side_effect = [reply("AMBER"), reply("PASS")]
        run = self.client.submit_prompt(
            goal, project=folder, worker=self.worker, max_calls=2, plan=False
        ).wait()
        self.assertEqual(run.status, "completed")
        for call in self.post.call_args_list:
            self.assertIn("AMBER", str(call))
            self.assertNotIn("EXCLUDED", str(call))
        self.post.side_effect = [
            reply('MYRMIA {"question":"Which file?"}'),
            reply("AMBER"),
            reply("PASS"),
        ]
        run = self.client.submit_prompt(
            "What is the last word?", project=folder, worker=self.worker, max_calls=3, plan=False
        ).wait()
        q = run.submission_trace()["pending"][0]["id"]
        self.assertEqual(run.respond(q, "Use only a.txt.").wait().status, "completed")
        self.assertNotIn("EXCLUDED", str(self.post.call_args))

    def test_discovery_requires_new_relevant_bytes(self):
        folder = self.root.parent / "color"
        folder.mkdir()
        (folder / "a.txt").write_text("unrelated")
        (folder / "b.txt").write_text("x" * 6000 + "AMBER")
        for file_id, offset, good in [(0, 0, False), (1, 0, False), (1, 5500, True)]:
            with self.subTest(file=file_id, offset=offset):
                self.post.side_effect = [
                    reply("MYRMIA " + json.dumps(dict(read=file_id, offset=offset))),
                    reply("AMBER" if good else "RED"),
                    reply("PASS"),
                ]
                run = self.client.submit_prompt(
                    "What is the last word of b.txt?",
                    project=folder,
                    worker=self.worker,
                    plan=False,
                    max_calls=3,
                ).wait(4)
                self.assertEqual(bool(run.artifacts()), good)
                events = run.submission_trace()["events"]
                if good:
                    self.assertEqual(
                        [e["data"]["mandatory"] for e in events if e["kind"] == "allowance"],
                        [3, 2, 1],
                    )
                self.assertEqual(any(e["kind"] == "source_read" for e in events), good)

    def test_browser_guidance_keeps_required_download(self):
        self.post.return_value = reply("<html><button>Go</button></html>")
        with patch("myrmia.browser.check", return_value=(None, "Test required")) as check:
            run = self.client.submit_prompt(
                "Build a single HTML page.",
                check="Click Go.",
                worker=self.worker,
                plan=False,
                max_calls=3,
            )
            run.guide("Clicking Go must download budget.csv.")
            run.wait(4)
        self.assertIn("budget.csv", check.call_args.args[1])
        attempt = next(
            e["detail"]["attempt"] for e in run.events() if e["type"] == "test_requested"
        )
        with self.assertRaisesRegex(ValueError, "budget.csv|export|download"):
            run.record_test(attempt, True, "clicked")

    def test_browser_criterion_keeps_required_download(self):
        from myrmia import review

        goal = "Build a single HTML page. Clicking Run must download budget.csv."
        self.post.return_value = reply("<html>Run</html>")
        with patch("myrmia.browser.check", return_value=(None, "Test required")) as check:
            run = self.client.submit_prompt(
                goal, check="Click Run.", worker=self.worker, plan=False, max_calls=3
            ).wait(4)
        rubric = check.call_args.args[1]
        self.assertIn(goal, rubric)
        self.assertIn("Click Run.", rubric)
        self.assertEqual(review.required_exports(rubric), ["budget.csv"])
        attempt = next(
            e["detail"]["attempt"] for e in run.events() if e["type"] == "test_requested"
        )
        with self.assertRaisesRegex(ValueError, "budget.csv|export|download"):
            run.record_test(attempt, True, "clicked")

    def test_queued_draft_separates_service_from_wait(self):
        import time
        import threading
        from myrmia import allocation
        from myrmia.submission import intake

        with intake(self.client._store, "fixture", "Say Alpha") as sample:
            worker = self.client._store.get_worker(self.worker)
            for role in ("solve", "verify", "draft"):
                for _ in range(3):
                    allocation.timing(sample, worker, role, 0.3, True)
        entered = threading.Event()

        def send(url, payload, **kw):
            entered.set()
            time.sleep(0.28)
            if "Bravo" in str(payload):
                return reply(PLAN)
            return reply("PASS" if "acceptance checker" in str(payload["messages"]) else "Alpha")

        self.post.side_effect = send
        first = self.client.submit_prompt(
            "Say Alpha", worker=self.worker, max_calls=2, deadline=1.15, plan=False
        )
        self.client.step()
        self.assertTrue(entered.wait(3))
        draft = self.client.draft("Say Bravo", self.worker, max_calls=3, deadline=2.2)
        self.assertEqual(draft["title"], "Compare")
        self.assertEqual(first.wait(4).status, "completed")
        self.assertIn("Bravo", str(self.post.call_args.args[1]))

    def test_named_page_from_prompt(self):
        for goal, check in (
            ("Save a page as hello.html.", "Check the page"),
            ("Make a dashboard", "Save the page as hello.html."),
        ):
            with self.assertRaisesRegex(ValueError, "3 calls"):
                self.client.submit_prompt(
                    goal, worker=self.worker, check=check, plan=False, max_calls=2
                )
            self.post.return_value = reply("<html>Hi</html>")
            with patch("myrmia.browser.check", return_value=(True, "Tested")) as review:
                run = self.client.submit_prompt(
                    goal, worker=self.worker, check=check, plan=False, max_calls=3
                ).wait(4)
                self.assertEqual([p.name for p in run.artifacts()], ["hello.html"])
                review.assert_called_once()

    def test_exact_edit(self):
        from myrmia import Job

        job = Job(
            "Modify main.py to print 2.",
            self.worker,
            "print(2)",
            files={"main.py": "print(1)"},
            filename="result.py",
            max_calls=1,
        )
        self.assertEqual(self.client.preview(job)["minimum"], 1)
        for result in ("print(2)", "print(1)", "print(3)"):
            self.post.return_value = reply(result)
            run = self.client.submit(job)
            with self.assertRaisesRegex(ValueError, "different deliverable"):
                run.guide("Save it as other.py.")
            run.guide("Save it as result.py.")
            self.assertEqual(bool(run.wait(4).artifacts()), result == "print(2)")
            contract = next(
                e["data"] for e in run.submission_trace()["events"] if e["kind"] == "requirements"
            )
            self.assertEqual(contract["filename"], "result.py")

    def test_nested_review(self):
        run, results = nested_outputs(
            self.client, self.worker, self.root.parent / "nested", self.post
        )
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        review = "\n".join(m["content"] for m in self.post.call_args.args[1]["messages"])
        for name, body in results.items():
            self.assertIn(f"## {name}\n{body}", review)
        self.assertEqual({"/".join(p.parts[-2:]): p.read_text() for p in run.artifacts()}, results)

    def test_required_edits(self):
        from myrmia import Job

        files = {"main.py": "print(1)", "utils.py": "print(3)"}

        def write(path, content):
            args = json.dumps(dict(path=path, content=content))
            return dict(id=path, type="function", function=dict(name="write_file", arguments=args))

        main = write("main.py", "print(2)")
        other = write("utils.py", "print(4)")
        goal = "Update main.py and fix utils.py."
        for prompt, tools, good in [
            ("Fix main.py in place.", [write("report.json", "{}")], False),
            ("Fix main.py.", [write("other/main.py", "print(2)")], False),
            (goal, [main], False),
            ("Fix main.py and utils.py.", [main], False),
            (goal, [main, other], True),
            ("Modify main.py using utils.py as a reference.", [main], True),
        ]:
            with self.subTest(prompt=prompt, good=good):
                self.post.reset_mock()
                self.post.side_effect = [reply(tools=tools), reply(None), reply('PASS "print(2)"')]
                job = Job(
                    prompt, self.worker, "Make the requested change", files=files, max_calls=3
                )
                run = self.client.submit(job).wait(4)
                self.assertEqual(bool(run.artifacts()), good, run.snapshot()["run"])
                self.assertEqual(self.post.call_count, 2 + good)
        for content, good in [("print(1)", False), ("print(2)", True)]:
            self.post.side_effect = [reply(content), reply("PASS")]
            job = Job(
                "Fix main.py and return the modified source as result.py.",
                self.worker,
                "Correct",
                files=files,
                max_calls=2,
            )
            self.assertEqual(bool(self.client.submit(job).wait(4).artifacts()), good)

    def test_mandatory_workspace_write(self):
        from myrmia import Job
        from dataclasses import replace

        job = Job(
            "Modify main.py to print 2.",
            self.worker,
            "main.py prints 2",
            files={"main.py": "print(1)"},
            max_calls=2,
        )
        self.assertEqual(self.client.preview(job)["minimum"], 3)
        with self.assertRaisesRegex(ValueError, "insufficient calls"):
            self.client.submit(job)
        self.post.assert_not_called()
        args = json.dumps(dict(path="main.py", content="print(2)"))
        tool = dict(id="write", type="function", function=dict(name="write_file", arguments=args))
        self.post.side_effect = [reply(tools=[tool]), reply(None), reply("PASS")]
        run = self.client.submit(replace(job, max_calls=3)).wait(4)
        instructions = str(self.post.call_args_list[0].args[1]["messages"])
        self.assertIn("write_file", instructions)
        self.assertNotIn("Answer now", instructions)
        self.assertEqual([p.read_text() for p in run.artifacts()], ["print(2)"])
        self.assertEqual(
            [
                e["data"]["mandatory"]
                for e in run.submission_trace()["events"]
                if e["kind"] == "allowance"
            ],
            [3, 2, 1],
        )

    def test_reserved_review_keeps_its_slot(self):
        import time
        from myrmia import allocation
        from myrmia.submission import intake

        with intake(self.client._store, "fixture", "Say Alpha") as sample:
            worker = self.client._store.get_worker(self.worker)
            for role in ("solve", "verify"):
                for _ in range(3):
                    allocation.timing(sample, worker, role, 0.3, True)
        order = []

        def send(url, payload, **kw):
            name = "Alpha" if "Alpha" in str(payload["messages"]) else "Bravo"
            order.append(name)
            time.sleep(0.26)
            return reply("PASS" if "acceptance checker" in str(payload["messages"]) else name)

        self.post.side_effect = send
        runs = [
            self.client.submit_prompt(
                "Say " + name, worker=self.worker, max_calls=2, plan=False, deadline=limit
            )
            for name, limit in (("Alpha", 1.05), ("Bravo", 4))
        ]
        controller = self.client._controller
        original = controller._run_rubric_check

        def prepare(*args):
            # Give the second job a chance to race a still-reserved review.
            time.sleep(0.08)
            return original(*args)

        with patch.object(controller, "_run_rubric_check", side_effect=prepare):
            for run in runs:
                run.wait(5)
        self.assertEqual(order, ["Alpha", "Alpha", "Bravo", "Bravo"])
        self.assertEqual([r.status for r in runs], ["completed"] * 2)

    def test_existing_service_commitments(self):
        from myrmia import Job, allocation
        from myrmia.submission import intake

        goal = "List two colors"
        with intake(self.client._store, "fixture", goal) as sample:
            worker = self.client._store.get_worker(self.worker)
            for role in ("solve", "verify"):
                for _ in range(3):
                    allocation.timing(sample, worker, role, 30, True)
        job = Job(goal, self.worker, "Check", max_calls=2, deadline=90)
        first = self.client.submit(job)
        with self.assertRaisesRegex(ValueError, "forecast_miss"):
            self.client.submit(job)
        with self.assertRaisesRegex(ValueError, "forecast_miss"):
            self.client.submit_prompt(
                "List two of your favorite colors",
                worker=self.worker,
                plan=False,
                max_calls=2,
                deadline=60,
            )
        first.halt()
        self.client.submit(job).halt()
        # Force both callers to finish their initial estimate before linking.
        import threading
        from concurrent.futures import ThreadPoolExecutor

        barrier = threading.Barrier(2, timeout=5)
        original = allocation.decide
        local = threading.local()

        def wait_for_estimates(*args, **kw):
            result = original(*args, **kw)
            if not getattr(local, "waiting", False):
                local.waiting = True
                barrier.wait()
            return result

        with (
            patch.object(allocation, "decide", side_effect=wait_for_estimates),
            ThreadPoolExecutor(2) as pool,
        ):
            jobs = [pool.submit(self.client.submit, job) for _ in range(2)]
            errors = [str(j.exception()) for j in jobs if j.exception()]
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("forecast_miss", errors[0])
        self.post.assert_not_called()

    def test_cli_input_time_is_charged(self):
        import time
        from myrmia.cli import main

        self.client.close()
        source = self.root / "original.txt"
        source.write_text("red")
        read = Path.read_bytes

        def slow(path):
            if path == source:
                time.sleep(0.16)
            return read(path)

        for command, flags in (
            ("ask", ["--no-plan"]),
            ("ask", ["--queue"]),
            ("submit", ["--wait"]),
        ):
            for limit in ("0.12s", "invalid"):
                args = [
                    "--state-dir",
                    str(self.state),
                    command,
                    "Which color?",
                    "--worker",
                    self.worker,
                    "--check",
                    "Accurate",
                    "--input",
                    str(source),
                    "--max-calls",
                    "2",
                    "--deadline",
                    limit,
                    *flags,
                ]
                self.post.side_effect = [reply("red"), reply("PASS")]
                with patch.object(Path, "read_bytes", slow), self.assertRaises(SystemExit):
                    main(args)
                self.post.assert_not_called()
                with Client(self.state) as client:
                    item = client.trace(client.submissions()[0]["id"])
                    self.assertEqual(item["request"]["options"]["deadline"], limit)
                    self.assertEqual(item["status"], "stopped")
                    self.assertEqual(item["request"]["goal"], "Which color?")
                    self.assertEqual(client.original(item["id"], source.name), b"red")

    def test_cli_pinned_checked_submit_is_inspectable(self):
        from myrmia.cli import main
        from contextlib import redirect_stdout
        import io

        self.client.close()
        with redirect_stdout(io.StringIO()) as out:
            main(
                [
                    "--state-dir",
                    str(self.state),
                    "submit",
                    "Write a counter",
                    "--worker",
                    self.worker,
                    "--check",
                    "Correct counter",
                ]
            )
        with Client(self.state) as client:
            trace = client.trace(out.getvalue().strip())
            self.assertEqual(trace["request"]["goal"], "Write a counter")
            self.assertEqual(trace["run"]["calls_made"], 0)

    def test_versions_do_not_relabel_previous_publications(self):
        self.post.side_effect = [reply("A"), reply("PASS"), reply("B"), reply("PASS")]
        run = self.client.submit_prompt("Say A", worker=self.worker, plan=False).wait()
        run.resume("Now say B").wait()
        self.assertIn("Now say B", str(self.post.call_args_list[-1]))
        self.assertEqual(
            [r["current"] for r in run.submission_trace()["results"]], [False, False, False, True]
        )
        self.assertEqual(run.artifacts()[0].read_text(), "B")

    def test_crash_after_draft_send_carries_ledger(self):
        self.post.return_value = reply(PLAN)
        original = self.client._change(
            "draft", goal="A", worker=self.worker, trace=True, max_calls=3
        )
        key = original["submission_id"]
        with self.client._store.atomic():
            self.client._store._conn.execute(
                "UPDATE submissions SET status='received' WHERE id=?", (key,)
            )
        self.client.close()
        with Client(self.state) as client:
            self.assertEqual(client.trace(key)["status"], "draft_failed")
            with self.assertRaisesRegex(ValueError, "Reserve"):
                client._change(
                    "draft", goal="B", worker=self.worker, draft_id=key, trace=True, max_calls=3
                )
        self.assertEqual(self.post.call_count, 1)

    def test_verified_finish_required(self):
        for reason in ("error", "max_tokens", None):
            self.post.side_effect = [reply("A"), reply("PASS", finish=reason)]
            run = self.client.submit_prompt("Say A", worker=self.worker, plan=False).wait()
            self.assertEqual(run.status, "failed")
            self.assertFalse(run.artifacts())

    def test_queue_rechecks_authorization(self):
        import time

        selected = self.client._store.get_worker(self.worker)
        with self.client._controller.transport_slot(selected, 3, lambda: False):
            run = self.client.submit_prompt("Say A", worker=self.worker, plan=False)
            self.client.step()
            time.sleep(0.04)
            self.client.configure_worker(self.worker, enabled=False)
        self.assertEqual(run.wait(3).status, "failed")
        self.post.assert_not_called()

    def test_two_call_inline_source_is_not_just_an_index(self):
        self.post.side_effect = [reply("AMBER"), reply("PASS")]
        self.assertEqual(
            self.client.ask(
                "What is the last word?",
                files={"short.txt": "x " * 1024 + "AMBER"},
                worker=self.worker,
                max_calls=2,
                plan=False,
            ),
            "AMBER",
        )
        for call in self.post.call_args_list:
            self.assertIn("AMBER", str(call.args[1]["messages"]))

    def test_one_slot_siblings_get_distinct_windows(self):
        from myrmia import Job
        import time

        def send(url, payload, **kw):
            time.sleep(0.31)
            return reply("PASS" if "acceptance checker" in str(payload) else "A")

        self.post.side_effect = send
        job = Job(
            "Compare both lists",
            self.worker,
            "verify",
            max_calls=8,
            deadline=4,
            subtasks=[dict(goal="Read " + i, check="accurate") for i in "abc"],
        )
        run = self.client.submit(job).wait(6)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(self.post.call_count, 8)

    def test_worker_rechecks_active_capacity(self):
        from myrmia import DocumentOptions

        options = DocumentOptions(context=16384)
        run = self.client.submit_prompt(
            "Summarize the record",
            worker=self.worker,
            files={"data": "z" * 8200 + "SECRET"},
            documents=options,
            plan=False,
            max_calls=8,
        )
        self.get.return_value["default_generation_settings"]["n_ctx"] = 1024
        self.assertEqual(run.wait().status, "failed")
        with self.assertRaisesRegex(PromptError, "context"):
            self.client.ask("Say " + "z" * 1400, worker=self.worker, documents=options, plan=False)
        self.post.assert_not_called()

    def test_board_checker_sees_tail_and_digest(self):
        from myrmia import Job

        for window, n, marker in [(4096, 2296, "SECRET"), (16384, 8200, "READER")]:
            self.get.return_value["default_generation_settings"]["n_ctx"] = window
            self.post.side_effect = ([reply("READER")] if n > 7900 else []) + [
                reply("answer"),
                reply("PASS"),
            ]
            job = Job(
                "Summarize the record",
                self.worker,
                "Correct",
                files={"data": "z" * n + "SECRET"},
                max_calls=2 + int(n > 7900),
            )
            run = self.client.submit(job).wait()
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            for sent in self.post.call_args_list[-2:]:
                self.assertIn(marker, str(sent.args[1]["messages"]))

    def test_mixed_folder_and_output_requirements(self):
        from myrmia import Job

        goal = "What is the last line of a/notes?"
        job = Job(goal, self.worker, "Correct", project=self.root, max_calls=2)
        self.assertEqual(self.client.preview(job)["minimum"], 3)
        with self.assertRaisesRegex(ValueError, "insufficient calls"):
            self.client.submit(job)
        with self.assertRaisesRegex(ValueError, "ranges"):
            self.client.ask(goal, worker=self.worker, project=self.root, max_calls=2)
        with self.assertRaisesRegex(ValueError, "binary"):
            self.client.submit(
                Job(
                    "Read the attached PDF and summarize it",
                    self.worker,
                    "Correct",
                    project=self.root,
                )
            )
        self.post.assert_not_called()
        self.post.side_effect = [reply("contents"), reply("PASS")]
        run = self.client.submit(
            Job("Save a file as foo.md", self.worker, "Correct", max_calls=2)
        ).wait()
        self.assertEqual([p.name for p in run.artifacts()], ["foo.md"])

    def test_advice_and_requested_actions(self):
        from myrmia import allocation, resources

        for goal in [
            "Can you explain how to build a single HTML page?",
            "Which frameworks should I use for a single HTML page?",
            "Please tell me how to create a patch",
        ]:
            self.assertFalse(resources.page_request(goal))
            self.assertEqual(allocation.brief(goal, [{"text": True}])[0], "text")
        for goal in [
            "Could you apply a patch to fix these files?",
            "Please explain and update the source files.",
        ]:
            self.assertEqual(allocation.brief(goal, [{"text": True}])[0], "artifact")

    def test_clock_jump_during_intake(self):
        from myrmia.submission import intake

        with intake(self.client._store, "ask", "Read") as session:
            with patch("time.time", return_value=session.row["created"] - 120):
                session.limits(2, 5)
                self.assertLessEqual(session.remaining(), 5)

    def test_expiry_during_publication(self):
        import time

        original = Path.rename
        now = time.time()

        def delay(path, dest):
            nonlocal now
            result = original(path, dest)
            if dest.parent.name == "artifacts":
                now += 60
            return result

        with patch.object(Path, "rename", delay), patch("time.time", side_effect=lambda: now):
            self.post.side_effect = [reply("A"), reply("PASS")]
            run = self.client.submit_prompt(
                "Say A", worker=self.worker, plan=False, max_calls=2, deadline=30
            ).wait(4)
            self.assertEqual(run.status, "failed")
            self.assertFalse(run.artifacts())
            self.assertFalse(any(e["type"] == "artifact_published" for e in run.events()))
            self.assertTrue(any(e["type"] == "artifact_version" for e in run.events()))
            self.post.return_value = reply("<html>test</html>")
            self.post.side_effect = None
            with patch("myrmia.browser.check", return_value=(None, "Test required")):
                manual = self.client.submit_prompt(
                    "Build a single HTML page.",
                    worker=self.worker,
                    plan=False,
                    max_calls=3,
                    deadline=30,
                ).wait(4)
            attempt = next(
                e["detail"]["attempt"] for e in manual.events() if e["type"] == "test_requested"
            )
            with self.assertRaisesRegex(ValueError, "Stopped|expir"):
                manual.record_test(attempt, True, "checked in the browser")
            self.assertFalse(manual.artifacts())
            self.assertFalse(any(e["type"] == "artifact_published" for e in manual.events()))

    def test_timely_completion_survives_reopen_after_deadline(self):
        import time

        self.post.side_effect = [reply("A"), reply("PASS")]
        run = self.client.submit_prompt(
            "Say A", worker=self.worker, plan=False, max_calls=2, deadline=30
        )
        self.client.step()
        self.client.close()
        with patch("time.time", return_value=time.time() + 60), Client(self.state) as client:
            reopened = client.run(run.id).wait(2)
            self.assertEqual(reopened.status, "completed")
            self.assertEqual(reopened.artifacts()[0].read_text(), "A")
            self.assertTrue(reopened.submission_trace()["results"][-1]["current"])
            self.assertEqual(self.post.call_count, 2)

    def test_queue_failure_is_not_a_negative_verdict(self):
        from contextlib import nullcontext

        with tempfile.TemporaryDirectory() as d, Client(d) as client:
            worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            self.post.return_value = reply("candidate")
            with patch.object(
                client._store,
                "transport_slot",
                side_effect=[nullcontext(), ValueError("Stopped while queued for inference")],
            ):
                run = client.submit_prompt("Say A", worker=worker, plan=False, max_calls=6).wait()
            self.assertEqual(run.status, "failed")
            self.assertEqual(len(run.candidates()), 1)
            self.assertEqual(len(run.submission_trace()["attempts"]), 2)
            self.assertEqual(self.post.call_count, 1)

            self.assert_no_verdict(run)

    def assert_no_verdict(self, run):
        event = next(e["detail"] for e in run.events() if e["type"] == "check")
        self.assertIsNone(event["passed"])
        self.assertEqual(event["verdict"], "NO VERDICT")
        self.assertTrue(run.file(event["check"]).read_text().startswith("NO VERDICT\n"))
        self.assertFalse(run.artifacts())
        self.assertEqual(len(run.candidates()), 1)

    def test_unclear_review_versus_rejection(self):
        for answer in [reply("Looks fine"), reply("PASS", finish="length")]:
            self.post.side_effect = [reply("candidate"), answer]
            run = self.client.submit_prompt(
                "Say A", worker=self.worker, max_calls=2, plan=False
            ).wait(4)
            self.assert_no_verdict(run)
        self.post.side_effect = [reply("candidate"), reply("FAIL wrong")]
        run = self.client.submit_prompt("Say A", worker=self.worker, max_calls=2, plan=False).wait(
            4
        )
        check = next(e["detail"] for e in run.events() if e["type"] == "check")
        self.assertIs(check["passed"], False)
        self.assertTrue(run.file(check["check"]).read_text().startswith("FAIL\n"))

    def test_full_directory_metadata(self):
        folder = self.root.parent / "many"
        folder.mkdir()
        names = [f"example-{i:03}.txt" for i in range(99)]
        for name in names:
            (folder / name).write_text("Source Data")
        for field in ("file names", "paths", "extensions", "sizes", "bytes"):
            goal = f"List the {field} of all files."
            self.post.reset_mock()
            self.post.side_effect = [reply("candidate"), reply("PASS")]
            run = self.client.submit_prompt(
                goal, worker=self.worker, plan=False, project=folder, max_calls=2
            ).wait(5)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            for call in self.post.call_args_list:
                visible = str(call.args[1]["messages"])
                self.assertTrue(all(name in visible for name in names))
        self.get.return_value["default_generation_settings"]["n_ctx"] = 4096
        self.post.reset_mock()
        run = self.client.submit_prompt(
            "List the file names of all files.",
            worker=self.worker,
            plan=False,
            project=folder,
            max_calls=2,
        ).wait(5)
        self.assertEqual(run.status, "failed")
        self.assertIn("metadata", run.snapshot()["run"]["error"])
        self.post.assert_not_called()

    def test_metadata_in_answer(self):
        folder = self.root.parent / "bundle"
        folder.mkdir()
        (folder / "README.txt").write_text("This folder contains seismic records.")
        for i in range(20):
            (folder / f"f{i}.png").write_bytes(b"\x89PNG\x00")
        self.get.return_value["default_generation_settings"]["n_ctx"] = 4096
        self.post.side_effect = [
            reply("There are seismic records. No additional metadata."),
            reply("PASS"),
        ]
        run = self.client.submit_prompt(
            "What is the topic of the first file?",
            project=folder,
            worker=self.worker,
            plan=False,
            max_calls=2,
        ).wait(4)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_metadata_actions(self):
        folder = self.root.parent / "images"
        folder.mkdir()
        for i in (1, 2):
            (folder / f"f{i}.png").write_bytes(b"\x89PNG\x00" * i)
        for goal in ("Show the SHA256 of f1.png.", "Compare the file sizes of f1.png and f2.png."):
            self.post.side_effect = [reply("candidate"), reply("PASS")]
            run = self.client.submit_prompt(
                goal, project=folder, worker=self.worker, plan=False, max_calls=2
            ).wait(4)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
        with self.assertRaisesRegex(ValueError, "binary"):
            self.client.submit_prompt(
                "Show the metadata of f1.png and describe its contents.",
                project=folder,
                worker=self.worker,
                plan=False,
                max_calls=2,
            )

    def test_metadata_alone_does_not_require_a_page(self):
        from myrmia import Job

        folder = self.root.parent / "large"
        folder.mkdir()
        (folder / "data.txt").write_text("x" * 5000)
        for attribute in ("SHA-256", "MIME type", "file size"):
            goal = f"What is the {attribute} of data.txt?"
            self.assertEqual(
                self.client.preview(Job(goal, self.worker, "Check", project=folder))["minimum"], 2
            )
            self.post.side_effect = [reply("candidate"), reply("PASS")]
            run = self.client.submit_prompt(
                goal, project=folder, worker=self.worker, plan=False, max_calls=2
            ).wait(4)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
        mixed = "What is the SHA-256 of data.txt? Also find the final line."
        with self.assertRaises(ValueError):
            self.client.submit_prompt(
                mixed, project=folder, worker=self.worker, plan=False, max_calls=2
            )

    def test_required_metadata(self):
        import hashlib

        folder = self.root.parent / "metadata"
        folder.mkdir()
        raw = b"\x89PNG\x00"
        (folder / "image.png").write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        self.post.side_effect = [reply("candidate"), reply("PASS")]
        run = self.client.submit_prompt(
            "What is the SHA256 and MIME type of image.png?",
            project=folder,
            worker=self.worker,
            plan=False,
            max_calls=2,
        ).wait(4)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        for call in self.post.call_args_list:
            self.assertIn(digest, str(call))
            self.assertIn("image/png", str(call))
        self.post.reset_mock()
        self.get.return_value["default_generation_settings"]["n_ctx"] = 4096
        for n in range(100):
            (folder / f"image{n}.png").write_bytes(raw)
        run = self.client.submit_prompt(
            "List SHA-256 and MIME metadata for each file.",
            project=folder,
            worker=self.worker,
            plan=False,
            max_calls=2,
        ).wait(4)
        self.assertEqual(run.status, "failed")
        self.assertIn("metadata", run.snapshot()["run"]["error"])
        self.post.assert_not_called()

    def test_mixed_unreadable_sources(self):
        from myrmia import Job

        folder = self.root.parent / "mixed"
        folder.mkdir()
        (folder / "findings.pdf").write_bytes(b"%PDF-1.7\xff\x00")
        (folder / "notes.txt").write_text("notes")
        for goal in (
            "Summarize findings.pdf and ignore notes.txt.",
            "Read findings.pdf and explain how to reproduce Figure 8.",
            "Summarize the results of findings.pdf. How can I replicate the experiment?",
            "How do I replicate the experiment? First read findings.pdf.",
            "Ignore notes.txt and read findings.pdf.",
            "Summarize all attached files.",
            "Read every document in the folder.",
        ):
            job = Job(goal, self.worker, "Check", project=folder)
            for method in (self.client.preview, self.client.submit):
                with self.assertRaisesRegex(ValueError, "binary"):
                    method(job)
            with self.assertRaisesRegex(ValueError, "binary"):
                self.client.draft(goal, self.worker, project=folder)
            with self.assertRaisesRegex(ValueError, "binary"):
                self.client.submit_prompt(goal, worker=self.worker, project=folder, max_calls=2)
        for method in (self.client.preview, self.client.submit):
            with self.assertRaisesRegex(ValueError, "binary"):
                method(
                    Job(
                        "Answer in plain text.",
                        self.worker,
                        "Check",
                        project=folder,
                        max_calls=4,
                        subtasks=[dict(goal="Summarize findings.pdf.", check="Accurate")],
                    )
                )
        self.post.assert_not_called()
        for goal in (
            "Ignore findings.pdf. Summarize notes.txt.",
            "Summarize notes.txt and ignore findings.pdf.",
            "List the names and sizes of all files.",
            "How do I summarize a PDF?",
        ):
            self.post.side_effect = [reply("Notes"), reply("PASS")]
            self.assertEqual(
                self.client.ask(goal, worker=self.worker, project=folder, max_calls=2), "Notes"
            )

    def test_unreadable_sources_and_revisions(self):
        folder = self.root.parent / "pdf"
        folder.mkdir()
        (folder / "findings.pdf").write_bytes(b"%PDF-1.7\xff\x00")

        def start(prompt, calls=2):
            return self.client.submit_prompt(
                prompt, project=folder, worker=self.worker, max_calls=calls, plan=False
            )

        for goal in ("What does the attached document say?", "Summarize these files."):
            with self.assertRaisesRegex(ValueError, "binary"):
                start(goal)
        for goal in ("How do I read a PDF?", "What is the filename of the PDF?"):
            self.post.side_effect = [reply("Answer"), reply("PASS")]
            self.assertEqual(start(goal).wait(4).status, "completed")
        self.post.side_effect = [reply('MYRMIA {"question":"Which source?"}')]
        run = start("List findings.", 3).wait(4)
        q = run.submission_trace()["pending"][0]
        with self.assertRaisesRegex(ValueError, "binary"):
            run.respond(q["id"], "Read the attached PDF and summarize it.")

    def test_interruption_before_review(self):
        self.interrupt("review")

    def test_interruption_before_exact(self):
        self.interrupt("exact")

    def test_interruption_after_review(self):
        self.interrupt("PASS")

    def test_interruption_after_rejection(self):
        self.interrupt("FAIL incorrect")

    def interrupt(self, stage):
        import subprocess
        import sys

        self.client.close()
        code = """
import os, sys
from unittest.mock import patch
from myrmia import Client, Job
from tests.test_models import reply
client = Client(sys.argv[1])
worker, stage = sys.argv[2:]
stop = lambda *args, **kwargs: os._exit(45)
if stage in ("review", "exact"):
    client._store.claim_task = stop
else:
    client._controller._finish_check = stop
with patch("myrmia.workers.openai_compat._post_json", side_effect=[reply("ALPHA"),reply(stage)]), patch("myrmia.documents._get_json", return_value={}):
    if stage=="exact":
        client.submit(Job("Write ALPHA to result.txt",worker,"ALPHA",filename="result.txt",max_calls=1)).wait(5)
    else:
        client.submit_prompt("Return ALPHA", worker=worker, plan=False, max_calls=2).wait(5)
"""
        process = subprocess.run(
            [sys.executable, "-c", code, str(self.state), self.worker, stage], timeout=12
        )
        self.assertEqual(process.returncode, 45)
        self.post.return_value = reply("PASS")
        with Client(self.state, repair_limit=0) as client:
            run = client.run(client.submissions()[0]["run_id"]).wait(3)
            self.assertEqual([p.read_text() for p in run.candidates()], ["ALPHA"])
            self.assertEqual(run.snapshot()["run"]["calls_made"], 1 if stage == "exact" else 2)
            self.assertEqual(self.post.call_count, int(stage == "review"))
            if stage == "review":
                self.assertIn("ALPHA", str(self.post.call_args.args[1]))
            if stage.startswith("FAIL"):
                self.assertEqual(run.status, "failed")
                self.assertIn("incorrect", run.snapshot()["run"]["error"])
                self.assertFalse(run.artifacts())
            else:
                self.assertEqual(run.status, "completed")
                self.assertEqual(run.artifacts()[0].read_text(), "ALPHA")

    def test_requested_patch_with_explanation(self):
        from myrmia.board import output_name

        files = {"main.py": "print(1)"}
        for goal in (
            "Explain how the test fails and please provide a patch.",
            "How does this work and can you provide a patch?",
            "Explain how it works and also provide a patch for main.py.",
        ):
            with self.assertRaisesRegex(ValueError, "patch"):
                self.client.submit_prompt(
                    goal, worker=self.worker, files=files, plan=False, max_calls=2
                )
        self.post.assert_not_called()
        for suffix, expected in (("", "changes.patch"), (" and save it as fix.patch", "fix.patch")):
            self.assertEqual(
                output_name(
                    dict(goal="Provide a patch to main.py" + suffix + "."),
                    [dict(path="main.py", text=True)],
                ),
                expected,
            )

    def test_indirect_request(self):
        from myrmia import Job

        files = {"main.py": "print(1)"}
        for goal in (
            "I want you to modify main.py to print 2.",
            "I need a patch for main.py. Can you produce it?",
            "I'd like you to fix main.py.",
            "We would like a unified diff for main.py.",
        ):
            with self.subTest(goal=goal), self.assertRaisesRegex(ValueError, "Unmet requirement"):
                self.client.submit_prompt(goal, worker=self.worker, files=files, max_calls=2)
        self.post.assert_not_called()
        job = Job(
            "I want you to modify main.py to print 2.",
            self.worker,
            "Done",
            files=files,
            max_calls=2,
        )
        self.assertEqual(self.client.preview(job)["minimum"], 3)
        for goal in (
            "I need advice on how to write a patch for main.py.",
            "I want you to explain how to modify main.py.",
        ):
            self.post.side_effect = [reply("Advice"), reply("PASS")]
            self.assertEqual(
                self.client.ask(goal, worker=self.worker, files=files, max_calls=2), "Advice"
            )

    def test_advice_with_separate_deliverable(self):
        for goal in (
            "Explain how to fix main.py and also give me a unified diff.",
            "Please explain how to fix main.py and include a patch in your response.",
            "Explain how to fix main.py and provide the patch.",
        ):
            with self.subTest(goal=goal), self.assertRaisesRegex(ValueError, "patch"):
                self.client.submit_prompt(
                    goal, files={"main.py": "print(1)"}, worker=self.worker, max_calls=2
                )
        self.post.assert_not_called()

    def test_coordinated_advice(self):
        for question in (
            "Please explain how to create and apply a patch for main.py.",
            "How do I create and apply a patch?",
            "How can I design and build a single HTML page?",
        ):
            self.post.side_effect = [reply("Instructions"), reply("PASS")]
            self.assertEqual(
                self.client.ask(
                    question,
                    files={"main.py": "print(1)"},
                    worker=self.worker,
                    max_calls=2,
                    plan=False,
                ),
                "Instructions",
            )

    def test_pair_commitments_at_admission_and_in_queue(self):
        from myrmia import Job, allocation, resources
        from myrmia.submission import intake

        with tempfile.TemporaryDirectory() as d, Client(d, service_slots=2) as client:
            wid = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            goal = "Compare lists."
            with intake(client._store, "fixture", goal) as s:
                worker = client._store.get_worker(wid)
                for _ in range(3):
                    for operation in ("solve", "verify"):
                        allocation.timing(s, worker, operation, 8, True)
                s.finish("fixture")

            def job(seconds):
                return Job(
                    goal,
                    wid,
                    "check",
                    max_calls=8,
                    deadline=seconds,
                    subtasks=[dict(goal=i, check="ok") for i in "abc"],
                )

            with self.assertRaisesRegex(ValueError, "No admissible route"):
                client.submit(job(55))
            run = client.submit(job(65))
            with intake(client._store, "fixture", goal) as s:
                busy, unknown = allocation.commitments(s, worker)
                self.assertEqual(unknown, 0)
                self.assertEqual(max(end for _, _, end in busy), 60)
                graph = client._store.unfinished(run.id)
                steps = allocation._remaining_steps(
                    client._store, graph, {op: dict(conservative=10) for op in ("solve", "verify")}
                )
                self.assertEqual(resources.schedule(steps, 2).finish, 60)
                s.finish("fixture")
            self.post.assert_not_called()

    def test_future_parallel_phase(self):
        import threading
        from myrmia import Job, allocation
        from myrmia.submission import intake

        for shared, cold in ((True, None), (False, None), (True, "siblings"), (False, "jobs")):
            slots = 3 if cold else 2
            with (
                tempfile.TemporaryDirectory() as d,
                Client(d, max_workers=slots, service_slots=slots) as client,
            ):
                worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
                second = (
                    worker
                    if shared
                    else client.add_worker("mock", endpoint="http://127.0.0.1:18544/v1")
                )
                book = "x" * 9000
                goal = "Summarize text"
                for name, wid, cost in ((goal, worker, 0.4), ("Say Bravo", second, 2.4)):
                    if cold and name != goal:
                        continue
                    with intake(client._store, "fixture", name) as s:
                        if name == goal:
                            s.capture([("book.txt", book.encode())])
                        for role in ("read", "solve", "verify"):
                            for _ in range(3):
                                allocation.timing(
                                    s, client._store.get_worker(wid), role, cost, True
                                )
                entered = threading.Event()
                release = threading.Event()

                def send(url, payload, **options):
                    entered.set()
                    release.wait(5)
                    return reply("PASS" if "acceptance checker" in str(payload) else "answer")

                self.post.side_effect = send
                a = client.submit(
                    Job(
                        goal,
                        worker,
                        "accurate",
                        files={"book.txt": book},
                        subtasks=[dict(goal=k, check="ok") for k in ("part A", "part B")],
                        max_calls=7,
                        deadline=6,
                    )
                )
                later = (
                    [
                        client.submit(
                            Job(
                                "Say Bravo",
                                second,
                                "correct",
                                deadline=12,
                                max_calls=6,
                                subtasks=[dict(goal=k, check="ok") for k in ("One", "Two")],
                            )
                        )
                    ]
                    if cold == "siblings"
                    else [
                        client.submit_prompt(
                            "Say Bravo", worker=second, plan=False, deadline=12, max_calls=2
                        )
                        for _ in range(2 if cold else 1)
                    ]
                )
                try:
                    client._controller.tick()
                    self.assertTrue(entered.wait(2))
                    self.assertEqual(
                        sum(len(client._store.list_attempts(b.id)) for b in later),
                        2 if cold else 0,
                        cold,
                    )
                finally:
                    release.set()
                for run in (a, *later):
                    self.assertEqual(run.wait(6).status, "completed", run.snapshot()["run"])

    def test_parallel_review_deducts_elapsed_service(self):
        import time
        from myrmia import Job, allocation
        from myrmia.submission import intake
        from itertools import count

        with tempfile.TemporaryDirectory() as d, Client(d, service_slots=2) as client:
            wid = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            goal = "Compare both lists"
            with intake(client._store, "fixture", goal) as s:
                w = client._store.get_worker(wid)
                for _ in range(3):
                    allocation.timing(s, w, "solve", 1.2, True)
                    allocation.timing(s, w, "verify", 0.4, True)
                s.finish("fixture")
            sequence = count()

            def send(url, payload, **options):
                index = next(sequence)
                if index < 2:
                    time.sleep([1.10, 1.30][index])
                return reply("PASS" if "acceptance checker" in str(payload) else "Both")

            self.post.side_effect = send
            job = Job(
                goal,
                wid,
                "verify",
                max_calls=6,
                deadline=5.6,
                subtasks=[dict(goal="Read " + i, check="accurate") for i in "ab"],
            )
            run = client.submit(job).wait(7)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            self.assertEqual(self.post.call_count, 6)
            self.assertFalse(client._store.active_sends)

    def test_startup_error_stops_immediately(self):
        import io
        from urllib.error import HTTPError

        self.post.side_effect = HTTPError(
            "local", 500, "startup", {}, io.BytesIO(b"llama-server startup failed")
        )
        run = self.client.submit_prompt("Say A", worker=self.worker, plan=False).wait()
        self.assertEqual(run.status, "failed")
        self.assertEqual(self.post.call_count, 1)
        self.assertIn("startup failed", run.submission_trace()["run"]["error"])

    def test_warm_costs_protect_the_writer_and_review(self):
        from myrmia import allocation
        from myrmia.submission import intake

        goal = "List two colors"
        with intake(self.client._store, "fixture", goal) as s:
            w = self.client._store.get_worker(self.worker)
            for _ in range(3):
                for role in ("draft", "solve", "verify"):
                    allocation.timing(s, w, role, 30, True)
            s.finish("fixture")
        self.post.side_effect = [reply("blue red"), reply("PASS")]
        run = self.client.submit_prompt(goal, worker=self.worker, deadline=100).wait()
        self.assertEqual(run.status, "completed")
        self.assertEqual(
            [
                e["data"]["role"]["kind"]
                for e in run.submission_trace()["events"]
                if e["kind"] == "send"
            ],
            ["solve", "verify"],
        )

    def test_discovery_remains_required_after_approval(self):
        prompt = "What words are at the very end of both sources?"
        self.post.side_effect = [reply("unknown"), reply("PASS")]
        run = self.client.submit_prompt(
            prompt, worker=self.worker, project=self.root, plan=False, max_calls=3, deadline=60
        ).wait()
        self.assertEqual(run.status, "failed")
        self.assertFalse(run.artifacts())
        self.assertEqual(self.post.call_count, 1)
        allowance = next(
            e["data"] for e in run.submission_trace()["events"] if e["kind"] == "allowance"
        )
        self.assertEqual(allowance["mandatory"], 3)
        self.assertLess(allowance["seconds"], 20)
        self.post.side_effect = [
            reply('MYRMIA {"read":1,"offset":17000}'),
            reply("a ending"),
            reply("PASS"),
        ]
        run = self.client.submit_prompt(
            "What is the end of a/notes?",
            worker=self.worker,
            project=self.root,
            plan=False,
            max_calls=3,
        ).wait()
        self.assertEqual(run.status, "completed", run.submission_trace()["run"]["error"])
        self.assertIn("a ending", str(self.post.call_args.args[1]))

    def test_page_criterion(self):
        from myrmia import Job

        goal = "Make a tracker"
        criterion = "Create a single HTML page."
        job = Job(goal, self.worker, criterion, max_calls=2)
        self.assertEqual(self.client.preview(job)["minimum"], 3)
        with self.assertRaisesRegex(ValueError, "insufficient calls"):
            self.client.submit(job)
        with self.assertRaisesRegex(ValueError, "3 calls"):
            self.client.ask(goal, worker=self.worker, check=criterion, max_calls=2)
        self.post.assert_not_called()

    def test_implicit_page_name_collision(self):
        from myrmia import Job

        job = Job(
            "Create a single HTML page.",
            self.worker,
            "Test in a browser",
            files={"index.html": "<html>Hi</html>"},
            max_calls=3,
        )
        for action in (self.client.preview, self.client.submit):
            with self.assertRaisesRegex(ValueError, "distinct"):
                action(job)
        self.post.assert_not_called()

    def test_browser_budget_for_actual_output(self):
        from myrmia import Job

        for goal, name in [
            ("Create a single HTML page with a button to save results as report.csv", "index.html"),
            ("Save a page as index.html", "index.html"),
            ("Write a single HTML page and save it as demo.html", "demo.html"),
            ("Save a page as hello.htm", "hello.htm"),
        ]:
            job = Job(goal, self.worker, "Deliver it", max_calls=2)
            self.assertEqual(self.client.preview(job)["minimum"], 3)
            with self.assertRaisesRegex(ValueError, "insufficient calls"):
                self.client.submit(job)
            run = self.client.submit(Job(goal, self.worker, "Deliver it", max_calls=3))
            self.assertEqual(self.client._store.document_spare_calls(run.id), 0)
            self.assertEqual(run.snapshot()["tasks"][0]["reply_name"], name)
            self.assertEqual(len(self.client._store.unfinished(run.id)), 3)
        self.post.assert_not_called()

    def test_explicit_text_preview_does_not_add_browser(self):
        self.post.side_effect = [reply("tidal"), reply("PASS")]
        run = self.client.submit_prompt(
            "Create a single HTML page for tracking the tides.",
            worker=self.worker,
            plan=False,
            format="text",
            files={"data": "Lunar tides"},
            max_calls=2,
        ).wait()
        self.assertEqual(run.status, "completed")

    def test_warm_board_manual_work_and_automatic_page(self):
        from myrmia import allocation
        from myrmia.submission import intake

        goal = "Create a single HTML page for tracking the tides."
        with intake(self.client._store, "fixture", goal) as s:
            w = self.client._store.get_worker(self.worker)
            for _ in range(3):
                for role in ("draft", "solve", "verify"):
                    allocation.timing(s, w, role, 30, True)
            s.finish("fixture")
        with self.assertRaisesRegex(ValueError, "Mandatory"):
            self.client._change(
                "draft",
                worker=self.worker,
                goal=goal,
                subtasks=[dict(goal=i, check=i) for i in "ab"],
                deadline=200,
                max_calls=8,
            )
        run = self.client.submit_prompt(goal, worker=self.worker, max_calls=7, deadline=200)
        self.assertEqual(len(run.snapshot()["tasks"]), 1)
        self.post.assert_not_called()

    def test_planner_timeout_retains_qualified_review_path(self):
        from contextlib import nullcontext

        self.post.side_effect = [TimeoutError("planner"), reply("ABC"), reply("PASS")]
        with patch.object(self.client._store, "transport_slot", return_value=nullcontext()):
            run = self.client.submit_prompt(
                "Return initials", worker=self.worker, max_calls=3
            ).wait()
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(self.post.call_count, 3)
        self.assertIn("discarded_plan", [e["kind"] for e in run.submission_trace()["events"]])

    def test_short_limit_remains_affordable_after_warming(self):
        self.post.side_effect = [reply("ABC"), reply("PASS")] * 4
        for i in range(4):
            self.assertEqual(
                self.client.ask(
                    "Return initials", worker=self.worker, max_calls=2, deadline=1, plan=False
                ),
                "ABC",
            )

    def test_draft_uses_requested_evidence_share(self):
        with self.assertRaisesRegex(ValueError, "Reserve"):
            self.client._change(
                "draft",
                worker=self.worker,
                goal="Summarize",
                paged=True,
                evidence_percent="20",
                accounting="bytes",
                active_context="8192",
                attachments=[dict(name="notes", content="Hello " * 550)],
                max_calls=3,
            )
        self.post.assert_not_called()

    def test_named_and_secondary_outputs_keep_evidence_requirements(self):
        from myrmia import Job

        goal = "Save the last line of a/notes as report.md."
        job = Job(goal, self.worker, "Correct", project=self.root, max_calls=2)
        self.assertEqual(self.client.preview(job)["minimum"], 3)
        with self.assertRaisesRegex(ValueError, "insufficient calls"):
            self.client.submit(job)
        for goal in (
            "What is the last line of a/notes? Save the answer as report.md.",
            "Can you give me a patch for the attached code?",
        ):
            with self.assertRaisesRegex(ValueError, "Unmet requirement"):
                self.client.submit_prompt(
                    goal, worker=self.worker, files={"main.py": "print(4)"}, max_calls=2
                )
        self.post.assert_not_called()

    def test_board_prices_edited_or_generated_instructions(self):
        page = "Create a single HTML page with a converter."
        body = dict(
            goal="Build a temperature converter.",
            worker=self.worker,
            mode="review",
            trace=True,
            show_cost=True,
            max_calls=3,
        )
        with self.assertRaisesRegex(ValueError, "Reserve"):
            self.client._change("draft", instructions=page, **body)
        self.post.assert_not_called()
        self.post.return_value = reply(json.dumps(dict(json.loads(PLAN), instructions=page)))
        self.assertTrue(self.client._change("draft", **body)["browser"])
        named = self.client._change(
            "submit",
            goal=page + " Save it as demo.html.",
            worker=self.worker,
            mode="page",
            check="Works",
            max_calls=12,
        )
        self.assertEqual(
            self.client.run(named["run_id"]).snapshot()["tasks"][0]["reply_name"], "demo.html"
        )

    def test_retrieved_evidence_precedes_samples_in_small_review(self):
        self.get.return_value["default_generation_settings"]["n_ctx"] = 4096
        self.post.side_effect = [
            reply('MYRMIA {"read":1,"offset":16000}'),
            reply("candidate"),
            reply("PASS"),
        ]
        run = self.client.submit_prompt(
            "What is the last line of a/notes?",
            worker=self.worker,
            project=self.root,
            plan=False,
            max_calls=3,
        ).wait()
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertIn("a ending", str(self.post.call_args.args[1]))

    def test_note_cannot_consume_a_held_read(self):
        from myrmia import Job

        self.post.side_effect = [reply('MYRMIA {"note":"Hello."}'), reply("unused"), reply("PASS")]
        job = Job(
            "What ends the document?",
            self.worker,
            "Last word",
            project=self.root,
            max_calls=5,
            subtasks=[dict(goal="Consider the file name", check="accurate")],
        )
        run = self.client.submit(job).wait()
        self.assertEqual(run.status, "failed")
        self.assertEqual(self.post.call_count, 1)

    def test_optional_draft_misses_window_but_producer_fits(self):
        self.get.return_value["default_generation_settings"]["n_ctx"] = 4096
        self.post.side_effect = [reply("A"), reply("PASS")]
        run = self.client.submit_prompt(
            "Return A ignoring filler. " + "x" * 3150, worker=self.worker, max_calls=3
        ).wait()
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(self.post.call_count, 2)
        prompt = self.post.call_args.args[1]["messages"][-1]["content"]
        self.assertIn("Unsupported choice even with alternatives", prompt)
        self.assertIn("FAIL ASSUMPTION", prompt)
        self.assertTrue(
            any(e["kind"] == "compact_review" for e in run.submission_trace()["events"])
        )

    def test_small_folder_source_fits_final_turns(self):
        from myrmia import Job

        self.get.return_value["default_generation_settings"]["n_ctx"] = 4096
        folder = self.root.parent / "short"
        folder.mkdir()
        (folder / "src").write_text("x" * 1000 + "MARKER")
        prompt = "What is the last word of src?"
        self.post.side_effect = [reply("answer"), reply("PASS")] * 2
        self.assertEqual(
            self.client.ask(prompt, worker=self.worker, project=folder, max_calls=2), "answer"
        )
        run = self.client.submit(
            Job(prompt, self.worker, "Correct", project=folder, max_calls=2)
        ).wait()
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        for call in self.post.call_args_list:
            self.assertIn("MARKER", str(call.args[1]))

    def test_project_repair_keeps_the_retrieved_source(self):
        self.get.return_value["default_generation_settings"]["n_ctx"] = 8192
        self.post.side_effect = [
            reply(x)
            for x in (
                'MYRMIA {"read":1,"offset":17000}',
                "wrong",
                "FAIL wrong final line",
                "answer",
                'PASS\n1 FIXED "answer"',
            )
        ]
        with Client(self.state.parent / "repair", repair_limit=1) as client:
            worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            run = client.submit_prompt(
                "What is the last line of a/notes?",
                worker=worker,
                project=self.root,
                max_calls=5,
                plan=False,
            ).wait()
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(self.post.call_count, 5)
        for call in self.post.call_args_list[1:]:
            self.assertIn("a ending", str(call.args[1]))

    def test_extra_calls_cannot_hide_an_available_range(self):
        self.get.return_value["default_generation_settings"]["n_ctx"] = 4096
        folder = self.root.parent / "range"
        folder.mkdir()
        prompt = "What is the last word of src?"
        for calls, size in [(2, 1300), (3, 1300), (16, 1300), (16, 6000)]:
            (folder / "src").write_text("x" * size + "MARKER")
            responses = [reply("answer"), reply("PASS")]
            if size > 1800:
                responses.insert(0, reply('MYRMIA {"read":0,"offset":5100}'))
            self.post.side_effect = responses
            run = self.client.submit_prompt(
                prompt, worker=self.worker, project=folder, max_calls=calls, plan=size == 1300
            ).wait()
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            for call in self.post.call_args_list[-2:]:
                self.assertIn("MARKER", str(call.args[1]))

    def test_unavailable_artifact_cannot_pass_as_advice(self):
        from myrmia import Job

        for goal in ("Create a PDF from the following files", "Build a workbook"):
            with self.assertRaisesRegex(ValueError, "Unmet requirement"):
                self.client.submit(
                    Job(goal, self.worker, "Correct", files={"main.py": "print(1)"}, max_calls=2)
                )
        for name in ("workbook.xlsx", "guide.txt"):
            job = Job(
                "Build a workbook.",
                self.worker,
                "Advice about creating a workbook.",
                filename=name,
                max_calls=1,
            )
            for action in (self.client.preview, self.client.submit):
                with self.assertRaisesRegex(ValueError, "Unmet requirement"):
                    action(job)
        self.post.assert_not_called()
        job = Job(
            "Return a patch for main.py",
            self.worker,
            "Correct",
            files={"main.py": "print(1)"},
            max_calls=2,
        )
        self.post.side_effect = [reply("I recommend adding a return statement."), reply("PASS")]
        run = self.client.submit(job).wait()
        self.assertEqual(run.status, "failed")
        self.assertFalse(run.artifacts())
        self.post.side_effect = [
            reply("--- a/main.py\n+++ b/main.py\n@@ -1 +1 @@\n-print(1)\n+print(2)\n"),
            reply('PASS "+print(2)"'),
        ]
        run = self.client.submit(job).wait()
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual([f.name for f in run.artifacts()], ["changes.patch"])

    def test_accepted_instructions_bind_output_checks(self):
        from myrmia import Job

        for instructions in ("Provide a patch.", "Write the change to fix.diff"):
            self.post.side_effect = [reply("I propose changing the code."), reply("PASS")]
            run = self.client.submit(
                Job(
                    "Inspect the code", self.worker, "Works", instructions=instructions, max_calls=2
                )
            ).wait()
            self.assertEqual(run.status, "failed")
            self.assertFalse(run.artifacts())
            requirement = next(
                e["data"] for e in run.submission_trace()["events"] if e["kind"] == "requirements"
            )
            self.assertEqual(requirement["kind_of_request"], "artifact")
            self.assertEqual(requirement["instructions_range"], [0, len(instructions)])

    def test_expiry_during_send_record_prevents_helper_and_planner_posts(self):
        from myrmia import submission
        import time

        classifier = self.client.add_worker("other", endpoint="http://127.0.0.1:11434/v1")
        event = submission.Submission.event
        for role in ("classifier", "draft", "board"):
            now = time.time()

            def advance(session, kind, **data):
                nonlocal now
                result = event(session, kind, **data)
                if kind == "send":
                    now += 20
                return result

            with (
                patch.object(submission.Submission, "event", advance),
                patch("time.time", side_effect=lambda: now),
                patch("myrmia.openjev._ready", return_value=True),
                patch("myrmia.openjev._post_json", return_value={}) as helper,
            ):
                self.post.return_value = reply(PLAN)
                with self.assertRaisesRegex(ValueError, "deadline"):
                    if role == "board":
                        self.client._change(
                            "draft",
                            goal="List two colors",
                            worker=self.worker,
                            max_calls=4,
                            deadline=10,
                            trace=True,
                        )
                    else:
                        self.client.submit_prompt(
                            "List two colors",
                            worker=classifier if role == "classifier" else self.worker,
                            max_calls=4,
                            deadline=10,
                        )
                self.assertTrue(any(e["kind"] == "send" for e in self.trace()["events"]))
                helper.assert_not_called()
                self.post.assert_not_called()

    def test_exact_long_child(self):
        from myrmia import Job

        task = dict(goal="Read", check="Include marker")
        job = Job(
            "List the marker",
            self.worker,
            "ENDMARKER",
            filename="marker.txt",
            subtasks=[task],
            max_calls=3,
        )
        self.assertEqual(self.client.preview(job)["minimum"], 3)
        self.post.side_effect = [
            reply("word " * 1700 + "ENDMARKER"),
            reply("PASS"),
            reply("ENDMARKER"),
        ]
        run = self.client.submit(job).wait(4)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(self.post.call_count, 3)
        self.assertIn("Myrmia saves your reply as marker.txt", str(self.post.call_args))
        self.assertEqual(run.artifacts()[0].read_text(), "ENDMARKER")

    def test_direct_initial_view(self):
        from benchmarks.project_comparison import direct, compare_initial_view

        folder = self.selection_folder()
        goal = "Which word ends b.txt?"
        self.get.return_value["default_generation_settings"]["n_ctx"] = 4096
        for size, expected in ((50, "same view"), (1080, "unpaired")):
            (folder / "b.txt").write_text("x" * size + " ENDWORD")
            self.post.side_effect = [
                dict(reply(x), model="mock") for x in ("ENDWORD", "PASS", "ENDWORD")
            ]
            self.client.ask(goal, worker=self.worker, project=folder, sole_model=True)
            ordinary = self.trace()
            direct(self.client, self.worker, goal, folder)
            control = self.trace()
            self.assertEqual(compare_initial_view(ordinary, control), expected)
            for e in control["events"]:
                if e["kind"] == "receive":
                    e["kind"] = "not_sent"
            self.assertEqual(compare_initial_view(ordinary, control), "unpaired")
            control["events"] = []
            self.assertEqual(compare_initial_view(ordinary, control), "unpaired")

    def test_long_child_handoff_reaches_writer_and_reviewer(self):
        from myrmia import Job

        for planned in (False, True):
            tasks = [dict(goal="Read", check="Include marker")]
            replies = [
                reply("word " * 1700 + "ENDMARKER"),
                reply("PASS"),
                reply("ENDMARKER"),
                reply("PASS"),
            ]
            before = self.post.call_count
            if planned:
                self.post.side_effect = [
                    reply(json.dumps(dict(json.loads(PLAN), subtasks=tasks))),
                    *replies,
                ]
                run = self.client.submit_prompt(
                    "List the marker", worker=self.worker, max_calls=5
                ).wait()
            else:
                self.post.side_effect = replies
                run = self.client.submit(
                    Job("List the marker", self.worker, "Accurate", subtasks=tasks, max_calls=4)
                ).wait()
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            self.assertEqual(self.post.call_count - before, 4 + int(planned))
            for call in self.post.call_args_list[-2:]:
                self.assertIn("word ENDMARKER", str(call.args[1])[-12000:])

    def test_stale_question_after_revision(self):
        def send(*a, **kw):
            if self.post.call_count == 1:
                run.guide("Use a town in Somerset")
                return reply('MYRMIA {"question":"In which county?"}')
            return reply("Taunton" if self.post.call_count == 2 else "PASS")

        self.post.side_effect = send
        run = self.client.submit_prompt("Name a town", worker=self.worker, max_calls=3, plan=False)
        self.assertEqual(run.wait(5).status, "completed", run.snapshot()["run"])
        self.assertEqual(self.post.call_count, 3)
        self.assertFalse(run.submission_trace()["pending"])
        history = run.submission_trace()
        self.assertEqual([len(s["calls"]) for s in history["segments"]], [1, 2])
        self.assertEqual(history["balance"]["discrepancies"], [])

    def test_hold_concurrent_revisions(self):
        from myrmia import Job
        import threading

        with Client(self.root.parent / "parallel", service_slots=2, repair_limit=0) as client:
            worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            for limit in (7, 8):
                waiting = threading.Barrier(3, timeout=4)
                release = threading.Event()
                self.post.reset_mock()

                def send(url, payload, **kw):
                    if "acceptance checker" in str(payload):
                        return reply("PASS")
                    if not release.is_set():
                        waiting.wait()
                        release.wait(5)
                    return reply("Taunton and Exeter")

                self.post.side_effect = send
                run = client.submit(
                    Job(
                        "Give two locations",
                        worker,
                        "Check both",
                        subtasks=[
                            dict(goal=goal, check="Check")
                            for goal in ("Name a town", "Name a city")
                        ],
                        max_calls=limit,
                    )
                )
                try:
                    client.step()
                    waiting.wait()
                    run.guide("Use a town in Somerset", task=run.id + ":part-1")
                    self.assertEqual(client._store.document_spare_calls(run.id), limit - 7)
                    if limit == 7:
                        with self.assertRaises(ValueError):
                            run.guide("Use a city in Devon", task=run.id + ":part-2")
                    else:
                        run.guide("Use a city in Devon", task=run.id + ":part-2")
                    self.assertEqual(client._store.document_spare_calls(run.id), 0)
                finally:
                    release.set()
                self.assertEqual(run.wait(6).status, "completed", run.snapshot()["run"])
                self.assertEqual(self.post.call_count, limit)

    def test_note_during_charged_read(self):
        import threading
        from myrmia import Job

        folder = self.selection_folder()
        (folder / "a.txt").write_text("x" * 6000 + "RED")
        with Client(self.root.parent / "parallel", service_slots=2, repair_limit=0) as client:
            worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            goals = ("Use only a.txt. Read byte offset 6000.", "Share a note before answering")
            for note_first in (False, True):
                charged = threading.Event()
                other = threading.Event()

                def respond(url, payload, **kw):
                    messages = payload["messages"]
                    if "acceptance checker" in str(messages):
                        return reply("PASS")
                    for i, goal in enumerate(goals):
                        if goal not in messages[0]["content"]:
                            continue
                        if len(messages) == 1:
                            if i != note_first:
                                charged.wait(3)
                            return reply(
                                ['MYRMIA {"read":0,"offset":6000}', 'MYRMIA {"note":"tentative"}'][
                                    i
                                ]
                            )
                        if i == note_first:
                            charged.set()
                            other.wait(3)
                        else:
                            other.set()
                    return reply("RED")

                self.post.side_effect = respond
                run = client.submit(
                    Job(
                        "What is the last word of a.txt?",
                        worker,
                        "Check",
                        project=folder,
                        subtasks=[dict(goal=g, check="Check") for g in goals],
                        max_calls=8,
                    )
                ).wait(10)
                self.assertTrue(other.is_set())
                self.assertEqual(run.status, "completed", run.snapshot()["run"])
                self.assertEqual(run.snapshot()["run"]["calls_made"], 8)
                self.assertFalse(client._store._read_claims)

    def test_concurrent_duplicate_discovery(self):
        from myrmia import Job
        import threading

        folder = self.selection_folder()
        for file, word in zip("ab", ("RED", "AMBER")):
            (folder / f"{file}.txt").write_text("x" * 6000 + word)
        with Client(self.root.parent / "parallel", service_slots=2, repair_limit=0) as client:
            worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            goals = (
                "Check the last word",
                "Confirm the result",
                "Use only a.txt. Read byte offset 6000.",
            )
            for limit in (10, 11):
                ready = threading.Barrier(2, timeout=4)
                arrivals = []

                def respond(url, payload, **kw):
                    messages = payload["messages"]
                    if "acceptance checker" in str(messages):
                        return reply("PASS")
                    if any(g in messages[0]["content"] for g in goals[:2]):
                        if len(messages) == 1:
                            ready.wait()
                            return reply('MYRMIA {"read":1,"offset":6000}')
                        arrivals.append(1)
                        try:
                            ready.wait(timeout=0.3)
                        except threading.BrokenBarrierError:
                            pass
                        return reply("AMBER")
                    if goals[2] in messages[0]["content"] and len(messages) == 1:
                        return reply('MYRMIA {"read":0,"offset":6000}')
                    return reply("RED")

                self.post.side_effect = respond
                run = client.submit(
                    Job(
                        "What is the last word of b.txt?",
                        worker,
                        "Check",
                        project=folder,
                        subtasks=[dict(goal=g, check="Check") for g in goals],
                        max_calls=limit,
                    )
                ).wait(8)
                self.assertEqual(len(arrivals), limit - 9, run.snapshot()["run"])
                if limit == 11:
                    self.assertEqual(run.status, "completed", run.snapshot()["run"])
                self.assertLessEqual(run.snapshot()["run"]["calls_made"], limit)

    def test_parallel_project_reads_on_demand(self):
        from myrmia import Job
        import threading

        folder = self.root.parent / "pair"
        folder.mkdir()
        for file, result in zip("ab", ("APPLE", "BANANA")):
            (folder / (file + ".txt")).write_text(file * 17000 + result)
        for slots in (1, 2):
            with Client(
                self.root.parent / str(slots), service_slots=slots, repair_limit=0
            ) as client:
                worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
                ready = threading.Barrier(slots, timeout=4)

                def respond(url, payload, **kw):
                    messages = payload["messages"]
                    if "acceptance checker" in str(messages):
                        return reply("PASS")
                    for i, goal in enumerate(("Get last word of a.txt", "Get last word of b.txt")):
                        if goal in messages[0]["content"]:
                            if len(messages) == 1:
                                ready.wait()
                                return reply("MYRMIA " + json.dumps(dict(read=i, offset=17000)))
                            return reply(["APPLE", "BANANA"][i])
                    return reply("APPLE BANANA")

                self.post.side_effect = respond
                run = client.submit(
                    Job(
                        "List last words from both files",
                        worker,
                        "check",
                        project=folder,
                        max_calls=8,
                        subtasks=[
                            dict(goal="Get last word of " + file + ".txt", check="verify")
                            for file in "ab"
                        ],
                    )
                ).wait(8)
                self.assertEqual(run.status, "completed", run.snapshot()["run"])
                self.assertEqual(run.snapshot()["run"]["calls_made"], 8)

    def test_planning_receives_edited_fields(self):
        self.post.return_value = reply(PLAN)
        fields = dict(
            instructions="North versus east only",
            check="Convert to milliseconds",
            subtasks=[dict(goal="Read east", check="Include milliseconds")],
        )
        data = self.client._change(
            "draft", goal="Analyze figures", worker=self.worker, trace=True, **fields
        )
        options = self.client.trace(data["submission_id"])["request"]["options"]
        for key, val in fields.items():
            self.assertEqual(options[key], val)
        msg = str(self.post.call_args.args[1])
        for word in ("North versus east only", "Convert to milliseconds", "Read east"):
            self.assertIn(word, msg)
        self.client._change(
            "draft",
            goal="Write the result",
            worker=self.worker,
            mode="exact",
            filename="out.txt",
            check="private123",
            trace=True,
        )
        self.assertNotIn("private123", str(self.post.call_args.args[1]))

    def test_explicit_advice_and_patch_requests(self):
        from myrmia.allocation import brief

        self.assertEqual(brief("Give me advice on how to write a patch.", [])[0], "text")
        for goal in (
            "What needs changing in this code? Include a patch.",
            "Can you provide a unified diff for main.py?",
        ):
            self.assertEqual(brief(goal, []), ("artifact", "patch"))

    def test_prose_file_does_not_build_an_application(self):
        from myrmia import Job

        args = json.dumps(dict(path="advice.md", content="I recommend a framework."))
        tool = dict(id="write", type="function", function=dict(name="write_file", arguments=args))
        for noun in ("a website", "a web site", "an app", "an application"):
            self.post.side_effect = [reply(tools=[tool]), reply(None), reply("PASS")]
            run = self.client.submit(
                Job(
                    "Build " + noun + ".",
                    self.worker,
                    "Deliver what I asked for.",
                    files={"main.py": "print(1)"},
                    max_calls=3,
                )
            ).wait(4)
            self.assertEqual(run.status, "failed", noun)
            self.assertFalse(run.artifacts())
            self.assertEqual([p.name for p in run.candidates()], ["advice.md"])

    def test_compare_output_to_source(self):
        self.post.side_effect = [reply("Mismatch"), reply("PASS")]
        files = {"actual.txt": "1", "expected.txt": "2"}
        self.assertEqual(
            self.client.ask(
                "Compare my output to expected.txt. What is wrong?",
                worker=self.worker,
                files=files,
                max_calls=2,
            ),
            "Mismatch",
        )
        with self.assertRaisesRegex(ValueError, "Unmet requirement"):
            self.client.ask("Output to expected.txt", worker=self.worker, files=files, max_calls=2)

    def test_apply_supplied_patch(self):
        from myrmia import Job
        from dataclasses import replace

        diff = "--- a/main.py\n+++ b/main.py\n@@ -1 +1 @@\n-print(1)\n+print(2)\n"
        job = Job(
            "Apply the attached patch to main.py in place.",
            self.worker,
            "Check the result.",
            files={"main.py": "print(1)\n", "fix.patch": diff},
            max_calls=2,
        )
        self.assertEqual(self.client.preview(job)["minimum"], 3)
        with self.assertRaisesRegex(ValueError, "insufficient calls"):
            self.client.submit(job)
        self.post.assert_not_called()
        for name, body in (("changes.patch", diff), ("main.py", "print(2)\n")):
            args = json.dumps(dict(path=name, content=body))
            tool = dict(
                id="write", type="function", function=dict(name="write_file", arguments=args)
            )
            self.post.side_effect = [reply(tools=[tool]), reply(None), reply("PASS")]
            run = self.client.submit(replace(job, max_calls=3)).wait(4)
            self.assertEqual(bool(run.artifacts()), name == "main.py", run.snapshot()["run"])
            if run.artifacts():
                self.assertEqual(run.artifacts()[0].read_text(), body)

    def test_patch_and_source_obligations(self):
        from myrmia import Job

        for goal in (
            "Modify main.py and return the modified source as result.py. Include a patch.",
            "Update main.py in place. Also give me a patch.",
            "Produce a patch and an updated copy of main.py.",
            "Provide a patch. Separately write a report as report.md.",
        ):
            job = Job(goal, self.worker, "Correct", files={"main.py": "print(1)"}, max_calls=2)
            for action in (self.client.preview, self.client.submit):
                with self.assertRaisesRegex(ValueError, "patch"):
                    action(job)
        self.post.assert_not_called()

    def test_patch_with_separate_named_output(self):
        from myrmia import Job

        for field in ("instructions", "check"):
            fields = {"check": "Correct", field: "Separately write a report as report.md."}
            job = Job(
                "Provide a patch.",
                self.worker,
                files={"main.py": "print(1)"},
                max_calls=2,
                **fields,
            )
            for action in (self.client.preview, self.client.submit):
                with self.assertRaisesRegex(ValueError, "patch"):
                    action(job)
        self.post.assert_not_called()

    def test_independent_output_requirements(self):
        from myrmia import Job

        for goal, instructions, check in [
            ("Provide a patch.", "Save it as changes.txt.", "Correct"),
            ("Provide a patch and save it as changes.txt.", "", "Correct"),
            ("Inspect this code.", "", "Return a patch for main.py."),
        ]:
            with self.subTest(goal=goal):
                self.post.side_effect = [reply("I recommend a fix."), reply("PASS")]
                run = self.client.submit(
                    Job(
                        goal,
                        self.worker,
                        check,
                        instructions=instructions,
                        files={"main.py": "print(1)"},
                        max_calls=2,
                    )
                ).wait()
                self.assertEqual(run.status, "failed")
                self.assertFalse(run.artifacts())
        self.post.side_effect = [
            reply("--- a/main.py\n+++ b/main.py\n@@ -1 +1 @@\n-print(1)\n+print(2)\n"),
            reply('PASS "+print(2)"'),
        ]
        run = self.client.submit(
            Job(
                "Provide a patch.",
                self.worker,
                "Correct",
                instructions="Save it as changes.txt.",
                files={"main.py": "print(1)"},
                max_calls=2,
            )
        ).wait()
        self.assertEqual([f.name for f in run.artifacts()], ["changes.txt"])
        with self.assertRaisesRegex(ValueError, "patch"):
            self.client.ask(
                "Inspect this code.",
                worker=self.worker,
                check="Return a patch for main.py.",
                plan=False,
            )

    def test_imperative_text_attachment(self):
        from myrmia import Job

        self.get.return_value["default_generation_settings"]["n_ctx"] = 4096
        files = {"test.txt": "Result 01\n" * 247}
        goal = "Summarize these results."
        for parts in ([], [dict(goal="Find observations.", check="Use the source.")]):
            count = 2 + 2 * len(parts)
            self.post.reset_mock()
            self.post.side_effect = [reply("Result 01"), reply("PASS")] * (1 + len(parts))
            job = Job(goal, self.worker, "Correct", files=files, subtasks=parts, max_calls=count)
            self.assertEqual(self.client.preview(job)["minimum"], count)
            run = self.client.submit(job).wait(5)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            self.assertEqual(self.post.call_count, count)
            for call in self.post.call_args_list:
                self.assertIn(files["test.txt"], call.args[1]["messages"][-1]["content"])

    def test_short_job_and_json_context_parity(self):
        from myrmia import Job

        self.get.return_value["default_generation_settings"]["n_ctx"] = 4096
        for text in ["x" * 2450 + "FINAL", json.dumps(["x"] * 550, separators=(",", ":"))]:
            for job_path in (True, False):
                self.post.side_effect = [reply("result"), reply("PASS")]
                goal = "What is the last word?"
                files = {"short.txt": text}
                if job_path:
                    job = Job(goal, self.worker, "Use the source.", files=files, max_calls=2)
                    self.assertEqual(self.client.preview(job)["minimum"], 2)
                    run = self.client.submit(job)
                else:
                    run = self.client.submit_prompt(
                        goal,
                        worker=self.worker,
                        check="Use the source.",
                        files=files,
                        max_calls=2,
                        plan=False,
                    )
                run.wait()
                self.assertEqual(run.status, "completed", run.snapshot()["run"])
                for call in self.post.call_args_list[-2:]:
                    self.assertIn(text, call.args[1]["messages"][-1]["content"])

    def test_queued_revision_prevents_stale_calls(self):
        from contextlib import contextmanager

        store = self.client._store
        acquire = store.transport_slot
        for position in (0, 1):
            run = self.client.submit_prompt(
                "List two cities", worker=self.worker, plan=False, max_calls=2 + position
            )
            before = self.post.call_count
            edited = False

            @contextmanager
            def queued(*args):
                nonlocal edited
                if not edited and self.post.call_count - before == position:
                    edited = True
                    run.guide("Only towns in Somerset")
                with acquire(*args) as token:
                    yield token

            self.post.side_effect = [reply("London")] * position + [
                reply("Frome and Taunton"),
                reply("PASS"),
            ]
            with patch.object(store, "transport_slot", queued):
                run.wait(5)
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            self.assertEqual(run.snapshot()["run"]["calls_made"], position + 2)
            history = run.submission_trace()
            self.assertEqual([len(s["calls"]) for s in history["segments"]], [position, 2])
            self.assertEqual(history["balance"]["discrepancies"], [])
            for call in self.post.call_args_list[-2:]:
                self.assertIn("Only towns in Somerset", str(call.args[1]))

    def test_unsent_persistence_failure(self):
        import sqlite3
        from myrmia import submission

        event = submission.Submission.event

        def fail(item, kind, **kw):
            if kind == "send":
                raise sqlite3.OperationalError("injected database failure")
            return event(item, kind, **kw)

        with patch.object(submission.Submission, "event", fail):
            run = self.client.submit_prompt(
                "Say A", worker=self.worker, plan=False, max_calls=2
            ).wait(4)
            self.assertEqual(run.snapshot()["run"]["calls_made"], 0)
            self.assertEqual(run.snapshot()["run"]["calls_reserved"], 0)
            with self.assertRaises((sqlite3.OperationalError, ValueError)):
                self.client.submit_prompt("Say A", worker=self.worker, max_calls=3)
            self.assertFalse(any(e["kind"] == "planning_call" for e in self.trace()["events"]))
        self.post.assert_not_called()

    def test_guidance_output_change_requires_new_request(self):
        self.post.side_effect = [reply('MYRMIA {"question":"Advice or a patch?"}')]
        run = self.client.submit_prompt(
            "Review the fix for main.py.",
            files={"main.py": "print(1)"},
            plan=False,
            worker=self.worker,
            max_calls=3,
        ).wait()
        question = run.submission_trace()["pending"][0]
        with self.assertRaisesRegex(ValueError, "new request"):
            run.respond(question["id"], "Provide a patch. Save it as fix.patch.")
        with self.assertRaisesRegex(ValueError, "new request"):
            run.respond(question["id"], "Build a single HTML page.")
        self.assertEqual(run.submission_trace()["pending"], [question])
        self.assertEqual(self.post.call_count, 1)

    def test_mixed_output_obligations(self):
        for goal in (
            "Explain the bug and generate a patch.",
            "Review main.py and produce a patch.",
            "Please send a git patch for main.py.",
            "Fix main.py.",
            "Build a single HTML page. Separately save a report as summary.txt.",
            "Build a single HTML page. Save it as demo.html and write notes as notes.txt.",
        ):
            with self.subTest(goal=goal), self.assertRaisesRegex(ValueError, "(Unmet|Multiple)"):
                self.client.submit_prompt(
                    goal, worker=self.worker, files={"main.py": "print(1)"}, max_calls=3
                )
        self.post.assert_not_called()

    def test_provably_unsent_call_releases_slot_and_balance(self):
        from myrmia import submission
        import time

        capacity = self.client._controller.capacity
        capacity.directory = self.root.parent / "leases"
        event = submission.Submission.event
        now = time.time()

        def jump(session, kind, **kw):
            nonlocal now
            result = event(session, kind, **kw)
            if kind == "send":
                now += 30
            return result

        with (
            patch("time.time", side_effect=lambda: now),
            patch.object(submission.Submission, "event", jump),
        ):
            run = self.client.submit_prompt(
                "Say A", worker=self.worker, plan=False, max_calls=2, deadline=10
            ).wait(4)
        self.post.assert_not_called()
        row = run.snapshot()["run"]
        self.assertEqual((row["calls_made"], row["calls_reserved"]), (0, 0))
        self.assertTrue(any(e["kind"] == "not_sent" for e in run.submission_trace()["events"]))
        self.assertEqual(run.submission_trace()["segments"][0]["calls"], [])
        self.assertFalse(any(p.stat().st_size for p in capacity.directory.iterdir()))
        with patch.object(capacity, "_idle", return_value=None):
            self.post.side_effect = [reply("A"), reply("PASS")]
            self.assertEqual(self.client.ask("Say A", worker=self.worker, plan=False), "A")

    def test_named_browser_draft_and_additional_outputs(self):
        from myrmia import board

        goal = "Build a single HTML page."
        check = "Save it as demo.html."
        self.post.return_value = reply(
            json.dumps(
                dict(
                    json.loads(PLAN),
                    instructions="Write the page to demo.html.",
                    check="Open demo.html.",
                )
            )
        )
        body = dict(
            mode="page", goal=goal, worker=self.worker, check=check, max_calls=16, trace=True
        )
        self.client._change("draft", **body)
        messages = str(self.post.call_args.args[1]["messages"])
        self.assertNotIn("index.html", messages)
        self.assertIn("demo.html", messages)
        response = self.client._change("submit", **body)
        run = self.client.run(response["run_id"])
        self.assertIn("requirements", [e["kind"] for e in run.submission_trace()["events"]])
        for r in (
            run,
            self.client.submit_prompt(goal, worker=self.worker, check=check, plan=False),
        ):
            self.assertEqual(r.snapshot()["tasks"][0]["reply_name"], "demo.html")
        extra = "Build a single HTML page and return a PDF."
        with self.assertRaisesRegex(ValueError, "Unmet"):
            self.client._change("submit", **dict(body, goal=extra))
        with self.assertRaisesRegex(ValueError, "Unmet"):
            self.client.submit_prompt(extra, worker=self.worker)
        self.assertEqual(
            board.output_name(
                {"mode": "page", "goal": "Build a single HTML page with a button to create a PDF."},
                [],
            ),
            "index.html",
        )

    def test_interrupted_exchange_holds_slot(self):
        import errno
        import http.client
        import urllib.error

        capacity = self.client._controller.capacity
        for i, error in enumerate(
            (
                http.client.BadStatusLine("HT"),
                urllib.error.HTTPError("http://localhost", 504, "Gateway Timeout", {}, None),
                urllib.error.HTTPError("http://localhost", 502, "Bad Gateway", {}, None),
                urllib.error.URLError(OSError(errno.ENETRESET, "reset")),
            )
        ):
            capacity.directory = self.root.parent / f"leases{i}"
            self.post.reset_mock()
            self.post.side_effect = [error, reply("A"), reply("PASS")]

            def start():
                return self.client.submit_prompt(
                    "Say A", worker=self.worker, max_calls=4, plan=False
                ).wait()

            with patch.object(capacity, "_idle", return_value=None) as idle:
                first = start()
                self.assertEqual(first.status, "failed")
                self.assertTrue(
                    any(e["kind"] == "transport_error" for e in first.submission_trace()["events"])
                )
                self.assertEqual(start().status, "failed")
                self.assertTrue(idle.called)
                self.assertEqual(self.post.call_count, 1)
            with patch.object(capacity, "_idle", return_value=True):
                self.assertEqual(start().status, "completed")

    def test_test_worker_keeps_uncertain_slot_after_timeout(self):
        capacity = self.client._controller.capacity
        capacity.directory = self.root.parent / "capacity"
        self.post.side_effect = TimeoutError("slow")
        self.assertFalse(self.client._change("test", id=self.worker)["ok"])
        self.assertTrue(any(p.stat().st_size for p in capacity.directory.iterdir()))
        self.post.side_effect = [reply("A"), reply("PASS")]
        with patch.object(capacity, "_idle", return_value=False):
            run = self.client.submit_prompt(
                "Say A", worker=self.worker, plan=False, max_calls=2, deadline=1
            ).wait()
            self.assertEqual(run.status, "failed")
            self.assertEqual(self.post.call_count, 1)
