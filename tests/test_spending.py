"""Resource conservation and the optional planning comparison through ordinary entry."""

import itertools
import tempfile
import unittest
from unittest.mock import patch

from myrmia import resources, store
from tests.test_answer_checks import LinkedChat
from tests.test_models import reply


class CallAccounting(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s = store.Store(tmp.name)
        self.addCleanup(self.s.close)
        self.rid = self.s.create_run("Job", max_calls=4, cloud_budget=4)
        self.tid = self.s.create_task(self.rid, "task", "goal")
        self.s.set_task_status(self.tid, store.TASK_RUNNING)
        self.s.reserve(self.rid, self.tid, "work", "worker", "solve", 1)
        self.s.mark_dispatched("work")

    def test_unpriced_turn(self):
        for value in (-1, None, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                self.s.next_round("work", value)
        self.assertEqual(self.s.get_run(self.rid)["calls_reserved"], 1)

    def test_cannot_cancel_continuation_twice(self):
        self.s.next_round("work", 1)
        self.s.bind_turn("work", "second")
        for _ in range(2):
            self.s.cancel_unsent("work", 1, False, call="second")
        self.s.next_round("work", 1)
        self.s.cancel_unsent("work", 1, False, call="second")
        run = self.s.get_run(self.rid)
        self.assertEqual(
            (run["calls_reserved"], run["calls_made"], run["budget_reserved"]), (2, 2, 2)
        )

    def test_protect_review_from_stale_refund(self):
        self.s.bind_turn("work", "first")
        self.s.reserve(self.rid, self.tid, "check", "worker", "verify", 1)
        self.assertFalse(self.s.cancel_unsent("work", 2, False, call="invented"))
        self.assertFalse(self.s.cancel_unsent("work", 2, True, call="first"))
        self.s.close_turn("work", "first")
        self.assertFalse(self.s.cancel_unsent("work", 1, True, call="first"))
        run = self.s.get_run(self.rid)
        self.assertEqual(
            (run["calls_reserved"], run["calls_made"], run["budget_reserved"]), (2, 1, 2)
        )

    def test_unlimited_unknown(self):
        from myrmia.balances import balance

        self.assertFalse(self.s.reserve(self.rid, self.tid, "u", "worker", "verify", None))
        rid = self.s.create_run("browser", cloud_budget=None)
        tid = self.s.create_task(rid, "browser", "review page")
        self.s.set_task_status(tid, store.TASK_CHECKING)
        self.assertTrue(self.s.reserve(rid, tid, "u", "worker", "verify", None))
        self.s.mark_dispatched("u")
        self.s.bind_turn("u", "unknown")
        self.assertIsNone(balance(self.s.get_run(rid))["charged"])
        self.assertTrue(self.s.cancel_unsent("u", None, True, call="unknown"))
        self.assertEqual(self.s.get_run(rid)["unpriced"], 0)

    def test_missing_settlement(self):
        self.s.charge("work", None)
        self.assertEqual(self.s.get_run(self.rid)["budget_charged"], 1)

    def test_crash_on_charge(self):
        with patch.object(self.s, "log_event", side_effect=RuntimeError("interrupted")):
            with self.assertRaises(RuntimeError):
                self.s.charge("work", 1)
        self.assertTrue(self.s.charge("work", 1))
        self.assertFalse(self.s.charge("work", 1))

    def test_no_call_reservation_release(self):
        self.s.reserve(self.rid, self.tid, "other", "worker", "tool", 0, needs_call=False)
        self.s.release("other")
        self.assertEqual(self.s.get_run(self.rid)["calls_reserved"], 1)


class Schedules(unittest.TestCase):
    def test_tiny_oracle(self):
        for weights in itertools.combinations_with_replacement(range(1, 5), 5):
            best = min(
                max(sum(a), sum(weights) - sum(a))
                for n in range(3)
                for a in itertools.combinations(weights, n)
            )
            steps = [resources.Step(str(i), n) for i, n in enumerate(weights)]
            self.assertEqual(resources.schedule(steps, 2, best, search=500).finish, best)
            self.assertNotEqual(resources.schedule(steps, 2, best - 1).status, "fits")

    def test_cycles(self):
        with self.assertRaisesRegex(ValueError, "cycle"):
            resources.schedule([resources.Step("a", 1, ("b",)), resources.Step("b", 1, ("a",))])


class Spending(LinkedChat):
    def window(self):
        p = patch(
            "myrmia.documents._get_json",
            return_value={"model_alias": "local", "default_generation_settings": {"n_ctx": 32768}},
        )
        p.start()
        self.addCleanup(p.stop)

    def test_repair_pair(self):
        self.window()
        self.post.side_effect = [
            dict(reply(x), model="local")
            for x in ["**12**", 'PASS "12"', "12", 'PASS\n1 FIXED "12"']
        ]
        answer = self.client.ask(
            "What is 5 plus 7? Return just the number.",
            worker=self.worker,
            sole_model=True,
            max_calls=4,
            preserve_recheck=True,
        )
        self.assertEqual(answer, "12")
        t = self.client.trace(self.client.submissions()[0]["id"])
        self.assertEqual(t["balance"]["discrepancies"], [])
        self.assertEqual(t["balance"]["uncommitted"], 0)
        self.assertEqual(
            [e["data"]["role"]["kind"] for e in t["events"] if e["kind"] == "send"],
            ["solve", "verify", "repair", "verify"],
        )

    def test_unknown_window(self):
        self.post.side_effect = [
            dict(reply(x), model="local")
            for x in ['{"title":"Desk","subtasks":[]}', "Oak", 'PASS "Oak"']
        ]
        self.client.ask(
            "The desk is oak. What is it made of?",
            worker=self.worker,
            sole_model=True,
            max_calls=4,
            preserve_recheck=True,
        )
        trace = self.client.trace(self.client.submissions()[0]["id"])
        self.assertEqual(trace["balance"]["planning"], 1)

    def test_tight_window(self):
        from myrmia import DocumentOptions
        from myrmia.prompt import PromptError

        self.window()
        with self.assertRaises((PromptError, ValueError)):
            self.client.ask(
                "What is this? " + ("context " * 600),
                worker=self.worker,
                sole_model=True,
                max_calls=4,
                preserve_recheck=True,
                documents=DocumentOptions(context=4096),
            )
        trace = self.client.trace(self.client.submissions()[0]["id"])
        choice = next(e["data"] for e in trace["events"] if e["kind"] == "draft_choice")
        self.assertFalse(choice["skip"])
        self.assertEqual(choice["context_window"], 4096)

    def test_decision(self):
        self.window()
        for n, enabled, skip in (
            (4, False, False),
            (4, True, True),
            (3, True, False),
            (16, True, False),
        ):
            with self.subTest(n=n, enabled=enabled):
                with self.client._store.atomic():
                    self.client._store._conn.execute("DELETE FROM service_samples")
                self.post.side_effect = [
                    dict(reply(x), model="local")
                    for x in (
                        ([] if skip else ['{"title":"Desk","subtasks":[]}']) + ["Oak", 'PASS "Oak"']
                    )
                ]
                self.client.ask(
                    "The desk is oak. What is the desk made of?",
                    worker=self.worker,
                    sole_model=True,
                    max_calls=n,
                    preserve_recheck=enabled,
                )
                trace = self.client.trace(self.client.submissions()[0]["id"])
                self.assertEqual(
                    [e["data"]["role"]["kind"] for e in trace["events"] if e["kind"] == "send"],
                    ([] if skip else ["draft"]) + ["solve", "verify"],
                )
                self.assertEqual(trace["balance"]["uncommitted"], n - (2 if skip else 3))

    def test_observation_matches_original(self):
        self.window()
        payloads = []
        for observer in (False, True):
            self.post.reset_mock()
            self.post.side_effect = [
                dict(reply(x), model="local")
                for x in ['{"title":"Desk","subtasks":[]}', "Oak", 'PASS "Oak"']
            ]
            context = patch("myrmia.allocation.draft_choice", return_value=False)
            from contextlib import nullcontext

            with nullcontext() if observer else context:
                answer = self.client.ask(
                    "The desk is oak. What is the desk made of?",
                    worker=self.worker,
                    sole_model=True,
                    max_calls=4,
                )
            self.assertEqual(answer, "Oak")
            payloads.append([c.args[1] for c in self.post.call_args_list])
        self.assertEqual(payloads[0], payloads[1])

    def test_existing_bypass(self):
        self.window()
        self.post.side_effect = [dict(reply(x), model="local") for x in ["Oak", 'PASS "Oak"']]
        self.client.ask(
            "What is the desk made of?",
            files={"desk.txt": "The desk is oak."},
            worker=self.worker,
            sole_model=True,
            max_calls=4,
            preserve_recheck=True,
        )
        trace = self.client.trace(self.client.submissions()[0]["id"])
        self.assertNotIn("draft_choice", [e["kind"] for e in trace["events"]])
        self.assertEqual(trace["balance"]["planning"], 0)

    def test_known_time_shortfall(self):
        self.window()
        profile = {
            op: dict(conservative=seconds, expected=seconds)
            for op, seconds in [("draft", 1), ("solve", 2), ("verify", 2), ("repair", 605)]
        }
        self.post.side_effect = [
            dict(reply(x), model="local")
            for x in ['{"title":"Desk","subtasks":[]}', "Oak", 'PASS "Oak"']
        ]
        with patch("myrmia.allocation.samples", return_value=profile):
            self.client.ask(
                "The desk is oak. What is the desk made of?",
                worker=self.worker,
                sole_model=True,
                max_calls=4,
                preserve_recheck=True,
            )
        trace = self.client.trace(self.client.submissions()[0]["id"])
        choice = next(e["data"] for e in trace["events"] if e["kind"] == "draft_choice")
        self.assertFalse(choice["skip"])
        self.assertGreater(choice["known_service_s"], choice["remaining_s"])
