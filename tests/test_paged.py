"""Boundaries are storage decisions. They cannot change arithmetic or dependencies."""

from contextlib import closing
import sqlite3
from tempfile import TemporaryFile
import unittest

from benchmarks.paged import Frames, evaluate, example, release_page, shared_chain, solve


class PagedExpressions(unittest.TestCase):
    def test_every_partition_including_inside_a_reference_and_a_literal(self):
        text = "12*(@34-5)+6"
        with TemporaryFile() as file:
            stack = Frames(file)
            for mask in range(1 << (len(text) - 1)):
                cuts = [0] + [i for i in range(1, len(text)) if mask & (1 << (i - 1))]
                pages = (text[a:b] for a, b in zip(cuts, cuts[1:] + [len(text)]))
                self.assertEqual(evaluate(pages, {34: 9}.__getitem__, stack), 54, mask)

    def test_shared_and_forward_dependencies(self):
        for size in (1, 17, 4096):
            with closing(sqlite3.connect("")) as db:
                peak = solve(db, example(2000, 1000), page_size=size)
                self.assertEqual(peak, 2001)
                self.assertEqual(
                    dict(db.execute("SELECT id,result FROM parts WHERE id<=9")),
                    {1: 133, 2: -21, 3: 12, 4: 4, 5: 2, 6: 39, 7: 76, 8: 38, 9: 1000},
                )
                steps = dict(db.execute("SELECT id,step FROM parts WHERE id<=8"))
                for a, b in db.execute("SELECT consumer,dependency FROM needs WHERE consumer<=8"):
                    self.assertGreater(steps[a], steps[b])

    def test_many_consumers_share_one_definition(self):
        with closing(sqlite3.connect("")) as db:
            solve(db, shared_chain(1000, 2000), page_size=1)
            self.assertEqual(
                db.execute(
                    "SELECT count(*) FROM parts WHERE result=4000 AND pending=0 AND step>2001"
                ).fetchone(),
                (1000,),
            )

    def test_resume_consumer_pages_with_sparse_ids_and_zero(self):
        with closing(sqlite3.connect("")) as db:
            db.execute("CREATE TABLE parts(id INTEGER PRIMARY KEY, pending INTEGER)")
            db.execute("CREATE TABLE needs(consumer INTEGER, dependency INTEGER)")
            db.executemany("INSERT INTO parts VALUES (?, 2)", [(0,), (7,), (30,), (91,)])
            db.execute("INSERT INTO needs SELECT id, 10 FROM parts")
            db.execute("INSERT INTO needs SELECT id, 20 FROM parts")
            after = release_page(db, 10, after=-1, limit=1)
            self.assertEqual(after, 0)
            self.assertEqual(db.execute("SELECT sum(pending) FROM parts").fetchone(), (7,))
            after = release_page(db, 10, after=after, limit=2)
            self.assertEqual(after, 30)
            self.assertIsNone(release_page(db, 10, after=after, limit=2))
            self.assertEqual(db.execute("SELECT DISTINCT pending FROM parts").fetchall(), [(1,)])

    def test_distinct_frames_across_spills_and_reuse(self):
        with TemporaryFile() as file:
            stack = Frames(file)
            capacity = stack.block // stack.record.size
            for depth in (capacity + 1, 1025, capacity, 999):
                expr = "".join(f"{i} - (" for i in range(depth)) + "7" + ")" * depth
                expected = 7
                for i in reversed(range(depth)):
                    expected = i - expected
                self.assertEqual(evaluate(iter(expr), None, stack), expected)

    def test_subtraction_checks_product_before_applying_sign(self):
        minimum = "(0-9223372036854775807-1)"
        for size in (1, 4096):
            with self.subTest(size=size), closing(sqlite3.connect("")) as db:
                solve(db, [(1, [f"{minimum}-{minimum}"])], page_size=size)
                self.assertEqual(db.execute("SELECT result FROM parts").fetchone(), (0,))
            for expr in ("0-4611686018427387904*2*0", f"0-{minimum}"):
                with self.subTest(size=size, expr=expr), closing(sqlite3.connect("")) as db:
                    with self.assertRaises(OverflowError):
                        solve(db, [(1, [expr])], page_size=size)

    def test_failed_run_rolls_back_even_in_autocommit_mode(self):
        with closing(sqlite3.connect("", isolation_level=None)) as db:
            with self.assertRaisesRegex(ValueError, "Expected an operand"):
                solve(db, [(1, ["3"]), (2, ["@1+()"])])
            for table in ("parts", "pages", "needs"):
                self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone(), (0,))
            self.assertFalse(db.in_transaction)

    def test_solve_preserves_callers_transaction(self):
        with closing(sqlite3.connect("")) as db:
            db.execute("BEGIN")
            solve(db, [(1, ["7"])])
            self.assertTrue(db.in_transaction)
            db.rollback()
            self.assertIsNone(
                db.execute("SELECT name FROM sqlite_master WHERE name='parts'").fetchone()
            )

    def test_repeated_references_count_once_for_scheduling(self):
        with closing(sqlite3.connect("")) as db:
            solve(db, [(1, ["@", "2+@2*@2"]), (2, ["5"])], page_size=1)
            self.assertEqual(db.execute("SELECT * FROM needs").fetchall(), [(1, 2)])
            self.assertEqual(db.execute("SELECT result FROM parts WHERE id=1").fetchone(), (30,))

    def test_invalid_inputs_never_publish_partial_results(self):
        for bad, error in [
            ("@99", ValueError),
            ("@2", ValueError),
            ("@", ValueError),
            ("@ 1", ValueError),
            ("1 + 2)", ValueError),
            ("((1)", ValueError),
            ("1 2", ValueError),
            ("2(3)", ValueError),
            ("3 *", ValueError),
            ("()", ValueError),
            ("3/0", ValueError),
            ("9223372036854775807+1", OverflowError),
        ]:
            with self.subTest(bad=bad), closing(sqlite3.connect("")) as db:
                with self.assertRaises(error):
                    solve(db, [(1, ["3"]), (2, [bad])], page_size=1)
                self.assertEqual(db.execute("SELECT count(*) FROM parts").fetchone(), (0,))
        with closing(sqlite3.connect("")) as db:
            with self.assertRaisesRegex(ValueError, "Cyclic"):
                solve(db, [(1, ["@2"]), (2, ["@1"])])
