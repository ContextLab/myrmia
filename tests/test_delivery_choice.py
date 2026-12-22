"""Confirm scope once, keep one clock and publish the reviewed bytes."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from myrmia import Client, DeliveryQuestion, cli, submission
from tests.test_decisions import question, records
from tests.test_file_sets import tool
from tests.test_models import reply


def receipt(text="", tools=None):
    return dict(reply(text, tools=tools), model="mock")


def draft():
    return receipt(
        json.dumps(
            dict(
                title="Notice",
                instructions="Keep the words.",
                check="Check the exact words.",
                subtasks=[],
            )
        )
    )


class Delivery(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        # Mock transports must not share an inference lease with other runs.
        home = patch.dict("os.environ", HOME=temp.name)
        home.start()
        self.addCleanup(home.stop)
        self.home = Path(temp.name)
        self.state = self.home / "state"
        self.folder = self.home / "sources"
        self.folder.mkdir()
        self.open()
        self.worker = self.client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
        for target in ("myrmia.documents._get_json", "myrmia.workers.openai_compat._post_json"):
            mock = patch(target, return_value={})
            self.addCleanup(mock.stop)
            self.post = mock.start()

    def open(self):
        self.client = Client(self.state, max_workers=1, repair_limit=0)
        self.addCleanup(self.client.close)

    def ask(self, goal="Save hello world in notes.md.", **options):
        with self.assertRaises(DeliveryQuestion) as raised:
            self.client.submit_prompt(
                goal, worker=self.worker, sole_model=True, confirm_delivery=True, **options
            )
        pending = raised.exception
        trace = self.client.trace(pending.submission_id)
        self.assertEqual(trace["status"], "awaiting_delivery")
        self.assertEqual(trace["pending"], [pending.question])
        self.assertFalse(records(trace, "requested_files"))
        self.assertFalse(records(trace, "send"))
        self.assertEqual(trace["request"]["goal"], goal)
        self.assertIsNone(trace["run"])
        return pending.submission_id, pending.question["id"]

    def direct(self, ids, paths):
        self.post.side_effect = [draft(), receipt("hello world"), receipt('PASS "hello world"')]
        run = self.client.respond_delivery(*ids, paths).wait(5)
        trace = run.submission_trace()
        self.assertEqual(run.status, "completed", trace["run"]["error"])
        self.assertEqual(len(trace["segments"]), 2)
        first, assisted = trace["segments"]
        self.assertEqual(first["calls"], [])
        self.assertEqual(assisted["kind"], "delivery")
        self.assertEqual(len(assisted["calls"]), 3)
        self.assertEqual(len(records(trace, "selected")), 1)
        self.assertEqual(len(records(trace, "limits")), 1)
        self.assertEqual(trace["balance"]["discrepancies"], [])
        self.assertFalse(trace["pending"])
        for send in records(trace, "send"):
            text = str(send["payload"])
            self.assertIn("Caller delivery decision", text)
            self.assertIn(json.dumps(paths), text)
        return run

    def test_restart(self):
        (self.folder / "sample.txt").write_text("hello world")
        ids = self.ask("Use sample.txt to save a greeting in notes.md.", project=self.folder)
        first = self.client.trace(ids[0])
        (self.folder / "sample.txt").unlink()
        self.client.close()
        self.open()
        run = self.direct(ids, ["notes.md"])
        trace = run.submission_trace()
        self.assertEqual(trace["id"], ids[0])
        self.assertLessEqual(trace["run"]["deadline"], records(first, "limits")[0]["deadline"])
        self.assertIn("hello world", str(records(trace, "send")[0]["payload"]))
        self.assertEqual(run.artifacts()[0].name, "notes.md")
        with self.assertRaises(ValueError):
            self.client.respond_delivery(*ids, [])

    def test_answer_only_and_explicit_response(self):
        for paths, label in [([], "Text answer"), (["response.txt"], "Output file")]:
            ids = self.ask("Write response.txt with hello world.")
            run = self.direct(ids, paths)
            self.assertEqual(run.result_manifest()["items"][0]["description"], label)
            self.assertEqual(
                records(run.submission_trace(), "requested_files")[0]["filenames"], paths
            )

    def test_script_name(self):
        self.direct(self.ask("Save the words in function.js."), ["function.js"])

    def test_selection_and_group(self):
        names = ["Halls/Main Hall/first notice.txt", "New events/first notice.txt"]
        ids = self.ask("Write " + " and ".join(names) + ".")
        with self.assertRaises(ValueError):
            self.client.respond_delivery(ids[0], "bad", names)
        for bad in (None, True, "x", ["absent.txt"], [1], [names[0]] * 2, ["../first notice.txt"]):
            with self.assertRaises(ValueError):
                self.client.respond_delivery(*ids, bad)
        self.post.assert_not_called()
        values = dict(zip(names, ["Today at noon", "Tomorrow morning"]))
        self.post.side_effect = [
            draft(),
            receipt(tools=[tool(str(i), n, values[n]) for i, n in enumerate(names)]),
            receipt("Done"),
            receipt("PASS " + json.dumps(values)),
        ]
        run = self.client.respond_delivery(*ids, names).wait(5)
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        self.assertEqual([f.read_text() for f in run.artifacts()], list(values.values()))
        self.assertEqual(
            [m["path"] for m in run.result_manifest()["publication"]["manifest"]], names
        )

    def test_no_source_suffix(self):
        (self.folder / "Team notes.md").write_text("private")
        ids = self.ask("Read Team notes.md and advise me.", project=self.folder)
        for path in ("Team notes.md", "notes.md", "Read Team notes.md"):
            with self.assertRaises(ValueError):
                self.client.respond_delivery(*ids, [path])
        self.client.respond_delivery(*ids, deny="Stop")
        self.post.assert_not_called()
        self.assertEqual(self.client.trace(ids[0])["status"], "stopped")
        with self.assertRaises(ValueError):
            self.client.respond_delivery(*ids, [])

    def test_conflicting_response(self):
        (self.folder / "Response.txt").write_text("hello")
        ids = self.ask("Write response.txt.", project=self.folder)
        for paths in ([], ["response.txt"]):
            with self.assertRaises(ValueError):
                self.client.respond_delivery(*ids, paths)
        self.post.assert_not_called()

    def test_expiry(self):
        ids = self.ask()
        with patch("myrmia.submission.time.time", return_value=10**10):
            with self.assertRaisesRegex(ValueError, "expired"):
                self.client.respond_delivery(*ids, ["notes.md"])
            self.client.respond_delivery(*ids, deny="declined")
        self.post.assert_not_called()

    def test_changed_worker_or_snapshot(self):
        (self.folder / "input.txt").write_text("hello")
        ids = self.ask(project=self.folder)
        self.client._store.set_worker_enabled(self.worker, False)
        with self.assertRaises(ValueError):
            self.client.respond_delivery(*ids, ["notes.md"])
        self.client._store.set_worker_enabled(self.worker, True)
        (submission.load(self.client._store, ids[0]).root / "0").write_text("other")
        with self.assertRaisesRegex(ValueError, "archived input"):
            self.client.respond_delivery(*ids, ["notes.md"])
        self.post.assert_not_called()

    def test_race(self):
        ids = self.ask()
        self.post.side_effect = [draft()]

        def claim():
            try:
                return self.client.respond_delivery(*ids, ["notes.md"]).id
            except ValueError:
                return None

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: claim(), range(2)))
        self.assertEqual(sum(bool(x) for x in results), 1)
        self.assertEqual(self.post.call_count, 1)

    def test_cli(self):
        self.client.close()
        args = ["--state-dir", str(self.state)]
        with self.assertRaisesRegex(SystemExit, "Which new text files"):
            cli.main(
                args
                + [
                    "ask",
                    "Save notes.md.",
                    "--worker",
                    self.worker,
                    "--sole-model",
                    "--queue",
                    "--confirm-delivery",
                ]
            )
        self.open()
        sid = self.client.submissions()[0]["id"]
        q = self.client.trace(sid)["pending"][0]["id"]
        self.client.close()
        self.post.side_effect = [draft()]
        output = StringIO()
        with redirect_stdout(output):
            cli.main(args + ["respond", sid, q, '["notes.md"]', "--delivery"])
        self.open()
        self.assertEqual(self.client.trace(sid)["run_id"], output.getvalue().strip())

    def test_mutated_publication(self):
        run = self.direct(self.ask(), ["notes.md"])
        path = run.artifacts()[0]
        self.client.close()
        path.write_text("different")
        self.open()
        reopened = self.client.run(run.id)
        self.assertFalse(reopened.artifacts())
        self.assertIsNone(reopened.result_manifest()["publication"])

    def test_changed_before_pass(self):
        ids = self.ask()
        responses = iter([draft(), receipt("hello world"), receipt('PASS "hello world"')])

        def answer(*args, **kwargs):
            if self.post.call_count == 3:
                (candidate,) = self.state.glob("runs/*/versions/*/notes.md")
                candidate.write_text("different")
            return next(responses)

        self.post.side_effect = answer
        run = self.client.respond_delivery(*ids, ["notes.md"]).wait(5)
        self.assertFalse(run.artifacts())
        self.assertEqual(run.status, "failed")

    def test_invalid_intake(self):
        for options in (
            dict(sole_model=False),
            dict(plan=False),
            dict(deadline=None),
            dict(allow_cloud=True),
            dict(max_calls=None),
            dict(project=self.home / "missing"),
            dict(check="Use label."),
        ):
            with self.assertRaises(ValueError):
                self.client.submit_prompt(
                    "Write notes.md.",
                    worker=self.worker,
                    confirm_delivery=True,
                    **(dict(sole_model=True) | options),
                )
            trace = self.client.trace(self.client.submissions()[0]["id"])
            self.assertFalse(trace["pending"])
            self.assertFalse(records(trace, "requested_files"))
        self.post.assert_not_called()

    def test_worker_permission(self):
        for deny in (True, False):
            ids = self.ask()
            self.post.side_effect = [
                draft(),
                receipt(question()),
                receipt("hello world"),
                receipt('PASS "hello world"'),
            ]
            run = self.client.respond_delivery(*ids, ["notes.md"]).wait(5)
            (q,) = run.submission_trace()["pending"]
            run.respond(q["id"], "Reason", deny=deny, decision=None if deny else "approve").wait(5)
            self.assertEqual(
                run.status, "failed" if deny else "completed", run.snapshot()["run"]["error"]
            )
            self.assertEqual(
                [s["kind"] for s in run.submission_trace()["segments"]],
                ["initial", "delivery", "response"],
            )

    def test_recover_charged_verdict(self):
        import subprocess
        import sys

        code = """
