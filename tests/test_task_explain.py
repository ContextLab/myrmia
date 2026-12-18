"""Check explanations against the user-facing question and contributing originals."""

from pathlib import Path
import tempfile
import unittest

from myrmia import Client
from myrmia.admission import Pool
from myrmia.task_decision import compile_decision, open_decision
from myrmia.task_logic import Goal


class Explain(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.client = Client(tmp.name)
        self.client._controller.local_pool = Pool(Path(tmp.name) / "scripted.lock")
        self.addCleanup(self.client.close)

    def test_decision_cites_each_rule(self):
        parts = [
            "Use edition 7. All two tests must pass. Which shelf is authorized for the book? A destination must accept its class. Cite all tests and all acceptance rules.",
            "Is the book eligible under these same conditions? Justify each result.",
            "Test binding starts at x.\nx leads to failed.",
            "Test cover starts at y.\ny leads to passed.",
            "Front accepts only the class at a.\na leads to art.",
            "Back accepts only the class at b.\nb leads to science.",
            "Side accepts only the class at c.\nc leads to memoir.",
            "Class register. Edition 7 classifies the book as art.",
        ]
        for mode in ("All", "At least one of"):
            inputs = [parts[0].replace("All", mode), *parts[1:]]
            run = self.client.stage_decision(inputs, project="shelf")
            result = run.solve()
            self.assertEqual(result.destinations, () if mode == "All" else ("Front",))
            report = run.explain()
            self.assertIn("binding failed", report)
            self.assertIn("cover passed", report)
            self.assertIn("Side accepts memoir", report)
            self.assertIn("Edition 7", report)
            self.assertIn("source 8", report)
            self.assertEqual(report, open_decision(run.graph).explain())
        with self.assertRaises(ValueError):
            compile_decision([parts[0].replace("All", "Any"), *parts[1:]])
        for register, status in [
            ("Class register.", "missing"),
            (parts[-1] + " Edition 7 classifies the book as wood.", "conflict"),
        ]:
            run = self.client.stage_decision([*parts[:-1], register], project="gaps")
            self.assertEqual(run.solve().status, status)
            text = run.explain()
            self.assertIn(status, text)
            self.assertIn("undetermined", text)
            if status == "conflict":
                self.assertIn("wood", text)
                self.assertIn("art", text)

    def test_query_cites_occurrences(self):
        goal = Goal("Ana", ("path", ("edge", 2, "visits"), ("edge", 1, "near")))
        g = self.client.stage_query(
            goal,
            [
                ("a", b'[[2,"Ana","visits","Inn"]]'),
                ("b", b'[[2,"Inn","near","Bay"],[1,"Inn","near","Lake"]]'),
            ],
            project="visits",
        )
        g.evaluate()
        text = g.explain()
        self.assertIn("source 2, row 2", text)
        self.assertIn("Lake", text)
        self.assertNotIn("Bay", text)
        self.assertIn("steps 1, 2", text)
        self.assertEqual(text, self.client.task_graph(g.id, project="visits").explain())
