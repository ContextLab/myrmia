"""Only scripted transports. No archived reply is edited or resubmitted."""

from concurrent.futures import ThreadPoolExecutor
from itertools import product
from threading import Event
from unittest import TestCase

from myrmia import Client, Job, decisions
from tests import test_decisions as fixtures
from tests.test_file_sets import tool
from tests.test_handoff import ASK, CASES, CONSENT, NOTE, capture, ordinary, response, study
from tests.test_line_review import isolated
from tests.test_models import reply

MIXED = "Hello\n" + ASK
EXAMPLES = "Explain the MYRMIA protocol in help.md, with examples."
BETWEEN = "Help\n~~~ text\nfirst\n~~~\n" + NOTE + "\n~~~ text\nsecond\n~~~"


class Boundary(TestCase):
    def test_fence_positions(self):
        variants = product(
            ("`", "~"),
            (3, 4, 5),
            ("", " ", "   "),
            ("", " text", "text", " text with spaces"),
            (0, 1, 4),
            ("\n", "\r\n", "\r"),
        )
        for char, size, indent, info, extra, newline in variants:
            opening = indent + char * size + info
            end = indent + char * (size + extra) + " \t"
            block = newline.join([opening, "example", end])
            quoted = newline.join([opening, NOTE, end])
            self.assertFalse(decisions.mixed_reply(quoted, True), repr(quoted))
            for text in (newline.join([block, NOTE, block]), quoted + newline + NOTE):
                self.assertTrue(decisions.mixed_reply(text, True), repr(text))

    def test_examples(self):
        for text in (
            "Review MYRMIA now.",
            "const MYRMIA = {color: 'blue'};",
            '{"note":"example"}',
            "MYRMIA [1,2]",
            "MYRMIA_tool {}",
        ):
            self.assertFalse(decisions.mixed_reply(text))
        for text in (
            MIXED,
            "bad table\nMYRMIA {}",
            BETWEEN,
            BETWEEN.replace("~~~ text", "~~~ text with attributes"),
            BETWEEN.replace("~~~", "```"),
            "Hello. " + NOTE,
            'Hello. **MYRMIA**: {"read":0}',
            'Hello. MYRMIA\n```json\n{"notes":0}\n```',
            'Hello. MYRMIA {"list":0}',
            'Hello. MYRMIA {"outline":0}',
            'Hello. MYRMIA {"other":"command"}',
            "Example `" + ASK + "` and " + NOTE,
            "Example ``" + NOTE + "``",
            "Example `x`" + NOTE + "`end`",
            "Example\n```python\nprint('hello')\n````\n" + NOTE + "\n```",
            'Example `MYRMIA {"question":"When?","bogus":0}`',
            'Example `MYRMIA {"other":"operation"}`',
            'Example\n~~~\nMYRMIA {"other":0}\n~~~',
            "Example\n```\n" + NOTE + "\n~~~",
            "Example\n```\n" + NOTE + "\n```\n" + ASK,
        ):
            with self.subTest(text=text):
                self.assertTrue(decisions.mixed_reply(text, True))
        for text in (
            "Example `" + NOTE + "` or `" + ASK + "`",
            "Help\n```text\n" + ASK + "\n```",
            "~~~\r\n" + NOTE + "\r\n~~~",
            "~~~ text\n" + NOTE + "\n~~~",
        ):
            self.assertTrue(decisions.mixed_reply(text))
            self.assertFalse(decisions.mixed_reply(text, True))

    def test_public_examples_and_typed_decisions(self):
        s = fixtures.Decisions()
        with isolated(s):
            for text in ("Example `" + ASK + "`", "Example\n```\n" + NOTE + "\n```"):
                s.post.side_effect = [reply(text), reply('PASS "Example"')]
                run = s.client.submit_prompt(EXAMPLES, worker=s.worker, plan=False).wait(5)
                self.assertEqual(run.status, "completed", run.snapshot()["run"])
                self.assertEqual(run.artifacts()[0].read_text(), text)
                t = run.submission_trace()
                self.assertFalse(t["pending"] or fixtures.records(t, "note"))
            for goal, text in (
                ("Write help.md.", "Example `" + ASK + "`"),
                (EXAMPLES, "`" + CONSENT + "`\n" + NOTE),
                (EXAMPLES, MIXED),
                (EXAMPLES, BETWEEN),
                (EXAMPLES, "Example `x`" + NOTE + "`end`"),
                (EXAMPLES, "Example\n```python\nprint('hello')\n````\n" + NOTE + "\n```"),
                (EXAMPLES, "`" + ASK + "` " + NOTE),
            ):
                s.post.side_effect = [reply(text)]
                run = s.client.submit_prompt(goal, worker=s.worker, plan=False).wait(5)
                t = run.submission_trace()
                self.assertEqual(run.status, "failed")
                self.assertFalse(t["pending"] or t["results"] or fixtures.records(t, "workspace"))
                self.assertEqual(len(fixtures.records(t, "send")), 1)
            s.post.side_effect = [reply(ASK)]
            run = s.client.submit_prompt(EXAMPLES, worker=s.worker, plan=False).wait(5)
            self.assertEqual(run.submission_trace()["pending"][0]["decision_kind"], "clarification")

    def test_fallback_and_real_writes(self):
        s = fixtures.Decisions()
        with isolated(s):
            history = {}
            for name in (None, ".scratch", "child-scratch.txt", "sample.txt"):
                keep = name == "sample.txt"
                steps = [reply(tools=[tool("write", name, "Hi")])] if name else []
                s.post.side_effect = steps + [reply(MIXED)] + ([reply('PASS "Hi"')] if keep else [])
                job = Job("Write a greeting.", s.worker, "Nonempty", max_calls=4)
                run = s.client.submit(job).wait(6)
                t = run.submission_trace()
                history[run.id] = t
                self.assertTrue(fixtures.records(t, "send")[0]["payload"]["tools"])
                self.assertEqual(run.status, "completed" if keep else "failed")
                self.assertEqual([x.read_text() for x in run.artifacts()], ["Hi"] if keep else [])
                self.assertEqual(bool(t["results"]), keep)
                self.assertFalse(
                    t["pending"] or t["balance"]["held"] or t["balance"]["discrepancies"]
                )
                self.assertEqual(len(fixtures.records(t, "send")), len(steps) + 1 + keep)
                [event] = fixtures.records(t, "reply_command")
                self.assertEqual(event["files_only"], bool(name))
                self.assertEqual(event["call"], fixtures.records(t, "receive")[len(steps)]["call"])
                if not keep:
                    self.assertIn(decisions.MIXED_REPLY, t["run"]["error"])
            s.client.close()
            with Client(s.home) as reopened:
                for rid, t in history.items():
                    self.assertEqual(reopened.run(rid).submission_trace(), t)

    def test_only_original_goal_can_enable_examples(self):
        s = fixtures.Decisions()
        with isolated(s):
            text = "Example `" + NOTE + "`"
            s.post.side_effect = [reply('MYRMIA {"note":"MYRMIA"}'), reply(text)]
            run = s.client.submit_prompt(
                "Explain the attached instructions.",
                files={"input.txt": EXAMPLES},
                worker=s.worker,
                plan=False,
            ).wait(5)
            trace = run.submission_trace()
            self.assertFalse(trace["results"] or trace["pending"])
            self.assertEqual([n["note"] for n in fixtures.records(trace, "note")], ["MYRMIA"])
            self.assertEqual(len(fixtures.records(trace, "reply_command")), 1)
            self.assertEqual(len(fixtures.records(trace, "send")), 2)

    def test_child_stop(self):
        s = fixtures.Decisions()
        with isolated(s):
            s.post.side_effect = [reply(MIXED), reply(MIXED)]
            run = s.job(s.client).wait(5)
            trace = run.submission_trace()
            stopped = fixtures.records(trace, "reply_command")
            self.assertTrue(stopped)
            for stop in stopped:
                self.assertNotEqual(stop["role"]["task"], trace["run"]["root_task_id"])
            self.assertFalse(trace["pending"] or trace["results"] or trace["balance"]["held"])

    def test_repair_preserves_first_draft(self):
        data = capture(
            CASES["h1"], "A", ordinary("First"), response("FAIL Include the time."), ordinary(MIXED)
        )
        t = data["trace"]
        self.assertEqual(list(data["drafts"].values()), ["First"])
        self.assertFalse(data["files"] or t["pending"] or t["balance"]["held"])
        [stop] = study.rows(t, "reply_command")
        self.assertEqual(stop["role"]["kind"], "repair")

    def test_halt_during_reply(self):
        s = fixtures.Decisions()
        arrived, release = Event(), Event()

        def turn(*args, **kwargs):
            arrived.set()
            release.wait(5)
            return reply(MIXED)

        with isolated(s):
            s.post.side_effect = turn
            run = s.client.submit_prompt("Write result.txt.", worker=s.worker, plan=False)
            with ThreadPoolExecutor(max_workers=1) as executor:
                done = executor.submit(run.wait, 8)
                try:
                    self.assertTrue(arrived.wait(5))
                    run.halt()
                finally:
                    release.set()
                done.result()
            s.client.close()
            with Client(s.home) as reopened:
                t = reopened.run(run.id).submission_trace()
                self.assertFalse(t["results"] or t["pending"] or t["balance"]["held"])
                self.assertEqual(t["balance"]["dispatched"], 1)
                self.assertFalse(t["balance"]["discrepancies"])

    def test_interrupted_native_ack(self):
        """Reopen on either side of the receipt commit with an excluded write."""
        import os
        import subprocess
        import sys
        from pathlib import Path
        from tempfile import TemporaryDirectory

        script = """
import os,sys
from pathlib import Path
from unittest.mock import patch
from tests.test_reply_boundary import Client, Job, tool, reply, MIXED
state=Path(sys.argv[1])
with Client(state) as client:
    worker=client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
    original=client._store.store_receipt
    def interrupted(*args,**kwargs):
        if sys.argv[2]=="after":
            original(*args,**kwargs)
        os._exit(47)
    client._store.store_receipt=interrupted
    turns=[reply(tools=[tool("write",".scratch","Hi")]),reply(MIXED)]
    with patch("myrmia.documents._get_json",return_value={}),patch("myrmia.workers.openai_compat._post_json",side_effect=turns):
        run=client.submit(Job("Write a greeting.",worker,"Nonempty",max_calls=4))
        (state/"rid").write_text(run.id)
        run.wait(6)
"""
        for moment in ("before", "after"):
            with self.subTest(moment=moment), TemporaryDirectory() as tmp:
                state = Path(tmp) / "state"
                proc = subprocess.run(
                    [sys.executable, "-c", script, str(state), moment],
                    env=dict(os.environ, HOME=tmp, MYRMIA_STATE=str(state), MYRMIA_OPENJEV="off"),
                    check=False,
                    timeout=20,
                )
                self.assertEqual(proc.returncode, 47)
                rid = (state / "rid").read_text()
                with Client(state) as c:
                    run = c.run(rid).wait(5)
                    trace = run.submission_trace()
                    self.assertFalse(trace["pending"] or trace["results"] or run.artifacts())
                    self.assertFalse(trace["balance"]["held"] or trace["balance"]["discrepancies"])
                    self.assertEqual(len(fixtures.records(trace, "send")), 2)
                    [stop] = fixtures.records(trace, "reply_command")
                    self.assertTrue(stop["files_only"])
                    if moment == "after":
                        self.assertIn(decisions.MIXED_REPLY, trace["run"]["error"])
