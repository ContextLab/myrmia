"""Read-only, run-local pages for the complete reader's evidence inspector."""

import json

from . import ledger
from .delivery import canonical, digest
from .instances import integer, source
from .native import require


def tile(reader, id, sequence, node=None, after=-1, previous=None):
    """Send changed, bounded view components against the last acknowledged tile.

    Selection/offset changes, a new generation and skipped responses all
    trigger a full refresh. No connection-local cache or stored client payload.
    """
    sequence = integer(sequence, 1)
    result = reader.view(id=id, node=node, after=after)
    scope = [id, result.get("generation", 0), result["selected"], after]
    tags = {
        key: digest(canonical(result[key]))
        for key in ("nodes", "files", "overview", "activity", "bounds")
        if key in result
    }
    if (
        isinstance(previous, dict)
        and previous.get("scope") == scope
        and previous.get("sequence") == sequence - 1
        and isinstance(previous.get("tags"), dict)
    ):
        for key, tag in tags.items():
            if previous["tags"].get(key) == tag:
                del result[key]
    result["tile"] = dict(sequence=sequence, scope=scope, tags=tags)
    return result


def activity(db):
    """A small live tile. Never include provisional claims, prompts or candidate text."""
    # A new batch cannot dispatch until the previous batch has finished.
    # During verification the tree is done but the root still runs calls.
    status, config = db.execute("SELECT status,config FROM run").fetchone()
    pending, responding = db.execute(
        """SELECT COUNT(*),COUNT(CASE WHEN role='respond' THEN 1 END)
           FROM (SELECT state,role FROM ev_turns ORDER BY id DESC LIMIT ?)
           WHERE state='sent'""",
        (json.loads(config)["slots"],),
    ).fetchone()
    awaiting = max(
        db.execute("SELECT COUNT(*) FROM pad WHERE reply IS NULL").fetchone()[0], responding
    )
    return dict(
        in_flight=pending if status == "running" else 0,
        accepted=db.execute("SELECT COUNT(*) FROM ev_turns WHERE state='accepted'").fetchone()[0],
        pending=0 if status == "unresolved" else awaiting,
        unresolved=awaiting if status == "unresolved" else 0,
        exchanges=db.execute("SELECT COUNT(*) FROM pad WHERE reply IS NOT NULL").fetchone()[0],
        recent=[
            dict(row)
            for row in db.execute(
                "SELECT id,node,role,state FROM ev_turns ORDER BY id DESC LIMIT 6"
            )
        ],
        questions=[
            dict(row)
            for row in db.execute(
                "SELECT id,reply IS NULL AS pending FROM pad WHERE source IS NULL ORDER BY id DESC LIMIT 3"
            )
        ],
        decisions=[
            dict(row)
            for row in db.execute("SELECT id,state FROM ev_decisions ORDER BY id DESC LIMIT 4")
        ],
    )


def _row(db, sql, key):
    row = db.execute(sql, (key,)).fetchone()
    require(row is not None, "Evidence record unavailable")
    return dict(row)


def _rows(db, sql, args, limit, cursor="id"):
    rows = [dict(row) for row in db.execute(sql + " LIMIT ?", (*args, limit + 1))]
    return dict(items=rows[:limit], next=rows[limit - 1][cursor] if len(rows) > limit else None)


def _unit(db, key):
    return _row(
        db,
        """SELECT u.*, f.name FROM ev_units u JOIN files f ON f.id=u.file WHERE u.id=?""",
        key,
    )


def _turn(db, seq):
    return _row(
        db,
        "SELECT id,seq,node,role,state FROM ev_turns WHERE seq=? AND state='accepted'",
        seq,
    )


def _uses(db, kind, key, after, limit):
    return _rows(
        db,
        """SELECT t.id,t.seq,t.node,t.role,t.state FROM ev_edges e
           JOIN ev_turns t ON t.seq=e.consumer AND t.state='accepted'
           WHERE e.kind=? AND e.producer=? AND e.consumer>? ORDER BY e.consumer""",
        (kind, key, after),
        limit,
        "seq",
    )


