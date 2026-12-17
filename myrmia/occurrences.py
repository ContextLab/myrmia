"""Versioned source occurrences and typed candidates.

A posting is only a hint. The original, its scope, the predicate signature
and the accepted checking turn are all required for a binding.
"""

from dataclasses import dataclass, asdict
import json
import re

from .delivery import canonical, digest
from .instances import source
from .native import require

TABLES = ("ev_occurrences", "ev_candidates")
SCHEMA = """
CREATE TABLE ev_occurrences(unit INTEGER PRIMARY KEY,occurrence TEXT UNIQUE NOT NULL,
 file INTEGER,start INTEGER,end INTEGER,hash TEXT,reader INTEGER,extraction TEXT);
CREATE TABLE ev_candidates(id INTEGER PRIMARY KEY,unit INTEGER,occurrence TEXT,
 subject TEXT,predicate TEXT,object TEXT,scope TEXT,polarity INTEGER,producer TEXT,
 state TEXT,details TEXT);
CREATE INDEX ev_candidates_subject ON ev_candidates(scope,subject,predicate,id);
CREATE INDEX ev_candidates_object ON ev_candidates(scope,object,predicate,id);
CREATE INDEX ev_candidates_unit ON ev_candidates(unit,id);
"""


@dataclass(frozen=True)
class Signature:
    subject: str
    object: str
    wording: str
    denial: str
    inverse: str = ""
    exclusive: bool = False
    unique_inverse: bool = False


# The word "author" designates a possible writer, not a sole writer.
REGISTRY = {
    "work": Signature("person", "work", "wrote", "did not write", "author"),
    "birthplace": Signature("person", "city", "was born in", "was not born in", exclusive=True),
    "country": Signature("city", "country", "belongs to", "does not belong to", exclusive=True),
    "height": Signature("person", "length", "has height", "does not have height", exclusive=True),
    "parent": Signature("person", "person", "has parent", "does not have parent", "child"),
    "director": Signature("work", "person", "was directed by", "was not directed by"),
    "owner": Signature("work", "person", "is owned by", "is not owned by"),
}
TYPES = {s.subject for s in REGISTRY.values()} | {s.object for s in REGISTRY.values()} - {"length"}
SCOPE = r"\[([\w-]+)/([\w-]+)/([\w-]+)\] "
TOKEN = r"([a-z]+)\[([\w#](?:[\w# '.-]{0,78}[\w#'.-])?)\]"
REF = re.compile(TOKEN)
UNITS = {"m": 100, "cm": 1, "km": 100000}


def schema():
    return digest(canonical([1, {k: asdict(v) for k, v in REGISTRY.items()}, UNITS, TOKEN, SCOPE]))


def pin(reader):
    scheduler = getattr(reader, "_correctness_scheduler", "ordinary")
    require(
        scheduler == "ordinary" or (scheduler == "linked" and hasattr(reader, "native_factory")),
        "Linked scheduling is reserved for correctness checks",
    )
    return dict(schema=schema(), scheduler=scheduler)


def check(cfg):
    require(
        cfg["schema"] == schema() and cfg["scheduler"] in ("ordinary", "linked"),
        "Changed relationship schema",
    )


def measure(value):
    # Plain nonnegative decimal lengths. Scale as integers, with no rounding.
    m = re.fullmatch(r"([0-9]{1,24})(?:\.([0-9]{1,24}))? (m|cm|km)", value)
    if not m:
        return None
    frac = m[2] or ""
    size = int(m[1] + frac) * UNITS[m[3]]
    scale = 10 ** len(frac)
    n, r = divmod(size, scale)
    return str(n) + (f".{r:0{len(frac)}d}".rstrip("0") if r else "") + " cm"


def signature(name):
    for k, rule in REGISTRY.items():
        if name == k:
            return k, rule, False
        if rule.inverse and name == rule.inverse:
            return k, rule, True
    return None


