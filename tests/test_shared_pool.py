"""Exercise public prompts and the send transaction with one common balance."""

from concurrent.futures import ThreadPoolExecutor
import json
import tempfile
import unittest

from myrmia import submission, store
from myrmia.shared_pool import Pool, parse
from tests import test_tree_planning as tree
from tests.test_tree_planning import LIST, NOTE, rows

READ = 'MYRMIA {"read":0,"offset":0}'
LOOK = 'LOOKUP {"query":"BX-40","kind":"source"}'
FINAL = ["Blue 15", 'PASS "Blue" "15"']
GOOD = ["Blue 15"] * 9 + FINAL


class Shared(unittest.TestCase):
    def submit(self, answers, *, plan=False, shared_pool=True, **kwargs):
        return tree.TreePlanning.submit(
            self, answers, enabled=False, plan=plan, shared_pool=shared_pool, execute=True, **kwargs
        )

    def test_borrow_then_repair(self):
        answers = [LIST, READ] + GOOD[:9] + ["Blue 16", "FAIL Correct count"] + FINAL
        for mode in (False, True):
            t = self.submit(
                answers,
                shared_pool=mode,
                n=15,
                goal="Use the attached files. Give the label and count for BX-40.",
            )
            self.assertEqual(t["outcome"], "completed" if mode else "failed")
            sends = rows(t, "send")
            self.assertEqual(len(sends), 15 if mode else 2)
            self.assertFalse(any(d["active"] for d in rows(t, "tree_planning")))
            if mode:
                self.assertEqual(
                    [s.get("pool_parent") for s in sends[1:3]], [s["call"] for s in sends[:2]]
                )
                self.assertIn("recovery", str(sends[2]["payload"]))
            else:
                self.assertFalse(rows(t, "pool"))

    def test_same_draft_unresolved_output(self):
        answers = [tree.DRAFT, LIST, READ] + GOOD[:9] + ["Blue 16", "FAIL Correct count"] + FINAL
        for pooled in (False, True):
            t = self.submit(
                answers,
                plan=True,
                shared_pool=pooled,
                goal="Use the attached files. Give the label and count for BX-40.",
            )
            self.assertEqual(rows(t, "requirements")[0]["output"], "scope needs inspection")
            self.assertFalse(any(d["active"] for d in rows(t, "tree_planning")))
            self.assertEqual(rows(t, "assignment")[0]["fields"]["max_calls"], 15)
            self.assertEqual(t["outcome"], "completed" if pooled else "failed")
            self.assertEqual(len(rows(t, "send")), 16 if pooled else 3)

    def test_merge_and_writer(self):
        for start, ops in [
            (2, [LIST, READ]),
            (9, [LIST, READ, 'MYRMIA {"read":0,"offset":1024}', 'MYRMIA {"read":1}']),
        ]:
            t = self.submit(GOOD[:start] + ops + GOOD[start:], n=11 + len(ops))
            self.assertEqual(t["outcome"], "completed")
            sends = rows(t, "send")
            self.assertEqual(len(sends), 11 + len(ops))
            actual = sends[start : start + len(ops) + 1]
            self.assertEqual(len({s["role"]["attempt"] for s in actual}), 1)
            self.assertIn("Final call", actual[-1]["payload"]["messages"][-1]["content"])

    def test_mixed_history(self):
        t = self.submit([LIST, LOOK, READ] + GOOD)
        self.assertEqual(t["outcome"], "completed")
        messages = rows(t, "send")[3]["payload"]["messages"]
        self.assertEqual(
            [m["content"] for m in messages if m["role"] == "assistant"], [LIST, LOOK, READ]
        )
        self.assertIn("BX-40", messages[-3]["content"])

    def test_no_progress(self):
        for ops, n, sent in [
            ([READ], 11, 1),
            ([LIST, READ], 12, 2),
            ([LIST, LIST], 13, 2),
            (['MYRMIA {"read":0,"find":"missing"}'], 12, 1),
            (['{"note":"bare"}', '{"list":0}'], 16, 2),
            ([LIST, LIST, 'MYRMIA {"list":0,"prefix":""}'], 16, 3),
            ([NOTE.replace("}", ',"read":0}'), 'MYRMIA {"list":0,"list":1}'], 16, 2),
        ]:
            with self.subTest(ops=ops):
                t = self.submit(ops + GOOD, n=n)
                self.assertEqual(t["outcome"], "failed")
                self.assertEqual(len(rows(t, "send")), sent)
                self.assertFalse(rows(t, "note"))
                self.assertEqual(rows(t, "pool")[-1]["decision"], "refused")

    def test_one_correction_and_note(self):
        t = self.submit(['{"list":0}', NOTE, 'MYRMIA {"notes":0}'] + GOOD)
        self.assertEqual(t["outcome"], "completed")
        self.assertEqual(len(rows(t, "note")), 1)
        self.assertIn("Keep the updated count", str(rows(t, "workspace")[-1]["result"]))

    def test_planning(self):
        t = self.submit([NOTE, tree.DRAFT] + GOOD, plan=True)
        self.assertEqual(t["outcome"], "completed")
        self.assertEqual(len(rows(t, "note")), 1)
        self.assertEqual(len(rows(t, "send")), 13)
        self.assertEqual(rows(t, "tree_handoff")[0]["spare"], 3)

    def test_internal_command_vs_public_json(self):
        obj = '{"offset":0,"read":1}'
        t = self.submit([obj] + GOOD[:9] + [obj, 'PASS "offset" "read"'])
        self.assertEqual(len(rows(t, "send")), 12)
        self.assertIn("not a summary", str(rows(t, "send")[1]["payload"]))
        self.assertEqual(t["outcome"], "completed")

    def test_malformed_command_not_a_digest(self):
        for obj in (
            'MYRMIA{"read":0}',
            'MYRMIA [{"read":0},{"read":1}]',
            '[{"read":0}]',
            'LOOKUP: {"query":"Blue"}',
            'MYRMIA: {"read":0}',
            'LOOKUP{"query":"Blue"}',
        ):
            with self.subTest(obj=obj):
                t = self.submit([obj] + GOOD)
                self.assertEqual(len(rows(t, "send")), 12)
                self.assertFalse(rows(t, "workspace"))
                self.assertNotIn(obj, str(rows(t, "send")[3]["payload"]))
                self.assertEqual(t["outcome"], "completed")

    def test_grammar(self):
        for obj in ('{"note":"x","other":1}', '{"read":0,"note":"x"}', '{"list":0,"list":1}'):
            with self.assertRaises(ValueError):
                parse(obj)
        self.assertEqual(parse('{"read":0,"find":"x"}')["find"], "x")


