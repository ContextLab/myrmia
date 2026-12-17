"""Offline experiment: exact arithmetic over paged sources with forward references.

Run with python -m benchmarks.paged. Each part is a stream of ASCII text with
nonnegative decimal literals, @decimal references, parentheses and binary + - *.
All IDs, literals and intermediate results must fit signed 64 bits. Fail closed
on missing definitions, cycles, syntax errors or overflow. No model is involved.
"""

from benchmarks import study_gate
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
from struct import Struct
from tempfile import TemporaryDirectory, TemporaryFile
from time import perf_counter


def checked(n):
    if not -(1 << 63) <= n < (1 << 63):
        raise OverflowError("Integer outside the supported range")
    return n


def tokens(pages):
    """Carry unfinished tokens across pages, even between @ and its first digit."""
    number, reference = None, False
    for page in pages:
        for c in page:
            if "0" <= c <= "9":
                number = checked((number or 0) * 10 + int(c))
                continue
            if number is not None:
                yield ("ref" if reference else "number"), number
                number, reference = None, False
            if reference:
                raise ValueError("Expected digits after @")
            if c == "@":
                reference = True
            elif c in "+-*()":
                yield c, None
            elif c not in " \t\r\n":
                raise ValueError(f"Unexpected character {c!r}")
    if number is not None:
        yield ("ref" if reference else "number"), number
    elif reference:
        raise ValueError("Expected digits after @")


