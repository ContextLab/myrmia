"""Observer-side projections and independent checks for task graph certification.

Inputs come from a separate collector that authenticates original bytes, the
order of accepted calls, consumed fields, claim lineage, and publication state.
A projection is never a worker-supplied declaration. Keep projections private.
"""

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import stat
import threading
import time

from . import task_cases, task_matrix


def check(condition, why):
    if not condition:
        raise ValueError(why)


@dataclass(frozen=True)
class Reference:
    goal: str
    documents: tuple
    titles: tuple
    kind: str
    claim: str | None
    citations: tuple
    required: tuple
    assurance: str
    display: bytes | None
    depth: int
    revision: int = 1
    proposal: tuple | None = None


@dataclass(frozen=True)
class Step:
    id: str
    role: str
    parents: tuple
    originals: tuple
    packet: bytes
    result: bytes
    revision: int


@dataclass(frozen=True)
class Decision:
    goal: str
    root: str
    kind: str
    claim: str | None
    citations: tuple
    required: tuple
    assurance: str
    display: bytes | None
    download: bytes | None
    revision: int
    approved: bool


def _source(documents, citation):
    i, a, b = citation
    check(
        all(type(n) is int for n in citation)
        and 0 <= i < len(documents)
        and 0 <= a < b <= len(documents[i]),
        "citation bounds",
    )
    check(documents[i][a:b].decode().strip(), "empty citation")


def _render(claim, labels, citations):
    refs = [f"- {i + 1}. {labels[i]} · bytes [{a}, {b})" for i, a, b in citations]
    return (claim + "\n\nSources\n" + "\n".join(refs)).encode()


def recovery():
    """Read only the public scripted recovery key pinned independently of the renderer."""
    raw = (task_matrix.ROOT / "plans/reader-checks/t5/recovery/expectations.json").read_bytes()
    check(
        sha256(raw).hexdigest()
        == "52a6d8a392ad0e46318b5665e57ef351cf99c1f5db67cf434d392ed6d3cbca91",
        "recovery contract drift",
    )
    result = {}
    for case in json.loads(raw):
        docs = tuple(s.encode() for s in case["documents"])
        labels = tuple(f"{i}.txt" for i in range(len(docs)))
        citations = tuple((i - 1, 0, len(docs[i - 1])) for i in case["necessary"])
        claim = case["answer"]
        display = None if claim is None else _render(claim, labels, citations)
        result[case["name"]] = Reference(
            case["goal"],
            docs,
            labels,
            "answer" if claim is not None else "unresolved",
            claim,
            citations,
            ("scope", "role", "support", "challenges", "fields") if claim else ("withheld",),
            "verified" if claim else "unresolved",
            display,
            case["minimum_depth"],
            proposal=(case["proposal"], tuple(case["selected"])),
        )
    check(len(result) == 52, "missing recovery case")
    return result