def _call(db, key, after, limit, published, hidden):
    row = _row(db, "SELECT * FROM ev_turns WHERE id=?", key)
    req = json.loads(row["request"])
    record = {k: row[k] for k in ("id", "seq", "generation", "node", "role", "state")}
    proof = json.loads(row["proof"] or "{}")
    record.update(slot=req["slot"], prefill=proof.get("prefill"), generated=proof.get("generated"))
    if row["state"] != "accepted":
        return dict(record=record, items=[], next=None)
    seq = row["seq"]
    if published and (hidden is None or seq < hidden):
        from .evidence import reply_warning

        record.update(
            question=req["question"],
            finding=row["output"],
            nonanswer=reply_warning(row["output"], row["role"], db, row["node"]),
            prompt=req["text"],
            receipt={k: v for k, v in proof.items() if k != "tokens"},
        )
    record.update(
        inputs=[_turn(db, i) for i in req["parents"]],
        sources=[_unit(db, i) for i in req["sources"]],
        decisions=[
            dict(r)
            for r in db.execute(
                "SELECT id,state FROM ev_decisions WHERE id=? OR reason=?", (seq, str(seq))
            )
        ],
    )
    return dict(record=record, **_uses(db, "input", seq, after, limit))


def _decision(db, key, published, after, limit):
    row = _row(db, "SELECT * FROM ev_decisions WHERE id=?", key)
    check = int(row["reason"])
    units = json.loads(row["sources"])
    record = dict(
        id=key,
        state=row["state"],
        proposal=_turn(db, key),
        check=_turn(db, check),
        sources=[_unit(db, i) for i in units[after : after + limit]],
        premises=[
            _turn(db, r[0])
            for r in db.execute(
                "SELECT producer FROM ev_edges WHERE kind='input' AND consumer=? ORDER BY pos",
                (check,),
            )
        ],
    )
    if published:
        record.update(
            question=row["question"],
            claim=row["claim"],
            outputs=[
                r[0] for r in db.execute("SELECT id FROM ev_results WHERE decision=?", (key,))
            ],
        )
    return dict(record=record, next=after + limit if after + limit < len(units) else None)


def _has(db, table):
    return (
        db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
        is not None
    )


def _section(db, row, preview=False):
    record = dict(row)
    if _has(db, "ev_sections"):
        section = db.execute(
            "SELECT * FROM ev_sections WHERE start<=? ORDER BY start DESC LIMIT 1",
            (record["id"],),
        ).fetchone()
        if section:
            record["section"] = dict(section)
    units = json.loads(record["sources"])
    if preview and len(units) > 8:
        record["remaining"] = len(units) - 8
        units = units[:8]
    record["sources"] = [_unit(db, i) for i in units]
    return record


def _sections(db, after, limit):
    result = _rows(
        db,
        """SELECT r.*,d.sources FROM ev_results r JOIN ev_decisions d ON d.id=r.decision
           WHERE r.id>? ORDER BY r.id""",
        (after,),
        limit,
    )
    require(result["items"], "Missing result page")
    result["items"] = [_section(db, row, preview=True) for row in result["items"]]
    return result


def _events(db, query, after, limit):
    """Project only source-checked events. Search never exposes discarded drafts."""
    require(isinstance(query, str) and len(query.encode()) <= 512, "Invalid event search")
    needle = query.casefold().strip()
    db.create_function("event_match", 1, lambda text: int(needle in text.casefold()))
    rows = _rows(
        db,
        """SELECT u.id, e.producer AS note, t.output AS finding, o.turn AS verdict
        FROM ev_obligations o JOIN ev_edges e ON e.consumer=o.turn AND e.kind='input'
        JOIN ev_turns t ON t.seq=e.producer AND t.state='accepted'
        JOIN ev_units u ON u.id=CAST(o.question AS INTEGER)
        JOIN files f ON f.id=u.file
        WHERE o.kind='event' AND o.status='supported' AND u.id>?
        AND (event_match(CASE WHEN t.role='read' AND substr(t.output,-4)=' | A'
                THEN substr(t.output,1,length(t.output)-4) ELSE t.output END) OR event_match(f.name))
        ORDER BY u.id""",
        (after,),
        limit,
    )
    for item in rows["items"]:
        item["unit"] = _unit(db, item["id"])
        item["note"] = _turn(db, item["note"])
        item["verdict"] = _turn(db, item["verdict"])
        if item["note"]["role"] == "read":
            item["finding"] = item["finding"].removesuffix(" | A")
    return rows


