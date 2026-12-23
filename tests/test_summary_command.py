"""Ordinary document correction must use an existing offer, never grant one."""

import json
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from myrmia import Client
from myrmia.admission import transmit
from tests.test_models import reply
from tests.test_shared_pool import GOOD, LOOK
from tests.test_tree_planning import FILES, LIST, QUESTION, rows

EXAMPLE = '... {"note":"text"}'
COMMAND = '{"list":19}'
HEADED = '# MYRMIA\n\n{"list":0}'
ENDPOINT = "http://127.0.0.1:18999/v1"


class SummaryCommands(TestCase):
    def run_trial(self, answers, limit=16, pool=False, *, block=False, compete=False, saved=None):
        with TemporaryDirectory() as tmp, Client(tmp) as client:
            worker = client.add_worker("mock", endpoint=ENDPOINT)
            store = client._store
            original = store.offer_lookups

            def offered(attempt, rid, n):
                if compete:
                    original("sibling", rid, 1)
                return original(attempt, rid, n)

            def answer(*args, **kwargs):
                value = next(script)
                if isinstance(value, Exception):
                    raise value
                return dict(
                    reply(value),
                    model="mock",
                    usage={"completion_tokens": 8, "prompt_tokens": 120, "total_tokens": 128},
                )

            def deliver(*args, **kwargs):
                if block and post.call_count == 1:
                    kwargs["blocked"] = lambda: True
                return transmit(*args, **kwargs)

            script = iter(answers)
            with (
                patch.object(store, "transport_slot", return_value=nullcontext()),
                patch(
                    "myrmia.documents._get_json",
                    return_value={
                        "model_alias": "mock",
                        "default_generation_settings": {"n_ctx": 262144},
                    },
                ),
                patch("myrmia.workers.openai_compat._post_json", side_effect=answer) as post,
                patch.object(store, "offer_lookups", side_effect=offered),
                patch("myrmia.admission.transmit", side_effect=deliver),
            ):
                run = client.submit_prompt(
                    QUESTION,
                    worker=worker,
                    files=FILES,
                    plan=False,
                    sole_model=True,
                    max_calls=limit,
                    shared_pool=pool,
                ).wait(9)
                trace = run.submission_trace()
                self.assertEqual(trace["balance"]["dispatched"], post.call_count)
                if not trace["balance"]["without_reply"]:
                    self.assertEqual(client.usage(run.id)["generated_tokens"], 8 * post.call_count)
                self.assertFalse(trace["balance"]["discrepancies"])
                self.assertFalse(trace["balance"]["held"])
                self.assertEqual(bool(run.artifacts()), run.status == "completed")
                if compete:
                    store.release_lookups("sibling")
                self.assertFalse(store._lookup_offers)
                client.close()
                with Client(tmp) as reopened:
                    self.assertEqual(reopened.trace(trace["id"]), trace)
                    if saved is not None:
                        root = Path(reopened._store.state_dir) / "runs" / trace["run_id"]
                        for e in trace["run_events"]:
                            if e["type"] == "artifact_version":
                                version = json.loads(e["detail"])
                                saved[version["attempt"]] = [
                                    (root / path).read_text() for path in version["files"]
                                ]
                return trace

    def test_heading_shape_is_specific_to_summaries(self):
        from myrmia.shared_pool import command_summary, headed_command

        for text in (
            HEADED,
            ' ###### Myrmia ###\r\n\r\n```json\r\n{"note":"blue"}\r\n```',
            '## LOOKUP\n{"query":"x","cursor":"y"}',
            '# LOOKUP\n{"node":"n","offset":3}',
            '# MYRMIA\n{"read":2,"offset":0}',
        ):
            self.assertTrue(headed_command(text), text)
            self.assertFalse(command_summary(text), text)
        for text in (
            HEADED + "\nExplanation",
            "Example\n" + HEADED,
            HEADED.replace("# ", "####### "),
            HEADED.replace("# ", "#"),
            HEADED.replace("MYRMIA", "Summary"),
            '# MYRMIA\n{"list":0,"list":1}',
            '# MYRMIA\n{"list":NaN}',
            '# MYRMIA\n{"note":"example","answer":15}',
            '# MYRMIA\n{"query":"x"}',
            '# LOOKUP\n{"query":"x","cursor":"y","offset":3}',
            '# LOOKUP\n{"scope":"x"}',
            '# MYRMIA\n```json\n{"list":0}',
            '# MYRMIA\n[{"list":0}]',
        ):
            self.assertFalse(headed_command(text), text)

    def test_abbreviated_summary(self):
        from myrmia.workers.openai_compat import bare_summary, _complete_plan

        for text in (
            EXAMPLE,
            '…{"list":0}',
            '... {"query":"phrase","kind":"source"}',
            '... {"node":"n","offset":3}',
            '... {"notes":2}',
            '  … \n```json\n{"read":1,"offset":0}\n```',
        ):
            data = reply(text)
            data["choices"][0]["message"]["role"] = "assistant"
            self.assertTrue(bare_summary(data, False), text)
            self.assertTrue(_complete_plan(data), text)
        for text in (
            '... {"note":"text","answer":1}',
            '... {"note":"x","note":"y"}',
            '... {"note":""}',
            '... {"read":true}',
            '... {"query":null}',
            '... {"read":-1}',
            '... {"read":1e309}',
            '... {"read":0,"offset":NaN}',
            '... {"read":Infinity}',
            '... {"read":0,"offset":{"answer":"x"}}',
            '... {"read":0,"find":[]}',
            '... {"outline":0,"cells":2}',
            '... {"query":"phrase","kind":[]}',
            '... {"node":"n","skip":-1}',
            '... {"answer":"yes","evidence":["E1"]}',
            '... [{"list":0}]',
            '... The manual shows {"list":0}.',
            EXAMPLE + " is an example.",
            'MYRMIA {"list":0}',
            'LOOKUP {"query":"x"}',
        ):
            self.assertFalse(bare_summary(reply(text), True), text)
        self.assertFalse(bare_summary(reply(EXAMPLE, finish="length"), False))
        self.assertFalse(bare_summary(reply(EXAMPLE, tools=[{}]), False))

    def test_abbreviated_correction(self):
        for pool in (False, True):
            for pos in (0, 8):
                for funded in (False, True):
                    saved = {}
                    fixed = "The count was 15 for Blue."
                    t = self.run_trial(
                        GOOD[:pos] + [EXAMPLE, fixed] + GOOD[pos + 1 :],
                        limit=11 + pool + funded,
                        pool=pool,
                        saved=saved,
                    )
                    sends = rows(t, "send")
                    attempt = sends[pos]["role"]["attempt"]
                    self.assertEqual(rows(t, "receive")[pos]["content"], EXAMPLE)
                    self.assertTrue(rows(t, "receive")[pos]["summary_command"])
                    self.assertEqual(rows(t, "service")[pos]["turn"], "incomplete")
                    self.assertFalse(rows(t, "note") or rows(t, "workspace"))
                    self.assertEqual(len(sends), 12 if funded else pos + 1)
                    if not funded:
                        self.assertNotIn(attempt, saved)
                        self.assertFalse(t["result_manifest"]["publication"])
                        continue
                    self.assertEqual(t["run"]["status"], "completed")
                    correction = sends[pos + 1]
                    self.assertEqual(correction["role"], sends[pos]["role"])
                    self.assertEqual(
                        correction["payload"]["messages"][1],
                        dict(role="assistant", content=EXAMPLE),
                    )
                    self.assertEqual(saved[attempt], [fixed])
                    parent = sends[3 if not pos else 10]
                    self.assertIn(fixed, str(parent["payload"]))
                    self.assertNotIn(EXAMPLE, str(parent["payload"]))
            repeated = self.run_trial([EXAMPLE, EXAMPLE] + GOOD, pool=pool)
            self.assertEqual(repeated["balance"]["dispatched"], 2)
            self.assertFalse(
                repeated["results"] or rows(repeated, "note") or rows(repeated, "workspace")
            )
            writer = self.run_trial(GOOD[:9] + [EXAMPLE, 'PASS "note" "text"'], pool=pool)
            self.assertEqual(writer["run"]["status"], "completed")
            self.assertEqual(rows(writer, "receive")[-2]["content"], EXAMPLE)
            reviewer = self.run_trial(GOOD[:10] + [EXAMPLE], pool=pool)
            self.assertEqual(reviewer["run"]["status"], "failed")
            self.assertEqual(rows(reviewer, "receive")[-1]["content"], EXAMPLE)
            for trace in (writer, reviewer):
                self.assertFalse(any(r.get("summary_command") for r in rows(trace, "receive")))

    def test_heading_at_final_merge(self):
        replacement = "Corrected summary with Blue 15."
        for pool in (False, True):
            for limit in (11, 12, 13):
                with self.subTest(pool=pool, limit=limit):
                    saved = {}
                    t = self.run_trial(
                        GOOD[:8] + [HEADED, replacement] + GOOD[-2:], limit, pool, saved=saved
                    )
                    sends = rows(t, "send")
                    attempt = sends[8]["role"]["attempt"]
                    receipt = rows(t, "receive")[8]
                    self.assertEqual(receipt["content"], HEADED)
                    self.assertTrue(receipt["summary_command"])
                    self.assertEqual(rows(t, "service")[8]["turn"], "incomplete")
                    self.assertFalse(rows(t, "workspace") or rows(t, "note"))
                    if limit < 12 + pool:
                        self.assertEqual(t["run"]["status"], "failed")
                        self.assertEqual(len(sends), 9)
                        self.assertNotIn(attempt, saved)
                        self.assertIsNone(t["result_manifest"]["publication"])
                        continue
                    self.assertEqual(t["run"]["status"], "completed")
                    self.assertEqual(len(sends), 12)
                    self.assertEqual(sends[9]["role"], sends[8]["role"])
                    if pool:
                        self.assertEqual(sends[9]["pool_parent"], sends[8]["call"])
                    original, prior, cue = sends[9]["payload"]["messages"]
                    self.assertEqual([original], sends[8]["payload"]["messages"])
                    self.assertEqual(prior, {"role": "assistant", "content": HEADED})
                    self.assertIn("summary", cue["content"])
                    self.assertIn(
                        "Nothing was saved" if pool else "Nothing was executed", cue["content"]
                    )
                    self.assertEqual(saved[attempt], [replacement])
                    writer = sends[10]["payload"]["messages"][0]["content"]
                    self.assertIn(replacement, writer)
                    self.assertNotIn(HEADED, writer)
                    self.assertEqual(sends[-1]["role"]["kind"], "verify")

    def test_repeated_heading_and_lost_capacity(self):
        from myrmia.shared_pool import Pool

        for pool in (False, True):
            t = self.run_trial(
                ['## MYRMIA\n```json\n{"note":"blue"}\n```', HEADED] + GOOD, pool=pool
            )
            self.assertEqual(t["balance"]["dispatched"], 2)
            self.assertEqual(t["run"]["status"], "failed")
            self.assertFalse(rows(t, "workspace") or rows(t, "note") or t["results"])
        admitted = Pool.admitted

        def withdrawn(p):
            with patch.object(p, "balance", return_value=0):
                return admitted(p)

        with patch.object(Pool, "admitted", withdrawn):
            t = self.run_trial([HEADED] + GOOD, pool=True)
        self.assertEqual(t["balance"]["dispatched"], 1)
        self.assertEqual(rows(t, "pool")[-1]["reason"], "capacity changed")
        self.assertEqual(
            self.run_trial([HEADED] + GOOD, 12, compete=True)["balance"]["dispatched"], 1
        )

    def test_heading_boundaries(self):
        for pool in (False, True):
            literal = '# MYRMIA\n{"answer":15}'
            t = self.run_trial([literal] + GOOD[1:9] + [HEADED], pool=pool)
            self.assertEqual(t["balance"]["dispatched"], 10)
            self.assertEqual(rows(t, "receive")[-1]["content"], HEADED)
            self.assertEqual(t["run"]["status"], "failed")
            self.assertIn("Reply contains a MYRMIA command", t["run"]["error"])
            self.assertEqual(len(rows(t, "reply_command")), 1)
            self.assertFalse(any(r.get("summary_command") for r in rows(t, "receive")))
            t = self.run_trial(['## LOOKUP\n{"query":"x"}'] + GOOD, pool=pool)
            self.assertTrue(rows(t, "receive")[0]["summary_command"])
            self.assertFalse(any(e["type"] == "document_lookup" for e in t["run_events"]))
            self.assertEqual(t["run"]["status"], "completed")

    def test_budget(self):
        for pool in (False, True):
            for pos in (0, 6, 8):
                for limit in (11, 12, 16):
                    with self.subTest(pool=pool, pos=pos, limit=limit):
                        corrected = "Corrected summary for position " + str(pos)
                        t = self.run_trial(
                            GOOD[:pos] + [COMMAND, corrected] + GOOD[pos + 1 :], limit, pool
                        )
                        passed = limit >= (13 if pool else 12)
                        self.assertEqual(t["run"]["status"], "completed" if passed else "failed")
                        self.assertEqual(t["balance"]["dispatched"], 12 if passed else pos + 1)
                        self.assertFalse(rows(t, "workspace"))
                        self.assertFalse(rows(t, "note"))
                        self.assertEqual(rows(t, "receive")[pos]["content"], COMMAND)
                        self.assertTrue(rows(t, "receive")[pos]["summary_command"])
                        self.assertEqual(rows(t, "service")[pos]["turn"], "incomplete")
                        sends = rows(t, "send")
                        if passed:
                            self.assertEqual(sends[pos]["role"], sends[pos + 1]["role"])
                            messages = sends[pos + 1]["payload"]["messages"]
                            self.assertEqual(messages[0], sends[pos]["payload"]["messages"][0])
                            self.assertEqual(messages[-2]["content"], COMMAND)
                            self.assertIn("summary", messages[-1]["content"])
                            self.assertNotIn(COMMAND, str(sends[pos + 2 :]))
                            parent = {0: 3, 6: 9, 8: 10}[pos]
                            self.assertEqual(sends[parent]["role"]["kind"], "integrate")
                            self.assertIn(corrected, str(sends[parent]["payload"]))
                            self.assertEqual(sends[-1]["role"]["kind"], "verify")
                        else:
                            self.assertFalse(
                                any(
                                    e["type"] == "artifact_version"
                                    and e["task_id"] == sends[pos]["role"]["task"]
                                    for e in t["run_events"]
                                )
                            )

    def test_no_execution(self):
        for cmd in (
            '{"note":"PRIVATE_NOTE"}',
            '{"query":"BX-40"}',
            '{"read":0,"list":0}',
            '```json\n{"list":0}\n```',
            '{"list":',
        ):
            with self.subTest(cmd=cmd):
                t = self.run_trial([cmd, COMMAND] + GOOD)
                self.assertEqual(t["run"]["status"], "failed")
                self.assertEqual(t["balance"]["dispatched"], 2)
                self.assertFalse(rows(t, "workspace") or rows(t, "note"))
                self.assertFalse(any(e["type"] == "artifact_version" for e in t["run_events"]))

    def test_valid_operation_consumes_offer(self):
        for request in [LIST, LOOK]:
            with self.subTest(request=request):
                t = self.run_trial([request, COMMAND] + GOOD)
                self.assertEqual(t["balance"]["dispatched"], 2)
                self.assertFalse(rows(t, "receive")[0].get("summary_command"))
                self.assertTrue(rows(t, "receive")[1]["summary_command"])
                self.assertIn("No correction call", t["run"]["error"])

    def test_sibling(self):
        t = self.run_trial([COMMAND] + GOOD, 12, compete=True)
        self.assertEqual(t["balance"]["dispatched"], 1)
        self.assertEqual(t["balance"]["uncommitted"], 11)

    def test_cancelled(self):
        t = self.run_trial([COMMAND] + GOOD, block=True)
        self.assertEqual(t["balance"]["dispatched"], 1)
        self.assertEqual(t["balance"]["uncommitted"], 15)
        self.assertEqual(len(rows(t, "not_sent")), 1)

    def test_prose(self):
        for text in ('The file quotes {"list":0} as an example.', '{"units":15}'):
            t = self.run_trial([text] + GOOD[1:])
            self.assertEqual(t["run"]["status"], "completed")
            self.assertEqual(t["balance"]["dispatched"], 11)
            self.assertFalse(rows(t, "receive")[0].get("summary_command"))

    def test_user_output_remains_literal(self):
        text = '{"offset":0,"read":1}'
        t = self.run_trial([text] + GOOD[:9] + [text, 'PASS "offset" "read"'])
        self.assertEqual(t["run"]["status"], "completed")
        self.assertEqual(rows(t, "receive")[-2]["content"], text)
        self.assertFalse(rows(t, "receive")[-2].get("summary_command"))

    def test_transport_requeue_is_separate(self):
        t = self.run_trial([COMMAND, OSError("unavailable")] + GOOD)
        self.assertEqual(t["run"]["status"], "completed")
        self.assertEqual(t["balance"]["dispatched"], 13)
        self.assertEqual(t["balance"]["without_reply"], 1)
        original, correction, requeued = [s["role"]["attempt"] for s in rows(t, "send")[:3]]
        self.assertEqual(original, correction)
        self.assertNotEqual(correction, requeued)

    def test_correction_failure(self):
        for value in ("X" * 1300, "!", TimeoutError("interrupted")):
            t = self.run_trial([COMMAND, value] + GOOD)
            checks = [json.loads(e["detail"]) for e in t["run_events"] if e["type"] == "check"]
            self.assertNotIn(COMMAND, [c.get("observed") for c in checks])
            if isinstance(value, TimeoutError):
                self.assertEqual(t["run"]["status"], "failed")
                self.assertEqual(t["balance"]["dispatched"], 2)
                self.assertFalse(checks)
            else:
                self.assertFalse(checks[0]["passed"])
                self.assertEqual(rows(t, "send")[2]["role"]["kind"], "repair")
                self.assertEqual(t["run"]["status"], "completed")
                self.assertEqual(t["balance"]["dispatched"], 13)