def split_outside(text, word):
    """Operators are tokens between identifiers, never part of a name."""
    start = 0
    for m in re.finditer(TOKEN + "|" + re.escape(word), text):
        if m[1] is None:
            yield text[start : m.start()]
            start = m.end()
    yield text[start:]


def query(goal):
    """Explicit scope/instant/edition and a conjunction of alternative property paths."""
    found = re.fullmatch(SCOPE + r"What is (.+)\?", goal)
    if not found:
        # A scoped question with a malformed body stays in the checked
        # protocol instead of entering free-form answer generation.
        if prefix := re.match(SCOPE, goal):
            return prefix.groups(), ()
        return None
    groups = []
    for clause in split_outside(found[4], " and "):
        alternatives = []
        for path in split_outside(clause, " or "):
            steps = []
            while m := re.match(r"the ([a-z]+) of ", path):
                steps.append(m[1])
                path = path[m.end() :]
            if not steps or not REF.fullmatch(path):
                # An incomplete scoped request must not fall through to a
                # less restrictive solver.
                return found.groups()[:3], ()
            alternatives.append((path, tuple(reversed(steps))))
        groups.append(tuple(alternatives))
    return found.groups()[:3], tuple(groups)


def type_state(term, expected):
    m = REF.fullmatch(term)
    if not m:
        return "unresolved_identity"
    if m[1] in ("unknown", "she", "he", "it", "they"):
        return "unresolved_type"
    return "candidate" if m[1] == expected else "type"


def parts(text):
    """One scoped assertion per line. No prefix matching on incomplete records."""
    m = re.fullmatch(SCOPE + r"(.+)", text.removesuffix("."))
    if not m:
        return
    scope = "/".join(m.groups()[:3])
    body = m[4]
    if body.endswith(" is identified"):
        s = body.removesuffix(" is identified")
        sm = REF.fullmatch(s)
        state = "candidate" if sm and sm[1] in TYPES else "type"
        return s, "identity", s, scope, 1, state
    terms = list(split_outside(body, " aliases "))
    if len(terms) == 2:
        s, obj = terms
        a, b = REF.fullmatch(s), REF.fullmatch(obj)
        valid = a and b and a[1] == b[1] and a[1] in TYPES
        unresolved = any(t and t[1] in ("unknown", "she", "he", "they", "it") for t in (a, b))
        return (
            s,
            "alias",
            obj,
            scope,
            1,
            "candidate" if valid else "unresolved_type" if unresolved else "type",
        )
    for k, rule in REGISTRY.items():
        for sign, verb in ((1, rule.wording), (-1, rule.denial)):
            terms = list(split_outside(body, " " + verb + " "))
            if len(terms) != 2:
                continue
            s, obj = terms
            first = type_state(s, rule.subject)
            if rule.object == "length":
                second = "candidate" if measure(obj) else "quantity"
            else:
                second = type_state(obj, rule.object)
            state = next((x for x in (first, second) if x != "candidate"), "candidate")
            return s, k, obj, scope, sign, state
    return body, "open", "", scope, 1, "unsupported"


def local_spans(text, start):
    offsets = []
    for i, m in enumerate(REF.finditer(text)):
        left = start + len(text[: m.start()].encode())
        right = left + len(m[0].encode())
        offsets.append([i, left, right, m[0], m[1], m[2]])
    return offsets


