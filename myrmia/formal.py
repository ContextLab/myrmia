"""Control-plane binding and independent numeric translation for the Lean checker.

The caller first authenticates the original journal, prefill and tokenizer
observations, base policy, renderer, current controller anchor and authorization.
No certificate can replace those checks. The controller MACs the exact returned
record separately from the frozen prefix, and verifies that MAC before validate.
"""

import hashlib
import html
import unicodedata
import json
from pathlib import Path
import re

from . import lean, ledger
from .delivery import canonical, digest
from .instances import source, manifest as submitted_manifest
from .native import checksum, require

MODES = ("compiled", "kernel")
ASSURANCES = tuple(f"{prop}-{mode}" for prop in lean.THEOREMS for mode in MODES)
TRUST = (
    "Trust the local controller, anchor, receipt issuer, tokenizer, cryptography, "
    "strict decoder, policy translation, rendering, storage and publication. "
    "Structural verification does not establish model attention or truth."
)
MAX_TURNS = 16384
MAX_FIELDS = 65536
LABELS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef"


def build():
    root = Path(__file__).parent
    return digest(
        canonical(
            [
                (name, checksum(root / name))
                for name in (
                    "formal.py",
                    "formal_export.py",
                    "formal_replay.py",
                    "lean.py",
                    "Ownership.lean",
                    "ledger.py",
                    "adjudication.py",
                    "answer_fields.py",
                    "measurements.py",
                    "measurement_scope.py",
                    "scope.py",
                    "wordnet-modifiers.txt",
                    "given-names.txt",
                    "evidence.py",
                    "evidence_views.py",
                    "board.py",
                    "static/complete.js",
                    "static/complete.html",
                    "static/tree.js",
                    "static/app.js",
                    "static/views.js",
                    "static/markdown-it.min.js",
                    "native.py",
                    "native_worker.py",
                    "relations.py",
                    "quantities.py",
                    "admission.py",
                    "instances.py",
                    "reports.py",
                    "scratch.py",
                    "inquiry.py",
                    "frontier.py",
                    "delivery.py",
                )
            ]
        )
    )


def pin(assurance, fmt):
    """Offline preview. No discovery, installation, subprocess or model access."""
    require(fmt in ("answer", "report"), "Formal checks require an answer or report")
    if assurance in (None, "replay"):
        return dict(assurance="replay", format=fmt)
    require(assurance in ASSURANCES, "Formal assurance unsupported. No fallback was selected.")
    prop, mode = assurance.split("-")
    require(fmt == "answer" or prop != "diagnostic", "Formal diagnostics require an answer task")
    return dict(
        assurance=assurance,
        format=fmt,
        property=prop,
        mode=mode,
        theorem="Myrmia." + lean.THEOREMS[prop][3],
        version=lean.VERSION,
        checker=build(),
        specification="myrmia-structural-v1",
    )


def strict(raw):
    def collect(pairs):
        result = {}
        for k, v in pairs:
            require(k not in result, "Duplicate record key")
            result[k] = v
        return result

    def reject(_):
        raise ValueError("Invalid numeric record")

    return json.loads(raw, object_pairs_hook=collect, parse_constant=reject)


def commitment(db, answer, diagnostic):
    if diagnostic is not None:
        require(answer is None, "Diagnostic includes an answer")
        if isinstance(diagnostic, str):
            value = strict(diagnostic)
            require(canonical(value).decode() == diagnostic, "Noncanonical diagnostic")
        else:
            value = diagnostic
        return digest(canonical(value))
    if answer is not None:
        return digest(answer.encode())
    h = hashlib.sha256()
    for i, part in enumerate(ledger.render_pages(db)):
        if i:
            h.update(b"\n\n")
        h.update(part.encode())
    return h.hexdigest()


def rendered(db):
    h = hashlib.sha256()
    for i, page in enumerate(_pages(db)):
        if i:
            h.update(b"\n\n")
        h.update(page)
    return h.hexdigest()


def _pages(db):
    cfg = strict(db.execute("SELECT config FROM run").fetchone()[0])
    current = cfg["version"] == ledger.VERSION

    def label(value):
        text = "".join(ch if ch.isprintable() else " " for ch in value)
        if current:
            text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        if cfg.get("revision", 0) >= 6:
            for marker in ("#", chr(96), "~", "\\"):
                text = text.replace(marker, f"&#{ord(marker)};")
        return text.replace("[", "&#91;").replace("]", "&#93;") if current else text

    count = 0
    for i, decision, body in db.execute("SELECT * FROM ev_results ORDER BY id"):
        count += 1
        require(i == count, "Missing rendered assertion")
        page = bytearray()
        if current:
            title = db.execute("SELECT title FROM ev_sections WHERE start=?", (i,)).fetchone()
            if title:
                page.extend(("## " + label(title[0]) + "\n\n").encode())
        if cfg.get("revision", 0) >= 6:
            body = label(body)
        page.extend(body.encode() + b"\n\nSources")
        row = db.execute("SELECT sources FROM ev_decisions WHERE id=?", (decision,)).fetchone()
        require(row and strict(row[0]), "No rendered citation")
        for uid in strict(row[0]):
            ordinal, name, start, end = db.execute(
                "SELECT file+1,name,start,end FROM ev_units u JOIN files f ON u.file=f.id WHERE u.id=?",
                (uid,),
            ).fetchone()
            page.extend(f"\n- {ordinal}. {label(name)} · bytes [{start}, {end})".encode())
        yield bytes(page)
    require(count, "Missing rendered output")


