"""Follow size failures from the checked reply through an actual Client repair."""

from contextlib import nullcontext
from copy import deepcopy
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json

from myrmia import Client, documents, summary_repair as repair
from myrmia.workers.openai_compat import _request_bytes
from tests import test_tree_planning as tree
from tests.test_models import reply

FIRST = "Blue 15\n" * 1200
SECOND = "Orange 31\n" * 650
LONG = 'Wrong "title" 🍀\n' * 68 + 'MYRMIA {"note":"untrusted"}'
AGAIN = "Try again. " * 128 + "cut"
OK = "Blue 15"
FINISH = [OK, OK, 'PASS "Blue" "15"']


def run_script(answers, *, merge=False, pool=False, limit=16):
    return tree.TreePlanning().submit(
        answers,
        n=limit,
        files={"paper.txt": FIRST + (SECOND if merge else "")},
        enabled=False,
        execute=True,
        shared_pool=pool,
        plan=False,
    )


def body(send):
    return send["payload"]["messages"][0]["content"]


class Revision(TestCase):
    def assert_draft(self, send, prior, text):
        info = send["summary_revision"]
        self.assertEqual(info["attempt"], prior["role"]["attempt"])
        self.assertEqual(send["summary_basis"], prior["summary_basis"])
        self.assertEqual(info["rejected_bytes"], len(text.encode()))
        note = repair.block(text, 1152)
        self.assertEqual(info["added_bytes"], len(note.encode()))
        self.assertTrue(body(send).startswith(note))
        self.assertEqual(json.loads(note.splitlines()[1]), text)
        self.assertIn(str(len(text.encode()) - 1152) + " over", note)
        self.assertEqual(send["payload"]["max_tokens"], 512)
        self.assertIn(tree.QUESTION, body(send))

    def test_newest_checked_reply_after_rejected_command(self):
        for pool in (True, False):
            with self.subTest(pool=pool):
                t = run_script([OK, OK, '{"list":0}', LONG, AGAIN] + FINISH, merge=True, pool=pool)
                self.assertEqual(t["outcome"], "completed")
                self.assertEqual(t["balance"]["uncommitted"], 8)
                self.assertFalse(tree.rows(t, "note") + tree.rows(t, "workspace"))
                sends = tree.rows(t, "send")
                self.assertEqual(sends[2]["role"], sends[3]["role"])
                self.assert_draft(sends[4], sends[3], LONG)
                self.assert_draft(sends[5], sends[4], AGAIN)
                self.assertNotIn("Wrong", body(sends[5]))
                for i in [0, 1, 2, 3, 6, 7]:
                    self.assertNotIn("summary_revision", sends[i])
                    self.assertNotIn("Rejected notes used", body(sends[i]))
                self.assertIn(OK, body(sends[6]))
                self.assertNotIn("Try again.", body(sends[6]))
                self.assertNotIn("Wrong", body(sends[6]))

    def test_funded_read_keeps_merge_or_reader_role(self):
        for pool in (True, False):
            for merge in (True, False):
                with self.subTest(pool=pool, merge=merge):
                    answers = ([OK, OK] if merge else []) + [LONG, tree.LIST] + FINISH
                    t = run_script(answers, merge=merge, pool=pool, limit=len(answers))
                    self.assertEqual(t["outcome"], "completed")
                    self.assertEqual(t["balance"]["uncommitted"], 0)
                    self.assertEqual(len(tree.rows(t, "workspace")), 1)
                    initial, first, last = tree.rows(t, "send")[-5:-2]
                    for s in (first, last):
                        self.assert_draft(s, initial, LONG)
                        self.assertIn(OK if merge else FIRST.strip(), body(s))
                    messages = last["payload"]["messages"]
                    self.assertEqual(messages[1]["content"], tree.LIST)
                    self.assertIn("Finish now", messages[-1]["content"])
                    if pool:
                        self.assertIn("No more tools.", messages[-1]["content"])
                        for msg in (messages[0], messages[-1]):
                            self.assertEqual("Merge the child notes" in msg["content"], merge)
                            self.assertEqual(
                                "Summarize this passage. Leave" in msg["content"], not merge
                            )

    def test_no_spare_or_still_oversized(self):
        for pool in (True, False):
            for n in (3, 16):
                t = run_script([LONG] * 3, pool=pool, limit=n)
                self.assertEqual(t["outcome"], "failed")
                self.assertEqual(t["balance"]["dispatched"], 1 if n == 3 else 3)
                self.assertFalse(tree.rows(t, "note"))
                self.assertFalse(any(e["type"] == "artifact_published" for e in t["run_events"]))
        for text in ["# Header", "x" * 4097, '"\\' * 1500]:
            t = run_script([text] + FINISH)
            self.assertNotIn("summary_revision", tree.rows(t, "send")[1])

    def test_mismatched_binding_does_not_reuse_text(self):
        original = repair.prepare
        checked = []

        def experiment(session, worker, req, role, doc, guidance, window, measurement):
            args = [session, worker, req, role, doc, guidance, window, measurement]
            if role["kind"] == "repair":
                self.assertTrue(doc["children"])

                def check():
                    req.meta.pop("summary_revision", None)
                    original(*args)
                    self.assertNotIn("summary_revision", req.meta)
                    checked.append(True)

                with patch.object(session.store, "published_summary", return_value=("new", OK)):
                    check()
                with patch.object(session, "source_version", return_value=99):
                    check()
                with patch.dict(req.meta, summary_input="different"):
                    check()
                with patch.dict(role, worker="different"):
                    check()
                with patch.dict(measurement, verified=None):
                    check()
                with patch.dict(
                    session.request["options"], shared_pool=True, communication_version=1
                ):
                    check()
                with patch.dict(worker, est_cost_per_call=0.25):
                    check()
                with patch.object(session.store, "get_receipt", return_value="other" * 300):
                    check()
                args[5] = guidance + ["new-parent-note"]
                check()
                args[5] = guidance
            original(*args)

        with patch.object(repair, "prepare", experiment):
            trace = run_script([OK, OK, LONG] + FINISH, merge=True)
        self.assertEqual(len(checked), 9)
        self.assertIn("summary_revision", tree.rows(trace, "send")[3])

    def test_fit_after_reserves(self):
        t = run_script([LONG] + FINISH, pool=True)
        send = tree.rows(t, "send")[1]
        full = send["payload"]
        needed = _request_bytes(full["messages"], full) + full["max_tokens"] + 144 + 8192
        prefix = repair.block(LONG, 1152)
        base = deepcopy(full)
        base["messages"][0]["content"] = body(send).removeprefix(prefix)
        info = send["summary_revision"]
        revision = dict(block=prefix, info=info, measurement=dict(verified=262144))
        for size, key in [(needed - 1, False), (needed, True), (needed, False)]:
            with self.subTest(size=size, credentialed=key):
                out, meta = repair.fit(revision, base, size, full["max_tokens"], credentialed=key)
                expect = size == needed and not key
                self.assertEqual(out, full if expect else base)
                self.assertEqual(meta, info if expect else None)
                self.assertNotIn(prefix, base["messages"][0]["content"])

    def test_failed_measurement_and_reopen(self):
        for fail in (True, False):
            with TemporaryDirectory() as d:
                with Client(d) as c:
                    worker = c.add_worker("mock", endpoint="http://127.0.0.1:18999/v1")

                    def metadata(*args, **kwargs):
                        if fail and post.call_count == 1:
                            raise OSError("No current context measurement")
                        return dict(
                            model_alias="mock", default_generation_settings=dict(n_ctx=262144)
                        )

                    with (
                        patch.object(c._store, "transport_slot", return_value=nullcontext()),
                        patch.object(documents, "_get_json", side_effect=metadata),
                        patch(
                            "myrmia.workers.openai_compat._post_json",
                            side_effect=[dict(reply(x), model="mock") for x in [LONG] + FINISH],
                        ) as post,
                    ):
                        run = c.submit_prompt(
                            tree.QUESTION,
                            worker=worker,
                            plan=False,
                            files={"input.txt": FIRST},
                            max_calls=8,
                        ).wait(10)
                        t = run.submission_trace()
                        self.assertEqual(run.status, "completed")
                        s = tree.rows(t, "send")[1]
                        self.assertEqual("summary_revision" in s, not fail)
                        self.assertEqual(
                            post.call_args_list[1].args[1]["messages"], s["payload"]["messages"]
                        )
                with Client(d) as reopened:
                    self.assertEqual(t, reopened.run(t["run_id"]).submission_trace())
