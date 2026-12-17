"""E1. Public staging and reads, controller-only receipts, hostile input mutations."""

from dataclasses import replace
import io
import sqlite3
import tempfile
import unittest

from benchmarks.task_cases import exact
from myrmia import Client


def edges(g, item, role=None, reverse=False, limit=2):
    token = None
    while True:
        page = g.page(item, role=role, reverse=reverse, limit=limit, cursor=token)
        assert len(page.edges) <= limit
        yield from page.edges
        token = page.cursor
        if token is None:
            break


class Graph(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.client = Client(self.folder)
        self.addCleanup(lambda: self.client.close())
        self.goal = (
            "Exclude draft 7. "
            + "Apply rule 2. " * 5000
            + "Even if a draft passes rule 2, exclude it."
        )
        self.raw = (b"", b"repeat", b"repeat", "é\r\né\n🌍".encode())

    def stage(self, values=None, **kwargs):
        return self.client.stage_task(
            self.goal,
            [("same", io.BytesIO(d)) for d in (self.raw if values is None else values)],
            project="library",
            **kwargs,
        )

    def reopen(self, g):
        self.client.close()
        with self.assertRaises(RuntimeError):
            g.get(g.root)
        self.client = Client(self.folder)
        return self.client.complete_reader.task_graph(g.id, project="library")

    def test_exact_reconstruction_reopens_every_cut(self):
        for cut in range(1, len(self.raw[-1]) + 1):
            g = self.stage(block_size=cut, request_block=512, fanout=3)
            root = g.root
            g = self.reopen(g)
            self.assertEqual(g.root, root)
            src = tuple(g.sources())
            self.assertEqual(len(src), 5)
            self.assertEqual(len(set(src)), 5)
            self.assertEqual(tuple(g.get(s).info["label"] for s in src[1:]), ("same",) * 4)
            self.assertEqual(b"".join(g.stream(src[0])), self.goal.encode())
            pages = []
            for i, s in enumerate(src[1:]):
                self.assertEqual(b"".join(g.stream(s)), self.raw[i])
                for leaf in g.leaves(s):
                    n = g.get(leaf)
                    pages.append((i, n.info["start"], n.data))
                    self.assertEqual(n.info["end"] - n.info["start"], len(n.data))
            self.assertTrue(exact(self.raw, pages))
            self.assertEqual(g.coverage()["delivered"], 0)
            self.assertEqual(
                g.coverage()["bytes"], sum(map(len, self.raw)) + len(self.goal.encode())
            )
            self.assertFalse(g.coverage()["complete"])
            self.assertEqual(tuple(e.target for e in edges(g, g.root, "input")), (g.objects,))

    def test_deep_navigation_stale_cursor(self):
        for count in (1, 2, 31, 32, 33):
            g = self.stage([b"a" * count], block_size=1, fanout=32)
            text = list(g.sources())[-1]
            self.assertEqual(len(list(g.leaves(text))), count)
            self.assertEqual(len(list(edges(g, text, "part"))), count if count <= 32 else 2)
            g = self.reopen(self.stage([b"a" * count], block_size=1, fanout=33))
            text = list(g.sources())[-1]
            self.assertEqual(len(list(edges(g, text, "part", limit=7))), count)
        g = self.stage([b"ab" * 129], block_size=1, fanout=2)
        g = self.reopen(g)
        top = g.objects
        stack = [(top, 0)]
        visited = set()
        depth = 0
        while stack:
            ref, n = stack.pop()
            depth = max(depth, n)
            self.assertNotIn(ref, visited)
            visited.add(ref)
            for edge in edges(g, ref, "part", limit=1):
                self.assertEqual(tuple(edges(g, edge.target, "part", True)), (edge,))
                stack.append((edge.target, n + 1))
        self.assertGreaterEqual(depth, 8)
        self.assertTrue(set(g.sources()) <= visited)
        self.assertEqual(len(visited), g.audit()["objects"])
        p = g.page(top, role="part", limit=1)
        self.assertTrue(p.cursor)
        self.assertEqual(g.page(top, role="part", limit=1, cursor=p.cursor).cursor, None)
        for bad in (dict(reverse=True), dict(role=None), dict(limit=True), dict(limit=0)):
            options = dict(limit=1, cursor=p.cursor, role="part")
            with self.assertRaises(ValueError):
                g.page(top, **(options | bad))
        with self.assertRaises(ValueError):
            g.page(top, role="part", cursor=p.cursor + "A")
        child = g._task(g.root, "lookup", {"question": "first word"})
        with self.assertRaises(ValueError):
            g.page(top, role="part", limit=1, cursor=p.cursor)
        leaf = list(g.leaves(list(g.sources())[-1]))[-1]
        g._link(child, leaf, "uses")
        self.assertEqual([e.target for e in edges(g, child, "uses")], [leaf])
        self.assertEqual([e.source for e in edges(g, leaf, "uses", True)], [child])
        reopened = self.reopen(g)
        self.assertEqual([e.source for e in edges(reopened, leaf, "uses", True)], [child])
        self.assertEqual([e.target for e in edges(reopened, g.root, "subtask")], [child])
        self.assertEqual([e.target for e in edges(reopened, child, "uses")], [leaf])

    def test_authorization_and_stale_results(self):
        g = self.stage()
        other = self.stage()
        with self.assertRaises(ValueError):
            self.client.task_graph(g.id, project="another")
        with self.assertRaises(ValueError):
            self.client.task_graph("../other", project="library")
        bad = [other.root]
        for field, value in dict(
            project="x",
            run=other.id,
            kind="object",
            number=True,
            revision=2,
            scope="near",
            digest="0" * 64,
        ).items():
            bad.append(replace(g.root, **{field: value}))
        for ref in bad:
            with self.assertRaises(ValueError):
                g.get(ref)
            with self.assertRaises(ValueError):
                g._link(g.root, ref, "uses")
        child = g._task(g.root, "lookup", {"name": "A"})
        a = g._result(child, {"v": "one"}, [g.objects])
        b = g._result(g.root, {"v": "child"}, [a])
        c = g._result(g.root, {"v": "other"}, [g.objects])
        a2 = g._result(child, {"v": "two"}, [g.objects], previous=a)
        self.assertEqual((a.number, a.revision + 1), (a2.number, a2.revision))
        for stale in (a, b):
            with self.assertRaises(ValueError):
                g.get(stale)
            with self.assertRaises(ValueError):
                g._result(g.root, {}, [stale])
        self.assertEqual(g.get(c).info, {"v": "other"})
        self.assertEqual(g.get(a2).info, {"v": "two"})
        g = self.reopen(g)
        with self.assertRaises(ValueError):
            g.get(b)
        self.assertEqual(g.get(c).info, {"v": "other"})

    def test_credit_requires_actual_leaf_and_receipt(self):
        g = self.stage(block_size=3)
        leaves = [x for s in g.sources() for x in g.leaves(s)]
        self.assertGreater(len(leaves), 8)
        for leaf in leaves:
            data = g.get(leaf).data
            receipt = {"call": leaf.number}
            with self.assertRaises(ValueError):
                g._credit(leaf, data, receipt, lambda *args: False)
            with self.assertRaises(ValueError):
                g._credit(leaf, data + b"!", receipt, lambda *args: True)
            self.assertFalse(g.coverage()["complete"])
            self.assertTrue(
                g._credit(leaf, data, receipt, lambda a, d, r: (a, d, r) == (leaf, data, receipt))
            )
            self.assertFalse(g._credit(leaf, data, receipt, lambda *args: True))
        g = self.reopen(g)
        self.assertTrue(g.coverage()["complete"])
        self.assertEqual(g.coverage()["delivered"], g.coverage()["bytes"])
        self.assertEqual(g.coverage()["accepted"], len(leaves))

    def test_mutation_is_never_published(self):
        for edit in (
            "UPDATE entries SET raw=x'33' WHERE role='fragment'",
            "DELETE FROM entries WHERE role='part'",
            "DELETE FROM entries WHERE source=2 AND role='part' AND pos=3",
            "UPDATE entries SET pos=5-pos WHERE source=2 AND role='part' AND pos IN (2,3)",
            """UPDATE entries SET meta=replace(meta,'"end":6','"end":5')
                WHERE role='fragment' AND meta LIKE '%"index":1,%'""",
            "UPDATE entries SET pos=100 WHERE role='part'",
            "UPDATE entries SET source=2 WHERE role='part'",
            "UPDATE entries SET meta='{}' WHERE role='fragment'",
            "UPDATE entries SET revision=2 WHERE seq=1",
            "UPDATE entries SET kind='object' WHERE seq=1",
        ):
            with self.subTest(edit=edit):
                g = self.stage()
                db = sqlite3.connect(g.path)
                try:
                    with db:
                        self.assertGreater(db.execute(edit).rowcount, 0)
                finally:
                    db.close()
                with self.assertRaises(ValueError):
                    g.get(g.root)
                with self.assertRaises(ValueError):
                    self.client.task_graph(g.id, project="library")

    def test_bad_input_and_failure_atomicity(self):
        for options in [
            dict(block_size=0),
            dict(fanout=1),
            dict(fanout=True),
            dict(request_block=0),
            dict(block_size=2**32),
        ]:
            with self.assertRaises(ValueError):
                self.stage(**options)
        with self.assertRaises(ValueError):
            self.stage([b"prefix", b"\xf0\x9f"], block_size=1)
        self.assertEqual(self.client.complete_reader.task_runs(project="library"), [])

    def test_submission_identity_before_stream_callbacks(self):
        second = io.BytesIO(b"later")

        class Mutation(io.BytesIO):
            def read(self, size):
                second.seek(0)
                second.write(b"other")
                return super().read(size)

        with self.assertRaisesRegex(ValueError, "changed"):
            self.client.stage_task(
                "query", [("a", Mutation(b"first")), ("b", second)], project="library"
            )

        class Pop(io.BytesIO):
            def read(self, size):
                if len(items) > 1:
                    items.pop()
                return super().read(size)

        items = [("first", Pop(b"test")), ("second", b"two")]
        g = self.client.stage_task("query", items, project="library")
        self.assertEqual(
            [b"".join(g.stream(src)) for src in g.sources()], [b"query", b"test", b"two"]
        )
        self.assertEqual(self.client.complete_reader.task_runs(project="library"), [g.id])
        self.assertEqual(self.client.complete_reader.task_runs(project="elsewhere"), [])

    def test_parallel_views_and_cursor_binding(self):
        g = self.stage()
        mirror = self.client.task_graph(g.id, project="library")
        self.assertEqual(g.audit(), mirror.audit())
        cursor = g.page(g.objects, limit=1).cursor
        self.assertIsNotNone(cursor)
        with self.assertRaises(ValueError):
            self.stage().page(g.objects, limit=1, cursor=cursor)
        parent = g.root
        for i in range(10):
            child = g._task(parent, "constraint", {"span": i})
            self.assertEqual(mirror.get(child).info["span"], i)
            parent = child
        with self.assertRaises(ValueError):
            mirror.page(mirror.objects, limit=1, cursor=cursor)
        g._link(parent, mirror.objects, "uses")
        self.assertEqual([e.source for e in edges(mirror, g.objects, "uses", True)], [parent])
        self.assertEqual(mirror.audit()["tasks"], 11)

    def test_path_and_short_read(self):
        from pathlib import Path

        path = Path(self.folder) / "mixed.txt"
        path.write_bytes(self.raw[-1])

        class Short(io.BytesIO):
            def read(self, size):
                return super().read(min(1, size))

        g = self.client.stage_task(
            "inspect", [path, ("same", Short(self.raw[-1]))], project="library"
        )
        path.unlink()
        self.assertEqual(
            [b"".join(g.stream(src)) for src in g.sources()],
            [b"inspect", self.raw[-1], self.raw[-1]],
        )

    def test_offline_file_change_invalidates_cached_graph(self):
        for size in (100, 5000000):
            data = b"local-file-marker" + b"a" * size
            g = self.stage([data])
            first = next(g.leaves(tuple(g.sources())[1]))
            g.audit()
            before = g.path.read_bytes()
            corrupted = before.replace(b"local-file-marker", b"local-file-change")
            self.assertNotEqual(before, corrupted)
            g.path.write_bytes(corrupted)
            with self.assertRaises(ValueError):
                g.get(first)
            with self.assertRaises(ValueError):
                g.audit()

    def test_early_stream_mutation(self):
        from pathlib import Path

        for mode in ("path", "stream"):
            later = Path(self.folder) / "item" if mode == "path" else io.BytesIO(b"later")
            if mode == "path":
                later.write_bytes(b"later")

            class Early(io.BytesIO):
                changed = False

                def fileno(self):
                    if not self.changed:
                        self.changed = True
                        if mode == "path":
                            later.write_bytes(b"other")
                        else:
                            later.write(b"other")
                    return super().fileno()

            items = [("first", Early(b"hi")), later if mode == "path" else ("last", later)]
            with self.assertRaisesRegex(ValueError, "changed"):
                self.client.stage_task("query", items, project="library")

    def test_generator_is_bounded_and_size_checked(self):
        import tracemalloc

        class Shortened(io.BytesIO):
            def read(self, n=-1):
                return super().read(n)[:-1]

        with self.assertRaises(ValueError):
            self.client.stage_task("read", iter([("item", Shortened(b"abc"))]), project="library")
        tracemalloc.start()
        try:
            items = ((str(n), bytes([65 + n]) * (1 << 20)) for n in range(12))
            g = self.client.stage_task("read", items, project="library", block_size=65536)
            self.assertEqual(len(tuple(g.sources())), 13)
            self.assertLess(tracemalloc.get_traced_memory()[1], 6 << 20)
        finally:
            tracemalloc.stop()

    def test_reopen_with_cursor_and_walk_collection(self):
        for width in (2, 3, 32):
            originals = [f"file {i}".encode() for i in range(165)]
            g = self.stage(originals, fanout=width)
            first = g.page(g.objects, limit=1)
            self.assertTrue(first.cursor)
            g = self.reopen(g)
            second = g.page(g.objects, limit=1, cursor=first.cursor)
            self.assertEqual(second.edges[0].position, 1)
            stack = [g.objects]
            seen = []
            while stack:
                current = stack.pop()
                if g.get(current).role == "source":
                    seen.append(current)
                else:
                    parts = list(edges(g, current, "part", limit=1))
                    self.assertLessEqual(len(parts), width)
                    self.assertEqual([x.position for x in parts], list(range(len(parts))))
                    stack.extend(x.target for x in reversed(parts))
            self.assertEqual(seen, list(g.sources()))
            self.assertEqual([b"".join(g.stream(s)) for s in seen[1:]], originals)