def page(reader, id, kind, key=None, after=0, limit=16, query=""):
    """Cursor pages for attempts, decisions, unit reads and reverse dependencies.

    Attempt IDs address physical calls, including retries and probes. Edges address
    logical turns, so only the accepted attempt can have a downstream consumer.
    """
    after = integer(after, 0)
    limit = integer(limit, 1, 32)
    if key is not None:
        key = integer(key, 1)
    with reader.connection(id) as db:
        db.execute("BEGIN")
        run = db.execute("SELECT config,status FROM run").fetchone()
        cfg = json.loads(run["config"])
        require(cfg["id"] == id and cfg["operation"] == "evidence", "Expected evidence reading")
        require(run["status"] != "uploading", "Wait for the reading preview")
        published = run["status"] == "complete"
        if published or run["status"] == "unresolved":
            ledger.verify(reader, db, id)
        if kind == "events":
            require(published and cfg.get("sections"), "No published event notes")
            return _events(db, query, after, limit)
        if kind == "ranges":
            return _rows(
                db,
                """SELECT id,start,end,status FROM nodes
              WHERE role='read' AND file=? AND id>? ORDER BY id""",
                (integer(key, 1) - 1, after),
                limit,
            )
        if kind == "sections":
            require(published, "No published answer")
            return _sections(db, after, limit)
        if kind == "calls":
            sql = "SELECT id,seq,node,role,state FROM ev_turns WHERE id>?"
            args = (after,)
            if key is not None:
                sql += " AND node=?"
                args += (key,)
            return _rows(db, sql + " ORDER BY id", args, limit)
        if kind == "source":
            record = _unit(db, key)
            text = source(db, record["file"], record["start"], record["end"])
            require(digest(text) == record["hash"], "Source interval changed")
            record["text"] = text.decode()
            return dict(record=record, **_uses(db, "source", key, after, limit))
        hidden = ledger.private_drafts(db, cfg) if published else None
        if kind == "call":
            return _call(db, key, after, limit, published, hidden)
        if kind == "decision":
            return _decision(db, key, published and (hidden is None or key < hidden), after, limit)
        if kind in ("decisions", "dissent"):
            sql = "SELECT id,state" + (",claim" if published and hidden is None else "")
            sql += " FROM ev_decisions WHERE id>?"
            if kind == "dissent":
                sql += " AND state!='SUPPORTED'"
            return _rows(db, sql + " ORDER BY id", (after,), limit)
        if kind in ("relations", "incoming", "outgoing") and _has(db, "ev_relations"):
            if kind == "relations":
                sql = "SELECT id,unit" + (
                    ",subject,predicate,object,polarity,scope" if published else ""
                )
                sql += " FROM ev_relations WHERE id>?"
                args = (after,)
                if key is not None:
                    sql += " AND unit=?"
                    args += (key,)
                return _rows(db, sql + " ORDER BY id", args, limit)
            record = _row(db, "SELECT * FROM ev_relations WHERE id=?", key)
            if not published:
                record = {k: record[k] for k in ("id", "unit")}
            record["source"] = _unit(db, record["unit"])
            field = "dst" if kind == "incoming" else "src"
            links = _rows(
                db,
                f"SELECT * FROM ev_links WHERE {field}=? AND id>? ORDER BY id",
                (key, after),
                limit,
            )
            for link in links["items"]:
                if link["turn"]:
                    link["call"] = _turn(db, link["turn"])
            return dict(record=record, **links)
        if kind == "conflicts" and _has(db, "ev_links"):
            result = _rows(
                db,
                "SELECT * FROM ev_links WHERE id>? AND kind='incompatible' ORDER BY id",
                (after,),
                limit,
            )
            for row in result["items"]:
                if row["turn"]:
                    row["call"] = _turn(db, row["turn"])
            return result
        if kind == "issues" and _has(db, "ev_obligations"):
            fields = "*" if published and hidden is None else "id,kind,status,revision,turn"
            result = _rows(
                db, f"SELECT {fields} FROM ev_obligations WHERE id>? ORDER BY id", (after,), limit
            )
            for issue in result["items"]:
                if issue["turn"]:
                    issue["call"] = _turn(db, issue["turn"])
            return result
        if kind == "history" and _has(db, "ev_revisions"):
            result = _rows(
                db,
                "SELECT * FROM ev_revisions WHERE issue=? AND id>? ORDER BY id",
                (key, after),
                limit,
            )
            for revision in result["items"]:
                revision["parents"] = [_turn(db, i) for i in json.loads(revision["parents"])]
                if revision["turn"]:
                    revision["call"] = _turn(db, revision["turn"])
            return result
        if kind == "requests":
            # Before publication, expose command type and topology only.
            # Legacy requests can have multiple subscriber rows per pad entry.
            sql = """SELECT p.id, w.rowid AS subscription,w.node,p.source,
                    CASE WHEN p.source IS NULL THEN 'Search'
                         WHEN substr(p.question,1,4)='ASK ' THEN 'ASK'
                         WHEN substr(p.question,1,5)='FIND ' THEN 'FIND'
                         WHEN substr(p.question,1,5)='NOTE ' THEN 'NOTE'
                         ELSE 'Request' END AS command,
                    CASE WHEN p.reply IS NOT NULL THEN 'answered' ELSE ? END AS status
                    FROM pad p JOIN waits w ON w.message=p.id WHERE w.rowid>?"""
            state = {"paused": "paused", "unresolved": "unresolved"}.get(run["status"], "waiting")
            args = (state, after)
            if key is not None:
                sql += " AND w.node=?"
                args += (key,)
            result = _rows(db, sql + " ORDER BY w.rowid", args, limit, "subscription")
            if published:
                from .evidence import reply_warning

                for item in result["items"]:
                    response = _row(db, "SELECT question,reply FROM pad WHERE id=?", item["id"])
                    item.update(response, nonanswer=reply_warning(response["reply"], "continue"))
                    item["final_reply"] = bool(cfg.get("nested_requests") and item["source"])
            return result
        if kind == "messages" and _has(db, "ev_messages"):
            from .evidence import reply_warning

            # Only explicit source requests and their replies are safe to show
            # live. A reference to an answer writer is not a scratchpad reply.
            result = _rows(
                db,
                """SELECT m.id,m.position,coalesce(p.question,s.output) AS question,r.output AS reply,
                       m.subscriber,m.answer FROM ev_messages m
                       LEFT JOIN pad p ON p.key=replace(m.key,'ground/','')||'/'||m.subscriber
                       JOIN ev_turns s ON s.seq=m.subscriber AND s.state='accepted'
                       JOIN ev_turns r ON r.seq=m.answer AND r.state='accepted'
                       WHERE m.id>? AND s.role IN ('read','merge','write','plan','respond')
                       AND r.role IN ('respond','ground','continue') ORDER BY m.id""",
                (after,),
                limit,
            )
            for message in result["items"]:
                if run["status"] in ("unresolved", "paused", "stopped"):
                    message["question"] = message["reply"] = None
                for field in ("subscriber", "answer"):
                    message[field] = _turn(db, message[field])
                message["nonanswer"] = reply_warning(message["reply"], message["answer"]["role"])
            return result
        if kind == "questions":
            if run["status"] in ("unresolved", "paused", "stopped"):
                return dict(items=[], next=None)
            return _rows(
                db,
                """SELECT id,question,reply,source FROM pad WHERE id>? AND source IS NULL
                   ORDER BY id""",
                (after,),
                limit,
            )
        raise ValueError("Unknown evidence page")


