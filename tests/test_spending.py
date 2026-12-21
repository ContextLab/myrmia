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

    def test_transaction_rolls_back_offers(self):
        self.s.offer_lookups("work", self.rid, 2)
        original = self.s._lookup_offers.copy()
        self.assertGreater(original["work"][1], 0)
        with self.assertRaises(RuntimeError):
            with self.s.atomic():
                self.assertTrue(self.s.next_round("work", 1, lookup=True))
                raise RuntimeError("rollback")
        self.assertEqual(self.s._lookup_offers, original)
        self.assertTrue(self.s.next_round("work", 1, lookup=True))
        self.s.bind_turn("work", "turn-two")
        self.assertTrue(self.s.cancel_unsent("work", 1, False, call="turn-two"))
        self.assertEqual(self.s._lookup_offers, original)

    def test_reserved_charge_consumes_hold_once(self):
        self.s.reserve(self.rid, self.tid, "another", "worker", "solve", 1)
        self.assertTrue(self.s.charge("another", 1))
        self.assertFalse(self.s.charge("another", 1))
        run = self.s.get_run(self.rid)
        self.assertEqual((run["calls_reserved"], run["calls_made"]), (2, 2))

    def test_invalid_nested_charge_cannot_dispatch(self):
        self.s.reserve(self.rid, self.tid, "other", "worker", "solve", 0)
        with self.s.atomic():
            with self.assertRaises(ValueError):
                self.s.charge("other", float("nan"))
        self.assertEqual(self.s.get_run(self.rid)["calls_made"], 1)
        self.assertTrue(self.s.mark_dispatched("other"))
        self.assertEqual(self.s.get_run(self.rid)["calls_made"], 2)

    def test_malformed_classifier(self):
        from contextlib import nullcontext
        from myrmia import openjev, submission

        with submission.intake(self.s, "ask", "question") as session:
            session.limits(4, 600)
            with (
                patch.object(self.s, "transport_slot", create=True, return_value=nullcontext()),
                patch.object(openjev, "_post_json", return_value=[]),
                self.assertRaises(ValueError),
            ):
                openjev._score("Question", ["a", "b"])
            session.unspent("classifier", session.events("send")[0]["data"]["role"])
            self.assertEqual(session.used, 1)
            self.assertEqual(len(session.events("malformed")), 1)

    def test_cancelled_classifier(self):
        from myrmia import admission, openjev, submission
        from contextlib import nullcontext

        def stop(operation, cutoff, remaining, stopped, cancel):
            cancel()
            raise admission.NotSent("cancelled")

        with submission.intake(self.s, "ask", "question") as session:
            session.limits(4, 600)
            with (
                patch.object(self.s, "transport_slot", create=True, return_value=nullcontext()),
                patch.object(admission, "transmit", stop),
            ):
                with self.assertRaises(admission.NotSent):
                    openjev._score("Question", ["a", "b"])
            self.assertEqual(session.used, 0)
            send = session.events("send")[0]["data"]
            self.assertEqual(send["balance"]["dispatched"], 1)
            self.assertIn("source_version", send)
            self.assertEqual(session.trace()["balance"]["cancelled"], 1)

    def test_old_settled_without_dispatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = store.Store(tmp)
            rid = s.create_run("Job", max_calls=2)
            tid = s.create_task(rid, "task", "goal")
            s.reserve(rid, tid, "old", "worker", "solve", 0)
            with s.atomic():
                s._conn.execute("UPDATE attempts SET status='charged',actual_cost=0")
            s.reserve(rid, tid, "legacy-tool", "worker", "tool", 0, needs_call=False)
            with s.atomic():
                s._conn.execute("ALTER TABLE attempts DROP COLUMN needs_call")
            s.close()
            for _ in range(2):
                s = store.Store(tmp)
                try:
                    s.release("legacy-tool")
                    self.assertEqual(s.get_run(rid)["calls_reserved"], 1)
                    self.assertEqual(s.get_run(rid)["calls_made"], 1)
                finally:
                    s.close()

    def test_upgrade_restores_legacy_deficit(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = store.Store(tmp)
            rid = s.create_run("Job", max_calls=1)
            tid = s.create_task(rid, "task", "goal")
            s.reserve(rid, tid, "work", "worker", "solve", 0)
            self.assertTrue(s.mark_dispatched("work"))
            s.charge("work", 0)
            # d10cf16 subtracted one call on release of a non-call reservation.
            with s.atomic():
                s._conn.execute("UPDATE runs SET calls_reserved=0")
            s.close()
            for _ in range(2):
                s = store.Store(tmp)
                try:
                    self.assertEqual(s.get_run(rid)["calls_reserved"], 1)
                    self.assertFalse(s.reserve(rid, tid, "extra", "worker", "solve", 0))
                finally:
                    s.close()

    def test_legacy_direct_charge_and_depleted_hold(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = store.Store(tmp)
            rid = s.create_run("Job", max_calls=1)
            tid = s.create_task(rid, "task", "goal")
            s.reserve(rid, tid, "work", "worker", "solve", 0)
            # A legacy non-call refund also erased the charge's call hold.
            with s.atomic():
                s._conn.execute("UPDATE attempts SET status='charged', actual_cost=0")
                s._conn.execute("UPDATE runs SET calls_reserved=0")
            s.close()
            for _ in range(2):
                s = store.Store(tmp)
                try:
                    r = s.get_run(rid)
                    self.assertEqual((r["calls_made"], r["calls_reserved"]), (1, 1))
                    self.assertFalse(s.reserve(rid, tid, "extra", "worker", "solve", 0))
                finally:
                    s.close()

    def test_old_call_holds(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = store.Store(tmp)
            rid = s.create_run("Job", max_calls=2)
            tid = s.create_task(rid, "task", "goal")
            for name, needs in (("call", True), ("tool", False)):
                s.reserve(rid, tid, name, "worker", "solve", 0, needs_call=needs)
            with s.atomic():
                s._conn.execute("ALTER TABLE attempts DROP COLUMN needs_call")
            s.close()
            s = store.Store(tmp)
            try:
                self.assertFalse(s.mark_dispatched("tool"))
                self.assertTrue(s.release("tool"))
                self.assertEqual(s.get_run(rid)["calls_reserved"], 1)
                self.assertTrue(s.release("call"))
                self.assertEqual(s.get_run(rid)["calls_reserved"], 0)
            finally:
                s.close()

    def test_unpriced_historical_send(self):
        from myrmia.balances import reconcile

        def event(kind, **kw):
            return dict(submission="s", kind=kind, data=kw)

        trace = dict(
            events=[
                event("selected", est_cost_per_call=None),
                event("send", call="first", role=dict(attempt="work")),
            ],
            run=self.s.get_run(self.rid),
        )
        b = reconcile(trace)
        self.assertTrue(b["price_unknown"])
        self.assertIsNone(b["charged"])
        self.assertIsNone(b["remaining"])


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
        self.assertEqual(t["balance"]["linked_turns"], 4)
        from copy import deepcopy
        from myrmia.balances import reconcile

        for fault in ("attempt", "ordinal", "receipt", "settlement"):
            copy = deepcopy(t)
            send = next(e["data"] for e in copy["events"] if e["kind"] == "send")
            if fault == "attempt":
                send["role"]["attempt"] = "missing"
            elif fault == "ordinal":
                send["turn"] = 99
            elif fault == "receipt":
                copy["events"].append(next(e for e in copy["events"] if e["kind"] == "receive"))
            else:
                copy["run_events"] = [e for e in copy["run_events"] if e["type"] != "charge"]
            self.assertTrue(reconcile(copy)["discrepancies"], fault)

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
        probes = []
        from myrmia import documents

        for observer in (False, True):
            self.post.reset_mock()
            documents._get_json.reset_mock()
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
            probes.append(documents._get_json.call_count)
            payloads.append([c.args[1] for c in self.post.call_args_list])
        self.assertEqual(probes[0], probes[1])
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

    def test_explicit_workflow_and_refunds(self):
        from myrmia.submission import load

        self.window()
        for prompt, check in [
            ("First make a plan and delegate to two workers. What is 5 plus 7?", None),
            ("Use web search to check today's price.", None),
            ("How many books are listed in inventory.csv?", None),
            ("What is 5 plus 7? Have two writers solve it, then combine the answers.", None),
            ("What is five plus seven? Use GPT-4o to verify the sum.", None),
            ("What is 5 plus 7? Call the read_file function first.", None),
            ("Use a separate LLM to verify it before answering. What is 5 plus 7?", None),
            ("Break the problem into two sub-tasks before answering. What is 5 plus 7?", None),
            ("Use Myrmia's planner before answering. What is 5 plus 7?", None),
            ("What is 5 plus 7? Use the scratchpad to record your result first.", None),
            ("What is 5 plus 7?", "Produce a work order first."),
            (
                "Ask two reviewers to each draft a response, then combine their findings. What is 5 plus 7?",
                None,
            ),
            ("Have two children each solve this separately. What is 5 plus 7?", None),
            ("Consult Wikipedia before you answer. What is the capital of France?", None),
            ("Use a calculator to double-check. What is 5 plus 7?", None),
            ("What is five plus seven?", "Use a separate tool for the check."),
        ]:
            self.post.side_effect = [
                dict(reply(x), model="local")
                for x in ['{"title":"Task","subtasks":[]}', "12", 'PASS "12"']
            ]
            try:
                self.client.ask(
                    prompt,
                    check=check,
                    worker=self.worker,
                    sole_model=True,
                    max_calls=4,
                    preserve_recheck=True,
                )
            except ValueError:
                pass
            sub = load(self.client._store, self.client.submissions()[0]["id"])
            self.assertFalse(sub.events("draft_choice")[0]["data"]["eligible"])
            first = sub.events("send")[0]["data"]
            self.assertEqual(first["role"]["kind"], "draft")
            sub.unspent(first["call"], first["role"])
            sub.unspent("invented", first["role"])
            self.assertEqual(sub.used, 1)
            self.assertEqual(sub.events("not_sent"), [])

    def test_adapter_bound_with_room_on_clock(self):
        self.window()
        profile = {
            op: dict(conservative=seconds, expected=seconds)
            for op, seconds in [("draft", 1), ("solve", 2), ("verify", 2), ("repair", 620)]
        }
        self.post.side_effect = [
            dict(reply(x), model="local")
            for x in ['{"title":"Desk","subtasks":[]}', "Oak", 'PASS "Oak"']
        ]
        with patch("myrmia.allocation.samples", return_value=profile):
            self.client.ask(
                "The desk is oak. What is it made of?",
                worker=self.worker,
                sole_model=True,
                deadline="20m",
                max_calls=4,
                preserve_recheck=True,
            )
        t = self.client.trace(self.client.submissions()[0]["id"])
        choice = next(e["data"] for e in t["events"] if e["kind"] == "draft_choice")
        self.assertIn("per-call", choice["reason"])
        self.assertFalse(choice["skip"])

    def test_malformed_response_consumes_its_call(self):
        from myrmia.submission import load
        from myrmia.prompt import PromptError

        for plan in (False, True):
            self.post.side_effect = [
                {"model": "local", "choices": []},
                dict(reply("12"), model="local"),
                dict(reply('PASS "12"'), model="local"),
            ]
            try:
                self.client.ask(
                    "What is 5 plus 7?", plan=plan, worker=self.worker, sole_model=True, max_calls=4
                )
            except (ValueError, PromptError):
                pass
            sub = load(self.client._store, self.client.submissions()[0]["id"])
            first = sub.events("send")[0]["data"]
            self.assertEqual(sub.events("malformed")[0]["data"]["call"], first["call"])
            sub.unspent(first["call"], first["role"])
            t = sub.trace()
            self.assertFalse(t["balance"]["discrepancies"])
            if plan:
                self.assertEqual(t["balance"]["planning"], 1)
            else:
                self.assertEqual(t["transport_turns"][0]["state"], "spent")
