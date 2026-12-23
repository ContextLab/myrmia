"""A draft may confirm, but never originate, an output path."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from myrmia import Client, artifacts, cli, destination, planning, submission
from tests.test_decisions import records
from tests.test_models import reply
from tests.test_writer_questions import text


GOAL = "Make a short recap. Call the new file recap.md."
NAME = "recap.md"


def plan(name=NAME, **fields):
    base = dict(
        title="Create the recap",
        instructions=f"Write {name} with a short recap.",
        check=f"{name} contains the recap.",
        subtasks=[],
    )
    return json.dumps(base | fields)


def resolve(goal=GOAL, raw=None, inputs=()):
    raw = raw or plan()
    return destination.resolve(goal, inputs, planning.parse_draft(raw), raw)


class Direction(unittest.TestCase):
    def test_experimental_route_is_disabled(self):
        self.assertEqual(destination.VERSION, 0)

    def test_require_both_sources(self):
        self.assertEqual(resolve()["name"], NAME)
        self.assertEqual(resolve("Save your version under the name recap.md.")["name"], NAME)
        self.assertNotIn("name", resolve(GOAL + " Save your version under the name README."))
        self.assertEqual(resolve(raw="```json\n" + plan() + "\n```")["name"], NAME)
        self.assertEqual(resolve("The new file should be named recap.md.")["name"], NAME)
        for instruction in (
            "Here is a sample prompt. Call the new file recap.md.",
            "The new file should be named recap.md. Only show me a preview.",
            "The new file should be named recap.md. Make a backup copy.",
            "Rewrite this sentence in Spanish. Call the new file recap.md.",
            "The new file should be named recap.md. Only save upon my request.",
            "The new file should be named recap.md. Only show the result here.",
            "Give feedback on this instruction. Call the new file recap.md.",
            "For example, call the new file recap.md.",
            "My supervisor said “Call the new file recap.md.”",
            "My draft says to call the file recap.md.",
            "What would it mean to call the new file recap.md?",
            "Do not call the new file recap.md.",
            "Read the list in recap.md.",
            "Save the notes from the list in recap.md.",
            "Save the list in recap.md or summary.md.",
            GOAL + " Actually just reply here.",
            GOAL + " Save another one as notes/other.json.",
            GOAL + ' Also save a version called "Other version.docx".',
            "Ask for approval. " + GOAL,
            "Download the new file. " + GOAL,
            "Please edit the data in source.csv. " + GOAL,
        ):
            with self.subTest(instruction=instruction):
                self.assertNotIn("name", resolve(instruction))

    def test_conditions_examples_and_countermand(self):
        for goal in (
            "Here is the source text to summarize:\nCall the new file recap.md.",
            "Call the new file recap.md only once I say yes.",
            GOAL + " Wait for my go-ahead.",
            GOAL + " Ignore that.",
            GOAL + " Do  not save anything.",
            GOAL + " Only proceed after confirmation.",
            "Call the new file recap.md. No files please. Just respond here.",
            "Call the new file recap.md. Also deliver a copy named `README`.",
            'Call the new file "recap.md+v1".',
            'Call the new file "recap.md~".',
            'Call the new file "recap.md.',
        ):
            with self.subTest(goal=goal):
                self.assertNotIn("name", resolve(goal))

    def test_holds_and_source_roles(self):
        self.assertNotIn(
            "name", resolve(GOAL + " Also include a copy of brief.txt.", inputs=["brief.txt"])
        )
        for bad in (
            "Write recap.md, an existing source file.",
            "Write recap.md or a similar filename.",
            "They could write recap.md.",
            "Write recap.md as a source.",
            "Should we save recap.md?",
            "Only save recap.md if the user agrees.",
            "Don't make a file.",
            "Do not\nsave recap.md.",
            "Do not return a file.",
            "Do not proceed.",
            "Do not store a file.",
            "Write recap.md after approval.",
            "Explain how to save recap.md.",
            "Write a summary from the report in recap.md.",
            "Write the names listed in recap.md.",
        ):
            with self.subTest(bad=bad):
                self.assertNotIn(
                    "name", resolve(raw=plan(instructions=bad, check="Check the text."))
                )
                self.assertNotIn(
                    "name", resolve(raw=plan(instructions=bad, title="Write recap.md"))
                )

    def test_denials_and_source_roles_on_both_sides(self):
        for veto in (
            "You must not write anything to disk.",
            "No need for a file.",
            "Please check with me first.",
            "On second thought, skip the file.",
            "Reply inline only.",
            "You're not allowed to save recap.md.",
        ):
            with self.subTest(veto=veto):
                self.assertNotIn("name", resolve(veto + " " + GOAL))
                self.assertNotIn("name", resolve(GOAL + " " + veto))
                self.assertNotIn(
                    "name", resolve(raw=plan(title="Write recap.md", instructions=veto))
                )
        for source in ("figures shown", "names appearing", "addresses recorded"):
            self.assertNotIn(
                "name",
                resolve(
                    f"Use the attached list to save the {source} in recap.md.", inputs=["brief.txt"]
                ),
            )
        for source in (
            "Write a summary using the source file named recap.md.",
            "Write a summary of the file named recap.md.",
            "Write the summary according to recap.md.",
        ):
            self.assertNotIn("name", resolve(raw=plan(title="Write recap.md", instructions=source)))

    def test_permission_and_source_tails(self):
        for tail in (
            ", which I attached.",
            ", but first get my OK.",
            " for the attached file.",
            ", after I give the word.",
        ):
            with self.subTest(tail=tail):
                self.assertNotIn("name", resolve("Save the draft in recap.md" + tail))
                self.assertNotIn(
                    "name",
                    resolve(raw=plan(instructions="Write recap.md" + tail, title="Write recap.md")),
                )
        self.assertIn("name", resolve("Save the report in recap.md for my team."))

    def test_archive_reference_cannot_be_a_second_destination(self):
        inputs = ["brief.txt"]
        for phrase in (
            "Use brief.txt as the destination.",
            "Use brief.txt as the output.",
            "Use brief.txt for the final deliverable.",
            "Read brief.txt and update it.",
            "Read brief.txt and send it back unchanged.",
            "Read brief.txt. Save it back with those corrections.",
            "Use brief.txt as the source and write it back.",
            "Read brief.txt and save the report in it.",
            "Read brief.txt, the target file.",
        ):
            with self.subTest(phrase=phrase):
                self.assertNotIn("name", resolve(phrase + " " + GOAL, inputs=inputs))
                self.assertNotIn(
                    "name",
                    resolve(raw=plan(title="Write recap.md", instructions=phrase), inputs=inputs),
                )
        self.assertIn("name", resolve("Use brief.txt as the source. " + GOAL, inputs=inputs))

    def test_source_check_never_confirms_delivery(self):
        for title in ("Summarize the memo", "Write recap.md"):
            for check in (
                "recap.md exists as the input.",
                "recap.md contains the input records to summarize.",
                "recap.md is the source file.",
            ):
                self.assertNotIn(
                    "name",
                    resolve(raw=plan(title=title, instructions="Summarize the memo.", check=check)),
                )

    def test_extensionless_and_nested_extras_veto_both_sides(self):
        for extra in (
            "Save a copy as `notes/README`.",
            "Create `notes/README`.",
            "Create a copy as `README`.",
            "Answer here.",
            "Save a copy in `README`.",
            "Create a file named README.",
            "Create a copy in other.",
            "Create a file called bundle.7z.",
            "Save a copy as bundle.7z.",
            "Save README.",
            "Respond only here.",
            "No saving.",
        ):
            self.assertNotIn("name", resolve(GOAL + " " + extra))
            self.assertNotIn("name", resolve(raw=plan(title="Write recap.md", instructions=extra)))

    def test_address_as_competing_path(self):
        for name in ("`team@example.org.txt`", '"team@example.md"', "team@example.org.txt"):
            extra = f"Call the output {name}."
            self.assertNotIn("name", resolve("The new file should be named recap.md. " + extra))
            self.assertNotIn("name", resolve(raw=plan(title="Write recap.md", instructions=extra)))
        self.assertIn(
            "name",
            resolve("Save the list in recap.md. Contacts are Jo@example.org, Joe@example.org."),
        )

    def test_price_is_part_of_name(self):
        name = "prices $7.50 total.md"
        goal = f'Call the new file "{name}".'
        raw = plan(instructions=f'Write "{name}".', check="Compare prices.")
        self.assertEqual(resolve(goal, raw)["name"], name)
        for suffix in ("+v1", "~"):
            other = plan(instructions=f'Write "recap.md{suffix}".')
            self.assertNotIn("name", resolve(raw=other))

    def test_reject_conflicting_formats_and_other_roles(self):
        for instruction in (
            "No files.",
            "Reply in the chat only.",
            "Write the answer using data in recap.md.",
            "Generate a PDF.",
            "Return brief.txt with the totals changed.",
        ):
            with self.subTest(instruction=instruction):
                raw = plan(title="Write recap.md", instructions=instruction)
                self.assertNotIn("name", resolve(raw=raw, inputs=["brief.txt"]))

    def test_paths_and_input_collisions(self):
        for name in (
            "report/short.md",
            "child-header.txt",
            "response.txt",
            "Response.TXT",
            ".draft.txt",
            "../path.md",
            "list.exe",
        ):
            self.assertNotIn("name", resolve("Call the file " + name + ".", plan(name)))
        for item in (NAME, "Recap.md", "notes/recap.md"):
            self.assertNotIn("name", resolve(inputs=[item]))
        self.assertNotIn(
            "name",
            resolve(raw=plan(instructions="Create source.txt first."), inputs=["source.txt"]),
        )

    def test_all_fields_and_raw_json(self):
        for key in ("title", "check", "instructions"):
            for conflict in (
                "Do not save recap.md. Reply only in chat.",
                "Read recap.md.",
                "Save next.txt.",
                "Read the attached data in recap.md.",
            ):
                with self.subTest(key=key, conflict=conflict):
                    self.assertNotIn("name", resolve(raw=plan(**{key: conflict})))
        for raw in (
            plan("Recap.md"),
            plan("other.txt"),
            plan(extra="Use other.txt."),
            plan(minutes="Save other.txt."),
            plan(subtasks=[dict(goal="read", check="correct")]),
            '{"title":"Write other.txt",' + plan()[1:],
        ):
            self.assertNotIn("name", resolve(raw=raw))

    def test_preserve_literal_unicode_spans(self):
        name = "Café notes.md"
        goal = f'Compare two prices. Call the file "{name}".'
        raw = plan(
            title=f'Save the report as "{name}".',
            instructions="Compare the two prices.",
            check="Check the prices.",
        )
        result = resolve(goal, raw)
        self.assertEqual(goal[slice(*result["goal_span"])], name)
        self.assertEqual(json.loads(raw)["title"][slice(*result["draft"]["span"])], name)


class Queued(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name) / "state"
        self.project = Path(tmp.name) / "inputs"
        self.project.mkdir()
        (self.project / "brief.txt").write_text("Subject is planting trees.")
        for key in (
            "documents._get_json",
            "workers.openai_compat._get_json",
            "workers.openai_compat._post_json",
        ):
            p = patch("myrmia." + key, return_value={})
            self.post = p.start()
            self.addCleanup(p.stop)
        p = patch.object(destination, "VERSION", 1)
        p.start()
        self.addCleanup(p.stop)
        with Client(self.state) as c:
            self.worker = c.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")

    def turns(self, *args):
        self.post.side_effect = [dict(reply(a), model="mock") for a in args]

    def submit(self, c, goal=GOAL, **kwargs):
        return c.submit_prompt(goal, worker=self.worker, sole_model=True, **kwargs)

    def test_project_repair_and_reopening(self):
        self.turns(plan())
        with Client(self.state) as c:
            run = self.submit(c, project=self.project)
            t = c.trace(run.id)
            self.assertEqual(len(records(t, "send")), 1)
            before, after = records(t, "requirements")
            self.assertIsNone(before["filename"])
            self.assertEqual(after["filename"], NAME)
            self.assertFalse(after["reviewed_text_only"])
            (record,) = records(t, "destination_review")
            self.assertEqual(record["call"], records(t, "receive")[0]["call"])
        with patch.object(destination, "VERSION", 0), Client(self.state) as c:
            self.turns(
                "planting flowers",
                "FAIL change flowers to trees",
                "planting trees",
                'PASS "planting trees"',
            )
            r = c.run(run.id).wait(5)
            t = c.trace(r.id)
            self.assertEqual(r.status, "completed")
            self.assertEqual(t["balance"]["uncommitted"], 11)
            self.assertEqual(len(records(t, "send")), 5)
            for call in records(t, "send")[1:]:
                self.assertIn(NAME, text(call))
                self.assertIn("Subject is planting trees.", text(call))
                self.assertIn(GOAL, text(call))
            self.assertIn("OUTPUT:\n## recap.md\nplanting trees", text(records(t, "send")[-1]))
            (item,) = r.result_manifest()["items"]
            self.assertEqual((item["target"], item["status"]), (NAME, "published"))
            self.assertEqual(len(item["candidate_versions"]), 2)
            self.assertEqual(r.file(item["path"]).read_bytes(), b"planting trees")
        with Client(self.state) as c:
            self.assertEqual(c.trace(run.id), t)

    def test_cli(self):
        def command(*args):
            with redirect_stdout(StringIO()) as out:
                cli.main(["--state-dir", str(self.state), *args])
            return out.getvalue().strip()

        self.turns(plan(), "Trees.", 'PASS "Trees."')
        key = command("ask", GOAL, "--queue", "--worker", self.worker, "--sole-model")
        self.assertEqual(command("wait", key), "completed")
        with Client(self.state) as c:
            (item,) = c.run(key).result_manifest()["items"]
            self.assertEqual(item["target"], NAME)

    def test_question_remains_pending_until_approved(self):
        from tests.test_decisions import question

        self.turns(plan(), question(text="May I include a planting date?"))
        with Client(self.state) as c:
            run = self.submit(c).wait(5)
            t = c.trace(run.id)
            (q,) = t["pending"]
            self.assertEqual(q["decision_kind"], "permission")
            self.assertEqual(t["balance"]["dispatched"], 2)
            self.assertFalse(t["result_manifest"]["publication"])
        with Client(self.state) as c:
            self.assertEqual(c.trace(run.id)["pending"], [q])
            self.turns("Spring.", 'PASS "Spring."')
            r = c.run(run.id)
            r.respond(q["id"], "Approved", decision="approve").wait(5)
            self.assertEqual(r.status, "completed")
            self.assertEqual(r.result_manifest()["items"][0]["target"], NAME)

    def test_other_name_never_reaches_verification(self):
        save = artifacts.save_version

        def other(root, task, attempt, content, *, allow_fallback=True):
            (path,) = save(root, task, attempt, content, allow_fallback=allow_fallback)
            wrong = Path(path).with_name("other.md")
            (Path(root) / path).rename(Path(root) / wrong)
            return [str(wrong)]

        self.turns(plan(), "Trees.")
        with Client(self.state) as c, patch.object(artifacts, "save_version", other):
            r = self.submit(c).wait(5)
            t = c.trace(r.id)
            self.assertFalse(t["result_manifest"]["publication"])
            self.assertEqual(t["balance"]["dispatched"], 2)
            self.assertIn("recap.md was not produced", t["tasks"][0]["error"])

    def test_rollback_before_link(self):
        self.turns(plan())
        with (
            Client(self.state) as c,
            patch("myrmia.board.submit", side_effect=ValueError("interruption")),
        ):
            with self.assertRaisesRegex(ValueError, "interruption") as error:
                self.submit(c)
        with Client(self.state) as c:
            t = c.trace(error.exception.submission_id)
            self.assertEqual(t["status"], "stopped")
            self.assertIsNone(t["run_id"])
            self.assertEqual(len(records(t, "requirements")), 1)
            for key in ("assignment", "requested_files", "destination_review"):
                self.assertFalse(records(t, key))

    def test_recovery_while_planning_never_revives_a_stop(self):
        review = destination.review

        def stop(session, worker):
            result = review(session, worker)
            submission.recover(session.store)
            return result

        for message in (plan(), plan("other.md"), "{}"):
            self.turns(message)
            with (
                self.subTest(message=message),
                Client(self.state) as c,
                patch.object(destination, "review", stop),
            ):
                with self.assertRaisesRegex(ValueError, "no longer awaiting") as error:
                    self.submit(c)
                t = c.trace(error.exception.submission_id)
                self.assertIsNone(t["run_id"])
                self.assertEqual(t["status"], "stopped")
                self.assertFalse(records(t, "destination_review"))
                self.assertFalse(c.runs())

    def test_stale_exception_cleanup_cannot_erase_another_link(self):
        with Client(self.state) as c:
            with self.assertRaisesRegex(ValueError, "late"):
                with submission.intake(c._store, "ask", "Example") as session:
                    with c._store.atomic():
                        c._store._conn.execute(
                            "UPDATE submissions SET status='linked',run_id='other' WHERE id=?",
                            (session.id,),
                        )
                    raise ValueError("late")
            row = submission.load(c._store, session.id).row
            self.assertEqual((row["status"], row["run_id"]), ("linked", "other"))

    def test_missing_identity_is_not_confirmation(self):
        for model in ("different", None):
            with self.subTest(model=model), TemporaryDirectory() as tmp, Client(tmp) as c:
                w = c.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
                self.post.side_effect = [dict(reply(plan()), model=model)]
                r = c.submit_prompt(GOAL, worker=w)
                t = c.trace(r.id)
                self.assertEqual(len(records(t, "send")), 1)
                self.assertEqual(t["result_manifest"]["items"][0]["target"], "response.txt")

    def test_commit_and_rollback_evidence_recorded_once(self):
        with Client(self.state) as c:
            with self.assertRaisesRegex(ValueError, "late"):
                with submission.intake(c._store, "ask", "Request") as session:
                    with c._store.atomic():
                        session.event("window", window=2048)
                    with c._store.atomic():
                        session.event("window", window=4096)
                        raise ValueError("late")
            t = c.trace(session.id)
            self.assertEqual(records(t, "window"), [dict(window=2048), dict(window=4096)])
            self.assertFalse(session.deferred)

    def test_no_proposal_cannot_revive_a_stop(self):
        self.turns(plan())

        def stop(session, worker):
            submission.recover(session.store)

        with Client(self.state) as c, patch.object(destination, "review", stop):
            with self.assertRaisesRegex(ValueError, "no longer awaiting"):
                self.submit(c, "Give me a recap.")
            self.assertFalse(records(c.trace(c.submissions()[0]["id"]), "assignment"))
            self.assertFalse(c.runs())

    def test_oversized_preview_preserves_tools_and_budget(self):
        (self.project / "brief.txt").write_text("Plant trees.\n" + "Other notes. " * 6000)
        results = []
        for version in (0, 1):
            with Client(self.state) as c, patch.object(destination, "VERSION", version):
                self.turns(plan(), 'MYRMIA {"read":0,"offset":0}', "Trees.", 'PASS "Trees."')
                r = self.submit(c, project=self.project).wait(5)
                t = c.trace(r.id)
                self.assertEqual(t["balance"]["uncommitted"], 12)
                self.assertTrue(records(t, "source_read"))
                self.assertTrue(t["result_manifest"]["publication"])
                payloads = [s["payload"] for s in records(t, "send")]
                self.assertIn("Plant trees.", str(payloads[2]))
                self.assertIn('{"notes":0}', str(payloads[1]))
                results.append(payloads)
        self.assertEqual(results[0][0], results[1][0])
        # Named delivery uses different writer and checker text. Both routes
        # must reserve the same framing bytes and account for the real messages.
        from myrmia.workers.openai_compat import _request_bytes

        for payloads in results:
            for p in payloads:
                room = 4096 - _request_bytes(p["messages"], p) - 144
                self.assertGreaterEqual(p["max_tokens"], 128)
                self.assertLessEqual(p["max_tokens"], room)
            self.assertEqual(payloads[-1]["max_tokens"], min(1024, room))

    def test_unsupported_confirmations_preserve_entire_request(self):
        for fields in (
            dict(),
            dict(plan=False),
            dict(shared_pool=True),
            dict(format="text"),
            dict(check="Check the text"),
        ):
            with self.subTest(fields=fields):
                payloads = []
                for version in (0, 1):
                    with (
                        TemporaryDirectory() as home,
                        Client(home) as c,
                        patch.object(destination, "VERSION", version),
                    ):
                        self.worker = c.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
                        prefix = (
                            [plan(NAME if fields else "other.md")]
                            if fields.get("plan", True)
                            else []
                        )
                        self.turns(*prefix, "Trees.", 'PASS "Trees."')
                        r = self.submit(c, **fields).wait(5)
                        t = c.trace(r.id)
                        self.assertEqual(r.status, "completed", t["run"]["error"])
                        self.assertEqual(t["result_manifest"]["items"][0]["target"], "response.txt")
                        payloads.append([s["payload"] for s in records(t, "send")])
                self.assertEqual(*payloads)
