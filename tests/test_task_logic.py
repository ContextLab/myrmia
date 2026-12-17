"""E2 reference agreement and independent goal, proof and handoff mutations."""

from dataclasses import replace
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from benchmarks import task_cases as cases
from benchmarks import task_projections as projections
from myrmia import Client
from myrmia import task_logic as t


def edge(k, scope=1):
    return ("edge", scope, k)


def via(a, b):
    return ("via", "target", "source", a, b)


def chain(path):
    return ("path", *(edge(k) for k in path))


class Logic(unittest.TestCase):
    def test_lucky_plan_and_actual_dependency(self):
        pages = (((1, 0, 1, 1), (1, 0, 1, 2)), (), ((1, 2, 2, 2), (1, 2, 3, 4)))
        goal = t.Goal(0, chain((1, 2, 3)))
        lucky = t.Goal(0, chain((1, 3)))
        good = t.execute(goal, pages)
        bad = t.execute(lucky, pages)
        original = projections.Query(0, "all", "target", "entity", ((1, 1), (1, 2), (1, 3)))

        def observe(derivation):
            rows = []
            for op, args, kids in derivation.plan.rules:
                if op == "edge":
                    rows.append((op, *args))
                else:
                    self.assertEqual(op, "via")
                    rows.append((("join", *args), *(rows[j] for j in kids)))
            observed = projections.Path(*derivation.plan.contract[:4], rows[-1], derivation.answer)
            projections.path(original, (4,), observed)

        with self.assertRaises(ValueError):
            observe(bad)
        self.assertEqual(good.answer, bad.answer)
        self.assertEqual(good.answer, (4,))
        self.assertTrue(t.verify(goal, pages, good))
        with self.assertRaises(ValueError):
            t.verify(goal, pages, bad)
        for other in [
            lucky,
            replace(goal, unit="hours"),
            replace(goal, binder="other"),
            replace(goal, mode="ordered"),
            replace(goal, start=2),
        ]:
            with self.assertRaises(ValueError):
                t.verify(goal, pages, replace(good, plan=t.plan(other)))
        with self.assertRaises(ValueError):
            t.verify(goal, pages, replace(good, answer=()))
        for style in ("left", "right", "balanced"):
            p = t.plan(goal, style)
            actual = t.execute(goal, pages, p)
            observe(actual)
            self.assertTrue(t.verify(goal, pages, actual))
            for i, step in enumerate(actual.steps):
                changed = replace(step, values=step.values + (999,))
                with self.assertRaises(ValueError):
                    t.verify(
                        goal,
                        pages,
                        replace(
                            actual, steps=actual.steps[:i] + (changed,) + actual.steps[i + 1 :]
                        ),
                    )
            last = actual.steps[-1]
            with self.assertRaises(ValueError):
                t.verify(
                    goal,
                    pages,
                    replace(
                        actual,
                        steps=actual.steps[:-1] + (replace(last, parents=last.parents[::-1]),),
                    ),
                )
        self.assertNotEqual(t.plan(goal, "left"), t.plan(goal, "right"))
        for term in [
            via(edge(1), via(edge(2, 2), edge(3))),
            ("via", "source", "target", edge(1), edge(2)),
            chain((3, 2, 1)),
            ("both", edge(1), edge(3)),
            ("edge", True, 1),
        ]:
            with self.assertRaises(ValueError):
                t.execute(goal, pages, t.plan(replace(goal, relation=term)))
        with self.assertRaises(ValueError):
            t.verify(goal, tuple(reversed(pages)), good)

    def test_branch_boundaries(self):
        for op in ("union", "both"):
            a, b, c = map(edge, (1, 2, 3))
            goal = t.Goal(0, (op, via(a, b), c))
            wrong = t.Goal(0, (op, a, via(b, c)))
            with self.assertRaises(ValueError):
                t.validate(goal, t.plan(wrong))

    def test_all_worlds_and_partitions(self):
        count = 0
        for facts, start, paths, targets in cases.graph_cases():
            world = tuple((1, *f) for f in facts)
            exprs = tuple(chain(p) for p in paths)
            term = exprs[0] if len(exprs) == 1 else ("both", *exprs)
            goal = t.Goal(start, term)
            shuffled = cases.permute(world, "E2", count // 24)
            for pages in [
                (world,),
                tuple((f,) for f in world),
                (world[::-1],),
                ((), shuffled[:2], (), shuffled[2:], ()),
            ]:
                answer = t.execute(goal, pages)
                self.assertEqual(answer.answer, targets)
                self.assertTrue(t.verify(goal, pages, answer))
            count += 1
        self.assertEqual(count, 6144)

    def test_typed_operators(self):
        data = (
            (
                (1, "A", 1, "c"),
                (1, "A", 1, "b"),
                (1, "A", 1, "c"),
                (1, "B", 1, "a"),
                (2, "A", 1, "a"),
                (1, "A", 2, "d"),
            ),
        )
        goal = t.Goal("A", edge(1))
        domain = ("A", "B")
        checks = [
            (goal, ("b", "c")),
            (replace(goal, relation=("union", edge(1), edge(2))), ("b", "c", "d")),
            (replace(goal, relation=("filter", ("b",), edge(1))), ("b",)),
            (replace(goal, mode="ordered"), ("c", "b", "c")),
            (replace(goal, mode="count"), 3),
            (replace(goal, mode="every_some", domain=domain), True),
            (replace(goal, mode="some_every", domain=domain), False),
            (replace(goal, mode="maximum", scores=(("b", 9), ("c", 9))), (9, ("b", "c"))),
            (replace(goal, mode="rank", scores=(("b", 5), ("c", 9))), ("c", "b")),
            (replace(goal, start="D", mode="maximum"), None),
        ]
        for query, expected in checks:
            answer = t.execute(query, data)
            self.assertEqual(answer.answer, expected)
            self.assertTrue(t.verify(query, data, answer))
        for bad in [
            replace(goal, mode="maximum"),
            replace(goal, mode="rank", scores=(("c", True),)),
            replace(goal, mode="some_every"),
            replace(goal, start=True),
        ]:
            with self.assertRaises(ValueError):
                t.execute(bad, data)
        mixed = (((1, 1, 1, 2), (1, "1", 1, 3)),)
        self.assertEqual(t.execute(t.Goal(1, edge(1)), mixed).answer, (2,))

    def test_frozen_finite_oracle(self):
        domain = ("A", "B")
        occurrences = (("A", "b", 9), ("A", "a", 8), ("B", "a", 9), ("A", "b", 9))
        for rows in (occurrences, occurrences[::-1], (occurrences[0], occurrences[2]), ()):
            facts = []
            for i, (person, target, _) in enumerate(rows):
                facts.extend(
                    [
                        (1, person, "name", target),
                        (1, "root", person, target),
                        (1, "root", "ordered", target),
                        (1, "root", "id", i),
                    ]
                )
            pages = tuple((f,) for f in facts)

            def query(relation, mode="all", **options):
                goal = t.Goal("root", relation, mode, **options)
                result = t.execute(goal, pages)
                self.assertTrue(t.verify(goal, pages, result))
                return result.answer

            projections.finite(
                domain,
                rows,
                dict(
                    union=query(("union", edge("A"), edge("B"))),
                    intersection=query(("both", edge("A"), edge("B"))),
                    every_some=query(edge("name"), "every_some", domain=domain),
                    some_every=query(edge("name"), "some_every", domain=domain),
                    ordered=query(edge("ordered"), "ordered"),
                    maximum=query(
                        edge("id"), "maximum", scores=tuple((i, r[2]) for i, r in enumerate(rows))
                    ),
                ),
            )

    def test_conflicting_evidence_and_altered_obligations(self):
        data = (
            (
                (1, "A", "status", "yes"),
                (1, "A", "status", "no"),
                (2, "A", "status", "yes"),
                (1, "B", "status", "other"),
            ),
        )
        goal = t.Goal("A", edge("status"))
        result = t.execute(goal, data)
        self.assertEqual(result.answer, ("no", "yes"))
        (step,) = result.steps
        for changed in (
            replace(step, evidence=((0, 2), (0, 1))),
            replace(step, values=("yes",)),
            replace(step, parents=(0,)),
            replace(step, rule=True),
        ):
            with self.assertRaises(ValueError):
                t.verify(goal, data, replace(result, steps=(changed,)))
        quantified = replace(goal, mode="every_some", domain=("A", "B"))
        q = t.execute(quantified, data)
        self.assertTrue(q.answer)
        with self.assertRaises(ValueError):
            t.verify(replace(quantified, mode="some_every"), data, q)
        with self.assertRaises(ValueError):
            t.verify(quantified, data, replace(q, answer=1))
        optimized = replace(goal, mode="maximum", scores=(("yes", 9), ("no", 9)))
        answer = t.execute(optimized, data)
        for value in [(9, ("yes",)), (10, ()), (8, ("no", "yes")), None]:
            with self.assertRaises(ValueError):
                t.verify(optimized, data, replace(answer, answer=value))

    def test_deep_task(self):
        goal = t.Goal(1, chain([1] * 1200))
        pages = (((1, 1, 1, 1),),)
        p = t.plan(goal, "left")
        result = t.execute(goal, pages, p)
        self.assertTrue(t.verify(goal, pages, result))
        self.assertEqual(result.answer, (1,))
        self.assertGreaterEqual(len(result.steps), 2399)

    def test_nested_request_rendering(self):
        rel = edge(1)
        for _ in range(1100):
            rel = via(rel, edge(1))
        goal = t.Goal(1, rel)
        data = (((1, 1, 1, 1),),)
        result = t.execute(goal, data)
        source = t._specialize(goal, data, result, "").source
        self.assertEqual(source.count("(.via "), 2200)
        rel = edge(1)
        for _ in range(1200):
            rel = ("path", rel)
        with tempfile.TemporaryDirectory() as d, Client(d) as client:
            graph = client.stage_query(t.Goal(1, rel), [("p", b"[[1,1,1,1]]")], project="deep")
            answer = graph.evaluate()
            self.assertEqual(len(answer.plan.rules), 1)
            if os.getenv("MYRMIA_TEST_LEAN"):
                self.assertIn("theorem certified", graph.proof(install=False).source)

    def test_repeated_ownership_edge(self):
        with tempfile.TemporaryDirectory() as d, Client(d) as client:
            graph = client.stage_query(
                t.Goal(1, edge(1), mode="count"), [("p", b"[[1,1,1,1]]")], project="dup"
            )
            cert = graph.evaluate()
            self.assertEqual(cert.answer, 1)
            fold = client.stage_expression([("p", b"4")], project="dup")
            self.assertEqual(fold.fold(), 4)
            for g, method in [(graph, graph.verified_result), (fold, fold.verified_fold)]:
                source = list(g.sources())[-1]
                with g._snapshot(write=True):
                    g._connect(g.objects.number, source.number, "part", 2)
                with self.assertRaises(ValueError):
                    method()
            with self.assertRaises(ValueError):
                graph.check(cert)

    def test_task_input_extension(self):
        with tempfile.TemporaryDirectory() as d, Client(d) as client:
            graph = client.stage_query(
                t.Goal(1, chain([1, 1])), [("p", b"[[1,1,1,1]]")], project="extra"
            )
            graph.evaluate()
            task = graph.page(graph.root, role="subtask").edges[0].target
            with graph._snapshot(write=True):
                graph._connect(task.number, graph.objects.number, "uses")
            with self.assertRaises(ValueError):
                graph.verified_result()

    def test_closed_citation_list(self):
        with tempfile.TemporaryDirectory() as d, Client(d) as client:
            graph = client.stage_query(
                t.Goal(1, edge(1)), [("x", b"[[1,1,1,2]]"), ("y", b"[[1,2,3,4]]")], project="links"
            )
            cert = graph.evaluate()
            top = graph.page(graph.root, role="result").edges[0].target
            step = graph.page(top, role="depends").edges[0].target
            unrelated = list(graph.sources())[-1]
            task = graph.page(graph.root, role="subtask").edges[0].target
            for ref in (graph.root, task, step, top):
                for role in ("cites", "uses", "requires"):
                    with self.assertRaises(ValueError):
                        graph._link(ref, unrelated, role)
                graph._link(ref, unrelated, "mentions")
            with self.assertRaises(ValueError):
                graph._task(task, "extra", {})
            with self.assertRaises(ValueError):
                graph._result(task, {"extra": 1}, ())
            self.assertEqual(len(graph.page(step, role="cites").edges), 1)
            self.assertEqual(graph.verified_result(), cert)
            with graph._snapshot(write=True):
                graph._connect(step.number, unrelated.number, "cites")
            with self.assertRaises(ValueError):
                graph.verified_result()

    @unittest.skipUnless(os.getenv("MYRMIA_TEST_LEAN"), "pinned offline checker")
    def test_reassociation_kernel(self):
        pages = (((1, 0, 0, 1), (1, 1, 1, 0)),)
        g = t.Goal(0, chain([0, 1] * 5 + [0]))
        result = t.execute(g, pages, t.plan(g, "right"))
        self.assertEqual(result.answer, (1,))
        proof = t.prove(g, pages, result, install=False)
        self.assertNotIn("first | rfl", proof.source)

    def test_change_while_proving(self):
        with tempfile.TemporaryDirectory() as d, Client(d) as client:
            graph = client.stage_query(
                t.Goal(1, edge(1)), [("p", b"[[1,1,1,1]]")], project="change"
            )
            graph.evaluate()
            out = graph.page(graph.root, role="result").edges[0].target

            def revise(*args):
                graph._result(graph.root, {"changed": True}, (), previous=out)

            with patch.object(t, "_kernel", side_effect=revise), self.assertRaises(ValueError):
                graph.proof(install=False)

    def test_graph_integration(self):
        with tempfile.TemporaryDirectory() as d:
            goal = t.Goal("Ada", ("path", edge("write"), edge("edit")))
            docs = [
                ("records", json.dumps([r]).encode())
                for r in (
                    [1, "Ada", "write", "Ben"],
                    [1, "Ben", "edit", "Cal"],
                    [2, "Ben", "edit", "Dee"],
                )
            ]
            with Client(d) as c:
                g = c.stage_query(goal, docs, project="example", block_size=5)
                cert = g.evaluate()
                self.assertEqual(cert.answer, ("Cal",))
                self.assertTrue(g.check(cert))
                if os.getenv("MYRMIA_TEST_LEAN"):
                    proof = g.proof(install=False)
                    self.assertIn("theorem certified", proof.source)
                self.assertFalse(g.coverage()["complete"])
                self.assertGreater(g.audit()["tasks"], 2)
            with Client(d) as c:
                resumed = c.task_graph(g.id, project="example")
                self.assertEqual(resumed.verified_result(), cert)
                other = c.stage_query(goal, docs, project="example")
                with self.assertRaises(ValueError):
                    other.check(cert)
                with self.assertRaises(ValueError):
                    resumed.check(replace(cert, answer=("Dee",)))
                goal_step = resumed.page(resumed.root, role="result").edges[0].target
                premise = resumed.page(goal_step, role="depends").edges[0].target
                task = resumed.page(premise, role="result", reverse=True).edges[0].source
                resumed._result(task, {"changed": True}, (), previous=premise)
                with self.assertRaises(ValueError):
                    resumed.verified_result()

    @unittest.skipUnless(os.getenv("MYRMIA_TEST_LEAN"), "pinned offline checker")
    def test_kernel_and_binding(self):
        goal = t.Goal(0, chain((1, 2, 3)))
        pages = (((1, 0, 1, 1),), (), ((1, 1, 2, 1), (1, 1, 3, 2)))
        for style in ("left", "right"):
            answer = t.execute(goal, pages, t.plan(goal, style))
            proof = t.prove(goal, pages, answer, install=False)
            self.assertIn("certified", proof.source)
            self.assertTrue(t.check_proof(goal, pages, answer, proof, install=False))
            for bad in (
                proof.source + "\naxiom invented : False",
                proof.source.replace("certified", "other"),
            ):
                with self.assertRaises(ValueError):
                    t.check_proof(goal, pages, answer, replace(proof, source=bad), install=False)
            with self.assertRaises(ValueError):
                t.check_proof(goal, pages, replace(answer, answer=(3,)), proof, install=False)
        for term in (
            ("both", edge(1), edge(2)),
            ("union", edge(1), edge(2)),
            ("filter", (1,), edge(1)),
        ):
            q = t.Goal(0, term)
            t.prove(q, pages, t.execute(q, pages), install=False)
        data = (((1, "A", 1, "c"), (1, "A", 1, "b"), (1, "A", 1, "c"), (1, "B", 1, "a")),)
        scores = (("b", -7), ("c", -7))
        for mode in t.MODES:
            query = t.Goal(
                "A",
                edge(1),
                mode,
                domain=("A", "B") if mode.endswith(("some", "every")) else (),
                scores=scores if mode in ("maximum", "rank") else (),
            )
            result = t.execute(query, data)
            p = t.prove(query, data, result, install=False)
            with self.assertRaises(ValueError):
                t.check_proof(query, data, result, replace(p, symbols=()), install=False)