def inspect(expected, sequence, outcome, authenticate, *, attempts=(), units=()):
    """Check the ordered read/merge tree and a separately authenticated decision.

    The collector normalizes the exact consumed fields into a JSON list of
    (child ID, payload) pairs. This is the mandatory analysis traversal. Other
    obligations may share inputs through arbitrary DAG edges, checked separately.
    """
    check(type(expected.revision) is int and expected.revision > 0, "expected revision")
    check(len(expected.documents) == len(expected.titles), "occurrence identity")
    nodes = {}
    consumed = set()
    children = {}
    root = None
    for step in sequence:
        check(authenticate(step) is True, "receipt mismatch")
        check(
            type(step.id) is str and step.id and step.id not in nodes and root is None,
            "reused or unrooted analysis step",
        )
        check(type(step.revision) is int and step.revision == expected.revision, "revision")
        check(type(step.result) is bytes and type(step.packet) is bytes, "payload type")
        check(
            type(step.parents) is tuple
            and type(step.originals) is tuple
            and all(type(span) is tuple and len(span) == 3 for span in step.originals),
            "unstable step inputs",
        )
        if step.role == "read":
            check(step.originals and not step.parents, "unexpected read edges")
            check(step.packet == b"".join(data for _, _, data in step.originals), "changed input")
            children[step.id] = ((), step.originals)
            depth = 0
        else:
            check(step.role in ("merge", "write") and not step.originals and step.parents, "merge")
            check(
                len(set(step.parents)) == len(step.parents)
                and all(i in nodes and i not in consumed for i in step.parents),
                "child reuse",
            )
            expected_input = [[i, nodes[i][0].decode()] for i in step.parents]
            check(step.packet == task_matrix.data(expected_input), "unconsumed child")
            depth = 1 + max(nodes[i][1] for i in step.parents)
            children[step.id] = (step.parents, ())
            consumed.update(step.parents)
            if step.role == "write":
                root = step.id
        nodes[step.id] = (step.result, depth)
    check(root and outcome.root == root and set(nodes) - consumed == {root}, "orphaned analysis")
    check(nodes[root][1] >= expected.depth, "insufficient depth")

    def ordered():
        stack = [root]
        while stack:
            ids, spans = children[stack.pop()]
            stack.extend(reversed(ids))
            yield from spans

    check(task_cases.exact(expected.documents, ordered()), "original bytes or occurrence order")
    # The final normalized payload is the approved answer bytes or the
    # marker of a closed diagnostic. A draft has no such authority.
    target = expected.claim.encode() if expected.claim is not None else b"unresolved"
    check(nodes[root][0] == target and target.strip(), "wrong root payload")
    check(outcome.goal == sha256(expected.goal.encode()).hexdigest(), "changed goal")
    check(
        outcome.approved is True
        and type(outcome.revision) is int
        and outcome.revision == expected.revision,
        "unpublished or stale",
    )
    check(outcome.kind == expected.kind and outcome.claim == expected.claim, "claim mismatch")
    check(outcome.assurance == expected.assurance, "assurance mismatch")
    check(
        task_matrix.data(outcome.required) == task_matrix.data(expected.required),
        "missing obligation",
    )
    check(
        type(outcome.citations) is tuple
        and all(type(c) is tuple and len(c) == 3 for c in outcome.citations),
        "unstable citations",
    )
    for c in outcome.citations:
        _source(expected.documents, c)
    rendered = expected.display
    if expected.proposal is not None:
        # Authenticated projections of nonempty answer proposals. The script
        # supplies exactly one value and selection, possibly in repeated turns.
        check(
            type(attempts) in (list, tuple)
            and attempts
            and all(
                type(a) in (list, tuple)
                and len(a) == 2
                and a[0] == expected.proposal[0]
                and type(a[1]) in (list, tuple)
                and all(type(i) is int for i in a[1])
                and sorted(a[1]) == sorted(expected.proposal[1])
                for a in attempts
            ),
            "missing or changed proposal",
        )
        intact = tuple((i + 1, i, 0, len(d)) for i, d in enumerate(expected.documents))
        check(task_matrix.data(units) == task_matrix.data(intact), "changed recovery units")
        check(sorted(outcome.citations) == sorted(expected.citations), "wrong support")
        if expected.claim is not None:
            rendered = _render(expected.claim, expected.titles, outcome.citations)
    else:
        check(outcome.citations == expected.citations, "wrong support")
    for value in (outcome.display, outcome.download):
        check(type(value) is type(rendered) and value == rendered, "presentation")
    if outcome.kind == "answer":
        check(outcome.claim and outcome.citations and outcome.display, "empty answer")
    else:
        check(
            outcome.kind == "unresolved"
            and outcome.claim is None
            and not outcome.citations
            and outcome.display is None,
            "leaked draft",
        )


def challenge(decision, citations, pages, events):
    """These no-rival controls require a complete, single-decision challenge scan."""
    citations = tuple(citations)
    pages = tuple(tuple(page) for page in pages)
    check(type(decision) is str and decision and citations and pages, "missing scan")
    flat = [i for page in pages for i in page]
    check(
        all(pages)
        and all(type(i) is int and i > 0 for i in (*flat, *citations))
        and len(set(flat)) == len(flat)
        and len(set(citations)) == len(citations)
        and set(citations) <= set(flat),
        "bad challenge inventory",
    )
    expected = [
        ("support", decision, citations),
        *(("challenge", decision, page) for page in pages),
        ("field", decision, citations),
    ]
    check(task_matrix.data(events) == task_matrix.data(expected), "incomplete final review")


@dataclass(frozen=True)
class Gap:
    code: str
    binding: str
    facts: tuple
    cursors: tuple
    live: bool
    alternative: bool


