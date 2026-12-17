"""Barriered source requests. Responders occupy a slot only while running.

A request can depend on immutable text or on an accepted node, never on a
future worker. Subscriptions to the same frozen query share a reply stream.
"""

import json
import re
from itertools import islice

from .delivery import canonical, digest
from .native import require
from .relations import Flow, task

ASK = r' | ("ASK " | "FIND " | "NOTE ") [^\n\r|]{1,64}'
REQUEST = re.compile(r"(ASK|FIND|NOTE) ([^\n\r|]{1,64})")
PLAN = (
    "Identify the essential facts needed for the user's task, including dependencies. Give one short search plan, never a proposed answer.",
    r"root ::= [^\n\r|]{1,96}",
    120,
)
LINK_PLAN = (
    "List short search terms from the question, linked with arrows. "
    "Start with the given subject. End with the requested property. Do not copy a proposed answer.",
    r'root ::= "Look up " term " -> " term (" -> " term)? | "NONE"'
    + ASK
    + "\n"
    + r"term ::= [^\n\r|>]{1,32}",
    136,
)
# A plan is data. Expensive ASK jobs must not be the model's spelling
# of the first arrow in a search path.
ROUTED_PLAN = (
    "Return a search path in this format: Look up subject -> property. "
    "Use NONE if no lookup is needed. To request a separate full reread use ASK followed "
    "by a direct question, never an arrow path.",
    r'root ::= "Look up " term " -> " term (" -> " term)? | "NONE"'
    + r' | "ASK " [^ \t\n\r|→>?-] [^\n\r|→>?]{0,62} "?"'
    + r' | ("FIND " | "NOTE ") [^\n\r|]{1,64}'
    + "\n"
    + r"term ::= [^\n\r|>]{1,32}",
    136,
)

# Revision 21. Only the typed intent selected by the model can enqueue work.
# Plan terms and citations never enter the request queue.
EXPLICIT_PLAN = (
    "Use NONE or Look up subject -> property for a plan. For a separate lookup "
    "use RELATE subject -> property, FIND literal or NOTE number. "
    "Only ASK a specific direct question ending in ? to reread every original.",
    r'root ::= "NONE" | "Look up " term " -> " term (" -> " term)?'
    + r' | "RELATE " term " -> " term | "NOTE " [1-9] [0-9]{0,17}'
    + r' | "FIND " [^\n\r|]{1,64} | "ASK " [^ \t\n\r|→>?-] [^\n\r|→>?]{0,62} "?"'
    + "\n"
    + r"term ::= [^\n\r|>]{1,32}",
    136,
)
RELATE = re.compile(r"RELATE ([^\n\r|>]{1,32}) -> ([^\n\r|>]{1,32})")


def arrow(text):
    import unicodedata

    return any(
        c in "<>" or "ARROW" in unicodedata.name(c, "") for c in unicodedata.normalize("NFKC", text)
    )


def route(req, answer):
    """Return a request tag and payload, or a non-executable disposition."""
    from .adjudication import command, refusal

    role = req["role"]
    if answer == "NONE":
        return "none", ""
    if role == "read" and " | " in answer:
        return "finding", answer
    if role == "plan" and answer.startswith("Look up "):
        terms = answer[8:].split(" -> ")
        require(
            len(terms) in (2, 3)
            and all(
                term
                and len(term) <= 32
                and term == term.strip()
                and term.isprintable()
                and "|" not in term
                and not arrow(term)
                and any(c.isalnum() for c in term)
                for term in terms
            ),
            "Invalid search plan",
        )
        return "path", answer[8:]
    if not re.match(r"^(?:ASK|FIND|NOTE|RELATE)(?:\s|$)", answer.strip()):
        require(role != "plan", "Invalid search plan")
        return "finding", answer
    require(role in ("plan", "read", "merge", "write", "respond"), "Misplaced request")
    context = req["text"][req["begin"] : req["end"]]
    if role == "respond":
        require(context.startswith("Request: "), "Unexpected request without a source")
    # An unquoted instruction copied from an original is not an invocation.
    if role in ("read", "respond"):
        require(
            answer not in {line.strip() for line in context.splitlines()}, "Copied source command"
        )
    if role in ("read", "merge", "write"):
        require(
            req.get("grammar", "").partition("\n")[0].endswith(ASK),
            "Tree turn does not permit requests",
        )
    relation = RELATE.fullmatch(answer)
    if relation:
        require(
            role == "plan"
            and all(
                t == t.strip() and t.isprintable() and not arrow(t) and any(c.isalnum() for c in t)
                for t in relation.groups()
            ),
            "Invalid relation request",
        )
        return "RELATE", answer[7:]
    match = REQUEST.fullmatch(answer)
    require(
        match and match[2].strip() and (match[1] == "FIND" or match[2].isprintable()),
        "Malformed scratchpad request",
    )
    tag, payload = match.groups()
    if tag == "ASK":
        from .evidence import note_claim, note_issue

        from .adjudication import unmarked

        question = unmarked(note_claim(unmarked(payload), None, None))
        require(
            payload == payload.strip()
            and re.fullmatch(r"[^ \t\n\r|→>?-][^\n\r|→>?]{0,62}\?", payload)
            and payload.count("?") == 1
            and not arrow(payload)
            and not refusal(payload)
            and not note_issue(payload)
            and not command(payload)
            and not command(question)
            and not re.search(
                # Allow final identifiers and names (Gate A, May, Will).
                r"\b(?:a|may|will|(?i:an|the|am|is|are|was|were|be|been|being|does|do|did|"
                r"has|have|had|can|could|might|must|shall|should|would|"
                r"of|and|or))\s*\?$",
                question,
            )
            and len(re.findall(r"[^\W_]+", question)) >= 2,
            "Expected a specific direct scratchpad question",
        )
    elif tag == "NOTE":
        require(re.fullmatch(r"[1-9][0-9]{0,17}", payload), "Unknown note handle")
    return tag, payload


