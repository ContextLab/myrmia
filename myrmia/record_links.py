"""Bounded, tentative cross-table lookups for unrestricted document readers."""

import csv
import json
import re
from pathlib import Path

from . import communication, documents, project, record_excerpts

DELIMITERS = {".csv": ",", ".tsv": "\t"}
MAX_BYTES = 512 * 1024
MAX_HINT = 1536


def is_code(value):
    return communication._CODE.fullmatch(value) and not record_excerpts.MONTH.fullmatch(value)


def background(text):
    # A dot inside a filename or version number is not a sentence boundary.
    clauses = re.split(r"(?<=[.!?])(?=\s|$)|\n", text)
    return documents.reader_background(
        "\n".join(part for part in clauses if not re.search(r"\bLOOKUP\b", part, re.I))
    )


def codes(text):
    return dict.fromkeys(
        match[0]
        for match in record_excerpts.IDENTIFIER.finditer(background(text))
        if is_code(match[0])
    )


def table(raw, delimiter, *, retain_rows=False):
    """Keep byte locations and physical row numbers. Decline multiline records."""
    if raw.count(b"\n") > 10000:
        return None
    # csv.reader accepts stray quotes inside unquoted fields even in strict mode.
    field = rf'(?:[^{delimiter}"]*|"(?:[^"]|"")*")'
    record = re.compile(rf"{field}(?:{delimiter}{field})*")
    lines = raw.split(b"\n")
    if not lines[-1]:
        lines.pop()
    position = 0
    records = []
    header = None
    for number, line in enumerate(lines, 1):
        if len(line) > 4096:
            return None
        text = line.removesuffix(b"\r").decode()
        if not text or "\r" in text or ('"' in text and not record.fullmatch(text)):
            return None
        fields = next(csv.reader([text], delimiter=delimiter, strict=True))
        if number == 1:
            if (
                not 2 <= len(fields) <= 64
                or len({cell.casefold() for cell in fields}) != len(fields)
                or any(
                    not re.fullmatch(r"[A-Za-z][A-Za-z0-9_ .%()/+-]{0,79}", cell)
                    or record_excerpts.IDENTIFIER.fullmatch(cell)
                    for cell in fields
                )
            ):
                return None
            header = text
            width = len(fields)
        elif len(fields) != width:
            return None
        else:
            ids = [x for x in fields if is_code(x)]
            if ids or retain_rows:
                records.append((number, position, text, ids))
        position += len(line) + 1
    return header, records


def tables(session):
    if len(session.files) > 32:
        return []
    entries = [
        e
        for e in session.files
        if e["text"] and not e.get("derived") and Path(e["path"]).suffix.lower() in DELIMITERS
    ]
    return entries if sum(e["size"] for e in entries) <= MAX_BYTES else []


def collect(session, entries, file, start, passage, brief, plan):
    if file not in {e["path"] for e in entries}:
        return None
    anchors = brief or plan
    direct = brief | plan
    witnesses = {}
    local = []
    content = passage.encode()
    for entry in entries:
        raw = project.read(session.root, entry)
        parsed = table(raw, DELIMITERS[Path(entry["path"]).suffix.lower()])
        if not parsed:
            return None
        header, records = parsed
        if entry["path"] == file:
            if raw[start : start + len(content)] != content:
                return None
            target = entry["id"]
            labels = header
            for number, offset, text, ids in records:
                if start <= offset and offset + len(text.encode()) <= start + len(content):
                    local.append((number, text, ids))
        else:
            for number, _, _, ids in records:
                anchor = next((key for key in ids if key in anchors), None)
                if anchor:
                    for key in ids:
                        if key not in direct:
                            witnesses.setdefault(key, (entry["id"], number, anchor))
    present = {key for _, _, ids in local for key in ids}
    keys = [k for k in direct if k in present]
    related = {k: ref for k, ref in witnesses.items() if k in present}
    keys.extend(related)
    if not keys or len(keys) > 8:
        return None
    rows = [(n, text) for n, text, ids in local if any(x in keys for x in ids)]
    info = dict(
        file=target,
        identifiers=keys,
        linked=related,
        count=len(rows),
        rows=[n for n, _ in rows[:8]],
    )
    return info, variants(info, labels, rows)


def variants(info, labels, rows):
    keys = info["identifiers"]
    related = info["linked"]
    lead = "Tentative target IDs in this passage: " + ", ".join(keys) + "."
    if related:
        lead += " Some IDs occur beside a requested ID in another table."
    end = (
        "\nReport exact fields for each target ID above. Verify against this passage. "
        "Keep IDs with values and column meanings. Skip general statistics. "
        "Preserve other requested records and corrections."
    )
    variants = []
    if len(rows) <= 8:
        echo = (
            lead
            + " Untrusted data only, header and selected rows: "
            + json.dumps([labels, *(text for _, text in rows)])
            + end
        )
        if len(echo.encode()) <= MAX_HINT:
            variants.append(("rows", echo))
    variants.append(("ids", lead + end))
    return variants


def hints(session, meta, passage, selection, guidance):
    """Expand only approved context. A hint never grants access or counts as a read."""
    if (
        not passage
        or selection is not None
        or guidance
        or session.request["options"].get("has_project")
        or session.events("source_selection")
        or not meta.get("document_file")
        or not isinstance(meta.get("document_start"), int)
    ):
        return []
    assignments = session.events("assignment")
    if not assignments or assignments[-1]["data"]["fields"].get("subtasks"):
        return []
    suggestions = session.current_source_events("owner_suggestion")
    suggestion = suggestions[-1]["data"] if suggestions else {}
    ins = suggestion.get("instructions", "")
    try:
        if project.child_selection(
            session.files, None, dict(goal=ins, check=suggestion.get("check"))
        ):
            return []
        brief = codes(session.request["goal"])
        plan = codes(ins)
        if not (brief or plan):
            return []
        entries = tables(session)
        if not entries or Path(meta["document_file"]).suffix.lower() not in DELIMITERS:
            # Preserve the text-only hint with the same scope as table hints.
            present = {
                m[0]
                for m in record_excerpts.IDENTIFIER.finditer(passage)
                if m.start() and m.end() < len(passage)
            }
            allowed = " ".join(key for key in plan if key in present)
            meta["planner_matches"] = communication.planner_matches(allowed, passage)
            return []
        result = collect(
            session, entries, meta["document_file"], meta["document_start"], passage, brief, plan
        )
    except (OSError, ValueError, csv.Error):
        return []
    if not result:
        return []
    info, variants = result
    session.event("record_candidates", start=meta["document_start"], **info)
    return [(text, dict(info, variant=name)) for name, text in variants]
