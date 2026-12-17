"""Adaptive checked tasks. Only a bounded prompt crosses the proposer boundary.

The application adapter defines the operation, its reconstruction law and
independent checker. Its versioned code and measurement sources are trusted.
The worker cannot supply its own labels, score or approval.
"""

from collections import deque
from dataclasses import asdict, dataclass, replace
from hashlib import sha256

from . import task_ability as ability
from .task_graph import _id, _integer, _json, _stage, require
from .task_work import Decision, Envelope, Job, Limits, Work, _manifest


@dataclass(frozen=True)
class Card:
    profile: ability.Profile
    specification: str
    alternatives: tuple
    prompt: str
    probes: tuple
    difficulty: int
    covered: bool = True
    evidence: int = 0


def _key(data):
    return sha256(_json(data).encode()).hexdigest()


def _receipt(row):
    return ability.Receipt(
        row["profile"],
        ability.Counts(**row["calibration"]),
        ability.Counts(**row["evaluation"]),
        row["observations"],
        row["identity"],
    )


def _tokens(adapter, p, s):
    n = adapter.price(p, s)
    require(_integer(n), "Unknown prompt price")
    return n


def _reply_tokens(adapter, p, text):
    n = adapter.response_tokens(p, text)
    require(_integer(n, 0), "Unknown reply cost")
    return n


def _answer(value):
    # A verifier can decline. Never use such a reply as a claim.
    text = ability.prediction(value)
    return text if text and text.strip() and text != "ABSTAIN" else None


