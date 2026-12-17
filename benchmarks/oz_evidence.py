"""Freeze, run and independently grade the fourteen-book evidence report."""

from benchmarks import study_gate
import argparse
import fcntl
import io
import json
import math
import os
from pathlib import Path
import random
import re
import resource
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

from examples.books import CORPUS, novels
from myrmia import Client, ledger
from myrmia.delivery import canonical, digest
from myrmia.native import checksum, require
from .hotpot_v2_backend import commit_review, preflight, threads, verify_backend, verify_threads

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = "cb7642dd509b963d3af12bd20d9f371a0060a4744065d3077d4277c7529a6f43"
KEY = "80c62582867bcaa10376f93950f7f6500b4b9aab98765345ee9487f15b5feb3b"
CHAPTERS = [24, 24, 21, 20, 24, 30, 28, 25, 24, 24, 26, 24, 23, 24]
TASK = (
    "Write a coherent two-page plot synopsis of the fourteen novels, in publication order. "
    "Give each book one section of about 60 words. Explain its initiating conflict, "
    "the decisions that drive the action and the outcome. Preserve chronology, causes, "
    "identities and changes between books. Include no unsupported events."
)
OPTIONS = dict(
    operation="evidence",
    worker="native",
    format="report",
    sections=14,
    goal=TASK,
    context=8192,
    slots=1,
    fraction=0.6,
    max_calls=4096,
    max_seconds=172800,
    max_disk_bytes=64 * 1024**3,
)


def write(path, data):
    study_gate.legacy_entry("oz_evidence.write")
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(canonical(data))
    tmp.replace(path)


def inventory():
    study_gate.legacy_entry("oz_evidence.inventory")
    require(checksum(CORPUS) == ARCHIVE, "Expected the normalized full Oz archive")
    books = {name: text.encode() for name, text in novels(True).items()}
    require(len(books) == 14 and sum(map(len, books.values())) == 3404273, "Incomplete collection")
    files = []
    for book, (name, raw) in enumerate(books.items(), 1):
        matches = list(re.finditer(rb"(?m)^Chapter (\d+)\n", raw))
        require(
            name.startswith(f"{book:02} ")
            and matches[0].start() == 0
            and [int(m[1]) for m in matches] == list(range(1, CHAPTERS[book - 1] + 1)),
            "Chapter order",
        )
        offsets = [m.start() for m in matches] + [len(raw)]
        files.append(
            dict(
                name=name,
                size=len(raw),
                sha256=digest(raw),
                chapters=[
                    dict(number=i, start=a, end=b, sha256=digest(raw[a:b]))
                    for i, (a, b) in enumerate(zip(offsets, offsets[1:]), 1)
                ],
            )
        )
    return books, files


def anchors(books, files):
    study_gate.legacy_entry("oz_evidence.anchors")
    from .oz_events import EVENTS as specs

    events = []
    for number, (file, pair) in enumerate(zip(files, specs, strict=True), 1):
        raw = books[file["name"]]
        for role, (ch, first, last, event, paraphrase) in zip(
            ("conflict", "outcome"), pair, strict=True
        ):
            chapter = file["chapters"][ch - 1]
            paragraphs = raw[chapter["start"] : chapter["end"]].split(b"\n\n")
            start = chapter["start"] + sum(len(p) + 2 for p in paragraphs[:first])
            end = start + len(b"\n\n".join(paragraphs[first : last + 1]))
            require(
                1 <= first <= last < len(paragraphs) and start < end <= chapter["end"],
                "Invalid passage",
            )
            events.append(
                dict(
                    book=number,
                    role=role,
                    chapter=ch,
                    required=event,
                    paraphrase=paraphrase,
                    start=start,
                    end=end,
                    quote=raw[start:end].decode(),
                    sha256=digest(raw[start:end]),
                )
            )
    require(len(events) == 28, "Incomplete event key")
    return events


