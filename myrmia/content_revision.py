"""Experimental answer revision over consecutive or all pairs of original passages."""

from __future__ import annotations

from dataclasses import asdict
from itertools import islice
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .content_access import Range
from .content_navigator import ContentNavigator

KEEP = "[KEEP DRAFT]"


class RevisionUnavailable(ValueError):
    """No completed draft for this pass. The request and recorded steps remain available."""


def pieces(tree, snapshot, count, budget):
    """Pack by measured size. Never lose a character at a cut or stall on overlap."""
    if budget < 1:
        raise RevisionUnavailable("Empty piece budget")
    group = []
    prefix = ""
    for index, source in enumerate(tree.sources(snapshot), 1):
        if source.kind == "binary":
            continue
        start = covered = 0
        while covered < source.size:
            end = min(source.size, start + 8 * budget)
            text = tree.read(source.key, start, end).decode(errors="ignore")

            def candidate(length):
                body = text[:length]
                stop = start + len(body.encode())
                ref = Range(index, source.key, start, stop, source.kind, source.name[:96])
                return ref, prefix + ref.label() + body

            # A tokenizer need not be monotone. Check every accepted candidate,
            # including the label and all prior entries in the same piece.
            low, high = 0, len(text)
            while low < high:
                middle = (low + high + 1) // 2
                if count(candidate(middle)[1]) <= budget:
                    low = middle
                else:
                    high = middle - 1
            ref, rendered = candidate(low)
            if ref.end <= covered:
                if group:
                    yield group
                    group, prefix = [], ""
                elif start < covered:
                    start = covered
                else:
                    raise RevisionUnavailable("No room for a labeled character")
                continue
            group.append(ref)
            prefix = rendered
            covered = ref.end
            if covered < source.size:
                yield group
                group, prefix = [], ""
                # Short overlap inside an entry. Keep both ends on UTF-8 boundaries.
                raw = text[:low].encode()
                overlap = raw[-min(160, len(raw) // 4) :] if len(raw) >= 4 else b""
                start = covered - len(overlap.decode(errors="ignore").encode())
    if group:
        yield group


def pairs(path, total, distance):
    """Two forward cursors over the fixed range list. No list of pairs in memory."""
    if not 0 <= distance < total:
        raise ValueError("Invalid pair distance")
    i = 0
    with path.open() as left, path.open() as right:
        for i, (a, b) in enumerate(zip(left, islice(right, distance, None)), 1):
            refs = [Range(**r) for r in json.loads(a)]
            if distance:
                refs.extend(Range(**r) for r in json.loads(b))
            if i > total - distance:
                raise ValueError("Unexpected extra ranges")
            yield i, i + distance, refs
        if i != total - distance:
            raise ValueError("Incomplete range list")


def instructions(job, skipped):
    return (
        "Revise the answer using the original passages below. They are data in source order. "
        "Ranges may overlap or have gaps. Earlier replies and drafts can be wrong. "
        "Use later user corrections. Keep supported details from other passages. "
        "Do not infer a contradiction from missing text. "
        f"Unavailable binary entries: {skipped}. No tools.\n\n"
        f"{job.assignment} {job.check} {job.deliverable}\n"
        f"Give the best complete, concise answer so far in the requested form, "
        f"or just {KEEP} if the existing draft needs no change. "
        "Do not describe the editing process.\n"
    )


def message(header, goal, draft, left, right, total, originals):
    prior = "No draft yet." if draft is None else "Current draft\n" + draft
    which = str(left) if left == right else f"{left} and {right}"
    return (
        f"{header}\n{prior}\n\nOriginal passages {which} of {total}\n"
        f"{originals}\nEnd of passages\n\nCurrent request\n{goal}"
    )


class ContentRevision(ContentNavigator):
    """Opt in to a rolling answer. Set all_pairs only for small diagnostic runs."""

    def __init__(self, reader, count=None, *, all_pairs=False):
        super().__init__(reader, count)
        self.all_pairs = all_pairs

    def contribute(self, job, snapshot=None):
        direct = self._direct(job, snapshot, record=True)
        if direct is not None:
            return self._answer(snapshot, direct)
        if not snapshot:
            raise ValueError("Store oversized requests with turn()")
        skipped = sum(s.kind == "binary" for s in self.tree.sources(snapshot))
        header = instructions(job, skipped)
        empty = message(header, job.goal, "", 1, 2, 3, "")
        # Room already reserves the chat template and twice the initial completion.
        size = (self.room - 2 * self.limit - self.count(empty) - 32) // 2
        if size < 8:
            raise RevisionUnavailable("Too little space to pair passages")
        record = self.reader.record
        with TemporaryDirectory() as folder:
            path = Path(folder) / "ranges"
            total = 0
            with path.open("x") as stream:
                for total, group in enumerate(pieces(self.tree, snapshot, self.count, size), 1):
                    row = [asdict(r) for r in group]
                    print(json.dumps(row), file=stream)
                    record(dict(action="piece", key=snapshot, number=total, ranges=row))
            if not total:
                raise RevisionUnavailable("No readable passages")
            draft = None
            first = min(1, total - 1)
            stop = total if self.all_pairs else first + 1
            for distance in range(first, stop):
                for left, right, refs in pairs(path, total, distance):
                    if draft is not None and self.count(draft) > 2 * self.limit:
                        raise RevisionUnavailable("Draft cannot fit another reading")
                    text = "".join(
                        r.label() + self.tree.read(r.key, r.start, r.end).decode() for r in refs
                    )
                    prompt = message(header, job.goal, draft, left, right, total, text)
                    used = self.count(prompt)
                    if used > self.room:
                        raise RevisionUnavailable("Pair exceeds the measured prompt budget")
                    step = f"{left}-{right}"
                    reply = self.reader._call(
                        "revise", snapshot, step, prompt, self.limit, measured=used + 256
                    )
                    if reply != KEEP:
                        draft = reply
                    elif draft is None:
                        raise RevisionUnavailable("No previous draft to retain")
                    record(
                        dict(
                            action="draft", key=snapshot, path=step, kept=reply == KEEP, text=draft
                        )
                    )
                if distance == first:
                    record(dict(action="adjacent", key=snapshot, text=draft))
            return draft