class Admission(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        s = self.s = store.Store(tmp.name)
        self.addCleanup(s.close)
        s.upsert_worker("worker", "openai", "worker", est_cost_per_call=1)
        rid = self.rid = s.create_run("Test", max_calls=12, cloud_budget=3)
        with submission.intake(s, "python", "Test", shared_pool=True) as session:
            session.finish("linked", rid)
        self.pools = []
        parent = None
        for name in ("a", "b"):
            tid = s.create_task(rid, name, "goal", parent_id=parent, worker_id="worker")
            parent = tid
            s.set_task_status(tid, store.TASK_RUNNING)
            s.reserve(rid, tid, name, "worker", "solve", 1)
            s.mark_dispatched(name)
            pool = Pool(submission.load(s, rid), dict(attempt=name, task=tid), {}, False)
            self.pools.append(pool)

    def test_compete_rollback_and_release(self):
        for p in self.pools:
            self.assertEqual(p.balance(), 1)
            self.assertTrue(p.start("previous", "workspace"))
            self.assertTrue(p.assess(json.dumps(dict(text="new"))))

        def send(p):
            with p.session.admission():
                return p.admitted() and self.s.next_round(p.role["attempt"], 1)

        with ThreadPoolExecutor(2) as workers:
            results = list(workers.map(send, self.pools))
        self.assertEqual(sum(results), 1)
        winner = self.pools[results.index(True)]
        self.assertEqual(winner.balance(), 0)
        attempt = winner.role["attempt"]
        self.s.bind_turn(attempt, "reserved")
        self.s.cancel_unsent(attempt, 1, False, call="reserved")
        self.assertEqual(winner.balance(), 1)
        self.assertTrue(send(self.pools[results.index(False)]))
        self.assertEqual(self.s.get_run(self.rid)["calls_made"], 3)

    def test_stale_note(self):
        p = self.pools[0]
        p.note(dict(note="old"), None)
        p.meta["current_inputs"] = lambda: False
        p.publish("follow", True)
        self.assertFalse(p.session.events("note"))
