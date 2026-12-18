"""Development comparisons over public inputs only."""

from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest

from benchmarks.task_cases import dispatch_cases, dispatch_oracle
from myrmia import Client
from myrmia.admission import Pool
from myrmia.task_logic import Goal, execute, verify
from myrmia.task_lookup import Lookup
from myrmia.task_decision import compile_decision, open_decision


def answer(prompt):
    data = json.loads(prompt.splitlines()[-1])
    return json.dumps([i for i, row in enumerate(data["rows"]) if row[:-1] == data["key"]])


class SmallWorker(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.client = Client(tmp.name)
        self.client._controller.local_pool = Pool(Path(tmp.name) / "scripted.lock")
        self.addCleanup(self.client.close)

    def test_query(self):
        request = Goal("A", ("path", ("edge", 1, "owns"), ("edge", 2, "writes")), "ordered")
        pages = (
            ((1, "A", "owns", "B"), (1, "A", "owns", "B")),
            ((2, "B", "writes", "C"), (1, "B", "writes", "D")),
        )
        graph = self.client.stage_query(
            request,
            [("a", json.dumps(page).encode()) for page in pages],
            project="sample",
            block_size=2,
        )
        lookup = Lookup(answer, max_rows=1)
        result = graph.evaluate(lookup=lookup)
        self.assertEqual(result.answer, ("C", "C"))
        self.assertEqual(result, graph.verified_result())
        self.assertEqual(lookup.stats["accepted"], 8)
        self.assertEqual(lookup.stats["probes"], 3)
        self.assertEqual(result.steps[-1].parents, (0, 1, 1))
        self.assertEqual(result.steps[0].evidence, ((0, 0), (0, 1)))
        self.assertTrue(graph.check(result))
        self.assertEqual(graph.evaluate(lookup=lookup), result)
        self.assertEqual(lookup.stats["calls"], 11)
        with self.assertRaises(ValueError):
            verify(request, pages, replace(execute(request, pages), answer=("C",)))

    def test_fallback(self):
        for bad in ["[true]", "[0,0]", "no", "[]", "[0.0]"]:
            lookup = Lookup(lambda text: answer(text) if lookup.stats["calls"] <= 3 else bad)
            self.assertEqual(lookup.select(("x",), (("x", "ok"),)), (0,))
            self.assertEqual(lookup.stats["repaired"], 1)
            self.assertEqual(lookup.stats["accepted"], 0)
        for lookup in (
            Lookup(lambda _: "[]"),
            Lookup(answer, max_calls=2),
            Lookup(answer, fits=lambda _: False),
        ):
            self.assertEqual(lookup.select(("x",), (("x", "ok"),)), (0,))
            self.assertEqual(lookup.stats["accepted"], 0)
            self.assertLessEqual(lookup.stats["calls"], 3)

    def test_replan_after_a_failed_control(self):
        def compare(text):
            if not text.startswith("Do these"):
                return "abstain"
            _, left, right, _ = text.splitlines()
            return "Yes." if left[10:] == right[10:] else "no"

        lookup = Lookup(compare)
        self.assertEqual(lookup.select(("b",), (("b", 1), ("a", 2), ("b", 3))), (0, 2))
        self.assertEqual(lookup.stats["vetoes"], 1)
        self.assertEqual(lookup.stats["comparisons"], 3)
        self.assertEqual(lookup.stats["accepted"], 3)
        with self.assertRaises(ValueError):
            lookup.select((1,), ((True, 2),))

    def test_failure_after_controls(self):
        def worker(text):
            if text.startswith("Do these"):
                _, left, right, _ = text.splitlines()
                return "yes" if left[10:] == right[10:] else "no"
            if lookup.stats["targets"]:
                return "[]"
            return answer(text)

        for budget in (4, 7, 8, 13):
            lookup = Lookup(worker, max_calls=budget, replan=True)
            rows = (("b", 1), ("a", 2), ("b", 3))
            for _ in range(2):
                self.assertEqual(lookup.select(("b",), rows), (0, 2))
            self.assertLessEqual(lookup.stats["calls"], budget)
            self.assertEqual(lookup.stats["demotions"], 1)
            self.assertEqual(lookup.stats["wrong"], 1)
            if budget == 13:
                self.assertEqual(lookup.stats["accepted"], 6)
                self.assertEqual(lookup.stats["repaired"], 0)
            else:
                self.assertGreater(lookup.stats["tool"], 0)

    def test_unknown(self):
        case = next(dispatch_cases(0))
        for parts in (
            case.parts[:-2],
            (*case.parts, "Extra condition."),
            (*case.parts, case.parts[3]),
            (case.parts[0].replace("All", "None"), *case.parts[1:]),
        ):
            with self.assertRaises(ValueError):
                compile_decision(parts)

    def test_decisions(self):
        for domain in (0, 1):
            for case in dispatch_cases(domain):
                parts = tuple(reversed(case.parts))
                lookup = Lookup(answer)
                run = self.client.stage_decision(parts, project="sample")
                result = run.solve(lookup=lookup)
                self.assertEqual(
                    (result.destinations, result.eligible),
                    ((case.answer[0],) if case.answer[0] else (), case.answer[1]),
                )
                self.assertEqual(result.status, case.reason.split()[0])
                self.assertEqual(
                    result,
                    open_decision(self.client.task_graph(run.graph.id, project="sample")).result(),
                )
                if case.glossary:
                    self.assertEqual(lookup.stats["accepted"], 1)
                if case.reason.startswith("failed"):
                    self.assertEqual(len(result.failed), 1)
                    self.assertIn(
                        result.failed[0], case.parts[int(dispatch_oracle(case)[1][-1]) - 1]
                    )