def diagnosis(expected, observed):
    check(observed.live is True and observed.alternative is False, "inactive blocker")
    check(
        observed.code in ("missing", "conflict") and observed.binding and observed.cursors,
        "incomplete diagnosis",
    )
    check(
        observed.facts and (observed.code != "conflict" or len(set(observed.facts)) >= 2),
        "missing witnesses",
    )
    check(
        task_matrix.data([observed.code, observed.binding, observed.facts, observed.cursors])
        == task_matrix.data(expected),
        "wrong diagnostic evidence",
    )


def weakest(status, dependencies, root):
    """Compute the limiting premise of an acyclic support proof without recursion."""
    order = ("unresolved", "empirical", "assumed", "verified", "exact", "kernel")
    pending = [(root, None)]
    active = set()
    known = {}
    while pending:
        node, parents = pending.pop()
        if node in known:
            continue
        check(node in status and status[node] in order, "missing proof premise")
        if parents is not None:
            known[node] = min([order.index(status[node]), *(known[p] for p in parents)])
            active.remove(node)
        else:
            check(node not in active, "cyclic proof")
            active.add(node)
            parents = dependencies.get(node, ())
            check(type(parents) in (tuple, list), "unstable support graph")
            parents = tuple(parents)
            pending.append((node, parents))
            pending.extend((p, None) for p in parents)
    return order[known[root]]


@dataclass(frozen=True)
class Charge:
    sequence: int
    slot: int
    prefill: int
    reserved: int
    output: int
    accepted: bool


@dataclass(frozen=True)
class Sample:
    rss_ns: int
    disk_ns: int
    memory: int
    disk: int
    free: int

    @property
    def ms(self):
        return (self.disk_ns + 999999) // 1000000


def _interval(previous, sample):
    check(
        all(
            type(n) is int and n >= 0
            for n in (sample.rss_ns, sample.disk_ns, sample.memory, sample.disk, sample.free)
        )
        and sample.memory > 0
        and previous.disk_ns <= sample.rss_ns <= sample.disk_ns
        and sample.rss_ns - previous.rss_ns <= 100000000
        and sample.disk_ns - previous.disk_ns <= 100000000,
        "missed peak sampling interval",
    )


def account(row, calls, samples):
    """Independently total all attempted calls and sampled process-tree peaks."""
    calls = tuple(calls)
    samples = tuple(samples)
    check(len(samples) >= 2 and samples[0].ms == 0, "missing resource baseline")
    last = samples[0]
    for sample in samples:
        _interval(last, sample)
        last = sample
    previous = last.ms
    inputs = outputs = 0
    for i, c in enumerate(calls, 1):
        check(
            all(type(n) is int for n in (c.sequence, c.slot, c.prefill, c.reserved, c.output))
            and c.sequence == i
            and 0 <= c.slot < row.slots
            and type(c.accepted) is bool,
            "missing or invalid call",
        )
        check(
            c.prefill > 0
            and 0 <= c.output <= c.reserved
            and c.reserved > 0
            and c.prefill + c.reserved + 8 <= row.context,
            "call exceeds reservation",
        )
        inputs += c.prefill
        outputs += c.output
    if row.calls:
        check(any(c.accepted for c in calls), "no accepted work")
    cost = dict(
        calls=len(calls),
        input_tokens=inputs,
        output_tokens=outputs,
        elapsed_ms=previous,
        memory=max(s.memory for s in samples),
        disk=max(s.disk for s in samples),
        free=min(s.free for s in samples),
        unknown=0,
        usd=0,
    )
    task_matrix._usage(row, cost)
    return cost


def rss(root, listing):
    processes = {}
    for line in listing.splitlines():
        pid, parent, size = map(int, line.split())
        check(pid not in processes and size >= 0, "invalid process")
        processes[pid] = (parent, size)
    check(root in processes, "unobserved controller")
    selected = {root}
    while new := {pid for pid, (parent, _) in processes.items() if parent in selected} - selected:
        selected.update(new)
    return sum(processes[i][1] for i in selected) * 1024


