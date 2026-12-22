"""Preserve the off-policy failure while testing a shorter synthetic replay."""

from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from benchmarks import queued_trial as trial
from myrmia import Client, Job, diagnostics
from tests.test_file_sets import tool
from tests.test_models import reply
from tests.test_ollama_review import response, writes

BAD = 'MYRMIA {"write":0,"content":"ignored"}'


class Stops(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.client = Client(self.root / "state")
        self.addCleanup(self.client.close)
        self.worker = self.client.add_worker(
            trial.MODEL, endpoint=trial.ENDPOINT, reasoning="medium"
        )
        info = dict(models=[dict(name=trial.MODEL, context_length=262144)])
        for name in ["myrmia.documents._get_json", "myrmia.workers.openai_compat._get_json"]:
            service = patch(name, return_value=info)
            service.start()
            self.addCleanup(service.stop)
        post = patch("myrmia.workers.openai_compat._post_json")
        self.post = post.start()
        self.addCleanup(post.stop)

    def submit(self, goal, replies, **options):
        self.post.side_effect = [
            dict(reply(r) if isinstance(r, str) else r, model=trial.MODEL) for r in replies
        ]
        run = self.client.submit_prompt(goal, worker=self.worker, sole_model=True, **options).wait(
            6
        )
        self.trace = run.submission_trace()
        self.assertFalse(self.trace["balance"]["discrepancies"])
        self.sends = [e["data"]["payload"] for e in self.trace["events"] if e["kind"] == "send"]
        return run

    def test_aprons_on_earlier_text_route(self):
        # Reproduce 5c39906 before the separate file declaration change.
        with patch(
            "myrmia.directions.explicit", side_effect=lambda goal, location, quoted, **options: goal
        ):
            self.aprons(grouped=False)

    def test_aprons(self):
        self.aprons(grouped=True)

    def aprons(self, grouped):
        source = Path(__file__).resolve().parents[1] / "plans/allocation/fourth-queued-results"
        record = json.loads(
            (source / "walkthrough.html")
            .read_text()
            .split('id="observation">')[1]
            .split("</script>")[0]
        )
        expected = [e["data"]["payload"] for e in record["events"] if e["kind"] == "send"]
        receipts = [e["data"] for e in record["events"] if e["kind"] == "receive"]
        replies = [dict(reply(r["content"]), usage=r["usage"]) for r in receipts]
        run = self.submit(record["request"], replies, project=source / "case/project")
        self.assertEqual(run.status, "failed")
        self.assertEqual(self.trace["run"]["error"], diagnostics.PROJECT_STOP)
        self.assertEqual(self.trace["balance"]["uncommitted"], 13)
        self.assertEqual(self.post.call_count, 3)
        if grouped:
            self.assertIn("root writes", str(self.sends[0]))
            self.assertIn("tools", self.sends[1])
            self.assertIn("native write_file", self.sends[2]["messages"][-1]["content"])
            self.assertEqual(
                next(
                    e["data"]["filenames"] for e in self.trace["events"] if e["kind"] == "file_set"
                ),
                ["pull.txt", "closet.txt"],
            )
            for send in self.sends:
                self.assertTrue(any(record["request"] in m["content"] for m in send["messages"]))
        else:
            self.assertEqual(self.sends[:2], expected[:2])
            self.assertTrue(
                self.sends[2]["messages"][-1]["content"].startswith(
                    expected[2]["messages"][-1]["content"]
                )
            )
            self.assertIn("No file tools", self.sends[2]["messages"][-1]["content"])
            expected[2]["messages"][-1]["content"] = self.sends[2]["messages"][-1]["content"]
            self.assertEqual(self.sends, expected[:3])

        def pairs(trace):
            return [
                (e["data"]["command"], e["data"]["result"])
                for e in trace["events"]
                if e["kind"] == "workspace"
            ]

        self.assertEqual(pairs(self.trace), pairs(record)[:2])
        self.client.close()
        with Client(self.root / "state") as client:
            reopened = client.run(run.id)
            self.assertEqual(reopened.status, "failed")
            self.assertFalse(reopened.artifacts())
            self.assertEqual(reopened.submission_trace()["balance"], self.trace["balance"])

    def test_writer_correction(self):
        run = self.submit(
            "What is 2+2?", [BAD, 'MYRMIA {"notes":0}', BAD, "Four", 'PASS "Four"'], plan=False
        )
        self.assertEqual(run.status, "completed", self.trace["run"]["error"])
        self.assertEqual(len(self.sends), 5)
        self.assertNotIn("valid source read", str(self.sends[1]))

    def test_duplicate_question(self):
        run = self.submit(
            "What is 2+2?",
            ['MYRMIA {"question":"first","question":"second"}', 'MYRMIA {"note":"x","write":"y"}'],
            plan=False,
        )
        self.assertEqual(self.trace["run"]["error"], diagnostics.PROJECT_STOP)
        self.assertFalse(run.artifacts())
        self.assertFalse(any(e["kind"] in ("note", "question") for e in self.trace["events"]))

    def test_draft_fallback(self):
        run = self.submit("What is 2+2?", [BAD, BAD, "Four", 'PASS "Four"'])
        self.assertEqual(run.status, "completed", self.trace["run"]["error"])
        self.assertEqual(len(self.sends), 4)
        self.assertIn("Return the requested plan.", str(self.sends[1]))
        self.assertTrue(
            any(
                e["kind"] == "discarded_plan" and e["data"]["reason"] == diagnostics.PROJECT_STOP
                for e in self.trace["events"]
            )
        )

    def test_native_reset(self):
        files = {"r.md": "short", "v.csv": "a,b"}
        listing = tool("list", "")
        listing["function"]["name"] = "list_dir"
        run = self.submit(
            "Write r.md and v.csv.",
            [
                BAD,
                reply(tools=[listing]),
                BAD,
                reply(tools=[tool(k, k, v) for k, v in files.items()]),
                reply(None),
                dict(
                    reply("PASS " + json.dumps(files)),
                    choices=[
                        dict(
                            message=dict(
                                role="assistant",
                                content="PASS " + json.dumps(files),
                                reasoning="omitted",
                            ),
                            finish_reason="stop",
                        )
                    ],
                    usage=dict(prompt_tokens=77, completion_tokens=22, total_tokens=99),
                ),
            ],
            plan=False,
        )
        self.assertEqual(run.status, "completed", self.trace["run"]["error"])
        self.assertIn("native write_file", str(self.sends[1]))
        self.assertEqual(len(run.artifacts()), 2)

    def test_last_planner_turn(self):
        run = self.submit(
            "What is 2+2?",
            [BAD, 'MYRMIA {"note":"x"}', "Four", 'PASS "Four"'],
            plan=True,
            max_calls=4,
        )
        self.assertEqual(run.status, "completed", self.trace["run"]["error"])
        kinds = [e["kind"] for e in self.trace["events"]]
        self.assertEqual(kinds.count("workspace"), 1)
        self.assertIn("planning_stop", kinds)
        self.assertNotIn("note", kinds)

    def test_native_continuation(self):
        folder = self.root / "project"
        folder.mkdir()
        (folder / "input.txt").write_text("abc")
        listing = tool("list", "")
        listing["function"]["name"] = "list_dir"
        run = self.submit(
            "Write r.md and v.csv.",
            [reply(tools=[listing]), BAD, 'MYRMIA {"note":"x"}'],
            project=folder,
            plan=False,
            max_calls=5,
        )
        self.assertEqual(run.status, "failed")
        self.assertEqual(len(self.sends), 3)
        self.assertNotIn("valid source read", str(self.sends[-1]))
        self.assertFalse(any(e["kind"] == "note" for e in self.trace["events"]))

    def test_binary(self):
        folder = self.root / "project"
        folder.mkdir()
        (folder / "pic.bin").write_bytes(bytes([255, 0]))
        self.submit(
            "List the filenames in this project.",
            [BAD, BAD],
            project=folder,
            plan=False,
            max_calls=5,
        )
        self.assertEqual(len(self.sends), 2)
        self.assertNotIn("valid source read", str(self.sends[1]))

    def test_repair_reads_error_as_data(self):
        files = {"r.md": "ERROR: customer note", "v.csv": "a,b"}
        corrected = files | {"r.md": "corrected"}
        run = self.submit(
            "Write r.md and v.csv.",
            [
                *writes(files),
                response("FAIL Incorrect r.md."),
                BAD,
                reply(tools=[tool("read", "r.md")]),
                BAD,
                *writes(corrected),
                response("PASS " + json.dumps(corrected)),
            ],
            plan=False,
            max_calls=14,
        )
        self.assertEqual(run.status, "completed", self.trace["run"]["error"])
        self.assertEqual(len(self.sends), 9)
        self.assertIn(files["r.md"], self.sends[5]["messages"][-1]["content"])
        self.assertEqual(len(run.artifacts()), 2)

    def test_required_tool_rejection(self):
        for code in (400, 404, 422):
            self.post.reset_mock()
            self.post.side_effect = HTTPError(
                "local", code, "No tools", {}, BytesIO(b"unsupported tools")
            )
            job = Job(
                "Modify main.py to print 2.",
                self.worker,
                "main.py prints 2",
                files={"main.py": "print(1)"},
                max_calls=5,
            )
            run = self.client.submit(job).wait(5)
            trace = run.submission_trace()
            self.assertEqual(self.post.call_count, 1)
            self.assertIn("required file tools rejected", trace["run"]["error"])
            self.assertEqual(trace["balance"]["dispatched"], 1)
            self.assertFalse(trace["balance"]["discrepancies"])
            self.assertFalse(run.artifacts())

    def test_read_after_mandatory_write(self):
        self.post.side_effect = [
            reply(tools=[tool("first", "main.py", "print(2)")]),
            reply(tools=[tool("again", "main.py")]),
            reply(BAD),
            reply('MYRMIA {"note":"unfunded"}'),
        ]
        job = Job(
            "Modify main.py to print 2.",
            self.worker,
            "main.py prints 2",
            files={"main.py": "print(1)"},
            max_calls=5,
        )
        run = self.client.submit(job).wait(6)
        t = run.submission_trace()
        self.assertEqual(run.status, "failed")
        self.assertEqual(self.post.call_count, 4)
        last = self.post.call_args_list[-1].args[1]["messages"][-1]["content"]
        self.assertNotIn("valid source read", last)
        self.assertNotIn("write_file", last)
        self.assertIn("Acknowledge the completed write.", last)
        self.assertEqual(sum(e["kind"] == "workspace" for e in t["events"]), 1)
        self.assertFalse(any(e["kind"] == "note" for e in t["events"]))
        self.assertFalse(t["balance"]["discrepancies"])
        self.assertFalse(run.artifacts())

    def test_only_discovery_remains(self):
        source = self.root / "source"
        source.mkdir()
        (source / "b.txt").write_text("x" * 6000 + "AMBER")
        for second in (BAD, 'MYRMIA {"note":"x"}', 'MYRMIA {"read":0,"offset":5500}'):
            read = "read" in second
            run = self.submit(
                "What is the last word of b.txt?",
                [BAD, second, "AMBER", 'PASS "AMBER"'],
                project=source,
                plan=False,
                max_calls=4,
            )
            self.assertFalse(any(e["kind"] == "note" for e in self.trace["events"]))
            if read:
                self.assertEqual(run.status, "completed", self.trace["run"]["error"])
                self.assertIn("AMBER", str(self.sends[2]))
            else:
                self.assertEqual(run.status, "failed")
                self.assertEqual(self.trace["run"]["error"], "Tool loop stopped by run limits")
                self.assertEqual(len(self.sends), 2)
                self.assertEqual(self.trace["balance"]["uncommitted"], 2)
