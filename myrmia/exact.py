"""Exhaustive literal retrieval, independent of prompts, task limits and model output."""

from itertools import chain, groupby
import json
from pathlib import Path

BLOCK = 65536
CONTEXT = 160


def chunks(stream, length=None):
    """Read bounded blocks. A short upload must never be reported as complete."""
    while length is None or length:
        chunk = stream.read(BLOCK if length is None else min(BLOCK, length))
        if chunk is None:
            raise BlockingIOError("Source is not ready")
        if not chunk:
            if length:
                raise ValueError("Source ended before its declared length")
            break
        yield chunk
        if length is not None:
            length -= len(chunk)


def matches(name, blocks, query, *, ignore_ascii_case=False, context=CONTEXT):
    """Partition candidate start offsets, including overlaps, into disjoint windows."""
    if not isinstance(query, str) or not query:
        raise ValueError("Enter a nonempty literal")
    needle = query.encode()
    if ignore_ascii_case:
        needle = needle.lower()
    width = len(needle)
    pending = bytearray()
    base = start = 0
    # Wait for a full query and excerpt to the right of each candidate.
    # Amortize copying the carry even when a query spans many blocks.
    for block in chain(blocks, (None,)):
        if block is not None:
            pending.extend(block)
            if len(pending) < 2 * (width + context) + 4096:
                continue
        data = bytes(pending)
        haystack = data.lower() if ignore_ascii_case else data
        stop = len(data) - width + 1 - (context if block is not None else 0)
        pos = start
        while pos < stop:
            hit = haystack.find(needle, pos, stop + width - 1)
            if hit < 0:
                break
            end = hit + width
            left = max(0, hit - context)
            while left < hit and data[left] & 0xC0 == 0x80:
                left += 1
            yield dict(
                file=name,
                excerpt_start=base + left,
                start=base + hit,
                end=base + end,
                text=data[left : end + context].decode(errors="ignore"),
            )
            pos = hit + 1
        if block is not None:
            discard = max(0, stop - context)
            del pending[:discard]
            base += discard
            start = stop - discard


def find_exact(paths, query, *, ignore_ascii_case=False):
    """Yield every match in path order. Byte ranges are zero-based and half-open."""
    if isinstance(paths, (str, Path)):
        paths = [paths]
    for path in map(Path, paths):
        with path.open("rb") as stream:
            yield from matches(
                str(path), chunks(stream), query, ignore_ascii_case=ignore_ascii_case
            )


def extract_value(paths, marker, *, until="\n"):
    """Return the text after one unique literal marker through the next delimiter, excluded."""
    if not until:
        raise ValueError("Supply a nonempty value delimiter")
    hits = find_exact(paths, marker)
    try:
        match = next(hits, None)
        if not match:
            raise ValueError("Marker missing")
        if next(hits, None):
            raise ValueError("Ambiguous marker. More than one occurrence.")
    finally:
        hits.close()
    with Path(match["file"]).open("rb") as source:
        source.seek(match["end"])
        stop = next(matches(match["file"], chunks(source), until, context=0), None)
        if not stop:
            raise ValueError("Missing closing delimiter")
        source.seek(match["end"])
        data = source.read(stop["start"])
        if len(data) != stop["start"]:
            raise ValueError("Source changed during extraction")
        return data.decode()


def run_matches(store, rid, query, *, ignore_ascii_case=False):
    """Stream immutable pages of a run. Never hold a database lock across a yield."""

    def rows():
        with store._lock:
            manifest = store._conn.execute(
                "SELECT detail FROM events WHERE run_id=? AND type='pages_indexed' LIMIT 1", (rid,)
            ).fetchone()
        if not manifest:
            raise ValueError("Source manifest missing")
        expected = json.loads(manifest["detail"])
        pos = size = 0
        while True:
            with store._lock:
                batch = store._conn.execute(
                    "SELECT seq,file,body FROM source_pages WHERE run=? AND seq>=? ORDER BY seq LIMIT 32",
                    (rid, pos),
                ).fetchall()
            if not batch:
                if (pos, size) != (expected["pages"], expected["bytes"]):
                    raise ValueError("Source pages are incomplete")
                return
            for row in batch:
                if row["seq"] != pos:
                    raise ValueError("Source pages are missing")
                pos += 1
                size += len(row["body"])
                yield row

    run = store.get_run(rid)
    if not run:
        raise ValueError("Unknown run")
    if store.get_task(run["root_task_id"]).get("paged"):
        for name, group in groupby(rows(), key=lambda r: r["file"]):
            yield from matches(
                name, (r["body"] for r in group), query, ignore_ascii_case=ignore_ascii_case
            )
    else:
        from .library import original_texts

        for name, body in original_texts(store, rid).items():
            yield from matches(name, [body], query, ignore_ascii_case=ignore_ascii_case)


def result_page(hits, skip, locate=None):
    """Consume to EOF even for a full result page. Never mistake a preview for the count."""
    if type(skip) is not int or skip < 0:
        raise ValueError("Invalid result offset")
    rows = []
    total = 0
    for total, hit in enumerate(hits, 1):
        if total > skip and len(rows) < 20:
            if locate:
                hit["nodes"] = list(locate(hit))
            rows.append(hit)
    return dict(rows=rows, total=total, skip=skip)