def code():
    study_gate.legacy_entry("oz_evidence.code")
    paths = [
        Path(__file__),
        Path(__file__).with_name("hotpot_v2_backend.py"),
        ROOT / "examples/books.py",
        CORPUS,
        *(
            p
            for p in ROOT.glob("myrmia/**/*")
            if p.is_file() and "__pycache__" not in p.parts and not p.name.startswith(".")
        ),
    ]
    return {str(p.relative_to(ROOT)): checksum(p) for p in paths}


def preregister(folder):
    study_gate.legacy_entry("oz_evidence.preregister")
    books, files = inventory()
    events = anchors(books, files)
    folder.mkdir(parents=True, exist_ok=False, mode=0o700)
    write(folder / "audit-key.json", events)
    require(checksum(folder / "audit-key.json") == KEY, "Event key changed")
    return dict(
        books=len(books),
        chapters=sum(CHAPTERS),
        bytes=sum(map(len, books.values())),
        events=len(events),
        event_hash=KEY,
    )


def freeze(folder):
    study_gate.legacy_entry("oz_evidence.freeze")
    audit = preregister(folder)
    _, files = inventory()
    source = code()
    for name, sha in source.items():
        path = folder / "source" / name
        path.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(ROOT / name, path)
        require(checksum(path) == sha, "Snapshot changed")
    from myrmia.native import WEIGHTS, BUILD, LIBRARIES

    manifest = dict(
        files=files,
        events_sha256=checksum(folder / "audit-key.json"),
        source=source,
        options=OPTIONS,
        cpu_threads=threads(),
        weights=WEIGHTS,
        build=BUILD,
        libraries=LIBRARIES,
        seed=secrets.token_hex(24),
        gate=dict(
            events=28,
            pages=2,
            letter_points=[612, 792],
            margin=72,
            points=11,
            unsupported=0,
            contradictions=0,
        ),
        archive=ARCHIVE,
    )
    write(folder / "manifest.json", manifest)
    (folder / "commitment").write_text(digest(canonical(manifest)))
    return dict(
        **audit,
        cpu_threads=manifest["cpu_threads"],
        calls_authorized=OPTIONS["max_calls"],
        max_hours=OPTIONS["max_seconds"] / 3600,
        local_api_usd=0,
        historic_source_tokens=786944,
        source_pass_hours=round(786944 / 3880 * 38 / 3600, 2),
        estimate="At 38 s per 3880 tokens, 3 to 6 full passes take about 6 to 13 hours. "
        "Extra turns, grammar and local load can increase wall time.",
    )


def verified(folder):
    study_gate.legacy_entry("oz_evidence.verified")
    manifest = json.loads((folder / "manifest.json").read_bytes())
    verify_threads(manifest)
    require(digest(canonical(manifest)) == (folder / "commitment").read_text(), "Changed protocol")
    require(
        checksum(folder / "audit-key.json") == manifest["events_sha256"] == KEY,
        "Changed event audit",
    )
    require(
        not (folder / "source/benchmarks/oz_events.py").exists(), "Unexpected event definitions"
    )
    for name, sha in manifest["source"].items():
        require(checksum(folder / "source" / name) == sha, "Changed generation or scoring code")
    return manifest


def readiness(manifest):
    """Exercise the pinned runtime check and the full scoring toolchain before dispatch."""
    study_gate.legacy_entry("oz_evidence.readiness")
    require(
        preflight() == {k: manifest[k] for k in ("weights", "build", "libraries", "cpu_threads")},
        "Native runtime changed",
    )
    sample = [
        dict(
            book=i,
            title="Layout test",
            claims=[dict(text="Sample paragraph for the layout check.")],
        )
        for i in range(1, 15)
    ]
    with tempfile.TemporaryDirectory() as temp:
        return render(Path(temp), sample)