def sidecar(db, cfg, diagnostic, verification=None):
    """Independently derive the public JSON before adding its signed verification."""
    prefix = b"{"
    if verification is not None:
        prefix += b'"verification": ' + json.dumps(verification).encode() + b", "
    if diagnostic is not None:
        payload = dict(
            id=cfg["id"],
            status="unresolved",
            assurance=cfg["assurance"],
            diagnostic=strict(diagnostic),
        )
        return digest(prefix + json.dumps(payload, indent=2)[1:].encode())
    header = dict(
        id=cfg["id"],
        version=cfg["version"],
        goal=cfg["goal"],
        format=cfg["format"],
        assurance=cfg["assurance"],
        input=cfg["submission"],
    )
    h = hashlib.sha256(prefix + json.dumps(header)[1:-1].encode() + b', "assertions": [')
    size = 0
    full = hashlib.sha256()
    for n, data in enumerate(_pages(db), 1):
        if n > 1:
            h.update(b",")
            full.update(b"\n\n")
            size += 2
        full.update(data)
        decision, body = db.execute(
            "SELECT decision,body FROM ev_results WHERE id=?", (n,)
        ).fetchone()
        refs = strict(
            db.execute("SELECT sources FROM ev_decisions WHERE id=?", (decision,)).fetchone()[0]
        )
        sources = [
            dict(
                db.execute(
                    """SELECT u.id,node,file,start,end,u.hash,f.name
                              FROM ev_units u JOIN files f ON f.id=u.file WHERE u.id=?""",
                    (uid,),
                ).fetchone()
            )
            for uid in refs
        ]
        item = dict(id=n, decision=decision, body=body, sources=sources)
        section = db.execute(
            "SELECT id,title,start,end FROM ev_sections WHERE start<=? ORDER BY start DESC LIMIT 1",
            (n,),
        ).fetchone()
        if section:
            item["section"] = dict(section)
        item.update(start=size, end=size + len(data), sha256=digest(data))
        size += len(data)
        h.update(json.dumps(item).encode())
    h.update(f'], "bytes": {size}, "sha256": "{full.hexdigest()}"}}\n'.encode())
    return h.hexdigest()


def binding(db, cfg, anchor, answer, diagnostic):
    requested = pin(cfg["assurance"], cfg["format"])
    require(cfg.get("formal") == requested, "Formal policy or checker changed")
    require(
        isinstance(anchor, str) and re.fullmatch("[0-9a-f]{64}", anchor),
        "Invalid controller snapshot",
    )
    candidate = commitment(db, answer, diagnostic)
    if requested["assurance"] == "replay":
        return dict(requested, anchor=anchor, candidate=candidate)
    require(cfg.get("native_worker") is True, "Formal publication requires the native worker")
    identity = db.execute("SELECT identity FROM ev_meta").fetchone()[0]
    require(identity and re.fullmatch("[0-9a-f]{64}", identity), "Unrecognized formal backend")
    prop, mode = requested["property"], requested["mode"]
    require(
        (diagnostic is not None) == (prop == "diagnostic"),
        "Outcome differs from requested formal property",
    )
    label = {
        "closure": "Delivery and support closure",
        "delivery": "Delivery",
        "diagnostic": "Diagnostic delivery and blocker",
    }[prop]
    suffix = (
        " proof checked by the Lean kernel"
        if mode == "kernel"
        else " checked by the compiled Lean checker"
    )
    return dict(
        requested,
        anchor=anchor,
        candidate=candidate,
        backend=identity,
        label=label + suffix,
        trust=TRUST
        + (
            " The compiled mode also trusts the compiler and runtime." if mode == "compiled" else ""
        ),
    )


def check(db, cfg, anchor, answer, diagnostic, *, controller_key):
    record = binding(db, cfg, anchor, answer, diagnostic)
    if record["assurance"] == "replay":
        return record
    prop, mode = record["property"], record["mode"]
    from .formal_export import frozen

    with frozen(db, cfg, anchor, answer, diagnostic, controller_key) as (copy, journal):
        value = project(copy, cfg, record, diagnostic)
        result = lean.verify_specialization(prop, mode, value)
        result["journal"] = journal
    return dict(record, certificate=digest(canonical(value)), **result)


def validate(db, cfg, anchor, answer, diagnostic, result):
    """Recompute the evidence and exact specialization bound to the authenticated record."""
    expected = binding(db, cfg, anchor, answer, diagnostic)
    if expected["assurance"] != "replay":
        value = project(db, cfg, expected, diagnostic)
        script = lean.specialization(expected["property"], expected["mode"], value)
        code = Path(lean.__file__).with_name("Ownership.lean").read_text() + script
        version = result.get("toolchain", "")
        require(version.startswith("Lean (version " + lean.VERSION + ","), "Changed Lean version")
        from .formal_export import journal_hash

        expected.update(
            journal=journal_hash(db, cfg, anchor, answer, diagnostic),
            certificate=digest(canonical(value)),
            proof=digest(code.encode()),
            toolchain=version,
        )
    require(result == expected, "Formal verification binding changed")


def hash_int(text):
    return int(digest(text.encode()), 16)


def handles(raw, ids):
    """Parse exactly the ordered, local one-character grammar. No producer parser."""
    if raw == "NONE":
        return []
    require(len(ids) <= len(LABELS), "Local handle overflow")
    labels = raw.split(",")
    require(
        labels and all(len(x) == 1 and x in LABELS[: len(ids)] for x in labels),
        "Invalid local reference",
    )
    offsets = [LABELS.index(x) for x in labels]
    require(offsets == sorted(set(offsets)), "Repeated or reordered local reference")
    return [ids[i] for i in offsets]


def claim(raw, ids):
    if raw == "NONE":
        return "", []
    match = re.fullmatch(r"([^|\n\r]+) \| ([A-Za-z](?:,[A-Za-z])*)", raw)
    require(match and match[1].strip(), "Invalid proposal grammar")
    return match[1].strip(), handles(match[2], ids)


def turn(db, seq):
    row = db.execute(
        "SELECT role,request,output FROM ev_turns WHERE seq=? AND state='accepted'", (seq,)
    ).fetchone()
    require(row, "Missing formal turn")
    req = strict(row["request"])
    require(req["role"] == row["role"] and req["seq"] == seq, "Mismatched formal turn")
    return req, row["output"]


def seq(node):
    return strict(node["receipt"])["seq"]


def original(db, uid):
    u = db.execute("SELECT * FROM ev_units WHERE id=?", (uid,)).fetchone()
    require(u, "Missing assignment")
    data = source(db, u["file"], u["start"], u["end"])
    require(digest(data) == u["hash"], "Assignment digest changed")
    return data.decode()