def _verification(db):
    return ledger.verification(db) if _has(db, "ev_verification") else {"assurance": "replay"}


def _manifest(db, cfg):
    """Stream one JSON object with a citation map and a digest of the exact download."""
    import hashlib

    summary = {k: cfg[k] for k in ("id", "version", "goal", "format", "assurance")}
    summary["input"] = cfg["submission"]
    yield json.dumps(summary)[:-1].encode() + b', "assertions": ['
    position = 0
    h = hashlib.sha256()
    rows = db.execute(
        """SELECT r.*,d.sources FROM ev_results r JOIN ev_decisions d ON d.id=r.decision
           ORDER BY r.id"""
    )
    for i, (row, body) in enumerate(zip(rows, ledger.render_pages(db), strict=True)):
        if i:
            yield b","
            h.update(b"\n\n")
            position += 2
        data = body.encode()
        h.update(data)
        record = _section(db, row)
        record.update(start=position, end=position + len(data), sha256=digest(data))
        yield json.dumps(record).encode()
        position += len(data)
    yield f'], "bytes": {position}, "sha256": "{h.hexdigest()}"}}\n'.encode()


def _diagnostic(cfg, diagnostic):
    yield json.dumps(
        dict(id=cfg["id"], status="unresolved", assurance=cfg["assurance"], diagnostic=diagnostic),
        indent=2,
    ).encode()