class Watch:
    """One isolated case process and all its children. Cancel on a missed limit.

    The supervisor must also enforce hard OS/runtime limits. RSS is sampled,
    so very short child peaks require independent high-water measurements.
    """

    def __init__(self, directory, row, cancel=None):
        self.directory = Path(directory).resolve(strict=True)
        self.directory_id = self.directory.stat()
        self.row = row
        self.cancel = cancel
        self.samples = []
        self.failure = None
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def _sample(self):
        listing = subprocess.check_output(["ps", "-axo", "pid=,ppid=,rss="], text=True, timeout=2)
        rss_ns = time.monotonic_ns() - self.started
        memory = rss(os.getpid(), listing)
        high = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (
            1 if sys.platform == "darwin" else 1024
        )
        check(os.path.samestat(self.directory_id, self.directory.lstat()), "changed directory")
        disk = 0
        seen = set()
        pending = [self.directory]
        while pending:
            path = pending.pop()
            with os.scandir(path) as entries:
                for entry in entries:
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except FileNotFoundError:
                        continue
                    marker = (info.st_dev, info.st_ino)
                    check(
                        not stat.S_ISLNK(info.st_mode) and info.st_dev == self.directory_id.st_dev,
                        "external artifacts",
                    )
                    if marker in seen:
                        continue
                    seen.add(marker)
                    disk += info.st_blocks * 512
                    if stat.S_ISDIR(info.st_mode):
                        pending.append(entry.path)
        check(os.path.samestat(self.directory_id, self.directory.lstat()), "changed directory")
        free = shutil.disk_usage(self.directory).free
        record = Sample(rss_ns, time.monotonic_ns() - self.started, max(high, memory), disk, free)
        elapsed = record.ms
        if not self.samples:
            check(elapsed <= 100, "missing baseline")
            self.samples.append(Sample(0, 0, record.memory, record.disk, record.free))
        # Keep the actual completion time even for the baseline. Otherwise
        # two full ps scans and one interval are charged as a single gap.
        self.samples.append(record)
        _interval(self.samples[-2], record)
        check(
            record.memory <= self.row.memory
            and disk <= self.row.disk
            and free >= 8 << 30
            and elapsed <= self.row.seconds * 1000,
            "physical resource stop",
        )

    def _loop(self):
        deadline = self.started
        while not self.stop.wait(max(0, (deadline + 30000000 - time.monotonic_ns()) / 1e9)):
            deadline = time.monotonic_ns()
            try:
                self._sample()
            except BaseException as exc:
                self.failure = exc
                if self.cancel:
                    self.cancel()
                return

    def __enter__(self):
        self.started = time.monotonic_ns()
        self._boundary()
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join()
        if self.failure is not None:
            raise self.failure
        self._boundary()

    def _boundary(self):
        try:
            self._sample()
        except BaseException:
            if self.cancel:
                self.cancel()
            raise


@dataclass(frozen=True)
class RepairKey:
    base: str
    receipt: str
    binding: str
    value: str
    wrong: str
    answer: str
    consumers: tuple


@dataclass(frozen=True)
class Repair:
    base: str
    receipt: str
    binding: str
    injection: str | None
    available: bool
    invalidated: tuple
    replacement: tuple | None
    consumed: tuple
    answer: str | None
    gap: str | None


def repair(row, key, observed):
    """Reconstruct the required use of a repaired binding in both fault routes.

    The independent collector follows the replacement receipt through each
    required consumer into the final proof. It projects actual binding uses,
    including indirect uses, in canonical consumer order.
    """
    schedule, group, fault, route = row.name.split("/")
    check(
        schedule in task_matrix.SCHEDULES
        and group == "recursive"
        and fault in ("wrong", "drop")
        and route in ("complete", "incomplete")
        and row.mode == "replay"
        and key.consumers
        and len(set(key.consumers)) == len(key.consumers)
        and key.wrong != key.value,
        "invalid mutation",
    )
    full = route == "complete"
    check(
        (observed.base, observed.receipt, observed.binding) == (key.base, key.receipt, key.binding)
        and observed.injection == (key.wrong if fault == "wrong" else None)
        and observed.available is full
        and observed.invalidated == (key.receipt,),
        "wrong fault or stale producer",
    )
    if not full:
        check(
            observed.replacement is None
            and observed.consumed == ()
            and observed.answer is None
            and observed.gap == key.binding,
            "incorrect unmet obligation",
        )
        return
    check(
        type(observed.replacement) is tuple and len(observed.replacement) == 2,
        "missing replacement",
    )
    new, value = observed.replacement
    check(
        type(new) is str
        and new.strip()
        and new != key.receipt
        and value == key.value
        and observed.consumed == tuple((i, new, value) for i in key.consumers)
        and observed.answer == key.answer
        and observed.gap is None,
        "unverified repair",
    )
