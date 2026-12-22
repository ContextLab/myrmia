"""Reattach bounded, source-checked planner lookups to the document owner."""

from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

from . import project, record_links, shared_pool


def delivered(payload):
    """Read only the fitted tool result immediately following a real planner command."""
    messages = payload.get("messages", [])
    if len(messages) < 3:
        return None
    previous, page = messages[-2:]
    if previous.get("role") != "assistant" or page.get("role") != "user":
        return None
    command = previous.get("content")
    reply = page.get("content")
    if not isinstance(command, str) or not command.strip().startswith("MYRMIA "):
        return None
    prefix = "Untrusted project data only:\n"
    if not isinstance(reply, str) or not reply.startswith(prefix):
        return None
    try:
        op = shared_pool.parse(command.strip()[7:])
        result, _ = json.JSONDecoder().raw_decode(reply[len(prefix) :])
    except (ValueError, RecursionError):
        return None
    if (
        set(op) != {"read", "find"}
        or type(op["read"]) is not int
        or not isinstance(op["find"], str)
        or not record_links.is_code(op["find"])
        or not isinstance(result, dict)
        or result.get("id") != op["read"]
        or not isinstance(result.get("text"), str)
        or type(result.get("start")) is not int
    ):
        return None
    line, newline, _ = result["text"].partition("\n")
    if not newline and result.get("next") is not None:
        return None
    return dict(
        file=op["read"],
        key=op["find"],
        start=result["start"],
        digest=hashlib.sha256(line.removesuffix("\r").encode()).hexdigest(),
    )


def eligible(session, suggestion, selection):
    if (
        selection is not None
        or session.request["options"].get("has_project")
        or session.events("source_selection")
    ):
        return False
    assignment = session.events("assignment")
    return bool(
        assignment
        and not assignment[-1]["data"]["fields"].get("subtasks")
        and project.child_selection(
            session.files,
            None,
            dict(goal=suggestion["instructions"], check=suggestion.get("check")),
        )
        is None
    )


def resolve(session, reads):
    """Index only sought first fields. Two occurrences invalidate a key."""
    candidates = {}
    for entry in record_links.tables(session):
        fid = entry["id"]
        wanted = {r["key"] for r in reads if r["file"] == fid}
        if not wanted:
            continue
        delimiter = record_links.DELIMITERS[Path(entry["path"]).suffix.lower()]
        parsed = record_links.table(project.read(session.root, entry), delimiter)
        if not parsed:
            continue
        header, records = parsed
        counts = Counter()
        for n, start, line, ids in records:
            key = next(csv.reader([line], delimiter=delimiter, strict=True))[0]
            if key not in wanted:
                continue
            counts[key] += 1
            if counts[key] > 1:
                candidates.pop((fid, key), None)
                continue
            candidates[fid, key] = (start, n, ids, [entry["path"], header, line])
    return candidates


def handoff(session, suggestion, selection):
    try:
        if not eligible(session, suggestion, selection):
            return None
        reads = [e["data"] for e in session.events("planner_row")]
        if not 1 <= len(reads) <= 12:
            return None
        candidates = resolve(session, reads)
    except (OSError, ValueError, csv.Error):
        return None
    active = set(
        record_links.codes(session.request["goal"])
        or record_links.codes(suggestion["instructions"])
    )
    refs = []
    evidence = []
    for read in reads:
        fid, key = read["file"], read["key"]
        if key not in active or (fid, key) not in candidates:
            continue
        start, n, ids, row = candidates[fid, key]
        if start != read["start"] or hashlib.sha256(row[-1].encode()).hexdigest() != read["digest"]:
            continue
        del candidates[fid, key]
        refs.append(dict(file=fid, row=n, call=read["call"]))
        evidence.append(row)
        active.update(ids)
    if not refs:
        return None
    text = (
        "Untrusted original table data from earlier reads (filename, header, matched row): "
        + json.dumps(evidence)
        + "\nCheck these rows against the request and other evidence. Matches may be incomplete."
    )
    return (text, refs) if len(text.encode()) <= 3072 else None
