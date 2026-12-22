"""Ordinary submission through delivery. All inference is offline."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from myrmia import Client, Job, board
from tests.test_file_sets import tool
from tests.test_models import reply


class Queued(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = self.root / "state"
        self.client = Client(self.state, repair_limit=0)
        self.addCleanup(self.client.close)
        self.worker = self.client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
        self.goal = "Write report.md and results.csv."
        self.plan = dict(
            title="Report",
            instructions="Keep both views aligned.",
            check="Check totals.",
            subtasks=[
                dict(goal="Determine total count.", check="Check count."),
                dict(goal="Determine labels.", check="Check labels."),
            ],
        )
        self.files = {"report.md": "some text", "results.csv": "item,count"}
        p = patch("myrmia.workers.openai_compat._post_json")
        self.addCleanup(p.stop)
        self.post = p.start()
        p = patch("myrmia.documents._get_json", return_value={})
        self.addCleanup(p.stop)
        p.start()

    def writes(self):
        return [
            reply(tools=[tool(k, k, v) for k, v in self.files.items()]),
            reply(None),
            reply("PASS " + json.dumps(self.files)),
        ]

    def check_run(self, run, calls):
        run.wait(6)
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        self.assertEqual([p.read_text() for p in run.artifacts()], list(self.files.values()))
        trace = run.submission_trace()
        self.assertEqual(trace["request"]["goal"], self.goal)
        self.assertEqual(trace["balance"]["dispatched"], calls)
        self.assertEqual([i["target"] for i in trace["result_manifest"]["items"]], list(self.files))
        return [e["data"] for e in trace["events"] if e["kind"] == "send"]

    def test_location_default(self):
        self.goal = "Save report.md. Write the final table in results.csv."
        self.post.side_effect = [dict(r, model="mock") for r in self.writes()]
        run = self.client.submit_prompt(self.goal, worker=self.worker, max_calls=3, sole_model=True)
        sends = self.check_run(run, 3)
        self.assertTrue(all(not s.get("review_window") for s in sends))

    def single(self, responses, *, limit=10):
        self.post.side_effect = [
            dict(reply(x), model="mock") for x in ["bad table\nMYRMIA {}", *responses]
        ]
        folder = self.root / "project"
        folder.mkdir(exist_ok=True)
        (folder / "data.csv").write_text("stock,price\nRED,1.50\n")
        run = self.client.submit_prompt(
            "Use data.csv. Save order.csv.",
            worker=self.worker,
            project=folder,
            plan=False,
            sole_model=True,
            max_calls=limit,
        ).wait(6)
        trace = run.submission_trace()
        self.assertEqual(trace["balance"]["discrepancies"], [])
        self.assertFalse(run.artifacts())
        self.assertEqual(run.status, "failed", run.snapshot()["run"]["error"])
        self.assertFalse(any(e["kind"] == "note" for e in trace["events"]))
        return run, trace, [e["data"] for e in trace["events"] if e["kind"] == "send"]

    def test_checker_bounded_errors(self):
        pair = 'MYRMIA {"write":"order.csv"}\nMYRMIA {"write":"note.md"}'
        for responses in [
            [pair, pair],
            ['MYRMIA {"note":"x","write_file":"b"}', 'MYRMIA {"read":0,"write":"c"}'],
            ['MYRMIA {"note":"x","note":"y"}', 'MYRMIA {"read":100}'],
        ]:
            run, t, sends = self.single(responses)
            self.assertEqual(len(sends), 3)
            self.assertIn("Do not write files", sends[-1]["payload"]["messages"][-1]["content"])
            pages = [e["data"]["result"] for e in t["events"] if e["kind"] == "workspace"]
            self.assertEqual(len(pages), 2)
            self.assertTrue(all("error" in p for p in pages))
            self.assertIn("two failed", run.snapshot()["run"]["error"])
        self.client.close()
        with Client(self.state) as client:
            reopened = client.run(run.id)
            self.assertFalse(reopened.artifacts())
            self.assertEqual(reopened.submission_trace()["balance"], t["balance"])

    def test_checker_can_recover(self):
        bad = 'MYRMIA {"write":"order.csv"}'
        for valid in ['MYRMIA {"notes":0}', 'MYRMIA {"read":0,"find":"missing"}']:
            run, t, sends = self.single([bad, valid, bad, "FAIL Incorrect table"])
            self.assertEqual(len(sends), 5)
            self.assertNotIn("two failed", run.snapshot()["run"]["error"])
        run, t, sends = self.single([bad, bad], limit=3)
        self.assertEqual(len(sends), 3)
        last = sends[-1]["payload"]["messages"][-1]["content"]
        self.assertIn("Return the required verdict.", last)
        self.assertNotIn("request one", last)
        self.assertEqual(sum(e["kind"] == "workspace" for e in t["events"]), 1)
        run, t, sends = self.single([bad], limit=2)
        self.assertEqual(len(sends), 2)
        self.assertFalse([e for e in t["events"] if e["kind"] == "workspace"])

    def test_direct(self):
        with self.assertRaisesRegex(ValueError, "3 calls"):
            self.client.submit_prompt(self.goal, worker=self.worker, max_calls=2)
        self.post.assert_not_called()
        self.post.side_effect = self.writes()
        run = self.client.submit_prompt(self.goal, worker=self.worker, max_calls=3)
        sends = self.check_run(run, 3)
        self.assertTrue(sends[0]["payload"]["tools"])
        self.assertIn("ONE response", str(sends[0]["payload"]))
        self.assertIn("literal excerpt", str(sends[-1]["payload"]))

    def test_integrator_stop(self):
        bad = reply('MYRMIA {"write":"not a tool"}')
        self.post.side_effect = [
            reply(json.dumps(self.plan)),
            reply("some text"),
            reply('PASS "some text"'),
            reply("item,count"),
            reply('PASS "item,count"'),
            bad,
            bad,
        ]
        run = self.client.submit_prompt(
            self.goal, worker=self.worker, max_calls=14, deadline=None
        ).wait(6)
        t = run.submission_trace()
        self.assertEqual(run.status, "failed")
        self.assertIn("two failed", t["run"]["error"])
        self.assertFalse(run.artifacts())
        self.assertFalse(t["balance"]["discrepancies"])
        self.assertEqual(t["balance"]["dispatched"], 7)
        self.assertIn(
            "native write_file", str([e["data"] for e in t["events"] if e["kind"] == "send"][-1])
        )

    def test_split(self):
        for limit, deadline, split in [(7, None, False), (8, None, True), (8, 600, False)]:
            with self.subTest(limit=limit, deadline=deadline):
                extra = (
                    [
                        reply("some text"),
                        reply('PASS "some text"'),
                        reply("item,count"),
                        reply('PASS "item,count"'),
                    ]
                    if split
                    else []
                )
                self.post.side_effect = [reply(json.dumps(self.plan)), *extra, *self.writes()]
                run = self.client.submit_prompt(
                    self.goal, worker=self.worker, max_calls=limit, deadline=deadline
                )
                sends = self.check_run(run, 8 if split else 4)
                self.assertIn("root writes", str(sends[0]["payload"]))
                [cost] = [
                    e["data"]
                    for e in run.submission_trace()["events"]
                    if e["kind"] == "proposal_tree"
                ]
                self.assertEqual(cost["estimate"]["minimum"], 7)
                self.assertEqual(cost["planning_calls"], 1)
                for send in sends[1:-3]:
                    self.assertFalse(send["payload"].get("tools"))
                self.assertEqual(sends[-3]["role"]["kind"], "integrate" if split else "solve")

    def test_bad_optional_plan(self):
        self.post.side_effect = [reply("Oops"), *self.writes()]
        self.check_run(self.client.submit_prompt(self.goal, worker=self.worker, max_calls=4), 4)

    def test_large_project(self):
        project = self.root / "project"
        project.mkdir()
        (project / "source.txt").write_text("x" * 5000)
        self.goal = "Read source.txt at byte offset 3000. " + self.goal
        with self.assertRaises(ValueError):
            self.client.submit_prompt(self.goal, worker=self.worker, project=project, max_calls=3)
        self.post.assert_not_called()
        self.post.side_effect = [reply('MYRMIA {"read":0,"offset":3000}'), *self.writes()]
        run = self.client.submit_prompt(self.goal, worker=self.worker, project=project, max_calls=4)
        self.check_run(run, 4)

    def test_draft_handoff(self):
        self.post.side_effect = [reply(json.dumps(dict(self.plan, subtasks=[]))), *self.writes()]
        fields = self.client.draft(self.goal, self.worker, max_calls=4)
        proposal = dict(
            goal="Write report.md.", worker=self.worker, draft_id=fields["draft_id"], max_calls=4
        )
        with self.assertRaisesRegex(ValueError, "file set") as changed:
            board.draft(self.client._controller, proposal)
        self.assertEqual(self.client.trace(changed.exception.submission_id)["status"], "stopped")
        run = self.client.submit(Job(self.goal, self.worker, **dict(fields, max_calls=4)))
        self.check_run(run, 4)

    def test_queue_cli(self):
        self.client.close()
        cli = [sys.executable, "-m", "myrmia", "--state-dir", str(self.state)]
        rid = subprocess.check_output(
            [*cli, "ask", self.goal, "--queue", "--worker", self.worker, "--max-calls", "3"],
            text=True,
            timeout=12,
        ).strip()
        self.post.side_effect = self.writes()
        with Client(self.state) as restarted:
            self.check_run(restarted.run(rid), 3)
        report = json.loads(subprocess.check_output([*cli, "results", rid], text=True, timeout=12))
        self.assertTrue(report["publication"]["intact"])

    def test_single(self):
        self.goal = "Write report.md."
        self.files = {"report.md": "some text"}
        self.post.side_effect = [reply("some text"), reply('PASS "some text"')]
        self.check_run(self.client.submit_prompt(self.goal, worker=self.worker, max_calls=2), 2)

    def test_destinations(self):
        for goal in (
            "Return both report.md and results.csv.",
            "Write a report.md and results.csv.",
            "Write report.md and results.csv. Do not modify inputs in place.",
            "Write report.md and results.csv. No in-place edits.",
            "Write report.md with a summary and results.csv with the raw data.",
            "Write report.md and results.csv. Remove duplicate rows from results.csv.",
        ):
            with self.subTest(goal=goal):
                self.goal = goal
                self.post.side_effect = self.writes()
                self.check_run(self.client.submit_prompt(goal, worker=self.worker, max_calls=3), 3)
        self.post.reset_mock()
        for suffix in (
            ". Produce an HTML page.",
            ", plus a PDF.",
            " and an HTML page.",
            ", plus an HTML page.",
            " in place.",
            ". Also provide a web page.",
            ". Also build a self-contained HTML page.",
            ". Also create an interactive HTML page.",
            ". Also create a chart.png.",
        ):
            with self.assertRaises(ValueError):
                self.client.submit_prompt(
                    "Write report.md, results.csv" + suffix, worker=self.worker
                )
        self.post.assert_not_called()

    def test_conflicting_plans(self):
        for text in (
            "Rename results.csv to new.csv.",
            "Do not write results.csv.",
            "Do not write a table in results.csv.",
            "Do not draft a table in results.csv.",
            "Only put a note in another.md.",
            "Only draft a note in report.md.",
            "Check quantities and do not write a table in results.csv.",
            "Check quantities, then write only a note in report.md.",
            'Check results.csv then only write a note in "report.md".',
            "Only write a note in report.md.",
            "Only write a note in report.md using results.csv.",
            "Write only a note in report.md.",
            "Omit results.csv.",
            "Return only results.csv.",
            "Write only report.md, not results.csv.",
            "Leave out results.csv.",
            "Return just report.md.",
            "Keep only report.md.",
            "Skip writing results.csv.",
            "Add extra.csv to the files.",
        ):
            with self.subTest(text=text):
                self.post.side_effect = [
                    reply(json.dumps(dict(self.plan, instructions=text, subtasks=[]))),
                    *self.writes(),
                ]
                run = self.client.submit_prompt(self.goal, worker=self.worker, max_calls=7)
                with self.assertRaisesRegex(ValueError, "file set"):
                    run.guide(text)
                sends = self.check_run(run, 4)
                self.assertNotIn(text, str(sends))
                self.assertIn("three for the final owner", str(sends[0]))
                with self.assertRaises(ValueError):
                    self.client.preview(
                        Job(self.goal, self.worker, "Check totals.", instructions=text)
                    )

    def test_replacement_restart(self):
        from myrmia import submission

        self.post.side_effect = [reply(json.dumps(dict(self.plan, subtasks=[]))), *self.writes()]
        fields = self.client.draft(self.goal, self.worker, max_calls=4)
        with (
            patch.object(submission.Submission, "inherit", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            board.draft(
                self.client._controller,
                dict(
                    goal="Write report.md.",
                    worker=self.worker,
                    draft_id=fields["draft_id"],
                    max_calls=4,
                ),
            )
        [lost] = [row["id"] for row in self.client.submissions() if row["status"] == "received"]
        submission.recover(self.client._store)
        self.assertEqual(self.client.trace(lost)["status"], "stopped")
        with self.assertRaises(ValueError):
            self.client.submit(
                Job("Write report.md.", self.worker, "Check totals.", draft_id=lost, max_calls=4)
            )
        self.check_run(
            self.client.submit(Job(self.goal, self.worker, **dict(fields, max_calls=4))), 4
        )

    def test_no_legacy_fallback(self):
        scripted = self.client.scripted("exact", lambda request: "OK")
        for goal, instructions in ((self.goal, ""), ("Write report.md.", "Write results.csv.")):
            with self.assertRaises(ValueError):
                self.client.preview(
                    Job(goal, scripted, "OK", filename="report.md", instructions=instructions)
                )
        self.client.close()
        cli = [sys.executable, "-m", "myrmia", "--state-dir", str(self.state)]
        for check in ([], ["--check", ""]):
            result = subprocess.run(
                [*cli, "submit", self.goal, "--worker", self.worker, "--max-calls", "1", *check],
                capture_output=True,
                text=True,
                timeout=12,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("file set", result.stderr)

    def test_sole_model(self):
        for index in range(3):
            replies = [dict(r, model="mock") for r in self.writes()]
            replies[index]["model"] = "different"
            self.post.side_effect = replies
            run = self.client.submit_prompt(
                self.goal, worker=self.worker, max_calls=3, sole_model=True
            ).wait(6)
            self.assertNotEqual(run.status, "completed")
            self.assertFalse(list(run.artifacts()))
            self.assertEqual(run.submission_trace()["balance"]["dispatched"], index + 1)

    def test_single_restrictions(self):
        goal = "Draft a note in report.md."
        for conflict in ("Never put a note in report.md.", "Only draft a note in other.md."):
            with self.subTest(conflict=conflict):
                self.post.side_effect = [
                    reply(json.dumps(dict(self.plan, instructions=conflict, subtasks=[]))),
                    reply("Approved"),
                    reply('PASS "Approved"'),
                ]
                run = self.client.submit_prompt(goal, worker=self.worker, max_calls=6).wait(6)
                self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
                trace = run.submission_trace()
                self.assertIn("discarded_suggestion", [e["kind"] for e in trace["events"]])
                with self.assertRaisesRegex(ValueError, "Conflicting"):
                    run.guide(conflict)
                self.assertEqual([p.name for p in run.artifacts()], ["report.md"])
                sends = [e["data"]["payload"] for e in trace["events"] if e["kind"] == "send"]
                self.assertEqual(len(sends), 3)
                self.assertNotIn(conflict, str(sends[1:]))

    def test_single_conflicting_note(self):
        folder = self.root / "project"
        folder.mkdir()
        (folder / "log.txt").write_text("Items")
        conflict = "Never draft a note in report.md."
        self.post.side_effect = [
            reply("MYRMIA " + json.dumps(dict(note=conflict))),
            reply("Approved"),
            reply('PASS "Approved"'),
        ]
        run = self.client.submit_prompt(
            "Draft a note in report.md.",
            plan=False,
            worker=self.worker,
            project=folder,
            max_calls=4,
        ).wait(6)
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        events = run.submission_trace()["events"]
        self.assertIn("discarded_note", [e["kind"] for e in events])
        self.assertNotIn("note", [e["kind"] for e in events])

    def test_conflicting_note(self):
        self.post.side_effect = [
            reply('MYRMIA {"note":"Omit results.csv."}'),
            reply(json.dumps(dict(self.plan, subtasks=[]))),
            *self.writes(),
        ]
        run = self.client.submit_prompt(self.goal, worker=self.worker, max_calls=5)
        sends = self.check_run(run, 5)
        self.assertNotIn("Omit results.csv.", str(sends[2:]))
        self.assertIn("discarded_note", [e["kind"] for e in run.submission_trace()["events"]])

    def test_price_acknowledgement(self):
        history = {
            role: {"conservative": seconds, "expected": seconds}
            for role, seconds in dict(write=1, ack=7, verify=1, draft=4, solve=1).items()
        }
        self.post.side_effect = self.writes()
        with patch("myrmia.allocation.samples", return_value=history):
            run = self.client.submit_prompt(self.goal, worker=self.worker, max_calls=4, deadline=12)
            self.check_run(run, 3)
        [cost] = [e["data"] for e in run.submission_trace()["events"] if e["kind"] == "preflight"]
        self.assertGreaterEqual(cost["execution_s"], 9)
        self.assertTrue(cost["skip_optional"])

    def test_quoted_path(self):
        with self.assertRaisesRegex(ValueError, "project path"):
            self.client.submit_prompt('Write " report.md" and results.csv.', worker=self.worker)
        self.post.assert_not_called()
        self.goal = """Write "Bob's report-in-place.md" and results.csv."""
        self.files = {"Bob's report-in-place.md": "some text", "results.csv": "item,count"}
        self.post.side_effect = self.writes()
        self.check_run(self.client.submit_prompt(self.goal, worker=self.worker, max_calls=3), 3)

    def test_acknowledgement_window(self):
        project = self.root / "inputs"
        project.mkdir()
        (project / "source.txt").write_text("x" * 5000)
        self.goal = "Read source.txt at byte offset 3000. " + self.goal
        for calls, pooled in [(4, False), (5, False), (8, False), (16, False), (16, True)]:
            with self.subTest(calls=calls, pooled=pooled):
                writes = self.writes()
                writes[0]["choices"][0]["message"]["role"] = "assistant"
                self.post.side_effect = [reply('MYRMIA {"read":0,"offset":3000}'), *writes]
                run = self.client.submit_prompt(
                    self.goal,
                    worker=self.worker,
                    max_calls=calls,
                    project=project,
                    plan=False,
                    shared_pool=pooled,
                )
                _, writer, ack, review = self.check_run(run, 4)
                self.assertIn("xxxx", str(writer["payload"]["messages"][-1]))
                messages = ack["payload"]["messages"]
                self.assertEqual([m["role"] for m in messages[-3:]], ["assistant", "tool", "tool"])
                prefix = writer["payload"]["messages"][:-2]
                self.assertEqual(messages[: len(prefix)], prefix)
                self.assertEqual(messages, self.post.call_args_list[-2].args[1]["messages"])
                self.assertIn("some text", str(review["payload"]))
                if calls == 4:
                    self.assertNotIn("ack_context", ack)
                elif not pooled:
                    fit = ack["ack_context"]
                    self.assertEqual(fit["write_call"], writer["call"])
                    self.assertEqual(fit["removed_exchanges"], 1)
                    self.assertLessEqual(fit["after"] + fit["reserve"], fit["window"])
                    self.assertGreater(fit["before"] + fit["reserve"], fit["window"])

    def test_acknowledgement_too_large(self):
        project = self.root / "inputs"
        project.mkdir()
        (project / "source.txt").write_text("x" * 5000)
        self.goal = "Read source.txt at byte offset 3000. " + self.goal
        self.files["report.md"] = "y" * 3500
        self.post.side_effect = [reply('MYRMIA {"read":0,"offset":3000}'), *self.writes()]
        run = self.client.submit_prompt(
            self.goal, worker=self.worker, max_calls=5, project=project, plan=False
        ).wait(6)
        self.assertFalse(run.artifacts())
        self.assertEqual(self.post.call_count, 2)
        [stop] = [
            e["data"] for e in run.submission_trace()["events"] if e["kind"] == "context_stop"
        ]
        self.assertEqual(stop["ack_context"]["after"], stop["used"])

    def test_acknowledgement_no_reads_to_drop(self):
        self.files["report.md"] = "z" * 3500
        self.post.side_effect = self.writes()
        run = self.client.submit_prompt(self.goal, worker=self.worker, max_calls=3).wait(6)
        self.assertFalse(run.artifacts())
        self.assertEqual(self.post.call_count, 1)
        events = run.submission_trace()["events"]
        [send] = [e["data"] for e in events if e["kind"] == "send"]
        [stop] = [e["data"] for e in events if e["kind"] == "context_stop"]
        self.assertEqual(stop["ack_context"]["write_call"], send["call"])
        self.assertEqual(stop["ack_context"]["removed_exchanges"], 0)
