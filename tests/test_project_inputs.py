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

    def test_project_reopens_after_original_changes(self):
        self.post.side_effect = [reply(PLAN), reply("result"), reply("PASS")]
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
            self.ask(project=self.root, max_calls=3)
        self.assertEqual(self.post.call_count, 1)
        self.assertIsNone(self.trace()["run"])

    def test_document_failure_observable_before_planning(self):
        self.get.return_value = dict(
            model_alias="some other worker", default_generation_settings=dict(n_ctx=32768)
        )
        with self.assertRaisesRegex(ValueError, "Shorten") as exc:
            self.client.ask("a" * 870 + "\r\n", worker=self.worker, files={"paper": "x" * 80000})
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
        body.update(draft_id=first["submission_id"])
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
            self.client.ask("A" * 3000, worker=self.worker, project=self.root, plan=False)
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
        self.assertNotIn("workspace", events)
        self.assertEqual(self.post.call_count, 1)

    def test_short_attachment_keeps_explicit_window_after_preview(self):
        from myrmia import DocumentOptions

        self.get.side_effect = AssertionError("Explicit window bypasses discovery")
        self.post.side_effect = [reply(PLAN), reply("candidate"), reply("PASS")]
        self.assertEqual(
            self.ask(files={"a": "x" * 5000}, documents=DocumentOptions(context=16384)), "candidate"
        )
        contexts = [e["data"] for e in self.trace()["events"] if e["kind"] == "context"]
        self.assertEqual(
            [(e["role"]["kind"], e["window"]) for e in contexts],
            [(r, 16384) for r in ("draft", "solve", "verify")],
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
        self.assertAlmostEqual(self.post.call_args.kwargs["timeout"], 1)
        self.assertEqual(self.trace()["status"], "draft_failed")
        self.assertIn("receive", [e["kind"] for e in self.trace()["events"]])

    def test_paged_draft_uses_smaller_of_server_and_override(self):
        self.post.return_value = reply(PLAN)
        props = dict(model_alias="mock", default_generation_settings=dict(n_ctx=8192))
        with patch("myrmia.paged._get_json", return_value=props) as lookup:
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
            self.assertEqual(lookup.call_count, 2)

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
