"""Single-slot benchmark transport. The only worker used by all arms is the native worker."""

from benchmarks import study_gate
import io
import json
import math
import os
import tempfile
import resource
import secrets
import sqlite3
import sys
import time
from contextlib import closing, contextmanager

from myrmia import ledger, scratch
from myrmia.instances import Execution
from myrmia.delivery import Llama, canonical, digest
from myrmia.evidence import Challenged, Evidence, PROBE, parse, selected, validate_reply
from myrmia.native_worker import Worker

from . import complete_hotpot as pilot, hotpot
from .hotpot_v2_backend import verify_backend
from .hotpot_v2_scoring import ABLATIONS, require

DIRECT = ("prefix", "full")
LEGACY = ("reader", "matched")
WHITESPACE = "Space  .\r\nÅ 🙂\t"
MATCHED = pilot.INSTRUCTION.replace(" Example: Paris | A0,D2.", "")
EVIDENCE = (
    "Use the supplied evidence to answer the question. Return only a short exact answer "
    "or yes or no. No explanation."
)


def goal(mode, question):
    instruction = (
        pilot.INSTRUCTION if mode == "reader" else MATCHED if mode == "matched" else EVIDENCE
    )
    return f"{instruction}\nQuestion: {question}"


@contextmanager
def connect(path):
    study_gate.legacy_entry("hotpot_v2_runner.connect")
    with closing(sqlite3.connect(path, timeout=60)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA synchronous=FULL")
        with db:
            yield db


def initialize(path, manifest):
    study_gate.legacy_entry("hotpot_v2_runner.initialize")
    with connect(path) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS study(hash TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS arms(
            qid TEXT, mode TEXT, budget INTEGER, context INTEGER, start REAL,
            rid TEXT UNIQUE, authorization TEXT, prediction TEXT, PRIMARY KEY(qid,mode));
        CREATE TABLE IF NOT EXISTS calls(
            rid TEXT, seq INTEGER, backend TEXT, epoch TEXT, request TEXT, tokens TEXT,
            output TEXT, proof TEXT, PRIMARY KEY(rid,seq));
        CREATE TABLE IF NOT EXISTS scores(qid TEXT, mode TEXT, score TEXT, PRIMARY KEY(qid,mode));
        """)
        frozen = digest(canonical(manifest))
        db.execute("INSERT OR IGNORE INTO study VALUES(?)", (frozen,))
        require(db.execute("SELECT count(*) FROM study").fetchone()[0] == 1, "Study changed")


class Transport:
    """Out-of-band native receipts for the original llama-server control interface."""

    before, after, template = Llama.before, Llama.after, Llama.template

    def __init__(self, cfg, worker, path, key):
        self.cfg, self.worker, self.path, self.key = cfg, worker, path, key
        self.rid = cfg["id"]
        self.seq = 0
        self.backend = cfg["identity"] = worker.identity
        self.epoch = worker.epoch

    def check(self):
        require(
            (self.backend, self.epoch) == (self.worker.identity, self.worker.epoch),
            "Backend changed",
        )

    def count(self, text):
        return len(self.worker.encode(text))

    def prepare(self, text, limit):
        return dict(
            prompt=self.worker.prepare(text, limit),
            n_predict=limit,
            cache_prompt=False,
            temperature=0,
            return_tokens=True,
            stream=False,
        )

    def send(self, text, request, role, grammar=None):
        study_gate.legacy_entry("hotpot_v2_runner.send")
        self.check()
        self.seq += 1
        native = dict(
            run=self.rid,
            seq=self.seq,
            role=role,
            slot=0,
            nonce=secrets.token_hex(24),
            text=text,
            limit=request["n_predict"],
            grammar=grammar,
        )
        tokens = request["prompt"]
        with connect(self.path) as db:
            permitted = db.execute(
                "SELECT budget FROM arms WHERE rid=? AND prediction IS NULL", (self.rid,)
            ).fetchone()
            require(permitted and self.seq <= permitted[0], "Dispatch outside authorization")
            db.execute(
                "INSERT INTO calls VALUES(?,?,?,?,?,?,NULL,NULL)",
                (
                    self.rid,
                    self.seq,
                    self.backend,
                    self.epoch,
                    canonical(native).decode(),
                    canonical(tokens).decode(),
                ),
            )
        output, proof = self.worker.infer(0, native)
        self.check()
        ledger.authenticate(self.key, native, proof, output, self.backend, tokens)
        require(proof["epoch"] == self.epoch, "Worker replaced")
        with connect(self.path) as db:
            db.execute(
                "UPDATE calls SET output=?,proof=? WHERE rid=? AND seq=?",
                (output, canonical(proof).decode(), self.rid, self.seq),
            )
        return output, proof

    def probe(self):
        text = "Return OK\n" + WHITESPACE
        output, _ = self.send(text, self.prepare(text, 8), "probe", PROBE)
        require(output == "OK", "Whitespace preflight failed")

    def infer(self, prompt, request):
        output, proof = self.send(prompt, request, "control")
        return output, dict(
            template=self.template,
            model=pilot.MODEL,
            backend=self.backend,
            prompt=digest(prompt.encode()),
            request=digest(canonical(request)),
            echo=digest((self.before + prompt + self.after).encode()),
            prefill=proof["prefill"],
            generated=proof["generated"],
            native=proof["request"],
        )


def direct_result(calls, mode, question, docs):
    study_gate.legacy_entry("hotpot_v2_runner.direct_result")
    result = dict(
        status="failed",
        error="Interrupted or unverified direct call",
        response="",
        ends=[0] * len(docs),
        retrieval={},
    )
    if len(calls) != 2 or not calls[-1]["proof"]:
        return result
    lines = [line for _, group in docs for line in group]
    req = json.loads(calls[-1]["request"])
    require(req["role"] == "control" and req["limit"] == 128, "Unexpected direct request")
    n = next(
        (
            i
            for i in range(len(lines) + 1)
            if pilot.prompt(question, "".join(lines[:i])) == req["text"]
        ),
        None,
    )
    require(n is not None and (mode == "prefix" or n == len(lines)), "Direct input mismatch")
    ends = []
    labels = []
    for file, (_, group) in enumerate(docs):
        used = group[:n]
        n -= len(used)
        ends.append(len("".join(used).encode()))
        labels.extend(chr(file + 65) + str(i) for i in range(len(used) - 1))
    return dict(
        status="complete", response=calls[-1]["output"], ends=ends, retrieval={"input": labels}
    )


def control_calls(folder, rid, context):
    study_gate.legacy_entry("hotpot_v2_runner.control_calls")
    with connect(folder / "trial.db") as db:
        calls = db.execute("SELECT * FROM calls WHERE rid=? ORDER BY seq", (rid,)).fetchall()
    if calls:
        key = (folder / "keys" / rid).read_bytes()
        for seq, c in enumerate(calls, 1):
            req = json.loads(c["request"])
            require(
                c["seq"] == seq == req["seq"]
                and rid == req["run"]
                and req["slot"] == 0
                and req["role"] == ("probe" if seq == 1 else "control")
                and req["grammar"] == (PROBE if seq == 1 else None)
                and (seq != 1 or (req["text"] == "Return OK\n" + WHITESPACE and req["limit"] == 8))
                and (c["backend"], c["epoch"]) == (calls[0]["backend"], calls[0]["epoch"]),
                "Mixed control receipts",
            )
            if c["proof"]:
                proof = json.loads(c["proof"])
                ledger.authenticate(
                    key, req, proof, c["output"], c["backend"], json.loads(c["tokens"])
                )
                require(
                    proof["epoch"] == c["epoch"] and proof["prefill"] + req["limit"] + 8 <= context,
                    "Control context or epoch mismatch",
                )
            else:
                require(seq == len(calls) and c["output"] is None, "Missing control receipt")
        if len(calls) > 1:
            require(calls[0]["output"] == "OK" and calls[0]["proof"], "Missing probe")
    return calls


def span(db, uid):
    study_gate.legacy_entry("hotpot_v2_runner.span")
    return dict(db.execute("SELECT file,start,end FROM ev_units WHERE id=?", (uid,)).fetchone())


def audit_partial(reader, db, cfg, run, calls):
    """Verify the dispatch chain without closing or resuming a paused study arm."""
    study_gate.legacy_entry("hotpot_v2_runner.audit_partial")
    key = ledger.secret(reader, cfg["id"])
    ledger.inputs(db, cfg, key)
    require(len(calls) == run["calls"] <= cfg["max_calls"], "Changed partial call count")
    if not calls:
        return
    # A study never resumes a worker. Pausing fences the generation, so use
    # the original authorization, preserving the final uncertain dispatch.
    [auth] = db.execute("SELECT * FROM ev_authorizations")
    require(
        auth["mac"] == ledger.tag(key, list(auth)[:-1])
        and auth["calls"] == cfg["max_calls"]
        and run["generation"] in (auth["generation"], auth["generation"] + 1),
        "Changed study authorization",
    )
    meta = db.execute("SELECT * FROM ev_meta").fetchone()
    head = meta["input"]
    epoch = None
    for i, row in enumerate(calls, 1):
        req = json.loads(row["request"])
        require(
            row["id"] == i
            and req["run"] == cfg["id"]
            and req["generation"] == row["generation"] == auth["generation"]
            and req["seq"] == row["seq"] == (-auth["generation"] if i == 1 else i - 1)
            and req["role"] == row["role"]
            and (req["role"] == "probe") == (i == 1)
            and req["node"] == row["node"]
            and req["slot"] == 0
            and ledger.tag(key, ["dispatch", i, req]) == row["dispatch"],
            "Unbound partial dispatch",
        )
        if row["state"] == "sent":
            require(
                i == len(calls)
                and row["proof"] is None
                and row["output"] is None
                and row["mac"] is None,
                "Invalid uncertain charge",
            )
            break
        head = ledger.tag(key, [head, *list(row)[:-1]])
        rejected = row["state"] == "invalid"
        require(
            row["mac"] == head
            and (
                row["state"] == "accepted"
                or (
                    rejected
                    and cfg.get("revision", 0) >= 7
                    and i == len(calls)
                    and run["status"] not in ("complete", "unresolved")
                )
            ),
            "Changed partial receipt",
        )
        proof = json.loads(row["proof"])
        ledger.authenticate(key, req, proof, row["output"], meta["identity"])
        require(proof["prefill"] + req["limit"] + 8 <= cfg["context"], "Incorrect context")
        require(epoch in (None, proof["epoch"]), "Changed partial epoch")
        epoch = proof["epoch"]
        # A signed invalid answer ends this single-slot arm. Count the actual
        # usage but never promote the reply or retry the failed dispatch.
        try:
            validate_reply(req, row["output"], db)
        except ValueError:
            require(rejected, "Invalid accepted reply")
        else:
            require(not rejected, "Valid reply was discarded")
        if i == 1:
            require(
                req["text"][req["begin"] : req["end"]] == WHITESPACE
                and req["grammar"] == PROBE
                and req["limit"] == 8
                and (rejected or row["output"] == "OK"),
                "Invalid evidence probe",
            )
    require(head == meta["head"], "Changed partial ledger")


def hierarchy_result(reader, rid, mode, question, docs, calls, budget):
    study_gate.legacy_entry("hotpot_v2_runner.hierarchy_result")
    evidence = mode not in LEGACY
    with reader.connection(rid) as db:
        run = db.execute("SELECT * FROM run").fetchone()
        cfg = json.loads(run["config"])
        require(
            cfg["goal"] == goal(mode, question)
            and cfg["context"] == 1024
            and cfg["id"] == rid
            and cfg["max_calls"] == budget - int(not evidence)
            and cfg["slots"] == 1
            and cfg["fraction"] == 0.6
            and not cfg["pin"]
            and cfg["model"] == pilot.MODEL
            and cfg["operation"] == ("evidence" if evidence else "text")
            and (not evidence or cfg["format"] == "answer")
            and cfg["directions"] == ({} if evidence else pilot.DIRECTIONS),
            "Task mismatch",
        )
        files = list(db.execute("SELECT * FROM files ORDER BY id"))
        for f, (name, lines) in zip(files, docs, strict=True):
            require(
                f["name"] == name and f["hash"] == digest("".join(lines).encode()), "Changed file"
            )
        status = run["status"]
        info = dict(
            status=status,
            error=run["error"],
            response="",
            ends=[f["credited"] for f in files],
            scratchpad=0,
            retrieval={},
        )
        if mode in ABLATIONS:
            table = db.execute("SELECT 1 FROM sqlite_master WHERE name='development'").fetchone()
            trial = table and db.execute("SELECT * FROM development").fetchone()
            if trial:
                key = ledger.secret(reader, rid)
                require(
                    trial["seal"]
                    == ledger.tag(key, [mode, trial["status"], ledger.state_hash(db)]),
                    "Changed development outcome",
                )
                status = info["status"] = trial["status"]
        elif evidence and status in ("complete", "unresolved"):
            ledger.verify(reader, db, rid)
        if evidence:
            info["inquiries"] = db.execute("SELECT count(*) FROM waits WHERE turn>=0").fetchone()[0]
            requests = [
                r[0]
                for r in db.execute(
                    """SELECT output FROM ev_turns WHERE state='accepted'
                AND role IN ('read','merge','write','plan','respond')"""
                )
                if scratch.REQUEST.fullmatch(r[0])
            ]
            info["scratchpad"] = len(requests)
            info["shared_requests"] = len(requests) - len(set(requests))
            info["served_requests"] = db.execute(
                """SELECT count(*) FROM pad p JOIN ev_turns t
                   ON t.seq=CAST(substr(p.key,66) AS INTEGER) AND t.state='accepted'
                   WHERE p.reply IS NOT NULL AND t.output=p.question"""
            ).fetchone()[0]
            calls = list(db.execute("SELECT * FROM ev_turns ORDER BY id"))
            if mode in ABLATIONS or status not in ("complete", "unresolved"):
                audit_partial(reader, db, cfg, run, calls)
            for call in calls:
                if call["state"] != "accepted":
                    continue
                req = json.loads(call["request"])
                role = req["role"]
                ids = req["sources"]
                if role == "search":
                    ids = [ids[i - 1] for i in selected(call["output"], len(ids))]
                elif role == "read":
                    ids = [ids[i - 1] for i in parse(call["output"], len(ids))[1]]
                elif role not in ("answer", "support", "derive"):
                    continue
                info["retrieval"].setdefault(role, []).extend(span(db, i) for i in ids)
            if status == "complete":
                [result] = db.execute("""SELECT body,sources FROM ev_results
                    JOIN ev_decisions ON decision=ev_decisions.id""")
                info.update(
                    response=result["body"],
                    spans=[span(db, i) for i in json.loads(result["sources"])],
                )
        else:
            info["scratchpad"] = db.execute(
                "SELECT count(*) FROM attempts WHERE status='question'"
            ).fetchone()[0]
            info["shared_requests"] = (
                info["scratchpad"] - db.execute("SELECT count(*) FROM pad").fetchone()[0]
            )
            info["served_requests"] = db.execute(
                "SELECT count(*) FROM waits JOIN pad ON message=pad.id WHERE reply IS NOT NULL"
            ).fetchone()[0]
            # A waiting leaf can precede a completed leaf. The credited byte
            # count alone does not identify which ranges were delivered.
            info["ranges"] = [[] for _ in files]
            for fid, a, b in db.execute("""SELECT file,start,end FROM nodes WHERE
                        role='read' AND status='done' ORDER BY file,start"""):
                parts = info["ranges"][fid]
                if parts and a == parts[-1][1]:
                    parts[-1][1] = b
                else:
                    parts.append([a, b])
            # Re-render each prompt, including the original scratchpad state.
            original = reader.engine
            reader.engine = lambda cfg: None
            try:
                replay = Execution(reader, db, cfg, run["generation"])
            finally:
                reader.engine = original
            for node in db.execute("SELECT * FROM nodes WHERE status='done' ORDER BY id"):
                proof = json.loads(node["receipt"])
                ref = calls[proof["attempt"]]
                prompt, _ = replay.render(node)
                require(
                    json.loads(ref["request"])["text"] == prompt
                    and replay.audit_slices(node, prompt) == proof["slices"]
                    and json.loads(ref["proof"])["request"] == proof["native"]
                    and ref["output"] == node["summary"],
                    "Unbound legacy output",
                )
                if node["role"] != "write":
                    info["retrieval"].setdefault(str(node["level"]), []).extend(
                        hotpot.refs(node["summary"])
                    )
            if status == "complete":
                info["response"] = run["answer"]
                roots = list(db.execute("SELECT id,role,summary FROM nodes WHERE parent IS NULL"))
                require(
                    len(roots) == 1
                    and tuple(roots[0]) == (run["root"], "write", run["answer"])
                    and not db.execute("""WITH RECURSIVE tree(id) AS (
                        SELECT id FROM nodes WHERE parent IS NULL
                        UNION SELECT n.id FROM nodes n JOIN tree ON n.parent=tree.id)
                        SELECT 1 FROM nodes WHERE status!='done' OR id NOT IN tree
                        OR (role='write' AND parent IS NOT NULL) LIMIT 1""").fetchone()
                    and all(f["credited"] == f["size"] and f["complete"] for f in files),
                    "Changed writer or disconnected legacy tree",
                )
        charged = max(len(calls), run["calls"] + int(not evidence and bool(calls)))
        return info, calls, charged


def arm_paths(folder, qid, mode):
    base = folder / "keys" / digest(canonical([qid, mode]))
    return base.with_suffix(".start"), base.with_suffix(".finish")


def write_once(path, data):
    """Install a complete independent receipt before exposing a journal transition."""
    study_gate.legacy_entry("hotpot_v2_runner.write_once")
    with tempfile.NamedTemporaryFile(dir=path.parent) as f:
        f.write(canonical(data))
        f.flush()
        os.fsync(f.fileno())
        os.link(f.name, path)


def reservation(folder, fields):
    study_gate.legacy_entry("hotpot_v2_runner.reservation")
    rid = fields[5]
    require(len(rid) == 32 and all(c in "0123456789abcdef" for c in rid), "Invalid reservation ID")
    key = (folder / "keys" / (rid + ".metrics")).read_bytes()
    require(len(key) == 32, "Missing reservation key")
    return dict(fields=list(fields), mac=ledger.tag(key, ["reserve", list(fields)]))


def check_reservation(folder, entry):
    study_gate.legacy_entry("hotpot_v2_runner.check_reservation")
    fields = list(entry)[:-1]
    start, finish = arm_paths(folder, fields[0], fields[1])
    require(start.read_bytes() == canonical(reservation(folder, fields)), "Changed arm reservation")
    return finish


def measurement(folder, record):
    """Seal controller observations, including whether a crash interrupted the run."""
    study_gate.legacy_entry("hotpot_v2_runner.measurement")
    rid = record["id"]
    seconds, rss = record["seconds"], record["peak_rss_bytes"]
    require(
        len(rid) == 32
        and all(c in "0123456789abcdef" for c in rid)
        and type(seconds) in (float, int)
        and math.isfinite(seconds)
        and seconds >= 0
        and type(rss) is int
        and rss > 0
        and type(record["recovered"]) is bool,
        "Invalid arm measurement",
    )
    key = (folder / "keys" / (rid + ".metrics")).read_bytes()
    require(len(key) == 32, "Missing measurement key")
    return ledger.tag(key, ["study-arm", {k: v for k, v in record.items() if k != "measurement"}])


def execute(client, folder, item, mode, budget, authorization, cpu_threads=None):
    """A populated journal row is always recovered, never relaunched."""
    study_gate.legacy_entry("hotpot_v2_runner.execute")
    reader = client.complete_reader
    path = folder / "trial.db"
    qid, question, docs = item["id"], item["question"], item["docs"]
    direct = mode in DIRECT
    context = 8192 if mode == "full" else 1024
    with connect(path) as db:
        entry = db.execute("SELECT * FROM arms WHERE qid=? AND mode=?", (qid, mode)).fetchone()
    start, finish = arm_paths(folder, qid, mode)
    if entry is None and start.exists():
        # A crash between the reservation file and SQLite commit cannot
        # authorize a new dispatch. Recover the reservation as an interrupted arm.
        fields = json.loads(start.read_bytes())["fields"]
        require(
            fields[:2] == [qid, mode]
            and start.read_bytes() == canonical(reservation(folder, fields)),
            "Changed arm reservation",
        )
        with connect(path) as db:
            db.execute("INSERT INTO arms VALUES(?,?,?,?,?,?,?,NULL)", fields)
            entry = db.execute("SELECT * FROM arms WHERE qid=? AND mode=?", (qid, mode)).fetchone()
    fresh = entry is None
    if fresh:
        require(not finish.exists(), "Missing arm reservation")
        started = time.time()
        rid = secrets.token_hex(16)
        if not direct:
            if mode in LEGACY:
                endpoint = "http://127.0.0.1:8080/v1"
                wid = next(
                    (
                        w["id"]
                        for w in client.workers()
                        if w["model"] == pilot.MODEL and w["endpoint"] == endpoint
                    ),
                    None,
                )
                if not wid:
                    wid = client.add_worker(pilot.MODEL, endpoint=endpoint)
                options = dict(worker=wid, directions=pilot.DIRECTIONS, max_calls=budget - 1)
            else:
                options = dict(
                    operation="evidence", format="answer", worker="native", max_calls=budget
                )
            plan = reader.stage(
                [(name, io.BytesIO("".join(lines).encode())) for name, lines in docs],
                goal=goal(mode, question),
                context=context,
                fraction=0.6,
                slots=1,
                **options,
            )
            rid = plan["id"]
        (folder / "keys").mkdir(exist_ok=True, mode=0o700)
        with (folder / "keys" / (rid + ".metrics")).open("xb") as f:
            f.write(secrets.token_bytes(32))
        fields = (qid, mode, budget, context, started, rid, authorization)
        write_once(start, reservation(folder, fields))
        with connect(path) as db:
            db.execute("INSERT INTO arms VALUES(?,?,?,?,?,?,?,NULL)", fields)
    else:
        require(
            entry["authorization"] == authorization and entry["budget"] == budget,
            "Authorization changed",
        )
        check_reservation(folder, entry)
        rid, started = entry["rid"], entry["start"]
        if entry["prediction"] or finish.exists():
            saved = json.loads(finish.read_bytes())
            require(
                saved["id"] == rid
                and saved["measurement"] == measurement(folder, saved)
                and entry["prediction"] in (None, canonical(saved).decode()),
                "Changed committed arm",
            )
            verify_prediction(reader, folder, item, saved, budget, cpu_threads)
            if entry["prediction"] is None:
                with connect(path) as db:
                    db.execute(
                        "UPDATE arms SET prediction=? WHERE rid=? AND prediction IS NULL",
                        (canonical(saved).decode(), rid),
                    )
            return saved
    error = ""
    if fresh:
        try:
            if direct or mode in LEGACY:
                key = secrets.token_bytes(32)
                (folder / "keys").mkdir(exist_ok=True, mode=0o700)
                (folder / "keys" / rid).write_bytes(key)
                ownership = (
                    {"pool": reader.controller.local_pool} if cpu_threads is not None else {}
                )
                with closing(Worker(context, 1, key, **ownership)) as worker:
                    engine = Transport(dict(context=context, id=rid), worker, path, key)
                    engine.probe()
                    if direct:
                        pilot.direct(engine, question, docs, mode)
                    else:

                        def factory(cfg):
                            cfg["identity"] = engine.backend
                            return engine

                        reader.engine = factory
                        reader.start(rid)
                        reader.wait(rid)
            elif mode in ABLATIONS:
                development(reader, rid, mode)
            else:
                reader.start(rid)
                reader.wait(rid)
        except (ValueError, RuntimeError, OSError) as exc:
            error = str(exc)
    calls = control_calls(folder, rid, context)
    charged = len(calls)
    if direct:
        result = direct_result(calls, mode, question, docs)
    else:
        result, calls, charged = hierarchy_result(reader, rid, mode, question, docs, calls, budget)
    if error:
        result.update(error=error, status="failed", response="")
    elif result["status"] not in ("complete", "unresolved", "paused"):
        result.update(status="failed", error="Interrupted before completion", response="")
    require(charged <= budget, "Authorization exceeded")
    if reader.native:
        reader.native[1].close()
        reader.native = None
    proofs = [json.loads(c["proof"]) for c in calls if c["proof"]]
    if cpu_threads is not None:
        for proof in proofs:
            verify_backend(proof, context, cpu_threads)
    result.update(
        qid=qid,
        cpu_threads=cpu_threads,
        mode=mode,
        id=rid,
        calls=charged,
        unknown_usage=charged - len(proofs),
        probes=sum(json.loads(c["request"])["role"] == "probe" for c in calls),
        input_tokens=sum(p["prefill"] for p in proofs),
        output_tokens=sum(p["generated"] for p in proofs),
        seconds=round(time.time() - started, 3),
        usd=0.0,
        peak_rss_bytes=max(
            resource.getrusage(k).ru_maxrss
            for k in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)
        )
        * (1 if sys.platform == "darwin" else 1024),
        recovered=not fresh,
    )
    for name in ("scratchpad", "served_requests", "shared_requests", "inquiries"):
        result.setdefault(name, 0)
    result["measurement"] = measurement(folder, result)
    write_once(finish, result)
    with connect(path) as db:
        require(
            db.execute(
                "UPDATE arms SET prediction=? WHERE rid=? AND prediction IS NULL",
                (canonical(result).decode(), rid),
            ).rowcount
            == 1,
            "Duplicate result",
        )
    return result


class Development(Evidence):
    """Counterfactual development probes. Never publish an unchecked answer via Reader."""

    def __init__(self, *args, **kwargs):
        study_gate.legacy_entry("hotpot_v2_runner.Development")
        super().__init__(*args, **kwargs)

    def solve(self, q, order):
        if self.variant == "no_challenge":
            return super().solve(q, order)
        kept = []
        for node in self.db.execute("SELECT * FROM nodes WHERE role='read' ORDER BY id"):
            ids = self.leaf(node["id"])
            _, refs = parse(node["summary"], len(ids))
            kept.extend(ids[i - 1] for i in refs)
        try:
            candidate = self.combine(q, iter(kept)) if kept else None
        except Challenged as e:
            return None, dict(
                code="disputed",
                question=order + 1,
                spans=list(e.fact.units),
                challenges=[i for i, _ in e.rivals],
            )
        if not candidate or self.challenge(q, candidate):
            return None, dict(code="insufficient", question=order + 1)
        return candidate, None

    def challenge(self, q, fact):
        if self.variant == "no_challenge":
            return []
        return super().challenge(q, fact)

    def finish(self):
        ledger.audit(self.db, self.cfg, self.key)
        ledger.verify_structure(self.db, self.cfg, self, self.seq)
        status = "unresolved" if self.diagnostic else "complete"
        with self.change():
            seal = ledger.tag(self.key, [self.variant, status, ledger.state_hash(self.db)])
            self.db.execute("INSERT INTO development VALUES(?,?)", (status, seal))
            self.db.execute("UPDATE run SET status='paused',error='Development only'")


def development(reader, rid, mode):
    study_gate.legacy_entry("hotpot_v2_runner.development")
    require(mode in ABLATIONS, "Unexpected development variant")

    def drive(rid, cfg, generation):
        try:
            with reader.connection(rid) as db:
                db.execute("CREATE TABLE development(status TEXT, seal TEXT)")
                worker = Development(reader, db, cfg, generation)
                worker.variant = mode
                worker.run()
        except Exception as exc:
            with reader.connection(rid) as db:
                reader.pause(db, str(exc))
        finally:
            with reader.lock:
                reader.active.pop(rid, None)

    original = reader.drive
    reader.drive = drive
    try:
        reader.start(rid)
        reader.wait(rid)
    finally:
        reader.drive = original


def verify_prediction(reader, folder, item, record, budget, cpu_threads=None):
    """Rescore from committed receipts, never trust a mutable JSONL prediction."""
    study_gate.legacy_entry("hotpot_v2_runner.verify_prediction")
    mode, rid = record["mode"], record["id"]
    require(
        record["measurement"] == measurement(folder, record),
        "Changed dispatch totals or arm measurement",
    )
    with connect(folder / "trial.db") as db:
        entry = db.execute("SELECT * FROM arms WHERE rid=?", (rid,)).fetchone()
        require(
            entry is not None
            and check_reservation(folder, entry).read_bytes() == canonical(record),
            "Missing or changed committed arm",
        )
    calls = control_calls(folder, rid, 8192 if mode == "full" else 1024)
    if mode in DIRECT:
        expected = direct_result(calls, mode, item["question"], item["docs"])
        charged = len(calls)
    else:
        expected, calls, charged = hierarchy_result(
            reader, rid, mode, item["question"], item["docs"], calls, budget
        )
    proofs = [json.loads(c["proof"]) for c in calls if c["proof"]]
    if cpu_threads is not None:
        require(record["cpu_threads"] == cpu_threads, "Thread setting changed")
        for proof in proofs:
            verify_backend(proof, 8192 if mode == "full" else 1024, cpu_threads)
    require(
        charged == record["calls"] <= budget
        and record["probes"] == sum(json.loads(c["request"])["role"] == "probe" for c in calls)
        and all(
            record[k] == expected.get(k, 0)
            for k in ("scratchpad", "served_requests", "shared_requests", "inquiries")
        )
        and record["usd"] == 0
        and record["qid"] == item["id"]
        and record["unknown_usage"] == charged - len(proofs)
        and record["input_tokens"] == sum(p["prefill"] for p in proofs)
        and record["output_tokens"] == sum(p["generated"] for p in proofs),
        "Changed dispatch totals",
    )
    require(
        record["ends"] == expected["ends"]
        and record.get("ranges") == expected.get("ranges")
        and record["retrieval"] == expected["retrieval"]
        and record["response"] == expected["response"]
        and record.get("spans") == expected.get("spans")
        and (
            record["status"] == expected["status"]
            or (record["status"] == "failed" and expected["status"] in ("ready", "paused"))
        ),
        "Prediction does not match accepted calls",
    )
    return bool(calls and calls[0]["proof"] and calls[0]["output"] == "OK")
