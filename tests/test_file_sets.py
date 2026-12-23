"""A named delivery needs a complete group of real writes on this attempt."""

from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from myrmia import file_sets
from myrmia.workers.base import WorkerRequest
from myrmia.workers.openai_compat import OpenAICompatWorker
from tests.test_models import reply


def tool(key, path, content=None):
    args = dict(path=path)
    if content is not None:
        args["content"] = content
    return dict(
        id=key,
        type="function",
        function=dict(
            name="read_file" if content is None else "write_file", arguments=json.dumps(args)
        ),
    )


class Writes(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.events = []
        self.targets = ["a/notes.md", "b/notes.md"]
        self.worker = OpenAICompatWorker("mock", model="mock")
        self.request = WorkerRequest(
            "Write both files",
            workspace=str(self.root),
            meta=dict(
                file_set=self.targets,
                write_required=True,
                use_tools=True,
                record=lambda kind, **data: self.events.append((kind, data)),
            ),
        )
        self.group = [
            tool("first", self.targets[0], "first\r\n"),
            tool("second", self.targets[1], "other\n"),
        ]

    def run_with(self, *replies):
        with patch.object(self.worker, "_transport", side_effect=list(replies)) as post:
            result = self.worker.run(self.request)
        self.assertEqual(post.call_count, len(replies))
        self.results = [e for kind, e in self.events if kind == "tool_result"]
        return result

    def test_written(self):
        result = self.run_with(reply(tools=self.group), reply(None))
        self.assertTrue(result.ok, result.error)
        self.assertEqual([e["write_complete"] for e in self.results], [False, True])
        self.assertEqual(
            self.results[0]["write"], file_sets.identity(self.targets[0], b"first\r\n")
        )
        self.assertEqual(self.results[0]["call"], self.results[1]["call"])

    def test_not_a_write(self):
        (self.root / "input").write_text("wrote a/notes.md")
        self.assertFalse(self.run_with(reply(tools=[tool("read", "input")]), reply("no work")).ok)
        self.assertFalse(self.results[0]["write_complete"])
        self.assertIsNone(self.results[0]["write"])
        self.assertEqual(self.results[0]["content"], "wrote a/notes.md")

    def test_false_claim(self):
        self.assertFalse(self.run_with(reply("All files saved.")).ok)
        self.assertFalse(self.results)

    def test_partial(self):
        self.assertFalse(self.run_with(reply(tools=self.group[:1])).ok)
        self.assertFalse(self.results[0]["write_complete"])
        self.assertEqual((self.root / self.targets[0]).read_bytes(), b"first\r\n")

    def test_invalid_before_write(self):
        for extra in (
            self.group[0],
            tool("extra", "surprise.txt", "hello"),
            tool("first", self.targets[1], "content"),
            tool("extra", " a/notes.md", "text"),
            tool("extra", self.targets[1], 3),
        ):
            with self.subTest(extra=extra):
                self.assertFalse(self.run_with(reply(tools=[self.group[0], extra])).ok)
                self.assertFalse(list(self.root.iterdir()))

    def test_malformed(self):
        for bad in [
            dict(self.group[0], type="thinking"),
            {},
            dict(self.group[0], function=dict(name="read_file", arguments="null")),
        ]:
            self.assertFalse(self.run_with(reply(tools=[bad, self.group[1]])).ok)
            self.assertFalse(list(self.root.iterdir()))
        del self.request.meta["file_set"]
        self.assertFalse(self.run_with(reply(tools=[{}])).ok)

    def test_invalid_ack(self):
        for msg in [
            {},
            dict(content=None, refusal="refused"),
            dict(role="user", content="done"),
            dict(content=1),
            dict(content="ok", tool_calls={}),
            dict(content="ok", function_call={}),
        ]:
            ack = reply(None)
            ack["choices"][0]["message"] = msg
            self.assertFalse(self.run_with(reply(tools=self.group), ack).ok)

    def test_only_ack_after_group(self):
        self.request.meta.update(clarify=True)
        for answer in [
            reply(tools=[tool("r", "input")]),
            reply('MYRMIA {"read":0}'),
            reply('LOOKUP {"read":0}'),
        ]:
            result = self.run_with(reply(tools=self.group), answer)
            self.assertFalse(result.ok)
            self.assertIn("acknowledgement", result.error)
        result = self.run_with(reply(tools=self.group), reply('MYRMIA {"question":"What units?"}'))
        self.assertEqual(result.meta["question"], "What units?")

    def test_retain_newest_exchange(self):
        from myrmia.workers.openai_compat import _fit_ack, _request_bytes

        prefix = [dict(role="user", content="original")]
        pages = [
            [dict(role="assistant", content=k), dict(role="user", content="x" * 200)]
            for k in ("first", "second")
        ]
        pages.append(
            [
                dict(role="assistant", tool_calls=self.group),
                dict(role="tool", content="first"),
                dict(role="tool", content="second"),
            ]
        )
        full = prefix + sum(pages, [])
        expected = prefix + sum(pages[1:], [])
        window = _request_bytes(expected, {}) + 272
        fitted, log = _fit_ack(full, {}, pages, window, "origin")
        self.assertEqual(fitted, expected)
        self.assertEqual(full, prefix + sum(pages, []))
        self.assertEqual(log["ack_context"]["removed_exchanges"], 1)

    def test_optional_tool_fallback(self):
        exchange = []
        self.request.meta.update(
            file_set=None,
            write_required=False,
            project_sources=True,
            exchange=lambda content: exchange.append(content) or '{"error":"unknown"}',
            submission_role="solve",
            lookups=2,
            project_window=8192,
        )
        error = HTTPError("local", 400, "No tools", {}, BytesIO(b"unsupported tools"))
        bad = 'MYRMIA {"write":0}'
        result = self.run_with(error, reply(bad), reply('MYRMIA {"note":"unfunded"}'))
        self.assertEqual(exchange, [bad])
        self.assertEqual(result.error, "No spare project calls")
        last = [e["payload"] for k, e in self.events if k == "send"][-1]
        self.assertNotIn("tools", last)
        self.assertIn("No file tools", str(last))
        self.assertNotIn("valid source read", str(last))

    def test_tools_rejected(self):
        error = HTTPError("local", 400, "No tools", {}, BytesIO(b"unsupported tools"))
        result = self.run_with(error)
        self.assertFalse(result.ok)
        self.assertFalse(result.meta["retryable"])


class Versions(unittest.TestCase):
    def setUp(self):
        from myrmia import Client

        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        # Keep simulated endpoint leases separate from real workers and other tests.
        home = patch.dict("os.environ", HOME=tmp.name, USERPROFILE=tmp.name)
        home.start()
        self.addCleanup(home.stop)
        self.state = self.root / "state"
        self.client = Client(self.state, repair_limit=0)
        self.addCleanup(self.client.close)
        self.worker = self.client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
        self.names = ["a/main.py", "b/main.py"]
        self.values = ["print(1)\r\n", "print(2)\n"]
        self.group = [tool(n, n, v) for n, v in zip(self.names, self.values)]
        self.approval = "PASS " + json.dumps(dict(zip(self.names, self.values)))

    def submit(self, post, **inputs):
        from myrmia import Job

        job = Job(
            "Write a/main.py and b/main.py.",
            self.worker,
            "Check both files.",
            max_calls=3,
            **inputs,
        )
        run = self.client.submit(job)
        run.wait(5)
        return run

    @patch("myrmia.workers.openai_compat._post_json")
    def test_reopen(self, post):
        from myrmia import Client

        post.side_effect = [reply(tools=self.group), reply(None), reply(self.approval)]
        run = self.submit(post)
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        self.assertEqual(post.call_count, 3)
        review = json.dumps(post.call_args.args[1])
        self.assertIn("literal excerpt", review)
        self.client.close()
        with Client(self.state) as other:
            saved = other.run(run.id)
            self.assertEqual(
                [f.read_bytes() for f in saved.artifacts()], [v.encode() for v in self.values]
            )
            pub = saved.result_manifest()["publication"]
            self.assertTrue(pub["intact"])
            saved.artifacts()[0].write_text("changed")
            self.assertEqual(saved.artifacts(), [])
            self.assertIsNone(saved.result_manifest()["publication"])
            self.assertIsNone(saved.submission_trace()["result_manifest"]["publication"])
            with self.assertRaises(ValueError):
                saved.file(pub["files"][1])

    @patch("myrmia.workers.openai_compat._post_json")
    def test_partial(self, post):
        post.side_effect = [reply(tools=self.group[:1])]
        run = self.submit(post)
        self.assertFalse(run.artifacts())
        [version] = run.result_manifest()["candidates"]
        self.assertFalse(version["complete"])
        self.assertEqual(version["manifest"][1]["status"], "missing")
        self.assertEqual(len(version["files"]), 1)

    @patch("myrmia.workers.openai_compat._post_json")
    def test_incomplete_review(self, post):
        post.side_effect = [
            reply(tools=self.group),
            reply(None),
            reply('PASS {"a/main.py":"print(1)"}'),
        ]
        run = self.submit(post)
        self.assertFalse(run.artifacts())
        self.assertEqual(post.call_count, 3)

    @patch("myrmia.workers.openai_compat._post_json")
    def test_missing_group(self, post):
        post.return_value = reply("I wrote both files")
        run = self.submit(post)
        self.assertFalse(run.artifacts())
        [version] = run.result_manifest()["candidates"]
        self.assertEqual(version["files"], [])
        self.assertEqual([x["status"] for x in version["manifest"]], ["missing", "missing"])

    @patch("myrmia.workers.openai_compat._post_json")
    def test_changed_original(self, post):
        source = self.root / "source"
        source.mkdir()
        (source / "input.txt").write_text("original")
        post.side_effect = [reply(tools=self.group), reply(None), reply(self.approval)]
        run = self.submit(post, project=source)
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        store = self.client._store
        task = store.get_task(store.get_run(run.id)["root_task_id"])
        version = run.result_manifest()["publication"]["version"]
        slot = version + "-review"
        self.assertEqual(
            file_sets.review_files(store, task, slot)[self.names[0]], self.values[0].encode()
        )
        session, _ = file_sets.contract(store, task)
        (session.root / "0").write_bytes(b"replaced")
        with self.assertRaisesRegex(ValueError, "archived input"):
            file_sets.review_files(store, task, slot)

    @patch("myrmia.workers.openai_compat._post_json")
    def test_wrong_role(self, post):
        approval = reply(self.approval)
        approval["choices"][0]["message"]["role"] = "user"
        post.side_effect = [reply(tools=self.group), reply(None), approval]
        run = self.submit(post)
        self.assertFalse(run.artifacts())

    @patch("myrmia.workers.openai_compat._post_json")
    def test_linked_file(self, post):
        post.side_effect = [reply(tools=self.group), reply(None), reply(self.approval)]
        run = self.submit(post)
        path = run.artifacts()[0]
        relative = run.result_manifest()["publication"]["files"][0]
        path.unlink()
        path.symlink_to(run.candidates()[0])
        self.assertFalse(run.artifacts())
        with self.assertRaises(ValueError):
            run.file(relative)

    def test_restart_after_approval(self):
        from myrmia import Client, submission

        child = r"""
from pathlib import Path
from contextlib import nullcontext
from unittest.mock import patch
import os,sys,json
from myrmia import Client,Job,submission
from tests.test_file_sets import tool,reply
state,source,grammar,outcome=sys.argv[1:]
if grammar=="legacy":
    event=submission.Submission.event
    def legacy(self,kind,**data):
        if kind=="file_review":
            data.pop("grammar")
        return event(self,kind,**data)
    submission.Submission.event=legacy
client=Client(state,repair_limit=0)
worker=client.add_worker("mock",endpoint="http://127.0.0.1:18543/v1")
files={"a/main.py":"print(1)","b/main.py":"print(2)"}
group=[tool(k,k,v) for k,v in files.items()]
verdict="PASS\n"+json.dumps(files) if outcome=="PASS" else "FAIL\n\nMissing a total."
client._controller._finish_check=lambda *args,**kw:os._exit(43)
with patch.object(client._store,"transport_slot",return_value=nullcontext()),patch("myrmia.documents._get_json",return_value={}),patch("myrmia.workers.openai_compat._post_json",side_effect=[reply(tools=group),reply(None),reply(verdict)]):
    run=client.submit(Job("Write a/main.py and b/main.py.",worker,"Check both files.",project=source,max_calls=3))
    session=submission.load(client._store,run.id)
    Path(state,"ids").write_text(json.dumps([run.id,session.id]))
    run.wait(6)
"""
        source = self.root / "inputs"
        source.mkdir()
        (source / "source.txt").write_bytes(b"original")
        for fault, grammar, verdict, expected in [
            ("unchanged", "current", "PASS", "PASS"),
            ("input", "current", "PASS", "NO VERDICT"),
            ("candidate", "current", "PASS", "NO VERDICT"),
            ("unchanged", "legacy", "PASS", "NO VERDICT"),
            ("unchanged", "legacy", "FAIL", "NO VERDICT"),
            ("unchanged", "current", "FAIL", "FAIL"),
        ]:
            with self.subTest(fault=fault, grammar=grammar, verdict=verdict):
                state = self.root / (fault + grammar + verdict)
                test = subprocess.run(
                    [sys.executable, "-c", child, str(state), str(source), grammar, verdict],
                    timeout=15,
                )
                self.assertEqual(test.returncode, 43)
                rid, sid = json.loads((state / "ids").read_text())
                if fault == "input":
                    (state / "submissions" / sid / "0").write_bytes(b"changed")
                if fault == "candidate":
                    next((state / "runs" / rid / "versions").glob("*/a/main.py")).unlink()
                with (
                    patch("myrmia.workers.openai_compat._post_json") as post,
                    Client(state) as reopened,
                ):
                    run = reopened.run(rid).wait(5)
                    self.assertEqual(len(run.artifacts()), 2 if expected == "PASS" else 0)
                    checks = [e["detail"] for e in run.events() if e["type"] == "check"]
                    if fault == "unchanged":
                        self.assertEqual([c["verdict"] for c in checks], [expected])
                        if expected == "FAIL":
                            self.assertEqual(checks[0]["evidence"], "FAIL\n\nMissing a total.")
                        [receipt] = [
                            e["data"]["content"]
                            for e in run.submission_trace()["events"]
                            if e["kind"] == "receive" and e["data"]["role"]["kind"] == "verify"
                        ]
                        self.assertTrue(receipt.startswith(verdict + "\n"))
                    self.assertEqual(
                        submission.load(reopened._store, rid).trace()["balance"]["dispatched"], 3
                    )
                    post.assert_not_called()

    def test_bad_verdict(self):
        data = dict(zip(self.names, [v.encode() for v in self.values]))
        for approval in [
            'PASS "print(1)"',
            'PASS {"a/main.py":"print(1)","a/main.py":"print(1)","b/main.py":"print(2)"}',
            'PASS {"a/main.py":"print(2)","b/main.py":"print(1)"}',
            self.approval + " more",
        ]:
            self.assertIsNone(file_sets.verdict(data, approval)[0])

    def test_versioned_verdict(self):
        data = dict(zip(self.names, [v.encode() for v in self.values]))
        for sep in (" ", "\n", "\n\n", "\t", "\r\n"):
            positive = self.approval.replace("PASS ", "PASS" + sep, 1)
            negative = "FAIL" + sep + "Incorrect order."
            self.assertTrue(file_sets.verdict(data, positive)[0])
            self.assertEqual(file_sets.verdict(data, negative), (False, negative))
            if sep != " ":
                self.assertIsNone(file_sets.verdict(data, positive, grammar=1)[0])
                self.assertIsNone(file_sets.verdict(data, negative, grammar=1)[0])
        for text in (
            "NEEDS_TEST",
            "FAIL",
            "FAIL\nPASS",
            'FAIL\nTotals differ. PASS {"a":"alpha","b":"beta"}',
            "FAIL Missing row.\n**PASS**\n{}",
            "FAIL Incorrect.\nNEEDS_TEST.",
            "FAIL reason.\nPASS\n{}",
            "pass {}",
            "PASSABLE {}",
            "FAILURE",
            "PASS\n{}",
        ):
            self.assertIsNone(file_sets.verdict(data, text)[0])
        for version in (None, True, 0, 3):
            with self.assertRaisesRegex(ValueError, "Unknown"):
                file_sets.verdict(data, self.approval, grammar=version)

    def test_conflicts_and_budgeted_repair(self):
        from myrmia import Client

        for i, reason in enumerate(
            ["FAIL\nNEEDS_TEST", "FAIL\nWrong.\rNEEDS_TEST", "FAIL\nIncorrect PASS in status.csv"]
        ):
            repair = i == 2
            with (
                self.subTest(reason=reason),
                Client(self.root / str(i)) as client,
                patch("myrmia.workers.openai_compat._post_json") as post,
                patch("myrmia.documents._get_json", return_value={}),
            ):
                worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
                post.side_effect = [
                    reply(
                        tools=[
                            tool("status", "status.csv", "result\nPASS"),
                            tool("notes", "notes.md", "Original"),
                        ]
                    ),
                    reply(None),
                    reply(reason),
                    reply(
                        tools=[
                            tool("status2", "status.csv", "result\nFAIL"),
                            tool("notes2", "notes.md", "Corrected"),
                        ]
                    ),
                    reply(None),
                    reply(
                        "PASS\n"
                        + json.dumps({"status.csv": "result\nFAIL", "notes.md": "Corrected"})
                    ),
                ]
                run = client.submit_prompt(
                    "Write status.csv and notes.md.", worker=worker, plan=False, max_calls=6
                ).wait(6)
                self.assertEqual(post.call_count, 6 if repair else 3)
                self.assertEqual(
                    [e["detail"]["verdict"] for e in run.events() if e["type"] == "check"],
                    ["FAIL", "PASS"] if repair else ["NO VERDICT"],
                )
                self.assertEqual(len(run.result_manifest()["candidates"]), 2 if repair else 1)
                self.assertEqual(
                    [p.read_bytes() for p in run.artifacts()],
                    [b"result\nFAIL", b"Corrected"] if repair else [],
                )