def requested(req, answer):
    return route(req, answer)[0] in {"ASK", "FIND", "NOTE", "RELATE"}


ANSWER = (
    "Record the relevant finding for this request in one sentence. Preserve exact names and conditions. If unrelated say NONE.",
    r"root ::= [^\n\r|]{1,96}",
    120,
)
RESUME = (
    "Combine the reply with the previous finding. Preserve needed facts and outstanding questions. Return one short sentence or NONE.",
    r"root ::= [^\n\r|]{1,96}",
    120,
)
SPECS = {"plan": PLAN, "respond": ANSWER, "continue": RESUME}


def literal_units(db, arg, permit=None):
    """Streaming exact matches, including overlaps and cross-unit boundaries."""
    from .instances import source

    target = arg.encode()
    require(target, "Missing search expression")
    previous = None
    suffix = b""
    last = 0
    for row in db.execute("SELECT * FROM ev_units ORDER BY id"):
        if permit and row["id"] % 32 == 1:
            permit()
        if previous != row["file"]:
            previous = row["file"]
            suffix = b""
        data = suffix + source(db, previous, row["start"], row["end"])
        offset = row["start"] - len(suffix)
        at = data.find(target)
        if at >= 0:
            for (uid,) in db.execute(
                "SELECT id FROM ev_units WHERE file=? AND end>? AND id>? AND id<=? ORDER BY id",
                (previous, offset + at, last, row["id"]),
            ):
                last = uid
                yield uid
        suffix = data[-(len(target) - 1) :] if len(target) > 1 else b""


def literal_pages(flow, arg):
    """Full matching units plus exact, contiguous witnesses for cuts through a match."""
    from .instances import source

    previous, suffix = None, b""
    target = arg.encode()
    require(target, "Missing search expression")
    for row in flow.db.execute("SELECT * FROM ev_units ORDER BY id"):
        if flow.engine and row["id"] % 32 == 1:
            flow.engine.permit()
        file = row["file"]
        if file != previous:
            previous, suffix = file, b""
        data = source(flow.db, file, row["start"], row["end"])
        joined = suffix + data
        # Suffix is shorter than the needle. A match starting there necessarily
        # ends inside the current unit. A single window covers overlaps at this cut.
        first = joined.find(target)
        if 0 <= first < len(suffix):
            start = row["start"] - len(suffix) + first
            ids = [
                u[0]
                for u in flow.db.execute(
                    "SELECT id FROM ev_units WHERE file=? AND end>? AND id<=? ORDER BY id",
                    (file, start, row["id"]),
                )
            ]
            yield ids, []
        if target in data:
            yield [row["id"]], []
        suffix = joined[1 - len(target) :] if len(target) > 1 else b""


