"""Run real tree, repair, review and publication paths with only the transport scripted."""

import json
import subprocess
import sys
from contextlib import contextmanager, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from myrmia import Client, board
from myrmia import document_format as fmt
from myrmia.workers import openai_compat
from tests.test_models import reply
from tests.test_tree_planning import FILES, rows

PROMPT = 'What are the label and count for BX-40?\n\nReturn one JSON object with "label" (a string) and "count" (an integer).'
READ = '{"read":0,"offset":0}'
LIST = '{"list":0}'
BODY = '{"label":"Blue","count":15}'
PASS = 'PASS "Blue" "15"'
BEFORE = ["Blue 15"] * 9


def events(t, kind):
    return [
        json.loads(e["detail"])
        for e in t["run_events"]
        if e["type"] == kind and e["task_id"] == t["run"]["root_task_id"]
    ]


@contextmanager
def mock_worker(home, answers, *, window=262144, **opts):
    with Client(home, **opts) as client:
        worker = client.add_worker("mock", endpoint="http://127.0.0.1:18999/v1")

        def post(*args, **kw):
            v = next(stream)
            return dict(
                reply(v),
                model="mock",
                usage={"prompt_tokens": 120, "completion_tokens": 8, "total_tokens": 128},
            )

        stream = iter(answers)
        with (
            patch.object(client._store, "transport_slot", return_value=nullcontext()),
            patch(
                "myrmia.documents._get_json",
                return_value={
                    "model_alias": "mock",
                    "default_generation_settings": {"n_ctx": window},
                },
            ),
            patch.object(openai_compat, "_post_json", side_effect=post) as wire,
        ):
            yield client, worker, wire


def run_case(answers, limit, *, pool=False, prompt=PROMPT, files=FILES):
    with TemporaryDirectory() as home:
        with mock_worker(home, BEFORE + answers) as (client, worker, wire):
            run = client.submit_prompt(
                prompt,
                worker=worker,
                files=files,
                plan=False,
                max_calls=limit,
                shared_pool=pool,
                sole_model=True,
            ).wait(8)
            t = run.submission_trace()
            assert wire.call_count == len(rows(t, "send")) == t["balance"]["dispatched"]
            assert t["balance"]["held"] == 0 and not t["balance"]["discrepancies"]
            assert client.usage(t["id"])["generated_tokens"] == 8 * wire.call_count
            saved = events(t, "artifact_published")
            assert bool(saved) == (run.status == "completed")
            if saved:
                producer = saved[0]["attempt"]
                bodies = [
                    e["content"] for e in rows(t, "receive") if e["role"]["attempt"] == producer
                ]
                assert [p.read_bytes() for p in run.artifacts()] == [bodies[-1].encode()]
            else:
                assert not run.artifacts()
        with Client(home) as resumed:
            assert resumed.trace(t["id"]) == t
        return t


