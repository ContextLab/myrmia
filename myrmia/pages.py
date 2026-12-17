"""Immutable run-local source pages, versioned reads and indexed traversal."""

import codecs
import hashlib
import json
from pathlib import Path
import re
import secrets
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS page_sets(run TEXT PRIMARY KEY, revision INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS source_pages(
    run TEXT, seq INTEGER, file TEXT, start INTEGER, body BLOB,
    PRIMARY KEY(run,seq), UNIQUE(run,file,start)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS page_headings(
    run TEXT, key TEXT, file TEXT, start INTEGER, body TEXT,
    PRIMARY KEY(run,key,file,start)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS page_references(
    run TEXT, source TEXT, target TEXT, PRIMARY KEY(run,source,target)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS page_results(
    task TEXT PRIMARY KEY, run TEXT, version TEXT, title TEXT, body TEXT);
CREATE INDEX IF NOT EXISTS results_in_run ON page_results(run,task);
CREATE TABLE IF NOT EXISTS page_reads(
    id INTEGER PRIMARY KEY, run TEXT, consumer TEXT, attempt TEXT, kind TEXT,
    producer TEXT, version TEXT, revision INTEGER, detail TEXT);
CREATE INDEX IF NOT EXISTS reads_by_consumer ON page_reads(run,consumer,id);
CREATE INDEX IF NOT EXISTS reads_by_producer ON page_reads(run,producer,id);
CREATE INDEX IF NOT EXISTS reads_by_attempt ON page_reads(attempt);
CREATE INDEX IF NOT EXISTS reads_by_run ON page_reads(run,id);
CREATE TABLE IF NOT EXISTS page_cursors(
    token TEXT PRIMARY KEY, run TEXT, attempt TEXT, kind TEXT, query TEXT,
    revision INTEGER, position TEXT, offset INTEGER);
"""
PAGE = 4096


def ingest(store, rid, folder, originals):
    """Ingest the saved copies, preserving whitespace and every UTF-8 code point."""
    db = store._conn
    db.execute("INSERT INTO page_sets VALUES (?,0)", (rid,))
    seq = total = 0
    for path in originals:
        name = Path(path).name
        decoder = codecs.getincrementaldecoder("utf-8")()
        with (folder / name).open("rb") as stream:
            start = 0
            while True:
                chunk = stream.read(PAGE)
                raw = decoder.decode(chunk, final=not chunk).encode()
                if not chunk:
                    break
                db.execute(
                    "INSERT INTO source_pages VALUES (?,?,?,?,?)", (rid, seq, name, start, raw)
                )
                seq += 1
                start += len(raw)
            total += start
        index_headings(db, rid, folder / name)
    store.log_event(rid, None, "pages_indexed", dict(pages=seq, bytes=total, files=len(originals)))


def read(db, rid, span):
    """Seek directly to the page containing start. Only materialize the requested span."""
    name, start, end = span["file"], span["start"], span["end"]
    raw = bytearray()
    for page in db.execute(
        "SELECT start,body FROM source_pages WHERE run=? AND file=? AND start >= "
        "(SELECT max(start) FROM source_pages WHERE run=? AND file=? AND start<=?) "
        "AND start<? ORDER BY start",
        (rid, name, rid, name, start, end),
    ):
        pos = page["start"]
        raw.extend(page["body"][max(0, start - pos) : end - pos])
    if len(raw) != end - start or hashlib.sha256(raw).hexdigest() != span["sha256"]:
        raise ValueError("The document changed between planning and indexing. Replan the run.")
    return raw.decode()


def link(db, task, attempt, kind, detail, producer=None, version=None, revision=None):
    db.execute(
        "INSERT INTO page_reads(run,consumer,attempt,kind,producer,version,revision,detail) VALUES(?,?,?,?,?,?,?,?)",
        (
            task["run_id"],
            task["id"],
            attempt,
            kind,
            producer,
            version,
            revision,
            json.dumps(detail),
        ),
    )


def current(db, attempt):
    return (
        db.execute(
            "SELECT 1 FROM page_reads r JOIN page_sets s ON s.run=r.run "
            "LEFT JOIN page_results p ON p.task=r.producer WHERE r.attempt=? AND "
            "(r.revision<>s.revision OR (r.version IS NOT NULL AND r.version IS NOT p.version)) LIMIT 1",
            (attempt,),
        ).fetchone()
        is None
    )


def publish(db, task, attempt, text):
    db.execute(
        "INSERT OR REPLACE INTO page_results VALUES(?,?,?,?,?)",
        (task["id"], task["run_id"], attempt, task["title"], text),
    )
    db.execute("UPDATE page_sets SET revision=revision+1 WHERE run=?", (task["run_id"],))


def withdraw(db, tid):
    row = db.execute("SELECT run FROM page_results WHERE task=?", (tid,)).fetchone()
    if row:
        db.execute("DELETE FROM page_results WHERE task=?", (tid,))
        db.execute("UPDATE page_sets SET revision=revision+1 WHERE run=?", (row[0],))


def trace(store, rid, *, consumer=None, producer=None, after=0, limit=50):
    """Keyset traversal of historical reads. Attempt IDs distinguish retries."""
    if type(after) is not int or after < 0 or type(limit) is not int or not 1 <= limit <= 200:
        raise ValueError("Invalid trace range")
    where, args = ["run=?", "id>?"], [rid, after]
    for field, value in (("consumer", consumer), ("producer", producer)):
        if value is not None:
            where.append(field + "=?")
            args.append(value)
    with store.atomic():
        rows = store._conn.execute(
            "SELECT * FROM page_reads WHERE " + " AND ".join(where) + " ORDER BY id LIMIT ?",
            (*args, limit + 1),
        ).fetchall()
        return dict(
            rows=[dict(r, detail=json.loads(r["detail"])) for r in rows[:limit]],
            next=rows[limit - 1]["id"] if len(rows) > limit else None,
        )


def _authorize(store, rid, attempt):
    att = store.get_attempt(attempt)
    run = store.get_run(rid)
    if (
        not att
        or att["run_id"] != rid
        or att["status"] != "dispatched"
        or run["status"] != "running"
        or (run["deadline"] and time.time() >= run["deadline"])
    ):
        raise ValueError("Document lookup is closed")
    task = store.get_task(att["task_id"])
    if task["status"] != "running":
        raise ValueError("Document lookup is closed")
    return task


def scan(store, rid, query="", *, kind="source", cursor=None, limit=8, max_pages=32, attempt=None):
    """Literal UTF-8 search. A budget stop can return zero matches and a live cursor."""
    if (
        kind not in ("source", "summary")
        or not isinstance(query, str)
        or len(query.encode()) > 256
        or type(limit) is not int
        or not 1 <= limit <= 64
        or type(max_pages) is not int
        or not 1 <= max_pages <= 256
        or (cursor is not None and not isinstance(cursor, str))
    ):
        raise ValueError("Invalid page scan")
    with store.atomic():
        db = store._conn
        head = db.execute("SELECT revision FROM page_sets WHERE run=?", (rid,)).fetchone()
        if not head:
            raise ValueError("This job does not use the paged reader")
        task = _authorize(store, rid, attempt) if attempt else None
        revision = head[0] if kind == "summary" else 0
        position, offset = (0 if kind == "source" else ""), 0
        if cursor is not None:
            state = db.execute(
                "SELECT * FROM page_cursors WHERE token=? AND run=? AND attempt IS ? AND kind=? AND query=? AND revision=?",
                (cursor, rid, attempt, kind, query, revision),
            ).fetchone()
            if not state:
                raise ValueError("Mismatched or stale document cursor. Restart the scan.")
            position = json.loads(state["position"])
            offset = state["offset"]
        if kind == "source":
            data = db.execute(
                "SELECT seq AS k,file,start,body FROM source_pages WHERE run=? AND seq>=? ORDER BY seq LIMIT ?",
                (rid, position, max_pages + 1),
            )
        else:
            data = db.execute(
                "SELECT task AS k,title AS file,0 AS start,body,version FROM page_results WHERE run=? AND task>=? ORDER BY task LIMIT ?",
                (rid, position, max_pages + 1),
            )
        row = next(data, None)
        matches = []
        needle = query.encode()
        visited = 0
        while row is not None and visited < max_pages and len(matches) < limit:
            visited += 1
            nxt = next(data, None)
            raw = row["body"] if kind == "source" else row["body"].encode()
            # A match belongs to its first byte. One bounded lookahead is enough
            # because all non-final source pages are longer than the maximum query.
            text = raw
            if needle and kind == "source" and nxt and nxt["file"] == row["file"]:
                text += nxt["body"][: len(needle) - 1 + 128]
            while offset < len(raw) and len(matches) < limit:
                hit = text.find(needle, offset) if needle else 0
                if hit < 0 or hit >= len(raw):
                    offset = len(raw)
                    break
                end = hit + len(needle) if needle else len(raw)
                left = max(0, hit - 128)
                snippet = text[left : end + 128].decode(errors="ignore")
                record = dict(
                    file=row["file"], start=row["start"] + hit, end=row["start"] + end, text=snippet
                )
                if kind == "summary":
                    record.update(node=row["k"].removeprefix(rid + ":"), version=row["version"])
                    if task:
                        store.link_summary({"task_id": task["id"]}, row["k"], row["version"])
                        link(db, task, attempt, "summary", {}, row["k"], row["version"])
                matches.append(record)
                offset = hit + 1 if needle else len(raw)
            if offset >= len(raw):
                row, offset = nxt, 0
        token = None
        if row is not None:
            token = secrets.token_hex(16)
            db.execute(
                "INSERT INTO page_cursors VALUES(?,?,?,?,?,?,?,?)",
                (token, rid, attempt, kind, query, revision, json.dumps(row["k"]), offset),
            )
        if task:
            detail = dict(
                query=query,
                scope=kind,
                hits=len(matches),
                pages=visited,
                complete=token is None,
                cursor=cursor,
                next=token,
                spans=[{k: v for k, v in m.items() if k != "text"} for m in matches],
            )
            link(
                db,
                task,
                attempt,
                "search",
                detail,
                revision=revision if kind == "summary" else None,
            )
            store.log_event(
                rid,
                task["id"],
                "document_scan",
                dict(
                    attempt=attempt,
                    query=query,
                    scope=kind,
                    hits=len(matches),
                    complete=token is None,
                    producers=[rid + ":" + m["node"] for m in matches if "node" in m],
                ),
            )
        return dict(
            rows=matches, cursor=token, complete=token is None, pages=visited, revision=revision
        )


def scanner(store, rid, attempt):
    def bound(query="", *, kind="source", cursor=None, limit=8, max_pages=32):
        return scan(
            store,
            rid,
            query,
            kind=kind,
            cursor=cursor,
            limit=limit,
            max_pages=max_pages,
            attempt=attempt,
        )

    return bound


# Explicit numbered headings are retrieval hints. Two files can define the
# same heading, so preserve every location instead of picking a winner.
_HEADING = re.compile(r"^\s*#*\s*(part|section|chapter|article)\s+(\d+)\b", re.I)
_REFERENCES = re.compile(
    r"\b(part|section|chapter|article)s?\s+(\d+(?:\s*(?:,\s*(?:and\s+)?|and\s+)\d+)*)", re.I
)


def _references(text):
    for match in _REFERENCES.finditer(text):
        for number in re.findall(r"\d+", match[2]):
            yield match[1].lower() + " " + number


def index_headings(db, rid, path):
    with path.open("rb") as stream:
        at_start = True
        while True:
            pos = stream.tell()
            raw = stream.readline(PAGE)
            if not raw:
                break
            first, at_start = at_start, raw.endswith(b"\n")
            if not first:
                continue
            text = raw[:768].decode(errors="ignore").rstrip()
            heading = _HEADING.match(text)
            if not heading:
                continue
            key = heading[1].lower() + " " + heading[2]
            db.execute(
                "INSERT INTO page_headings VALUES(?,?,?,?,?)", (rid, key, path.name, pos, text)
            )
            db.executemany(
                "INSERT OR IGNORE INTO page_references VALUES(?,?,?)",
                ((rid, key, other) for other in _references(text[heading.end() :]) if other != key),
            )


def follow(store, rid, spans, text, limit):
    """Walk explicit references transitively, including cycles and shared definitions."""
    # SQLite's UNION deduplicates keys before recursion. Limit expansion as well as output.
    seed = list(dict.fromkeys(_references(text)))
    if not seed:
        return
    with store._lock:
        rows = store._conn.execute(
            """
            WITH RECURSIVE refs(key) AS (
                SELECT value FROM json_each(?)
                UNION
                SELECT r.target FROM refs JOIN page_references r ON r.run=? AND r.source=refs.key
                LIMIT ?
            )
            SELECT h.* FROM refs JOIN page_headings h ON h.run=? AND h.key=refs.key LIMIT ?
        """,
            (json.dumps(seed), rid, limit, rid, limit),
        ).fetchall()
    for row in rows:
        body = row["body"]
        start = row["start"]
        end = start + len(body.encode())
        if any(s["file"] == row["file"] and s["start"] <= start and end <= s["end"] for s in spans):
            continue
        yield (
            dict(
                file=row["file"],
                start=start,
                end=end,
                reference=row["key"],
                sha256=hashlib.sha256(body.encode()).hexdigest(),
            ),
            body,
        )


def relevant(store, rid, query, capacity):
    """Keep a bounded set of original passages to check a lossy final merge."""
    import heapq
    from .articles import STOP, words

    terms = set(words(query)) - STOP
    hints = {"except", "unless", "glossary", "means", "only", "defined", "definition"}
    ranked = []
    # Stream the immutable index in small transactions. The full source remains available for scans.
    pos = 0
    while True:
        with store._lock:
            rows = store._conn.execute(
                "SELECT * FROM source_pages WHERE run=? AND seq>=? ORDER BY seq LIMIT 32",
                (rid, pos),
            ).fetchall()
        if not rows:
            break
        for row in rows:
            pos = row["seq"] + 1
            name = row["file"]
            start = row["start"]
            for line in row["body"].splitlines(keepends=True):
                for i in range(0, len(line), 480):
                    piece = line[i : i + 480]
                    clean = piece.decode(errors="ignore").strip()
                    if not clean:
                        continue
                    encoded = clean.encode()
                    offset = start + i + piece.index(encoded)
                    tokens = set(words(clean))
                    score = 3 * len(terms & tokens) + 2 * len(tokens & hints)
                    if not score:
                        continue
                    item = (score, -row["seq"], -offset, name, encoded)
                    if len(ranked) < capacity:
                        heapq.heappush(ranked, item)
                    elif item > ranked[0]:
                        heapq.heapreplace(ranked, item)
                start += len(line)
    for score, seq, negative, name, raw in sorted(ranked, reverse=True):
        yield (
            dict(
                file=name,
                start=-negative,
                end=-negative + len(raw),
                sha256=hashlib.sha256(raw).hexdigest(),
            ),
            raw.decode(),
        )
