"""Private, deterministic certificate export. Trust no SQL, paths, keys or code from a file."""

from contextlib import contextmanager, closing
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile

from . import formal, instances, ledger
from .delivery import canonical
from .native import require

VERSION = "myrmia-journal-v1"
LINE = 8 * 1024**2
TABLES = ("run", "ev_meta", "blocks", *ledger.SNAPSHOT_TABLES, *ledger.DERIVED, "ev_authorizations")


def stream(db, cfg, anchor, answer, diagnostic):
    require(cfg["version"] == ledger.VERSION, "Cannot upgrade an archived journal")
    yield canonical([VERSION, cfg["id"], anchor]) + b"\n"
    count = 0
    for table in TABLES + ledger.additional(cfg):
        order = "file,pos" if table == "blocks" and cfg.get("revision", 0) >= 7 else "rowid"
        for row in db.execute(f"SELECT * FROM {table} ORDER BY {order}"):
            count += 1
            data = dict(row)
            if table == "run":
                data.update(
                    status="unresolved" if diagnostic else "complete", answer=answer, secret=None
                )
            elif table == "ev_meta":
                data.update(seal=anchor, result=diagnostic)
            elif table == "blocks":
                data["data"] = data["data"].hex()
            line = canonical([count, table, list(data.values())]) + b"\n"
            require(len(line) <= LINE, "Journal record exceeds the certificate budget")
            yield line
    yield canonical(["end", count]) + b"\n"


def journal_hash(db, cfg, anchor, answer, diagnostic):
    h = hashlib.sha256()
    for line in stream(db, cfg, anchor, answer, diagnostic):
        h.update(line)
    return h.hexdigest()


def read_line(file):
    line = file.readline(LINE + 1)
    require(0 < len(line) <= LINE, "Truncated or oversized certificate")
    row = formal.strict(line)
    require(
        isinstance(row, list) and canonical(row) + b"\n" == line, "Noncanonical certificate record"
    )
    return row


def decode(file, db, cfg, anchor):
    require(read_line(file) == [VERSION, cfg["id"], anchor], "Swapped certificate")
    db.executescript(instances.SCHEMA + ledger.SCHEMA)
    if cfg.get("revision", 0) >= 20:
        db.execute("ALTER TABLE ev_meta ADD COLUMN epoch TEXT")
    sql = {}
    for table in TABLES + ledger.additional(cfg):
        width = len(list(db.execute(f"PRAGMA table_info({table})")))
        sql[table] = f"INSERT INTO {table} VALUES(" + ",".join("?" * width) + ")"
    index = 0
    rank = 0
    db.execute("BEGIN")
    while True:
        row = read_line(file)
        if row == ["end", index] and type(row[1]) is int:
            break
        index += 1
        require(
            len(row) == 3
            and type(row[0]) is int
            and row[0] == index
            and isinstance(row[1], str)
            and row[1] in sql
            and isinstance(row[2], list),
            "Unknown or reordered certificate record",
        )
        _, table, values = row
        require((TABLES + ledger.additional(cfg)).index(table) >= rank, "Reordered journal table")
        rank = (TABLES + ledger.additional(cfg)).index(table)
        if table == "blocks":
            require(len(values) == 4 and isinstance(values[3], str), "Invalid source object")
            values[3] = bytes.fromhex(values[3])
        db.execute(sql[table], values)
    db.commit()
    require(not file.read(1), "Trailing certificate content")


@contextmanager
def independent(file, cfg, anchor, answer, diagnostic, key, journal):
    """Build all indexes in a new database from canonical data using local DDL only."""
    with (
        tempfile.TemporaryDirectory() as tmp,
        closing(sqlite3.connect(Path(tmp) / "replay.db")) as db,
    ):
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA cache_size=-2048")
        db.execute("PRAGMA temp_store=FILE")
        decode(file, db, cfg, anchor)
        require(
            journal_hash(db, cfg, anchor, answer, diagnostic) == journal,
            "Certificate content changed during translation",
        )
        run = db.execute("SELECT * FROM run").fetchone()
        meta = db.execute("SELECT * FROM ev_meta").fetchone()
        status = "unresolved" if diagnostic else "complete"
        require(
            run["secret"] is None
            and run["status"] == status
            and run["answer"] == answer
            and run["error"] == ""
            and meta["result"] == diagnostic
            and meta["seal"] == anchor,
            "Candidate or outcome mismatch",
        )
        ledger.audit(db, cfg, key)
        last_generation = 0
        limits = [0] * len(ledger.CAPS)
        for auth in db.execute("SELECT * FROM ev_authorizations ORDER BY generation"):
            generation, stamp, *caps = list(auth)[:-1]
            require(
                ledger.tag(key, list(auth)[:-1]) == auth["mac"]
                and generation > last_generation
                and stamp > 0
                and len(caps) == len(limits)
                and all(a <= b for a, b in zip(limits, caps)),
                "Invalid authorization history",
            )
            last_generation, limits = generation, caps
        require(
            last_generation == run["generation"] and limits == [cfg[k] for k in ledger.CAPS],
            "Expired publication generation",
        )
        require(
            anchor == ledger.outcome_tag(db, key, status, answer, diagnostic),
            "Journal does not match controller anchor",
        )
        last = db.execute("SELECT MAX(seq) FROM ev_turns WHERE state='accepted'").fetchone()[0]
        ledger.verify_structure(db, cfg, None, last)
        ledger.closure(db, cfg, formal.strict(diagnostic) if diagnostic else None)
        if not diagnostic:
            require(
                formal.commitment(db, answer, None) == formal.rendered(db),
                "Changed rendered output",
            )
        if cfg["assurance"] != "replay":
            paged(db, key, anchor, formal.commitment(db, answer, diagnostic))
        yield db


