"""Controller-owned task and object graphs, persisted per input revision.

Journal rows are append-only. The trusted controller keeps run authorization,
the cursor key and the last committed chain head in a separate catalog. Both
files are committed in one SQLite rollback-journal transaction. The system
does not defend against a compromised controller or rollback of both files.
"""

from __future__ import annotations

import codecs
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import hmac
import io
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading


def require(condition, reason="Invalid graph reference"):
    if not condition:
        raise ValueError(reason)


def _json(value):
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    )


def _id(value):
    return type(value) is str and bool(value.strip()) and len(value.encode()) <= 4096


def _integer(value, low=1, high=2**63 - 1):
    return type(value) is int and low <= value <= high


@dataclass(frozen=True)
class Ref:
    project: str
    run: str
    kind: str
    number: int
    revision: int
    scope: str
    digest: str


@dataclass(frozen=True)
class Node:
    ref: Ref
    role: str
    info: dict
    data: bytes


@dataclass(frozen=True)
class Edge:
    source: Ref
    target: Ref
    role: str
    position: int


@dataclass(frozen=True)
class Page:
    edges: tuple[Edge, ...]
    cursor: str | None


_SCHEMA = """
CREATE TABLE graph.entries(
 seq INTEGER PRIMARY KEY, kind TEXT NOT NULL, number INTEGER NOT NULL,
 revision INTEGER NOT NULL, scope TEXT NOT NULL, role TEXT NOT NULL,
 source INTEGER NOT NULL, target INTEGER NOT NULL, pos INTEGER NOT NULL,
 meta TEXT NOT NULL, raw BLOB NOT NULL, digest TEXT NOT NULL,
 UNIQUE(number,revision));
CREATE INDEX graph.outgoing ON entries(source,kind,role,seq);
CREATE INDEX graph.incoming ON entries(target,kind,role,seq);
CREATE INDEX graph.from_node ON entries(source,kind,seq);
CREATE INDEX graph.to_node ON entries(target,kind,seq);
CREATE INDEX graph.origin ON entries(kind,role,seq);
CREATE UNIQUE INDEX graph.once ON entries(source,kind) WHERE kind IN ('accept','retire');
"""
_CATALOG = """CREATE TABLE IF NOT EXISTS graphs(
 id TEXT PRIMARY KEY, project TEXT NOT NULL, key BLOB NOT NULL,
 count INTEGER NOT NULL, head TEXT NOT NULL)"""
_EDITIONS = """CREATE TABLE IF NOT EXISTS editions(
 id TEXT PRIMARY KEY, parent TEXT UNIQUE, version INTEGER NOT NULL,
 request TEXT NOT NULL, prelude TEXT NOT NULL, completion TEXT)"""
_TYPES = ("task", "object", "result", "note", "request", "proof", "execution")


def _folder(reader):
    if reader.closed:
        raise RuntimeError("Reader is closed")
    return Path(reader.controller.store.state_dir) / "graphs"


def runs(reader, project):
    require(_id(project))
    path = _folder(reader) / "catalog.db"
    if not path.exists():
        return []
    require(path.is_file() and not path.is_symlink())
    db = sqlite3.connect(path)
    try:
        current = ""
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='editions'"
        ).fetchone():
            current = " AND NOT EXISTS (SELECT 1 FROM editions WHERE parent=graphs.id)"
        return [
            r[0]
            for r in db.execute(
                "SELECT id FROM graphs WHERE project=?" + current + " ORDER BY rowid", (project,)
            )
        ]
    finally:
        db.close()


def _chain(prior, values, raw):
    h = sha256(bytes.fromhex(prior))
    h.update(_json(values).encode())
    h.update(b"\0")
    h.update(raw)
    return h.hexdigest()