def completion_record(folder, reader, rid, db, usage):
    study_gate.legacy_entry("oz_evidence.completion_record")
    status, calls, generation = db.execute("SELECT status,calls,generation FROM run").fetchone()
    head, seal = db.execute("SELECT head,seal FROM ev_meta").fetchone()
    counts = measurements(folder, db)
    counts.pop("usage")
    record = dict(
        totals=counts,
        id=rid,
        dispatch=checksum(folder / "dispatch.json"),
        status=status,
        calls=calls,
        generation=generation,
        head=head,
        seal=seal,
        usage=usage,
    )
    return dict(record=record, mac=ledger.tag(ledger.secret(reader, rid), ["oz-study", record]))


def commit_usage(folder, reader, rid, usage):
    study_gate.legacy_entry("oz_evidence.commit_usage")
    with reader.connection(rid) as db:
        db.execute("BEGIN")
        payload = completion_record(folder, reader, rid, db, usage)
    with (folder / "completion.json").open("xb") as receipt:
        receipt.write(canonical(payload))
        receipt.flush()
        os.fsync(receipt.fileno())
    write(folder / "usage.json", usage)


def verified_usage(folder, reader, rid, db):
    study_gate.legacy_entry("oz_evidence.verified_usage")
    receipt = folder / "completion.json"
    if not receipt.is_file():
        return None
    data = receipt.read_bytes()
    usage = json.loads(data)["record"]["usage"]
    require(
        data == canonical(completion_record(folder, reader, rid, db, usage)),
        "Changed dispatch, terminal ledger or measurements",
    )
    copy = folder / "usage.json"
    if copy.exists():
        require(copy.read_bytes() == canonical(usage), "Changed usage file")
    return usage


def run(folder, manifest):
    study_gate.legacy_entry("oz_evidence.run")
    verify_threads(manifest)
    books, files = inventory()
    require(
        files == manifest["files"]
        and manifest["source"] == code()
        and manifest["options"] == OPTIONS,
        "Changed trial inputs",
    )
    require(
        not (folder / "dispatch.json").exists(), "Trial already dispatched. Score the recorded run."
    )
    readiness(manifest)
    started = time.time()
    with (
        Client(folder / "state", max_workers=1) as client,
        client.complete_reader.controller.local_pool.reserve(),
    ):
        reader = client.complete_reader
        plan = reader.stage([(n, io.BytesIO(raw)) for n, raw in books.items()], **OPTIONS)
        rid = plan["id"]
        # No automatic retry after dispatch, even if a measurement or export was interrupted.
        with (folder / "dispatch.json").open("x") as f:
            json.dump(dict(id=rid, started=started, manifest=digest(canonical(manifest))), f)
            f.flush()
            os.fsync(f.fileno())
        print("Reading", rid, flush=True)
        try:
            reader.start(rid)
            state = reader.wait(rid)
            return dict(id=rid, status=state["status"], calls=state["calls"], error=state["error"])
        finally:
            reader.close()
            scale = 1 if sys.platform == "darwin" else 1024
            commit_usage(
                folder,
                reader,
                rid,
                dict(
                    seconds=time.time() - started,
                    local_api_usd=0,
                    controller_rss_bytes=scale * resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    child_peak_rss_bytes=scale
                    * resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                ),
            )


