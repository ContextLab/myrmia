"""The checker gets path metadata. Only actual file text is quotation evidence."""

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from myrmia import Client, decisions, file_verdicts
from tests.test_decisions import records
from tests.test_models import reply
from tests.test_writer_questions import GOAL, text


class DefaultPolicy(unittest.TestCase):
    def test_original_checker_on_new_intake(self):
        self.assertEqual(file_verdicts.VERSION, 0)
        with TemporaryDirectory() as tmp, Client(tmp) as c:
            worker = c.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            run = c.submit_prompt(GOAL, worker=worker, plan=False)
            self.assertNotIn("file_verdict_version", c.trace(run.id)["request"]["options"])


class FileVerdicts(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name) / "state"
        self.project = Path(tmp.name) / "inputs"
        self.project.mkdir()
        (self.project / "paint.txt").write_text("paint code blue")
        for target in (
            "documents._get_json",
            "workers.openai_compat._get_json",
            "workers.openai_compat._post_json",
        ):
            p = patch("myrmia." + target, return_value={})
            self.post = p.start()
            self.addCleanup(p.stop)
        self.c = Client(self.state)
        self.addCleanup(self.c.close)
        self.w = self.c.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")

    def attempt(self, *turns, version=1, goal=GOAL, **kwargs):
        self.post.side_effect = [dict(reply(t), model="mock") for t in turns]
        with patch.object(file_verdicts, "VERSION", version):
            run = self.c.submit_prompt(goal, worker=self.w, plan=False, **kwargs)
        with patch.object(file_verdicts, "VERSION", 1 - version):
            run.wait(7)
        return self.c.trace(run.id)

    def test_body_is_not_metadata(self):
        goal = "Save result.md with the heading and lines exactly."
        body = '## result.md\n"azul" — blå\nEnd of file.'
        check = "Keep the heading."
        trace = self.attempt(body, 'PASS "## result.md"', goal=goal, check=check)
        writer, review = records(trace, "send")
        self.assertTrue(text(writer).startswith(decisions.HINT))
        self.assertEqual(trace["run"]["status"], "completed")
        self.assertIn(
            file_verdicts.opening(goal, check, "result.md", body) + file_verdicts.INSTRUCTION,
            text(review),
        )
        self.assertIn('{"notes":0}', text(review))
        self.assertEqual(review["payload"]["max_tokens"], 1024)
        self.assertEqual(
            len((file_verdicts.opening("", "", "", "") + file_verdicts.INSTRUCTION).encode()), 658
        )

    def test_failures_never_publish(self):
        for verdict in ('PASS "## result.txt"', 'Sure\nPASS "blue"', "NEEDS_TEST", "PASS"):
            with self.subTest(verdict=verdict):
                t = self.attempt("blue\ngreen", verdict, max_calls=2)
                self.assertIsNone(t["result_manifest"]["publication"])
                self.assertEqual(len(records(t, "file_verdict")), 1)
                self.assertEqual(t["balance"]["dispatched"], 2)

    def test_repair_keeps_contract(self):
        t = self.attempt(
            "blue and green",
            "FAIL green has no source, omit it",
            "blue",
            'PASS "blue"',
            max_calls=4,
        )
        self.assertEqual(t["run"]["status"], "completed")
        self.assertEqual(len(records(t, "file_verdict")), 2)
        self.assertIn("green has no source", text(records(t, "send")[2]))

    def test_project_followup(self):
        with patch("myrmia.documents.active_window", return_value=3072):
            before, after = [
                self.attempt(
                    "blue",
                    'MYRMIA {"read":0,"offset":0}',
                    'PASS "blue"',
                    version=v,
                    goal="Save result.txt from paint.txt.",
                    project=self.project,
                )
                for v in (0, 1)
            ]
        self.assertFalse(records(before, "file_verdict"))
        self.assertEqual(len(records(after, "file_verdict")), 1)
        for t in (before, after):
            self.assertEqual(t["run"]["status"], "completed")
            self.assertEqual(t["balance"]["uncommitted"], 13)
            self.assertEqual(len(records(t, "send")), 3)
        for i, (a, b) in enumerate(
            zip(records(before, "send"), records(after, "send"), strict=True)
        ):
            pa, pb = a["payload"], b["payload"]
            self.assertIn("paint code blue", text(b))
            self.assertEqual(pa["messages"][1:], pb["messages"][1:])
            self.assertEqual(pa["max_tokens"], pb["max_tokens"])
            self.assertEqual(len(text(a).encode()), len(text(b).encode()))
            self.assertEqual("Output path: result.txt" in text(b), i > 0)
        self.assertIn(
            "Continue the original assignment", str(records(after, "send")[-1]["payload"])
        )

    def test_fallback_bytes(self):
        for goal, body in (
            (GOAL, "blue\r\ngreen"),
            ("\nSave as result.txt.\nEnd of file.", "Save as result.txt."),
            ("Give the paint color.", "blue"),
            ("Save the paint color in result.csv.", "blue"),
        ):
            with self.subTest(goal=goal, body=body):
                old, new = [self.attempt(body, 'PASS "blue"', version=v, goal=goal) for v in (0, 1)]
                self.assertFalse(records(new, "file_verdict"))
                self.assertEqual(
                    [r["payload"] for r in records(old, "send")],
                    [r["payload"] for r in records(new, "send")],
                )
                self.assertEqual(len(records(new, "send")), 2)

    def test_receipt_recovery(self):
        code = """
import os,sys
from myrmia import Client, file_verdicts
from tests.test_models import reply
from unittest.mock import patch
from contextlib import nullcontext
client=Client(sys.argv[1])
wid=client.add_worker("local",endpoint="http://127.0.0.1:18623/v1")
client._controller._finish_check=lambda *args, **kwargs: os._exit(43)
with (patch.object(client._store,"transport_slot",return_value=nullcontext()),
      patch("myrmia.documents._get_json",return_value={}),
      patch("myrmia.workers.openai_compat._get_json",return_value={}),
      patch("myrmia.workers.openai_compat._post_json",side_effect=[reply(sys.argv[2]),reply(sys.argv[3])]),
      patch.object(file_verdicts, "VERSION", 1)):
    client.submit_prompt("Save the paint color as result.txt.",worker=wid,plan=False,max_calls=2).wait(6)
"""
        for body, verdict, passed in [
            ("blue\ngreen", 'PASS "blue"', True),
            ("blue\ngreen", 'PASS "## result.txt"', False),
            ("blue\r\ngreen", 'PASS "blue"', True),
        ]:
            with self.subTest(body=body, verdict=verdict), TemporaryDirectory() as tmp:
                p = subprocess.run([sys.executable, "-c", code, tmp, body, verdict], timeout=15)
                self.assertEqual(p.returncode, 43)
                with patch.object(file_verdicts, "VERSION", 0), Client(tmp) as client:
                    run = client.run(client.submissions()[0]["run_id"]).wait(5)
                    t = client.trace(run.id)
                    self.assertEqual(t["balance"]["dispatched"], 2)
                    self.assertEqual(bool(records(t, "file_verdict")), "\r" not in body)
                    self.assertEqual(run.status, "completed" if passed else "failed")
                    self.assertEqual(bool(t["result_manifest"]["publication"]), passed)
                    if passed:
                        (item,) = t["result_manifest"]["items"]
                        self.assertEqual(run.file(item["path"]).read_bytes(), body.encode())

    def test_route_requires_contract_and_one_matching_new_local_file(self):
        from myrmia import submission

        t = self.attempt("blue", 'PASS "blue"')
        store = self.c._store
        session = submission.load(store, t["run_id"])
        run = store.get_run(t["run_id"])
        task = store.get_task(run["root_task_id"])
        reviewer = store.get_worker(self.w)
        path = self.project / "result.txt"
        path.write_bytes(b"blue")
        files = [("result.txt", "blue")]

        def eligible(task=task, reviewer=reviewer, files=files):
            return file_verdicts.applies(session, run, task, reviewer, files, path.parent)

        self.assertTrue(eligible())
        self.assertFalse(eligible(files=files * 2))
        self.assertFalse(eligible(files=[("else.txt", "blue")]))
        self.assertFalse(eligible(reviewer=dict(reviewer, kind="scripted")))
        self.assertFalse(eligible(reviewer=dict(reviewer, endpoint="https://example.org/v1")))
        for k, v in (
            ("id", "child"),
            ("parent_id", "parent"),
            ("reply_name", "folder/result.txt"),
            ("source_notes", "quotes"),
            ("document", True),
            ("context_window", 8192),
        ):
            self.assertFalse(eligible(task=dict(task, **{k: v})))
        for key in ("project_tokenizer", "shared_pool", "documents"):
            with patch.dict(session.request["options"], {key: True}):
                self.assertFalse(eligible())
        path.write_bytes(b"bl\xffue")
        self.assertFalse(eligible(files=[("result.txt", "bl�ue")]))
        path.write_bytes(b"blue")
        session.event("additional_edits", files=["other.txt"])
        self.assertFalse(eligible())

    def test_guidance_and_reopen_before_dispatch(self):
        for note in ("No labels", "Recompute from evidence", None):
            results = []
            for v in (0, 1):
                with TemporaryDirectory() as tmp, self.subTest(note=note, version=v):
                    with Client(tmp) as c, patch.object(file_verdicts, "VERSION", v):
                        w = c.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
                        run = c.submit_prompt(GOAL, worker=w, plan=False)
                        if note:
                            run.guide(note)
                    with Client(tmp) as c, patch.object(file_verdicts, "VERSION", 1 - v):
                        self.post.side_effect = [reply("blue"), reply('PASS "blue"')]
                        r = c.run(run.id).wait(5)
                        self.assertEqual(r.status, "completed")
                        t = c.trace(run.id)
                        self.assertEqual(bool(records(t, "file_verdict")), bool(v and not note))
                        results.append([s["payload"] for s in records(t, "send")])
            if note:
                self.assertEqual(*results)
                self.assertIn(note, str(results[1][-1]))

    def test_mismatched_saved_path_stops_before_review(self):
        from myrmia import artifacts

        original = artifacts.save_version

        def wrong(root, task, attempt, content, *, allow_fallback=True):
            (path,) = original(root, task, attempt, content, allow_fallback=allow_fallback)
            wrong = Path(path).with_name("wrong.txt")
            (Path(root) / path).rename(Path(root) / wrong)
            return [str(wrong)]

        with patch.object(artifacts, "save_version", wrong):
            t = self.attempt("blue", max_calls=2)
        self.assertEqual(len(records(t, "send")), 1)
        self.assertFalse(records(t, "file_verdict"))
        self.assertIsNone(t["result_manifest"]["publication"])
        self.assertIn("result.txt was not produced", t["tasks"][0]["error"])

    def test_pool_and_project_edit_preserve_old_payloads(self):
        import json
        from myrmia import Job

        for options in (
            dict(shared_pool=True),
            dict(goal="Modify paint.txt to say blue.", project=self.project),
        ):
            with self.subTest(options=options):
                args = json.dumps(dict(path="paint.txt", content="blue"))
                tool = dict(
                    id="w", type="function", function=dict(name="write_file", arguments=args)
                )
                results = []
                for v in (0, 1):
                    self.post.side_effect = (
                        [reply(tools=[tool]), reply(None)]
                        if "project" in options
                        else [reply("blue")]
                    ) + [reply('PASS "blue"')]
                    with patch.object(file_verdicts, "VERSION", v):
                        if "project" in options:
                            job = Job(
                                options["goal"], self.w, "Check the color", project=self.project
                            )
                            run = self.c.submit(job).wait(5)
                        else:
                            run = self.c.submit_prompt(
                                GOAL, worker=self.w, plan=False, **options
                            ).wait(5)
                    t = self.c.trace(run.id)
                    self.assertFalse(records(t, "file_verdict"))
                    self.assertEqual(run.status, "completed", str(t["tasks"]))
                    results.append([s["payload"] for s in records(t, "send")])
                self.assertEqual(*results)
