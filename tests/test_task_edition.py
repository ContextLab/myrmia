"""E4 integration with the ordinary Client, independently frozen before translation."""

from dataclasses import replace
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from benchmarks import task_cases as cases
from myrmia import Client, task_logic as logic
from myrmia.task_graph import _chain
from tests.test_task_intent import expected


def docs(case):
    return [("facts", json.dumps([[s, x, k, y]]).encode()) for x, k, s, y in case.edges]


def history(g):
    # Observe the actual persisted order without using the production serializer.
    with g._snapshot():
        return [
            dict(stage=r["role"], **json.loads(r["meta"]))
            for r in g._db.execute("SELECT * FROM graph.entries WHERE kind='proof' ORDER BY seq")
            if r["role"] not in ("originals", "conclusion")
        ]


def move_and_reseal(g, role):
    with g._snapshot(write=True):
        rows = list(g._db.execute("SELECT * FROM graph.entries ORDER BY seq"))
        a, b = [r["seq"] for r in rows if r["kind"] == "proof" and r["role"] in (role, "candidate")]
        for seq, other in [(a, b), (b, a)]:
            r = rows[other - 1]
            g._db.execute(
                "UPDATE graph.entries SET role=?,meta=? WHERE seq=?", (r["role"], r["meta"], seq)
            )
        head = g._initial
        for r in g._db.execute("SELECT * FROM graph.entries ORDER BY seq"):
            head = _chain(head, tuple(r)[:-2], r["raw"])
            g._db.execute("UPDATE graph.entries SET digest=? WHERE seq=?", (head, r["seq"]))
        g._head = head
    g.audit()