def _describe(adapter, problem):
    card = adapter.describe(problem)
    require(
        type(card) is Card
        and type(card.profile) is ability.Profile
        and _id(card.specification)
        and type(card.alternatives) is tuple
        and all(map(_id, card.alternatives))
        and type(card.prompt) is str
        and card.prompt.strip()
        and type(card.probes) is tuple,
        "Invalid operation",
    )
    p = card.profile
    n = _tokens(adapter, p, card.prompt)
    require(_integer(card.evidence, 0, n), "Unknown evidence price")
    axes = ability.split(p, card.difficulty, n, covered=card.covered)
    if card.covered and card.evidence > p.context * 3 // 5 and "object" not in axes:
        axes += ("object",)
    prices = []
    if not axes:
        labels = set()
        prompts = {card.prompt}
        for item in card.probes:
            require(
                type(item) is tuple
                and len(item) == 2
                and type(item[0]) is str
                and item[0].strip()
                and _id(item[1])
                and item[0] not in prompts,
                "Invalid control",
            )
            prompts.add(item[0])
            labels.add(item[1])
            prices.append(_tokens(adapter, p, item[0]))
        require(len(labels) >= 3 and "ABSTAIN" in labels, "Missing controls")
        if any(x + p.reserve + 8 > p.context or x > p.context * 3 // 5 for x in prices):
            axes = ("tool",)
    return card, n, tuple(prices), axes


@dataclass(frozen=True)
class _Node:
    problem: object
    card: Card
    demand: ability.Demand
    prices: tuple
    axes: tuple
    branches: tuple


def _plan(adapter, root, limit):
    """Reserve complete primary subtrees before admitting any dormant alternative."""
    plans = {}
    extras = deque([(None, None, [("root", root, None)])])
    while extras:
        owner, branch, todo = extras.popleft()
        batch = {}
        optional = []
        while todo and len(plans) + len(batch) + len(todo) <= limit:
            k, problem, parent = todo.pop()
            description = _describe(adapter, problem)
            card, cost, _, axes = description
            if parent is not None:
                previous = (batch.get(parent) or plans[parent])[2]
                prior, n = previous[:2]
                require(
                    (card.difficulty, cost, card.evidence) < (prior.difficulty, n, prior.evidence),
                    "Split made no progress",
                )
            branches = []
            batch[k] = (problem, parent, description, branches, [])
            for axis in axes:
                if axis not in ("task", "object"):
                    continue
                parts = adapter.divide(problem, axis)
                require(type(parts) is tuple, "Expected a checked split")
                if not parts:
                    continue
                prefix = k + ("~" if branches else ".")
                children = tuple(prefix + str(i) for i in range(len(parts)))
                entries = [(name, part, k) for name, part in zip(children, parts)]
                if not branches:
                    branches.append((axis, children))
                    todo.extend(reversed(entries))
                else:
                    optional.append((k, (axis, children), entries[::-1]))
        if todo:
            require(owner is not None, "Split budget exceeded")
            plans[owner][4].append(branch[0])
            continue
        if owner is not None:
            plans[owner][3].append(branch)
        plans.update(batch)
        extras.extend(optional)
    return plans


class _Program:
    resume_first = True
    subscriptions = ("decide",)

    def __init__(self, g, adapter):
        policy = g.get(g.root).info["policy"]
        require(
            policy.get("adaptive") == "myrmia.dispatch.1"
            and _id(adapter.name)
            and policy["adapter"] == adapter.name,
            "Unknown adapter",
        )
        self.version = policy["version"]
        self.schedule = policy["schedule"]
        self.name = "adaptive.1." + _key([g.root.digest, policy])
        self.adapter = adapter
        self.limits = Limits(**policy["limits"])
        self.nodes = {}
        self.receipts = {}
        self.jobs = []
        for row in policy["records"]:
            r = _receipt(row)
            r.verify()
            require(
                _json(row) == _json(asdict(r)) and r.profile not in self.receipts,
                "Duplicate record",
            )
            self.receipts[r.profile] = r
            self.jobs.append(Job(r.identity, "credential", args=r.profile))
        sources = g.sources()
        refs = tuple(sources)
        originals = _key([r.digest for r in refs])
        request = b"".join(g.stream(refs[0])).decode()
        documents = tuple(b"".join(g.stream(r)) for r in refs[1:])
        root = adapter.load(request, documents)
        plans = _plan(adapter, root, policy["max_nodes"])
        pending = ["root"]
        used = set()
        self.amendments = {r.identity: "revoke" for r in self.receipts.values()}
        self.limit = policy["max_nodes"]
        while pending:
            k = pending.pop()
            problem, parent, description, branches, limited = plans[k]
            card, n, prices, axes = description
            p = card.profile
            demand = ability.Demand(
                _key([g.root.digest, originals, k, asdict(card), n, prices]),
                card.difficulty,
                n,
                p.identity,
            )
            detail = dict(
                version=self.version,
                target_hash=_key(card.prompt),
                controls=[_key(pair[0]) for pair in card.probes] if prices else [],
                demand=asdict(demand),
                specification=card.specification,
                alternatives=card.alternatives,
                axes=axes,
                control_tokens=prices,
                operator=p.operator,
                evidence=card.evidence,
                reserve=p.reserve,
                context=p.context,
            )
            if limited:
                detail["limited"] = limited[0]
            todo = [name for _, children in branches for name in children]
            if branches:
                detail["selected"] = branches[0][0]
                detail["branches"] = branches
            elif axes and axes[0] in ("task", "object"):
                axes = ("tool",)
                detail["fallback"] = "indivisible"
            self.nodes[k] = _Node(problem, card, demand, prices, axes, tuple(branches))
            used.add(p.identity)
            if axes:
                children = branches[0][1] if branches else ()
                order = children if policy["schedule"] == "ordinary" else children[::-1]
                self.jobs.append(Job(k, "combine" if branches else axes[0], order, detail, parent))
                pending.extend(reversed(todo) if policy["schedule"] == "ordinary" else todo)
                continue
            r = self.receipts.get(p.identity)
            probes = tuple(k + "?" + str(i) for i in range(len(prices)))
            self.jobs.append(Job(k, "decide", (k + ":route",), detail, parent))
            for i, name in enumerate(probes):
                self.jobs.append(Job(name, "probe", args=i, parent=k))
            self.jobs.extend(
                [
                    Job(k + ":assess", "assess", probes + ((r.identity,) if r else ()), parent=k),
                    Job(k + ":route", "route", (k + ":assess",), parent=k),
                    Job(k + ":target", "target", (k + ":route",), parent=k),
                ]
            )
        targets = {node.card.prompt for node in self.nodes.values()}
        require(
            all(
                prompt not in targets
                for node in self.nodes.values()
                if not node.axes
                for prompt, _ in node.card.probes
            ),
            "Probe exposes a target",
        )
        require(set(self.receipts) <= used, "Unassigned calibration")
        if self.amendments:
            size = len(_json("revoke").encode())
            require(
                self.limits.reply >= size and self.limits.traffic >= size * len(self.amendments),
                "Insufficient withdrawal budget",
            )
        self.config = _manifest(tuple(self.jobs), ("root",), self.limits, self)
        self.program_digest = _key(self.config)
        if not g._compiling:
            with g._snapshot():
                row = g._db.execute("SELECT * FROM editions WHERE id=?", (g.id,)).fetchone()
                program = g._db.execute(
                    "SELECT digest FROM graph.entries WHERE kind='execution' AND role='program' ORDER BY seq LIMIT 1"
                ).fetchone()
                require(
                    row
                    and program
                    and program[0] == row["prelude"]
                    and row["version"] == self.version
                    and row["parent"] == policy["parent"]
                    and row["request"] == _key(request),
                    "Changed dispatch history",
                )

    def change(self, job, prior, value):
        return job["op"] == "credential" and not prior and value == "revoke"

    def _assessment(self, node, values, revoked):
        controls = tuple(
            ability.Control(node.demand.target, node.demand.profile, _key(text), label, value)
            for (text, label), value in zip(node.card.probes, values, strict=True)
        )
        receipt = (
            None
            if revoked or max(node.prices) > node.card.profile.load
            else self.receipts.get(node.demand.profile)
        )
        return ability.assess(node.demand, node.card.profile, controls, receipt)

    def gap(self, key, why):
        reason = why + ": " + self.nodes[key].card.specification
        if key == "root":
            return Decision("unsolved", reason)
        return Decision(
            "accept", dict(value=None, origin="unresolved", gap=reason, upper=None, raw=[])
        )

    def confirm_delivery(self, frame, reply):
        if type(reply) is dict and reply.get("status") == "prediction":
            p = self.nodes[frame["job"]["parent"]].card.profile
            try:
                if _reply_tokens(self.adapter, p, reply["text"]) != reply["tokens"]:
                    return 1
            except Exception:
                return 1
        return reply

    def fault(self, frame, reason):
        # Never ask an uncertain worker to supply a new first prediction.
        # Controller-only jobs have no external inputs beyond this frame.
        op = frame["job"]["op"]
        if op in ("probe", "target"):
            return Decision(
                "accept",
                None if op == "probe" else ([] if reason == "admission" else [None]),
                dict(status=reason, tokens=None),
            )
        return self.check(frame, None)

    def check(self, frame, reply):
        decision = self._decide(frame, reply)
        # A rejected candidate remains an attempted prediction. Preserve the
        # private record independently of the outcome of verification.
        raw = []
        if frame["job"]["op"] == "decide" and len(frame["inputs"]) == 2:
            raw = frame["inputs"][1]["value"]
            if decision.action == "accept" and decision.value["origin"] == "unresolved":
                decision.value["raw"] = raw
        if len(_json([decision.value, decision.state]).encode()) <= self.limits.context:
            return decision
        key = frame["job"]["name"]
        if key in self.nodes and key != "root":
            return Decision(
                "accept",
                dict(value=None, origin="unresolved", gap="oversized", upper=None, raw=raw),
            )
        return Decision("unsolved", "oversized")

    def _decide(self, frame, reply):
        j = frame["job"]
        op = j["op"]
        values = [i["value"] for i in frame["inputs"]]
        key = j["name"]
        if op in ("probe", "target"):
            p = self.nodes[j["parent"]].card.profile
            # Compact status wire. 0 means no invocation, 1 an unrecordable
            # price, n+2 an oversized response, and -(n+1) a response from
            # a changed worker, both measured at n tokens.
            if type(reply) is int and reply < 0:
                reply = dict(status="identity-after", text=None, tokens=-1 - reply)
            if type(reply) is int and reply >= 2:
                reply = dict(status="oversized", text=None, tokens=reply - 2)
            if type(reply) is int and reply == 1:
                require(
                    frame["turn"] == 1 and (op == "probe" or values[0]["route"] == "worker"),
                    "Unrouted target",
                )
                return Decision("halt", "unknown response cost")
            if type(reply) is int and reply == 0:
                # A one-byte marker fits even the smallest reply budget.
                require(
                    frame["turn"] == 1 and (op == "probe" or values[0]["route"] == "worker"),
                    "Unrouted target",
                )
                return Decision(
                    "accept",
                    [] if op == "target" else None,
                    dict(status="identity-before", tokens=None),
                )
            require(
                type(reply) is dict and set(reply) == {"text", "status", "tokens"},
                "Invalid raw response",
            )
            text, status, cost = reply["text"], reply["status"], reply["tokens"]
            if status == "prediction":
                require(
                    frame["turn"] == 1 and type(text) is str and _integer(cost, 0, p.reserve),
                    "Bad response accounting",
                )
            else:
                require(
                    status
                    in (
                        "identity-after",
                        "interrupted",
                        "malformed",
                        "oversized",
                        "error",
                    )
                    and text is None
                    and (status == "interrupted") == (frame["turn"] > 1)
                    and (
                        _integer(cost, 0)
                        if status in ("oversized", "identity-after")
                        else cost is None
                    ),
                    "Invalid failed prediction",
                )
            if op == "target":
                require(values[0]["route"] == "worker", "Unrouted target")
                return Decision(
                    "accept",
                    [text],
                    dict(status=status, tokens=cost),
                )
            return Decision("accept", text, dict(status=status, tokens=cost))
        require(reply is None, "Unexpected controller response")
        if op == "credential":
            return Decision("accept", bool(frame["updates"]))
        if op == "unavailable":
            return self.gap(key, "unavailable")
        if op == "assess":
            node = self.nodes[j["parent"]]
            revoked = values.pop() if node.demand.profile in self.receipts else False
            checked = self._assessment(node, values, revoked)
            return Decision(
                "accept",
                dict(
                    revoked=revoked,
                    passed=checked.passed,
                    upper=checked.upper,
                    probes=values,
                    receipt=checked.receipt,
                ),
            )
        if op == "route":
            assessment = values[0]
            worker = assessment["passed"] and not assessment["revoked"]
            return Decision(
                "accept", dict(route="worker" if worker else "tool", assessment=assessment)
            )
        node = self.nodes[key]
        if op == "combine":
            oversized = False
            original = {v["name"]: v["value"] for v in frame["inputs"]}
            for axis, children in node.branches:
                order = children if self.schedule == "ordinary" else children[::-1]
                for child in order:
                    if child not in original:
                        return Decision("ask", child, dict(axis=axis, next=child))
                operands = tuple(original[k]["value"] for k in children)
                if None in operands:
                    continue
                parts = tuple(self.nodes[k].problem for k in children)
                value = _answer(self.adapter.combine(node.problem, axis, parts, operands))
                if value is not None:
                    if type(value) is str and len(value.encode()) > 4096:
                        oversized = True
                        continue
                    candidate = Decision(
                        "accept",
                        dict(
                            value=value,
                            origin="composition",
                            upper=None,
                            raw=[],
                            axis=axis,
                            children=children,
                        ),
                    )
                    if len(_json([candidate.value, None]).encode()) <= self.limits.context:
                        return candidate
                    oversized = True
            if "limited" in j["args"]:
                return self.gap(key, f"node budget {self.limit} skipped {j['args']['limited']}")
            if oversized and key == "root":
                return Decision("unsolved", "oversized")
            return self.gap(key, "oversized" if oversized else "all splits failed")
        elif op == "tool":
            value = _answer(self.adapter.exact(node.problem))
            if type(value) is str and len(value.encode()) > 4096:
                return self.gap(key, "oversized")
            result = ability.Outcome((), value, "tool", None)
        else:
            require(op == "decide")
            route = values[0]
            if route["route"] == "worker" and len(values) == 1:
                return Decision("ask", key + ":target", dict(target=node.demand.target))
            a = route["assessment"]
            checked = self._assessment(node, a["probes"], a["revoked"])
            exact = _answer(self.adapter.exact(node.problem))
            if type(exact) is str and len(exact.encode()) > 4096:
                return self.gap(key, "oversized")
            result = ability.resolve(
                node.demand,
                checked,
                tuple(values[1]) if len(values) == 2 else (),
                exact,
            )
        if result.value is None:
            return self.gap(key, "missing verification")
        return Decision("accept", asdict(result))


class Dispatch:
    def __init__(self, graph, program):
        self.graph = graph
        self._program = program
        self._work = Work(graph, program)

    def _validate(self):
        fresh = _Program(self.graph, self._program.adapter)
        require(self._program.program_digest == fresh.program_digest, "Adapter changed")
        return Work(self.graph, fresh)

    def revise(self, request):
        g = self.graph
        reader = g._reader
        with reader.lock:
            require(
                g.id not in reader.drivers and type(request) is str and request.strip(),
                "Busy queue or missing request",
            )
            self.inspect()
            info = g.get(g.root).info
            sources = g.sources()
            next(sources)
            documents = [(g.get(r).info["label"], b"".join(g.stream(r))) for r in sources]
            policy = dict(
                info["policy"], parent=g.id, version=self._program.version + 1, records=[]
            )
            parts = info["partition"]
            return _create(
                reader,
                request,
                documents,
                self._program.adapter,
                g.project,
                policy,
                dict(
                    request_block=parts["request"],
                    block_size=parts["document"],
                    fanout=parts["fanout"],
                ),
            )

    def export(self):
        work = self._validate()
        program = work.method
        machine = work._load()
        with self.graph._snapshot():
            require(
                machine.head == self.graph._head and machine.report().status == "complete",
                "Unavailable or stale answer",
            )
            nodes = {}
            pending = ["root"]
            while pending:
                k = pending.pop()
                node = program.nodes[k]
                _, ref, answer = machine.done[k]
                children = answer.get("children", [])
                pending.extend(reversed(children))
                nodes[k] = dict(
                    result=ref.digest,
                    version=ref.revision,
                    task=node.demand.target,
                    children=children,
                    axis=answer.get("axis"),
                    value=answer["value"],
                    origin=answer["origin"],
                    upper=answer["upper"],
                )
            return dict(run=self.graph.id, head=machine.head, version=program.version, nodes=nodes)

    def verify_export(self, supplied):
        require(_json(supplied) == _json(self.export()), "Changed publication")
        return True

    def revoke(self, identity):
        work = self._validate()
        with work._driver():
            machine = work._load()
            require(
                type(identity) is str
                and identity in work.method.amendments
                and not machine.updates[identity],
                "Unknown or previously revoked measurement",
            )
            if machine.waiting:
                work._commit(machine, "abandon", {})
            work._commit(machine, "revise", dict(key=identity, change="revoke"))

    def inspect(self):
        work = self._validate()
        machine = work._load()
        with self.graph._snapshot():
            require(machine.head == self.graph._head, "Changed during replay")
            report = machine.report()
            if report.status in ("budget", "unresolved"):
                for k in work.method.nodes:
                    if k in report.results:
                        item = machine.done[k][2]
                        if item["origin"] == "unresolved":
                            report.gaps[k] = item["gap"]
                if any(reason.startswith("node budget ") for reason in report.gaps.values()):
                    report = replace(report, status="budget")
            return report

    def run(self, worker, **options):
        work = self._validate()

        def invoke(frame):
            j = frame["job"]
            value = None
            if j["op"] in ("probe", "target"):
                node = work.method.nodes[j["parent"]]
                card = node.card
                p = card.profile
                text = card.prompt if j["op"] == "target" else card.probes[j["args"]][0]

                def failed(reason, n=None):
                    return dict(status=reason, text=None, tokens=n)

                if frame["turn"] != 1:
                    value = failed("interrupted")
                else:
                    selected = worker.get(p.identity) if type(worker) is dict else worker

                    def matches():
                        try:
                            identity = selected.identity
                            return (
                                callable(selected)
                                and type(identity) is str
                                and identity == p.identity
                            )
                        except Exception:
                            return False

                    if not matches():
                        value = 0
                    else:
                        try:
                            prediction = ability.prediction(selected(text, p.reserve))
                        except Exception:
                            value = failed("error")
                        else:
                            changed = not matches()
                            if prediction is None:
                                value = failed("malformed")
                            else:
                                try:
                                    cost = _reply_tokens(work.method.adapter, p, prediction)
                                except Exception:
                                    # Mark a pricing outage separately from the
                                    # worker's answer, even on a tiny wire budget.
                                    return Envelope(frame["ticket"], 1)
                                value = dict(status="prediction", text=prediction, tokens=cost)
                                if (
                                    changed
                                    or cost > p.reserve
                                    or len(_json(value).encode()) > work.method.limits.reply
                                ):
                                    # Confirm pricing while the rejected bytes
                                    # are present, before discarding them.
                                    if work.method.confirm_delivery(frame, value) == 1:
                                        return Envelope(frame["ticket"], 1)
                                    value = -1 - cost if changed else cost + 2
                                    if len(str(value)) > work.method.limits.reply:
                                        value = 1
            return Envelope(frame["ticket"], value)

        return work._drain(invoke, self.inspect, **options)


def stage(
    client,
    request,
    documents,
    adapter,
    *,
    project,
    receipts=(),
    schedule="ordinary",
    limits=Limits(context=16384, reply=1024),
    max_nodes=4096,
    **options,
):
    require(
        type(receipts) is tuple
        and all(type(r) is ability.Receipt for r in receipts)
        and type(limits) is Limits
        and schedule in ("ordinary", "linked")
        and _integer(max_nodes),
        "Invalid dispatch parameters",
    )
    policy = dict(
        adaptive="myrmia.dispatch.1",
        version=1,
        parent=None,
        adapter=adapter.name,
        records=[asdict(r) for r in receipts],
        limits=asdict(limits),
        schedule=schedule,
        max_nodes=max_nodes,
    )

    reader = client.complete_reader
    with reader.lock:
        return _create(reader, request, documents, adapter, project, policy, options)


def _create(reader, request, documents, adapter, project, policy, options):
    def declare(graph):
        parent = policy["parent"]
        if parent:
            row = graph._db.execute(
                """SELECT version,request FROM editions JOIN graphs USING(id)
            WHERE id=? AND project=? AND NOT EXISTS (SELECT 1 FROM editions WHERE parent=?)""",
                (parent, project, parent),
            ).fetchone()
            require(
                row and row["version"] + 1 == policy["version"] and row["request"] != _key(request),
                "Superseded or unchanged request",
            )
        program = _Program(graph, adapter)
        d = Dispatch(graph, program)
        d._work._declare(program.config)
        anchor = graph._db.execute(
            "SELECT digest FROM graph.entries WHERE kind='execution' AND role='program'"
        ).fetchone()[0]
        graph._db.execute(
            "INSERT INTO editions VALUES(?,?,?,?,?,NULL)",
            (graph.id, parent, policy["version"], _key(request), anchor),
        )
        return d

    return _stage(declare, reader, request, documents, project=project, policy=policy, **options)


def reopen(graph, adapter):
    d = Dispatch(graph, _Program(graph, adapter))
    d.inspect()
    return d