class Recognition(TestCase):
    def test_scope(self):
        self.assertEqual(fmt.recognize(PROMPT)["keys"], ["label", "count"])
        self.assertEqual(
            fmt.recognize('Return one JSON object with "a", "b" and "c".')["keys"], ["a", "b", "c"]
        )
        self.assertEqual(
            fmt.recognize(
                'Return one JSON object with "station" (a name, or "unknown") and "days" (an array, empty if none).'
            )["keys"],
            ["station", "days"],
        )
        for goal in [
            'Return one JSON object with "x" (not required).',
            'Return one JSON object with "x" (or "y").',
            'Return one JSON object with "x" (not mandatory).',
            'Return one JSON object with "x" (only for refunds).',
            'Return one JSON object with "x" (a string or use "y" instead).',
            "First include a one-sentence explanation.\n\nReturn one JSON object.",
            "Summarize the following request.\n\nReturn one JSON object.",
            'What is the count? The second field is optional.\n\nReturn one JSON object with "label" and "count".',
            "What is the count? Add a paragraph before the answer.\n\nReturn one JSON object.",
            'Label is optional.\n\nReturn one JSON object with "label".',
            "The count can be left out.\n\nReturn one JSON object.",
            "Start with a greeting.\n\nReturn one JSON object.",
            'Can you skip the label?\n\nReturn one JSON object with "label" and "count".',
            'Could you leave out the count?\n\nReturn one JSON object with "count".',
            "Could you add a heading?\n\nReturn one JSON object.",
            'What is the count (no label)?\n\nReturn one JSON object with "label" and "count".',
            'What is the count, but do not show the label?\n\nReturn one JSON object with "label" and "count".',
            "What does the text below mean?\n\nReturn one JSON object.",
            'What is the count, leaving out the label?\n\nReturn one JSON object with "label" and "count".',
            'What is the count, excluding the label?\n\nReturn one JSON object with "label" and "count".',
            'What is the count, can we drop the label?\n\nReturn one JSON object with "label" and "count".',
            "Explain first.\n\nReturn one JSON object.",
            "The following is a quotation.\n\nReturn one JSON object.",
            "Return a line first.\n\nReturn one JSON object.",
            "Show an example.\n\nReturn one JSON object.",
            "Here is a sample:\n\nReturn one JSON object.",
            "Return JSON or an explanation.",
            "If needed, return one JSON object.",
            'Return one JSON object with "a" or "b".',
            'Return one JSON object with "a" (optional).',
            'Return one JSON object with "a" (if possible).',
            'Return one JSON object with "a" and "a".',
            'Return one JSON object with "a" and "b" and "c".',
            'Return one JSON object with "a". Explain it.',
            'Return one JSON array with "a".',
            "In the appendix: Return one JSON object.",
            "Return one JSON object.\n\nReturn one JSON array.",
            'Return one JSON object with "' + "x" * 3000 + '".',
        ]:
            self.assertIsNone(fmt.recognize(goal), goal)

    def test_raw(self):
        obj = fmt.recognize(PROMPT)
        for text in [
            LIST,
            READ,
            BODY + " text",
            BODY + BODY,
            "[]",
            '{"label":"Blue","extra":{"count":3}}',
            BODY.replace("15", "NaN"),
            BODY.replace("15", '1,"count":15'),
            BODY + "\u00a0",
            "\v" + BODY,
            "```json\n" + BODY + "\n```",
            "[" * 2000 + "]" * 2000,
        ]:
            self.assertTrue(fmt.problem(obj, text))
        for text in [" \t" + BODY + "\r\n", '{"extra":2,"label":"Blue","count":15}']:
            self.assertIsNone(fmt.problem(obj, text))
        self.assertIsNone(
            fmt.problem(fmt.recognize("Return only a JSON array."), '[{"note":"text"}]')
        )
        self.assertIsNone(fmt.problem(fmt.recognize('Return one JSON object with "list".'), LIST))

    def test_legacy_and_exclusions(self):
        task = {
            "parent_id": None,
            "context_window": 8192,
            "check_spec": "ok",
            "reply_name": "response.txt",
        }
        session = Mock(request={"options": {}})
        self.assertFalse(fmt.applies(session, task))
        session.request["options"]["document_format"] = fmt.recognize(PROMPT)
        self.assertTrue(fmt.applies(session, task))
        for key in [
            "paged",
            "document",
            "expected",
            "check_cmd",
            "page_plan",
            "parent_id",
            "reply_name",
        ]:
            self.assertFalse(fmt.applies(session, {**task, key: "other"}))
        self.assertFalse(fmt.applies(session, {**task, "context_window": None}))

    def test_room(self):
        s = Mock()
        self.assertEqual(fmt.fit(s, {}, [("draft", "id", BODY)], 8), "")
        self.assertFalse(s.event.call_args.kwargs["included"])