def delivery(db, books, files):
    """Reconstruct accepted payloads by occurrence. Check all chapter digests independently."""
    study_gate.legacy_entry("oz_evidence.delivery")
    submitted = list(db.execute("SELECT * FROM files ORDER BY id"))
    counts = []
    for file, (f, spec) in enumerate(zip(submitted, files, strict=True)):
        raw = books[spec["name"]]
        require(
            (f["id"], f["name"], f["size"], f["hash"])
            == (file, spec["name"], len(raw), digest(raw)),
            "File inventory mismatch",
        )
        received = bytearray()
        for n in db.execute(
            "SELECT * FROM nodes WHERE role='read' AND file=? AND status='done' ORDER BY start",
            (file,),
        ):
            receipt = json.loads(n["receipt"])
            turn = db.execute(
                "SELECT * FROM ev_turns WHERE seq=? AND state='accepted'", (receipt["seq"],)
            ).fetchone()
            require(
                turn and turn["node"] == n["id"] and turn["role"] == "read", "Missing accepted read"
            )
            proof = json.loads(turn["proof"])
            req = json.loads(turn["request"])
            require(
                receipt["request"] == proof["request"] == digest(canonical(req))
                and digest(canonical(proof["tokens"])) == proof["observed"] == proof["submitted"],
                "Delivery receipt mismatch",
            )
            shown = req["text"][req["begin"] : req["end"]].encode()
            cursor = 0
            require(len(received) == n["start"], "Gap or duplicate")
            for j, uid in enumerate(req["sources"]):
                u = db.execute("SELECT * FROM ev_units WHERE id=?", (uid,)).fetchone()
                require(
                    u
                    and u["file"] == file
                    and u["node"] == n["id"]
                    and u["start"] == len(received),
                    "Wrong source occurrence",
                )
                label = (
                    ("\n" if j else "")
                    + f"[{'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef'[j]}] Document {file + 1} {json.dumps(f['name'], ensure_ascii=False)}\n"
                )
                require(shown[cursor:].startswith(label.encode()), "Missing handle")
                cursor += len(label.encode())
                end = cursor + u["end"] - u["start"]
                body = shown[cursor:end]
                require(
                    body == raw[u["start"] : u["end"]] and digest(body) == u["hash"],
                    "Lost source bytes",
                )
                received.extend(body)
                cursor = end
            require(cursor == len(shown) and len(received) == n["end"], "Read boundary changed")
        require(
            len(received) == len(raw) == f["credited"]
            and f["complete"]
            and digest(received) == spec["sha256"],
            "A book is incomplete",
        )
        chapters = spec["chapters"]
        for ch in chapters:
            require(digest(received[ch["start"] : ch["end"]]) == ch["sha256"], "Missing chapter")
        counts.append(
            dict(
                name=f["name"], bytes=len(received), chapters=len(chapters), sha256=digest(received)
            )
        )
    return counts


def sections(db, books):
    study_gate.legacy_entry("oz_evidence.sections")
    output = []
    inventory = list(db.execute("SELECT * FROM ev_sections ORDER BY id"))
    cursor = 1
    for i, (s, name) in enumerate(zip(inventory, books, strict=True), 1):
        require(s["id"] == i and s["start"] == cursor <= s["end"], "Overlapping section inventory")
        claims = []
        for k in range(cursor, s["end"] + 1):
            claim = db.execute(
                """SELECT body,claim,sources,state FROM ev_results
                JOIN ev_decisions ON decision=ev_decisions.id WHERE ev_results.id=?""",
                (k,),
            ).fetchone()
            require(
                claim
                and claim["body"].strip()
                and claim["body"] == claim["claim"]
                and claim["state"] == "SUPPORTED",
                "Unapproved claim",
            )
            passages = []
            for uid in json.loads(claim["sources"]):
                u = db.execute("SELECT * FROM ev_units WHERE id=?", (uid,)).fetchone()
                require(u and 0 <= u["file"] < len(books), "Missing source")
                source = list(books)[u["file"]]
                body = books[source][u["start"] : u["end"]]
                require(body.strip() and digest(body) == u["hash"], "Wrong citation")
                passages.append(
                    dict(file=source, start=u["start"], end=u["end"], text=body.decode())
                )
            require(passages, "No citations")
            claims.append(dict(id=k, text=claim["body"], citations=passages))
        require(s["title"] == name, "Book heading or order changed")
        output.append(
            dict(book=i, title=name.removeprefix(f"{i:02} ").removesuffix(".txt"), claims=claims)
        )
        cursor = s["end"] + 1
    require(
        cursor - 1 == db.execute("SELECT count(*) FROM ev_results").fetchone()[0],
        "Unrendered assertion",
    )
    return output


def escape(text):
    """Treat all input as data. Never let a generated string become a TeX command."""
    return " ".join(
        "".join(c if c.isascii() and c.isalnum() else f'\\char"{ord(c):X}{{}}' for c in word)
        for word in text.split()
    )


