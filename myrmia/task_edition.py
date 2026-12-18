"""Transactional edition queries and their independently reconstructible decisions."""

from dataclasses import astuple, dataclass, asdict
from hashlib import sha256
import json

from . import task_intent as intent, task_logic as logic, task_query as query
from . import task_translation as translation
from .task_graph import _stage, _json, require


@dataclass(frozen=True)
class Interpretation:
    spec: intent.Specification
    version: int
    parent: str | None
    ref: str


_STAGES = (
    "specification",
    "alternatives",
    "probes",
    "assessment",
    "route",
    "candidate",
    "verified",
)


def _event(version, i, details):
    return dict(version=version, input=_STAGES[:i], details=details)


def _prefix(spec, version, parent):
    # No fact page, prior derivation or worker output is an argument here.
    ready = spec.goal is not None
    items = (
        dict(
            request=spec.digest,
            parent=parent,
            grammar="editions-1",
            clauses=[astuple(c) for c in spec.clauses],
            status=spec.status,
            question=spec.question,
            contract=query.instruction(spec.goal) if ready else None,
        ),
        [query.instruction(g) for g in spec.readings],
        [asdict(c) for c in spec.contrasts],
        dict(
            method="exact",
            worker=None,
            confidence=None,
            defined=ready,
            steps=len(spec.goal.relation) - 1 if ready else None,
            fit="finite scoped path" if ready else "open",
        ),
        dict(
            route="relational" if ready else "unresolved",
            model_calls=0,
            obligations=["all facts", "exact composition", "all endpoints", "kernel"]
            if ready
            else [spec.question],
            failure="withhold",
        ),
    )
    for i, item in enumerate(items):
        yield _STAGES[i], _event(version, i, item)


def stage(reader, request, documents, *, project, block_size=4096, request_block=4096, fanout=32):
    with reader.lock:
        return _create(reader, request, documents, project, block_size, request_block, fanout, None)


def _create(reader, request, documents, project, size, block, fanout, previous):
    parent = previous.id if previous else None

    def compile_request(g):
        version = 1
        if previous:
            row = g._db.execute(
                """SELECT version,request FROM editions JOIN graphs USING(id)
                WHERE id=? AND project=? AND NOT EXISTS
                (SELECT 1 FROM editions WHERE parent=?)""",
                (parent, project, parent),
            ).fetchone()
            require(row, "Superseded query")
            version = row["version"] + 1
        spec = intent.discover(g.stream(next(g.sources())))
        if previous:
            require(spec.digest != row["request"], "Unchanged request")
        for role, details in _prefix(spec, version, parent):
            g._put("proof", role, details)
        g._db.execute(
            "INSERT INTO editions VALUES (?,?,?,?,?,NULL)",
            (g.id, parent, version, spec.digest, g._head),
        )
        return g

    return _stage(
        compile_request,
        reader,
        request,
        documents,
        project=project,
        policy={"formal": "editions-1"},
        block_size=size,
        request_block=block,
        fanout=fanout,
    )


def revise(graph, request):
    require(type(request) is str and request.strip(), "Expected a revised instruction")
    with graph._reader.lock:
        inspect(graph)
        parts = graph.get(graph.root).info["partition"]
        sources = graph.sources()
        next(sources)
        # Copy originals only. Do not even enumerate old task results.
        documents = [(graph.get(r).info["label"], b"".join(graph.stream(r))) for r in sources]
        return _create(
            graph._reader,
            request,
            documents,
            graph.project,
            parts["document"],
            parts["request"],
            parts["fanout"],
            graph,
        )


def _match(graph, n, role, meta):
    row = graph._db.execute("SELECT * FROM graph.entries WHERE seq=?", (n,)).fetchone()
    require(
        row
        and row["role"] == role
        and row["kind"] == "proof"
        and row["meta"] == _json(meta)
        and row["number"] == n
        and row["revision"] == 1
        and row["scope"] == "run"
        and not any(row[k] for k in ("source", "target", "pos", "raw")),
        "Changed query history",
    )
    return row["digest"]


def _history(graph, spec):
    start, end = graph._formal_bounds()
    row = graph._db.execute("SELECT * FROM editions WHERE id=?", (graph.id,)).fetchone()
    require(row and row["request"] == spec.digest, "Unknown specification")
    n = row["version"]
    parent = row["parent"]
    require(
        (n == 1 and parent is None)
        or n > 1
        and graph._db.execute(
            "SELECT 1 FROM editions JOIN graphs USING(id) WHERE id=? AND version=? AND project=?",
            (parent, n - 1, graph.project),
        ).fetchone(),
        "Broken revision",
    )
    for offset, (role, details) in enumerate(_prefix(spec, n, parent), 1):
        digest = _match(graph, start + offset, role, details)
    require(digest == row["prelude"], "Changed decision")
    # Only source construction may precede the prelude. The catalog also pins
    # its independent chain head before a target computation can start.
    require(
        not graph._db.execute(
            """SELECT 1 FROM graph.entries WHERE seq>1 AND seq<?
        AND NOT (kind='object' OR (kind='link' AND role IN ('part','input'))) LIMIT 1""",
            (start,),
        ).fetchone(),
        "Premature candidate",
    )
    _match(graph, start, "originals", {})
    if end is None:
        require(row["completion"] is None, "Missing verified result")
    else:
        require(_match(graph, end, "conclusion", {}) == row["completion"], "Unanchored result")
    # Annotations and delivery credits may be added, never another decision.
    lower = end or start + offset
    require(
        not graph._db.execute(
            """SELECT 1 FROM graph.entries WHERE seq>? AND NOT
            ((kind='link' AND role IN ('mentions','replies','disputes')) OR
             (kind='accept' AND role='delivery')) LIMIT 1""",
            (lower,),
        ).fetchone(),
        "Unexpected query event",
    )
    return Interpretation(spec, n, parent, digest)