class Edition(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.c = Client(d.name)
        self.addCleanup(self.c.close)
        self.case = cases.readings()[1]
        self.text = self.case.wording[0]
        self.mixed = cases.readings()[2].wording[0]

    def stage(self, text, case=None):
        return self.c.stage_query(
            text, docs(case or self.case), project="edition", request_block=11, block_size=5
        )

    def observed(self, g, version, stages):
        rows = history(g)
        self.assertEqual(tuple(r["stage"] for r in rows), stages)
        for i, r in enumerate(rows):
            self.assertEqual(r["input"], list(stages[:i]))
            self.assertEqual(r["version"], version)
            if i < 5:
                self.assertNotIn("Dee", str(r))
                self.assertNotIn("Cal", str(r))
                self.assertNotIn("Ben", str(r))
        return [{k: r[k] for k in ("stage", "input", "version")} for r in rows]

    def test_pending_never_uses_facts_to_select(self):
        text = "Use either edition 1 or edition 2. From Ada follow writing then editing and return every endpoint. For step 1 use edition 1."
        for case in cases.readings()[:2]:
            g = self.stage(text, case)
            spec = g.interpret()
            self.assertIsNone(spec.goal)
            self.assertEqual(spec.status, "ambiguous")
            self.observed(g, 1, cases.ORDER[:5])
            with (
                patch.object(logic, "execute", side_effect=AssertionError),
                self.assertRaisesRegex(ValueError, "ambiguous"),
            ):
                g.evaluate()
            newer = g.revise_query(text + " The selected edition is 2.")
            self.assertEqual(newer.interpret().goal, spec.readings[1])
            self.observed(newer, 2, cases.ORDER[:5])
            with self.assertRaises(ValueError):
                g.interpret()
        with self.assertRaisesRegex(ValueError, "unassigned"):
            self.stage(self.text + ". Except Fred.").evaluate()

    def test_atomic_revision_no_implicit_change(self):
        g = self.stage(self.text)
        for invalid in (self.text, "", 123, "\udfff"):
            with self.assertRaises(ValueError):
                g.revise_query(invalid)
            self.assertEqual(g.interpret().goal, expected(*self.case.goal))
        with (
            patch.object(type(g), "_put", side_effect=RuntimeError),
            self.assertRaises(RuntimeError),
        ):
            g.revise_query(self.mixed)
        self.assertEqual(self.c.complete_reader.task_runs(project="edition"), [g.id])
        self.assertEqual(g.interpret().goal, expected(*self.case.goal))

    def test_kernel_failure_never_publishes(self):
        g = self.stage(self.text)

        def fail(*args, **kwargs):
            self.observed(g, 1, cases.ORDER[:5])
            with self.assertRaises(ValueError):
                g.verified_result()
            raise RuntimeError("no checker")

        with (
            patch.object(logic, "_kernel", side_effect=fail),
            self.assertRaisesRegex(RuntimeError, "no checker"),
        ):
            g.evaluate(install=False)
        self.observed(g, 1, cases.ORDER[:5])
        self.assertFalse(g.page(g.root, role="result").edges)

    @unittest.skipUnless(os.getenv("MYRMIA_TEST_LEAN"), "pinned offline checker")
    def test_both_readings_both_worlds_both_phrasings(self):
        for case in cases.readings()[:2]:
            mixed = self.stage(self.mixed, case)
            other = mixed.evaluate(install=False)
            self.assertEqual(other.answer, cases.relation(cases.readings()[2].goal, case.edges))
            alternate = mixed.proof(install=False)
            self.assertTrue(mixed.check_proof(alternate, install=False))
            for text in case.wording:
                g = self.stage(text, case)
                self.assertEqual(g.interpret().goal, expected(*case.goal))
                self.observed(g, 1, cases.ORDER[:5])
                with self.assertRaises(ValueError):
                    g.evaluate(other.plan, install=False)
                result = g.evaluate(install=False)
                self.assertEqual(result.answer, case.targets)
                self.assertEqual(result.answer == other.answer, case == cases.readings()[0])
                cert = g.proof(install=False)
                self.assertIn("theorem delivered", cert.source)
                self.assertIn("theorem interpreted", cert.source)
                self.assertTrue(g.check_proof(cert, install=False))
                with self.assertRaises(ValueError):
                    g.check_proof(alternate, install=False)
                with self.assertRaises(ValueError):
                    g.check_proof(
                        replace(cert, source=cert.source + "\naxiom extra : False"), install=False
                    )
                with self.assertRaises(ValueError):
                    g.check(other)
                cases.audit_history(self.observed(g, 1, cases.ORDER))

    @unittest.skipUnless(os.getenv("MYRMIA_TEST_LEAN"), "pinned offline checker")
    def test_independent_revision(self):
        g = self.stage(self.text)
        old = g.evaluate(install=False)
        past = g.proof(install=False)
        result = g.page(g.root, role="result").edges[0].target
        rows = self.observed(g, 1, cases.ORDER)
        also = self.c.task_graph(g.id, project="edition")
        current = g.revise_query(self.mixed)
        self.observed(current, 2, cases.ORDER[:5])
        for fn in (
            g.verified_result,
            also.verified_result,
            lambda: also.get(result),
            lambda: g.revise_query(self.text),
            lambda: self.c.task_graph(g.id, project="edition"),
        ):
            with self.assertRaises(ValueError):
                fn()
        self.assertEqual(self.c.complete_reader.task_runs(project="edition"), [current.id])
        with self.assertRaises(ValueError):
            current.check(old)
        fresh = current.evaluate(install=False)
        self.assertEqual(fresh.answer, ("Dee",))
        with self.assertRaises(ValueError):
            current.check_proof(past, install=False)
        cases.audit_history(rows + self.observed(current, 2, cases.ORDER))
        resumed = self.c.task_graph(current.id, project="edition")
        self.assertEqual(resumed.verified_result(), fresh)
        self.assertEqual(resumed.evaluate(install=False), fresh)
        last = resumed.revise_query(
            "Start at Ada. Use either edition 2 or edition 3. For step 1 use edition 1. Follow writing then editing and return every endpoint. The selected edition is 2."
        )
        self.assertEqual(last.evaluate(install=False).answer, ("Dee",))
        self.observed(last, 3, cases.ORDER)

    @unittest.skipUnless(os.getenv("MYRMIA_TEST_LEAN"), "pinned offline checker")
    def test_long_with_distant_override(self):
        text = (
            "For step 2 use edition 2. "
            + "Use edition 1. " * 3200
            + "Start at Ada. Follow writing then editing and return every endpoint."
        )
        g = self.c.stage_query(text, docs(self.case), project="long", request_block=512)
        self.assertEqual(len(g.interpret().clauses), 3203)
        self.assertEqual(g.evaluate(install=False).answer, ("Dee",))
        self.assertEqual(g.verified_result().answer, ("Dee",))

    @unittest.skipUnless(os.getenv("MYRMIA_TEST_LEAN"), "pinned offline checker")
    def test_scope_mutation_same_seal(self):
        from myrmia import task_edition, task_translation
        from myrmia.task_intent import discover

        for case in cases.readings()[:2]:
            g = self.stage(self.text, case)
            desc, raw, pages, key, _ = task_edition._inputs(g)
            wrong = discover([self.mixed.encode()])
            other = logic.execute(wrong.goal, pages, context=key)
            alternate = task_translation.certificate(self.mixed.encode(), wrong, pages, other, key)
            task_edition._kernel(alternate, False)
            result = g.evaluate(install=False)
            self.assertEqual(other.seal, result.seal)
            with self.assertRaises(ValueError):
                g.check_proof(alternate, install=False)
            with self.assertRaises(ValueError):
                g.check(other)
            # Try to certify the same real declarations against a substituted goal.
            corrupt = task_translation.certificate(
                raw, replace(desc.spec, goal=wrong.goal), pages, other, key
            )
            with self.assertRaisesRegex(ValueError, "Kernel rejected"):
                task_edition._kernel(corrupt, False)

    @unittest.skipUnless(os.getenv("MYRMIA_TEST_LEAN"), "pinned offline checker")
    def test_resealed_early_candidate(self):
        for revision in (False, True):
            for role in cases.ORDER[:5]:
                with self.subTest(revision=revision, role=role):
                    g = self.stage(self.text)
                    if revision:
                        g = g.revise_query(self.mixed)
                    good = g.evaluate(install=False)
                    move_and_reseal(g, role)
                    for fn in (g.verified_result, lambda: g.check(good), g.interpret):
                        with self.assertRaises(ValueError):
                            fn()

    def test_inverse_rejects_changed_tokens(self):
        from myrmia import task_translation
        from myrmia.task_intent import discover

        raw = self.text.encode()
        spec = discover([raw])
        clause = spec.clauses[0]
        for args in [
            ("Ada", 1, ("writing then editing",), ()),
            ("Ada", "1", ("writing", "editing"), ()),
            ("Ada", 1, ["writing", "editing"], ()),
        ]:
            bad = replace(spec, clauses=(replace(clause, args=args),))
            with self.assertRaises(ValueError):
                task_translation.declarations(raw, bad)
        for text in [
            "From Ada follow writing in edition 1 and return every endpoint. Use edition 2.",
            "From Ada follow writing and return every endpoint. For step 1 use edition 1. Use either edition 1 or edition 2. The selected edition is 2.",
        ]:
            raw = text.encode()
            spec = discover([raw])
            self.assertEqual(spec.status, "conflict")
            bad = replace(spec, status="defined", goal=expected("Ada", ("writing", 1)))
            with self.assertRaises(ValueError):
                task_translation.declarations(raw, bad)

    def test_revision_during_proof(self):
        g = self.stage(self.text)
        other = self.c.task_graph(g.id, project="edition")
        children = []

        def interrupt(*args, **kwargs):
            children.append(other.revise_query(self.mixed))

        with (
            patch.object(logic, "_kernel", side_effect=interrupt),
            self.assertRaisesRegex(ValueError, "superseded"),
        ):
            g.evaluate(install=False)
        (child,) = children
        self.observed(child, 2, cases.ORDER[:5])
        self.assertFalse(child.page(child.root, role="result").edges)

    @unittest.skipUnless(os.getenv("MYRMIA_TEST_LEAN"), "pinned offline checker")
    def test_alternate_plan_idempotence(self):
        text = (
            "In edition 1, from Ada follow writing then editing then next and return every endpoint"
        )
        goal = expected("Ada", ("writing", 1), ("editing", 1), ("next", 1))
        pages = docs(self.case) + [("last", b'[[1,"Cal","next","Dee"]]')]
        for request in (text, goal):
            with self.subTest(request=request):
                g = self.c.stage_query(request, pages, project="plan")
                chosen = logic.plan(goal, "left")
                self.assertNotEqual(chosen, logic.plan(goal))
                saved = g.evaluate(chosen, install=False)
                self.assertEqual(saved.answer, ("Dee",))
                reopened = self.c.task_graph(g.id, project="plan")
                with patch.object(logic, "_kernel", side_effect=AssertionError):
                    self.assertEqual(reopened.evaluate(install=False), saved)
                    with self.assertRaises(ValueError):
                        reopened.evaluate(logic.plan(goal), install=False)