def typeset(report):
    require(len(report) == 14, "Expected 14 book sections")
    template = r"""\documentclass[letterpaper]{article}
\usepackage[letterpaper,margin=1in]{geometry}
\usepackage{fontspec,xcolor}
\setmainfont{texgyrepagella-regular.otf}[BoldFont=texgyrepagella-bold.otf,Ligatures=NoCommon,Mapping=]
\definecolor{ink}{HTML}{165149}
\pagestyle{empty}
\setlength{\parindent}{0pt}
\setlength{\topskip}{13bp}
\setlength{\leftskip}{2bp}
\setlength{\rightskip}{2bp plus 1fil}
\hyphenpenalty=10000
\exhyphenpenalty=10000
\tracinglostchars=3
\begin{document}
\fontsize{11bp}{13.5bp}\selectfont
"""
    pages = []
    rows = [template]
    for page in (0, 1):
        if page:
            rows.append(r"\newpage")
        header = "THE OZ NOVELS"
        pages.append([header, str(page + 1)])
        rows.append(r"{\color{ink}\bfseries THE OZ NOVELS\hfill " + str(page + 1) + r"\par}")
        rows.append(r"\vspace{3bp}\noindent\hspace{2bp}{\color{ink}\rule{462bp}{0.6bp}}\par")
        for block in report[7 * page : 7 * (page + 1)]:
            title = f"{block['book']:02}   {block['title']}"
            text = " ".join(x["text"] for x in block["claims"])
            require(text.strip() and block["title"].strip(), "Missing section")
            pages[-1].extend([title, text])
            rows.append(
                r"\vspace{9bp}{\bfseries\color{ink} "
                + escape(title)
                + r"}\quad "
                + escape(text)
                + r"\par"
            )
    rows.append(r"\end{document}")
    return rows, pages


def render(folder, report):
    study_gate.legacy_entry("oz_evidence.render")
    rows, pages = typeset(report)
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        (path / "report.tex").write_text("\n".join(rows))
        result = subprocess.run(
            [
                "xelatex",
                "-no-shell-escape",
                "-halt-on-error",
                "-interaction=nonstopmode",
                "report.tex",
            ],
            cwd=temp,
            capture_output=True,
            timeout=90,
        )
        log = result.stdout.decode(errors="replace")
        require(result.returncode == 0, "Layout failed " + log[-800:])
        require(
            "Overfull" not in log and "Missing character" not in log,
            "Text overflow or missing glyph",
        )
        pdf = path / "report.pdf"
        layout = inspect_pdf(pdf, pages)
        subprocess.run(
            ["pdftoppm", "-scale-to", "1000", "-png", str(pdf), str(folder / "page")],
            check=True,
            timeout=90,
        )
        shutil.copyfile(pdf, folder / "report.pdf")
    return dict(**layout, sha256=checksum(folder / "report.pdf"))


def inspect_pdf(pdf, pages):
    study_gate.legacy_entry("oz_evidence.inspect_pdf")

    def extract(*args):
        return subprocess.check_output(args, timeout=60, stderr=subprocess.PIPE)

    boxes = ET.fromstring(extract("pdftotext", "-bbox", str(pdf), "-"))
    actual = boxes.findall(".//{*}page")
    require(len(actual) == 2, "Not two pages")
    fonts = ET.fromstring(extract("pdftohtml", "-xml", "-stdout", "-i", "-zoom", "1", str(pdf)))
    require({x.get("size") for x in fonts.iter("fontspec")} == {"11"}, "Unexpected font size")
    counts = []
    for i, (page, expected) in enumerate(zip(actual, pages, strict=True), 1):
        require(
            (float(page.get("width")), float(page.get("height"))) == (612, 792), "Non-Letter page"
        )
        words = page.findall(".//{*}word")
        require(
            words
            and all(
                72 <= float(w.get("xMin")) < float(w.get("xMax")) <= 540
                and 72 <= float(w.get("yMin")) < float(w.get("yMax")) <= 720
                for w in words
            ),
            "One-inch margin violation",
        )
        plain = extract("pdftotext", "-raw", "-f", str(i), "-l", str(i), str(pdf), "-").decode()
        require(
            "".join(plain.split()) == "".join("".join(expected).split()),
            "Text lost, reordered or changed",
        )
        counts.append(len(words))
    return dict(pages=2, words=counts, point_size=11, margins_inches=1, format="US Letter")


