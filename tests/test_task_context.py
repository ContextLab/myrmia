import os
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
        self.folder = tmp.name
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
        self.assertIn("Follow one edge in file 1", prompts[3])
        self.assertIn("edition,source,relation,target", prompts[3])
        self.assertIn("Workspace response", prompts[4])
        self.assertEqual(lookup.stats["requests"], 1)
        self.assertEqual(lookup.stats["calls"], len(prompts))
        self.assertEqual(lookup.stats["wrong"], 0)

    def test_decision(self):
        from myrmia.task_prompts import RuleWorker
        from myrmia.task_decision import open_decision
        from myrmia.admission import Pool
        from pathlib import Path
        from benchmarks.task_cases import dispatch_cases

        task = next(dispatch_cases(0))
        self.client._controller.local_pool = Pool(Path(self.folder) / "test.lock")
        run = self.client.stage_decision(task.parts, project="demo")
        space = run.graph.workspace()
        node = space.start("inspect")
        catalog = space.request(node, {"jobs": 0})
        self.assertTrue(catalog["jobs"])
        self.assertIn("conditions", space.request(node, {"job": ["conditions", 0]})["text"])
        seen = []

        def predict(text):
            seen.append(text)
            if len(seen) == 1:
                return '{"job":["class",0]}'
            return "[true]"

        worker = RuleWorker(predict)
        result = run.solve(worker=worker)
        self.assertEqual(result.eligible, task.answer[1])
        self.assertEqual(
            result, open_decision(self.client.task_graph(run.graph.id, project="demo")).result()
        )
        self.assertIn("Workspace response", seen[1])
        self.assertTrue(all("inputs" in s and "job" in s for s in seen))
        self.assertGreater(worker.stats["accepted"], 0)
        self.assertGreater(worker.stats["wrong"], 0)
        self.assertIn(
            '"checked"', space.request(node, {"job": ["conditions", 0]}, size=4096)["text"]
        )
        self.assertEqual(worker.stats["requests"], 1)
        self.assertEqual(worker.stats["calls"], len(seen))

    def test_oversized_document(self):
        rows = [[1, "other", "via", str(i)] for i in range(180)]
        rows.append([1, "A", "via", "B"])
        self.docs[0] = ("long", json.dumps(rows).encode())
        graph = self.client.stage_query(
            self.goal, self.docs, project="long", block_size=20, fanout=2
        )
        seen = []

        def predict(prompt):
            seen.append(prompt)
            facts = json.loads(prompt.splitlines()[-1])["facts"]
            return json.dumps(
                [
                    y
                    for s, x, r, y in facts
                    if (
                        (s, x, r) == (1, "A", "via")
                        if "Compute step 1" in prompt
                        else (s, x, r) == (2, "B", "to")
                    )
                ]
            )

        worker = PathWorker(predict, max_bytes=1600, max_calls=100)
        self.assertEqual(graph.evaluate(worker=worker).answer, ("C",))
        self.assertTrue(seen)
        self.assertTrue(all(len(s.encode()) <= 1600 for s in seen))
        self.assertEqual(worker.stats["exact"], 0)
        self.assertEqual(worker.stats["accepted"], len(seen))
        self.assertGreater(worker.stats["object_splits"], 5)

    def test_replan_after_local_miss(self):
        graph = self.query()
        answers = iter(['["X"]', '["X"]', '["B"]', "[]", '["C"]'])
        worker = PathWorker(lambda text: next(answers), replan=True, max_calls=5)
        self.assertEqual(graph.evaluate(worker=worker).answer, ("C",))
        self.assertEqual(worker.stats["calls"], 5)
        self.assertEqual(worker.stats["replans"], 1)
        self.assertEqual(worker.stats["exact"], 0)
        self.assertEqual(worker.stats["accepted"], 3)
        self.assertEqual(worker.stats["wrong"], 2)

    def test_fit_one_file_and_retain_evidence(self):
        prompts = []
        commands = iter(['{"files":0}', '{"read":[2,0]}', '["C"]'])

        def fits(prompt):
            return '"file":1,"id"' not in prompt

        worker = PathWorker(lambda text: prompts.append(text) or next(commands), fits=fits)
        self.assertEqual(self.query().evaluate(worker=worker).answer, ("C",))
        self.assertEqual(worker.stats["accepted"], 1)
        self.assertIn('"next":1', prompts[1])
        self.assertIn('"label":"request"', prompts[2])
        self.assertIn('"file":2', prompts[2])

    @unittest.skipUnless(os.getenv("MYRMIA_TEST_LEAN"), "pinned offline checker")
    def test_controlled_path_with_workspace_and_lean(self):
        request = "From Ada follow mentor in edition 1 then editor in edition 2 and return every endpoint."
        graph = self.client.stage_query(
            request,
            [
                ("people", b'[[1,"Ada","mentor","Ben"]]'),
                ("people", b'[[2,"Ben","editor","Dee"],[1,"Ben","editor","Finn"]]'),
            ],
            project="proof",
            block_size=4,
            request_block=3,
            fanout=2,
        )
        prompts = []
        replies = iter(['{"read":[0,0]}', '["Finn"]', '["Ben"]', '["Dee"]'])
        worker = PathWorker(lambda text: prompts.append(text) or next(replies))
        result = graph.evaluate(worker=worker, install=False)
        self.assertEqual(result.answer, ("Dee",))
        self.assertIn(request, prompts[1])
        self.assertEqual(worker.stats["wrong"], 1)
        self.assertEqual(worker.stats["accepted"], 2)
        self.assertEqual(worker.stats["exact"], 0)
        self.assertTrue(graph.proof(install=False))
        saved = self.client.task_graph(graph.id, project="proof")
        self.assertEqual(saved.verified_result(), result)
