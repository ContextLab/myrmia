"""Finite rules over byte-addressed columns and functional relations.

A caller supplies the formal fields and obligations. A path is planned against
the complete declared table, then checked locally from original byte slices.
Nothing here assigns meaning to free text or invokes an inference service.
"""

from dataclasses import asdict, dataclass, replace
from collections import deque
from hashlib import sha256
import json

from .task_graph import _json, require, _id
from .task_work import Job, Limits, Envelope, Decision


def _bytes(v):
    return v["text"].encode() if "text" in v else bytes.fromhex(v["hex"])


def _out(value, failed=()):
    return {"kind": "ok", "value": value, "failed": list(failed)}


def _resolve(frame, lookup=None):
    job = frame["job"]
    op = job["op"]
    name = job["name"]
    args = job["args"]
    inputs = [item["value"] for item in frame["inputs"]]

    def field(parts):
        return b"".join(_bytes(inputs[i])[lo:hi] for i, lo, hi in parts).decode()

    if op == "read":
        return {key: frame[key] for key in ("text", "hex") if key in frame}
    if op == "measure":
        return sum(v if type(v) is int else len(_bytes(v)) for v in inputs)
    if op == "field":
        return _out(field(args))
    if op == "hop":
        require(inputs[0] == _out(field(args[0])), "Wrong intermediate binding")
        return _out(field(args[1]))
    if op == "unique":
        scope, rows, deferred, size = args
        require(inputs[0] == size, "Unfinished inventory")
        if lookup is None:
            relevant = {i for i, (left, _) in enumerate(rows) if field(left) == scope}
        else:
            pairs = tuple((field(left), field(right)) for left, right in rows)
            relevant = set(lookup.select((scope,), pairs))
        if (relevant & set(deferred)) - set(frame["updates"]):
            return {"kind": "open", "at": name}
        options = sorted({field(rows[i][1]) for i in relevant})
        if not options:
            return dict(kind="missing", at=name)
        if len(options) > 1:
            return dict(kind="conflict", at=name, alternatives=options)
        return _out(options[0])
    if op == "publish":
        require(
            inputs[1]["kind"] == "ok" and inputs[1]["value"].strip() and inputs[2] == args,
            "Missing question or incomplete coverage",
        )
        return inputs[0]
    if op == "equal" and job["needs"] == [args]:
        inputs = inputs * 2
    elif op == "equal":
        if len(inputs) == 1:
            return {"ask": args}
        require(
            frame["state"] == {"left": inputs[0], "awaited": args}
            and frame["inputs"][1]["name"] == args,
            "Unmatched subscription",
        )
    # Preserve distinct blockers in first-occurrence order without growing a
    # nested diagnostic tree at each join. Dependencies retain all occurrences.
    distinct = {}
    for item in inputs:
        if item["kind"] != "ok":
            for problem in item.get("gaps", [item]):
                distinct[_json(problem)] = problem
    gaps = list(distinct.values())
    if gaps:
        return gaps[0] if len(gaps) == 1 else {"kind": "unresolved", "gaps": gaps}
    values = [v["value"] for v in inputs]
    failed = list(dict.fromkeys(x for v in inputs for x in v["failed"]))
    if op in ("is", "equal"):
        require(all(type(x) is str for x in values), "Expected entity comparison")
        value = values[0] == (args if op == "is" else values[1])
        return _out(value, () if value else (name,))
    if op in ("all", "any"):
        require(all(type(v) is bool for v in values), "Expected truth values")
        truth = all(values) if op == "all" else any(values)
        return _out(truth, () if truth else failed)
    if op == "when":
        require(type(values[0]) is bool and type(values[1]) is str, "Expected condition and label")
        return _out(values[1] if values[0] else None, failed)
    require(
        op == "choices" and all(v is None or type(v) is str for v in values), "Expected options"
    )
    return _out([v for v in values if v is not None], failed)


def propose(frame, *, lookup=None):
    """Use only this message, with optional checked register lookup."""
    value = _resolve(frame) if lookup is None else _resolve(frame, lookup)
    return Envelope(frame["ticket"], value)


