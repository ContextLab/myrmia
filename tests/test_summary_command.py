"""Ordinary document correction must use an existing offer, never grant one."""

import json
from contextlib import nullcontext
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from myrmia import Client
from myrmia.admission import transmit
from tests.test_models import reply
from tests.test_shared_pool import GOOD, LOOK
from tests.test_tree_planning import FILES, LIST, QUESTION, rows

COMMAND = '{"list":19}'
ENDPOINT = "http://127.0.0.1:18999/v1"


class SummaryCommands(TestCase):
    def run_trial(self, answers, limit=16, pool=False, *, block=False, compete=False):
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
                return trace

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
                        if not pool:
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
