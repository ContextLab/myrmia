"""One registered prose regression. No panel, arbitrary input, scoring or resume."""

from contextlib import closing
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import threading
import time

from myrmia import Client, ledger
from myrmia.delivery import Llama, canonical, digest
from myrmia.evidence import Evidence, PROBE
from myrmia.native import BUILD, LIBRARIES, WEIGHTS, require
from myrmia.native_worker import Worker
from .check_contract import PROSE_CASES, Registrar, contract
from .correctness_oracle import coverage, spans
from .hard_cases import cases
from .prose_review import final_scan
from .hotpot_v2_runner import goal
from .study_gate import build, claim, need


def inputs(name):
    need(name in PROSE_CASES)
    scheduler, key = name.split("/")
    case = next(c for c in cases() if c["name"] == key)
    files = [(f"{i}.txt", "\n\n".join(t.splitlines())) for i, t in enumerate(case["documents"])]
    return (
        dict(
            files=files, task=goal("evidence", case["question"]), scheduler=scheduler, fraction=0.6
        ),
        dict(answer=case["answer"], support=case["support"], status=case["outcome"], depth=3),
    )


def manifest(name):
    fixture, expected = inputs(name)
    # Freeze the complete dynamic prompt generator, including handling of
    # previously unknown child outputs. Bind individual prompts in the trace.
    prompts = dict(
        task=fixture["task"],
        template=Llama.template,
        generator=build(),
        resource_policy="tree-rss-250ms-v1",
        cpu=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string", "hw.memsize", "hw.logicalcpu"], text=True
        ).splitlines(),
    )
    return contract(name, *(digest(canonical(x)) for x in (fixture, expected, prompts)))


def positive(fixture, expected, citations, claims, rendered):
    """Compare mandatory sentence bytes independently of renderer and claim."""
    files = [s.encode() for _, s in fixture["files"]]
    required = []
    for i, j in expected["support"]:
        lines = files[i].split(b"\n\n")
        start = sum(len(line) + 2 for line in lines[:j])
        required.append((i, start, start + len(lines[j])))
    valid = spans(files, citations)
    observed = []
    refs = []
    if valid:
        for i, a, b in citations:
            raw = files[i][a:b]
            observed.append((i, b - len(raw.lstrip()), a + len(raw.rstrip())))
            refs.append(f"- {i + 1}. {fixture['files'][i][0]} · bytes [{a}, {b})")
    return dict(
        claim=claims == [expected["answer"]],
        support=valid and sorted(required) == sorted(observed),
        display=bool(refs) and rendered == expected["answer"] + "\n\nSources\n" + "\n".join(refs),
    )


def delivered(files, units, turns, tree):
    """Reconstruct original UTF-8 passages and each actual child handoff."""
    raw = [t.encode() for _, t in files]
    observed, seen = [], set()
    for seq, role, ids, parents, text in turns:
        if (
            type(seq) is not int
            or seq in seen
            or seq not in tree
            or any(type(x) is not int for x in (*ids, *parents))
        ):
            return False
        node, parent, _ = tree[seq]
        children = sorted((n, s, output) for s, (n, p, output) in tree.items() if p == node)
        if role == "read":
            if not ids or len(ids) > 32 or parents or children or parent is None:
                return False
            lines = []
            for label, uid in enumerate(ids):
                if uid not in units:
                    return False
                i, a, b = units[uid]
                if not spans(raw, [(i, a, b)]):
                    return False
                observed.append((i, a, b))
                title = json.dumps(files[i][0], ensure_ascii=False)
                lines.append(
                    f"[{chr(65 + label + (6 if label >= 26 else 0))}] Document {i + 1} {title}\n"
                    + raw[i][a:b].decode()
                )
        else:
            if (
                role != ("write" if parent is None else "merge")
                or ids
                or not children
                or parents != [s for n, s, output in children]
                or not set(parents) <= seen
            ):
                return False
            lines = [f"Note {n}\n{output}" for n, s, output in children]
        if text != "\n".join(lines):
            return False
        seen.add(seq)
    return (
        seen == tree.keys()
        and sum(p is None for n, p, o in tree.values()) == 1
        and coverage(list(map(len, raw)), observed)
    )


def tree_rss(root, listing):
    processes = {}
    for line in listing.splitlines():
        pid, parent, size = map(int, line.split())
        processes[pid] = (parent, size)
    require(root in processes, "Missing process measurement")
    active = {root}
    while children := {pid for pid, (parent, _) in processes.items() if parent in active} - active:
        active.update(children)
    return sum(processes[pid][1] for pid in active) * 1024