def measurements(folder, db):
    study_gate.legacy_entry("oz_evidence.measurements")
    usage = folder / "usage.json"
    timing = json.loads(usage.read_bytes()) if usage.exists() else None
    run = db.execute("SELECT * FROM run").fetchone()
    # Each receipt includes the complete prefill token list. Keep at most one
    # resident while scoring long reports, including incomplete runs.
    receipts = prompt_tokens = generated_tokens = 0
    for (raw,) in db.execute("SELECT proof FROM ev_turns WHERE proof IS NOT NULL"):
        proof = json.loads(raw)
        receipts += 1
        prompt_tokens += proof["prefill"]
        generated_tokens += proof["generated"]
    return dict(
        status=run["status"],
        error=run["error"],
        calls=run["calls"],
        usage=timing,
        input_tokens=prompt_tokens,
        output_tokens=generated_tokens,
        unknown_usage=run["calls"] - receipts,
        accepted_bytes=db.execute("SELECT sum(credited) FROM files").fetchone()[0],
        complete_books=db.execute("SELECT sum(complete) FROM files").fetchone()[0],
    )


RUBRIC = """Review independently without model or method information. Read all fourteen sections and
the separate citation file. For each event, give the IDs of assertions that state it and check
whether their exact citations support it. The key passage establishes the target, never a
substitute for a citation. Accept faithful paraphrases preserving agents, actions and outcomes.
An omission or abstention fails. For each assertion check every material claim, including
attribution, against its own original spans. An unsupported detail, factual error or contradiction
fails. For the whole report check chronology, causal continuity and coherence, and inspect both
rendered pages for clipping, crowding and omissions. Give a brief reason for every rating."""


def frozen_layout(folder, report, key):
    """Commit one validated layout before review. Never replace a reviewer's copy."""
    study_gate.legacy_entry("oz_evidence.frozen_layout")
    root = folder / "review"
    path = root / "layout.json"
    trial = checksum(folder / "completion.json")
    names = ("report.pdf", "page-1.png", "page-2.png", "citations.json")
    if not path.exists():
        require(not root.exists(), "Missing layout commitment")
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            packet = Path(tmp) / "review"
            packet.mkdir()
            write(packet / "citations.json", report)
            layout = render(packet, report)
            layout["files"] = {n: checksum(packet / n) for n in names}
            for name in names:
                with (packet / name).open("rb") as artifact:
                    os.fsync(artifact.fileno())
            with (packet / "layout.json").open("xb") as f:
                f.write(
                    canonical(
                        dict(layout=layout, mac=ledger.tag(key, ["oz-layout", trial, layout]))
                    )
                )
                f.flush()
                os.fsync(f.fileno())
            packet.rename(root)
    record = json.loads(path.read_bytes())
    layout = record["layout"]
    require(
        record["mac"] == ledger.tag(key, ["oz-layout", trial, layout]), "Changed layout commitment"
    )
    require(
        layout["files"] == {n: checksum(root / n) for n in names}
        and layout["sha256"] == layout["files"]["report.pdf"]
        and layout["files"]["citations.json"] == digest(canonical(report)),
        "Changed review artifacts",
    )
    _, pages = typeset(report)
    inspected = inspect_pdf(root / "report.pdf", pages)
    require(
        layout == dict(inspected, sha256=layout["files"]["report.pdf"], files=layout["files"]),
        "Changed layout measurements",
    )
    return layout