import os,sys
from myrmia import Client, DeliveryQuestion
from tests.test_delivery_choice import receipt, draft
from unittest.mock import patch
from contextlib import nullcontext
client=Client(sys.argv[1],repair_limit=0)
wid=client.add_worker("mock",endpoint="http://127.0.0.1:18623/v1")
def interrupt(*args,**kwargs):
    os._exit(43)
client._controller._finish_check=interrupt
responses=[draft(),receipt("hello world"),receipt('PASS "hello world"')]
with patch.object(client._store,"transport_slot",return_value=nullcontext()),patch("myrmia.documents._get_json",return_value={}),patch("myrmia.workers.openai_compat._post_json",side_effect=responses):
    try:
        client.submit_prompt("Save notes.md.",worker=wid,sole_model=True,confirm_delivery=True,max_calls=3)
    except DeliveryQuestion as q:
        client.respond_delivery(q.submission_id,q.question["id"],["notes.md"]).wait(6)
"""
        for altered in (True, False):
            with TemporaryDirectory() as d:
                status = subprocess.run([sys.executable, "-c", code, d], timeout=15)
                self.assertEqual(status.returncode, 43)
                if altered:
                    (candidate,) = Path(d).glob("runs/*/versions/*/notes.md")
                    candidate.write_text("other")
                with Client(d, repair_limit=0) as client:
                    run = client.run(client.submissions()[0]["run_id"]).wait(5)
                    self.assertEqual(
                        run.status, "failed" if altered else "completed", run.snapshot()["run"]
                    )
                    self.assertEqual(bool(run.artifacts()), not altered)
                    self.assertEqual(len(records(run.submission_trace(), "send")), 3)
        self.post.assert_not_called()

    def test_interrupted_assignment(self):
        ids = self.ask()
        with patch("myrmia.prompt._complete", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.client.respond_delivery(*ids, ["notes.md"])
        self.client.close()
        self.open()
        trace = self.client.trace(ids[0])
        self.assertEqual(trace["status"], "stopped")
        self.assertFalse(trace["pending"])
        with self.assertRaises(ValueError):
            self.client.respond_delivery(*ids, ["notes.md"])
        self.post.assert_not_called()

    def test_inadequate_call_budget(self):
        ids = self.ask("Write a/file.md and b/file.md.", max_calls=2)
        with self.assertRaisesRegex(ValueError, "three|3|calls"):
            self.client.respond_delivery(*ids, ["a/file.md", "b/file.md"])
        trace = self.client.trace(ids[0])
        self.assertFalse(trace["run_id"])
        self.assertEqual(trace["status"], "stopped")
        self.post.assert_not_called()

    def test_edit_and_invalid_source(self):
        (self.folder / "input.txt").write_text("keep me")
        for goal in (
            "Edit input.txt in place.",
            "Save a unified diff to out.patch.",
            "Overwrite input.txt.",
            "Replace the contents of input.txt.",
            "Rename input.txt to output.txt.",
        ):
            with self.assertRaises(ValueError):
                self.client.submit_prompt(
                    goal,
                    project=self.folder,
                    worker=self.worker,
                    sole_model=True,
                    confirm_delivery=True,
                )
        self.assertEqual((self.folder / "input.txt").read_text(), "keep me")
        self.post.assert_not_called()

    def test_long_path_not_in_hints(self):
        name = "east/west/report on sales for the month of May.md"
        ids = self.ask(f"Write {name}.")
        self.post.side_effect = [
            draft(),
            receipt(tools=[tool("write", name, "Month of May")]),
            receipt("Done"),
            receipt("PASS " + json.dumps({name: "Month of May"})),
        ]
        run = self.client.respond_delivery(*ids, [name]).wait(5)
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        self.assertEqual(run.artifacts()[0].read_text(), "Month of May")

    def test_literal_names(self):
        from myrmia.delivery_choice import literal

        for goal in ("Use ./Team notes.md.", "Input:Team notes.md.", "Read a.csv,Team notes.md."):
            self.assertFalse(literal(goal, "notes.md", ["Team notes.md"]))
        self.assertTrue(literal("Save folder/foo.txt.", "folder/foo.txt", ["foo.txt"]))
        self.assertFalse(
            literal("Read Team notes.md backup.txt.", "notes.md", ["Team notes.md backup.txt"])
        )
        self.assertFalse(literal("Read—Team notes.md.", "notes.md", ["Team notes.md"]))
        self.assertFalse(
            literal(
                "Read Team notes.md backup.txt,other.txt.",
                "notes.md",
                ["Team notes.md backup.txt", "other.txt"],
            )
        )
        self.assertFalse(literal("Read secret.md.bak.", "secret.md", ["secret.md.bak"]))
        self.assertFalse(literal("Write sample.jſ.", "sample.jſ", []))
        for name in ("Annual review (final).md", "cafe\u0301.md", "A and B.md"):
            self.assertTrue(literal(f'Write "{name}".', name, ["B.md"]))

    def test_prerequisites(self):
        for goal in (
            "Write report.pdf and notes.md.",
            "Create final.xlsx.",
            "Create a report in PDF and write notes.md.",
            "Save hello world in final.pdf.",
            "Write an HTML page and notes.md.",
            "Edit notes.md.",
            "Use the attached file to write notes.md.",
            Path("foo.md"),
        ):
            with self.assertRaises(ValueError, msg=goal):
                self.ask(goal)
        for limits in (dict(deadline="9" * 400), dict(max_calls=10**20)):
            with self.assertRaises(ValueError):
                self.ask(**limits)
        ids = self.ask()
        with self.assertRaises(ValueError):
            self.client.respond_delivery(*ids, deny="invalid\x00reason")
        self.assertEqual(self.client.trace(ids[0])["status"], "awaiting_delivery")
        self.post.assert_not_called()

    def test_line_endings(self):
        for paths in ([], ["response.txt"], ["notes.md"]):
            ids = self.ask("Write " + (paths or ["notes.md"])[0] + ".")
            self.post.side_effect = [
                draft(),
                receipt("hello world\r\nsecond line"),
                receipt('PASS "hello world"'),
            ]
            run = self.client.respond_delivery(*ids, paths).wait(5)
            self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
            self.assertEqual(run.artifacts()[0].read_bytes(), b"hello world\r\nsecond line")

            messages = self.post.call_args.args[1]["messages"]
            self.assertIn("hello world\r\nsecond line", "".join(m["content"] for m in messages))

    def test_direct_text_only(self):
        ids = self.ask()
        self.post.side_effect = [
            draft(),
            receipt("hello world\x00second line"),
            receipt('PASS "hello world"'),
        ]
        run = self.client.respond_delivery(*ids, ["notes.md"]).wait(5)
        self.assertFalse(run.artifacts())
        self.assertEqual(run.status, "failed")
        self.assertEqual(self.post.call_count, 2)

    def test_assignment_mismatch(self):
        from myrmia import file_sets

        for names in (["notes.md"], ["a/notes.md"]):
            ids = self.ask(f"Write {names[0]}.")
            self.post.side_effect = [draft()]
            run = self.client.respond_delivery(*ids, names)
            item = submission.load(self.client._store, run.id)
            task = self.client._store.get_task(self.client._store.get_run(run.id)["root_task_id"])
            with self.assertRaisesRegex(ValueError, "Changed delivery"):
                file_sets.verify_assignment(
                    item, dict(task, reply_name="wrong.txt" if task["reply_name"] is None else None)
                )
            with self.assertRaisesRegex(ValueError, "Changed delivery"):
                file_sets.verify_assignment(item, task, dict(direct="wrong.txt"))
            item.event("file_set", version=1, filenames=["wrong.txt"])
            with self.assertRaisesRegex(ValueError, "Changed delivery"):
                file_sets.contract(self.client._store, task)

    def test_missing_source_or_range(self):
        (self.folder / "input.txt").write_text("a")
        for goal in (
            "Read input.txt at byte offset 12. Write note.md.",
            "Read the attached files input.txt & missing.txt. Save notes.md.",
            "Read the attached Meeting and Agenda.txt. Save notes.md.",
            "Write report.md using the attached minutes.txt.",
            'Use "missing.txt" to write notes.md.',
            "Write notes.md using missing.txt.",
            "Write notes.md from missing.txt.",
            "Write report.md using the attached Meeting minutes.txt.",
            'Use only "missing file.txt". Write note.md.',
            'Write report.md using the attached "Meeting minutes.txt".',
            "Read the attached “Meeting minutes.txt”.",
            "Use the attached file named missing.txt.",
            "Read `input.txt` and `missing file.md`.",
            'Read input.txt and "missing file.md".',
        ):
            with self.assertRaises(ValueError):
                self.ask(goal, project=self.folder)
        self.post.assert_not_called()

    def test_changed_route_at_dispatch_and_approval(self):
        for paths in (["notes.md"], ["nested/notes.md"]):
            for before in (True, False):
                ids = self.ask("Write " + paths[0] + ".")
                choices = [receipt("hello world"), receipt('PASS "hello world"')]
                if "/" in paths[0]:
                    choices = [
                        receipt(tools=[tool("id", paths[0], "hello world")]),
                        receipt("Done"),
                        receipt("PASS " + json.dumps({paths[0]: "hello world"})),
                    ]

                def change():
                    with self.client._store.atomic():
                        self.client._store._conn.execute(
                            "UPDATE tasks SET reply_name=? WHERE run_id=?", ("wrong.txt", run.id)
                        )

                messages = iter([draft(), *choices])

                def send(*args, **kwargs):
                    msg = next(messages)
                    if msg == choices[-1]:
                        change()
                    return msg

                self.post.side_effect = send
                run = self.client.respond_delivery(*ids, paths)
                if before:
                    change()
                run.wait(6)
                self.assertEqual(run.status, "failed")
                self.assertIsNone(run.result_manifest()["publication"])

    def test_ambiguous_smart_quote_limits(self):
        (self.folder / "Meeting minutes.txt").write_text("hello")
        (self.folder / "Other.txt").write_text("unrelated")
        for goal in (
            "Read only “Meeting minutes.txt”. Write note.md.",
            'Do not read the attached file named "Other.txt". Write note.md.',
            'Read the attached “missing file.txt". Write note.md.',
            'Read only the attached file named "Meeting minutes.txt". Write note.md.',
            'Read the attached file named "Meeting minutes.txt" at byte offset 124. Write note.md.',
            'Use only the uploaded file called "Meeting minutes.txt". Write note.md.',
            "Read “Meeting minutes.txt” at byte offset 124. Write note.md.",
        ):
            with self.assertRaises(ValueError):
                self.ask(goal, project=self.folder)
        self.post.assert_not_called()
        ids = self.ask('Read only "Meeting minutes.txt". Write note.md.', project=self.folder)
        self.direct(ids, ["note.md"])
        for call in self.post.call_args_list:
            self.assertNotIn("unrelated", json.dumps(call.args[1]))

    def test_reopen_inconsistent_assignment(self):
        run = self.direct(self.ask(), ["notes.md"])
        with self.client._store.atomic():
            self.client._store._conn.execute(
                "UPDATE tasks SET reply_name=? WHERE run_id=?", ("different.md", run.id)
            )
        self.client.close()
        self.open()
        run = self.client.run(run.id)
        self.assertFalse(run.artifacts())
        self.assertIsNone(run.result_manifest()["publication"])
        self.assertFalse(any(row["current"] for row in run.submission_trace()["results"]))

    def test_restriction_bound_to_source_ids(self):
        (self.folder / "other.txt").write_text("unrelated")
        for name in ("Final. Receipt.md", "Do not share.txt", "Meet and greet.md"):
            (self.folder / name).write_text("a")
        for goal in (
            'Read "Meet and greet.md" at byte offset 300. Write note.md.',
            'Use only "Final. Receipt.md". Write note.md.',
            'Use only "Do not share.txt". Write note.md.',
            'Do not read "Do not share.txt". Save note.md.',
            'Ignore "Final. Receipt.md". Save note.md.',
        ):
            with self.assertRaises(ValueError):
                self.ask(goal, project=self.folder)
        self.post.assert_not_called()

    def test_exclusions_must_cover_every_referenced_file(self):
        for name in ("private.txt", "public.txt", "other.txt"):
            (self.folder / name).write_text("contents-of-" + name)
        for goal in (
            'Do not read "private.txt" or "public.txt". Write note.md.',
            "Do not read (private.txt). Write note.md.",
            'Do not read "private.txt" / "public.txt". Write note.md.',
        ):
            with self.assertRaises(ValueError):
                self.ask(goal, project=self.folder)
        self.post.assert_not_called()
        ids = self.ask(
            "Do not read private.txt and public.txt. Write note.md.", project=self.folder
        )
        self.direct(ids, ["note.md"])
        for call in self.post.call_args_list:
            self.assertNotIn("contents-of-public.txt", str(call.args[1]))
            self.assertNotIn("contents-of-private.txt", str(call.args[1]))

    def test_unbound_read(self):
        (self.folder / "input.txt").write_text("hello world")
        (self.folder / "Meet and greet.md").write_text(("content " * 7000) + "required-tail")
        with self.assertRaisesRegex(ValueError, "bind every requested"):
            self.ask(
                'Read input.txt and "Meet and greet.md". Save notes.md.',
                project=self.folder,
                max_calls=2,
            )
        self.post.assert_not_called()

    def test_source_list_boundaries(self):
        for name in ("a.txt", "b.txt"):
            (self.folder / name).write_text("hello world")
        for goal in (
            'Read "a.txt" & "Meeting in December.txt". Save output.md.',
            'Use only "a.txt" & "missing.txt". Save output.md.',
            "Read a.txt only. Save output.md.",
            "Do not read: b.txt. Write report.md.",
            "Use only: b.txt. Write report.md.",
            "Read: missing.txt. Write report.md.",
            "Read a.txt,\nmissing.txt. Write report.md.",
            "Do not read a.txt,\nb.txt. Write report.md.",
            "Do not read a.txt\nand b.txt. Write report.md.",
            "Do not read a.txt\nb.txt. Write report.md.",
            'Only use "a.txt". Save output.md.',
            'Only read "a.txt". Save output.md.',
            "Use only a.txt & missing.txt to write report.md.",
        ):
            with self.assertRaises(ValueError):
                self.ask(goal, project=self.folder)
        for goal in (
            "Read a.txt and save report.md.",
            "Read a.txt and b.txt and write report.md.",
            "Read only a.txt and b.txt, then write report.md.",
            "From a.txt and b.txt, save report.md and details.md.",
        ):
            self.ask(goal, project=self.folder)
        self.post.assert_not_called()

    def test_meridiem_preserves_prompts_and_paths(self):
        files = {
            "dock/Early shift.md": "Arrive by 5:20 a.m.",
            "shop/Early shift.md": "Depart at 11 P.M.",
        }
        goal = "Write dock/Early shift.md and shop/Early shift.md. Arrive by 5:20 a.m. Depart at 11 P.M."
        ids = self.ask(goal)
        self.post.assert_not_called()
        self.post.side_effect = [
            draft(),
            receipt(tools=[tool(str(i), k, v) for i, (k, v) in enumerate(files.items())]),
            receipt("Done"),
            receipt("PASS " + json.dumps(files)),
        ]
        run = self.client.respond_delivery(*ids, list(files)).wait(5)
        self.assertEqual(run.status, "completed", run.snapshot()["run"]["error"])
        calls = records(run.submission_trace(), "send")
        self.assertEqual(len(calls), 4)
        for call in calls:
            prompt = str(call["payload"])
            self.assertIn(goal, prompt)
            self.assertIn(json.dumps(list(files)), prompt)
        self.client.close()
        self.open()
        run = self.client.run(run.id)
        pub = run.result_manifest()["publication"]
        self.assertEqual([m["path"] for m in pub["manifest"]], list(files))
        self.assertEqual(
            [run.file(p).read_bytes() for p in pub["files"]], [v.encode() for v in files.values()]
        )

    def test_clock_does_not_admit_unsupported_paths(self):
        for goal in (
            "Read the file called 9 a.m.",
            "Write the file named 7 a.m.",
            'Read the file named "9 a.m."',
            "Save the note as “9 a.m.”",
            "Read the file called Shift at 9 a.m.",
            "Save the note as by 9 a.m.",
            "Name it Shift at 9 a.m.",
            "Filename Shift at 9 a.m.",
            "Source: Shift at 9 a.m.",
            "Export the report as Shift at 9 a.m.",
            "Filename:\nShift at 9 a.m.",
            "Write summary.md. Read the file called\nShift at 9 a.m.",
            "Save the note as:\nShift at 9 a.m.",
            "Read:\nShift at 9 a.m.",
            "Write these files:\n- Shift at 9 a.m.\n- notes.md",
            "Save report.md. Read these sources:\n1. Shift at 9 a.m.",
            "Write these files:\n1. notes.md\n2. Shift at 9 a.m.",
            "Read the file named Shift No. 1 at 9 a.m.",
            "Write these files:\n1. notes.md.\n2. Shift at 9 a.m.",
            "Write these files:\nA. notes.md\nB. Shift at 9 a.m.",
            "Read the file called Dr. Smith at 9 a.m.",
            "Open Shift at 9 a.m. Write notes.md.",
            "Save notes.md. folder/12 at 9 a.m.",
            "Save notes.md. folder/Shift at 9 a.m.",
            "Save the note as Dr. Hill at 9 a.m.",
            "Read the file called St. Paul at 9 a.m.",
            "Rename draft.md to Shift at 9 a.m.",
            "Save notice.md. Overwrite Doors open at 9 a.m.",
            "Delete Doors open at 9 a.m.",
            "Load Doors open at 9 a.m. Save report.txt.",
            "Read the file called Doors open at 9 a.m.",
            "Save report.txt. Write these files:\n1. notes.md.\n2. Doors open at 9 a.m.",
            "Destination: Shift at 9 a.m.",
            "Read the file called 'lab/a.m.'",
            "Using Shift at 9 a.m. write hours.txt.",
            "Save hours.txt. Doors open at 9 \na.m.",
            "Save ‘at 9 a.m.’",
            "Save a.m.",
            "Read a.m. Write hours.txt.",
            "Meet at 9 a.m. Write table.xlsx.",
            "Read receipts/missing.md. Meet at 9 a.m. Save note.txt.",
            "Read the file called at 9 a.m.",
            "Save the note as 9 a.m.",
        ):
            with self.subTest(goal=goal), self.assertRaises(ValueError):
                self.ask(goal)
        for hour in ("13", "00", "8:62", "29", "901", "9:4", "file/at 9", "5.09", "7:09:05"):
            with self.subTest(hour=hour), self.assertRaises(ValueError):
                self.ask(f"Save hours.md. The shop opens at {hour} a.m.")
        (self.folder / "other.txt").write_text("unrelated")
        for prefix in ("Attached", "Uploaded", "Ignore", "Exclude", "Skip"):
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                self.ask(f"{prefix} Shift at 9 a.m. Save report.txt.", project=self.folder)
        ids = self.ask("Save hours.md.\nThe shop opens at 08:13 a.m.")
        with self.assertRaises(ValueError):
            self.client.respond_delivery(*ids, ["a.m"])
        self.post.assert_not_called()
