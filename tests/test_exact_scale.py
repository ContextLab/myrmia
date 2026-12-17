"""Fixed exactness controls. No model or study access."""

import ast
import io
from pathlib import Path
import random
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from myrmia import evaluate_expression
from myrmia.instances import SCHEMA
from myrmia.ledger import ordered_tree


def reference(source):
    """Independent oracle on generated, shallow ASCII grammar instances."""

    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return node.value
        if isinstance(node, ast.BinOp):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
        raise ValueError("Outside reference grammar")

    return visit(ast.parse(source, mode="eval").body)


class ExactScale(unittest.TestCase):
    def test_million(self):
        # Repeated matching outer delimiters are the identity in the grammar.
        middle = b"12345678 * (981 - 50 * 20) + 4 - 3 * 1"

        def parts():
            yield b"7-2*"
            for _ in range(1000):
                yield b"(" * 1000
            for b in middle:
                yield bytes([b])
            for _ in range(1000):
                yield b")" * 1000
            yield b"+9"

        with TemporaryDirectory() as folder:
            self.assertEqual(
                evaluate_expression(parts(), directory=folder),
                reference(b"7-2*(" + middle + b")+9"),
            )
            self.assertFalse(list(Path(folder).iterdir()))

    def test_nontrivial_spills(self):
        count = 20000
        n = 83
        for i in reversed(range(count)):
            n = i - (2 if i % 71 == 0 else 1) * n
        self.assertEqual(
            evaluate_expression(
                [
                    *(f"{i}-{2 if i % 71 == 0 else 1}*(".encode() for i in range(count)),
                    b"83",
                    b")" * count,
                ]
            ),
            n,
        )

    def test_partitioned_expressions(self):
        rng = random.Random(117)

        def generate(d):
            if d == 0 or rng.randrange(4) == 0:
                return str(rng.randrange(10000000))
            expr = generate(d - 1) + rng.choice([" + ", "-", "*"]) + generate(d - 1)
            return "(" + expr + ")" if rng.randrange(2) else expr

        for _ in range(250):
            text = generate(6).encode()
            step = rng.randrange(1, 18)
            self.assertEqual(
                evaluate_expression(text[i : i + step] for i in range(0, len(text), step)),
                reference(text),
            )
        self.assertEqual(evaluate_expression(io.BytesIO(b" \n002 * (7-10) \t")), -6)

    def test_malformed_and_limits(self):
        for invalid in [
            b"",
            b"()",
            b"1 1",
            b"2(3)",
            b"(1)2",
            b"1+ ",
            b"1*+2",
            b"1/0",
            b"-1",
            b"3^4",
            b")(",
            b"(2",
            b"2)",
            b"1;print(5)",
            b"1\x00",
            b"1+\xff",
            b"1.*",
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                evaluate_expression([invalid])
        with self.assertRaisesRegex(OverflowError, "scratch"):
            evaluate_expression([b"(" * 7000, b"1", b")" * 7000], scratch_bytes=74000)
        for text in (b"256", b"16*16-1", b"255+1-1", b"0-255-1"):
            with self.assertRaisesRegex(OverflowError, "bit limit"):
                evaluate_expression([text], max_bits=8)

        class Nonblocking:
            chunks = iter([b"1+2", None, b"*5", b""])

            def read(self, n):
                return next(self.chunks)

        with self.assertRaises(BlockingIOError):
            evaluate_expression(Nonblocking())

        def failed():
            yield b"1+1"
            raise OSError("Source failed")

        with self.assertRaises(OSError):
            evaluate_expression(failed())

    def test_disk_fanout_and_cycles(self):
        with TemporaryDirectory() as tmp:
            db = sqlite3.connect(Path(tmp) / "large.db")
            self.addCleanup(db.close)
            db.row_factory = sqlite3.Row
            db.executescript(SCHEMA)
            db.execute("PRAGMA cache_size=-256")
            count = 100_000
            root = count + 1
            db.executemany(
                "INSERT INTO nodes(id,role,parent,level) VALUES(?,'read',?,0)",
                ((i, root) for i in range(1, root)),
            )
            db.execute("INSERT INTO nodes(id,role,level) VALUES(?,'write',1)", (root,))
            db.commit()
            for i, row in enumerate(ordered_tree(db, root), 1):
                self.assertEqual(row["id"], i)
                self.assertEqual(row["parent"], root if i < root else None)
            self.assertEqual(i, root)
            for change in ("parent=0", "parent=NULL", "parent=1", "parent=100002"):
                db.execute(f"UPDATE nodes SET {change} WHERE id=1")
                with self.assertRaisesRegex(ValueError, "Orphan"):
                    next(ordered_tree(db, root))
            db.execute("UPDATE nodes SET parent=2 WHERE id=1")
            db.execute("UPDATE nodes SET parent=1,role='merge',level=1 WHERE id=2")
            with self.assertRaisesRegex(ValueError, "cyclic"):
                for _ in ordered_tree(db, root):
                    pass
            db.close()
