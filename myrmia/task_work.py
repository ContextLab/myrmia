"""Durable coordination for finite checked jobs.

The local application supplies a deterministic, versioned judge. Only the
proposer is untrusted. Commit a whole wave of reservations before dispatch.
A restart charges abandoned slots and can never reuse their replies.
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import os

from .admission import InferenceSlots
from .task_graph import Ref, _json, _id, _integer, require


@dataclass(frozen=True)
class Job:
    name: str
    op: str
    needs: tuple = ()
    args: object = None
    parent: str | None = None
    source: Ref | None = None
    scope: str = "run"


@dataclass(frozen=True)
class Limits:
    slots: int = 1
    calls: int = 1024
    context: int = 4096
    reply: int = 512
    traffic: int = 8 << 20
    retries: int = 1


@dataclass(frozen=True)
class Envelope:
    ticket: str
    value: object


@dataclass(frozen=True)
class Decision:
    action: str
    value: object
    state: object = None


@dataclass(frozen=True)
class Report:
    status: str
    answers: dict
    gaps: dict
    calls: int
    traffic: int
    counts: dict
    reserved: int
    abandoned: int
    events: int
    tasks: dict
    results: dict


def _bounded(v, limit, depth=0):
    """Refuse expansion before encoding. Leave room for journal and dispatch wrappers."""
    if limit < 1:
        raise OverflowError()
    if type(v) in (list, dict):
        if depth >= 64:
            raise ValueError("Invalid JSON depth")
        limit -= 2 + max(0, len(v) - 1)
        if len(v) > limit:
            raise OverflowError()
        for item in v:
            if type(v) is dict:
                if type(item) is not str:
                    raise ValueError("Expected JSON string key")
                limit = _bounded(item, limit, depth + 1) - 1
                item = v[item]
            limit = _bounded(item, limit, depth + 1)
        return limit
    if type(v) not in (int, bool, float, str, type(None)):
        raise ValueError("Expected JSON data")
    if (type(v) is int and v.bit_length() > 4 * limit) or (type(v) is str and len(v) > limit):
        raise OverflowError()
    remaining = limit - _size(v)
    if remaining < 0:
        raise OverflowError()
    return remaining


def _copy(v):
    return json.loads(_json(v))


def _size(v):
    return len(_json(v).encode())


def _manifest(jobs, roots, limits, judge):
    require(
        type(limits) is Limits
        and type(jobs) is tuple
        and all(
            type(j) is Job
            and type(j.needs) is tuple
            and (j.source is None or type(j.source) is Ref)
            for j in jobs
        )
        and type(roots) is tuple
        and _id(judge.name),
        "Invalid work declaration",
    )
    return _copy(
        dict(
            format=1,
            jobs=[asdict(j) for j in jobs],
            roots=roots,
            limits=asdict(limits),
            judge=judge.name,
        )
    )


def verify_handoffs(dependencies, accepted, observed):
    """Compare each input occurrence with the authoritative result at that version.

    The caller supplies ordered dependency names and a mapping to (Ref, value).
    Equal answers from other producers cannot substitute for the intended input.
    """
    require(type(observed) is list and len(observed) == len(dependencies), "Missing handoff")
    for key, given in zip(dependencies, observed):
        require(key in accepted, "No accepted producer")
        ref, value = accepted[key]
        expected = dict(
            name=key,
            scope=ref.scope,
            number=ref.number,
            revision=ref.revision,
            digest=ref.digest,
            value=value,
        )
        require(_json(given) == _json(expected), "Changed input occurrence")
    return True


class _Machine:
    """Recompute every decision, dispatch, handoff and link from committed events."""

    def __init__(self, g, method):
        self.g = g
        self.method = method
        self.tasks = {}
        self.provenance = {}
        self.pending = None
        self.active = {}
        self.discovered = set()
        self.done = {}
        self.history = {}
        self.dynamic = {}
        self.resume = {}
        self.renewing = set()
        self.updates = {}
        self.failed = {}
        self.halted = {}
        self.retries = Counter()
        self.counts = Counter()
        self.order = {}
        self.waiting = []
        self.floor = {}
        self.consumers = {}
        self.traffic = self.calls = self.abandoned = self.events = 0
        self.rows = None

    def record(
        self, kind, role, info, source=0, target=0, pos=0, scope="run", number=None, revision=1
    ):
        if self.rows is None:
            node = self.g._put(
                kind,
                role,
                info,
                source=source,
                target=target,
                pos=pos,
                scope=scope,
                number=number,
                revision=revision,
            )
            return self.g._count, node
        row = self.pending if self.pending is not None else next(self.rows, None)
        self.pending = None
        require(
            row is not None
            and tuple(row)[1:-1]
            == (
                kind,
                number or row["seq"],
                revision,
                scope,
                role,
                source,
                target,
                pos,
                _json(info),
                b"",
            ),
            "Unexpected task event or handoff",
        )
        return row["seq"], None if kind in ("link", "retire") else self.g._ref(row)

    def link(self, a, b, role, pos=0):
        self.record("link", role, {}, a, b, pos)

    def original(self, ref):
        if self.rows is None:
            return self.g._resolve(ref)
        with self.g._snapshot():
            require(self.g._head == self.head, "Changed during replay")
            return self.g._resolve(ref)

    def prefix(self):
        start, _ = self.g._formal_bounds(completed=False)
        require(not self.g._formal(), "Formal graph owns the computation")
        return start

    def init(self, config):
        require(
            type(config) is dict
            and set(config) == {"format", "limits", "judge", "jobs", "roots"}
            and type(config["format"]) is int
            and type(config["roots"]) is list
            and all(_id(k) for k in config["roots"])
            and type(config["jobs"]) is list
            and type(config["limits"]) is dict
            and set(config["limits"]) == set(Limits.__dataclass_fields__)
            and all(
                type(j) is dict
                and set(j) == set(Job.__dataclass_fields__)
                and _id(j["name"])
                and type(j["needs"]) is list
                and (j["parent"] is None or _id(j["parent"]))
                and (
                    j["source"] is None
                    or (
                        type(j["source"]) is dict
                        and set(j["source"]) == set(Ref.__dataclass_fields__)
                    )
                )
                for j in config["jobs"]
            ),
            "Invalid program fields",
        )
        expected = getattr(self.method, "program_digest", None)
        if expected is not None:
            require(
                sha256(_json(config).encode()).hexdigest() == expected, "Wrong compiled program"
            )
        self.limits = limits = Limits(**config["limits"])
        require(
            config["format"] == 1 and config["judge"] == self.method.name and _id(self.method.name),
            "Wrong method version",
        )
        require(
            all(_integer(n, 0 if k == "retries" else 1) for k, n in asdict(limits).items()),
            "Invalid work limits",
        )
        self.jobs = {j["name"]: j for j in config["jobs"]}
        self.roots = config["roots"]
        require(
            len(self.jobs) == len(config["jobs"])
            and self.roots
            and len(set(self.roots)) == len(self.roots)
            and set(self.roots) <= self.jobs.keys(),
            "Unknown or duplicate root",
        )
        for k, j in self.jobs.items():
            require(
                _id(k)
                and _id(j["op"])
                and _id(j["scope"])
                and all(_id(dep) and dep in self.jobs for dep in j["needs"]),
                "Unknown job",
            )
            if j["source"] is not None:
                original = Ref(**j["source"])
                require(
                    original.kind == "object" and self.original(original)["role"] == "fragment",
                    "Expected an original fragment",
                )
            self.dynamic[k] = []
            self.provenance[k] = []
            self.updates[k] = []
            parent = j["parent"]
            require(parent is None or parent in self.tasks, "Parent must precede child")
            seq, self.tasks[k] = self.record("task", "job", j, scope=j["scope"])
            self.link(self.tasks[parent].number if parent else 1, seq, "subtask")
            if j["source"] is not None:
                self.link(seq, original.number, "uses")
        for k, j in self.jobs.items():
            for pos, dep in enumerate(j["needs"]):
                self.consumers.setdefault(dep, set()).add(k)
                self.link(self.tasks[k].number, self.tasks[dep].number, "requires", pos)
        self.activate(self.roots)

    def activate(self, keys):
        todo = list(reversed(keys))
        while todo:
            k = todo.pop()
            if k in self.active:
                continue
            self.active[k] = None
            self.discovered.add(k)
            self.order[k] = self.calls
            todo.extend(reversed(self.needs(k)))

    def needs(self, k):
        return self.jobs[k]["needs"] + self.dynamic[k]

    def frame(self, k, index, *, lower=False):
        job = self.jobs[k]
        frame = dict(
            job=job,
            turn=self.counts[k] + 1,
            attempt=self.calls + index + 1,
            state=self.resume.get(k),
            updates=self.updates[k],
            inputs=[],
        )
        if job["source"] is not None:
            raw = self.original(Ref(**job["source"]))["raw"]
            # Lossless even if a scalar straddles a fragment. The worker receives bytes
            # in hexadecimal for that case and must explicitly reconstruct them.
            try:
                frame["text"] = raw.decode()
            except UnicodeDecodeError:
                frame["hex"] = raw.hex()
        room = self.limits.context - self.limits.reply - _size(frame)
        if room < 0:
            return None
        for dep in self.needs(k):
            if lower and dep not in self.done:
                item = dict(
                    name=dep,
                    scope=self.jobs[dep]["scope"],
                    number=1,
                    revision=1,
                    digest="0" * 64,
                    value=0,
                )
            else:
                _, ref, value = self.done[dep]
                item = dict(
                    name=dep,
                    scope=ref.scope,
                    number=ref.number,
                    revision=ref.revision,
                    digest=ref.digest,
                    value=value,
                )
            room -= _size(item) + int(bool(frame["inputs"]))
            if room < 0:
                return None
            frame["inputs"].append(item)
        frame["ticket"] = sha256(_json([self.g.id, self.events, frame]).encode()).hexdigest()
        return frame

    def ready(self):
        if self.halted:
            return [], False
        todo = [k for k in self.active if k not in self.done and k not in self.failed]
        available = sorted(
            (k for k in todo if all(x in self.done for x in self.needs(k))), key=self.order.get
        )
        if getattr(self.method, "resume_first", False):
            ready_subscribers = [k for k in available if k in self.resume or k in self.renewing]
            if ready_subscribers:
                available = ready_subscribers
        if not available:
            return [], False
        limits = self.limits
        if self.calls + len(todo) > limits.calls:
            return [], "calls"
        chosen = available[: limits.slots]
        frames = []
        # A completed result may need to lose its authority even when no
        # budget remains for computing a replacement.
        reserve = sum(
            _size(value)
            for name, value in getattr(self.method, "amendments", {}).items()
            if not self.updates[name]
        )
        cost = limits.context * len(todo) + reserve
        # Reuse only the size of an unchanged lower bound. Every chosen frame
        # is rebuilt in full. The ticket has constant width. The attempt number
        # can change width even for an otherwise untouched job.
        digits = len(str(self.calls + 1))
        for k in [*chosen, *(x for x in todo if x not in chosen)]:
            if k not in chosen and k in self.floor:
                size = self.floor[k] + digits
            else:
                frame = self.frame(k, len(frames) if k in chosen else 0, lower=k not in chosen)
                if frame is None:
                    return [], "context"
                size = _size(frame) + limits.reply
                if k in chosen:
                    frames.append(frame)
                else:
                    self.floor[k] = size - digits
            if size > limits.context:
                return [], "context"
            cost += size
            if self.traffic + cost > limits.traffic:
                return [], "traffic"
        return frames, False

    def reserve(self):
        require(not self.waiting, "Unsettled wave")
        frames, _ = self.ready()
        require(frames, "Work not ready")
        self.waiting = frames
        for frame in frames:
            k = frame["job"]["name"]
            self.floor.pop(k, None)
            self.counts[k] += 1
            self.calls += 1
            self.order[k] = self.calls
            self.traffic += _size(frame) + self.limits.reply + self.limits.context
            seq, _ = self.record(
                "execution", "dispatch", frame, self.tasks[k].number, scope=self.jobs[k]["scope"]
            )
            self.provenance[k].append(seq)
            self.link(self.tasks[k].number, seq, "attempt")
            for i, dep in enumerate(self.needs(k)):
                self.link(seq, self.done[dep][0], "uses", i)

    def retry(self, k, reason):
        self.retries[k] += 1
        if self.jobs[k]["op"] in getattr(self.method, "subscriptions", ()):
            self.renewing.add(k)
        if self.retries[k] > self.limits.retries:
            self.failed[k] = reason

    def check_replies(self, responses, *, abandoned=False):
        decisions = []
        require(self.waiting and len(responses) == len(self.waiting), "Unmatched replies")
        for frame, item in zip(self.waiting, responses):
            require(
                type(item) is dict
                and ("cleanup" not in item or item["cleanup"] is True)
                and set(item) - {"cleanup"} in ({"ticket", "fault"}, {"ticket", "value"})
                and item["ticket"] == frame["ticket"],
                "Malformed or stale delivery",
            )
            if "fault" in item:
                require(
                    item["fault"]
                    in (
                        ("interrupted",)
                        if abandoned
                        else ("admission", "failure", "malformed", "stale", "oversized")
                    ),
                    "Invalid fault",
                )
                recover = getattr(self.method, "fault", None)
                if recover is None:
                    decisions.append(None)
                    continue
            names = self.needs(frame["job"]["name"])
            verify_handoffs(names, {k: self.done[k][1:] for k in names}, frame["inputs"])
            if "fault" in item:
                decision = recover(_copy(frame), item["fault"])
            else:
                try:
                    _bounded(item["value"], self.limits.reply)
                except OverflowError as err:
                    raise ValueError("Unbounded reply") from err
                # A failed live recheck must be journaled before releasing the
                # reservation. Replay may never rewrite a committed observation.
                confirm = getattr(self.method, "confirm_delivery", None)
                if confirm is not None:
                    observed = confirm(_copy(frame), _copy(item["value"]))
                    if self.rows is None:
                        require(_size(observed) <= self.limits.reply, "Unbounded confirmation")
                        item["value"] = observed
                    else:
                        require(_json(observed) == _json(item["value"]), "Changed delivery price")
                decision = self.method.check(_copy(frame), _copy(item["value"]))
            require(
                type(decision) is Decision
                and decision.action in ("ask", "accept", "retry", "unsolved", "halt"),
                "Invalid checker decision",
            )
            action, value, state = _copy([decision.action, decision.value, decision.state])
            require(_size([value, state]) <= self.limits.context, "Unbounded scratch message")
            decisions.append((action, value, state))
        return decisions

    def settle(self, responses, decisions):
        for frame, item, decision in zip(self.waiting, responses, decisions):
            k = frame["job"]["name"]
            job = self.jobs[k]
            owner = self.tasks[k].number
            if item.get("cleanup"):
                self.halted[k] = "worker lease cleanup failed"
            if decision is None:
                self.retry(k, item["fault"])
                continue
            action, value, state = decision
            if action != "retry":
                self.renewing.discard(k)
            info = dict(ticket=frame["ticket"], value=value, state=state)
            seq, _ = self.record(
                "request" if action == "ask" else "note", action, info, owner, scope=job["scope"]
            )
            self.provenance[k].append(seq)
            self.link(owner, seq, "message")
            if action == "ask":
                require(
                    _id(value) and value in self.jobs and value not in self.needs(k),
                    "Unknown or repeated request",
                )
                self.dynamic[k].append(value)
                self.consumers.setdefault(value, set()).add(k)
                self.resume[k] = state
                self.activate([value])
                self.link(seq, self.tasks[value].number, "requests")
                for i, dep in enumerate(frame["inputs"]):
                    self.link(seq, self.done[dep["name"]][0], "uses", i)
            elif action == "retry":
                self.retry(k, value)
            elif action == "halt":
                self.halted[k] = value
            elif action == "unsolved":
                self.failed[k] = value
            else:
                previous = self.history.get(k)
                index, ref = self.record(
                    "result",
                    "checked",
                    info,
                    owner,
                    scope=job["scope"],
                    number=previous.number if previous else None,
                    revision=previous.revision + 1 if previous else 1,
                )
                self.link(owner, index, "result")
                self.link(index, seq, "justified")
                for i, dep in enumerate(self.needs(k)):
                    self.link(index, self.done[dep][0], "depends", i)
                self.done[k] = (index, ref, value)
                for parent in self.consumers.get(k, ()):
                    self.floor.pop(parent, None)
                self.history[k] = ref
        self.waiting = []

    def check_change(self, payload):
        key = payload["key"]
        change = payload["change"]
        require(
            not self.waiting
            and (key in self.discovered or key in getattr(self.method, "amendments", {}))
            and _size(change) <= self.limits.reply,
            "Invalid revision",
        )
        require(
            self.method.change(_copy(self.jobs[key]), _copy(self.updates[key]), _copy(change))
            is True,
            "Unverified correction",
        )
        require(self.traffic + _size(change) <= self.limits.traffic, "No amendment budget")

    def revise(self, payload):
        self.floor.clear()
        key = payload["key"]
        change = payload["change"]
        self.traffic += _size(change)
        self.updates[key].append(change)
        dirty = {key}
        while True:
            before = len(dirty)
            dirty.update(k for k in self.jobs if dirty.intersection(self.needs(k)))
            if before == len(dirty):
                break
        for k in self.jobs:
            if k not in dirty:
                continue
            if k in self.done:
                index, _, _ = self.done.pop(k)
                self.record("retire", "obsolete", {}, index, self.tasks[key].number)
            for old in self.provenance[k]:
                self.record("retire", "obsolete", {}, old, self.tasks[key].number)
            self.provenance[k].clear()
            if self.dynamic[k]:
                # The old continuation cannot survive a changed premise. Keep
                # its priority while reacquiring the subscription, even on retry.
                self.renewing.add(k)
            self.resume.pop(k, None)
            self.dynamic[k].clear()
            self.failed.pop(k, None)
            self.retries[k] = 0
            self.order[k] = self.calls
        self.active.clear()
        self.activate(self.roots)

    def prepare(self, action, payload):
        fields = {
            "reserve": set(),
            "abandon": set(),
            "finish": {"replies"},
            "revise": {"key", "change"},
        }
        require(
            action in fields
            and type(payload) is dict
            and set(payload) == fields[action]
            and (action != "finish" or type(payload["replies"]) is list),
            "Unexpected event payload",
        )
        if action == "abandon":
            return self.check_replies(self._abandoned(), abandoned=True)
        if action == "finish":
            return self.check_replies(payload["replies"])
        if action == "revise":
            self.check_change(payload)

    def _abandoned(self):
        return [dict(ticket=f["ticket"], fault="interrupted") for f in self.waiting]

    def transition(self, action, payload, decisions):
        self.record("execution", action, payload, 1)
        if action == "reserve":
            self.reserve()
        elif action == "finish":
            self.settle(payload["replies"], decisions)
        elif action == "abandon":
            require(self.waiting, "No reservation")
            self.abandoned += len(self.waiting)
            self.settle(self._abandoned(), decisions)
        elif action == "revise":
            self.revise(payload)
        else:
            raise ValueError("Unknown action")
        self.events += 1

    def _pages(self, seq):
        # Release all SQLite cursors before calling application code. The authenticated
        # head must be identical at each page, reference lookup and final publication.
        while True:
            with self.g._snapshot():
                require(self.g._head == self.head, "Changed during replay")
                rows = self.g._db.execute(
                    "SELECT * FROM graph.entries WHERE seq>? ORDER BY seq LIMIT 32", (seq,)
                ).fetchall()
            if not rows:
                return
            yield from rows
            seq = rows[-1]["seq"]

    def replay(self):
        with self.g._snapshot():
            start = self.prefix()
            self.head = self.g._head
        self.rows = self._pages(start)
        row = next(self.rows, None)
        require(row is not None and row["role"] == "program", "No program at ingest boundary")
        config = json.loads(row["meta"])
        self.pending = row
        self.record("execution", "program", config, 1)
        self.init(config)
        # One control row followed by its entire expected graph delta.
        while (event := next(self.rows, None)) is not None:
            self.pending = event
            action = event["role"]
            payload = json.loads(event["meta"])
            self.transition(action, payload, self.prepare(action, payload))
        self.rows = None

    def report(self):
        ready, blocked = self.ready() if not self.waiting else ([], False)
        gaps = {k: v for k, v in self.failed.items() if k in self.active}
        gaps.update(self.halted)
        complete = not self.halted and all(k in self.done for k in self.roots)
        if complete:
            status = "complete"
        elif self.waiting or ready:
            status = "ready"
        elif blocked:
            status = "budget"
        else:
            status = "unresolved"
        # A known cycle is useful even while a separate branch is budget-blocked.
        if status in ("unresolved", "budget"):
            for k in self.active:
                if k in self.done or k in gaps:
                    continue
                pending = list(self.needs(k))
                visited = set()
                while pending:
                    dep = pending.pop()
                    if dep == k:
                        gaps[k] = "cycle"
                        break
                    if dep not in visited and dep not in self.done:
                        visited.add(dep)
                        pending.extend(self.needs(dep))
        if blocked:
            for k in self.active:
                if k not in self.done:
                    gaps.setdefault(k, blocked)
        return Report(
            status,
            {k: self.done[k][2] for k in self.roots} if complete else {},
            gaps,
            self.calls,
            self.traffic,
            dict(self.counts),
            len(self.waiting),
            self.abandoned,
            self.events,
            self.tasks.copy(),
            {k: r for k, (_, r, _) in self.done.items() if k in self.active},
        )


class Work:
    """A controller-owned queue, resumable by graph ID and method version."""

    def __init__(self, graph, method):
        self.graph = graph
        self.method = method

    @contextmanager
    def _driver(self):
        reader = self.graph._reader
        with reader.lock:
            require(
                not InferenceSlots.occupied()
                and not reader.closed
                and not self.graph._closing
                and not reader.closing_work
                and self.graph.id not in reader.drivers,
                "Work already running",
            )
            reader.drivers[self.graph.id] = self.graph
        try:
            yield
        finally:
            with reader.lock:
                reader.drivers.pop(self.graph.id)

    def start(self, jobs, roots, limits):
        spec = _manifest(jobs, roots, limits, self.method)
        g = self.graph
        with self._driver(), g._snapshot(write=True):
            self._declare(spec)
        return self

    def _declare(self, spec):
        g = self.graph
        machine = _Machine(g, self.method)
        require(machine.prefix() == g._count, "Expected fresh staged inputs")
        machine.record("execution", "program", spec, 1)
        machine.init(spec)

    def _load(self):
        machine = _Machine(self.graph, self.method)
        machine.replay()
        return machine

    def inspect(self):
        machine = self._load()
        with self.graph._snapshot():
            require(machine.head == self.graph._head, "Changed during replay")
            return machine.report()

    def _commit(self, machine, action, payload):
        decisions = machine.prepare(action, payload)
        with self.graph._snapshot(write=True):
            require(self.graph._head == machine.head, "Stale work")
            machine.transition(action, payload, decisions)
            machine.head = self.graph._head

    def revise(self, name, change):
        with self._driver():
            self._commit(self._load(), "revise", _copy(dict(key=name, change=change)))

    def _invoke(self, worker, frame, limit):
        controller = self.graph._reader.controller
        ticket = frame["ticket"]
        item = None
        try:
            # Keep a per-worker reference too, even if shutdown itself is interrupted.
            with (
                controller.local_pool.reserve() if os.name == "posix" else nullcontext(),
                controller.inference_slots,
            ):
                prompt = _copy(frame)
                try:
                    item = self._delivery(ticket, worker(prompt), limit)
                except Exception:
                    item = dict(ticket=ticket, fault="failure")
        except Exception:
            if item is None:
                return dict(ticket=ticket, fault="admission")
            # A release error must not rewrite a received reply, a known
            # non-call, or a terminal pricing failure as a worker failure.
            item["cleanup"] = True
        return item

    @staticmethod
    def _delivery(ticket, response, limit):
        if type(response) is not Envelope:
            return dict(ticket=ticket, fault="malformed")
        if type(response.ticket) is not str or response.ticket != ticket:
            return dict(ticket=ticket, fault="stale")
        try:
            _bounded(response.value, limit)
            raw = _json(response.value)
            if len(raw.encode()) > limit:
                return dict(ticket=ticket, fault="oversized")
            return dict(ticket=ticket, value=json.loads(raw))
        except OverflowError:
            return dict(ticket=ticket, fault="oversized")
        except (TypeError, ValueError, RecursionError):
            return dict(ticket=ticket, fault="malformed")

    def run(self, worker, *, waves=None, after_commit=None):
        """Drain checked jobs or stop at a committed wave. A hook may simulate a crash."""
        return self._drain(worker, self.inspect, waves=waves, after_commit=after_commit)

    def _drain(self, worker, final, *, waves=None, after_commit=None):
        require(waves is None or _integer(waves), "Invalid wave limit")
        g = self.graph
        with self._driver():
            machine = self._load()
            limits = machine.limits
            require(limits.slots <= g._reader.controller.max_workers, "Insufficient slots")

            def commit(action, payload):
                self._commit(machine, action, payload)
                if after_commit:
                    after_commit(action)

            if machine.waiting:
                commit("abandon", {})
            n = 0
            while waves is None or n < waves:
                with g._snapshot():
                    require(g._head == machine.head, "Stale work")
                    if machine.report().status != "ready":
                        break
                controller = g._reader.controller
                with (
                    controller.local_pool.reserve() if os.name == "posix" else nullcontext(),
                    ThreadPoolExecutor(max_workers=limits.slots) as pool,
                ):
                    commit("reserve", {})
                    futures = [
                        pool.submit(self._invoke, worker, f, limits.reply) for f in machine.waiting
                    ]
                    commit("finish", dict(replies=[future.result() for future in futures]))
                n += 1
            return final()
