"""Bind a formal request to its original pages, committed derivation and presentation."""

import json
from dataclasses import astuple

from . import task_logic as logic
from .task_graph import _json, require


def _frozen(v):
    return tuple(map(_frozen, v)) if isinstance(v, list) else v


def instruction(goal):
    """Flat, unambiguous tuple encoding keeps even deeply nested requests parseable."""
    logic.plan(goal)
    stack = [goal.relation]
    tokens = []
    while stack:
        item = stack.pop()
        if type(item) is tuple:
            tokens.append([len(item)])
            stack.extend(item)
        else:
            tokens.append(item)
    return _json([*logic._contract(goal), tokens[::-1]])


def decode(text):
    start, mode, binder, unit, domain, scores, tokens = _frozen(json.loads(text))
    stack = []
    for item in tokens:
        if type(item) is tuple:
            (n,) = item
            require(type(n) is int and 0 <= n <= len(stack))
            item = tuple(stack[len(stack) - n :])
            if n:
                del stack[-n:]
        stack.append(item)
    (relation,) = stack
    goal = logic.Goal(start, relation, mode, binder, unit, domain, scores)
    require(instruction(goal) == text, "Noncanonical instruction")
    return goal


def inputs(graph):
    require(
        graph.get(graph.root).info["policy"] == {"formal": "relations-1"}, "Expected a formal query"
    )
    refs = tuple(graph.sources())
    goal = decode(b"".join(graph.stream(refs[0])).decode())
    pages = tuple(_frozen(json.loads(b"".join(graph.stream(r)).decode())) for r in refs[1:])
    return goal, pages, _json([graph.root.digest, [r.digest for r in refs]]), refs


def check(graph, answer):
    goal, pages, key, _ = inputs(graph)
    logic.verify(goal, pages, answer, context=key)
    with graph._snapshot():
        graph._formal_bounds()
    return True


def _records(graph, refs, answer, base):
    """Generate a contiguous commit. Rebuild all expected edges on every read."""
    count = base

    def entry(kind, role, meta=None, source=0, target=0, pos=0):
        nonlocal count
        count += 1
        return dict(kind=kind, role=role, info=meta or {}, source=source, target=target, pos=pos)

    def link(a, b, role, pos=0):
        return entry("link", role, source=a, target=b, pos=pos)

    tasks = {}
    todo = [(len(answer.plan.rules) - 1, graph.root.number, 0)]
    while todo:
        i, parent, pos = todo.pop()
        op, args, kids = answer.plan.rules[i]
        yield entry("task", op, dict(index=i, args=args, children=kids))
        tasks[i] = count
        yield link(parent, tasks[i], "subtask", pos)
        if op == "edge":
            yield link(tasks[i], graph.objects.number, "uses")
        todo.extend((kid, tasks[i], pos) for pos, kid in reversed(list(enumerate(kids))))
    steps = []
    for step in answer.steps:
        task = tasks[step.rule]
        yield entry("result", "derivation", dict(step=astuple(step)), task)
        current = count
        yield link(task, current, "result")
        for pos, j in enumerate(step.parents):
            yield link(current, steps[j], "depends", pos)
        for index, row in step.evidence:
            yield link(current, refs[index + 1].number, "cites", row)
        steps.append(current)
    yield entry("result", "query", dict(base=base, certificate=astuple(answer)), graph.root.number)
    final = count
    yield link(graph.root.number, final, "result")
    for pos, i in enumerate(answer.roots):
        yield link(final, steps[i], "depends", pos)
    yield link(final, refs[0].number, "specification")


def _row(graph):
    return graph._db.execute("""SELECT * FROM graph.entries WHERE kind='result'
    AND role='query' AND source=1 ORDER BY seq DESC LIMIT 1""").fetchone()


def evaluate(graph, proposal=None, *, lookup=None, worker=None):
    if proposal is None:
        with graph._snapshot():
            committed = _row(graph) is not None
        if committed:
            return verified_result(graph)
    goal, pages, key, refs = inputs(graph)
    require(worker is None or lookup is None, "Choose a single worker strategy")
    if worker is None:
        if lookup is not None:
            lookup.bind(graph)
        answer = logic.execute(goal, pages, proposal, context=key, lookup=lookup)
    else:
        answer = worker.solve(goal, pages, proposal, context=key, space=graph.workspace())
    logic.verify(goal, pages, answer, context=key)
    with graph._snapshot(write=True):
        if _row(graph) is None:
            graph._formal_bounds(completed=False)
            for item in _records(graph, refs, answer, graph._count):
                graph._put(**item)
            graph._put("proof", "conclusion", {})
    saved = verified_result(graph)
    require(proposal is None or saved == answer, "Run already has a different derivation")
    return saved


def _replay(graph, goal, pages, key, refs):
    row = _row(graph)
    require(row is not None, "Missing derivation")
    meta = json.loads(row["meta"])
    seal, plan, steps, roots, value = _frozen(meta["certificate"])
    answer = logic.Answer(
        seal, logic.Plan(*plan), tuple(logic.Step(*s) for s in steps), roots, value
    )
    logic.verify(goal, pages, answer, context=key)
    base = meta["base"]
    require(type(base) is int and refs[-1].number <= base < row["seq"])
    records = graph._db.execute("""SELECT * FROM graph.entries WHERE seq>? ORDER BY seq""", (base,))
    for item in _records(graph, refs, answer, base):
        record = records.fetchone()
        require(
            record is not None
            and record["meta"] == _json(item.pop("info"))
            and all(record[k] == v for k, v in item.items())
            and record["scope"] == "run"
            and record["revision"] == 1
            and record["seq"] == record["number"]
            and not record["raw"],
            "Broken execution link",
        )
        if record["kind"] != "link":
            graph._resolve(graph._ref(record))
        if record["role"] == "query":
            require(record["seq"] == row["seq"])
    return answer, base, record["seq"]


def verified_result(graph):
    goal, pages, key, refs = inputs(graph)
    with graph._snapshot():
        answer, base, last = _replay(graph, goal, pages, key, refs)
        start, end = graph._formal_bounds(completed=True)
        require(
            start <= base
            and end == last + 1
            and not graph._db.execute(
                """SELECT 1 FROM graph.entries WHERE seq>? AND seq<=?
            AND (kind IN ('task','object','result','execution','retire') OR
                 (kind='link' AND role NOT IN ('mentions','disputes','replies'))) LIMIT 1""",
                (start, base),
            ).fetchone(),
            "Unexpected derivation",
        )
        return answer


def proof(graph, *, install=True):
    answer = verified_result(graph)
    goal, pages, key, _ = inputs(graph)
    checked = logic.prove(goal, pages, answer, context=key, install=install)
    require(verified_result(graph) == answer, "Result changed during proof")
    return checked