@dataclass(frozen=True, slots=True)
class _Judge:
    complete: bool
    identity: str
    limits: Limits
    program_digest: str = ""
    resume_first = True
    subscriptions = ("equal",)

    @property
    def name(self):
        policy = _json([self.identity, self.complete, asdict(self.limits)])
        return "finite.1." + sha256(policy.encode()).hexdigest()

    def check(self, frame, reply):
        expected = _resolve(frame)
        if len(_json(expected).encode()) > self.limits.reply:
            return Decision("unsolved", "oversized")
        matched = _json(reply) == _json(expected)
        if not matched and not self.complete:
            return Decision("unsolved", frame["job"]["name"])
        if type(expected) is dict and "ask" in expected:
            result = Decision(
                "ask",
                expected["ask"],
                dict(left=frame["inputs"][0]["value"], awaited=expected["ask"]),
            )
        else:
            result = Decision(
                "accept",
                reply if matched else expected,
                {"route": "proposal" if matched else "recomputed"},
            )
        if len(_json([result.value, result.state]).encode()) > self.limits.context:
            return Decision("unsolved", "oversized")
        return result

    def change(self, job, prior, update):
        return (
            job["op"] == "unique"
            and type(update) is int
            and update not in prior
            and update in job["args"][2]
        )


class _Compiler:
    def __init__(self, g, spec):
        self.jobs = []
        self.names = set()
        self.sources = []
        self.fragments = []
        counts = []
        size = 0
        for i, source in enumerate(g.sources(), -1):
            pieces = []
            leaves = []
            for leaf in g.leaves(source):
                node = g.get(leaf)
                k = self.add(f"@read:{i}:{node.info['start']}", "read", source=leaf)
                leaves.append(k)
                pieces.append((k, node.info["start"], node.info["end"]))
                size += len(node.data)
            counts.extend(
                self.add(f"@size:0:{i}:{n}", "measure", leaves[n : n + 2])
                for n in range(0, len(leaves), 2)
            )
            if i >= 0:
                self.sources.append(source)
                self.fragments.append(pieces)
        level = 1
        leaves = counts
        while len(leaves) > 1:
            width = 4
            leaves = [
                self.add(f"@size:{level}:{i}", "measure", leaves[i : i + width])
                for i in range(0, len(leaves), width)
            ]
            level += 1
        require(
            type(spec) is dict
            and set(spec) == {"steps", "outputs", "complete", "limits", "format"}
            and type(spec["steps"]) is dict
            and type(spec["outputs"]) is dict
            and type(spec["format"]) is int
            and spec["format"] == 1
            and type(spec["complete"]) is bool
            and spec["outputs"],
            "Invalid specification",
        )
        self.g = g
        self.reads = {j.name: j.source for j in self.jobs if j.op == "read"}
        self.cover = leaves[0], size
        self.types = {}
        for name, expr in spec["steps"].items():
            require(
                _id(name) and not name.startswith("@") and type(expr) is list and len(expr) > 1,
                "Expected a named expression",
            )
            op, *args = expr
            require(_id(op), "Expected operator")
            self.types[name] = {
                "field": "text",
                "path": "text",
                "unique": "text",
                "is": "bool",
                "equal": "bool",
                "all": "bool",
                "any": "bool",
                "when": "option",
                "choices": "list",
            }.get(op)
            require(self.types[name], "Unknown expression")
        for name, expr in spec["steps"].items():
            self.emit(name, *expr)
        self.roots = []
        for name, question in spec["outputs"].items():
            require(name in self.types, "Missing output")
            require(self.text(question).strip(), "Missing question")
            prompt = self.extract("@question:" + name, question)
            self.roots.append(
                self.add("@output:" + name, "publish", [name, prompt, leaves[0]], size)
            )
        # Task ownership follows the first shortest path from an output.
        # Late-bound references start separate branches, reachable only by request.
        by_name = {j.name: j for j in self.jobs}
        pending = deque((name, None) for name in self.roots)
        visited = {}
        while pending:
            name, parent = pending.popleft()
            if name in visited:
                continue
            job = by_name[name]
            visited[name] = replace(job, parent=parent)
            pending.extend((key, name) for key in job.needs)
            if job.op == "equal":
                pending.append((job.args, None))
        require(len(visited) == len(by_name), "Unassigned obligation")
        self.jobs = tuple(visited.values())
        self.roots = tuple(self.roots)
        self.limits = Limits(**spec["limits"])
        self.judge = _Judge(spec["complete"], sha256(_json(spec).encode()).hexdigest(), self.limits)
        from .task_work import _manifest

        digest = sha256(
            _json(_manifest(self.jobs, self.roots, self.limits, self.judge)).encode()
        ).hexdigest()
        self.judge = replace(self.judge, program_digest=digest)

    def add(self, name, op, needs=(), args=None, **kw):
        require(name not in self.names, "Duplicate rule name")
        self.names.add(name)
        self.jobs.append(Job(name, op, tuple(needs), args, **kw))
        return name

    def span(self, region, needs):
        require(
            type(region) is list and len(region) == 3 and all(type(n) is int for n in region),
            "Expected an original byte interval",
        )
        i, start, end = region
        require(
            0 <= i < len(self.sources) and 0 <= start < end <= self.fragments[i][-1][2],
            "Outside declared source",
        )
        pieces = []
        for k, lo, hi in self.fragments[i]:
            if lo < end and start < hi:
                if k not in needs:
                    needs.append(k)
                pieces.append([needs.index(k), max(lo, start) - lo, min(hi, end) - lo])
        return pieces

    def extract(self, name, region, **kw):
        needs = []
        pieces = self.span(region, needs)
        return self.add(name, "field", needs, pieces, **kw)

    def text(self, region):
        needs = []
        pieces = self.span(region, needs)
        frames = self.reads
        return b"".join(self.g.get(frames[needs[i]]).data[a:b] for i, a, b in pieces).decode()

    def path(self, name, start, rows):
        table = {}
        for left, right in rows:
            a, b = self.text(left), self.text(right)
            require(a not in table and a.strip() and b.strip(), "Ambiguous functional relation")
            table[a] = left, right, b
        x = self.text(start)
        path = []
        seen = set()
        while x in table:
            require(x not in seen, "Cyclic functional relation")
            seen.add(x)
            a, b, x = table[x]
            path.append((a, b))
        if not path:
            return self.extract(name, start)

        # Emit explicit handoffs for the dependency path selected from the whole table.
        def key(i):
            return name if i == len(path) else f"@prefix:{i}:{name}"

        for i in reversed(range(len(path))):
            a, b = path[i]
            needs = [key(i)]
            pair = [self.span(a, needs), self.span(b, needs)]
            self.add(key(i + 1), "hop", needs, pair)
        self.extract(key(0), start)

    def emit(self, name, op, *args):
        if op in ("path", "unique"):
            require(
                len(args) == (2 if op == "path" else 3)
                and type(args[1]) is list
                and all(type(row) is list and len(row) == 2 for row in args[1]),
                "Expected address pairs",
            )
        if op not in ("field", "path", "unique"):
            require(all(type(x) is str for x in args), "Expected text operands")
        if op == "field":
            require(len(args) == 1)
            self.text(args[0])
            self.extract(name, args[0])
        elif op == "path":
            self.path(name, *args)
        elif op == "unique":
            scope, rows, deferred = args
            require(
                _id(scope)
                and type(deferred) is list
                and all(type(i) is int and 0 <= i < len(rows) for i in deferred)
                and len(set(deferred)) == len(deferred),
                "Invalid register",
            )
            pending = []
            for i, (left, right) in enumerate(rows):
                if self.text(left) == scope and i in deferred:
                    pending.append(i)
                self.text(right)
            needs = [self.cover[0]]
            index = [(self.span(left, needs), self.span(right, needs)) for left, right in rows]
            self.add(name, op, needs, [scope, index, pending, self.cover[1]])
        elif op in ("is", "equal", "when"):
            require(len(args) == 2, "Expected two operands")
            a, b = args
            require(
                self.types.get(a) == ("bool" if op == "when" else "text")
                and (op == "is" or self.types.get(b) == "text"),
                "Incorrect operands",
            )
            if op == "when":
                self.add(name, op, [a, b])
            else:
                self.add(name, op, [a], b)
        else:
            require(
                all(self.types.get(k) == ("option" if op == "choices" else "bool") for k in args),
                "Wrong operands",
            )
            self.add(name, op, args)