class PublicTree(TestCase):
    def test_planned(self):
        from tests.test_tree_planning import LIST as operation
        from tests.test_tree_planning import TreePlanning

        t = TreePlanning().submit(
            [operation] * 3 + BEFORE + [LIST, BODY, PASS], goal=PROMPT, execute=True
        )
        self.assertEqual(t["outcome"], "completed")
        sends = rows(t, "send")
        self.assertEqual(sends[0]["role"]["kind"], "draft")
        self.assertEqual([s["role"]["kind"] for s in sends[-3:]], ["integrate", "repair", "verify"])
        self.assertTrue(events(t, "check")[0]["local_format"])

    def test_boundary(self):
        for pool in (False, True):
            for draft in [READ, LIST, "```json\n" + BODY + "\n```"]:
                t = run_case([draft, 'PASS "read" "offset"'], 11, pool=pool)
                self.assertEqual(len(rows(t, "send")), 10)
                self.assertEqual(t["run"]["status"], "failed")
                self.assertFalse(rows(t, "workspace"))
                [check] = events(t, "check")
                self.assertTrue(check["local_format"])
                self.assertEqual(check["verdict"], "FAIL")
                self.assertEqual(events(t, "release")[0]["attempt"], check["attempt"] + "-review")
                self.assertFalse(events(t, "artifact_published"))
            t = run_case([BODY, PASS], 11, pool=pool)
            self.assertEqual(t["run"]["status"], "completed")
            self.assertFalse(events(t, "release"))

    def test_repair(self):
        for pool in (False, True):
            t = run_case([LIST, BODY, PASS], 12, pool=pool)
            self.assertEqual(t["run"]["status"], "completed")
            sends = rows(t, "send")
            self.assertEqual(
                [x["role"]["kind"] for x in sends[-3:]], ["integrate", "repair", "verify"]
            )
            self.assertEqual([c["verdict"] for c in events(t, "check")], ["FAIL", "PASS"])
            self.assertEqual(len(events(t, "release")), 1)
            [publication] = events(t, "artifact_published")
            self.assertEqual(publication["attempt"], sends[-2]["role"]["attempt"])
            for send in sends[-3:]:
                value = send["payload"]["messages"][0]["content"]
                self.assertIn(PROMPT, value)
                self.assertIn("Blue 15", value)
            self.assertIn(
                "Missing required top-level keys", sends[-2]["payload"]["messages"][0]["content"]
            )
            self.assertIn(BODY, sends[-1]["payload"]["messages"][0]["content"])

    def test_last_read(self):
        files = dict(FILES)
        lines = files["inventory.txt"].splitlines(keepends=True)
        lines[300] = "Item Hidden-92855.\n"
        files["inventory.txt"] = "".join(lines)
        for pool in (False, True):
            for op in [
                'MYRMIA {"read":0,"offset":6300}',
                'LOOKUP {"query":"Hidden-92855","kind":"source"}',
            ]:
                t = run_case([op, READ, BODY, PASS], 13, pool=pool, files=files)
                self.assertEqual(t["run"]["status"], "completed")
                first, original, repair, review = rows(t, "send")[-4:]
                self.assertEqual(repair["balance"]["optional"], 0)
                self.assertNotEqual(original["role"]["attempt"], repair["role"]["attempt"])
                context = rows(t, "format_context")
                self.assertEqual([x["included"] for x in context], [True, True])
                self.assertEqual(context[0]["previous"], original["call"])
                message = repair["payload"]["messages"][0]["content"]
                self.assertIn("Previous " + context[0]["part"], message)
                self.assertIn("Previous failed draft", message)
                for send, visible in [
                    (first, False),
                    (original, True),
                    (repair, True),
                    (review, False),
                ]:
                    self.assertEqual("Item Hidden-92855" in str(send["payload"]), visible)
                self.assertNotIn("Continue the original assignment.", message)
                self.assertIn("Follow the requested output format.", message)

    def test_repeated(self):
        files = {**FILES, "updates.txt": "TAG_MT400349"}
        for pool in (False, True):
            t = run_case(
                ['MYRMIA {"read":3,"offset":0}', READ, LIST, BODY, PASS], 14, files=files, pool=pool
            )
            self.assertEqual(t["run"]["status"], "completed")
            for send in rows(t, "send")[-3:-1]:
                self.assertEqual(str(send["payload"]).count("TAG_MT400349"), 1)

    def test_clarification(self):
        from tests.test_decisions import question

        replies = BEFORE + [LIST, question("change", "Which output?")] + BEFORE + ["Blue 15", PASS]
        with TemporaryDirectory() as home, mock_worker(home, replies) as (client, w, _):
            run = client.submit_prompt(
                PROMPT, worker=w, files=FILES, plan=False, max_calls=26
            ).wait(6)
            [q] = run.submission_trace()["pending"]
            run.respond(q["id"], "Return plain text Blue 15 instead.", decision="revise").wait(6)
            self.assertEqual(run.status, "completed")
            self.assertEqual(run.artifacts()[0].read_text(), "Blue 15")
            for send in rows(run.submission_trace(), "send")[-2:]:
                text = str(send["payload"])
                self.assertIn("Return plain text Blue 15 instead.", text)
                self.assertNotIn("Local JSON check", text)
                self.assertNotIn("Previous failed draft", text)

    def test_optional(self):
        goal = PROMPT.replace("(an integer)", "(can be left out)")
        t = run_case(['{"label":"Blue"}', 'PASS "label" "Blue"'], 11, prompt=goal)
        self.assertEqual(t["run"]["status"], "completed")
        self.assertFalse(events(t, "check")[0].get("local_format"))

    def test_same_resume(self):
        files = {**FILES, "updates.txt": "TAG_MT400349"}
        answers = BEFORE + ['MYRMIA {"read":3,"offset":0}', LIST, BODY, PASS]
        with TemporaryDirectory() as home, mock_worker(home, answers) as (client, w, _):
            run = client.submit_prompt(
                PROMPT, worker=w, files=files, plan=False, max_calls=12
            ).wait(6)
            self.assertEqual(run.status, "failed")
            run.resume(max_calls=2).wait(6)
            self.assertEqual(run.status, "completed")
            send = rows(run.submission_trace(), "send")[-2]
            self.assertIn("Missing required top-level keys", str(send["payload"]))
            self.assertIn("TAG_MT400349", str(send["payload"]))
            self.assertIn("Previous failed draft", str(send["payload"]))

    def test_resume(self):
        keys = [chr(97 + i) * 57 for i in range(9)]
        goal = "Return one JSON object with " + ", ".join(map(json.dumps, keys)) + ' and "new".'
        with (
            TemporaryDirectory() as home,
            mock_worker(home, BEFORE + [LIST] * 3 + [BODY, PASS]) as (client, w, _),
        ):
            run = client.submit_prompt(goal, worker=w, files=FILES, plan=False, max_calls=16).wait(
                6
            )
            self.assertEqual(run.status, "failed")
            self.assertGreater(len(events(run.submission_trace(), "check")[-1]["evidence"]), 500)
            run.resume("Use just label and count for this answer.", max_calls=2).wait(6)
            self.assertEqual(run.status, "completed")
            for send in rows(run.submission_trace(), "send")[-2:]:
                self.assertNotIn("Local JSON check", str(send["payload"]))
                self.assertNotIn("Previous failed draft", str(send["payload"]))

    def test_fitted_source(self):
        from tests.test_source_targets import FILES as tables

        for window, count in [(8192, 12), (10240, 9)]:
            with (
                TemporaryDirectory() as home,
                mock_worker(home, ["Blue 15"] * count + [LIST, BODY, PASS], window=window) as (
                    client,
                    w,
                    _,
                ),
            ):
                run = client.submit_prompt(
                    PROMPT,
                    worker=w,
                    files=tables,
                    plan=False,
                    shared_pool=True,
                    max_calls=count + 3,
                ).wait(8)
                self.assertEqual(run.status, "completed")
                writer, repair, reviewer = rows(run.submission_trace(), "send")[-3:]
                for send in (writer, repair, reviewer):
                    self.assertIn("ZZ-73,Blue,15", str(send["payload"]))
                self.assertNotIn("Shared optional calls now: 1", str(repair["payload"]))
                self.assertNotIn("~1 shared spare call after turn 1", str(repair["payload"]))
                self.assertIn("Previous source excerpt", str(repair["payload"]))

    def test_superseded(self):
        from myrmia import submission

        for boundary in ("artifact_version", "check"):
            with (
                TemporaryDirectory() as home,
                mock_worker(home, BEFORE + [LIST, "Blue 15", PASS]) as (client, w, _),
            ):
                log = client._store.log_event

                def update(rid, tid, kind, detail, log=log, client=client, boundary=boundary):
                    value = log(rid, tid, kind, detail)
                    if kind == boundary and (
                        ("document_format" in detail and not client._store.list_guidance(rid))
                        or detail.get("local_format")
                    ):
                        submission.guide(client._store, rid, "Return plain text Blue 15 instead.")
                    return value

                with patch.object(client._store, "log_event", update):
                    run = client.submit_prompt(
                        PROMPT, worker=w, files=FILES, plan=False, max_calls=12
                    ).wait(6)
                self.assertEqual(run.status, "completed")
                self.assertEqual(run.artifacts()[0].read_text(), "Blue 15")
                repair = rows(run.submission_trace(), "send")[-2]
                self.assertIn("Return plain text Blue 15 instead.", str(repair["payload"]))
                self.assertNotIn("Local JSON check", str(repair["payload"]))
                self.assertNotIn("Previous failed draft", str(repair["payload"]))

    def test_previous_verdict(self):
        t = run_case([BODY, "FAIL Fix color chart #27847", LIST, BODY, PASS], 14)
        self.assertEqual(t["run"]["status"], "completed")
        repair = rows(t, "send")[-2]
        self.assertIn("Fix color chart #27847", str(repair["payload"]))
        self.assertIn("Previous review feedback", str(repair["payload"]))

    def test_reviewer_retry(self):
        body = BODY.replace(",", ",\r\n")
        t = run_case([body, 'PASS "Blue" "inexact"', PASS], 12)
        self.assertEqual(t["run"]["status"], "completed")
        self.assertEqual(len(rows(t, "send")), 12)

    def test_changed(self):
        for during in (False, True):
            with (
                TemporaryDirectory() as home,
                mock_worker(home, BEFORE + [BODY, PASS]) as (client, w, wire),
            ):
                log = client._store.log_event
                review = client._controller._run_rubric_check

                def change():
                    [candidate] = Path(home).glob("runs/*/versions/*/response.txt")
                    candidate.write_text(BODY.replace("15", "150"))

                def on_log(rid, tid, kind, detail, log=log, during=during):
                    value = log(rid, tid, kind, detail)
                    if not during and kind == "artifact_version" and "document_format" in detail:
                        change()
                    return value

                def on_review(*args, review=review, during=during, **opts):
                    value = review(*args, **opts)
                    if during:
                        change()
                    return value

                with (
                    patch.object(client._store, "log_event", on_log),
                    patch.object(client._controller, "_run_rubric_check", on_review),
                ):
                    run = client.submit_prompt(
                        PROMPT, worker=w, files=FILES, plan=False, max_calls=11
                    ).wait(6)
                self.assertEqual(run.status, "failed")
                self.assertFalse(run.artifacts())
                self.assertEqual(wire.call_count, 10 + int(during))

    def test_no_approval(self):
        for replies, checks in [
            ([LIST, BODY, "no decision"], ["FAIL", "NO VERDICT"]),
            ([LIST, BODY, "FAIL Wrong count"], ["FAIL", "FAIL"]),
            ([READ, LIST, READ], ["FAIL"] * 3),
        ]:
            t = run_case(replies, 12 if replies[-1] != READ else 16)
            self.assertFalse(events(t, "artifact_published"))
            self.assertEqual([e["verdict"] for e in events(t, "check")], checks)

    def test_caller(self):
        body = BODY.replace(",", ",\r\n")
        with (
            TemporaryDirectory() as home,
            mock_worker(home, BEFORE + [LIST, body, PASS]) as (client, worker, _),
        ):
            answer = client.ask(
                PROMPT, worker=worker, files=FILES, sole_model=True, plan=False, max_calls=12
            )
            self.assertEqual(answer, body)

    def test_publication(self):
        with TemporaryDirectory() as home:
            with mock_worker(home, BEFORE + [BODY, PASS]) as (client, w, _):
                run = client.submit_prompt(
                    PROMPT, worker=w, files=FILES, plan=False, max_calls=11
                ).wait(8)
                [path] = run.artifacts()
                root = Path(home, "runs", run.id)
                other = root / "artifacts" / "uncommitted" / "response.txt"
                other.parent.mkdir()
                other.write_text(BODY)
                with self.assertRaises(ValueError):
                    board.artifact_path(home, run.id, other.relative_to(root), store=client._store)
                path.write_text(BODY.replace("15", "150"))
            with Client(home) as reopened:
                saved = reopened.run(run.id)
                self.assertFalse(saved.artifacts())
                self.assertFalse(saved.submission_trace()["result_manifest"]["publication"])
                with self.assertRaises(ValueError):
                    saved.file(path.relative_to(root).as_posix())

    def test_recovery(self):
        child = """
from tests.test_document_format import *
import os
body=BODY.replace(",",",\\r\\n")
with mock_worker(sys.argv[1],BEFORE+[body,"PASS "+json.dumps(body)+' "Blue"']) as (client,worker,_):
    finish=client._controller._finish_check
    def interrupt(task,run,*args,**kwargs):
        if not task['parent_id']:
            os._exit(42)
        return finish(task,run,*args,**kwargs)
    client._controller._finish_check=interrupt
    client.submit_prompt(PROMPT,worker=worker,files=FILES,plan=False,max_calls=11).wait(10)
"""
        for changed in (False, True):
            with TemporaryDirectory() as home:
                proc = subprocess.run([sys.executable, "-c", child, home], timeout=15, check=False)
                self.assertEqual(proc.returncode, 42)
                if changed:
                    [candidate] = Path(home).glob("runs/*/versions/*/response.txt")
                    candidate.write_text(BODY.replace("15", "150"))
                with Client(home) as client, patch.object(openai_compat, "_post_json") as post:
                    run = client.run(client.submissions()[0]["run_id"]).wait(5)
                    self.assertEqual(bool(run.artifacts()), not changed)
                    self.assertEqual(len(rows(run.submission_trace(), "send")), 11)
                    post.assert_not_called()
