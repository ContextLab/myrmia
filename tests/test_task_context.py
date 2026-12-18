import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

from myrmia import Client
from myrmia.task_logic import Goal
from myrmia.task_prompts import PathWorker
from myrmia.task_lookup import Lookup


class Context(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.client = Client(tmp.name)
        self.addCleanup(self.client.close)
        self.goal = Goal("A", ("path", ("edge", 1, "via"), ("edge", 2, "to")))
        self.docs = [("data", b'[[1,"A","via","B"]]'), ("data", b'[[2,"B","to","C"]]')]

    def query(self):
        return self.client.stage_query(
            self.goal, self.docs, project="sample", block_size=2, fanout=2
        )

    def test_tree(self):
        raw = ("A🚀é" * 52).encode()
        graph = self.client.stage_task(
            "Read", [("x", b""), ("x", raw)], project="sample", block_size=2, fanout=2
        )
        space = graph.workspace()
        self.assertIs(space, graph.workspace())
        node = space.start("explore")

        def ask(**cmd):
            return space.request(node, cmd)

        files = ask(files=0)["files"]
        self.assertEqual([f["label"] for f in files], ["request", "x", "x"])
        self.assertEqual(ask(read=[1, 0])["text"], "")
        page = ask(read=[2, 0])
        value = page["text"]
        self.assertIsNotNone(page["next"])
        while page["next"] is not None:
            page = ask(read=[2, page["next"]])
            value += page["text"]
        self.assertEqual(value.encode(), raw)
        parts = [files[2]]
        spans = []
        while parts:
            ref = parts.pop()
            if "start" in ref:
                spans.append((ref["start"], ref["end"]))
            else:
                parts.extend(reversed(ask(parts=[ref["id"], 0])["parts"]))
        self.assertEqual(spans, [(i, i + 2) for i in range(0, len(raw), 2)])
        for command in [
            dict(read=[-1, 0]),
            dict(read=[True, 0]),
            dict(read=[2, len(raw) + 1]),
            dict(parts=[99999, 0]),
            dict(note=""),
            dict(files=0, read=[1, 0]),
        ]:
            with self.assertRaises(ValueError):
                space.request(node, command)

    def test_bounded_dialog(self):
        graph = self.query()
        prompts = []
        replies = iter(
            [
                '{"read":[2,0]}',
                '{"note":"guess D"}',
                '["D"]',
                '{"notes":0}',
                '["B"]',
                '{"node":[1,0]}',
                '["C"]',
            ]
        )

        def predict(prompt):
            prompts.append(prompt)
            return next(replies)

        worker = PathWorker(predict, max_calls=7)
        self.assertEqual(graph.evaluate(worker=worker).answer, ("C",))
        self.assertEqual(graph.verified_result().answer, ("C",))
        self.assertEqual(len(prompts), 7)
        self.assertIn('\\"C\\"', prompts[1])
        self.assertIn("guess D", prompts[4])
        self.assertIn("unverified", prompts[4])
        self.assertIn("Step 2.", prompts[5])
        self.assertIn('["B"]', prompts[5])
        self.assertIn("via", prompts[5])
        self.assertIn("Find the final", prompts[6])
        self.assertEqual(worker.stats["requests"], 4)
        self.assertEqual(worker.stats["wrong"], 1)
        self.assertEqual(worker.stats["accepted"], 2)
        self.assertEqual(worker.stats["exact"], 0)
        self.assertEqual(graph.coverage()["accepted"], 0)

    def test_bounds(self):
        for reply in ('{"read":[1,0]}', '{"read":[4,0]}', '{"note":"x"}'):
            graph = self.query()
            worker = PathWorker(lambda text: reply, max_calls=2)
            self.assertEqual(graph.evaluate(worker=worker).answer, ("C",))
            self.assertEqual(worker.stats["calls"], 2)
            self.assertEqual(worker.stats["accepted"], 0)
            self.assertEqual(worker.stats["exact"], 2)
        prompts = []
        worker = PathWorker(
            lambda text: prompts.append(text) or '{"files":0}',
            fits=lambda text: "Workspace response" not in text,
        )
        self.assertEqual(self.query().evaluate(worker=worker).answer, ("C",))
        self.assertEqual(len(prompts), 3)

    def test_shared(self):
        space = self.query().workspace()

        def post(i):
            return space.request(space.start("role " + str(i)), {"note": str(i)})

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(post, range(12)))
        node = space.start("reader")
        offset = 0
        values = []
        while offset is not None:
            page = space.request(node, {"notes": offset})
            values.extend(row["text"] for row in page["notes"])
            offset = page["next"]
        self.assertCountEqual(values, list(map(str, range(12))))
        other = self.query().workspace()
        self.assertFalse(other.request(other.start("other"), {"notes": 0})["notes"])

    def test_lookup(self):
        graph = self.query()
        prompts = []

        def predict(prompt):
            prompts.append(prompt)
            if len(prompts) == 4:
                return '{"read":[0,0]}'
            data = json.loads(prompt.splitlines()[-1])
            return json.dumps([i for i, row in enumerate(data["rows"]) if row[:-1] == data["key"]])

        lookup = Lookup(predict)
        self.assertEqual(graph.evaluate(lookup=lookup).answer, ("C",))
        self.assertNotIn("Workspace", prompts[0])
        self.assertIn("Workspace response", prompts[4])
        self.assertEqual(lookup.stats["requests"], 1)
        self.assertEqual(lookup.stats["calls"], len(prompts))
        self.assertEqual(lookup.stats["wrong"], 0)
