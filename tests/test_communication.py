"""Check actual messages, error causes and first outcomes through Client."""

import unittest
from unittest.mock import patch
from myrmia import communication, diagnostics, PromptError
from tests import test_evidence_recovery as evidence, test_tree_planning as tree
from tests.test_shared_pool import GOOD, LOOK, READ
from tests.test_tree_planning import rows


def prompt_at(trace, index):
    return rows(trace, "send")[index]["payload"]["messages"][-1]["content"]


class Communication(unittest.TestCase):
    def submit(self, answers, *, plan=False, **options):
        return tree.TreePlanning.submit(
            self, answers, plan=plan, enabled=False, shared_pool=True, execute=True, **options
        )

    def test_roles_and_evidence(self):
        t = self.submit([tree.DRAFT] + GOOD, plan=True)
        self.assertEqual(t["request"]["options"]["communication_version"], 4)
        self.assertIn("one JSON draft only", prompt_at(t, 0))
        self.assertIn("not seen in this passage", prompt_at(t, 1))
        self.assertIn("MYRMIA", prompt_at(t, 1))
        self.assertIn("LOOKUP", prompt_at(t, 1))
        self.assertIn("Merge the supplied evidence", prompt_at(t, 3))
        self.assertIn("deliverable format", prompt_at(t, -2))
        self.assertIn("punctuation and Markdown", prompt_at(t, -1))
        self.assertNotIn("Reply only MYRMIA", prompt_at(t, 1))
        self.assertIn(tree.QUESTION, prompt_at(t, 1))
        self.assertIn("BX-40 Blue 15 units.", prompt_at(t, 1))

    def test_authorized_lookup_and_read(self):
        t = self.submit([LOOK, READ] + GOOD)
        self.assertEqual(t["outcome"], "completed")
        self.assertIn("BX-40", prompt_at(t, 1))
        self.assertIn("BX-40", prompt_at(t, 2))
        self.assertEqual(len(rows(t, "send")), 13)

    def test_feedback(self):
        for reply, expected in [
            ('{"note":"partial"}', "identifier — facts"),
            (tree.LIST + "\nSummary", "Invalid operation"),
            ('MYRMIA {"read":0,"find":"absent"}', "No new evidence"),
        ]:
            with self.subTest(reply=reply):
                t = self.submit([reply] + GOOD)
                self.assertEqual(t["outcome"], "completed")
                self.assertEqual(rows(t, "receive")[0]["content"], reply)
                self.assertIn(expected, prompt_at(t, 1))
                self.assertIn("not seen in this passage", prompt_at(t, 1))
                self.assertFalse(rows(t, "note"))
                self.assertEqual(len(rows(t, "send")), 12)

    def test_exact_verification(self):
        table = "| Item | Count |\n| --- | --- |\n| Blue | 15 |\n| Orange | 31 |"
        wrong = 'PASS "**Blue | 15 |**" "Orange | 31"'
        exact = 'PASS "Blue | 15 |" "Orange | 31"'
        self.assertEqual(self.submit(GOOD[:-2] + [table, exact], n=11)["outcome"], "completed")
        for n, last, expected in [
            (11, None, "failed"),
            (12, exact, "completed"),
            (12, 'PASS "Blue | 16 |" "Orange | 31"', "failed"),
        ]:
            t = self.submit(GOOD[:-2] + [table, wrong] + ([last] if last else []), n=n)
            self.assertEqual(t["outcome"], expected)
            self.assertEqual(len(rows(t, "send")), n)
            self.assertEqual(rows(t, "receive")[10]["content"], wrong)
            if last:
                self.assertEqual(rows(t, "send")[-1]["review_of"], rows(t, "send")[10]["call"])

    def test_guided_correction(self):
        for bad, next_turn, expected in [
            ('MYRMIA {"query":"Blue"}', LOOK, "Wrong tool prefix"),
            ('MYRMIA {"action":"list"}', tree.LIST, 'MYRMIA {"list":0}'),
        ]:
            t = self.submit([bad, next_turn] + GOOD)
            self.assertEqual(t["outcome"], "completed")
            self.assertIn(expected, prompt_at(t, 1))
            self.assertIn("error", rows(t, "workspace")[0]["result"])
            self.assertEqual(len(rows(t, "send")), 13)
        self.assertFalse(communication.wrong_form({"query": "Blue"}, False, True))

    def test_retained_v2(self):
        from myrmia import submission

        original = submission.intake

        def previous(store, origin, goal, **options):
            options["communication_version"] = 2
            return original(store, origin, goal, **options)

        with patch.object(submission, "intake", previous):
            t = self.submit(['MYRMIA {"query":"Blue"}'] + GOOD)
        self.assertIn(communication.SUMMARY, prompt_at(t, 0))
        self.assertIn("Invalid operation", prompt_at(t, 1))
        self.assertNotIn("Wrong tool prefix", prompt_at(t, 1))

    def test_planner_matches(self):
        draft = tree.DRAFT.replace("Check updates.", "Check BX-40 and AX-95. Check updates.")
        goal = tree.QUESTION + " <source> AX-95 </source>"
        t = self.submit([draft] + GOOD, plan=True, goal=goal)
        message = prompt_at(t, 1)
        self.assertIn(goal, message)
        self.assertIn("Tentative planner matches in the supplied text: BX-40.", message)
        self.assertNotIn("AX-95", message.split("Tentative planner matches")[-1])
        for i in (3, 4, 7, 9):
            self.assertNotIn("Tentative planner matches", prompt_at(t, i))
        self.assertEqual(
            communication.planner_matches("BX-40", "BX-40 BX-401 ABX-40 BX-40-2 BX-40"), ""
        )
        self.assertIn("BX-40", communication.planner_matches("BX-40", "<source> BX-40 </source>"))
        ids = " ".join(f"AA-{i}" for i in range(10, 20))
        self.assertNotIn("AA-18", communication.planner_matches(ids, " " + ids + " "))

    def test_planner_matches_yield_to_lookup(self):
        draft = tree.DRAFT.replace("Check updates.", "Check BX-40. Check updates.")
        for window, allowance in [(16200, 341), (16400, 512)]:
            with (
                self.subTest(window=window),
                patch("myrmia.documents.active_window", return_value=window),
            ):
                t = self.submit([draft, LOOK] + GOOD, plan=True)
                self.assertEqual(t["outcome"], "completed")
                first = prompt_at(t, 1)
                self.assertIn("Tentative planner matches", first)
                payload = rows(t, "send")[2]["payload"]
                self.assertEqual(payload["max_tokens"], allowance)
                follow = payload["messages"]
                self.assertEqual(
                    follow[-3]["content"], first.split("\nTentative planner matches")[0]
                )
                self.assertEqual(follow[-2]["content"], LOOK)
                self.assertIn("BX-40", follow[-1]["content"])

    def test_exclusions(self):
        from unittest.mock import Mock

        session = Mock(request={"options": {}})
        session.source_version.return_value = 0
        session.current_source_events.return_value = [dict(data=dict(instructions="BX-40"))]

        def hint(selection=None, notes=()):
            return communication.passage_hint(session, " BX-40 ", selection, notes)

        self.assertTrue(hint())
        self.assertFalse(hint({0}))
        self.assertFalse(hint(notes=["Changed"]))
        session.source_version.return_value = 2
        self.assertFalse(hint())

    def test_unversioned_queue(self):
        from myrmia import submission

        original = submission.intake

        def previous(store, origin, goal, **options):
            options.pop("communication_version")
            return original(store, origin, goal, **options)

        with patch.object(submission, "intake", previous):
            t = self.submit(GOOD)
        self.assertIn("Reply only MYRMIA", prompt_at(t, 0))
        self.assertNotIn(communication.SUMMARY, prompt_at(t, 0))