def frame(db, node, children):
    current = seq(node)
    req, reply = turn(db, current)
    leaf = node["role"] == "read"
    require(
        req["role"] == node["role"] and req["node"] == node["id"] and reply == node["summary"],
        "Wrong finding origin",
    )
    if leaf:
        planned = [
            r[0]
            for r in db.execute("SELECT id FROM ev_units WHERE node=? ORDER BY id", (node["id"],))
        ]
        require(not children and len(planned) <= len(LABELS), "Invalid read fanout")
        name = db.execute("SELECT name FROM files WHERE id=?", (node["file"],)).fetchone()[0]
        pieces = [
            f"[{LABELS[j]}] Document {node['file'] + 1} {json.dumps(name, ensure_ascii=False)}\n"
            + original(db, uid)
            for j, uid in enumerate(planned)
        ]
        if not re.fullmatch(r"(?:FIND|ASK|NOTE) [^\n\r|]{1,64}", reply):
            claim(reply, planned)
    else:
        require(node["role"] in ("merge", "write"), "Unknown tree role")
        planned = [seq(child) for child in children]
        pieces = [f"Note {child['id']}\n{turn(db, seq(child))[1]}" for child in children]
    kind = "source" if leaf else "input"
    edges = [
        tuple(r)
        for r in db.execute(
            "SELECT pos,producer FROM ev_edges WHERE consumer=? AND kind=? ORDER BY pos",
            (current, kind),
        )
    ]
    consumed = req["sources" if leaf else "parents"]
    require(edges == list(enumerate(consumed)), "Missing, reused or reordered input slot")
    # Include the label bytes. Empty source and NONE responses occupy distinct slots.
    text = req["text"].encode()
    start = len(req["text"][: req["begin"]].encode())
    stop = len(req["text"][: req["end"]].encode())
    require(text[start:stop] == "\n".join(pieces).encode(), "Wrong prompt slot contents")
    expected, observed, positions = [], [], []
    for piece in pieces:
        end = start + len(piece.encode())
        positions.append((start, end))
        expected.append(hash_int(piece))
        observed.append(int(digest(text[start:end]), 16))
        start = end + 1
    return (current, leaf, planned, consumed, expected, observed, positions)


def transfer(db, record, render_hash):
    require(
        db.execute("SELECT count(*) FROM ev_turns").fetchone()[0] <= MAX_TURNS,
        "Formal replay exceeds the turn budget",
    )
    require(
        db.execute("SELECT count(*) FROM ev_edges").fetchone()[0] <= MAX_FIELDS,
        "Formal replay exceeds the edge budget",
    )
    records, manifest = [], []
    for f in db.execute("SELECT id,size FROM files ORDER BY id"):
        rows = db.execute(
            "SELECT id,start,end FROM ev_units WHERE file=? ORDER BY start", (f["id"],)
        ).fetchall()
        manifest.append((f["id"], f["size"]))
        records.append((*manifest[-1], [(a, b) for _, a, b in rows], [i for i, _, _ in rows]))
    root = db.execute("SELECT root FROM run").fetchone()[0]
    frames, seen, stack = [], set(), [root]
    while stack:
        current = stack.pop()
        require(current not in seen, "Cyclic or shared ownership assignment")
        seen.add(current)
        node = db.execute("SELECT * FROM nodes WHERE id=?", (current,)).fetchone()
        require(node, "Missing tree node")
        children = list(db.execute("SELECT * FROM nodes WHERE parent=? ORDER BY id", (current,)))
        frames.append(frame(db, node, children))
        stack.extend(child["id"] for child in reversed(children))
    inventory = [
        r[0]
        for r in db.execute(
            "SELECT seq FROM ev_turns WHERE state='accepted' AND role IN ('read','write','merge')"
        )
    ]
    require(
        sorted(inventory) == sorted(t[0] for t in frames)
        and len(seen) == db.execute("SELECT count(*) FROM nodes").fetchone()[0],
        "Orphan or duplicate tree branch",
    )
    seal = int(record["anchor"], 16)
    cfg = strict(db.execute("SELECT config FROM run").fetchone()[0])
    anchor = int(cfg["submission"], 16)
    return (
        seal,
        anchor,
        int(submitted_manifest(db), 16),
        int(record["candidate"], 16),
        int(render_hash, 16),
        manifest,
        records,
        frames[0][0],
        frames,
        [t[0] for t in frames],
        history(db, cfg),
    )


def project(db, cfg, record, diagnostic=None):
    """Unsafe in isolation. Only the anchored controller may authorize publication."""
    if record["property"] == "diagnostic":
        return project_diagnostic(
            db, cfg, record, strict(diagnostic) if isinstance(diagnostic, str) else diagnostic
        )
    journal = transfer(db, record, rendered(db))
    answer = project_answer(db, cfg, journal)
    return project_support(db, answer) if record["property"] == "closure" else answer


def inventory(db, cfg):
    if cfg.get("sections"):
        parts = list(db.execute("SELECT id,start,end FROM ev_sections ORDER BY id"))
        require(len(parts) == cfg["sections"], "Incomplete report sections")
        count = 0
        for i, (index, a, b) in enumerate(parts, 1):
            require(index == i and a == count + 1 and a <= b, "Incomplete section stream")
            count = b
        return list(range(1, count + 1))
    if cfg["format"] == "report":
        outlines = list(
            db.execute("SELECT output FROM ev_turns WHERE role='outline' AND state='accepted'")
        )
        require(len(outlines) == 1, "Missing or repeated report outline")
        titles = [t.strip() for t in outlines[0][0].split("|")]
        require(all(titles) and len(set(titles)) == len(titles), "Invalid report inventory")
        return list(range(1, len(titles) + 1))
    return [1]


def payload_words(body):
    """Count prose after removing the controller's labels, links and formatting."""
    text = unicodedata.normalize("NFKC", html.unescape(body)).strip()
    if not text.isprintable() or re.match(r"^#{1,6}(?:\s|$)", text):
        return []
    # Strip a list marker only when it stands alone or precedes whitespace.
    # A bare integer or a decimal can itself be a substantive answer.
    text = re.sub(r"^(?:\s*(?:[>*+-]|\d{1,9}[.)])(?:\s+|$))+", "", text)
    text = re.sub(r"<!--.*?-->|<[^>]*>|!?\[[^\]]*\](?:\([^)]*\))?", " ", text)
    text = re.sub(r"\bhttps?://\S+|\bbytes\s*\[\s*\d+\s*,\s*\d+\s*\)", " ", text, flags=re.I)
    text = re.sub(
        r"\b(?:sources?|citations?|references?|section|document|answer|report)\b"
        r"(?:\s*#?\s*\d+)?\s*:?",
        " ",
        text,
        flags=re.I,
    )
    return re.findall(r"[^\W_]+", text)


