"""Read-only, run-local navigation of original passages and accepted summaries."""

import hashlib
import json
import re
import time
from pathlib import Path

from .artifacts import component


def lookup(
    store,
    rid,
    query="",
    *,
    kind="source",
    node="",
    scope="",
    limit=4,
    skip=0,
    offset=0,
    attempt=None,
    size=1024,
):
    """Search by phrase or navigate by a node ID. Offsets and bounds are UTF-8 bytes."""
    if (
        kind not in ("source", "summary", "outline")
        or scope not in ("", "section", "chapter", "file", "collection")
        or not isinstance(query, str)
        or len(query.encode()) > 256
        or not isinstance(node, str)
        or (node and not re.fullmatch(r"doc-[0-9]+", node))
        or not all(type(n) is int and n >= 0 for n in (skip, offset, limit))
        or not 1 <= limit <= 12
        or type(size) is not int
        or not 64 <= size <= 1024
    ):
        raise ValueError("Invalid document lookup")
    if kind == "source" and scope and scope != "section":
        raise ValueError("Source reads use section nodes. Search by filename or chapter instead.")
    if len(query.encode()) > size:
        raise ValueError("Query exceeds available passage size")
    with store.atomic():
        run = store.get_run(rid)
        if not run:
            raise ValueError("Unknown run")
        consumer = None
        if attempt:
            consumer = store.get_attempt(attempt)
            if (
                not consumer
                or consumer["run_id"] != rid
                or consumer["status"] != "dispatched"
                or store.get_task(consumer["task_id"])["status"] != "running"
                or run["status"] != "running"
                or (run["deadline"] and run["deadline"] <= time.time())
            ):
                raise ValueError("Document lookup is closed")
        root = Path(
            Path(store.state_dir).resolve(),
            "runs",
            component(rid),
            "inputs",
            component(run["root_task_id"]),
        )
        tasks = store.document_nodes(rid)
        rows = []
        term = query.casefold().strip()
        for task in tasks:
            key = task["id"].removeprefix(rid + ":")
            if node and key != node:
                continue
            meta = json.loads(task["document"])
            if scope and scope not in meta.get("scopes", []):
                continue
            title = meta["source"]
            version = None
            if kind == "source":
                if meta["level"] or "sha256" not in meta:
                    continue
                path = root / component(meta["file"])
                if path.resolve() != path.absolute() or not path.is_file():
                    raise ValueError("Saved input unavailable")
                with path.open("rb") as f:
                    f.seek(meta["start"])
                    raw = f.read(meta["end"] - meta["start"])
                if hashlib.sha256(raw).hexdigest() != meta["sha256"]:
                    raise ValueError("Saved input changed")
                content = raw.decode()
            elif kind == "summary":
                if task["status"] != "done":
                    continue
                version, content = store.published_summary(task["id"])
                if not version:
                    continue
            else:
                content = ""
            folded = content.casefold()
            pos = folded.find(term)
            if pos > 0 and len(content) != len(folded):
                # A casefold can expand one character into several (e.g. ß).
                width = 0
                for i, ch in enumerate(content):
                    width += len(ch.casefold())
                    if width > pos:
                        pos = i
                        break
            if term and pos < 0 and term not in title.casefold():
                continue
            if skip:
                skip -= 1
                continue
            if kind == "outline":
                rows.append(
                    dict(
                        node=key,
                        source=title,
                        level=meta["level"],
                        scopes=meta.get("scopes", []),
                        children=meta["children"],
                        parent=task["parent_id"].removeprefix(rid + ":")
                        if task["parent_id"] != run["root_task_id"]
                        else None,
                    )
                )
            else:
                raw = content.encode()
                start = offset
                if not offset and pos > 0:
                    start = max(
                        0, len(content[:pos].encode()) - min(size // 4, size - len(query.encode()))
                    )
                while start < len(raw) and raw[start] & 0xC0 == 0x80:
                    start += 1
                if start >= len(raw):
                    continue
                text = raw[start : start + size].decode(errors="ignore")
                end = start + len(text.encode())
                row = dict(
                    node=key,
                    source=title,
                    text=text,
                    offset=start,
                    next=end if end < len(raw) else None,
                )
                for field in ("file", "chapter"):
                    if meta.get(field):
                        row[field] = meta[field]
                if version:
                    row["version"] = version
                else:
                    row["bytes"] = [meta["start"] + start, meta["start"] + end]
                rows.append(row)
                if consumer:
                    if version:
                        store.link_summary(consumer, task["id"], version)
                    store.log_event(
                        rid,
                        consumer["task_id"],
                        "document_lookup",
                        dict(
                            attempt=attempt,
                            kind=kind,
                            node=key,
                            source=title,
                            version=version,
                            offset=start,
                            bytes=end - start,
                        ),
                    )
            if len(rows) >= limit:
                break
        return rows


def reader(store, rid, attempt):
    """Bind the capability to the dispatch, never to model-provided paths or run IDs."""

    def read(query="", *, kind="source", node="", scope="", limit=4, skip=0, offset=0, size=1024):
        return lookup(
            store,
            rid,
            query,
            kind=kind,
            node=node,
            scope=scope,
            limit=limit,
            skip=skip,
            offset=offset,
            attempt=attempt,
            size=size,
        )

    return read


def original_texts(store, rid):
    """Reopen inputs, checking all original sections and any uncovered gaps."""
    with store.atomic():
        run = store.get_run(rid)
        if not run:
            raise ValueError("Unknown run")
        root = (
            Path(store.state_dir).resolve()
            / "runs"
            / component(rid)
            / "inputs"
            / component(run["root_task_id"])
        )
        texts = {}
        ranges = {}
        digests = {}
        remaining = 12_000_000
        for row in store.document_nodes(rid):
            meta = json.loads(row["document"])
            if "file_sha256" in meta:
                digests[meta["file"]] = meta["file_sha256"]
            if meta["level"] or "sha256" not in meta:
                continue
            name = component(meta["file"])
            if name not in texts:
                path = root / name
                if path.resolve() != path.absolute() or not path.is_file():
                    raise ValueError("Saved input unavailable")
                with path.open("rb") as f:
                    texts[name] = f.read(remaining + 1)
                remaining -= len(texts[name])
                if remaining < 0:
                    raise ValueError("Saved input too large")
            ranges.setdefault(name, []).append((meta["start"], meta["end"]))
            data = texts[name][meta["start"] : meta["end"]]
            if hashlib.sha256(data).hexdigest() != meta["sha256"]:
                raise ValueError("Saved input changed")
    if not texts:
        raise ValueError("This run has no document tree")
    for name, raw in texts.items():
        if name in digests:
            if hashlib.sha256(raw).hexdigest() != digests[name]:
                raise ValueError("Saved input changed")
            continue
        end = 0
        for a, b in sorted(ranges[name]):
            if raw[end:a].strip():
                raise ValueError("Saved input changed")
            end = max(end, b)
        if raw[end:].strip():
            raise ValueError("Saved input changed")
    return {name: data.decode() for name, data in texts.items()}