def index(db, cfg, *, verify=False, permit=lambda: None):
    if cfg.get("revision", 0) < 22:
        return
    check(cfg)
    seen = {t: 0 for t in TABLES}

    def put(table, *data):
        seen[table] += 1
        if verify:
            pk = "unit" if table == "ev_occurrences" else "id"
            stored = db.execute(f"SELECT * FROM {table} WHERE {pk}=?", (data[0],)).fetchone()
            require(stored and tuple(stored) == data, "Stale or missing " + table)
        else:
            db.execute(f"INSERT INTO {table} VALUES(" + ",".join("?" * len(data)) + ")", data)

    for u in db.execute(
        """SELECT u.*,n.receipt,n.summary,f.size FROM ev_units u JOIN nodes n ON u.node=n.id
           JOIN files f ON f.id=u.file ORDER BY u.id"""
    ):
        permit()
        uid = u["id"]
        raw = source(db, u["file"], u["start"], u["end"])
        require(digest(raw) == u["hash"], "Changed occurrence bytes")
        key = digest(
            canonical([cfg["id"], cfg["submission"], u["file"], u["start"], u["end"], u["hash"]])
        )
        reader = json.loads(u["receipt"])["seq"]

        def candidate(s, p, o, scope, sign, producer, state, details):
            put(
                "ev_candidates",
                seen["ev_candidates"] + 1,
                uid,
                key,
                s,
                p,
                o,
                scope,
                sign,
                producer,
                state,
                canonical(details).decode(),
            )

        count = seen["ev_candidates"]
        start = u["start"]
        before = u["start"] > 0 and source(db, u["file"], u["start"] - 1, u["start"]) not in (
            b"\r",
            b"\n",
        )
        after = u["end"] < u["size"] and source(db, u["file"], u["end"], u["end"] + 1) not in (
            b"\r",
            b"\n",
        )
        for line in raw.decode().splitlines(keepends=True):
            text = line.strip()
            pos = start + len(line[: len(line) - len(line.lstrip())].encode())
            end = pos + len(text.encode())
            first = start == u["start"]
            start += len(line.encode())
            if (first and before) or (
                after and start == u["end"] and not line.endswith(("\n", "\r"))
            ):
                if text and ("[" in text or "]" in text):
                    candidate(
                        "",
                        "fragment",
                        "",
                        "",
                        1,
                        "original-v1",
                        "incomplete",
                        dict(start=pos, end=end, mentions=local_spans(text, pos)),
                    )
                continue
            parsed = parts(text)
            if not parsed and (REF.search(text) or re.match(r"(?i:he|she|it|they) ", text)):
                # An explicit ID without a full scope is a possible rival,
                # but cannot authorize a typed positive or a conflict.
                loose = parts("[unknown/unknown/unknown] " + text)
                if loose:
                    s, p, o, _, sign, _ = loose
                    parsed = s, p, o, "", sign, "unresolved_scope"
            if parsed:
                s, p, o, scope, sign, state = parsed
                candidate(
                    s,
                    p,
                    o,
                    scope,
                    sign,
                    "original-v1",
                    state,
                    dict(
                        start=pos,
                        end=end,
                        mentions=local_spans(text, pos),
                        direction="forward",
                    ),
                )
        for r in db.execute("SELECT * FROM ev_relations WHERE unit=? ORDER BY id", (uid,)):
            candidate(
                r["subject"],
                r["predicate"],
                r["object"],
                r["scope"],
                r["polarity"],
                "parser-v1",
                "proposal",
                dict(relation=r["id"]),
            )
        from .evidence import initial_refs

        if u["summary"] != "NONE":
            ids = [
                x[0]
                for x in db.execute(
                    "SELECT id FROM ev_units WHERE node=? ORDER BY id", (u["node"],)
                )
            ]
            if ids.index(uid) + 1 in initial_refs(
                cfg, u["summary"], len(ids), db=db, node=u["node"]
            ):
                candidate("", "open", "", "", 1, "reader-v1", "proposal", dict(seq=reader))
        status = (
            "proposed" if count != seen["ev_candidates"] else ("empty" if not raw else "unparsed")
        )
        put("ev_occurrences", uid, key, u["file"], u["start"], u["end"], u["hash"], reader, status)
        if not verify and uid % 128 == 0:
            db.commit()
    if verify:
        for t, n in seen.items():
            require(db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] == n, "Extra " + t)
    else:
        db.commit()