def project_answer(db, cfg, journal):
    required = inventory(db, cfg)
    assertions = []
    for index, decision, body in db.execute("SELECT id,decision,body FROM ev_results ORDER BY id"):
        req, raw = turn(db, decision)
        require(
            req["role"] in ("answer", "conclude", "section") and req["parents"],
            "Missing assertion handoff",
        )
        d = db.execute("SELECT * FROM ev_decisions WHERE id=?", (decision,)).fetchone()
        require(d and d["state"] == "SUPPORTED", "Missing assertion support")
        if req["role"] == "answer":
            text, _ = claim(raw, req["sources"] or req["parents"][1:])
        else:
            text = raw.strip()
        require(text == d["claim"], "Changed writer output")
        words = payload_words(body) if ledger.substantive(body) else []
        assertions.append(
            (
                decision,
                index,
                req["parents"][0],
                hash_int(text),
                hash_int(body),
                len(words),
                strict(d["sources"]),
            )
        )
    review = []
    for row in db.execute(
        "SELECT request FROM ev_turns WHERE role='coverage' AND state='accepted' ORDER BY seq"
    ):
        review.extend(strict(row[0])["parents"])
    if cfg.get("sections"):
        review = [req["parents"][-1] for _, req, _ in selected_rows(db, {"report_check"})]
    elif not review:
        for row in db.execute(
            "SELECT request FROM ev_turns WHERE role='review' AND state='accepted' ORDER BY seq"
        ):
            review.extend(strict(row[0])["parents"][:1])
    return (journal, required, review, assertions)


def vertex(db, d):
    from .evidence import bridge, precise

    i = d["id"]
    req, raw = turn(db, i)
    j = int(d["reason"])
    test, verdict = turn(db, j)
    cited = strict(d["sources"])
    if req["role"] in ("answer", "derive"):
        visible = req["sources"] or req["parents"][int(req["role"] == "answer") :]
        text, chosen = claim(raw, visible)
        require(text == d["claim"], "Changed proposition")
        sources, premises = (chosen, []) if req["sources"] else ([], chosen)
        if sources and req["role"] == "answer":
            cfg = strict(db.execute("SELECT config FROM run").fetchone()[0])
            sources = bridge(
                d["question"],
                visible,
                sources,
                lambda uid: original(db, uid),
                named_links=precise(cfg),
                cfg=cfg,
            )
    else:
        require(req["role"] in ("conclude", "section"), "Unknown formal derivation")
        sources, premises = req["sources"], req["parents"][1:]
    require(test["role"] in ("support", "inference", "entails"), "Not a support check")
    if premises:
        citations = []
        for p in premises:
            row = db.execute(
                "SELECT sources FROM ev_decisions WHERE id=? AND state='SUPPORTED'", (p,)
            ).fetchone()
            require(row, "Unclosed conjunctive premise")
            citations.extend(strict(row[0]))
        require(cited == list(dict.fromkeys(citations)), "Wrong transitive citations")
    if req["role"] == "answer":
        from .measurements import audit

        cfg = strict(db.execute("SELECT config FROM run").fetchone()[0])
        from . import answer_fields

        if answer_fields.constrained(cfg):
            require(answer_fields.layout(cfg, d["claim"]), "Invalid field layout")
        fields = audit(db, cfg, d["claim"], cited)
        require(all(f["status"] == "bound" for f in fields.values()), "Unbound measurement")
        if cfg.get("revision", 0) >= 27 and cfg["format"] == "answer":
            from .adjudication import inquiry_question

            require(
                test["question"]
                == inquiry_question(cfg, d["question"]) + "\nClaim to test: " + d["claim"],
                "Changed decision question",
            )
            # Check the exact field records at the projection boundary too.
            # Journal replay independently rebuilds the writer revision.
            actual = [
                tuple(r)
                for r in db.execute(
                    "SELECT question,revision,status FROM ev_obligations WHERE kind='measurement' AND turn=? ORDER BY id",
                    (j,),
                )
            ]
            if fields or actual or answer_fields.constrained(cfg):
                writers = db.execute(
                    "SELECT revision FROM ev_obligations WHERE kind='answer' AND turn=?", (i,)
                ).fetchall()
                require(len(writers) == 1, "Missing writer revision")
                expected = [
                    (f"Field {k + 1}", digest(canonical([writers[0][0], k, v])), v["status"])
                    for k, v in fields.items()
                ]
                require(actual == expected, "Changed field receipt")
                # A standalone projection cannot trust the stored writer
                # revision. Rebuild its question, predecessors and receipts
                # from the original transcript, including failed retries.
                from . import inquiry

                inquiry.history(db, cfg, verify=True)
    return (
        i,
        j,
        verdict == "SUPPORTED",
        sources,
        test["sources"],
        premises,
        test["parents"],
        cited,
    )


def challenge(db, writer):
    scan, rivals, dismissed = [], [], []
    for row in db.execute(
        """SELECT seq,request,role,output FROM ev_turns WHERE state='accepted'
        AND role IN ('challenge','compare') AND seq>? ORDER BY seq""",
        (writer,),
    ):
        req = strict(row["request"])
        if req["parents"][:1] != [writer]:
            continue
        if row["role"] == "challenge":
            scan.extend(req["sources"])
            if handles(row["output"], req["sources"]):
                rivals.append(row["seq"])
        elif row["output"] in ("COMPATIBLE", "NO"):
            origin = req["parents"][1]
            query, reply = turn(db, origin)
            require(
                query["parents"] == [writer] and handles(reply, query["sources"]) == req["sources"],
                "Changed challenge evidence",
            )
            dismissed.append(origin)
    return (writer, scan, rivals, dismissed)