def inspect(graph):
    require(graph._edition, "Expected a controlled request")
    spec = intent.discover(graph.stream(next(graph.sources())))
    with graph._snapshot():
        return _history(graph, spec)


def _inputs(graph):
    desc = inspect(graph)
    require(desc.spec.goal is not None, f"{desc.spec.status} — {desc.spec.question}")
    refs = tuple(graph.sources())
    raw = b"".join(graph.stream(refs[0]))
    translation.declarations(raw, desc.spec)
    pages = tuple(query._frozen(json.loads(b"".join(graph.stream(r)).decode())) for r in refs[1:])
    key = _json([graph.root.digest, [r.digest for r in refs], desc.version, desc.ref])
    return desc, raw, pages, key, refs


def check(graph, answer):
    desc, _, pages, key, _ = _inputs(graph)
    logic.verify(desc.spec.goal, pages, answer, context=key)
    with graph._snapshot():
        _history(graph, desc.spec)
    return True


def _decisions(desc, answer, proof):
    candidate = _event(
        desc.version, 5, dict(certificate=sha256(_json(astuple(answer)).encode()).hexdigest())
    )
    verified = _event(
        desc.version,
        6,
        dict(
            kernel=proof.version,
            theorem="delivered",
            proof=sha256(_json(astuple(proof)).encode()).hexdigest(),
            value=answer.answer,
        ),
    )
    return candidate, verified


def _kernel(proof, install):
    logic._kernel(proof, install, extra_theorems=translation.THEOREMS)


def evaluate(graph, proposal, *, install, lookup=None, worker=None):
    with graph._snapshot():
        completed = query._row(graph) is not None
    if completed and proposal is None:
        return validated(graph)[0]
    desc, raw, pages, key, refs = _inputs(graph)
    require(worker is None or lookup is None, "Choose a single worker strategy")
    if worker is None:
        if lookup is not None:
            lookup.bind(graph)
        answer = logic.execute(desc.spec.goal, pages, proposal, context=key, lookup=lookup)
    else:
        answer = worker.solve(desc.spec.goal, pages, proposal, context=key, space=graph.workspace())
    proof = translation.certificate(raw, desc.spec, pages, answer, key)
    if not completed:
        _kernel(proof, install)
        candidate, verified = _decisions(desc, answer, proof)
        with graph._snapshot(write=True):
            _history(graph, desc.spec)
            if query._row(graph) is None:
                graph._put("proof", "candidate", candidate)
                for item in query._records(graph, refs, answer, graph._count):
                    graph._put(**item)
                graph._put("proof", "verified", verified)
                graph._put("proof", "conclusion", {})
                graph._db.execute(
                    "UPDATE editions SET completion=? WHERE id=?", (graph._head, graph.id)
                )
    saved = validated(graph)[0]
    require(proposal is None or saved == answer, "Different committed answer")
    return saved


def validated(graph):
    desc, raw, pages, key, refs = _inputs(graph)
    with graph._snapshot():
        _history(graph, desc.spec)
        answer, base, last = query._replay(graph, desc.spec.goal, pages, key, refs)
        proof = translation.certificate(raw, desc.spec, pages, answer, key)
        start, end = graph._formal_bounds(completed=True)
        candidate, verified = _decisions(desc, answer, proof)
        _match(graph, base, "candidate", candidate)
        _match(graph, last + 1, "verified", verified)
        require(
            last + 2 == end
            and base > start + 5
            and not graph._db.execute(
                """SELECT 1 FROM graph.entries
        WHERE seq>? AND seq<? AND NOT ((kind='link' AND role IN ('mentions','replies','disputes'))
        OR (kind='accept' AND role='delivery')) LIMIT 1""",
                (start + 5, base),
            ).fetchone(),
            "Misordered query",
        )
    return answer, proof


def check_proof(graph, supplied, *, install):
    _, expected = validated(graph)
    require(
        type(supplied) is logic.Proof
        and type(supplied.source) is str
        and type(supplied.version) is str
        and logic._same(supplied.symbols, expected.symbols)
        and supplied == expected,
        "Different proof",
    )
    _kernel(expected, install)
    require(validated(graph)[1] == expected, "Changed proof")
    return True


def proof(graph, *, install):
    _, expected = validated(graph)
    _kernel(expected, install)
    require(validated(graph)[1] == expected, "Changed proof")
    return expected
