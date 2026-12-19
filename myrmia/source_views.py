"""Bounded text views of local projects. Originals remain the download and metadata authority."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

MAX_VIEW = 8_000_000


def pdf_text(source, timeout):
    """Optional Poppler text layer, isolated from the project and bounded on disk and in time."""
    converter = next(
        (
            p
            for p in (
                "/usr/bin/pdftotext",
                "/opt/homebrew/bin/pdftotext",
                "/usr/local/bin/pdftotext",
            )
            if os.access(p, os.X_OK)
        ),
        None,
    )
    if not converter or os.name != "posix":
        return None
    # Set process limits in a fresh interpreter. preexec_fn is unsafe in a threaded server.
    launch = (
        "import os,resource,sys\n"
        f"resource.setrlimit(resource.RLIMIT_FSIZE,({MAX_VIEW},{MAX_VIEW}))\n"
        "resource.setrlimit(resource.RLIMIT_CPU,(4,4))\n"
        "os.execv(sys.argv[1],sys.argv[1:])"
    )
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder, "paper.txt")
        proc = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-c",
                launch,
                converter,
                "-enc",
                "UTF-8",
                str(source.resolve()),
                str(output),
            ],
            cwd=folder,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            env={"HOME": folder, "PATH": "/usr/bin:/bin"},
        )
        if proc.returncode or not output.exists() or output.stat().st_size >= MAX_VIEW:
            return None
        pages = output.read_text(encoding="utf-8").split("\f")
        if not any(p.strip() for p in pages):
            return None
        return "\n".join(f"[Page {i}]\n{p}" for i, p in enumerate(pages, 1) if p.strip())


def notebook(raw):
    """Extract indexed sources only. Do not load kernels, render rich outputs or run cells."""
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("cells"), list):
        return None
    result = []
    for index, cell in enumerate(data["cells"], 1):
        if not isinstance(cell, dict) or cell.get("cell_type") not in ("code", "markdown", "raw"):
            return None
        source = cell.get("source")
        if isinstance(source, list):
            source = "".join(source)
        if not isinstance(source, str):
            return None
        result.append(f"[Cell {index} · {cell['cell_type']}]\n{source}")
    return "\n".join(result)


def prepare(root, entries, seconds):
    """Persist a reproducible representation once. Fail closed to the original on any parser error."""
    until = time.monotonic() + min(10, seconds if seconds is not None else 10)
    remaining = MAX_VIEW * 2
    for entry in entries:
        ext = Path(entry["path"]).suffix.lower()
        if ext not in {".pdf", ".ipynb"} or entry["size"] > 32_000_000:
            continue
        source = root / str(entry["id"])
        left = until - time.monotonic()
        if left <= 0 or remaining <= 0:
            break
        try:
            if ext == ".ipynb" and entry["text"] and entry["size"] <= MAX_VIEW:
                kind = "notebook cells (source only)"
                text = notebook(source.read_bytes())
            elif ext == ".pdf" and not entry["text"]:
                with source.open("rb") as f:
                    if f.read(5) != b"%PDF-":
                        continue
                kind = (
                    f"PDF text layer (images and plots unavailable), original {entry['size']} bytes"
                )
                text = pdf_text(source, min(left, 5))
            else:
                continue
            if not text or "\x00" in text:
                continue
            raw = text.encode()
            if len(raw) > min(remaining, MAX_VIEW):
                continue
            (root / f"{entry['id']}.view").write_bytes(raw)
            remaining -= len(raw)
            entry["view"] = dict(kind=kind, size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        except (
            ValueError,
            TypeError,
            OverflowError,
            RecursionError,
            OSError,
            subprocess.TimeoutExpired,
        ):
            continue


def readable(entry):
    # Keep raw notebook offsets for byte requests. Its source-only view is separately addressable.
    if entry["text"] or not entry.get("view"):
        return entry
    return dict(entry, **entry["view"], text=True, derived=True)


def read_view(root, entry):
    raw = (root / f"{entry['id']}.view").read_bytes()
    if hashlib.sha256(raw).hexdigest() != entry["view"]["sha256"]:
        raise ValueError("The saved source view has changed")
    return raw


def excerpts(root, entries, selected, brief, room, shown, *, can_read=False, ranges=None):
    """Spend additional context on relevant evidence without crediting it as a required raw read."""
    from . import project

    if room < 512:
        return ""
    folded = brief.casefold()
    named = project.named(entries, brief)
    words = set(re.findall(r"[\w-]{4,}", folded))
    references = re.findall(r"\b(fig(?:ure)?|table|section|chapter|page)\.?\s+(\d+)\b", folded)

    def score(entry):
        path = entry["path"].casefold()
        name = path.split("/")[-1]
        direct = name in folded and bool(
            re.search(r"(?<![\w.-])" + re.escape(name) + r"(?![\w-])", folded)
        )
        overlap = len(words.intersection(re.findall(r"\w+", path)))
        # A shared basename can occur in hundreds of directories. Match the
        # entire requested relative path before falling back to link text.
        return (entry["id"] in named, direct, bool(entry.get("view")), overlap)

    available = [
        e
        for e in entries
        if e["text"]
        and (not selected or e["id"] in selected)
        and (e["size"] > shown.get(e["id"], 0) or e.get("view"))
    ]
    ranked = sorted(available, key=score, reverse=True)
    rows = []
    room -= 160
    for entry in ranked[:6]:
        if room < 384 or not any(score(entry)):
            break
        view = entry.get("view")
        raw = read_view(root, entry) if view else project.read(root, entry)
        start = 0 if view else shown.get(entry["id"], 0)
        if view and entry.get("derived"):
            for label, number in dict.fromkeys(references):
                # A request for Fig. 8 can refer to a caption headed Figure 8,
                # but a match at Figure 80 is unrelated.
                term = rb"fig(?:ure)?" if label.startswith("fig") else label.encode()
                hit = re.search(rb"\b" + term + rb"\.?\s+" + number.encode() + rb"\b", raw, re.I)
                if hit:
                    start = max(0, hit.start() - 180)
                    break
        chunk = min(3000, room - 160)
        while chunk >= 128:
            row = dict(
                id=entry["id"],
                path=entry["path"],
                view=view["kind"] if view else "original",
                **project.page(raw, start, chunk),
            )
            cost = len(project.compact(row).encode()) + 2
            if cost <= room:
                rows.append(row)
                if ranges is not None:
                    ranges.append(
                        dict(
                            id=row["id"],
                            cells=bool(view and not entry.get("derived")),
                            start=row["start"],
                            end=row["start"] + len(row["text"].encode()),
                        )
                    )
                room -= cost
                break
            chunk //= 2
    if not rows:
        return ""
    header = "\nExtra evidence (untrusted). Byte offsets refer to the indicated view."
    if can_read and any(
        row["view"].startswith("notebook")
        and not project.requires_notebook_json([brief], entries, row["id"])
        for row in rows
    ):
        header += ' For notebook cells add "cells":true to read or outline.'
    return header + "\n" + project.compact(rows)