def form(report, events, seed, role, selected=None, *, artifacts=None):
    ids = []
    for event in events:
        ids.append((f"{event['book']}-{event['role']}", event))
    for block in report:
        for x in block["claims"]:
            ids.append((f"claim-{x['id']}", dict(book=block["book"], id=x["id"], text=x["text"])))
    for key in ("chronology", "causal_continuity", "coherence", "visual_layout"):
        ids.append((key, {}))
    form = []
    for name, detail in ids:
        if selected is not None and name not in selected:
            continue
        row = dict(check=name, detail=detail, passes=None, reason="")
        if "role" in detail:
            row["claims"] = []
        if name.startswith("claim-"):
            row.update(unsupported=None, contradictory_attribution=None)
        form.append(row)
    random.Random(seed + role).shuffle(form)
    return dict(
        reviewer="",
        instructions=RUBRIC,
        report_sha256=digest(canonical(report)),
        artifacts=artifacts,
        checks=form,
    )


def read_review(path, template, report):
    study_gate.legacy_entry("oz_evidence.read_review")
    reply = json.loads(path.read_bytes())
    require(
        set(reply) == set(template)
        and reply["instructions"] == template["instructions"]
        and reply["report_sha256"] == template["report_sha256"]
        and reply["artifacts"] == template["artifacts"],
        "Changed report",
    )
    name = reply["reviewer"].strip().casefold()
    require(name, "Missing reviewer identity")
    requested = {r["check"]: r for r in template["checks"]}
    submitted = {}
    for r in reply["checks"]:
        k = r["check"]
        expected = requested.pop(k, None)
        require(
            expected
            and set(expected) == set(r)
            and canonical(expected["detail"]) == canonical(r["detail"]),
            "Invalid review item",
        )
        require(type(r["passes"]) is bool and r["reason"].strip(), "Incomplete judgment")
        if "role" in r["detail"]:
            allowed = {x["id"] for x in report[r["detail"]["book"] - 1]["claims"]}
            require(
                isinstance(r["claims"], list)
                and all(type(i) is int and i in allowed for i in r["claims"])
                and len(set(r["claims"])) == len(r["claims"])
                and (not r["passes"] or r["claims"]),
                "Missing event support",
            )
        elif k.startswith("claim-"):
            require(
                type(r["unsupported"]) is type(r["contradictory_attribution"]) is bool
                and not (r["passes"] and (r["unsupported"] or r["contradictory_attribution"])),
                "Contradictory claim review",
            )
        submitted[k] = {
            field: value for field, value in r.items() if field not in ("detail", "check")
        }
    require(not requested, "Incomplete review")
    return name, submitted


def grade(folder, report, events, seed, *, artifacts=None):
    study_gate.legacy_entry("oz_evidence.grade")
    votes = []
    seen = set()
    disputes = None
    for role in ("first", "second", "third"):
        if role == "third":

            def judgment(r):
                return {k: v for k, v in r.items() if k != "reason"}

            disputes = {k for k, r in votes[0].items() if judgment(r) != judgment(votes[1][k])}
            if not disputes:
                break
        template = form(report, events, seed, role, disputes, artifacts=artifacts)
        write(folder / (role + ".json"), template)
        submitted = folder / (role + "-submitted.json")
        receipt = folder / (role + "-accepted.sha256")
        if not submitted.exists():
            require(not receipt.exists(), "Missing accepted review")
            if role == "first":
                write(
                    folder / "second.json",
                    form(report, events, seed, "second", artifacts=artifacts),
                )
            return dict(passed=False, accuracy=None, waiting_for=role)
        name, results = read_review(submitted, template, report)
        require(name not in seen, "Independent reviewers required")
        commit_review(receipt, name, dict(results, artifacts=artifacts))
        seen.add(name)
        votes.append(results)
    final = {k: votes[-1 if k in disputes else 0][k] for k in votes[0]}
    count = sum(final[f"{event['book']}-{event['role']}"]["passes"] for event in events)
    claims = [final[f"claim-{c['id']}"] for section in report for c in section["claims"]]
    unsupported = sum(r["unsupported"] for r in claims)
    contradictory = sum(r["contradictory_attribution"] for r in claims)
    return dict(
        passed=all(v["passes"] for v in final.values())
        and count == 28
        and bool(claims)
        and unsupported == contradictory == 0,
        accuracy=count / 28,
        supported_events=count,
        unsupported=unsupported,
        contradictory_attributions=contradictory,
        agreement=1 - len(disputes) / len(final),
        decisions=final,
    )