def stage(
    client,
    documents,
    steps,
    outputs,
    *,
    project,
    limits=Limits(context=8192, reply=2048),
    complete=True,
    **options,
):
    """Stage the caller's formal specification as the immutable original request."""
    require(
        all(type(mapping) is dict and all(_id(k) for k in mapping) for mapping in (steps, outputs)),
        "Expected text step names",
    )
    spec = dict(format=1, steps=steps, outputs=outputs, complete=complete, limits=asdict(limits))
    text = _json(spec)
    options.setdefault("block_size", 320)
    options.setdefault("request_block", options["block_size"])
    from .task_graph import _stage
    from .task_work import Work, _manifest

    def declare(graph):
        c = _Compiler(graph, json.loads(text))
        queue = Work(graph, c.judge)
        queue._declare(_manifest(c.jobs, c.roots, c.limits, c.judge))
        return queue

    reader = client.complete_reader
    with reader.lock:
        return _stage(declare, reader, text, documents, project=project, **options)


def reopen(g):
    from .task_work import _manifest

    original = b"".join(g.stream(next(g.sources()))).decode()
    spec = json.loads(original)
    require(_json(spec) == original, "Unexpected specification")
    c = _Compiler(g, spec)
    with g._snapshot():
        row = g._db.execute(
            "SELECT meta FROM graph.entries WHERE kind='execution' AND role='program'"
        ).fetchone()
        require(
            row and row[0] == _json(_manifest(c.jobs, c.roots, c.limits, c.judge)),
            "Changed program",
        )
    return g.work(c.judge)
