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
        self.assertEqual(t["request"]["options"]["communication_version"], 2)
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