def project_support(db, answer):
    cfg = strict(db.execute("SELECT config FROM run").fetchone()[0])
    if cfg.get("sections"):
        return report_support(db, cfg, answer)
    if db.execute("SELECT 1 FROM ev_turns WHERE role='conclude' AND state='accepted'").fetchone():
        return typed_support(db, answer)
    proposals, dispositions, accepted, reviews, passed = [], [], [], [], []
    for row in db.execute(
        """SELECT seq,role,output,request FROM ev_turns WHERE state='accepted'
        AND role IN ('answer','derive','coverage','conclude','section') ORDER BY seq"""
    ):
        if row["role"] == "coverage":
            reviews.extend(strict(row["request"])["parents"])
            from . import answer_fields

            passed.append(answer_fields.approved(db, cfg, row["output"]))
        elif row["output"] != "NONE":
            proposals.append(row["seq"])
    for d in db.execute("SELECT * FROM ev_decisions ORDER BY id"):
        dispositions.append(d["id"])
        if d["state"] == "SUPPORTED":
            accepted.append(vertex(db, d))
    challenges = [challenge(db, w) for w in answer[2]]
    pending, obsolete = [], []
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='ev_obligations'").fetchone():
        pending = [
            r[0]
            for r in db.execute(
                """SELECT o.id FROM ev_obligations o
                WHERE o.status IN ('open','pending','unresolved') OR
                (o.kind='goal' AND COALESCE(
                   (SELECT r.state FROM ev_revisions r WHERE r.issue=o.id
                    ORDER BY r.id DESC LIMIT 1), 'missing') <> 'closed')
                ORDER BY o.id"""
            )
        ]
        obsolete = [
            r[0]
            for r in db.execute(
                """SELECT DISTINCT o.turn FROM ev_revisions r
                JOIN ev_obligations o ON r.issue=o.id
                JOIN ev_decisions d ON o.turn=d.id
                WHERE r.state='invalidated' AND d.state='SUPPORTED'
                ORDER BY o.turn"""
            )
        ]
    return (
        answer,
        proposals,
        dispositions,
        accepted,
        challenges,
        reviews,
        bool(passed) and all(passed),
        False,
        pending,
        obsolete,
    )


def selected_rows(db, roles):
    for r in db.execute(
        "SELECT seq,role,request,output FROM ev_turns WHERE state='accepted' ORDER BY seq"
    ):
        if r["role"] in roles:
            yield r["seq"], strict(r["request"]), r["output"]


def inquiry(db):
    """Only source slots in the exhaustive mandatory search earn credit."""
    return sorted(uid for _, req, _ in selected_rows(db, {"search"}) for uid in req["sources"])


def typed_checks(db):
    """Resolve local letters, exactly one binding per hop and the selected terminal."""
    from . import relations

    cfg = strict(db.execute("SELECT config FROM run").fetchone()[0])
    selection = relations.select(db, cfg)
    require(selection, "Missing typed investigation")
    require(not relations.split_record(db), "Unresolved source boundary")
    kind, current = selection
    checks, choices = {}, {}
    previous, terminal, visible = [], None, []
    roles = {"choose", "binding", "entails", "advance", "conclude"}
    for i, req, reply in selected_rows(db, roles):
        role, parents, sources = req["role"], req["parents"], req["sources"]
        if role == "conclude":
            if kind == "constraint":
                attribute, rules = current
                require(
                    relations.full_choice(db, relations.task(cfg), rules), "Incomplete choice set"
                )
                definitions = [
                    r
                    for r in db.execute(
                        "SELECT * FROM ev_relations WHERE predicate=?", ("value " + attribute,)
                    )
                    if relations.applicant(relations.task(cfg), r["subject"], rules)
                ]
                positive = {r["object"] for r in definitions if r["polarity"] > 0}
                require(
                    len(positive) == 1
                    and len({r["subject"].casefold() for r in definitions}) == 1
                    and not any(r["scope"] for r in definitions)
                    and not relations.conflicting_values(definitions),
                    "Unbound or conflicting eligibility subject",
                )
                eligible = {r["subject"] for r in rules}
                for rule in rules:
                    require(not rule["scope"] and rule["polarity"] > 0, "Ambiguous requirement")
                    if rule["object"] not in positive:
                        eligible = {
                            name
                            for name in eligible
                            if name.casefold() != rule["subject"].casefold()
                        }
                require(eligible == {reply.strip()}, "Unmet conjunctive requirement")
                require(
                    not db.execute(
                        "SELECT 1 FROM ev_obligations WHERE kind='comparison' AND question=? AND status='excluded'",
                        (reply.strip(),),
                    ).fetchone(),
                    "Excluded winner",
                )
            if kind == "path":
                require(
                    terminal
                    and terminal == reply.strip()
                    and sources == visible
                    and parents[1:] == [i - 2, i - 1]
                    and previous == [i - 1],
                    "Wrong terminal selection",
                )
            continue
        if kind != "path":
            require(role in ("binding", "entails") and reply == "YES", "Unaccepted relation check")
            checks[i] = req
            continue
        require(terminal is None, "Unexpected relation after terminal")
        if role == "choose":
            visible = sources
            require(
                1 < len(visible) <= 3
                and len(set(visible)) == len(visible)
                and len(reply) == 1
                and reply in "ABC"[: len(visible)],
                "Invalid relation choice",
            )
            require(parents == previous, "Missing previous choice")
            selected = visible[ord(reply) - ord("A")]
            match, verdict = turn(db, i + 1)
            require(
                match["role"] == "binding"
                and verdict == "YES"
                and match["parents"] == [i]
                and match["sources"] == [selected],
                "Unendorsed local choice",
            )
            choices[i] = reply
            checks[i] = dict(req, sources=[selected], binding=i + 1)
        elif role == "binding":
            require(
                reply == "YES"
                and len(sources) == 1
                and parents == ([i - 1] if i - 1 in choices else previous),
                "Invalid relation binding",
            )
            require(
                db.execute(
                    """SELECT 1 FROM ev_relations WHERE unit=? AND subject=?
                   AND predicate IN ('map','terminal')""",
                    (sources[0], current),
                ).fetchone(),
                "Selected original does not match current key",
            )
            if not choices:
                visible = sources
            checks[i] = req
        else:
            require(
                role == "advance"
                and not sources
                and i - 1 in checks
                and checks[i - 1]["role"] == "binding",
                "Unbound relation advance",
            )
            if parents and parents[0] in choices:
                choice = parents[0]
                require(
                    parents == [choice, choice + 1]
                    and i == choice + 2
                    and reply == choices.pop(choice),
                    "Wrong relation advance",
                )
            else:
                require(
                    not choices and reply == "NEXT" and parents == previous + [i - 1],
                    "Unknown relation advance",
                )
            options = list(
                db.execute(
                    """SELECT DISTINCT predicate,object FROM ev_relations
                   WHERE subject=? AND predicate IN ('map','terminal') LIMIT 2""",
                    (current,),
                )
            )
            require(len(options) == 1, "Unresolved relation alternative")
            predicate, current = options[0]
            if predicate == "terminal":
                terminal = current
            previous = [i]
            checks[i] = req
    require(not choices, "Incomplete relation choice")
    return checks