def _wrapped(db, parts):
    # Verification includes the anchor for this payload, so authenticate
    # the envelope independently and add it only after replay succeeds.
    first = next(parts)
    require(first.startswith(b"{"), "Invalid download object")
    yield b'{"verification": ' + json.dumps(_verification(db)).encode() + b", " + first[1:]
    yield from parts


def _markdown(db):
    for i, body in enumerate(ledger.render_pages(db)):
        if i:
            yield b"\n\n"
        yield body.encode()


def download(reader, id, kind, headers, write):
    """Authenticate the exact response before headers, using a private bounded buffer."""
    import hashlib
    import tempfile
    from . import formal

    with reader.connection(id) as db, tempfile.SpooledTemporaryFile(max_size=256 * 1024) as output:
        db.execute("BEGIN")
        cfg, status = db.execute("SELECT config,status FROM run").fetchone()
        cfg = json.loads(cfg)
        require(cfg.get("operation") == "evidence", "Expected evidence reading")
        if kind == "diagnostic":
            require(status == "unresolved", "No diagnostic")
        else:
            require(
                kind in ("markdown", "manifest") and status == "complete", "No published answer"
            )
        diagnostic = ledger.verify(reader, db, id)
        if kind == "markdown":
            name, mime = cfg["format"] + ".md", "text/markdown; charset=utf-8"
            parts = _markdown(db)
        else:
            name, mime = kind + ".json", "application/json"
            parts = _wrapped(
                db, _manifest(db, cfg) if kind == "manifest" else _diagnostic(cfg, diagnostic)
            )
        checksum = hashlib.sha256()
        for part in parts:
            checksum.update(part)
            output.write(part)
        size = output.tell()
        require(size, "Missing publication")
        if cfg.get("revision", 0) >= 7:
            expected = (
                formal.rendered(db)
                if kind == "markdown"
                else formal.sidecar(
                    db,
                    cfg,
                    canonical(diagnostic).decode() if diagnostic else None,
                    ledger.verification(db),
                )
            )
            require(checksum.hexdigest() == expected, "Changed download bytes")
        output.seek(0)
        headers(name, mime, size)
        while chunk := output.read(64 * 1024):
            write(chunk)