class Frames:
    """A LIFO stack with one block of suspended parent expressions in memory."""

    record = Struct("<qq?")
    block = (4096 // record.size) * record.size

    def __init__(self, file):
        self.file = file
        self.buffer = bytearray()
        self.depth = self.peak = 0

    def push(self, total, factor, subtract):
        if len(self.buffer) == self.block:
            self.file.write(self.buffer)
            self.buffer.clear()
        self.buffer.extend(self.record.pack(total, factor, subtract))
        self.depth += 1
        self.peak = max(self.peak, self.depth)

    def pop(self):
        if not self.depth:
            raise ValueError("Unmatched closing parenthesis")
        if not self.buffer:
            self.file.seek(-self.block, 1)
            self.buffer.extend(self.file.read(self.block))
            self.file.seek(-self.block, 1)
        frame = self.record.unpack_from(self.buffer, -self.record.size)
        del self.buffer[-self.record.size :]
        self.depth -= 1
        return frame


def evaluate(pages, resolve, stack):
    """Finish each product before applying its pending binary + or -."""
    total, factor, subtract, value = 0, 1, False, None

    def finish_term():
        # Negating a factor early changes which signed 64-bit operations overflow.
        product = checked(factor * value)
        return checked(total - product if subtract else total + product)

    for token, n in tokens(pages):
        if value is None:
            if token == "(":
                stack.push(total, factor, subtract)
                total, factor, subtract = 0, 1, False
            elif token == "number":
                value = n
            elif token == "ref":
                value = resolve(n)
            else:
                raise ValueError("Expected an operand")
        elif token == "*":
            factor = checked(factor * value)
            value = None
        elif token in ("+", "-", ")"):
            result = finish_term()
            if token == ")":
                total, factor, subtract = stack.pop()
                value = result
            else:
                total, factor, subtract, value = result, 1, token == "-", None
        else:
            raise ValueError("Expected an operator")
    if stack.depth or value is None:
        raise ValueError("Incomplete expression")
    return finish_term()


@contextmanager
def _run_transaction(db):
    """Publish all rows together, including on connections in autocommit mode."""
    db.execute("SAVEPOINT paged_run")
    try:
        yield
        db.execute("RELEASE paged_run")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK TO paged_run")
            db.execute("RELEASE paged_run")
        raise


def release_page(db, dependency, *, after, limit=256):
    """Update one page of consumers in the run transaction. None means EOF."""
    if type(limit) is not int or limit < 1:
        raise ValueError("Expected a positive consumer limit")
    rows = db.execute(
        "SELECT consumer FROM needs WHERE dependency=? AND consumer>? ORDER BY consumer LIMIT ?",
        (dependency, after, limit),
    ).fetchall()
    db.executemany("UPDATE parts SET pending=pending-1 WHERE id=?", rows)
    return rows[-1][0] if len(rows) == limit else None


def solve(db, parts, *, page_size=4096):
    """Use a fresh file database. Supply (integer ID, iterable of text pieces) pairs."""
    if type(page_size) is not int or page_size < 1:
        raise ValueError("Expected a positive page size")
    # executescript can implicitly commit the caller's open transaction.
    db.execute(
        "CREATE TABLE parts(id INTEGER PRIMARY KEY, pending INTEGER, result INTEGER, step INTEGER)"
    )
    db.execute("CREATE INDEX ready ON parts(pending, id) WHERE result IS NULL")
    db.execute(
        "CREATE TABLE pages(part INTEGER, seq INTEGER, body TEXT, PRIMARY KEY(part,seq)) WITHOUT ROWID"
    )
    db.execute(
        "CREATE TABLE needs(consumer INTEGER, dependency INTEGER, PRIMARY KEY(consumer,dependency)) WITHOUT ROWID"
    )
    db.execute("CREATE INDEX consumers ON needs(dependency,consumer)")

    def pages(key):
        for (text,) in db.execute("SELECT body FROM pages WHERE part=? ORDER BY seq", (key,)):
            yield text

    def resolve(key):
        (answer,) = db.execute("SELECT result FROM parts WHERE id=?", (key,)).fetchone()
        if answer is None:
            raise ValueError(f"Unresolved dependency @{key}")
        return answer

    with _run_transaction(db), TemporaryFile() as file:
        stack = Frames(file)
        for key, pieces in parts:
            if type(key) is not int or key < 0:
                raise ValueError("Expected nonnegative part IDs")
            db.execute("INSERT INTO parts(id) VALUES (?)", (key,))
            seq = 0
            for piece in pieces:
                for start in range(0, len(piece), page_size):
                    db.execute(
                        "INSERT INTO pages VALUES (?,?,?)",
                        (key, seq, piece[start : start + page_size]),
                    )
                    seq += 1
            # Deduplicate scheduling edges. Each occurrence still counts in arithmetic.
            db.executemany(
                "INSERT OR IGNORE INTO needs VALUES (?,?)",
                ((key, n) for op, n in tokens(pages(key)) if op == "ref"),
            )
        missing = db.execute(
            "SELECT dependency FROM needs LEFT JOIN parts ON dependency=id WHERE id IS NULL LIMIT 1"
        ).fetchone()
        if missing:
            raise ValueError(f"Missing part @{missing[0]}")
        db.execute("UPDATE parts SET pending=(SELECT count(*) FROM needs WHERE consumer=parts.id)")
        step = 0
        while row := db.execute(
            "SELECT id FROM parts WHERE result IS NULL AND pending=0 ORDER BY id LIMIT 1"
        ).fetchone():
            key = row[0]
            value = evaluate(pages(key), resolve, stack)
            step += 1
            db.execute("UPDATE parts SET result=?, step=? WHERE id=?", (value, step, key))
            # A shared definition can have more consumers than fit in memory.
            after = -1
            while after is not None:
                after = release_page(db, key, after=after)
        if db.execute("SELECT 1 FROM parts WHERE result IS NULL LIMIT 1").fetchone():
            raise ValueError("Cyclic dependencies")
        return stack.peak


def nested(depth):
    for char in "()":
        for start in range(0, depth, 4096):
            yield char * min(depth - start, 4096)
        if char == "(":
            yield "2 + 3 * (17 - 5)"


def example(depth, references):
    yield 1, ["@3 + @4 + @5 + @6 + @7"]
    yield 2, ["(@3 - @4) * @5 + @6 - @7"]
    yield 3, ["12"]
    yield 4, ["4"]
    yield 5, ["2"]

    # One reference token can itself span arbitrarily many pages. Leading
    # zeroes are significant for token boundaries, but do not change the ID.
    def long_reference():
        yield "@"
        for start in range(0, depth, 4096):
            yield "0" * min(depth - start, 4096)
        yield "8 + 1"

    yield 6, long_reference()
    yield 7, ["2 * @8"]
    yield 8, nested(depth)
    yield 9, (("+" if i else "") + f"@{i + 10}" for i in range(references))
    for i in range(references):
        yield i + 10, ["1"]


def shared_chain(consumers, length):
    """Many consumers depend on the first result of a long forward chain."""
    first = consumers + 1
    for key in range(1, first):
        yield key, [f"@{first}+@{first}"]
    for key in range(first, first + length):
        yield key, [f"@{key + 1}+1"]
    yield first + length, ["0"]


@contextmanager
def experiment(parts):
    study_gate.legacy_entry("paged.experiment")
    with TemporaryDirectory() as tmp, closing(sqlite3.connect(Path(tmp, "pages.db"))) as db:
        db.execute("PRAGMA cache_size = -1024")
        db.execute("PRAGMA temp_store = FILE")
        start = perf_counter()
        peak = solve(db, parts, page_size=257)
        print("Solve time in seconds", round(perf_counter() - start, 3))
        print("Database bytes", Path(tmp, "pages.db").stat().st_size)
        yield db, peak


if __name__ == "__main__":
    study_gate.legacy_entry("paged.main")
    with experiment(example(1_000_000, 100_000)) as (db, peak):
        results = dict(db.execute("SELECT id,result FROM parts WHERE id<=9"))
        assert results == {1: 133, 2: -21, 3: 12, 4: 4, 5: 2, 6: 39, 7: 76, 8: 38, 9: 100000}
        print("Results", results)
        print(
            "Evaluation order",
            [r[0] for r in db.execute("SELECT id FROM parts WHERE id<=9 ORDER BY step")],
        )
        print("Maximum depth", peak)
        print("Stack block size in bytes", Frames.block)
        print("Largest page", db.execute("SELECT max(length(body)) FROM pages").fetchone()[0])
        print("Distinct edges", db.execute("SELECT count(*) FROM needs").fetchone()[0])

    consumers, length = 100_000, 20_000
    with experiment(shared_chain(consumers, length)) as (db, peak):
        (resolved,) = db.execute(
            "SELECT count(*) FROM parts WHERE id<=? AND result=? AND pending=0 AND step>?",
            (consumers, 2 * length, length + 1),
        ).fetchone()
        assert resolved == consumers
        print("Consumers resolved after", length, "additions", resolved)
