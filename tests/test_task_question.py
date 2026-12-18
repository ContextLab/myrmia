"""English request translation, with an independent example outside the tram data."""

import json
import os
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client
from myrmia.task_prompts import PathWorker


class Questions(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.client = Client(d.name)
        self.addCleanup(self.client.close)
        self.facts = [
            [8, "Mira", "mentor", "June"],
            [8, "June", "mentor", "Jane"],
            [8, "June", "editor", "Toby"],
            [5, "Mira", "mentor", "June"],
            [5, "June", "mentor", "Ada"],
        ]
        self.question = "Who can Mira reach by following exactly two mentor links?"

    def stage(self, question):
        return self.client.stage_query(
            question,
            [("file", json.dumps(self.facts).encode())],
            project="questions",
            block_size=7,
            fanout=2,
        )

    def test_unassigned_stays_unsolved_on_invalid_translation(self):
        for text, reply in [
            (self.question, '{"start":"Mira","moves":["mentor"]}'),
            (self.question, '{"start":"Jane","moves":["mentor","mentor"]}'),
            (self.question, '{"start":"Mira","moves":["mentor","other"]}'),
            (self.question, '{"start":"Mira","moves":["mentor",1]}'),
            (self.question, "[]"),
            (self.question, '{"start":"Mira","moves":[]}'),
            ("From Mira, exactly 2 or 3 hops?", '{"start":"Mira","moves":["mentor","mentor"]}'),
            (
                "From Mira, exactly 2 hops in edition 5 or 8?",
                '{"start":"Mira","moves":["mentor","mentor"]}',
            ),
            (self.question, '{"files":0}'),
            (self.question, "bad json"),
            ("Can Mira follow at most two links?", '{"start":"Mira","moves":["mentor","mentor"]}'),
            (
                "From Mira, exactly two links without revisiting?",
                '{"start":"Mira","moves":["mentor","mentor"]}',
            ),
            (
                "From Mira or Jane, exactly two hops?",
                '{"start":"Mira","moves":["mentor","mentor"]}',
            ),
            (
                "From Mira, exactly two hops in edition 13?",
                '{"start":"Mira","moves":["mentor","mentor"]}',
            ),
        ]:
            graph = self.stage(text)
            worker = PathWorker(lambda _, s=reply: s)
            with (
                self.subTest(text=text, reply=reply),
                patch("myrmia.task_logic.execute", side_effect=AssertionError),
            ):
                response = graph.answer_question(worker=worker, install=False)
                self.assertTrue(response.clarification)
                self.assertEqual(response.readings, ())
                self.assertIsNone(graph.interpret().goal)
                self.assertEqual(worker.stats["calls"], 1)

    def test_skip_when_no_room_or_calls(self):
        for options in [dict(max_calls=0), dict(fits=lambda p: False)]:
            worker = PathWorker(lambda _: self.fail(), **options)
            question = self.stage(self.question).answer_question(worker=worker, install=False)
            self.assertTrue(question.clarification)
            self.assertEqual(worker.stats["calls"], 0)

    def test_controlled_queries_do_not_trigger_translation(self):
        graph = self.stage("In edition 8, from Mira follow mentor and return every endpoint.")
        with self.assertRaisesRegex(ValueError, "unassigned"):
            graph.answer_question(worker=PathWorker(lambda _: self.fail()))

    @unittest.skipUnless(os.getenv("MYRMIA_TEST_LEAN"), "requires the pinned Lean installation")
    def test_multiple_editions_and_one_shared_call_budget(self):
        graph = self.stage(self.question)
        calls = []

        def predict(text):
            calls.append(text)
            return '{"start":"Mira","moves":["mentor","mentor"]}' if len(calls) == 1 else '["Ada"]'

        worker = PathWorker(predict, max_calls=2)
        result = graph.answer_question(worker=worker, install=False)
        self.assertEqual(result.original_id, graph.id)
        self.assertEqual(result.clarification, "")
        self.assertEqual([r.answer for r in result.readings], [("Ada",), ("Jane",)])
        self.assertEqual([r.edition for r in result.readings], [5, 8])
        self.assertEqual(worker.stats["translations"], 1)
        self.assertEqual(worker.stats["calls"], len(calls))
        self.assertEqual(len(calls), 2)
        self.assertIn(self.question, calls[0])
        self.assertIn('"editor"', calls[0])
        self.assertNotIn("Jane", calls[0])
        self.assertNotIn("June", calls[0])
        self.assertIsNone(graph.interpret().goal)
        for reading in result.readings:
            revised = self.client.task_graph(reading.graph_id, project="questions")
            self.assertEqual(revised.verified_result().answer, reading.answer)

    @unittest.skipUnless(os.getenv("MYRMIA_TEST_LEAN"), "requires the pinned Lean installation")
    def test_explicit_edition_heterogeneous_path(self):
        graph = self.stage("In edition 8, who edits Mira’s mentor after exactly 2 links?")
        worker = PathWorker(lambda _: '{"start":"Mira","moves":["mentor","editor"]}', max_calls=1)
        (reading,) = graph.answer_question(worker=worker, install=False).readings
        self.assertEqual((reading.edition, reading.answer), (8, ("Toby",)))
        self.assertEqual(worker.stats["calls"], 1)
        self.assertEqual(worker.stats["exact"], 2)