def typed_support(db, answer):
    """Rebuild the checked, conjunctive obligation graph for a typed conclusion."""
    from . import relations

    relations.index(db, verify=True)
    cfg = strict(db.execute("SELECT config FROM run").fetchone()[0])
    require(not ledger.numbered_dependencies(db, cfg["goal"], 1), "Unresolved mandatory reference")

    if (selection := relations.select(db, cfg)) and selection[0] == "constraint":
        require(not relations.circular_conditions(db), "Circular eligibility prerequisites")
    checks = typed_checks(db)
    accepted, citations = [], {}
    for i, req in checks.items():
        selected = req["sources"]
        parents = [] if selected else req["parents"]
        require(all(p in citations for p in req["parents"]), "Unknown intermediate premise")
        citations[i] = selected or list(dict.fromkeys(u for p in parents for u in citations[p]))
        accepted.append(
            (
                i,
                req.get("binding", i),
                True,
                selected,
                req["sources"],
                parents,
                parents,
                citations[i],
            )
        )
    proposals = [i for i, _, _ in selected_rows(db, {"conclude"})]
    require(len(proposals) == 1 and len(answer[3]) == 1, "Ambiguous conclusion")
    writer = proposals[0]
    recorded = db.execute(
        """SELECT r.parents, o.turn FROM ev_revisions r JOIN ev_obligations o ON o.id=r.issue
        WHERE o.kind='publication' AND o.status='closed'"""
    ).fetchall()
    require(len(recorded) == 1, "Missing publication obligation")
    credited = strict(recorded[0][0])
    verified = recorded[0][1]
    req, verdict = turn(db, verified)
    require(
        req["role"] == "review" and req["parents"][:2] == [writer, credited[-1]],
        "Missing task review",
    )
    if checks[credited[-1]]["role"] == "advance":
        require(req["sources"] == checks[credited[-2]]["sources"], "Wrong terminal review")
    rival = req["parents"][-1]
    task, result = turn(db, rival)
    require(
        task["role"] == "rival"
        and task["parents"] == [writer, credited[-1]]
        and writer < rival < verified,
        "Missing rival review",
    )
    decisions = list(db.execute("SELECT id,sources FROM ev_decisions ORDER BY id"))
    require(len(decisions) == 1, "Unexpected relation decision")
    cited = strict(decisions[0][1])
    require(
        cited == list(dict.fromkeys(u for i in credited for u in citations[i])),
        "Unaccounted relation citations",
    )
    checked_ids = [i for i, r in checks.items() if r["role"] != "choose"]
    accepted.append((writer, verified, verdict == "YES", [], [], credited, checked_ids, cited))
    pending = [
        r[0]
        for r in db.execute(
            "SELECT id FROM ev_obligations WHERE status NOT IN ('closed','checked','matched','excluded')"
        )
    ]
    challenge_row = (writer, inquiry(db), [rival], [rival] if result == "ONE" else [])
    return (
        answer,
        proposals,
        [r[0] for r in decisions],
        accepted,
        [challenge_row],
        req["parents"][:1],
        verdict == "YES",
        False,
        pending,
        [],
    )


