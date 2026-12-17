"""Frozen correctness catalogue and ordered collection of independent attestations.

The controller owns the database, its append sequence and signing keys. This
module checks bindings, completeness, order and ceilings. A receipt is an
observer attestation, never a substitute for replaying its archived evidence.
No study data or reader code is imported here.
"""

from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
import hashlib
import hmac
import json
import os
import tempfile
from pathlib import Path
import re
import sqlite3
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
PIN = "6038c1db68e21f4e0db21f7955c570046c7a06851c16a686c6f9eb786545f945"
GIB = 1 << 30
DOCS = (
    "plans/task-graph/README.md",
    "plans/task-graph/IMPLEMENTATION.md",
    "plans/task-graph/EXPERIMENTS.md",
    "plans/task-graph/Composition.lean",
    "plans/reader-checks/t5/recovery/expectations.json",
    "plans/answer-equivalence.md",
    "plans/semantic-evidence.md",
    "plans/relation-recovery.md",
    "docs/instances.md",
    "docs/formal-replay.md",
    "plans/trustgraph-integration.md",
    "plans/evidence-integration.md",
    "plans/lean-ledger.md",
    "plans/task-graph/ISOLATION.md",
)
# Each row expands to required artifacts from an independent observer.
BASE = {
    0: {
        "authorization": "closed-paths positive-permit reuse no-effects",
        "oracle": "independent-truth positive negative",
        "scorer-controls": "synthetic-qa scheduler calibration report blocked-study",
        "negative-receipts": "resealed tamper pooled-challenge",
        "order": "pre-answer revision interpretation probes denial",
        "manifest": "historical-replay matrix mutations ledgers",
    },
    1: {
        "delivery": "bytes receipts prefill",
        "interleaved": "slots epochs handoffs prefill",
        "split-retry": "remaining failed-charge prefill",
        "prefill-mutations": "changed-token swapped-reply stale-epoch",
        "objects": "duplicates empty unicode every-cut reconstruction missing stale",
        "navigation": "depth-eight fanout addresses reverse-links paging auth",
        "long-request": "clause-spans coverage version late-exception",
        "storage": "upload long-line disk resume no-exposure",
    },
    2: {
        "exact": "needles overlap replace split-token integrity",
        "expression": "small-reference million-depth mixed-frames malformed stack",
        "restart": "checkpoints recovery cursor",
        "multi-slot": "capacity aliases leases fairness",
        "resource-stop": "blocked no-charge reservation",
        "graphs": "6144-world-queries original reversed shuffled empty nested backtrack",
        "operators": "union intersection quantifier extrema ties multiplicity order witnesses",
        "proof": "kernel premises typed-root reconstruction split goal result lucky-plan",
        "invalid-plan": "wrong-goal quantifier alias witness scope unit join output tampering",
    },
    3: {
        "routing": "arrows broad-request truncation no-implicit-search",
        "verdicts": "fields polarity format conflict coverage roles",
        "refusal": "detected isolated disclosure",
        "invalidation": "new-fact reverse-closure version miss",
        "scratch": "cross-depth subscription continuation atomicity stale reply duplicate",
        "recovery-faults": "dispatch response checkpoint barrier cancellation commit page-seal invalidation publication",
        "wait-cycles": "grounded unsupported no-responder fixed-point",
    },
    4: {
        "typed-joins": "identity scope direction type premise cross-page",
        "fallback": "miss scan rank unsupported rival",
        "cycles": "fixed-point deadlock repeated-state",
        "pagination": "one-page capacity version cursors",
        "polarity": "scope quantifier opposition compatibility",
        "translation": "edition-1 mixed-edition paraphrase counterexample wrong-proof",
        "intent": "ambiguity common-answer minimal-probe late-clause unknown",
        "capability": "raw-predictions calibrated unknown transfer revoked fallbacks",
        "adaptive": "task-split object-split both already-fit unavailable limits",
        "recovery-controls": "witness field policy semantic-equivalence restart hierarchy role relation direction span vote scope cursor parent eligibility presentation rendered-bytes resealed boundaries",
    },
    5: {
        name: "delivery consumption decision citations replay diagnosis"
        for name in (
            "weave",
            "weave_changed",
            "radio",
            "weave_missing",
            "weave_disputed",
            "dev0",
            "dev1",
            "dev7",
            "dev14",
            *(
                f"{group}-{variant}"
                for group in ("freight", "museum", "fresh-museum")
                for variant in ("base", "changed", "missing", "conflict")
            ),
        )
    },
    6: {
        "lean-valid": "induction closed-goal kernel axioms replay",
        "lean-mutants": "false-statement unauthorized-tactic placeholder stale-proof",
        "assurance-matrix": "kernel compiled anchored structural independent-export",
        "scale-restart": "reference disk-join restart cumulative late-defect",
        "math-proofs": "statement proof checker original",
        "math-counterexamples": "witness checked-neighbor mutation",
        "math-composition": "mixed product guided free",
        "transfer": "order receipt cross-cut",
    },
    7: {
        "software-tests": "unittest diagnostics lint docs no-skips",
        "wheel": "clean-install sdist offline packaged-board",
        "on-demand": "import-no-install first-action preinstalled",
        "board": "desktop mobile keyboard links live reconnect markdown downloads safety",
        "report": "sections late-correction citations unaffected stale",
        "scale": "large-tree pagination peak bounded-controls",
    },
    8: {
        "rebuild": "clean-checkout dependencies hashes replay invalid-candidate",
        "independent-review": "first-review second-review remedies no-gaps",
    },
}
OPERATORS = (
    "atom",
    "join",
    "intersection",
    "union",
    "filter",
    "quantifier",
    "fold",
    "parse",
    "proof",
    "rank",
    "comparison",
    "report",
)
SCHEDULES = ("ordinary", "linked")
VARIANTS = ("base", "changed", "missing", "conflict", "foreign", "failed3", "failed4", "failed5")
LEGACY_NATIVE = {
    "delivery": (16, 180, 1),
    "interleaved": (24, 180, 2),
    "split-retry": (48, 360, 1),
    "prefill-mutations": (24, 180, 1),
}
ASSURANCE = tuple(
    f"{fmt}-{prop}-{mode}"
    for fmt in ("answer", "report")
    for prop in ("diagnostic", "delivery", "closure")
    for mode in ("compiled", "kernel")
    if prop != "diagnostic" or fmt == "answer"
)
REFERENCE = (
    "test_study_gate",
    "test_delivery_check",
    "test_exact",
    "test_reader_recovery",
    "test_reader_verdicts",
    "test_prose_check",
    "test_formal",
    "test_browser_evidence",
    "test_task_matrix",
)


