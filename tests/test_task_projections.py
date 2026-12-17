"""Synthetic ordered observations before implementing the new runtime."""

from dataclasses import replace
import unittest

from benchmarks import task_projections as p


class Projections(unittest.TestCase):
    def test_lucky_result_is_not_a_plan(self):
        steps = (("write", 1), ("select", 1), ("edit", 1))
        expected = p.Query("Ada", "all", "person", "name", steps)
        first, middle, last = (("edge", *step) for step in steps)
        join = ("join", "target", "source")
        tree = (join, (join, first, middle), last)
        result = p.Path("Ada", "all", "person", "name", tree, ("Cal",))
        p.path(expected, ("Cal",), result)
        p.path(expected, ("Cal",), replace(result, tree=(join, first, (join, middle, last))))
        for field, bad in [
            ("start", "Ben"),
            ("binder", "other"),
            ("unit", "count"),
            ("tree", (("join", "source", "source"), (join, first, middle), last)),
            ("tree", (join, (("join", "source", "target"), first, middle), last)),
            ("quantifier", "some"),
            ("tree", (join, first, last)),
            ("tree", (join, first, (join, ("edge", "select", 2), last))),
            ("tree", (join, middle, (join, first, last))),
            ("tree", (join, first, middle, last)),
            ("answer", ("Cal", "Cal")),
            ("answer", ()),
        ]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                p.path(expected, ("Cal",), replace(result, **{field: bad}))

    def test_five_routes_and_failed_probe(self):
        for window in (512, 1024, 4096):
            for demand, cost, covered, expected in (
                (1, 10, True, ()),
                (3, 10, True, ("task",)),
                (1, window, True, ("object",)),
                (3, window, True, ("object", "task")),
                (3, window, False, ("unavailable",)),
            ):
                key = p.Fit(demand, 2, cost, window, 120, covered)
                p.route(key, expected)
                if len(expected) == 2:
                    p.route(key, expected[::-1])
                for wrong in [
                    expected + ("task",),
                    ("retry",),
                    ("task",) if expected != ("task",) else (),
                ]:
                    with self.assertRaises(ValueError):
                        p.route(key, wrong)

    def test_public_views(self):
        for size in ((1440, 900), (390, 844)):
            expected = p.Screen(
                size,
                "task-root",
                "object-root",
                ("child", "result"),
                (("child", "object-root"), ("result", "child")),
                ("Unknown reliability", "Uses checked arithmetic"),
                b"Report",
                ("Summary", "Source"),
            )
            valid = p.Observation(expected, ((1, 2), (3, 4)), (2, 3), 4, 4, 0, 0, 0, b"Report")
            p.board(expected, 4, valid)
            for field, bad in dict(
                snapshot=replace(expected, links=expected.links[:1]),
                updates=((1, 2), (4,)),
                reconnect=(1, 3),
                current=3,
                rendered=3,
                leaked=1,
                unreachable=1,
                unsafe=1,
                download=b"draft",
            ).items():
                with self.assertRaises(ValueError):
                    p.board(expected, 4, replace(valid, **{field: bad}))
            for field, bad in dict(
                size=size[::-1],
                tasks="",
                objects="",
                labels=(),
                nodes=("child",),
                markdown=("unparsed",),
                body=b"draft",
            ).items():
                with self.assertRaises(ValueError):
                    p.board(expected, 4, replace(valid, snapshot=replace(expected, **{field: bad})))

    def test_clean_package_and_no_import_installs(self):
        states = ("import", "first-request", "second-request")
        for package in ("sdist", "wheel"):
            for present in (True, False):
                calls = tuple((s, int(not present and s == "first-request")) for s in states)
                obs = p.Package(package, True, "v1", "v1", calls, 0, 0)
                p.package(package, "v1", present, obs)
                for field, bad in dict(
                    kind="checkout",
                    isolated=False,
                    source="old",
                    loaded="old",
                    attempts=(("import", 1), *calls[1:]),
                    failures=1,
                    skipped=1,
                ).items():
                    with self.assertRaises(ValueError):
                        p.package(package, "v1", present, replace(obs, **{field: bad}))

    def test_finite_operators_have_independent_witnesses(self):
        docs = (("A", "b", 9), ("A", "a", 8), ("B", "a", 9), ("A", "b", 9))
        values = {
            "union": ("a", "b"),
            "intersection": ("a",),
            "every_some": True,
            "some_every": True,
            "ordered": ("b", "a", "a", "b"),
            "maximum": (9, (0, 2, 3)),
        }
        p.finite(("A", "B"), docs, values)
        for k, v in dict(
            union=("b",),
            intersection=("a", "b"),
            every_some=1,
            some_every=False,
            ordered=("a", "a", "b", "b"),
            maximum=(9, (0, 2)),
        ).items():
            with self.subTest(key=k), self.assertRaises(ValueError):
                p.finite(("A", "B"), docs, {**values, k: v})
        different = (docs[0], docs[2])
        changed = {
            **values,
            "intersection": (),
            "ordered": ("b", "a"),
            "some_every": False,
            "maximum": (9, (0, 1)),
        }
        p.finite(("A", "B"), different, changed)
        with self.assertRaises(ValueError):
            p.finite(("A", "B"), different, {**changed, "every_some": False, "some_every": True})
        empty = dict(
            union=(), intersection=(), every_some=False, some_every=False, ordered=(), maximum=None
        )
        p.finite(("A", "B"), (), empty)
        with self.assertRaises(ValueError):
            p.finite(("A", "B"), (), dict(empty, maximum=(0, ())))