def project_diagnostic(db, cfg, record, d):
    from . import relations

    fields = {"code", "question", "dependency", "spans", "checks", "review"}
    require(
        isinstance(d, dict) and set(d) in (fields, fields | {"kind", "number"}),
        "Unknown diagnostic field or unsupported diagnostic",
    )
    require(
        d["code"] in ("missing_dependency", "disputed")
        and all(type(d[k]) is int and d[k] > 0 for k in ("question", "dependency", "review"))
        and all(
            type(d[k]) is list and all(type(v) is int and v > 0 for v in d[k])
            for k in ("spans", "checks")
        ),
        "Invalid diagnostic projection",
    )
    if "kind" in d:
        require(
            d["kind"] in ("section", "part", "chapter", "article", "clause", "appendix")
            and type(d["number"]) is int
            and 0 <= d["number"] < 10**18,
            "Invalid numbered diagnostic",
        )
    relations.index(db, verify=True)
    issue = db.execute(
        """SELECT o.*,r.parents FROM ev_obligations o JOIN ev_revisions r ON o.id=r.issue
        WHERE o.kind='diagnostic' AND o.status='blocked' AND o.id=?""",
        (d["dependency"],),
    ).fetchone()
    require(
        issue and issue["turn"] == d["review"] and strict(issue["parents"]) == d["checks"],
        "Unbound diagnostic issue",
    )
    request, outcome = turn(db, issue["turn"])
    require(
        request["role"] == "diagnose"
        and request["sources"] == d["spans"][-2:]
        and request["parents"][1:] == d["checks"][-2:]
        and outcome in ("GAP", "CONFLICT"),
        "No current diagnostic decision",
    )
    subject = issue["question"]
    if "kind" in d:
        checked = {i: req for i, req, reply in selected_rows(db, {"binding"}) if reply == "YES"}
    else:
        checked = typed_checks(db)
    supported = [i for i in d["checks"] if i in checked]
    grounds = {u for i in supported for u in checked[i]["sources"]}
    require(set(d["spans"]) <= grounds, "Unchecked blocker source")
    dependencies, found, incompatible = [], [], []
    selection = relations.select(db, cfg)
    require(selection, "No admissible typed investigation")
    require(not relations.split_record(db), "Unresolved source boundary")
    kind, inputs = selection
    if kind == "constraint":
        require(relations.full_choice(db, relations.task(cfg), inputs[1]), "Incomplete choice set")
    if kind == "path" and "kind" not in d:
        cur, visited = inputs, set()
        while cur not in visited:
            visited.add(cur)
            facts = list(
                db.execute(
                    """SELECT predicate,object,unit FROM ev_relations
                WHERE subject=? AND predicate IN ('map','terminal') ORDER BY id""",
                    (cur,),
                )
            )
            options = {(k, v) for k, v, _ in facts}
            if cur == subject:
                dependencies.append(issue["id"])
                if options:
                    found.append(issue["id"])
                if len(options) > 1 and {u for _, _, u in facts} <= grounds:
                    witnesses = request["sources"]
                    require(
                        len(witnesses) == 2
                        and any(
                            u == witnesses[0] and v == witnesses[1] and (k, a) != (other_kind, b)
                            for k, a, u in facts
                            for other_kind, b, v in facts
                        ),
                        "Conflict review omitted competing alternatives",
                    )
                    incompatible = supported
                break
            require(len(options) == 1, "Earlier unresolved alternative")
            predicate, cur = next(iter(options))
            require(predicate == "map", "A terminal path already exists")
    elif "kind" in d:
        expected = d["kind"] + " " + str(d["number"])
        require(subject == expected, "Wrong numbered blocker")
        gap = ledger.numbered_dependencies(db, cfg["goal"], 1)
        if kind == "constraint":
            require(not relations.circular_conditions(db), "Circular eligibility prerequisites")
        if (
            gap
            and gap["spans"] == d["spans"]
            and gap["kind"] == d["kind"]
            and gap["number"] == d["number"]
        ):
            dependencies.append(issue["id"])
    elif kind == "comparison":
        from .quantities import comparable

        dimension, _, operands = inputs
        names = [name for name in operands if subject == name + " " + dimension]
        require(len(names) == 1, "Unknown comparison operand")
        rows = db.execute(
            "SELECT * FROM ev_relations WHERE subject=? AND predicate=? ORDER BY id",
            (names[0], dimension),
        )
        dependencies.append(issue["id"])
        ranges = {row["unit"]: comparable(row) for row in rows}
        if ranges:
            found.append(issue["id"])
        if outcome == "CONFLICT":
            cited = d["spans"]
            require(
                len(cited) == 2
                and len(supported) == 2
                and all(
                    uid in ranges
                    and checked[check]["role"] == "binding"
                    and checked[check]["sources"] == [uid]
                    for uid, check in zip(cited, supported, strict=True)
                ),
                "Wrong comparison witnesses",
            )
            (lo1, hi1), (lo2, hi2) = (ranges[u] for u in cited)
            require(hi1 < lo2 or hi2 < lo1, "Compatible comparison witnesses")
            incompatible = supported
    else:
        attribute, rules = inputs
        require(subject == attribute, "Unsupported diagnostic scope")
        definitions = [
            r
            for r in db.execute(
                "SELECT * FROM ev_relations WHERE predicate=? ORDER BY id", ("value " + attribute,)
            )
            if relations.applicant(relations.task(cfg), r["subject"], rules)
        ]
        dependencies.append(issue["id"])
        if definitions:
            found.append(issue["id"])
        if outcome == "CONFLICT":
            pair = relations.conflicting_values(definitions)
            require(
                pair
                and not any(r["scope"] for r in definitions)
                and len({r["subject"].casefold() for r in definitions}) == 1
                and d["spans"] == [r["unit"] for r in pair]
                and len(set(d["spans"])) == 2
                and len(supported) == 2
                and all(
                    checked[i]["role"] == "binding" and checked[i]["sources"] == [u]
                    for i, u in zip(supported, d["spans"], strict=True)
                ),
                "Unproven conflicting requirements",
            )
            incompatible = supported
    closed = [row[0] for row in db.execute("SELECT id FROM ev_results ORDER BY id")]
    pending = [
        row[0]
        for row in db.execute(
            "SELECT id FROM ev_obligations WHERE status IN ('open','pending','unresolved')"
        )
    ]
    code = 1 if outcome == "GAP" else 2
    scan = inquiry(db)
    if code == 1:
        fallback = []
        for i, request_page, verdict in selected_rows(db, {"fallback"}):
            require(verdict in ("FOUND", "ABSENT"), "Unknown fallback result")
            row = db.execute(
                "SELECT question,status FROM ev_obligations WHERE turn=? AND kind='fallback'", (i,)
            ).fetchone()
            require(row and tuple(row) == (subject, "scanned"), "Wrong fallback obligation")
            fallback.extend(request_page["sources"])
        require(scan == fallback, "Incomplete fallback scan")
        scan = fallback
    live = (code, 1, issue["id"], d["spans"], strict(issue["parents"]))
    output = (
        1 if d["code"] == "missing_dependency" else 2,
        d["question"],
        d["dependency"],
        d["spans"],
        d["checks"],
    )
    journal = transfer(db, record, digest(canonical(d)))
    return (
        journal,
        inventory(db, cfg),
        closed,
        pending,
        request["parents"][0],
        scan,
        dependencies,
        found,
        incompatible,
        supported,
        live,
        output,
    )


def recheck(db, cfg, anchor, answer, diagnostic, result):
    """Re-run the exact specialization offline after authenticating the controller record."""
    validate(db, cfg, anchor, answer, diagnostic, result)
    value = project(db, cfg, result, diagnostic)
    fresh = lean.verify_specialization(result["property"], result["mode"], value, install=False)
    require(all(result[k] == v for k, v in fresh.items()), "Changed checker output")
    return result


def export(reader, rid, path):
    from .formal_export import export

    return export(reader, rid, path)


def verify_export(reader, rid, path):
    from .formal_export import verify_export

    return verify_export(reader, rid, path)


def history(db, cfg):
    publication, calls = db.execute("SELECT generation,calls FROM run").fetchone()
    if cfg["version"] == ledger.VERSION:
        auth = [
            r[0] for r in db.execute("SELECT generation FROM ev_authorizations ORDER BY generation")
        ]
    else:
        auth = [publication]
    previous = 0
    attempts, nonces = [], set()
    for row in db.execute("SELECT * FROM ev_turns ORDER BY id"):
        req = strict(row["request"])
        require(req["nonce"] not in nonces, "Repeated attempt nonce")
        nonces.add(req["nonce"])
        accepted = row["state"] == "accepted"
        expected, actual = [], []
        if accepted:
            proof = strict(row["proof"])
            token_hash = int(digest(canonical(proof["tokens"])), 16)
            expected = [
                int(digest(canonical(req)), 16),
                token_hash,
                token_hash,
                len(proof["tokens"]),
                req["slot"],
                hash_int(row["output"]),
            ]
            actual = [int(proof[k], 16) for k in ("request", "submitted", "observed")]
            actual.extend([proof["prefill"], proof["slot"], int(proof["output"], 16)])
        else:
            require(
                row["state"] in ("discarded", "invalid"),
                "Unaccounted failed attempt",
            )
        attempts.append(
            (
                row["id"],
                previous,
                row["generation"],
                req["generation"],
                accepted,
                expected,
                actual,
                max(0, row["seq"]) if accepted else 0,
            )
        )
        previous = row["generation"]
    return (publication, auth, calls, attempts)