def check(ok, why="Invalid certification evidence"):
    if not ok:
        raise ValueError(why)


def reviewer_id(value):
    """Canonical comparison only. Keep the original assigned identifier in the artifact."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", value).casefold())


def data(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def sha(value):
    return type(value) is str and bool(re.fullmatch(r"[a-f0-9]{64}", value))


@dataclass(frozen=True)
class Row:
    stage: int
    name: str
    source: str
    oracle: str
    command: str
    mode: str
    slots: int
    context: int
    calls: int
    seconds: int
    disk: int
    memory: int
    evidence: tuple


def _row(
    stage,
    name,
    claims,
    *,
    source=None,
    oracle=None,
    calls=0,
    seconds=600,
    slots=1,
    context=1024,
    disk=4 * GIB,
    memory=None,
    mode="scripted",
):
    oracle = oracle or REFERENCE[stage]
    # The command exercises the independent control. Native evidence requires a
    # separate signed case ticket and the full observer output in addition.
    return Row(
        stage,
        name,
        source or f"T{stage}",
        oracle,
        f"python -B -m unittest tests.{oracle}",
        "native" if calls else mode,
        slots,
        context,
        calls,
        seconds,
        disk,
        memory or (12 if slots == 2 else 8) * GIB,
        tuple(claims.split()),
    )


def _base(stage, schedule, case, claims):
    name = f"{schedule}/{case}" if schedule else case
    price = LEGACY_NATIVE.get(case, (0, 600, 1))
    if stage == 5:
        if "museum-" in case:
            price = (400, 3600, 1)
            claims += " label-length necessity chain"
        elif case.startswith("freight-"):
            price = (256, 2700, 1)
        else:
            price = (64, 600, 1)
        if case == "radio":
            claims += " endpoints completed-challenges final-field"
    if case == "multi-slot":
        price = (0, 600, 2)
    if case == "report":
        price = (256, 2700, 1)
    oracle = {
        "graphs": "test_task_cases",
        "proof": "test_formal",
        "oracle": "test_task_cases",
        "objects": "test_task_cases",
        "manifest": "test_task_matrix",
        "order": "test_task_cases",
        "scorer-controls": "test_hotpot_v2",
        "expression": "test_exact_scale",
        "transfer": "test_instances",
        "report": "test_report_checks",
        "translation": "test_task_cases",
        "recovery-controls": "test_measured_answers",
        "invalid-plan": "test_task_projections",
        "operators": "test_task_projections",
        "adaptive": "test_task_projections",
        "negative-receipts": "test_task_observer",
        "board": "test_task_projections",
        "wheel": "test_task_projections",
        "on-demand": "test_task_projections",
    }.get(case)
    return _row(
        stage,
        name,
        claims,
        oracle=oracle,
        calls=price[0],
        seconds=price[1],
        slots=price[2],
        memory=8 * GIB if case == "interleaved" else None,
    )


def _extras(stage, schedule):
    if stage == 3:
        yield _row(
            stage, f"{schedule}/recovery-faults/two", BASE[stage]["recovery-faults"], slots=2
        )
        for domain in ("freight", "archive"):
            for case in VARIANTS:
                for order in ("original", "permuted"):
                    for slots in (1, 2):
                        yield _row(
                            stage,
                            f"{schedule}/recursive/{domain}/{case}/{order}/{slots}",
                            "text paths consumption all-handoffs mutations delivery restart oracle",
                            source="E3",
                            oracle="test_task_cases",
                            slots=slots,
                        )
    if stage == 4:
        yield _row(
            stage,
            f"{schedule}/recovery-controls/two",
            BASE[stage]["recovery-controls"],
            oracle="test_measured_answers",
            slots=2,
        )
        for operator in OPERATORS:
            for ctx in (512, 1024, 4096):
                yield _row(
                    stage,
                    f"{schedule}/probe/{operator}/{ctx}",
                    "correct wrong abstain echo overconfident repeated-wrong pre-answer",
                    source="E4",
                    oracle="test_task_cases",
                    context=ctx,
                )
        fixture = json.loads((ROOT / DOCS[4]).read_bytes())
        for case in fixture:
            yield _row(
                stage,
                f"{schedule}/recovery/{case['name']}",
                "proposal support scope approved-output withholding display download",
                source="E5",
                oracle="test_answer_repair",
            )
    if stage == 5:
        for case in (*VARIANTS[:4], "change-two"):
            yield _row(
                stage,
                f"{schedule}/recursive/{case}",
                "verified-path probes necessity size coverage native-consumption diagnosis handoff repair",
                source="E3",
                oracle="test_task_cases",
                calls=256,
                seconds=2700,
                slots=2 if case == "change-two" else 1,
            )
        for fault in ("drop", "wrong"):
            for fallback, outcome in (
                ("complete", "new-lineage"),
                ("incomplete", "exact-unmet-obligation"),
            ):
                yield _row(
                    stage,
                    f"{schedule}/recursive/{fault}/{fallback}",
                    f"base-receipt {fault} fallback-availability {outcome} blocked-stale",
                    source="E3",
                    oracle="test_task_observer",
                    mode="replay",
                )
    if stage == 6:
        for variant in ("base", "changed"):
            yield _row(
                stage,
                f"transfer/{variant}",
                "all-31-nodes proposals order checked-output coverage",
                source="E6",
                oracle="test_instances",
                calls=35,
            )
        for assurance in ASSURANCE:
            report = assurance.startswith("report-")
            yield _row(
                stage,
                "formal/" + assurance,
                f"{assurance} receipt anchor atomic-transition replay retrieval restart stale",
                source="E6",
                calls=256 if report else 64,
                seconds=2700 if report else 600,
            )
        # Generate once per size. All anchored replay/mutation rows independently
        # consume the authenticated originals and engine trace from that generation.
        for size in (100, 3200):
            yield _row(
                stage,
                f"scale/generate/{size}",
                "originals prefill coverage meter anchor output dependencies",
                source="E6",
                oracle="test_formal_replay",
                context=8192,
                calls=512 if size == 100 else 16384,
                seconds=3600 if size == 100 else 86400,
                disk=16 * GIB,
            )
        for goal in (
            "transitive",
            "tri",
            "odds",
            "linear",
            "false",
            "mixed-free",
            "mixed-guided",
            "product-free",
            "product-guided",
            "changed-false",
            "1200",
            "1201",
            "fresh-large",
        ):
            large = goal in ("1200", "1201", "fresh-large")
            yield _row(
                stage,
                "math/" + goal,
                "goal kernel outcome witness replay",
                source="T6",
                calls=342 if large else 16,
                seconds=2700 if large else 300,
            )
        for mode in ("structural", "anchored"):
            for size in (100, 3200):
                for page in (37, 251):
                    for fault in ("good", "late-defect"):
                        for run in ("fresh", "resume"):
                            small = mode == "structural"
                            yield _row(
                                stage,
                                f"scale/{mode}/{size}/{page}/{fault}/{run}",
                                "reference acceptance expected-reason commitment peak cumulative"
                                + ("" if small else " " + " ".join(ASSURANCE)),
                                source="E6",
                                oracle="test_formal_replay",
                                mode="replay",
                                seconds=180 if small else 1800,
                                disk=512 << 20 if small else 8 * GIB,
                                memory=384 << 20 if small else 4 * GIB,
                            )
    if stage == 7:
        for view in ("1440x900", "390x844"):
            yield _row(
                stage,
                f"{schedule}/chrome/{view}",
                "root live keyboard safe-render links download reconnect faults scale screenshot",
                source="E7",
                mode="browser",
                memory=4 * GIB,
            )


def rows():
    result = []
    for stage, cases in BASE.items():
        for schedule in SCHEDULES if stage in (3, 4, 5, 7) else ("",):
            result.extend(_base(stage, schedule, k, v) for k, v in cases.items())
            result.extend(_extras(stage, schedule))
    check(len(result) == len({r.name for r in result}))
    return tuple(result)


def allowances(selected):
    """Conservative sequential envelope. No sharing across attempts or phases."""

    def totals(group):
        return dict(
            calls=sum(r.calls for r in group),
            tokens=sum(r.calls * r.context for r in group),
            seconds=sum(r.seconds for r in group),
            disk=min(64 * GIB, sum(r.disk for r in group)),
            peak=max((r.memory for r in group), default=0),
            threads=4,
            reserve=8 * GIB,
            usd=0,
        )

    return {
        "whole": totals(selected),
        "stages": {str(i): totals([r for r in selected if r.stage == i]) for i in range(9)},
    }


def commitment():
    return digest(
        data(
            [
                1,
                [asdict(r) for r in rows()],
                allowances(rows()),
                {name: digest((ROOT / name).read_bytes()) for name in DOCS},
            ]
        )
    )


def signed(key, body):
    check(type(key) is bytes and len(key) >= 32)
    raw = data(body)
    return dict(body=json.loads(raw), tag=hmac.digest(key, raw, "sha256").hex())


def _verify(key, envelope):
    check(type(envelope) is dict and set(envelope) == {"body", "tag"} and sha(envelope["tag"]))
    copy = signed(key, envelope["body"])
    check(hmac.compare_digest(copy["tag"], envelope["tag"]))
    return copy["body"]


def _manifest(selected, build, environment, bindings, synthetic):
    check(type(synthetic) is bool and sha(build) and sha(environment))
    check(commitment() == PIN, "Changed test obligations")
    if not synthetic:
        check(selected == rows(), "Partial certification")
    check(
        selected and set(bindings) == {r.name for r in selected} and len(selected) == len(bindings)
    )
    specs = []
    for row in selected:
        b = bindings[row.name]
        fields = "fixture oracle expected prompts model tokenizer backend".split()
        check(set(b) == set(fields + ["seed", "reviewers"]) and all(sha(b[k]) for k in fields))
        check(type(b["seed"]) is int and b["seed"] == 0)
        people = b["reviewers"]
        check(type(people) is list and all(type(p) is str and p == p.strip() and p for p in people))
        check(len(set(map(reviewer_id, people))) == len(people) >= 2)
        specs.append(dict(row=asdict(row), bindings=b))
    return dict(
        version=1,
        build=build,
        environment=environment,
        matrix=PIN,
        synthetic=synthetic,
        rows=specs,
        ceilings=allowances(selected),
    )


def freeze(selected, build, environment, bindings, key, *, synthetic=False):
    return signed(key, _manifest(tuple(selected), build, environment, bindings, synthetic))


def _usage(row, cost):
    check(
        type(cost) is dict
        and set(cost)
        == set("calls input_tokens output_tokens elapsed_ms disk memory free unknown usd".split())
    )
    check(all(type(n) is int and n >= 0 for n in cost.values()))
    check(cost["unknown"] == cost["usd"] == 0 and cost["free"] >= 8 * GIB)
    check(0 < cost["elapsed_ms"] <= row.seconds * 1000 and 0 < cost["memory"] <= row.memory)
    check(cost["disk"] <= row.disk and cost["calls"] <= row.calls)
    total = cost["input_tokens"] + cost["output_tokens"]
    if row.calls:
        check(0 < cost["calls"] <= cost["input_tokens"] and total <= cost["calls"] * row.context)
    else:
        check(total == 0)


class Journal:
    """Durable, single-assignment correctness sequence. No inference or approval API.

    The controller must keep the file and keys outside worker reach. Resuming
    starts from the pending run; a failed build can never advance. Retain the
    returned head externally to detect replacement of the entire database.
    """

    def __init__(self, path, manifest, author, observer, *, synthetic=False, expected_head=None):
        check(author != observer and type(observer) is bytes and len(observer) >= 32)
        body = _verify(author, manifest)
        check(
            type(body) is dict
            and set(body) == set("version build environment matrix synthetic rows ceilings".split())
        )
        check(body["synthetic"] is synthetic and type(body["rows"]) is list)
        catalogue = {row.name: row for row in rows()}
        selected = []
        bindings = {}
        for item in body["rows"]:
            check(
                type(item) is dict
                and set(item) == {"row", "bindings"}
                and type(item["row"]) is dict
            )
            name = item["row"].get("name")
            check(type(name) is str and name in catalogue)
            selected.append(catalogue[name])
            bindings[name] = item["bindings"]
        check(
            data(body)
            == data(
                _manifest(tuple(selected), body["build"], body["environment"], bindings, synthetic)
            )
        )
        self._rows = tuple(selected)
        self._bindings = data(bindings)
        self.build = body["build"]
        self.environment = body["environment"]
        self._observer = observer
        self._anchor = digest(data(body))
        self._specs = {
            r.name: digest(data([self._anchor, s])) for r, s in zip(selected, body["rows"])
        }
        self._synthetic = synthetic
        self._path = Path(path)
        self._marker = self._path.with_name(self._path.name + ".head")
        self._pending = self._path.with_name(self._path.name + ".checking")
        check(not self._pending.exists(), "Unfinished verification")
        self._head = expected_head if expected_head is not None else self._anchor
        if expected_head is None:
            check(
                not self._marker.exists() and not self._path.exists(),
                "Resume requires trusted head",
            )
            with self._path.open("xb"):
                pass
            self._store_head(self._head)
        else:
            check(sha(expected_head) and self._path.is_file() and self._marker.is_file())
        with self._transaction() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, entry BLOB NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS anchor(id INTEGER PRIMARY KEY CHECK(id=1), seal TEXT NOT NULL, head TEXT NOT NULL)"
            )
            db.execute("INSERT OR IGNORE INTO anchor VALUES (1,?,?)", (self._anchor, self._anchor))
            self._scan(db)

    @property
    def head(self):
        return self._head

    def _store_head(self, head):
        # Advance before database commit. A crash between the two stops the
        # sequence for audit rather than making an uncertain attempt reusable.
        with tempfile.NamedTemporaryFile(dir=self._path.parent, delete=False) as f:
            f.write(head.encode())
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name, self._marker)
        self._sync_directory()

    def _guard(self):
        # Move the durable head out of the ready state before interpreting an
        # authenticated terminal report or calling a verifier. Failure to finish
        # (including ENOSPC or a killed audit) leaves no reusable ready state.
        check(not self._pending.exists())
        os.rename(self._marker, self._pending)
        self._sync_directory()

    def _sync_directory(self):
        fd = os.open(self._path.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self._path, timeout=30)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def spec(self, name):
        return self._specs[name]

    def _result(self, row, run, record):
        obj = _verify(self._observer, record)
        check(
            type(obj) is dict
            and set(obj) == set("case run spec evidence usage transcript status".split())
        )
        check(obj["status"] == "pass" and obj["spec"] == self.spec(row.name))
        check(obj["case"] == row.name and obj["run"] == run and sha(obj["transcript"]))
        proofs = obj["evidence"]
        check(type(proofs) is dict and set(proofs) == set(row.evidence))
        check(all(sha(x) for x in proofs.values()) and len(set(proofs.values())) == len(proofs))
        _usage(row, obj["usage"])
        return obj

    def _scan(self, db, *, proposed=None, guarded=False):
        run = None
        failed = False
        head = self._anchor
        runs = set()
        traces = set()
        results = []
        length = 0
        for seq, raw in db.execute("SELECT seq,entry FROM events ORDER BY seq"):
            check(seq == length + 1 and not failed)
            envelope = json.loads(raw)
            check(data(envelope) == raw)
            body = _verify(self._observer, envelope)
            check(set(body) == {"prior", "event", "payload"} and body["prior"] == head)
            head = digest(raw)
            length += 1
            value = body["payload"]
            if len(results) == len(self._rows):
                check(
                    body["event"] == "audit-failed"
                    and type(value) is dict
                    and value.get("case") in self._specs
                    and sha(value.get("error"))
                )
                failed = True
                continue
            row = self._rows[len(results)]
            if run is None:
                check(body["event"] == "start" and type(value) is dict)
                run = value.get("run")
                check(sha(run) and run not in runs and value == dict(run=run, case=row.name))
                runs.add(run)
            elif body["event"] == "rejected":
                rejected = _verify(self._observer, value)
                check(
                    rejected["case"] == row.name
                    and rejected["run"] == run
                    and rejected["spec"] == self.spec(row.name)
                )
                failed = True
            elif body["event"] == "failure":
                check(type(value) is str and value.strip())
                failed = True
            else:
                check(body["event"] == "finish")
                result = self._result(row, run, value)
                check(result["transcript"] not in traces)
                traces.add(result["transcript"])
                results.append(result)
                run = None
        check(
            db.execute("SELECT seal,head FROM anchor WHERE id=1").fetchone() == (self._anchor, head)
        )
        check(sum(r["usage"]["disk"] for r in results) <= 64 * GIB, "Cumulative disk limit")
        if proposed is None:
            path = self._pending if guarded else self._marker
            check(
                self._pending.exists() == guarded
                and head == self._head
                and path.is_file()
                and path.read_bytes() == head.encode(),
                "Stale or rolled back journal",
            )
        else:
            check(head == proposed)
        return length, head, results, run, failed

    def _append(self, event, payload):
        with self._transaction() as db:
            length, head, results, run, failed = self._scan(db, guarded=event == "audit-failed")
            check(not failed)
            if event == "audit-failed":
                check(len(results) == len(self._rows) and run is None)
            else:
                check(len(results) < len(self._rows) and (run is None) == (event == "start"))
            if event == "finish":
                # Invalid signatures and unrelated runs cannot poison this attempt.
                candidate = _verify(self._observer, payload)
                row = self._rows[len(results)]
                check(
                    type(candidate) is dict
                    and candidate.get("case") == row.name
                    and candidate.get("run") == run
                    and candidate.get("spec") == self.spec(row.name)
                )
                self._guard()
                payload = signed(self._observer, candidate)
                try:
                    result = self._result(row, run, payload)
                    check(result["transcript"] not in {r["transcript"] for r in results})
                    check(
                        sum(r["usage"]["disk"] for r in results) + result["usage"]["disk"]
                        <= 64 * GIB
                    )
                except ValueError:
                    event = "rejected"
            if event == "failure":
                check(type(payload) is str and payload.strip())
                self._guard()
            raw = data(signed(self._observer, dict(prior=head, event=event, payload=payload)))
            updated = digest(raw)
            db.execute("INSERT INTO events VALUES (?,?)", (length + 1, raw))
            db.execute("UPDATE anchor SET head=? WHERE id=1", (updated,))
            self._scan(db, proposed=updated)
            self._store_head(updated)
        if event != "start":
            self._pending.unlink()
            self._sync_directory()
        self._head = updated
        check(event != "rejected", "Signed attempt failed permanently")
        return updated

    def start(self, name, run):
        return self._append("start", dict(case=name, run=run))

    def finish(self, record):
        return self._append("finish", record)

    def fail(self, reason):
        return self._append("failure", reason)

    def summary(self):
        with self._transaction() as db:
            _, head, records, run, failed = self._scan(db)
        check(not failed and run is None and len(records) == len(self._rows))
        return dict(
            eligible=False,
            synthetic=self._synthetic,
            head=head,
            manifest=self._anchor,
            cases=len(records),
            calls=sum(r["usage"]["calls"] for r in records),
            elapsed_ms=sum(r["usage"]["elapsed_ms"] for r in records),
            disk=sum(r["usage"]["disk"] for r in records),
            peak=max(r["usage"]["memory"] for r in records),
            tokens=sum(r["usage"]["input_tokens"] + r["usage"]["output_tokens"] for r in records),
        )

    def replay(self, read, verify):
        """Read archived bytes through the trusted controller and reapply its independent oracle.

        The oracle must check authenticated raw observations, including meter counters,
        against the binding and the exact approved presentation. Hash equality alone
        cannot certify a semantic claim.
        """
        with self._transaction() as db:
            _, head, records, run, failed = self._scan(db)
            check(not failed and run is None and len(records) == len(self._rows))
            self._guard()
        bindings = json.loads(self._bindings)
        results = {}

        def fetch(key):
            raw = read(key)
            check(type(raw) is bytes and digest(raw) == key, "Missing or changed archived evidence")
            return raw

        for row, record in zip(self._rows, records):
            try:
                trace = fetch(record["transcript"])
                proofs = {k: fetch(v) for k, v in record["evidence"].items()}
                binding = bindings[row.name]
                expected = digest(data([head, record]))
                check(
                    verify(
                        row,
                        {**binding, "run": record["run"], "usage": dict(record["usage"])},
                        trace,
                        proofs,
                    )
                    is True,
                    f"Independent replay failed for {row.name}",
                )
                results[row.name] = expected
            except BaseException as exc:
                # Never persist private exception contents in the journal.
                self._append(
                    "audit-failed",
                    dict(
                        case=row.name,
                        error=digest(type(exc).__name__.encode("utf-8", "backslashreplace")),
                    ),
                )
                raise
        with self._transaction() as db:
            check(self._scan(db, guarded=True)[1] == head, "Journal changed during review")
            os.rename(self._pending, self._marker)
            self._sync_directory()
        return results

    @contextmanager
    def admission(self):
        """Serialize the final nonce claim with terminal failures on any handle."""
        check(not self._synthetic)
        with self._transaction() as db:
            _, _, records, run, failed = self._scan(db)
            check(not failed and run is None and len(records) == len(self._rows))
            yield

    def release(self, read, verify):
        """Return unsigned review inputs. A reviewer and a separate permit are still required."""
        check(not self._synthetic)
        records = self.replay(read, verify)
        specs = json.loads(self._bindings)
        for row in self._rows:
            specs[row.name]["limits"] = dict(
                calls=row.calls,
                tokens=row.calls * row.context,
                seconds=row.seconds,
                disk=row.disk,
                memory=row.memory,
            )
        return specs, records


if __name__ == "__main__":
    check(commitment() == PIN, "Matrix changed")
    print(
        json.dumps(
            {
                "commitment": PIN,
                "ceilings": allowances(rows()),
                "checks": [asdict(r) for r in rows()],
            },
            indent=2,
        )
    )
