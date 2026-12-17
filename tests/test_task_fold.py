import itertools
import unittest
from unittest.mock import patch
import tempfile

from benchmarks.task_cases import arithmetic, deep_expressions
from myrmia import Client


class Fold(unittest.TestCase):
    def test_resume(self):
        with tempfile.TemporaryDirectory() as d:
            for text, want in deep_expressions():
                mid = len(text) // 2
                docs = [
                    ("part", text[:mid].encode()),
                    ("empty", b""),
                    ("part", text[mid:].encode()),
                ]
                with Client(d) as client:
                    graph = client.stage_expression(docs, project="test", block_size=8191)
                    self.assertIsNone(graph.fold(limit=mid // 8191 + 1))
                    self.assertGreater(graph.audit()["entries"], 0)
                    with self.assertRaises(ValueError):
                        graph.verified_fold()
                with Client(d) as client:
                    resumed = client.task_graph(graph.id, project="test")
                    self.assertEqual(resumed.fold(), want)
                    count = resumed.audit()["entries"]
                    self.assertEqual(resumed.verified_fold(), want)
                    self.assertEqual(resumed.fold(), want)
                    self.assertEqual(resumed.audit()["entries"], count)
                    self.assertFalse(resumed.coverage()["complete"])

    def test_lucky_fold_and_extra_links(self):
        from myrmia import task_fold

        with tempfile.TemporaryDirectory() as d, Client(d) as client:
            docs = [("a", b"4"), ("b", b"*0")]
            graph = client.stage_expression(docs, project="lucky")
            advance = task_fold._advance
            with patch.object(
                task_fold,
                "_advance",
                side_effect=lambda *a, **k: dict(advance(*a, **k), value="0x99"),
            ):
                graph.fold(limit=1)
            with self.assertRaises(ValueError):
                graph.fold()
            with self.assertRaises(ValueError):
                graph.verified_fold()
            for role in ("uses", "cites", "depends"):
                graph = client.stage_expression(docs, project="links")
                self.assertEqual(graph.fold(), 0)
                first = graph.page(graph.root, role="result").edges[0].target
                unrelated = next(graph.leaves(list(graph.sources())[-1]))
                with self.assertRaises(ValueError):
                    graph._link(first, unrelated, role)
                graph._link(first, unrelated, "mentions")
                self.assertEqual(graph.verified_fold(), 0)
                with graph._snapshot(write=True):
                    graph._connect(first.number, unrelated.number, role)
                with self.assertRaises(ValueError):
                    graph.verified_fold()

    def test_frame_from_future(self):
        with tempfile.TemporaryDirectory() as d, Client(d) as client:
            for role in ("cites", "depends", "uses"):
                graph = client.stage_expression([("a", b"1+("), ("b", b"2)")], project="events")
                graph.fold(limit=1)
                first = graph.page(graph.root, role="result").edges[0].target
                frame = graph.page(first, role="uses").edges[-1].target
                future = next(graph.leaves(list(graph.sources())[-1]))
                with graph._snapshot(write=True):
                    graph._connect(frame.number, future.number, role)
                with self.assertRaises(ValueError):
                    graph.fold()
                with self.assertRaises(ValueError):
                    graph.verified_fold()

    def test_duplicate_outcome(self):
        with tempfile.TemporaryDirectory() as d, Client(d) as client:
            graph = client.stage_expression([("a", b"2+2")], project="dup")
            self.assertEqual(graph.fold(), 4)
            out = graph.page(graph.root, role="result").edges[-1].target
            last = graph.get(out).info["last"]
            with graph._snapshot(write=True):
                extra = graph._put("result", "integer", dict(last=last, value=hex(999)), source=1)
                graph._connect(1, extra.number, "result")
                graph._connect(extra.number, last, "depends")
            for fn in (graph.fold, graph.verified_fold):
                with self.assertRaises(ValueError):
                    fn()

    def test_change_while_checking(self):
        with tempfile.TemporaryDirectory() as d, Client(d) as client:
            graph = client.stage_expression([("x", b"1+2")], project="change")
            self.assertEqual(graph.fold(), 3)
            out = graph.page(graph.root, role="result").edges[-1].target

            def revise(*args):
                graph._result(graph.root, {"changed": True}, (), previous=out)
                return 3, "old"

            with (
                patch("myrmia.task_fold._reference", side_effect=revise),
                self.assertRaises(ValueError),
            ):
                graph.verified_fold()

    def test_oracle(self):
        with tempfile.TemporaryDirectory() as d, Client(d) as client:
            for x, y, op in itertools.product(
                ["0", "(0002 + 3)", "99-1*3"], ["34", "(3-7)"], "+-*"
            ):
                text = f"14 - ({x} {op} {y}) * (5-2) + 3"
                graph = client.stage_expression([("x", text.encode())], project="p", block_size=1)
                while (answer := graph.fold(limit=4)) is None:
                    pass
                self.assertEqual(answer, arithmetic(text))
                graph.close()
            for text in ("", "(", "12*(34", "0 + 3)", "-1", "(1)2", "1 2", ")1(", "(3)(4)", "2*"):
                with self.assertRaises(ValueError):
                    arithmetic(text)
                graph = client.stage_expression([("x", text.encode())], project="p", block_size=1)
                with self.assertRaises(ValueError):
                    graph.fold()
                with self.assertRaises(ValueError):
                    graph.verified_fold()
                graph.close()
            for opts in (dict(max_bits=3), dict(scratch_bytes=1)):
                graph = client.stage_expression(
                    [("x", b"((5+5))")], project="p", block_size=1, **opts
                )
                with self.assertRaises(OverflowError):
                    graph.fold()
                with self.assertRaises(ValueError):
                    graph.verified_fold()