class Causes(unittest.TestCase):
    def setUp(self):
        evidence.Review.setUp(self)

    def test_terminal_dependency(self):
        miss = 'MYRMIA {"read":0,"find":"absent"}'
        for replies, cause in [
            (['{"note":"partial"}'] * 2, "protocol"),
            ([miss, miss], "retrieval"),
            ([tree.LIST, READ], "resource"),
        ]:
            with self.subTest(cause=cause):
                self.post.side_effect = [evidence.response(x) for x in replies]
                with self.assertRaises(PromptError) as caught:
                    self.c.ask(
                        tree.QUESTION,
                        worker=self.worker,
                        files=tree.FILES,
                        plan=False,
                        sole_model=True,
                        shared_pool=True,
                        max_calls=12 if cause == "resource" else 16,
                    )
                e = caught.exception
                self.assertEqual(e.category, cause, str(e))
                self.assertTrue(e.task_id.endswith(":doc-000001"))
                self.assertTrue(e.hint)
                self.assertIn(e.run_id, str(e))

    def test_terminal_verifier(self):
        for response, kind in [
            ('PASS "Missing"', "verification"),
            (dict(evidence.response("PASS"), model="other"), "provider"),
            ({"choices": []}, "provider"),
            ({"choices": [{}]}, "provider"),
        ]:
            self.post.side_effect = [
                evidence.response(evidence.ANSWER),
                evidence.response(response) if isinstance(response, str) else response,
            ]
            with self.assertRaises(PromptError) as caught:
                self.c.ask(
                    "Summarize the inventory.",
                    worker=self.worker,
                    plan=False,
                    sole_model=True,
                    shared_pool=True,
                    max_calls=2,
                )
            self.assertEqual(caught.exception.category, kind, str(caught.exception))

    def test_specific_cause(self):
        previous = dict(id="old", status="done", error="TimeoutError: earlier")
        reason = "verifier verdict unclear: HTTP 400: rejected"
        tasks = [previous, dict(id="root", status="blocked", error=reason)]
        self.assertEqual(diagnostics.explain(reason, tasks)[:2], ("verification", "root"))
        self.assertEqual(diagnostics.explain("Deadline exceeded", tasks)[0], "resource")
        self.assertEqual(
            diagnostics.explain("verifier failed: HTTP 503: unavailable", [])[0], "provider"
        )
        self.assertEqual(diagnostics.explain("Unexpected evidence: HTTP 503", [])[0], "unknown")