def boundary_window(flow, ids, note):
    """Reconstruct the crossing from its credited owners, without a document join."""
    arg = note.split("FIND ", 1)[1].partition("\n")[0]
    previous = "".join(flow.original(i) for i in ids[:-1])
    current = flow.original(ids[-1])
    width = len(arg) - 1
    require(width > 0, "Impossible split match")
    left = previous[-width:]
    text = left + current[:width]
    first = text.find(arg)
    require(0 <= first < len(left), "Missing split match")
    end = text.rfind(arg) + len(arg)
    if flow.cfg.get("revision", 0) < 7:
        return text[first:end]
    # Keep the entire witness, then share the remaining byte allowance
    # between its left and right context without splitting a code point.
    witness = text[first:end]
    extra = max(0, 320 - len(witness.encode()))
    before = previous[: len(previous) - len(left) + first].encode()
    after = current[end - len(left) :].encode()
    right = min(len(after), extra - min(len(before), extra // 2))
    left_size = min(len(before), extra - right)
    return (
        before[len(before) - left_size :].decode(errors="ignore")
        + witness
        + after[:right].decode(errors="ignore")
    )


def scope(flow, cmd, arg):
    db = flow.db
    if cmd == "NOTE":
        if arg.isascii() and arg.isdecimal() and len(arg) < 19:
            row = db.execute(
                "SELECT receipt,summary FROM nodes WHERE id=? AND status='done'", (int(arg),)
            ).fetchone()
            if row:
                from .ledger import nonanswer
                from .evidence import note_issue

                if flow.cfg.get("nested_requests") and (
                    REQUEST.fullmatch(row["summary"])
                    or (12 <= flow.cfg.get("revision", 0) < 15 and nonanswer(row["summary"]))
                    or (
                        flow.cfg.get("revision", 0) >= 15
                        and note_issue(row["summary"], db=db, node=int(arg))
                    )
                ):
                    # An open request is not a finding. Reopen the exact
                    # subtree instead of presenting a command as a premise.
                    yield from eligible(flow, "NOTE " + arg)
                else:
                    yield [], [json.loads(row[0])["seq"]]
    elif cmd == "RELATE" and flow.cfg.get("revision", 0) >= 21:
        subject, predicate = arg.split(" -> ")
        for (uid,) in db.execute(
            """SELECT DISTINCT unit FROM ev_relations
            WHERE subject=? COLLATE NOCASE AND predicate=? COLLATE NOCASE ORDER BY unit""",
            (subject, predicate),
        ):
            yield [uid], []
    elif cmd == "FIND" and flow.cfg.get("revision", 0) >= 6:
        yield from literal_pages(flow, arg)
    elif cmd == "FIND":
        for uid in literal_units(db, arg, flow.engine.permit if flow.engine else None):
            yield [uid], []
    else:
        require(cmd == "ASK", "Unknown scratchpad command")
        # A helper reserves different instructions and a query. Individual
        # owner units leave room for both even when the read page was full.
        if flow.cfg.get("nested_requests"):
            for (uid,) in db.execute("SELECT id FROM ev_units ORDER BY id"):
                if flow.engine and uid % 32 == 1:
                    flow.engine.permit()
                yield [uid], []
            return
        for (nid,) in db.execute("SELECT id FROM nodes WHERE role='read' ORDER BY id"):
            page = [
                x[0] for x in db.execute("SELECT id FROM ev_units WHERE node=? ORDER BY id", (nid,))
            ]
            yield page, []


def eligible(flow, query):
    """Independent evidence for a circular dependency must respect its scope."""
    cmd, arg = query.split(" ", 1)
    if cmd == "NOTE":
        for (uid,) in flow.db.execute(
            """WITH RECURSIVE subtree(id) AS (
            SELECT ? UNION SELECT n.id FROM nodes n JOIN subtree ON n.parent=subtree.id)
            SELECT id FROM ev_units WHERE node IN subtree ORDER BY id""",
            (int(arg),),
        ):
            yield [uid], []
    else:
        yield from scope(flow, cmd, arg)


def batch_size(cfg):
    if not cfg.get("reconciliation"):
        return 1
    limit = min(cfg["context"] * cfg["fraction"], cfg["context"] - 500)
    return max(1, int((limit - 300) // (ANSWER[2] + 20)))


def reserve(flow, planned):
    """Price all replies and continuations before admitting the first shared job.

    Accepted work beyond the planning barrier survives a budget pause. Do not
    charge it twice. Later discoveries and retries can still require more calls.
    """
    if not flow.engine:
        return
    db, cfg = flow.db, flow.cfg
    width = batch_size(cfg)
    price = 0
    for query, subscribers in db.execute(
        "SELECT query,count(*) FROM subscriptions GROUP BY key,query ORDER BY query"
    ):
        flow.engine.permit()
        cmd, arg = query.split(" ", 1)
        pages = max(1, sum(1 for _ in scope(flow, cmd, arg)))
        price += pages + subscribers * ((pages + width - 1) // width + 1)
    authorize(flow, planned, price)


def inquiry_floor(db, cfg, minimum=0):
    """The initial full search is mandatory even if it yields a blocker."""
    units = db.execute("SELECT count(*) FROM ev_units").fetchone()[0]
    return max(minimum, (units + 31) // 32) + int(cfg["format"] == "report")


def authorize(flow, planned, price):
    db, cfg = flow.db, flow.cfg
    committed = db.execute(
        "SELECT count(*) FROM ev_turns WHERE state='accepted' AND seq>?", (planned,)
    ).fetchone()[0]
    used = db.execute("SELECT calls FROM run").fetchone()[0]
    if price or cfg["sections"]:
        from .reports import mandatory_calls

        if cfg["sections"]:
            floor = mandatory_calls(flow)
        elif cfg.get("revision", 0) >= 21:
            floor = flow.engine.pending_calls(planned + 1)
        else:
            floor = inquiry_floor(db, cfg, getattr(flow.engine, "minimum_search", 0))
        need = used + max(0, price + floor - committed)
        require(
            need <= cfg["max_calls"],
            f"Shared requests and minimum follow-up work need at least {need} calls. Resume with at least {need + 1} to include the new preflight. Further checks may need more calls.",
        )


def process(db, cfg, start, engine=None):
    flow = Flow(db, cfg, start, engine)
    goal = task(cfg)
    spec = LINK_PLAN if cfg.get("revision", 0) >= 18 and cfg["format"] == "answer" else PLAN
    if cfg.get("revision", 0) >= 19 and cfg["format"] == "answer":
        spec = ROUTED_PLAN
    if cfg.get("revision", 0) >= 21:
        spec = EXPLICIT_PLAN
    flow.step(
        "plan", "Preliminary tree finding (unverified):", parents=[flow.tree], spec=spec, goal=goal
    )
    planned = flow.seq
    db.execute("DROP TABLE IF EXISTS temp.subscriptions")
    db.execute(
        "CREATE TEMP TABLE subscriptions(key TEXT,subscriber INTEGER,query TEXT,PRIMARY KEY(key,subscriber))"
    )
    for r in db.execute(
        "SELECT seq,output,request FROM ev_turns WHERE state='accepted' AND seq BETWEEN 1 AND ? ORDER BY seq",
        (planned,),
    ):
        if (
            requested(json.loads(r["request"]), r["output"])
            if cfg.get("revision", 0) >= 21
            else REQUEST.fullmatch(r["output"])
        ):
            key = digest(
                canonical([cfg["version"], cfg["id"], cfg["submission"], r["output"], flow.tree])
            )
            db.execute("INSERT INTO subscriptions VALUES(?,?,?)", (key, r["seq"], r["output"]))
    if engine:
        db.commit()
    if cfg.get("nested_requests"):
        outcome = service(flow, planned)
        if not engine:
            # Reconstruct visible exchanges directly from accepted requests and
            # continuations. Publication must not authenticate an altered view.
            require(
                not db.execute(
                    """SELECT 1 FROM expected_pad e
               LEFT JOIN pad p ON p.key=e.key LEFT JOIN waits w ON w.message=p.id
               WHERE p.id IS NOT e.rowid OR p.source IS NOT ? OR p.question IS NOT e.query OR p.reply IS NOT e.reply OR
                     w.node IS NOT e.node OR w.turn IS NOT -p.id LIMIT 1""",
                    (flow.root,),
                ).fetchone()
                and db.execute("""SELECT (SELECT count(*) FROM expected_pad)=
                    (SELECT count(*) FROM pad WHERE source IS NOT NULL) AND
                    (SELECT count(*) FROM expected_pad)=(SELECT count(*) FROM waits WHERE turn<0)""").fetchone()[
                    0
                ],
                "Changed scratchpad subscription or reply",
            )
    else:
        reserve(flow, planned)
        outcome = original_requests(flow, planned)
    for table in ("ev_pages", "ev_messages"):
        require(
            db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == flow.counters[table],
            "Unexpected scratchpad activity",
        )
    return outcome


def original_requests(flow, planned):
    db, cfg, engine = flow.db, flow.cfg, flow.engine
    goal = task(cfg)
    for key, query in db.execute("SELECT DISTINCT key,query FROM subscriptions ORDER BY query"):
        cmd, arg = query.split(" ", 1)
        require(arg.strip(), "Empty scratchpad query")
        count = 0
        for ids, refs in scope(flow, cmd, arg):
            count += 1
            flow.step("respond", "Request: " + query, ids, refs, spec=ANSWER, goal=goal)
            flow.put("ev_pages", key, count, flow.seq)
        if not count:
            flow.step(
                "respond", "Unavailable in the complete index: " + query, spec=ANSWER, goal=goal
            )
            flow.put("ev_pages", key, 1, flow.seq)
        last = flow.seq
        for (subscriber,) in db.execute(
            "SELECT subscriber FROM subscriptions WHERE key=? ORDER BY subscriber", (key,)
        ):
            checkpoint = subscriber
            pages = db.execute(
                "SELECT position,seq FROM ev_pages WHERE key=? ORDER BY position", (key,)
            )
            while batch := list(islice(pages, batch_size(cfg))):
                flow.step(
                    "continue",
                    "Request: " + query,
                    parents=[checkpoint, *(r for _, r in batch)],
                    spec=RESUME,
                    goal=goal,
                )
                for position, reply in batch:
                    flow.put("ev_messages", key, subscriber, reply, position)
                checkpoint = flow.seq
            flow.step(
                "continue",
                "Integrate this branch with the task plan.",
                parents=[planned, checkpoint],
                spec=RESUME,
                goal=goal,
            )
            planned = flow.seq
            if engine:
                with engine.change():
                    node = flow.accepted(subscriber)["node"]
                    db.execute(
                        "INSERT OR IGNORE INTO pad(key,question,reply,source) VALUES(?,?,?,?)",
                        (key, query, flow.accepted(last)["output"], flow.root),
                    )
                    db.execute(
                        "INSERT INTO waits SELECT ?,?,id FROM pad WHERE key=?",
                        (node, -subscriber, key),
                    )
    return planned, flow.accepted(planned)["output"]


# Responders can ask a new question without holding their execution slot.
# The prefix distinguishes the command from a finding that quotes a request.
FOLLOW = (
    ANSWER[0]
    + " If you need a missing premise, request it with ASK question, FIND literal, or NOTE node-number.",
    ANSWER[1],
    ANSWER[2],
)
GROUND = (
    "There is a circular request. Return FOUND followed by one direct fact from this original "
    "that independently answers the request. Otherwise say NONE.",
    r'root ::= "NONE" | "FOUND " [^\n\r|]{1,90}',
    ANSWER[2],
)
GROUND_CHECK = (
    "Does the proposed finding directly answer the request, based on this original alone? "
    "A missing or circular answer is insufficient. Return YES or NO.",
    'root ::= "YES" | "NO"',
    10,
)
SPECS.update(ground=GROUND, ground_check=GROUND_CHECK)


def validate(req, answer):
    role = req["role"]
    if role == "plan" and req.get("grammar") == EXPLICIT_PLAN[1]:
        route(req, answer)
        return
    if role == "ground_check":
        require(answer in ("YES", "NO"), "Invalid grounding verdict")
        return
    if role == "plan" and req.get("grammar") == ROUTED_PLAN[1] and answer.startswith("ASK "):
        require(
            re.fullmatch(r"ASK [^ \t\n\r|→>?-][^\n\r|→>?]{0,62}\?", answer),
            "Expected a direct scratchpad question",
        )
    if (
        role == "plan"
        and req.get("grammar") in (LINK_PLAN[1], ROUTED_PLAN[1])
        and not REQUEST.fullmatch(answer)
    ):
        require(
            answer == "NONE"
            or re.fullmatch(r"Look up [^\n\r|>]{1,32}(?: -> [^\n\r|>]{1,32}){1,2}", answer),
            "Invalid search plan",
        )
        return
    require(re.fullmatch(r"[^\n\r|]{1,96}", answer), "Invalid scratchpad response")
    if role == "ground":
        from .ledger import claim_key, effective

        if answer != "NONE":
            terms = claim_key(answer[6:])
            require(
                answer.startswith("FOUND ")
                and terms
                and effective(None, "", answer[6:], "INSUFFICIENT", False, []) != "empty assertion"
                and terms != ("no",)
                and terms[:2] not in {("no", "evidence"), ("no", "answer"), ("no", "information")}
                and terms[0]
                not in {
                    "ask",
                    "find",
                    "note",
                    "none",
                    "unknown",
                    "insufficient",
                    "unresolved",
                },
                "Invalid independent finding",
            )
        return
    if re.match(r"^(?:ASK|FIND|NOTE)(?:\s|$)", answer.strip()):
        require(
            REQUEST.fullmatch(answer)
            and answer.split(" ", 1)[1].strip()
            and (
                role == "plan"
                or (
                    role == "respond"
                    and req["text"][req["begin"] : req["end"]].startswith("Request: ")
                )
            ),
            "Invalid or misplaced scratchpad request",
        )


def service(flow, planned):
    """Resolve a frozen round of requests then their dependencies in order.

    The ready set is computed from a disk graph. There is no Python recursion.
    If a cycle prevents progress, require independent evidence before joining
    any of its waiters. A responder's draft or circular reply earns no credit.
    """
    db, cfg, engine = flow.db, flow.cfg, flow.engine
    for table in ("jobs", "pending_pages", "blocked_jobs", "cuts"):
        db.execute("DROP TABLE IF EXISTS temp." + table)
    db.execute("CREATE TEMP TABLE jobs(key TEXT PRIMARY KEY,query TEXT,wave INTEGER,status TEXT)")
    db.execute("""CREATE TEMP TABLE pending_pages(
        key TEXT,pos INTEGER,reply INTEGER,needs TEXT,PRIMARY KEY(key,pos))""")
    db.execute("CREATE INDEX temp.needed ON pending_pages(needs,key)")
    db.execute("CREATE TEMP TABLE cuts(id INTEGER PRIMARY KEY)")
    db.execute("CREATE TEMP TABLE blocked_jobs(key TEXT PRIMARY KEY, original TEXT, query TEXT)")
    db.execute("INSERT INTO jobs SELECT DISTINCT key,query,0,'new' FROM subscriptions")
    if engine:
        db.commit()

    def key_for(request):
        return digest(canonical([cfg["version"], cfg["id"], cfg["submission"], request, flow.tree]))

    def save():
        if engine:
            db.commit()

    if not engine:
        db.execute("DROP TABLE IF EXISTS temp.expected_pad")
        db.execute(
            "CREATE TEMP TABLE expected_pad(key TEXT PRIMARY KEY, query TEXT, node INTEGER, reply TEXT)"
        )

    def subscribe(key, query, subscriber):
        node = flow.accepted(subscriber)["node"]
        request_id = key.removeprefix("ground/") + "/" + str(subscriber)
        if not engine:
            db.execute("INSERT INTO expected_pad VALUES(?,?,?,NULL)", (request_id, query, node))
            return
        cursor = db.execute(
            "INSERT OR IGNORE INTO pad(key,question,source) VALUES(?,?,?)",
            (request_id, query, flow.root),
        )
        if cursor.rowcount:
            db.execute(
                "INSERT INTO waits VALUES(?,?,?)", (node, -cursor.lastrowid, cursor.lastrowid)
            )

    for item in db.execute(
        "SELECT key,query,subscriber FROM subscriptions ORDER BY query,subscriber"
    ):
        subscribe(*item)
    save()

    def answer(key, query, subscriber):
        point = subscriber
        pages = db.execute(
            "SELECT position,seq FROM ev_pages WHERE key=? ORDER BY position", (key,)
        )
        while batch := list(islice(pages, batch_size(cfg))):
            note = "Request: " + query
            if (
                cfg.get("compact_requests")
                and point == subscriber
                and flow.accepted(point)["output"] == query
            ):
                note = ""
            elif (
                cfg.get("revision", 0) >= 6
                and point != subscriber
                and len(note.encode()) > cfg["context"] * cfg["fraction"] // 2
            ):
                # The initial checkpoint contains the full command. Later calls
                # fold its answer with more responses to that same command.
                note = f"Continue request #{subscriber}."
            result = flow.step(
                "continue",
                note,
                parents=[point, *(r for _, r in batch)],
                spec=RESUME,
                goal=task(cfg),
            )
            require(not REQUEST.fullmatch(result), "Unexpected request in a checkpoint")
            point = flow.seq
            for position, reply in batch:
                flow.put("ev_messages", key, subscriber, reply, position)
        require(point != subscriber, "Missing scratchpad response")
        request_id = key.removeprefix("ground/") + "/" + str(subscriber)
        if not engine:
            require(
                db.execute(
                    "UPDATE expected_pad SET reply=? WHERE key=? AND reply IS NULL",
                    (flow.accepted(point)["output"], request_id),
                ).rowcount,
                "Unexpected scratch reply",
            )
        else:
            with engine.change():
                require(
                    db.execute(
                        "UPDATE pad SET reply=? WHERE key=? AND reply IS NULL",
                        (flow.accepted(point)["output"], request_id),
                    ).rowcount,
                    "Missing subscription or duplicate reply",
                )
        return point

    def admit():
        """Reprice outstanding work, including partial runs, at each barrier."""
        if not engine:
            return
        price = 0
        width = batch_size(cfg)
        for key, query, status in db.execute("SELECT key,query,status FROM jobs ORDER BY query"):
            engine.permit()
            if status == "new":
                cmd, arg = query.split(" ", 1)
                pages = max(1, sum(1 for _ in scope(flow, cmd, arg)))
                price += pages
            elif status == "grounding":
                pages = sum(1 for _ in eligible(flow, query))
                price += 2 * pages
            else:
                table = "ev_pages" if status == "done" else "pending_pages"
                pages = db.execute(f"SELECT count(*) FROM {table} WHERE key=?", (key,)).fetchone()[
                    0
                ]
            subscribers = db.execute(
                "SELECT count(*) FROM subscriptions WHERE key=?", (key,)
            ).fetchone()[0]
            helpers = db.execute(
                """SELECT count(*) FROM pending_pages p JOIN jobs j ON p.key=j.key
                WHERE p.needs=? AND j.status='waiting'""",
                (key,),
            ).fetchone()[0]
            price += (
                (subscribers + helpers) * ((pages + width - 1) // width) + subscribers + helpers
            )
        authorize(flow, flow.seq, price)

    # New demands are admitted only after the preceding wave is sealed.
    wave = 0
    while db.execute("SELECT 1 FROM jobs WHERE status='new'").fetchone():
        admit()
        for key, query in db.execute(
            "SELECT key,query FROM jobs WHERE wave=? ORDER BY query", (wave,)
        ):
            cmd, arg = query.split(" ", 1)
            require(arg.strip(), "Empty scratchpad query")
            count = 0
            for ids, refs in scope(flow, cmd, arg):
                count += 1
                reply = flow.step(
                    "respond", "Request: " + query, ids, refs, spec=FOLLOW, goal=task(cfg)
                )
                child = None
                if REQUEST.fullmatch(reply):
                    child = key_for(reply)
                    subscribe(child, reply, flow.seq)
                    db.execute(
                        "INSERT OR IGNORE INTO jobs VALUES(?,?,?,'new')", (child, reply, wave + 1)
                    )
                db.execute(
                    "INSERT INTO pending_pages VALUES(?,?,?,?)", (key, count, flow.seq, child)
                )
                save()
            if not count:
                reply = flow.step(
                    "respond",
                    "Unavailable in the complete index: " + query,
                    spec=ANSWER,
                    goal=task(cfg),
                )
                require(not REQUEST.fullmatch(reply), "Unexpected request for an absent find")
                db.execute("INSERT INTO pending_pages VALUES(?,1,?,NULL)", (key, flow.seq))
            db.execute("UPDATE jobs SET status='waiting' WHERE key=?", (key,))
            save()
        wave += 1
    # The last sealed wave can add subscribers to an existing job.
    admit()

    while db.execute("SELECT 1 FROM jobs WHERE status='waiting'").fetchone():
        ready = db.execute("""SELECT key FROM jobs j WHERE status='waiting' AND NOT EXISTS(
            SELECT 1 FROM pending_pages p JOIN jobs c ON c.key=p.needs
            WHERE p.key=j.key AND c.status<>'done') ORDER BY query LIMIT 1""").fetchone()
        if ready:
            key = ready[0]
            for pos, reply, child in db.execute(
                "SELECT pos,reply,needs FROM pending_pages WHERE key=? ORDER BY pos", (key,)
            ):
                if child:
                    demand = flow.accepted(reply)
                    page = json.loads(demand["request"])
                    returned = answer(child, demand["output"], reply)
                    parent_query = db.execute(
                        "SELECT query FROM jobs WHERE key=?", (key,)
                    ).fetchone()[0]
                    flow.step(
                        "continue",
                        "Resume original request: "
                        + parent_query
                        + "\nUse the returned finding to answer the original request.",
                        page["sources"],
                        [*page["parents"], returned],
                        spec=RESUME,
                        goal=task(cfg),
                    )
                    reply = flow.seq
                flow.put("ev_pages", key, pos, reply)
            db.execute("UPDATE jobs SET status='done' WHERE key=?", (key,))
            save()
            continue
        # No leaf is ready. Find a strongly connected component, including
        # cycles created by separate branches sharing the same pending job.
        db.execute("DELETE FROM blocked_jobs")
        db.execute("DELETE FROM cuts")
        # Price one seed at a time. A failed seed leaves the graph intact.
        # Prefer the earliest discovery. A different member can still ground
        # a cycle when the first member has no direct support.
        db.execute("""WITH RECURSIVE links(a,b) AS (
            SELECT p.key,p.needs FROM pending_pages p JOIN jobs j ON j.key=p.key
            WHERE j.status='waiting' AND p.needs IS NOT NULL
            UNION SELECT l.a,p.needs FROM links l JOIN pending_pages p ON p.key=l.b
            JOIN jobs j ON j.key=p.key WHERE j.status='waiting' AND p.needs IS NOT NULL)
            INSERT INTO cuts SELECT p.rowid
              FROM pending_pages p JOIN jobs j ON j.key=p.key JOIN jobs c ON c.key=p.needs
              JOIN links l ON l.a=c.key AND l.b=j.key
              WHERE j.status='waiting' AND c.status='waiting'""")
        db.execute("""INSERT INTO blocked_jobs SELECT DISTINCT 'ground/'||j.key,j.key,j.query
            FROM pending_pages p JOIN jobs j ON p.needs=j.key WHERE p.rowid IN cuts""")
        require(db.execute("SELECT 1 FROM blocked_jobs").fetchone(), "Missing dependency")
        save()
        for key, original, query in db.execute("""SELECT b.key,b.original,b.query
            FROM blocked_jobs b JOIN jobs j ON j.key=b.original
            WHERE NOT EXISTS(SELECT 1 FROM jobs t WHERE t.key=b.key)
            ORDER BY j.wave,b.query"""):
            db.execute("INSERT INTO jobs VALUES(?,?,-1,'grounding')", (key, query))
            db.execute(
                "UPDATE pending_pages SET needs=? WHERE needs=? AND rowid IN cuts", (key, original)
            )
            # When redirecting all incoming references to an internal job,
            # preserve its eventual reply by subscribing the planner too.
            detached = not db.execute(
                """SELECT 1 FROM pending_pages WHERE needs=?
                UNION ALL SELECT 1 FROM subscriptions WHERE key=?""",
                (original, original),
            ).fetchone()
            if detached:
                db.execute("INSERT INTO subscriptions VALUES(?,?,?)", (original, planned, query))
            save()
            admit()
            grounded = False
            for pos, (ids, _) in enumerate(eligible(flow, query), 1):
                reply = flow.step("ground", "Request: " + query, ids, spec=GROUND, goal=task(cfg))
                finding = flow.seq
                verdict = flow.step(
                    "ground_check",
                    "Request: " + query,
                    ids,
                    [finding],
                    spec=GROUND_CHECK,
                    goal=task(cfg),
                )
                from .ledger import nonanswer
                from .evidence import note_issue
                from .adjudication import command

                issue = (
                    note_issue(reply[6:]) if cfg.get("revision", 0) >= 15 else nonanswer(reply[6:])
                )
                if (
                    reply != "NONE"
                    and verdict == "YES"
                    and (cfg.get("revision", 0) < 21 or not command(reply[6:]))
                    and any(flow.original(i).strip() for i in ids)
                    and (
                        cfg.get("revision", 0) < 12
                        or not issue
                        or any(reply[6:] == flow.original(i).strip() for i in ids)
                    )
                ):
                    grounded = True
                    flow.put("ev_pages", key, pos, finding)
            if grounded:
                if detached:
                    subscribe(original, query, planned)
                db.execute("UPDATE jobs SET status='done' WHERE key=?", (key,))
                save()
                break
            db.execute("UPDATE jobs SET status='failed' WHERE key=?", (key,))
            db.execute("UPDATE pending_pages SET needs=? WHERE needs=?", (original, key))
            if detached:
                db.execute(
                    "DELETE FROM subscriptions WHERE key=? AND subscriber=?", (original, planned)
                )
            save()
        else:
            for key, query in db.execute("SELECT original,query FROM blocked_jobs ORDER BY query"):
                for (subscriber,) in db.execute(
                    "SELECT reply FROM pending_pages WHERE needs=? ORDER BY reply", (key,)
                ):
                    flow.issue("cycle", query, [key], [subscriber], "unresolved")
            flow.complete()
            return flow.seq, None

    for key, subscriber, query in db.execute(
        "SELECT key,subscriber,query FROM subscriptions ORDER BY query,subscriber"
    ):
        checkpoint = answer(key, query, subscriber)
        flow.step(
            "continue",
            "Integrate this branch with the task plan.",
            parents=[planned, checkpoint],
            spec=RESUME,
            goal=task(cfg),
        )
        planned = flow.seq
    return planned, flow.accepted(planned)["output"]
