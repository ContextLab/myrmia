"""Deterministic, barriered expansion of task terms and named dependencies.

A frontier contains *all* matching mentions. The queue lives on disk and
rank only affects which hypotheses are tested first. Strongly connected
groups converge as a set. Repeated origins retain their own units.
"""

import hashlib
import json
import re
import unicodedata

from .delivery import canonical, digest
from .instances import source
from .native import require

NAMES = re.compile(
    r"\b[A-ZÀ-Þ][\w'-]+(?:\s+(?:of\s+|de\s+)?[A-ZÀ-Þ][\w'-]+)*\b|\d{3,}(?:[-./]\d+)*"
)
COMMON = set(
    "this that the they there whose who when what why how which was are article part book chapter section source document page she him her his its under class".split()
)


def entities(t):
    for match in NAMES.finditer(unicodedata.normalize("NFKC", t)):
        name = " ".join(match[0].casefold().split())
        if name not in COMMON and len(name) > 2:
            yield name
            if " " in name:
                for bit in name.split():
                    if len(bit) > 3 and bit not in COMMON:
                        yield bit


def identity(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().strip('" .').split())


def expand(db, cfg, order, question, before, engine=None, *, preview=False):
    """Derive the plan from the original request AND every proposal.

    Each wave seals all discoveries before it contributes keys to the next.
    Term rows attach evidence to questions, never a positive support verdict.
    """
    from .evidence import selected, parse, keywords, words

    if preview:
        db.execute("CREATE TEMP TABLE cost_terms(term TEXT, unit INTEGER, PRIMARY KEY(term,unit))")

    for t in ("agenda", "ground", "active_mentions", "bindings", "aliases"):
        db.execute("DROP TABLE IF EXISTS temp." + t)
    db.execute("CREATE TEMP TABLE agenda(key TEXT PRIMARY KEY,wave INTEGER)")
    db.execute("CREATE TEMP TABLE ground(unit INTEGER PRIMARY KEY,wave INTEGER,origin TEXT)")
    db.execute("CREATE TEMP TABLE active_mentions(key TEXT,unit INTEGER,PRIMARY KEY(key,unit))")
    db.execute("CREATE INDEX temp.reverse_mentions ON active_mentions(unit,key)")
    db.execute(
        "CREATE TEMP TABLE bindings(rel INTEGER PRIMARY KEY,unit INTEGER,subject TEXT,predicate TEXT)"
    )
    db.execute("CREATE INDEX temp.binding_info ON bindings(subject,predicate)")
    db.execute("CREATE TEMP TABLE aliases(key TEXT,rel INTEGER,PRIMARY KEY(key,rel))")
    db.executemany(
        "INSERT OR IGNORE INTO agenda VALUES(?,0)",
        ((t,) for t in sorted(keywords(question) | set(entities(question)))),
    )
    for unit in db.execute("SELECT * FROM ev_units ORDER BY id"):
        if engine and unit["id"] % 64 == 1:
            engine.permit()
        raw = source(db, unit["file"], unit["start"], unit["end"]).decode()
        if preview:
            db.executemany(
                "INSERT INTO cost_terms VALUES(?,?)", ((word, unit["id"]) for word in words(raw))
            )
        db.executemany(
            "INSERT OR IGNORE INTO active_mentions VALUES(?,?)",
            ((name, unit["id"]) for name in entities(raw)),
        )
    for r in db.execute(
        """SELECT seq,role,output,request FROM ev_turns WHERE state='accepted' AND seq>0 AND seq<?
        AND role IN ('read','merge','write','search','plan','continue','respond') ORDER BY seq""",
        (before,),
    ):
        q = json.loads(r["request"])
        if r["role"] in ("read", "search"):
            choices = (
                selected(r["output"], len(q["sources"]))
                if r["role"] == "search"
                else parse(r["output"], len(q["sources"]))[1]
            )
            for i in choices:
                db.execute(
                    "INSERT OR IGNORE INTO ground VALUES(?,0,?)", (q["sources"][i - 1], r["role"])
                )
        db.executemany(
            "INSERT OR IGNORE INTO agenda VALUES(?,0)", ((x,) for x in entities(r["output"]))
        )
    db.execute("INSERT OR IGNORE INTO ground SELECT uid,0,'explicit' FROM reachable")
    version = digest(canonical([cfg["submission"], order, question]))
    wave = 0
    while True:
        if engine:
            engine.permit()
        db.execute(
            f"""INSERT OR IGNORE INTO ground SELECT unit,?,'task term'
            FROM {"cost_terms" if preview else "ev_terms"} JOIN agenda ON key=term WHERE wave=?""",
            (wave, wave),
        )
        db.execute(
            """INSERT OR IGNORE INTO ground SELECT unit,?,'entity'
            FROM active_mentions JOIN agenda USING(key) WHERE wave=?""",
            (wave, wave),
        )
        db.execute(
            """INSERT OR IGNORE INTO agenda SELECT key,? FROM active_mentions
            JOIN ground USING(unit) WHERE wave=?""",
            (wave + 1, wave),
        )
        if preview:
            # Reuse the full traversal without sealing hypothetical rounds.
            if not db.execute("SELECT 1 FROM ground WHERE wave=? LIMIT 1", (wave,)).fetchone():
                break
            wave += 1
            continue
        h = hashlib.sha256(version.encode())
        count = 0
        for row in db.execute(
            """SELECT g.unit,u.hash,g.origin FROM ground g JOIN ev_units u ON u.id=g.unit
            WHERE g.wave=? ORDER BY g.unit""",
            (wave,),
        ):
            h.update(canonical(list(row)))
            count += 1
        new = h.hexdigest() if count else version
        record = (order, wave, version, new, count, before - 1)
        if engine:
            db.execute("INSERT INTO ev_rounds VALUES(?,?,?,?,?,?)", record)
            db.execute(
                """INSERT INTO ev_frontier SELECT ?,unit,wave,origin FROM ground WHERE wave=?""",
                (order, wave),
            )
            db.execute(
                """INSERT OR IGNORE INTO pool SELECT unit,origin FROM ground WHERE wave=?""",
                (wave,),
            )
            db.commit()
        else:
            r = db.execute(
                "SELECT * FROM ev_rounds WHERE goal=? AND wave=?", (order, wave)
            ).fetchone()
            require(r and tuple(r) == record, "Changed semantic barrier")
            require(
                not db.execute(
                    """SELECT unit,origin FROM ground WHERE wave=? EXCEPT
               SELECT unit,origin FROM ev_frontier WHERE goal=? AND wave=?""",
                    (wave, order, wave),
                ).fetchone(),
                "Dropped dependency",
            )
        if new == version:
            break
        version = new
        wave += 1
    if not preview:
        require(
            db.execute("SELECT COUNT(*) FROM ev_rounds WHERE goal=?", (order,)).fetchone()[0]
            == wave + 1
            and db.execute("SELECT COUNT(*) FROM ev_frontier WHERE goal=?", (order,)).fetchone()[0]
            == db.execute("SELECT COUNT(*) FROM ground").fetchone()[0],
            "Surplus inquiry records",
        )
    for row in db.execute(
        "SELECT r.* FROM ev_relations r JOIN ground g ON r.unit=g.unit ORDER BY r.id"
    ):
        name = identity(row["subject"])
        clean = re.sub(r"^\[[\w.-]+\]\s*", "", name)
        if not clean:
            continue
        pred = re.sub("^(is|are|was|were)$", "be", row["predicate"])
        db.execute("INSERT INTO bindings VALUES(?,?,?,?)", (row["id"], row["unit"], clean, pred))
        keys = {clean}
        if len(clean.split()) > 1:
            bits = [x for x in clean.split() if x not in COMMON and len(x) > 3]
            if bits:
                keys.add(bits[-1])
        db.executemany("INSERT INTO aliases VALUES(?,?)", ((k, row["id"]) for k in sorted(keys)))
    if engine and not preview:
        db.commit()
    return version


def rivals(db):
    """All overlapping alias groups, including candidates on different pages."""
    return db.execute("""WITH related(x,y) AS (
        SELECT DISTINCT a.rel,b.rel FROM aliases a JOIN aliases b ON a.key=b.key AND a.rel<b.rel)
        SELECT a.id,b.id,a.unit,b.unit,l.subject,a.predicate,a.object,b.object,a.polarity,b.polarity,
           a.scope,b.scope,r.subject,b.predicate,a.subject,b.subject FROM related
        JOIN ev_relations a ON a.id=x JOIN ev_relations b ON b.id=y
        JOIN bindings l ON l.rel=x JOIN bindings r ON r.rel=y
        WHERE l.predicate=r.predicate AND a.unit<>b.unit AND
           (a.object<>b.object OR a.polarity<>b.polarity)
        ORDER BY x,y""")