@contextmanager
def frozen(db, cfg, anchor, answer, diagnostic, key):
    """Before atomic commit, export the exact candidate and replay on a separate connection."""
    with tempfile.TemporaryFile() as file:
        h = hashlib.sha256()
        for line in stream(db, cfg, anchor, answer, diagnostic):
            file.write(line)
            h.update(line)
        file.seek(0)
        with independent(file, cfg, anchor, answer, diagnostic, key, h.hexdigest()) as decoded:
            yield decoded, h.hexdigest()


def current(reader, rid, db):
    ledger.verify(reader, db, rid)
    run = db.execute("SELECT config,answer FROM run").fetchone()
    meta = db.execute("SELECT seal,result FROM ev_meta").fetchone()
    cfg = formal.strict(run["config"])
    require(cfg["version"] == ledger.VERSION, "Archived certificate format")
    result = ledger.verification(db)
    fields = (cfg, meta["seal"], run["answer"], meta["result"])
    return fields, result


def export(reader, rid, path):
    """Write a private, read-only evidence export. Never export the local signing key."""
    path = Path(path)
    with reader.connection(rid) as db:
        db.execute("BEGIN")
        fields, result = current(reader, rid, db)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
            try:
                h = hashlib.sha256()
                for line in stream(db, *fields):
                    h.update(line)
                    f.write(line)
                journal = h.hexdigest()
                require(result.get("journal", journal) == journal, "Wrong frozen journal")
                f.flush()
                os.fsync(f.fileno())
                os.link(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
    return dict(id=rid, journal=journal, assurance=result["assurance"])


def verify_export(reader, rid, path):
    """Rebuild with no network. Recheck the separate current controller binding at both ends."""
    with reader.connection(rid) as db:
        db.execute("BEGIN")
        fields, result = current(reader, rid, db)
        journal = journal_hash(db, *fields)
        size = sum(len(line) for line in stream(db, *fields))
    h = hashlib.sha256()
    with Path(path).open("rb") as file, tempfile.TemporaryFile() as copy:
        for chunk in iter(lambda: file.read(256 * 1024), b""):
            require(copy.tell() + len(chunk) <= size, "Stale, swapped or altered certificate")
            h.update(chunk)
            copy.write(chunk)
        require(h.hexdigest() == journal, "Stale, swapped or altered certificate")
        copy.seek(0)
        with independent(copy, *fields, ledger.secret(reader, rid), journal) as decoded:
            if result["assurance"] != "replay":
                formal.recheck(decoded, *fields, result)
    with reader.connection(rid) as db:
        db.execute("BEGIN")
        require(current(reader, rid, db) == (fields, result), "Reading changed during replay")
    return dict(id=rid, journal=journal, verification=result, scope="offline")


def structural_events(db, candidate):
    """Re-encode accepted ordered actual slots. A control predecessor connects each step."""
    from .formal_replay import CHUNK

    n = 0
    for doc in db.execute("SELECT id,size,hash FROM files ORDER BY id"):
        yield ["file", doc["id"] + 1, doc["size"], doc["hash"]]
        for u in db.execute("SELECT * FROM ev_units WHERE file=? ORDER BY start", (doc["id"],)):
            n += 1
            yield ["read", u["id"], u["start"], u["end"] - u["start"], u["hash"]]
            for start in range(u["start"], max(u["start"] + 1, u["end"]), CHUNK):
                chunk = instances.source(db, u["file"], start, min(u["end"], start + CHUNK))
                yield ["data", chunk.hex()]
    root = None
    for row in db.execute(
        """SELECT seq,role,request FROM ev_turns
        WHERE state='accepted' AND seq>0 ORDER BY seq"""
    ):
        seq = n + row["seq"]
        req = formal.strict(row["request"])
        if row["role"] in ("read", "merge", "write"):
            children = req["sources"] if row["role"] == "read" else [n + p for p in req["parents"]]
            yield ["merge", seq, children]
            if row["role"] == "write":
                root = seq
        else:
            deps = dict.fromkeys([*req["sources"], *(n + p for p in req["parents"])])
            deps.pop(seq - 1, None)
            yield ["claim", seq, [*deps, seq - 1]]
    require(root is not None, "Missing ownership root")
    yield ["end", root, seq, candidate]


def paged(db, key, anchor, candidate):
    from . import formal_replay as replay

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "stream"
        sealed = replay.seal(path, structural_events(db, candidate), key, anchor, candidate)
        result = replay.replay(path, sealed, key, Path(tmp) / "index")
        require(result["accepted"], "Paged replay failed")
        return result["head"]
