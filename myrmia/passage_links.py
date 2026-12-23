"""Optional source line labels for hierarchical document answers and their reviews."""

import re
from collections import Counter
from pathlib import Path

from . import documents, ollama_review, project, record_excerpts
from .workers.openai_compat import _request_bytes

HEADER = "\n\nOriginal paragraph labels by source line (data only):"
LABEL = re.compile(r"^\[([A-Za-z][A-Za-z0-9_-]{1,23})\](?=\s)")
OTHER_ID = re.compile(r"\[([^\[\]\r\n]*)\]")
PATH = re.compile(r"[\w.-]{1,128}")
ENTRY = re.compile(r"([\w.-]+):([1-9][0-9]{0,8}) (.+)")
MAX_BYTES = 512
MAX_SOURCE = 1024 * 1024
MAX_FILES = 128


def _requested(notes):
    return {m[1] for line in notes.splitlines() if (m := ENTRY.fullmatch(line))}


def associations(files, notes):
    """Match a contiguous fragment to the same line in an already authorized text file."""
    if len(files) > MAX_FILES or len(notes) > 3200 or len(notes.encode()) > 3200:
        return {}
    requested = _requested(notes)
    remaining = MAX_SOURCE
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
    ambiguous = set()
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
        locator = f"{name}:{num}"
        original = lines[index - 1]
        # Neighbor expansion can put several passages under one locator.
        # A single conflicting fragment makes the entire association unsafe.
        if text not in original:
            ambiguous.add(locator)
            continue
        origin = original[len(tag) + 2 :]
        if (
            text not in origin
            or any(any(c.isdigit() for c in m[1]) for m in OTHER_ID.finditer(origin))
            or "|" in origin
            or "\t" in origin
            or documents.command_line(text)
        ):
            continue
        if f"[{tag}]" not in text:
            mapping[locator] = f"[{tag}]"
    return {k: v for k, v in mapping.items() if k not in ambiguous}


def _eligible(task):
    notes = task.get("source_notes") or ""
    return (
        notes
        and notes != documents.NO_EXCERPTS
        and not notes.startswith(record_excerpts.LABEL)
        and not documents.EXACT_COMMANDS.search(task["goal"])
    )


def block(task, files):
    if not _eligible(task):
        return ""
    room = min(MAX_BYTES, task["context_window"] // 4 - 3200)
    result = ""
    for loc, tag in associations(files, task["source_notes"]).items():
        proposal = (result or HEADER) + f"\n{loc} → {tag}"
        if len(proposal.encode()) <= room:
            result = proposal
    return result


def prepare(session, worker, task, selected):
    """Read selected, identity-checked originals only on the local text route."""
    options = session.request["options"]
    if (
        options.get("paragraph_labels") is not True
        or not options.get("sole_model")
        or options.get("format") != "auto"
        or any(
            options.get(k)
            for k in (
                "allow_cloud",
                "has_project",
                "shared_pool",
                "page_data",
                "project_tokenizer",
                "queue_only",
            )
        )
        or not (
            ollama_review.eligible(worker)
            or (worker.get("ollama") and worker.get("model") == ollama_review.MODEL)
        )
        or worker.get("reasoning", "auto") != "auto"
        or task.get("reply_name") != "response.txt"
        or not _eligible(task)
        or any(
            task.get(k)
            for k in ("parent_id", "document", "paged", "page_plan", "expected", "check_cmd")
        )
    ):
        return None
    files = {}
    remaining = MAX_SOURCE
    if len(session.files) > MAX_FILES:
        return ("", "")
    requested = _requested(task["source_notes"])
    names = Counter(Path(e["path"]).name.casefold() for e in session.files)
    for entry in session.files:
        name = entry["path"]
        if (
            (selected is not None and entry["id"] not in selected)
            or not entry["text"]
            or entry.get("derived")
            or not PATH.fullmatch(name)
            or names[name.casefold()] != 1
            or Path(name).suffix.lower() not in (".md", ".txt")
            or entry["size"] > remaining
            or name not in requested
        ):
            continue
        remaining -= entry["size"]
        try:
            files[name] = project.read(session.root, entry, limit=entry["size"]).decode()
        except (OSError, ValueError):
            return ("", "")
    return documents.evidence(task), block(task, files)


def fit(payload, candidate, window):
    """Change only the outgoing copy. Record character offsets in the first user message."""
    evidence, extra = candidate
    messages = payload["messages"]
    omitted = dict(included=False)
    if not extra or not evidence:
        return payload, dict(omitted, reason="no matching labels")
    if sum((m.get("content") or "").count(evidence) for m in messages) != 1:
        return payload, dict(omitted, reason="missing or repeated evidence")
    i = next((i for i, m in enumerate(messages) if m["role"] == "user"), None)
    if i is None or evidence not in messages[i]["content"]:
        return payload, dict(omitted, reason="outside original prompt")
    text = messages[i]["content"]
    start = text.index(evidence) + len(evidence)
    changed = list(messages)
    changed[i] = dict(messages[i], content=text[:start] + extra + text[start:])
    size = _request_bytes(changed, payload)
    if size + 144 + payload["max_tokens"] > window:
        return payload, dict(omitted, reason="reply reserve")
    return dict(payload, messages=changed), dict(
        included=True, span=[start, start + len(extra)], bytes=len(extra.encode())
    )