class TaskGraph:
    """A run-scoped view. Only the controller can issue mutations or delivery credits."""

    def __init__(self, reader, project, rid, *, create=False):
        require(_id(project) and type(rid) is str and re.fullmatch("[a-f0-9]{32}", rid))
        folder = _folder(reader)
        self.project = project
        self.id = rid
        self.path = folder / (rid + ".db")
        catalog = folder / "catalog.db"
        require(not folder.is_symlink() and not catalog.is_symlink() and not self.path.is_symlink())
        self._lock = threading.RLock()
        self._reader = reader
        self._workspace = None
        self._verified = None
        self._closed = False
        self._closing = False
        self._compiling = False
        self._edition = False
        self._adaptive = False
        if create:
            folder.mkdir(exist_ok=True, mode=0o700)
            with self.path.open("xb"):
                pass
        else:
            require(catalog.is_file() and self.path.is_file(), "Unknown graph")
        self._db = db = sqlite3.connect(
            catalog, isolation_level=None, check_same_thread=False, timeout=30
        )
        db.row_factory = sqlite3.Row
        try:
            if create:
                db.execute(_CATALOG)
                db.execute(_EDITIONS)
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("ATTACH DATABASE ? AS graph", (str(self.path),))
            for name in ("main", "graph"):
                require(
                    db.execute(f"PRAGMA {name}.journal_mode").fetchone()[0] == "delete",
                    "Graph requires atomic rollback journals",
                )
                db.execute(f"PRAGMA {name}.synchronous=FULL")
            if create:
                db.executescript(_SCHEMA)
            self._identity = self.path.stat()
            self._authority = catalog.stat()
            self._initial = sha256(_json(["myrmia.graph.1", project, rid]).encode()).hexdigest()
            if not create:
                with self._snapshot():
                    self.root = self._by_seq(1)
                    self.objects = self._by_seq(2)
                    self._set_kind()
                    if self._edition or self._adaptive:
                        self._active()
                    require(self.root.kind == "task" and self.objects.kind == "object")
            reader._graphs.add(self)
        except BaseException:
            db.close()
            raise

    def close(self):
        # Never wait on graph I/O while excluding a checker's source lookup.
        with self._reader.lock:
            if self._reader.drivers.get(self.id) is self:
                raise RuntimeError("Stop the active queue before closing its graph")
            self._closing = True
        with self._lock:
            if not self._closed:
                self._db.close()
                self._closed = True

    def _file_stamp(self):
        current = self.path.lstat()
        require(os.path.samestat(self._identity, current), "Replaced graph")
        return current.st_size, current.st_mtime_ns, current.st_ctime_ns

    def _validate(self, count, expected):
        db = self._db
        # Take the attached file's read lock before consulting the version cache.
        db.execute("SELECT seq FROM graph.entries LIMIT 1").fetchone()
        version = db.execute("PRAGMA graph.data_version").fetchone()[0]
        stamp = (version, count, expected, self._file_stamp())
        if stamp != self._verified:
            prev = self._initial
            size = 0
            for row in db.execute("SELECT * FROM graph.entries NOT INDEXED ORDER BY seq"):
                size += 1
                require(row["seq"] == size and type(row["raw"]) is bytes, "Corrupt graph row")
                prev = _chain(prev, tuple(row)[:-2], row["raw"])
                require(prev == row["digest"], "Graph entry changed")
            require(size == count and prev == expected, "Incomplete graph")
            self._verified = stamp
        return version

    @contextmanager
    def _snapshot(self, *, write=False, create=False):
        with self._lock:
            if self._closed or self._reader.closed:
                raise RuntimeError("Closed task graph")
            if self._compiling and not write and not create:
                # The private compiler reads its just-staged inputs under the
                # creating transaction and this same reentrant lock.
                require(self._db.in_transaction and self._writing)
                yield
                return
            require(
                os.path.samestat(self._identity, self.path.lstat())
                and os.path.samestat(self._authority, (self.path.parent / "catalog.db").lstat()),
                "Replaced graph",
            )
            db = self._db
            require(not db.in_transaction, "Nested transaction")
            before = self._file_stamp()
            if self._verified is None or before != self._verified[-1]:
                db.execute("PRAGMA shrink_memory")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                if create:
                    db.execute(
                        "INSERT INTO graphs VALUES(?,?,?,?,?)",
                        (self.id, self.project, secrets.token_bytes(32), 0, self._initial),
                    )
                anchor = db.execute(
                    "SELECT * FROM graphs WHERE id=? AND project=?", (self.id, self.project)
                ).fetchone()
                require(anchor, "Unauthorized graph")
                if self._edition or self._adaptive:
                    self._active()
                self._count, self._head, self._secret = (
                    anchor["count"],
                    anchor["head"],
                    anchor["key"],
                )
                version = self._validate(self._count, self._head)
                self._writing = write
                yield
                if write:
                    db.execute(
                        "UPDATE graphs SET count=?,head=? WHERE id=?",
                        (self._count, self._head, self.id),
                    )
                if not write:
                    require(self._file_stamp() == self._verified[-1], "Graph changed during read")
                db.commit()
                self._verified = (version, self._count, self._head, self._file_stamp())
            except BaseException:
                db.rollback()
                self._verified = None
                raise
            finally:
                self._writing = False

    def _put(
        self,
        kind,
        role,
        info,
        *,
        scope="run",
        source=0,
        target=0,
        pos=0,
        raw=b"",
        number=None,
        revision=1,
    ):
        require(self._writing and self._db.in_transaction)
        require(_id(role) and _id(scope) and type(info) is dict and type(raw) is bytes)
        seq = self._count + 1
        values = (seq, kind, number or seq, revision, scope, role, source, target, pos, _json(info))
        head = _chain(self._head, values, raw)
        self._db.execute(
            "INSERT INTO graph.entries VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (*values, raw, head)
        )
        self._head = head
        self._count = seq
        return Ref(self.project, self.id, kind, values[2], revision, scope, head)

    def _ref(self, row):
        require(row is not None and row["kind"] in _TYPES)
        return Ref(
            self.project,
            self.id,
            row["kind"],
            row["number"],
            row["revision"],
            row["scope"],
            row["digest"],
        )

    def _by_seq(self, seq):
        return self._ref(
            self._db.execute("SELECT * FROM graph.entries WHERE seq=?", (seq,)).fetchone()
        )

    def _resolve(self, ref):
        require(
            type(ref) is Ref
            and _integer(ref.number)
            and _integer(ref.revision)
            and ref.project == self.project
            and ref.run == self.id
        )
        row = self._db.execute(
            """SELECT * FROM graph.entries WHERE number=? AND revision=?
            AND NOT EXISTS (SELECT 1 FROM graph.entries t WHERE t.kind='retire'
                            AND t.source=entries.seq)""",
            (ref.number, ref.revision),
        ).fetchone()
        require(row is not None and self._ref(row) == ref, "Unknown or stale reference")
        return row

    def get(self, ref):
        if self._edition and type(ref) is Ref and ref.kind in ("result", "proof"):
            self.verified_result()
        with self._snapshot():
            row = self._resolve(ref)
            return Node(ref, row["role"], json.loads(row["meta"]), row["raw"])

    def _connect(self, a, b, role, pos=0):
        self._put("link", role, {}, source=a, target=b, pos=pos)

    def _has_work(self):
        return (
            self._db.execute("""SELECT 1 FROM graph.entries
            WHERE kind='execution' AND role='program' LIMIT 1""").fetchone()
            is not None
        )

    def _set_kind(self):
        policy = json.loads(self._resolve(self.root)["meta"])["policy"]
        self._edition = policy.get("formal") == "editions-1"
        self._adaptive = policy.get("adaptive") == "myrmia.dispatch.1"

    def _active(self):
        require(
            self._db.execute(
                """SELECT 1 FROM editions WHERE id=?
        AND NOT EXISTS (SELECT 1 FROM editions WHERE parent=?)""",
                (self.id, self.id),
            ).fetchone(),
            "Unknown or superseded query",
        )

    def _formal(self):
        policy = json.loads(self._resolve(self.root)["meta"])["policy"]
        return policy.get("formal") in ("relations-1", "integer-expression-1", "editions-1")

    def _formal_bounds(self, *, completed=None):
        """Only annotations can flank a committed derivation. Objects close at staging."""

        def marker(role):
            rows = self._db.execute(
                "SELECT seq FROM graph.entries WHERE kind='proof' AND role=? LIMIT 2", (role,)
            ).fetchall()
            require(len(rows) <= 1, "Duplicate formal marker")
            return rows[0][0] if rows else None

        start = marker("originals")
        end = marker("conclusion")
        require(
            start and (completed is None or completed == (end is not None)),
            "Invalid formal lifecycle",
        )
        require(
            not self._db.execute(
                """SELECT 1 FROM graph.entries
        WHERE seq>? AND (kind='object' OR (kind='link' AND role IN ('part','input'))) LIMIT 1""",
                (start,),
            ).fetchone(),
            "Changed object ownership",
        )
        if end is not None:
            require(
                end > start
                and not self._db.execute(
                    """SELECT 1 FROM graph.entries WHERE seq>?
            AND (kind IN ('task','object','result','execution','retire') OR
                 (kind='link' AND role NOT IN ('mentions','disputes','replies'))) LIMIT 1""",
                    (end,),
                ).fetchone(),
                "Extended formal computation",
            )
        return start, end

    def _link(self, source, target, role):
        require(role in ("uses", "mentions", "requires", "cites", "disputes", "replies"))
        with self._snapshot(write=True):
            require(not self._has_work(), "Queue owns the graph")
            origin = self._resolve(source)
            require(
                role in ("mentions", "replies", "disputes") or not self._formal(),
                "Formal evidence cannot be extended",
            )
            self._connect(origin["seq"], self._resolve(target)["seq"], role)

    def _task(self, parent, operator, spec, *, scope="run"):
        with self._snapshot(write=True):
            require(not self._has_work(), "Queue owns the graph")
            p = self._resolve(parent)
            require(parent.kind == "task" and not self._formal())
            child = self._put("task", operator, spec, scope=scope)
            self._connect(p["seq"], child.number, "subtask")
            return child

    def _result(self, task, value, premises, *, previous=None):
        with self._snapshot(write=True):
            require(not self._has_work(), "Queue owns the graph")
            require(not self._edition, "Revise the instruction instead")
            owner = self._resolve(task)["seq"]
            require(task.kind == "task" and (previous is not None or not self._formal()))
            number, revision = None, 1
            if previous is not None:
                old = self._resolve(previous)
                require(previous.kind == "result" and old["source"] == owner)
                self._invalidate(old["seq"])
                number, revision = previous.number, previous.revision + 1
            deps = [self._resolve(x)["seq"] for x in premises]
            out = self._put(
                "result",
                "value",
                value,
                source=owner,
                scope=task.scope,
                number=number,
                revision=revision,
            )
            seq = self._count
            self._connect(owner, seq, "result")
            for pos, p in enumerate(deps):
                self._connect(seq, p, "depends", pos)
            return out

    def _invalidate(self, seq):
        db = self._db
        db.execute("CREATE TEMP TABLE IF NOT EXISTS dirty(seq INTEGER PRIMARY KEY)")
        db.execute("DELETE FROM dirty")
        db.execute(
            """INSERT INTO dirty WITH RECURSIVE affected(seq) AS (
            VALUES(?) UNION SELECT e.source FROM graph.entries e JOIN affected a ON a.seq=e.target
            WHERE e.kind='link' AND e.role='depends') SELECT seq FROM affected""",
            (seq,),
        )
        for row in db.execute("""SELECT seq FROM dirty WHERE NOT EXISTS
                (SELECT 1 FROM graph.entries t WHERE t.kind='retire' AND t.source=dirty.seq)
                ORDER BY seq"""):
            self._put("retire", "changed", {}, source=row[0], target=seq)

    def page(self, ref, *, role=None, reverse=False, limit=64, cursor=None):
        require(type(reverse) is bool and _integer(limit, 1, 512) and (role is None or _id(role)))
        with self._snapshot():
            seq = self._resolve(ref)["seq"]

            def token(offset):
                body = _json([self.id, self._head, seq, role, reverse, offset]).encode()
                return str(offset) + "." + hmac.digest(self._secret, body, "sha256").hex()

            offset = 0
            if cursor is not None:
                require(
                    type(cursor) is str and re.fullmatch(r"[1-9][0-9]{0,18}\.[0-9a-f]{64}", cursor)
                )
                offset = int(cursor.split(".")[0])
                require(hmac.compare_digest(token(offset), cursor), "Invalid or stale cursor")
            side = "target" if reverse else "source"
            clause = "" if role is None else "AND e.role=?"
            args = (seq, offset, *(() if role is None else (role,)), limit + 1)
            items = self._db.execute(
                f"""SELECT * FROM graph.entries e
                WHERE e.kind='link' AND e.{side}=? AND e.seq>? {clause} AND NOT EXISTS
                (SELECT 1 FROM graph.entries t WHERE t.kind='retire' AND
                 t.source IN (e.source,e.target)) ORDER BY e.seq LIMIT ?""",
                args,
            ).fetchall()
            edges = tuple(
                Edge(self._by_seq(x["source"]), self._by_seq(x["target"]), x["role"], x["pos"])
                for x in items[:limit]
            )
            return Page(edges, token(items[limit - 1]["seq"]) if len(items) > limit else None)

    def workspace(self):
        """Live worker messages and paged access to the original input tree."""
        from .task_context import Workspace

        with self._lock:
            if self._workspace is None:
                self._workspace = Workspace(self)
            return self._workspace

    def sources(self):
        """Yield the instruction followed by the original document occurrences."""
        offset = 0
        while True:
            with self._snapshot():
                group = [
                    (row["seq"], self._ref(row))
                    for row in self._db.execute(
                        """SELECT * FROM graph.entries WHERE kind='object' AND role='source'
                    AND seq>? ORDER BY seq LIMIT 64""",
                        (offset,),
                    )
                ]
            if not group:
                return
            for offset, ref in group:
                yield ref

    def leaves(self, source):
        require(self.get(source).role == "source" and source.kind == "object")
        stack = [source]
        while stack:
            current = stack.pop()
            with self._snapshot():
                row = self._resolve(current)
                if row["role"] != "fragment":
                    ids = [
                        x[0]
                        for x in self._db.execute(
                            """SELECT target FROM graph.entries
                        WHERE kind='link' AND source=? AND role='part' ORDER BY seq""",
                            (row["seq"],),
                        )
                    ]
                    require(ids, "Incomplete source tree")
                    stack.extend(self._by_seq(i) for i in reversed(ids))
                    continue
            yield current

    def stream(self, source):
        """Stream exact bytes. Fragments may straddle a UTF-8 scalar."""
        node = self.get(source)
        require(source.kind == "object" and node.role == "source")
        index = node.info["index"]
        offset = 0
        h = sha256()
        for ref in self.leaves(source):
            leaf = self.get(ref)
            require(
                leaf.info == dict(index=index, start=offset, end=offset + len(leaf.data)),
                "Fragment discontinuity",
            )
            offset += len(leaf.data)
            h.update(leaf.data)
            yield leaf.data
        require(
            offset == node.info["size"] and h.hexdigest() == node.info["sha256"],
            "Broken reconstruction",
        )

    def _credit(self, leaf, payload, receipt, authenticate):
        """Controller only. Authenticate actual exposure before crediting an occurrence."""
        with self._snapshot(write=True):
            require(not self._has_work(), "Queue owns the graph")
            row = self._resolve(leaf)
            require(
                leaf.kind == "object"
                and row["role"] == "fragment"
                and type(payload) is bytes
                and payload == row["raw"],
                "Wrong exposure",
            )
            require(
                type(receipt) is dict and receipt and authenticate(leaf, payload, receipt) is True,
                "Invalid delivery receipt",
            )
            old = self._db.execute(
                "SELECT meta FROM graph.entries WHERE kind='accept' AND source=?", (row["seq"],)
            ).fetchone()
            if old:
                require(old[0] == _json(receipt), "Duplicate exposure")
                return False
            self._put("accept", "delivery", receipt, source=row["seq"], pos=len(payload))
            return True

    def coverage(self):
        with self._snapshot():
            count, size = self._db.execute("""SELECT count(*),coalesce(sum(length(raw)),0)
                FROM graph.entries WHERE kind='object' AND role='fragment'""").fetchone()
            accepted, delivered = self._db.execute("""SELECT count(*),coalesce(sum(pos),0)
                FROM graph.entries WHERE kind='accept'""").fetchone()
            return dict(
                fragments=count,
                bytes=size,
                accepted=accepted,
                delivered=delivered,
                complete=accepted == count and delivered == size and count > 0,
            )

    def start_work(self, jobs, roots, method, *, limits=None):
        """Declare checked jobs. The caller supplies the trusted, deterministic method."""
        from .task_work import Limits, Work

        return Work(self, method).start(jobs, roots, Limits() if limits is None else limits)

    def work(self, method):
        """Reopen the shared queue with the matching judge."""
        from .task_work import Work

        return Work(self, method)

    def fold(self, *, limit=None):
        """Process up to limit additional expression fragments and persist the continuation."""
        from .task_fold import fold

        return fold(self, limit)

    def verified_fold(self):
        """Check the completed fold against the staged byte streams."""
        from .task_fold import verified_fold

        return verified_fold(self)

    def interpret(self):
        """Replay a controlled request without solving it."""
        from .task_edition import inspect

        return inspect(self).spec

    def answer_question(self, *, worker, install=True):
        """Translate an English endpoint question and check each applicable edition."""
        from .task_question import answer_question

        return answer_question(self, worker, install=install)

    def revise_query(self, request):
        """Stage a changed instruction against exactly these documents."""
        from .task_edition import revise

        return revise(self, request)

    def check_proof(self, supplied, *, install=True):
        """Compare an edition certificate to the reconstructed one and run Lean."""
        from .task_edition import check_proof

        return check_proof(self, supplied, install=install)

    def evaluate(self, proposal=None, *, install=True, lookup=None, worker=None):
        """Solve a staged formal query and persist the checked derivation."""
        if self._edition:
            from .task_edition import evaluate

            return evaluate(self, proposal, install=install, lookup=lookup, worker=worker)
        from .task_query import evaluate

        return evaluate(self, proposal, lookup=lookup, worker=worker)

    def check(self, answer):
        """Check an external derivation against this run's originals."""
        if self._edition:
            from .task_edition import check

            return check(self, answer)
        from .task_query import check

        return check(self, answer)

    def explain(self):
        """Describe a checked relation result with source rows and dependency steps."""
        from .task_explain import explain_query

        return explain_query(self)

    def verified_result(self):
        """Reconstruct and verify the committed derivation and handoffs."""
        if self._edition:
            from .task_edition import validated

            return validated(self)[0]
        from .task_query import verified_result

        return verified_result(self)

    def proof(self, *, install=True):
        """Export a freshly checked Lean proof for the committed formal answer."""
        if self._edition:
            from .task_edition import proof

            return proof(self, install=install)
        from .task_query import proof

        return proof(self, install=install)

    def audit(self):
        """Replay the anchored log, including superseded versions, in bounded memory."""
        with self._lock:
            self._verified = None
            with self._snapshot():
                counts = dict(
                    self._db.execute("SELECT kind,count(*) FROM graph.entries GROUP BY kind")
                )
                return dict(
                    entries=self._count,
                    head=self._head,
                    objects=counts["object"],
                    tasks=counts["task"],
                    links=counts["link"],
                )

    def _branch(self, role, info, children):
        ref = self._put("object", role, info)
        for i, child in enumerate(children):
            self._connect(ref.number, child.number, "part", i)
        return ref

    def _pack(self, items, fanout):
        """Build consecutive levels using at most fanout pending siblings per depth."""
        levels = [[]]

        def push(item, k):
            while len(levels) <= k:
                levels.append([])
            if len(levels[k]) == fanout:
                branch = self._branch("group", {"level": k + 1}, levels[k])
                levels[k] = []
                push(branch, k + 1)
            levels[k].append(item)

        for item in items:
            push(item, 0)
        k = 0
        while k < len(levels) - 1:
            if levels[k]:
                push(self._branch("group", {"level": k + 1}, levels[k]), k + 1)
            k += 1
        return levels[-1]

    def _input(self, index, label, stream, size, fanout, h=None, expected=None):
        require(_id(label), "Invalid source label")
        if h is None:
            h = sha256()
        decoder = codecs.getincrementaldecoder("utf-8")()
        offset = 0

        def fragments():
            nonlocal offset
            while True:
                data = stream.read(size)
                require(
                    type(data) is bytes and len(data) <= size, "Expected a bounded binary stream"
                )
                decoder.decode(data, final=not data)
                if data or not offset:
                    info = dict(index=index, start=offset, end=offset + len(data))
                    yield self._put("object", "fragment", info, raw=data)
                    h.update(data)
                    offset += len(data)
                if not data:
                    break

        children = self._pack(fragments(), fanout)
        require(expected is None or offset == expected, "Source size changed during upload")
        return self._branch(
            "source", dict(index=index, label=label, size=offset, sha256=h.hexdigest()), children
        )


