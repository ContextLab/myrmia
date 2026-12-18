"""Synthetic regressions from the ten-problem worker audit. No inference server."""

import json
import tempfile
import unittest

from benchmarks import worker_ten
from myrmia import Client
from myrmia.task_prompts import PathWorker


class TenPaths(unittest.TestCase):
    def setUp(self):
        self.cases = worker_ten.cases()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.client = Client(folder.name)
        self.addCleanup(self.client.close)

    def stage(self, case):
        goal, _ = worker_ten.inputs(case)
        docs = [(label, json.dumps(rows).encode()) for label, rows in case["files"]]
        return self.client.stage_query(goal, docs, project="test", block_size=48, fanout=2)

    def test_exact_and_composition(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                graph = self.stage(case)
                prompts = []
                replies = iter([["incorrect"], *case["steps"]])
                worker = PathWorker(
                    lambda text: prompts.append(text) or json.dumps(next(replies)), scope_rows=True
                )
                answer = graph.evaluate(worker=worker)
                self.assertEqual(list(answer.answer), case["steps"][-1])
                self.assertEqual(
                    answer, self.client.task_graph(graph.id, project="test").verified_result()
                )
                self.assertEqual(worker.stats["exact"], 0)
                self.assertEqual(worker.stats["accepted"], len(case["steps"]))
                self.assertEqual(worker.stats["wrong"], 1)
                self.assertEqual(len(prompts), len(case["steps"]) + 1)
                for i, (text, (edition, relation)) in enumerate(zip(prompts[1:], case["edges"])):
                    self.assertIn("Stop after this edge", text)
                    self.assertNotIn("Exclude intermediate", text)
                    self.assertNotIn('{"files":0}', text)
                    self.assertIn(f"Step {i + 1}.", text)
                    data = json.loads(text.splitlines()[-1])
                    self.assertEqual(
                        data["facts"],
                        [
                            r
                            for _, rows in case["files"]
                            for r in rows
                            if (r[0], r[2]) == (edition, relation)
                        ],
                    )
                    self.assertEqual(
                        data["positions"],
                        [
                            [file, j]
                            for file, (_, rows) in enumerate(case["files"], 1)
                            for j, r in enumerate(rows)
                            if (r[0], r[2]) == (edition, relation)
                        ],
                    )

    def test_scoping_is_not_a_subject_lookup(self):
        case = self.cases[0]
        graph = self.stage(case)
        prompts = []
        worker = PathWorker(lambda text: prompts.append(text) or "[]", scope_rows=True)
        graph.evaluate(worker=worker)
        facts = json.loads(prompts[-1].splitlines()[-1])["facts"]
        self.assertTrue(any(row[1] == "Pine farm" for row in facts))
        self.assertTrue(any(row[1] == "Hill Farm" for row in facts))
        self.assertEqual(worker.stats["exact"], 1)

    def test_failed_nodes_always_close(self):
        def offline(text):
            raise TimeoutError()

        for predict, reason in [
            (offline, "transport"),
            (lambda t: '{"read":[99,0]}', "bad_request"),
            (lambda t: '{"files":0}', "budget"),
            (lambda t: "{", "malformed_command"),
            (lambda t: "", "empty_reply"),
        ]:
            with self.subTest(reason=reason):
                graph = self.stage(self.cases[0])
                worker = PathWorker(predict, max_calls=1)
                answer = graph.evaluate(worker=worker)
                self.assertEqual(list(answer.answer), self.cases[0]["steps"][-1])
                first = graph.workspace().nodes[0]
                self.assertEqual(first["reason"], reason)
                self.assertEqual(first["status"], "error")
                self.assertEqual(worker.stats["calls"], 1)

    def test_projected_splits_keep_original_positions(self):
        case = self.cases[-1]
        graph = self.stage(case)
        seen = []

        def predict(prompt):
            data = json.loads(prompt.splitlines()[-1])
            seen.extend(data["positions"])
            for (i, j), fact in zip(data["positions"], data["facts"]):
                self.assertEqual(fact, case["files"][i - 1][1][j])
            return "[]"

        worker = PathWorker(
            predict,
            scope_rows=True,
            max_calls=100,
            fits=lambda s: len(json.loads(s.splitlines()[-1])["facts"]) <= 3,
        )
        result = graph.evaluate(worker=worker)
        self.assertEqual(list(result.answer), case["steps"][-1])
        self.assertGreater(worker.stats["object_splits"], 0)
        self.assertEqual(worker.stats["error"], 0)
        self.assertTrue(seen)

    def test_intermediate_is_an_answer_even_when_later_targets_are_visible(self):
        case = self.cases[2]
        graph = self.stage(case)
        prompts = []
        replies = iter([["incorrect"], *case["steps"]])
        worker = PathWorker(lambda text: prompts.append(text) or json.dumps(next(replies)))
        graph.evaluate(worker=worker)
        self.assertIn("Ink Mill", prompts[1])
        self.assertIn("Stop after this edge", prompts[1])
        self.assertNotIn("Exclude intermediate", prompts[1])
        self.assertEqual(worker.stats["accepted"], 3)

    def test_scope_with_no_rows_is_charged_to_the_controller(self):
        case = dict(self.cases[1], edges=[[8, "booked"], [99, "uses"]])
        graph = self.stage(case)
        replies = iter(['["wrong"]', '["Glazing"]'])
        worker = PathWorker(lambda text: next(replies), scope_rows=True)
        self.assertEqual(graph.evaluate(worker=worker).answer, ())
        self.assertEqual(worker.stats["calls"], 2)
        self.assertEqual(worker.stats["exact"], 1)
        self.assertEqual(worker.stats["empty_scope"], 1)
        self.assertEqual(worker.stats["accepted"], 1)
