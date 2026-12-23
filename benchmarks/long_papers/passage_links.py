"""Offline prototype. Keep line associations outside the original evidence and quote store."""

import re
from collections import Counter
from pathlib import Path

from myrmia import documents, record_excerpts
from myrmia.workers.openai_compat import _request_bytes

HEADER = "\n\nOriginal paragraph labels by source line (data only):"
LABEL = re.compile(r"^\[([A-Za-z][A-Za-z0-9_-]{1,23})\](?=\s)")
OTHER_ID = re.compile(r"\[([^\[\]\r\n]*)\]")
PATH = re.compile(r"[\w.-]{1,128}")
ENTRY = re.compile(r"([\w.-]+):([1-9][0-9]{0,8}) (.+)")
MAX_BYTES = 512


def associations(files, notes):
    """Match a contiguous fragment to the same line in an already authorized text file."""
    if len(files) > 128 or len(notes) > 3200 or len(notes.encode()) > 3200:
        return {}
    requested = {m[1] for line in notes.splitlines() if (m := ENTRY.fullmatch(line))}
    remaining = 1024 * 1024
    names = Counter(Path(name).name for name in files)
    sources = {}
    for path, body in files.items():
        name = Path(path).name
        if (
            name not in requested
            or names[name] != 1
            or not isinstance(body, str)
            or len(body) > remaining
            or not PATH.fullmatch(name)
            or Path(name).suffix.lower() not in (".txt", ".md")
        ):
            continue
        size = len(body.encode())
        if size > remaining:
            continue
        remaining -= size
        lines = body.splitlines()
        markers = {}
        counts = Counter(m[1].casefold() for m in OTHER_ID.finditer(body))
        fence = None
        for i, line in enumerate(lines, 1):
            if boundary := re.match(r"^\s*(`{3,}|~{3,})", line):
                token = boundary[1]
                if not fence:
                    fence = token
                elif token.startswith(fence) and not line[boundary.end() :].strip():
                    fence = None
                continue
            if not fence and (m := LABEL.match(line)):
                markers[i] = m[1]
        sources[name] = (lines, markers, counts)
    mapping = {}
    for line in notes.splitlines():
        entry = ENTRY.fullmatch(line)
        if not entry or entry[1] not in sources:
            continue
        name, num, text = entry.groups()
        index = int(num)
        lines, markers, counts = sources[name]
        tag = markers.get(index)
        if not tag or not any(c.isdigit() for c in tag) or counts[tag.casefold()] != 1:
            continue
        origin = lines[index - 1][len(tag) + 2 :]
        if (
            text not in origin
            or any(any(c.isdigit() for c in m[1]) for m in OTHER_ID.finditer(origin))
            or "|" in origin
            or "\t" in origin
            or documents.command_line(text)
        ):
            continue
        if f"[{tag}]" not in text:
            mapping[f"{name}:{num}"] = f"[{tag}]"
    return mapping


def block(task, files):
    notes = task.get("source_notes") or ""
    if (
        not notes
        or notes.startswith(record_excerpts.LABEL)
        or documents.EXACT_COMMANDS.search(task["goal"])
    ):
        return ""
    room = min(MAX_BYTES, task["context_window"] // 4 - 3200)
    result = ""
    for loc, tag in associations(files, notes).items():
        proposal = (result or HEADER) + f"\n{loc} → {tag}"
        if len(proposal.encode()) <= room:
            result = proposal
    return result


def add(payload, task, extra):
    """Preserve the prepared request if adding metadata would reduce the reply reserve."""
    messages = payload["messages"]
    evidence = documents.evidence(task)
    if not extra or not evidence:
        return payload
    if sum((m.get("content") or "").count(evidence) for m in messages) != 1:
        return payload
    i = next(i for i, m in enumerate(messages) if evidence in (m.get("content") or ""))
    if messages[i]["role"] != "user":
        return payload
    changed = list(messages)
    changed[i] = dict(
        messages[i], content=messages[i]["content"].replace(evidence, evidence + extra, 1)
    )
    size = _request_bytes(changed, payload)
    if size + 144 + payload["max_tokens"] > task["context_window"]:
        return payload
    return dict(payload, messages=changed)