def stage(
    reader, goal, documents, *, project, block_size=4096, request_block=4096, fanout=32, policy=None
):
    """Store a complete revision. Ingestion grants no credit for delivery or inference."""
    return _stage(
        None,
        reader,
        goal,
        documents,
        project=project,
        block_size=block_size,
        request_block=request_block,
        fanout=fanout,
        policy=policy,
    )


def _stage(
    compile_program,
    reader,
    goal,
    documents,
    /,
    *,
    project,
    block_size=4096,
    request_block=4096,
    fanout=32,
    policy=None,
):
    require(type(goal) is str and goal.strip(), "Missing request")
    require(
        _integer(block_size, 1, 1 << 20)
        and _integer(request_block, 1, 1 << 20)
        and _integer(fanout, 2, 256),
        "Invalid partition limits",
    )
    require(policy is None or type(policy) is dict)
    graph = TaskGraph(reader, project, secrets.token_hex(16), create=True)
    try:
        with graph._snapshot(write=True, create=True):
            graph.root = graph._put(
                "task",
                "request",
                dict(
                    format=1,
                    policy=policy or {},
                    partition=dict(request=request_block, document=block_size, fanout=fanout),
                ),
            )
            graph.objects = graph._put("object", "collection", {})
            graph._connect(graph.root.number, graph.objects.number, "input")

            from .instances import prepared_sources

            if isinstance(documents, (list, tuple)):
                documents = tuple(documents)

            def pairs():
                for entry in documents:
                    if isinstance(entry, tuple):
                        label, body = entry
                        if type(body) is bytes:
                            body = io.BytesIO(body)
                        require(
                            hasattr(body, "read")
                            and hasattr(body, "seek")
                            and hasattr(body, "tell"),
                            "Expected seekable binary stream",
                        )
                        yield label, body
                    else:
                        yield entry

            def originals():
                yield graph._input(-1, "request", io.BytesIO(goal.encode()), request_block, fanout)
                groups = (
                    (tuple(pairs()),)
                    if isinstance(documents, tuple)
                    else ((doc,) for doc in pairs())
                )
                index = 0
                for group in groups:
                    with prepared_sources(group) as (entries, open_checked):
                        for j, (label, length, _, _) in enumerate(entries):
                            with open_checked(j) as (stream, copied):
                                yield graph._input(
                                    index, label, stream, block_size, fanout, copied, length
                                )
                            index += 1

            for i, child in enumerate(graph._pack(originals(), fanout)):
                graph._connect(graph.objects.number, child.number, "part", i)
            graph._put("proof", "originals", {})
            result = graph
            if compile_program is not None:
                graph._compiling = True
                try:
                    result = compile_program(graph)
                finally:
                    graph._compiling = False
            graph._set_kind()
            if graph._edition or graph._adaptive:
                graph._active()
        return result
    except BaseException:
        # An interruption can arrive after SQLite commits but before the
        # snapshot returns. Keep the run unless rollback is confirmed.
        discard = False
        try:
            db = graph._db
            discard = (
                not db.in_transaction
                and os.path.samestat(graph._authority, (graph.path.parent / "catalog.db").lstat())
                and db.execute("SELECT 1 FROM graphs WHERE id=?", (graph.id,)).fetchone() is None
            )
        except (OSError, sqlite3.Error):
            pass
        finally:
            graph.close()
        if (
            discard
            and graph.path.exists()
            and os.path.samestat(graph._identity, graph.path.lstat())
        ):
            graph.path.unlink(missing_ok=True)
        raise