def report_support(db, cfg, answer):
    """Resolve selected notes independently; each section has a distinct challenge stream."""
    from .reports import coverage_capacity, inventory as scopes, needs_repair, usable_prose

    accepted, origins = [], {}
    proposals, dispositions, challenges, reviews = [], [], [], []
    writers = {a[0] for a in answer[3]}
    selected, asked, scans, reviewed = {}, {}, {}, {}
    chunk, memory = [], []
    events = {
        "read",
        "event_fix",
        "event_merge",
        "section",
        "event_check",
        "merge_check",
        "event_select",
        "section_check",
        "report_challenge",
        "review",
        "report_check",
        "report_memory",
    }

    def expand(parents):
        require(all(p in origins for p in parents), "Unchecked report premise")
        return [pair for p in parents for pair in origins[p]]

    checked_events = set()
    for i, req, raw in selected_rows(db, events):
        role, parents = req["role"], req["parents"]
        if cfg.get("revision", 0) >= 7 and role in ("section", "report_memory", "event_merge"):
            require(
                usable_prose(raw, synthesis=cfg if role != "section" else None),
                "Invalid report prose",
            )
        if role in ("read", "event_fix", "event_merge", "section"):
            if role in ("read", "event_fix"):
                require(len(req["sources"]) == 1, "Wrong report source count")
                passage = original(db, req["sources"][0])
                if needs_repair(cfg, raw, passage):
                    continue
            if raw != "NONE":
                proposals.append(i)
            if role == "section":
                selected[i], asked[i], scans[i] = [], [], []
        elif role == "event_select":
            w, note = parents
            require(
                w in selected
                and i > w
                and note < w
                and not req["sources"]
                and raw in ("YES", "NO")
                and note in origins,
                "Invalid report selection",
            )
            asked[w].append(note)
            if raw == "YES":
                selected[w].append(note)
        elif role in ("event_check", "merge_check", "section_check"):
            producer = parents[0]
            dispositions.append(producer)
            if role == "event_check" and cfg.get("revision", 0) >= 7:
                note_req, note = turn(db, producer)
                require(
                    len(note_req["sources"]) == 1 and note_req["sources"] == req["sources"],
                    "Wrong event source",
                )
                key = ledger.decision_keys(cfg)(note.split("|", 1)[0])
                event_key = (tuple(req["sources"]), key)
                require(
                    not needs_repair(cfg, note, original(db, req["sources"][0]))
                    and event_key not in checked_events,
                    "Empty or repeated rejected event",
                )
                checked_events.add(event_key)
            if raw != "YES":
                continue
            proposed, _ = turn(db, producer)
            if role == "event_check":
                sources = proposed["sources"]
                require(
                    proposed["role"] in ("read", "event_fix") and len(sources) == 1,
                    "Unrecognized report note",
                )
                origins[producer] = [(producer, sources[0])]
                accepted.append((producer, i, True, sources, req["sources"], [], [], sources))
            elif role == "merge_check":
                require(proposed["role"] == "event_merge", "Wrong report merge")
                if cfg.get("revision", 0) >= 7:
                    require(
                        usable_prose(turn(db, producer)[1], synthesis=cfg), "Empty report merge"
                    )
                premises = proposed["parents"]
                origins[producer] = expand(premises)
                cited = [u for _, u in origins[producer]]
                accepted.append((producer, i, True, [], [], premises, parents[1:], cited))
            elif producer in writers:
                require(proposed["role"] == "section", "Wrong section origin")
                visible = expand(proposed["parents"][2:])
                require(asked[producer] == [p for p, _ in visible], "Skipped report selector")
                credited = selected[producer]
                # A selected subset may have been re-merged after the draft.
                # Resolve those checked merges back to the pre-draft source notes.
                reviewed_notes = expand(parents[1:])
                require(reviewed_notes == expand(credited), "Unselected report evidence")
                origins[producer] = visible
                accepted.append(
                    (
                        producer,
                        i,
                        True,
                        [],
                        [],
                        credited,
                        [p for p, _ in reviewed_notes],
                        [u for _, u in reviewed_notes],
                    )
                )
        elif role == "report_challenge" and parents[0] in writers:
            require(
                len(parents) == 1 and len(req["sources"]) == 1 and raw == "YES",
                "Unresolved report challenge",
            )
            scans[parents[0]].append((i, req["sources"][0]))
        elif role == "review" and parents[0] in writers:
            require(raw == "YES" and parents[0] not in reviewed, "Failed continuity review")
            reviewed[parents[0]] = parents[1:]
        elif role == "report_memory":
            require(
                parents == memory + chunk and len(chunk) == coverage_capacity(cfg) and raw.strip(),
                "Wrong report memory checkpoint",
            )
            memory, chunk = [i], []
        elif role == "report_check":
            writer = parents[-1]
            require(
                raw == "YES"
                and writer in writers
                and parents == memory + chunk + [writer]
                and len(chunk) < coverage_capacity(cfg),
                "Incomplete report scope review",
            )
            chunk.append(writer)
            reviews.append(writer)

    # Rejected drafts with an empty selection cannot proceed to section_check.
    for writer, notes in selected.items():
        if not notes:
            rejected = db.execute(
                """SELECT 1 FROM ev_obligations WHERE kind='selection'
                AND status='rejected' AND question=?""",
                (str(writer),),
            ).fetchone()
            require(rejected and writer not in writers, "Unresolved section selection")
            dispositions.append(writer)
    previous = []
    for scope, w in zip(scopes(db, cfg), reviews, strict=True):
        _, _, a, b = scope
        require(reviewed.get(w) == previous and w in origins, "Missing continuity check")
        previous = [w]
        scan = [uid for _, uid in scans[w]]
        require(
            scan == list(range(a, b + 1))
            and [uid for _, uid in origins[w]] == [u for u in scan if original(db, u).strip()],
            "Report dropped a required source",
        )
        challenge_turns = [i for i, _ in scans[w]]
        challenges.append((w, scan, challenge_turns, challenge_turns.copy()))
    return (
        answer,
        proposals,
        sorted(dispositions),
        accepted,
        challenges,
        reviews,
        bool(reviews),
        True,
        [],
        [],
    )