class Guard:
    """The private controller owns one native subprocess and its case directory."""

    def __init__(self, state, budget, start):
        self.state, self.budget, self.start = state, budget, start
        self.peak = self.disk = self.samples = 0
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.failure = None
        self.worker = None
        self.thread = threading.Thread(target=self.monitor, daemon=True)

    def check(self):
        with self.lock:
            require(self.failure is None, "Resource watchdog stopped")
            limit = self.budget.limit
            listing = subprocess.check_output(
                ["ps", "-axo", "pid=,ppid=,rss="], text=True, timeout=3
            )
            self.peak = max(self.peak, tree_rss(os.getpid(), listing))
            size = 0
            for path in self.state.rglob("*"):
                try:
                    size += path.stat().st_blocks * 512
                except FileNotFoundError:  # SQLite can remove its WAL between listing and stat.
                    continue
            self.disk = max(self.disk, size)
            self.samples += 1
            require(
                time.monotonic() - self.start < limit.seconds
                and time.time() < self.budget.deadline,
                "Time limit",
            )
            require(self.peak <= limit.memory, "Aggregate memory limit")
            require(
                self.disk < limit.disk - (1 << 20)
                and shutil.disk_usage(self.state).free >= limit.reserve + limit.disk,
                "Disk limit",
            )

    def monitor(self):
        while not self.stop.wait(0.25):
            try:
                self.check()
            except Exception as exc:
                self.failure = exc
                if self.worker:
                    self.worker.cancel()
                return


