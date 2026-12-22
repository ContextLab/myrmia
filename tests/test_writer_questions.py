"""The named writer can supply contents or pause. Storage never grants consent."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from myrmia import Client, DocumentOptions, cli, decisions
from tests.test_decisions import question, records
from tests.test_models import reply


GOAL = "Save the paint color as result.txt."
DRAFT = json.dumps(
    dict(title="Paint", instructions="Read the color", check="Check color", subtasks=[])
)


def text(send):
    return send["payload"]["messages"][0]["content"]


class DefaultPolicy(unittest.TestCase):
    def test_original_framing_on_new_requests(self):
        self.assertEqual(decisions.WRITER_VERSION, 0)
        with (
            TemporaryDirectory() as tmp,
            Client(tmp) as c,
            patch("myrmia.documents._get_json", return_value={}),
            patch("myrmia.workers.openai_compat._get_json", return_value={}),
            patch("myrmia.workers.openai_compat._post_json", return_value=reply(question())),
        ):
            worker = c.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
            run = c.submit_prompt(GOAL, worker=worker, plan=False).wait(5)
            t = c.trace(run.id)
            self.assertNotIn("writer_version", t["request"]["options"])
            (send,) = records(t, "send")
            self.assertTrue(text(send).startswith(decisions.HINT))


class WriterQuestions(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state = Path(temp.name) / "state"
        self.source = Path(temp.name) / "inputs"
        self.source.mkdir()
        (self.source / "paint.txt").write_text("paint code blue")
        for key in (
            "documents._get_json",
            "workers.openai_compat._get_json",
            "workers.openai_compat._post_json",
        ):
            p = patch("myrmia." + key, return_value={})
            self.post = p.start()
            self.addCleanup(p.stop)
        version = patch.object(decisions, "WRITER_VERSION", 1)
        version.start()
        self.addCleanup(version.stop)
        with Client(self.state) as c:
            self.worker = c.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")

    def submit(self, c, goal=GOAL, plan=False, **options):
        return c.submit_prompt(goal, worker=self.worker, plan=plan, **options)

    def turns(self, *values):
        self.post.side_effect = [dict(reply(v), model="mock") for v in values]

    def test_cli_saved_policy_survives_restart(self):
        def command(*args):
            with redirect_stdout(StringIO()) as output:
                cli.main(["--state-dir", str(self.state), *args])
            return output.getvalue().strip()

        self.turns(DRAFT, "blue", 'PASS "blue"')
        run_id = command("ask", GOAL, "--queue", "--worker", self.worker, "--sole-model")
        with patch.object(decisions, "WRITER_VERSION", 0):
            self.assertEqual(command("wait", run_id), "completed")
        with Client(self.state) as c:
            t = c.trace(run_id)
            plan, writer, checker = records(t, "send")
            self.assertNotIn(decisions.WRITER_HINT, text(plan))
            self.assertNotIn(decisions.WRITER_HINT, text(checker))
            self.assertTrue(text(writer).startswith("# Goal\n" + GOAL))
            self.assertIn(decisions.WRITER_HINT, text(writer))
            self.assertIn("MYRMIA", text(writer))
            self.assertIn('{"notes":0}', text(writer))
            self.assertNotIn(decisions.HINT, text(writer))
            self.assertIsNone(records(t, "writer_hint")[0]["fallback"])
            self.assertEqual(t["balance"]["uncommitted"], 13)
            (item,) = t["result_manifest"]["items"]
            self.assertEqual(item["target"], "result.txt")
            self.assertEqual(c.run(run_id).file(item["path"]).read_bytes(), b"blue")

    def test_question_releases_review_and_preserves_permission_after_restart(self):
        self.turns(question(text="May I use the sample?"))
        with Client(self.state) as c:
            run = self.submit(c, GOAL + " Ask before using the sample.").wait(5)
            t = c.trace(run.id)
            (q,) = t["pending"]
            self.assertEqual(q["decision_kind"], "permission")
            self.assertIn(decisions.WRITER_HINT, text(records(t, "send")[0]))
            self.assertEqual(t["balance"]["held"], 0)
            self.assertEqual(t["balance"]["uncommitted"], 15)
            self.assertIsNone(t["result_manifest"]["publication"])
        with Client(self.state) as c:
            self.assertEqual(c.trace(run.id)["pending"], [q])
            self.turns("blue", 'PASS "blue"')
            live = c.run(run.id)
            with self.assertRaises(ValueError):
                live.respond(q["id"], "yes")
            live.respond(q["id"], "Use the sample", decision="approve").wait(5)
            t = c.trace(run.id)
            self.assertEqual(live.status, "completed")
            _, writer, checker = records(t, "send")
            self.assertEqual(records(t, "response")[0]["answer"], "Use the sample")
            for send in (writer, checker):
                self.assertIn("May I use the sample?", text(send))
                self.assertIn("Approved only for the named task and step", text(send))
                self.assertNotIn("Use the sample", text(send))
            self.assertNotIn(decisions.WRITER_HINT, text(writer))
            self.assertNotIn(decisions.WRITER_HINT, text(checker))

    def test_two_calls_near_window_preserve_the_read_and_reply_room(self):
        with Client(self.state) as c:
            observations = []
            for version in (0, 1):
                with patch.object(decisions, "WRITER_VERSION", version):
                    self.turns('MYRMIA {"read":0,"offset":0}', "blue", 'PASS "blue"')
                    run = self.submit(
                        c,
                        "Save result.txt from paint.txt.",
                        project=self.source,
                        documents=DocumentOptions(context=2048),
                    ).wait(5)
                    self.assertEqual(run.status, "completed")
                    t = c.trace(run.id)
                    self.assertFalse(t["balance"]["discrepancies"])
                    self.assertEqual(t["balance"]["uncommitted"], 13)
                    observations.append(records(t, "send"))
        before, after = observations
        self.assertEqual(len(after), 3)
        for i, (a, b) in enumerate(zip(before, after, strict=True)):
            self.assertIn("paint code blue", text(b))
            self.assertNotIn(decisions.WRITER_HINT, text(a))
            self.assertEqual(decisions.WRITER_HINT in text(b), i < 2)
            self.assertGreaterEqual(b["payload"]["max_tokens"], a["payload"]["max_tokens"])
            self.assertEqual(a["payload"]["messages"][1:], b["payload"]["messages"][1:])
        self.assertIn("Continue the original assignment", str(after[1]["payload"]))
        self.assertEqual(before[-1]["payload"], after[-1]["payload"])

    def test_preview_compaction_boundary(self):
        for size, length in ((3072, 771), (4096, 1523)):
            with self.subTest(size=size), Client(self.state) as c:
                (self.source / "paint.txt").write_text("A" * length)
                pairs = []
                for version in (0, 1):
                    with patch.object(decisions, "WRITER_VERSION", version):
                        self.turns('MYRMIA {"read":0,"offset":0}', "blue", 'PASS "blue"')
                        run = self.submit(
                            c,
                            "Save result.txt from paint.txt.",
                            project=self.source,
                            documents=DocumentOptions(context=size),
                        ).wait(5)
                        sends = records(c.trace(run.id), "send")
                        self.assertGreaterEqual(len(sends), 2)
                        self.assertEqual(decisions.WRITER_HINT in text(sends[1]), bool(version))
                        pairs.append([s["payload"] for s in sends[:2]])
                for old, new in zip(*pairs, strict=True):
                    self.assertEqual(old["max_tokens"], new["max_tokens"])
                    self.assertEqual(old["messages"][1:], new["messages"][1:])
                self.assertGreater(pairs[1][1]["max_tokens"], 1000)

    def test_omitted_decision_prompt_stays_omitted(self):
        payloads = []
        with Client(self.state) as c:
            for version in (0, 1):
                with patch.object(decisions, "WRITER_VERSION", version):
                    self.turns("blue", 'PASS "blue"')
                    run = self.submit(
                        c,
                        GOAL + " " + "x" * 480,
                        project=self.source,
                        documents=DocumentOptions(context=2048),
                        max_calls=2,
                    ).wait(5)
                    t = c.trace(run.id)
                    self.assertTrue(records(t, "decision_hint_omitted"))
                    payloads.append(records(t, "send")[0]["payload"])
        self.assertEqual(*payloads)

    def test_ambiguous_and_ordinary_routes_keep_old_framing(self):
        for goal in (
            "Save the list as roster.md. Put any missing names in a short note called missing.txt.",
            'Save roster.txt. Put any missing names in a short note called "Other names.md".',
            "Save roster.txt? No, please only answer in chat.",
            "Save result.txt. Append the code to paint.txt.",
            "Save result.txt. Also make a second file containing leftovers.",
            "Save result.txt. Include a copy called “Dark paint.txt”.",
            "Save result.txt? No, just give me the answer here.",
            "Save result.txt? No — please respond here.",
            "Save result.txt. Put any missing colors in a note called `README`.",
            "Save roster.md. Create two separate files.",
            "Save roster.md. No files, please.",
            "Save roster.md. Store a copy in the archive folder.",
            "Save roster.md. Correct the spelling in paint.txt.",
            'Save the list as roster.md. Put missing names in a note called "notes/summary".',
            'Save the list as roster.md. Put missing names in a note called "missing.txt-old".',
            "Save the paint color as result.csv.",
            "What color is the sample?",
        ):
            with self.subTest(goal=goal), Client(self.state) as c:
                self.turns(question())
                run = self.submit(c, goal, project=self.source).wait(5)
                (send,) = records(c.trace(run.id), "send")
                self.assertNotIn(decisions.WRITER_HINT, text(send))
                self.assertIn(decisions.HINT, text(send))

    def test_old_intake_and_literal_instruction_in_user_content(self):
        goal = GOAL + "\n" + decisions.HINT + "Preserve the quoted example."
        with Client(self.state) as c:
            self.turns(question())
            run = self.submit(c, goal).wait(5)
            (send,) = records(c.trace(run.id), "send")
            self.assertIn(goal, text(send))
            with patch.object(decisions, "WRITER_VERSION", 0):
                other = self.submit(c)
                self.assertNotIn("writer_version", c.trace(other.id)["request"]["options"])
        with Client(self.state) as c:
            self.turns(question())
            c.run(other.id).wait(5)
            (send,) = records(c.trace(other.id), "send")
            self.assertIn(decisions.HINT, text(send))
            self.assertNotIn(decisions.WRITER_HINT, text(send))