def measured(usage):
    return (
        isinstance(usage, dict)
        and type(usage.get("seconds")) in (float, int)
        and math.isfinite(usage["seconds"])
        and usage["seconds"] > 0
        and type(usage.get("local_api_usd")) in (float, int)
        and usage["local_api_usd"] == 0
        and all(
            type(usage.get(k)) is int and usage[k] > 0
            for k in ("controller_rss_bytes", "child_peak_rss_bytes")
        )
    )


def score(folder, manifest):
    study_gate.legacy_entry("oz_evidence.score")
    cpu_threads = verify_threads(manifest)
    dispatch = json.loads((folder / "dispatch.json").read_bytes())
    require(dispatch["manifest"] == digest(canonical(manifest)), "Dispatch protocol changed")
    books, files = inventory()
    require(files == manifest["files"], "Archive changed")
    rid = dispatch["id"]
    with Client(folder / "state", max_workers=1) as client:
        reader = client.complete_reader
        with reader.connection(rid) as db:
            db.execute("BEGIN")
            totals = measurements(folder, db)
            totals["usage"] = verified_usage(folder, reader, rid, db)
            totals.update(passed=False, accuracy=None, cpu_threads=cpu_threads)
            write(folder / "scores.json", totals)
            for (proof,) in db.execute("SELECT proof FROM ev_turns WHERE proof IS NOT NULL"):
                verify_backend(json.loads(proof), manifest["options"]["context"], cpu_threads)
            run = db.execute("SELECT * FROM run").fetchone()
            cfg = json.loads(run["config"])
            require(
                all(cfg[k] == v for k, v in manifest["options"].items()) and cfg["native_worker"],
                "Wrong inference configuration",
            )
            if not totals["usage"] or run["status"] not in ("complete", "unresolved"):
                totals["verified"] = False
                write(folder / "scores.json", totals)
                return totals
            diagnostic = ledger.verify(reader, db, rid)
            totals["coverage"] = delivery(db, books, files)
            totals["verified"] = True
            if run["status"] == "unresolved":
                totals["diagnostic"] = diagnostic
                write(folder / "scores.json", totals)
                return totals
            report = sections(db, books)
            key = ledger.secret(reader, rid)
    blind = folder / "review"
    totals["layout"] = frozen_layout(folder, report, key)
    events = json.loads((folder / "audit-key.json").read_bytes())
    totals.update(grade(blind, report, events, manifest["seed"], artifacts=totals["layout"]))
    totals["passed"] &= measured(totals["usage"]) and totals["unknown_usage"] == 0
    write(folder / "scores.json", totals)
    return totals


def main():
    study_gate.legacy_entry("oz_evidence.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("preregister", "freeze", "run", "score", "check", "_run", "_score")
    )
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    folder = args.folder.resolve()
    if args.action == "preregister":
        result = preregister(folder)
    elif args.action == "freeze":
        result = freeze(folder)
    else:
        manifest = verified(folder)
        if args.action in ("run", "score"):
            subprocess.run(
                [sys.executable, "-m", "benchmarks.oz_evidence", "_" + args.action, str(folder)],
                cwd=folder / "source",
                env=dict(os.environ, MYRMIA_CPU_THREADS=str(verify_threads(manifest))),
                check=True,
            )
            return
        if args.action in ("_run", "_score"):
            with (folder / "lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                result = run(folder, manifest) if args.action == "_run" else score(folder, manifest)
        else:
            result = dict(
                events=manifest["gate"]["events"],
                cpu_threads=manifest["cpu_threads"],
                bytes=sum(f["size"] for f in manifest["files"]),
                chapters=sum(len(f["chapters"]) for f in manifest["files"]),
            )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    study_gate.legacy_entry("oz_evidence.main")
    main()