def postings(db, scope, subject, predicate, reverse):
    col = "object" if reverse else "subject"
    return (
        row[0]
        for row in db.execute(
            f"""SELECT id FROM ev_candidates WHERE scope=? AND {col}=? AND predicate=? AND producer='original-v1' ORDER BY id""",
            (scope, subject, predicate),
        )
    )


def matches(db, scope, subject, predicate, reverse):
    """Validate the posting list against a different access path.

    Never let one stale, missing or repeated handle suppress a competitor.
    Only an exact complete match can use the fast lookup, otherwise discard
    the entire list and recover by scanning the immutable occurrence journal.
    """
    from itertools import zip_longest

    col = "object" if reverse else "subject"
    args = (scope, subject, predicate)

    def scan():
        return db.execute(
            f"""SELECT * FROM ev_candidates NOT INDEXED WHERE scope=? AND {col}=?
            AND predicate=? AND producer='original-v1' ORDER BY id""",
            args,
        )

    expected = (r["id"] for r in scan())
    hints = postings(db, *args, reverse)
    if not all(
        type(given) is int and given == want for given, want in zip_longest(hints, expected)
    ):
        yield from scan()
        return
    yield from db.execute(
        f"""SELECT * FROM ev_candidates WHERE scope=? AND {col}=?
        AND predicate=? AND producer='original-v1' ORDER BY id""",
        args,
    )


def schedule_paths(db, q, permit):
    """Rotate exact subject-to-property leads before lexical discovery.

    This agenda has no checked facts. Its only consumer orders the full
    search. Delay a successor until its predecessor has been offered and
    retain duplicate originals. Cyclic aliases introduce no new task.
    """
    conditions, groups = q
    scope = "/".join(conditions)
    db.execute(
        "CREATE TEMP TABLE IF NOT EXISTS leads(id INTEGER PRIMARY KEY,agenda INTEGER,step INTEGER,term TEXT,UNIQUE(agenda,step,term))"
    )
    db.execute(
        "CREATE TEMP TABLE IF NOT EXISTS offers(id INTEGER PRIMARY KEY,agenda INTEGER,unit INTEGER UNIQUE)"
    )
    db.execute("DELETE FROM leads")
    db.execute("DELETE FROM offers")
    paths = [item for group in groups for item in group]
    for i, (root, steps) in enumerate(paths):
        db.execute("INSERT INTO leads(agenda,step,term) VALUES(?,0,?)", (i, root))
    cursor = 0
    while row := db.execute(
        "SELECT * FROM leads WHERE id>? ORDER BY id LIMIT 1", (cursor,)
    ).fetchone():
        permit()
        cursor, i, step, term = row
        steps = paths[i][1]
        rule = signature(steps[step])
        if not rule:
            continue
        key, _, reverse = rule
        for pred, back in ((key, reverse), ("alias", False)):
            for r in matches(db, scope, term, pred, back):
                db.execute("INSERT OR IGNORE INTO offers(agenda,unit) VALUES(?,?)", (i, r["unit"]))
                depth = step + int(pred != "alias")
                if depth < len(steps) and r["polarity"] == 1 and r["state"] == "candidate":
                    db.execute(
                        "INSERT OR IGNORE INTO leads(agenda,step,term) VALUES(?,?,?)",
                        (i, depth, r["subject" if back else "object"]),
                    )
    yield from (
        r[0]
        for r in db.execute("""SELECT unit FROM offers
        ORDER BY row_number() OVER(PARTITION BY agenda ORDER BY id),agenda""")
    )