def preflight(reader, rid, worker):
    """Run the actual planner on a disposable snapshot, with no inference."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        with reader.connection(rid) as src:
            src.backup(db)
        row = db.execute("select config,generation from run").fetchone()
        cfg = json.loads(row["config"])
        flow = Evidence(reader, db, cfg, row["generation"])
        flow.engine = worker
        # The live preflight is one charged turn. Include it in the floor.
        db.execute("update run set calls=1")
        db.commit()
        probe = flow.request("probe", 0, "Return OK", "Space  .\r\nÅ 🙂\t", PROBE, 8)
        flow.plan_tree()
        flow.reserve_tree()
        count, depth = db.execute("select count(*),max(level) from nodes").fetchone()
        require(depth >= 3, "Insufficient merge depth")
        requests = [probe] + [
            flow.read_request(n)
            for n in db.execute("select * from nodes where level=0 order by id")
        ]
        known = sum(len(worker.prepare(q["text"], q["limit"])) + q["limit"] for q in requests)
        challenge = sum(1 for _ in flow.pages(flow.ids(), flow.payload, flow.page))
        # Positive short answers need a proposal, support, whole-corpus
        # challenge and coverage in addition to the probe, tree and planner.
        floor = 1 + count + 1 + flow.minimum_search + 3 + challenge
        require(floor <= cfg["max_calls"], "Positive path exceeds ceiling")
        return dict(
            tree=count,
            depth=depth,
            minimum_search=flow.minimum_search,
            challenge=challenge,
            minimum_calls=floor,
            probe_and_read_reservation=known,
        )


def observe(reader, rid, view, fixture, oracle, receipts):
    """Only the private ledger holds prompts, raw replies, and receipt material."""
    terminal = view["status"] in ("complete", "unresolved")
    replay = ledger.replay(reader, rid) if terminal else None
    turns = []
    trace = []
    accepted = []
    with reader.connection(rid) as db:
        cfg = json.loads(db.execute("select config from run").fetchone()[0])
        units = {
            uid: (i, a, b) for uid, i, a, b in db.execute("select id,file,start,end from ev_units")
        }
        tree = {
            seq: (n, p, out)
            for seq, n, p, out in db.execute(
                """select t.seq,n.id,n.parent,t.output from ev_turns t join nodes n on n.id=t.node
              where t.role in ('read','merge','write') and t.state='accepted'"""
            )
        }
        for row in db.execute("select * from ev_turns order by id"):
            q = json.loads(row["request"])
            proof = json.loads(row["proof"] or "{}")
            trace.append(
                dict(
                    seq=q["seq"],
                    role=q["role"],
                    state=row["state"],
                    node=q["node"],
                    sources=q["sources"],
                    parents=q["parents"],
                    prompt=digest(q["text"].encode()),
                    prefill=proof.get("prefill"),
                    generated=proof.get("generated"),
                    limit=q["limit"],
                )
            )
            if row["state"] == "accepted":
                accepted.append((q, row["output"]))
            if row["state"] == "accepted" and q["role"] in ("read", "merge", "write"):
                turns.append(
                    (
                        q["seq"],
                        q["role"],
                        q["sources"],
                        q["parents"],
                        q["text"][q["begin"] : q["end"]],
                    )
                )
        credited = [r[0] for r in db.execute("select credited from files order by id")]
        depth = db.execute("select max(level) from nodes").fetchone()[0] or 0
        bound = [
            digest(canonical([json.loads(r), json.loads(p or "{}")]))
            for r, p in db.execute("select request,proof from ev_turns order by id")
        ]
        published = (
            db.execute("""select r.decision,r.body,d.claim,d.sources,d.state,d.reason from ev_results r join ev_decisions d
            on r.decision=d.id order by r.id""").fetchall()
            if view["status"] == "complete"
            else []
        )
        refs = [units[u] for row in published for u in json.loads(row[3])]
        checks = positive(fixture, oracle, refs, [row[1] for row in published], view["answer"])
        checks.update(
            challenge=final_scan(fixture, rid, published, accepted),
            status=view["status"] == oracle["status"],
            receipts=bool(bound) and bound == receipts and len(bound) == view["calls"],
            original_and_merges=delivered(fixture["files"], units, turns, tree),
            bytes=credited == [len(t.encode()) for _, t in fixture["files"]],
            depth=depth >= oracle["depth"],
            replay=bool(
                replay
                and replay["status"] == view["status"]
                and replay["calls"] == view["calls"]
                and cfg["id"] == rid
                and cfg["goal"] == fixture["task"]
                and cfg["scheduler"] == fixture["scheduler"]
                and cfg["scheduler"] in ("ordinary", "linked")
                and cfg["fraction"] == fixture["fraction"]
                and cfg["context"] == 1024
                and cfg["slots"] == 1
            ),
        )
        return dict(
            status=view["status"],
            diagnostic=(view.get("diagnostic") or {}).get("code"),
            credited=credited,
            depth=depth,
            trace=trace,
            checks=checks,
            spans=refs,
            replay=replay,
            answer=view["answer"] if view["status"] == "complete" else None,
        )


def execute(name, state, authority, ticket):
    start = time.monotonic()
    spec = manifest(name)
    budget = Registrar(
        state / "used", authority, {name: [spec[k] for k in ("fixture", "oracle", "prompts")]}
    ).admit(name, ticket)
    need(digest(canonical(spec)) == budget.identity)
    claim(state / "reserved", digest(name.encode())[:32], spec)
    limit = budget.limit
    fixture, oracle = inputs(name)
    need(
        digest(canonical(fixture)) == spec["fixture"]
        and digest(canonical(oracle)) == spec["oracle"]
    )
    out = state / name
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (out / "contract.json").write_bytes(canonical(spec))
    # This priced case uses the already installed, pinned backend only.
    need(
        (Path.home() / ".lmstudio/extensions/backends" / BUILD).is_dir()
        and (Path.home() / ".ollama/models/blobs" / ("sha256-" + WEIGHTS)).is_file()
        and not {"MYRMIA_BINDINGS", "MYRMIA_GGUF"} & os.environ.keys()
    )
    guard = Guard(state, budget, start)
    guard.check()
    guard.thread.start()
    receipts = []
    plan = {}

    class Metered(Worker):
        def __init__(self, context, slots, key):
            need((context, slots) == (limit.context, limit.slots))
            super().__init__(
                context, slots, key, permit=guard.check, pool=reader.controller.local_pool
            )
            try:
                guard.worker = self
                need(
                    self.identity
                    == digest(
                        canonical(
                            [
                                WEIGHTS,
                                LIBRARIES,
                                context,
                                slots,
                                limit.threads,
                                self.epoch,
                                Llama.template,
                            ]
                        )
                    )
                )
                plan.update(preflight(reader, rid, self))
                (out / "preflight.json").write_bytes(canonical(plan))
                guard.check()
            except BaseException:
                self.close()
                raise

        def infer(self, slot, request):
            tokens = self.prepare(request["text"], request["limit"])
            need(spec["build"] == build())
            guard.check()
            budget.charge(slot, len(tokens), request["limit"])
            answer, proof = super().infer(slot, request)
            ledger.authenticate(
                ledger.secret(reader, rid),
                request,
                proof,
                answer,
                self.identity,
                tokens,
                epoch=self.epoch,
            )
            receipts.append(digest(canonical([request, proof])))
            return answer, proof

    try:
        with Client(out / "reader", max_workers=1) as client:
            reader = client.complete_reader
            reader.native_factory = Metered
            reader._correctness_scheduler = fixture["scheduler"]
            rid = reader.stage(
                [(n, io.BytesIO(t.encode())) for n, t in fixture["files"]],
                goal=fixture["task"],
                worker="native",
                operation="evidence",
                context=limit.context,
                fraction=fixture["fraction"],
                max_calls=limit.calls,
                slots=limit.slots,
                max_seconds=limit.seconds,
                max_disk_bytes=limit.disk - (8 << 20),
            )["id"]
            reader.start(rid)
            view = reader.wait(rid)
            record = observe(reader, rid, view, fixture, oracle, receipts)
            if view["error"]:
                (out / "private-error.txt").write_text(view["error"])
        record["checks"].update(
            metered=budget.calls == len(receipts), unchanged=spec == manifest(name)
        )
        record.update(
            contract=spec,
            prefill=sum(q["prefill"] or 0 for q in record["trace"]),
            generated=sum(q["generated"] or 0 for q in record["trace"]),
            plan=plan,
            calls=budget.calls,
            reserved_tokens=budget.tokens,
            passed=all(record["checks"].values()),
        )
        guard.check()
        record.update(
            elapsed=round(time.monotonic() - start, 3),
            sampled_rss=guard.peak,
            disk_before_export=guard.disk,
            samples=guard.samples,
        )
        (out / "result.json").write_bytes(canonical(record))
        guard.check()
        require(
            record["passed"],
            "Correctness check failed. Preserve this result and diagnose before advancing.",
        )
        return record
    finally:
        guard.stop.set()
        guard.thread.join()
