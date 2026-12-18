import unittest

from myrmia.task_logic import Goal, execute, verify
from myrmia.task_prompts import PathWorker, render


class Prompts(unittest.TestCase):
    def setUp(self):
        self.goal = Goal("S", ("path", ("edge", 1, "visit"), ("edge", 2, "near")))
        self.pages = (((1, "S", "visit", "T"),), ((2, "T", "near", "U"), (1, "T", "near", "V")))

    def test_complete(self):
        for detail in (False, True):
            for style in ("rows", "sentences"):
                text = render(self.goal, self.pages, detailed=detail, layout=style)
                for word in ("visit", "near", "S", "T", "U", "V", "1", "2", "JSON", "[]"):
                    self.assertIn(word, text)
                if detail:
                    self.assertIn("Step 2", text)
        with self.assertRaises(ValueError):
            render(Goal("S", self.goal.relation, "count"), self.pages)

    def test_routes(self):
        for limit, replies, calls, model, tool in [
            (3, ['["U"]'], 1, 1, 0),
            (3, ['["V"]', '["T"]', '["U"]'], 3, 2, 0),
            (2, ["[]", '["V"]'], 2, 0, 2),
            (0, [], 0, 0, 2),
        ]:
            worker = PathWorker(lambda text: replies.pop(0), max_calls=limit)
            result = worker.solve(self.goal, self.pages)
            self.assertEqual(result.answer, ("U",))
            verify(self.goal, self.pages, result)
            self.assertEqual(worker.stats["calls"], calls)
            self.assertEqual(worker.stats["accepted"], model)
            self.assertEqual(worker.stats["exact"], tool)
            self.assertFalse(replies)

    def test_object_boundaries(self):
        worker = PathWorker(lambda text: '["wrong"]', fits=lambda text: False)
        self.assertEqual(worker.solve(self.goal, self.pages), execute(self.goal, self.pages))
        self.assertEqual(worker.stats["calls"], 0)
        self.assertGreater(worker.stats["object_splits"], 0)