def ordered(db, cfg, goal, priority, permit=lambda: None):
    """Prioritize missing links in waves, then use every remaining original.

    Priority is expendable. Neither eligibility nor scope rests on this table.
    """
    if cfg.get("scheduler") != "linked" or cfg["format"] != "answer":
        yield from priority
        return
    from .frontier import entities
    from .evidence import keywords

    db.execute("CREATE TEMP TABLE IF NOT EXISTS wave_queue(term TEXT PRIMARY KEY,depth INTEGER)")
    db.execute(
        "CREATE TEMP TABLE IF NOT EXISTS wave_units(unit INTEGER PRIMARY KEY,depth INTEGER,slot INTEGER,term TEXT)"
    )
    db.execute(
        "CREATE TEMP TABLE IF NOT EXISTS wave_terms(term TEXT,unit INTEGER,PRIMARY KEY(term,unit))"
    )
    db.execute("CREATE INDEX IF NOT EXISTS temp.unit_wave ON wave_terms(unit,term)")
    for t in ("wave_queue", "wave_units", "wave_terms"):
        db.execute("DELETE FROM " + t)

    def labels(text):
        return set(entities(text)) | {x[0] for x in REF.finditer(text)}

    q = query(goal)
    seeds = labels(goal)
    if q:
        yield from schedule_paths(db, q, permit)
        seeds = {root for group in q[1] for root, _ in group}
    for u in db.execute("SELECT * FROM ev_units ORDER BY id"):
        permit()
        text = source(db, u["file"], u["start"], u["end"]).decode()
        keys = labels(text)
        for row in db.execute(
            "SELECT predicate,subject,object FROM ev_candidates WHERE unit=? ORDER BY id",
            (u["id"],),
        ):
            keys.update(labels(row[1] + " " + row[2]))
            if not q and row[0] in keywords(goal):
                seeds.add("property:" + row[0])
                keys.add("property:" + row[0])
        db.executemany(
            "INSERT OR IGNORE INTO wave_terms VALUES(?,?)",
            ((name, u["id"]) for name in sorted(keys)),
        )
    db.executemany("INSERT INTO wave_queue VALUES(?,0)", ((k,) for k in sorted(seeds)))
    depth = 0
    while db.execute("SELECT 1 FROM wave_queue WHERE depth=?", (depth,)).fetchone():
        permit()
        db.execute(
            """INSERT OR IGNORE INTO wave_units
            SELECT unit,depth,row_number() OVER(PARTITION BY term ORDER BY unit),term
            FROM wave_queue JOIN wave_terms USING(term) WHERE depth=?
            ORDER BY 3,term,unit""",
            (depth,),
        )
        db.execute(
            """INSERT OR IGNORE INTO wave_queue SELECT t.term,? FROM wave_terms t
            JOIN wave_units u USING(unit) WHERE u.depth=?""",
            (depth + 1, depth),
        )
        depth += 1

    def offered(uid):
        return q and db.execute("SELECT 1 FROM offers WHERE unit=?", (uid,)).fetchone()

    for row in db.execute("SELECT unit FROM wave_units ORDER BY slot,depth,term,unit"):
        if not offered(row[0]):
            yield row[0]
    for uid in priority:
        if (
            not offered(uid)
            and not db.execute("SELECT 1 FROM wave_units WHERE unit=?", (uid,)).fetchone()
        ):
            yield uid


def reconstruct_order(db, cfg, question, root):
    """Rebuild ordering from checked term postings and the sealed tree."""
    from .evidence import topic, words

    db.execute("CREATE TEMP TABLE IF NOT EXISTS replay_terms(term TEXT PRIMARY KEY)")
    db.execute("DELETE FROM replay_terms")
    db.executemany(
        "INSERT INTO replay_terms VALUES(?)", ((t,) for t in words(topic(question) + " " + root))
    )
    priority = (
        r[0]
        for r in db.execute("""SELECT u.id FROM ev_units u LEFT JOIN
        (SELECT unit,count(*) score FROM ev_terms JOIN replay_terms USING(term) GROUP BY unit)
        ON u.id=unit ORDER BY COALESCE(score,0) DESC,u.id""")
    )
    yield from ordered(db, cfg, question, priority)
