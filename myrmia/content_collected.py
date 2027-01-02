"""Opt-in writer that collects original words under a single heading per entry."""

from __future__ import annotations

from dataclasses import asdict, replace
from itertools import groupby

from .content_access import Range
from .content_claims import ClaimNavigator
from .content_evidence import shown_name, visible
from .content_navigator import ContentNavigator
from .content_reader import _IncompleteReply
from .content_window import _join


def _edges(tree, ref):
    """The reader's word matcher can leave out an adjacent sign, operator or quote."""
    left = tree.read(ref.key, max(0, ref.start - 4), ref.start)
    right = tree.read(ref.key, ref.end, min(tree.node(ref.key).size, ref.end + 4))

    def width(chars):
        n = 0
        for c in chars:
            if c.isspace() or c.isalnum() or c == "_":
                break
            n += len(c.encode())
        return n

    before = width(reversed(left.decode(errors="ignore")))
    after = width(right.decode(errors="ignore"))
    return replace(ref, start=ref.start - before, end=ref.end + after)


def _ordered(ranges, contributors):
    """Rank merged ranges by the first selection that contributed to each."""

    def rank(r):
        for i, part in enumerate(contributors):
            if (
                part.ordinal == r.ordinal
                and part.key == r.key
                and r.start <= part.start < part.end <= r.end
            ):
                return i, r.ordinal, r.start
        raise ValueError("Writer interval has no original selection")

    return sorted(ranges, key=rank)


def _lost(ordinary, retained):
    """Exact holes in the original writer's evidence, even for partial replacements."""
    for original in ordinary:
        at = original.start
        for r in retained:
            if (r.ordinal, r.key) != (original.ordinal, original.key) or r.end <= at:
                continue
            if r.start >= original.end:
                break
            if r.start > at:
                yield replace(original, start=at, end=r.start)
            at = max(at, r.end)
            if at >= original.end:
                break
        if at < original.end:
            yield replace(original, start=at)


def _message(job, tree, key, ranges):
    chunks = [
        job.prompt(
            "Ordered excerpts from original entries. Some entries may be absent. "
            "A line with … marks omitted text. Check who did what, exceptions and later corrections. "
            "Give the shortest complete answer supported by the originals."
        )
    ]
    for number, group in groupby(visible(tree, key, ranges), lambda item: item[0].ordinal):
        end = 0
        for ref, raw in group:
            if not end:
                chunks.append(f"\n\n[{number} {ref.kind} {shown_name(ref)!r}]")
            if ref.start > end:
                chunks.append("\n…")
            chunks.append("\n" + raw.decode())
            end = ref.end
        if end < tree.source(key, number - 1).size:
            chunks.append("\n…")
    return "".join(chunks)


def _pack(ordinary, direct, fits):
    """Return ordered original intervals, attempted insertions and fallback reason."""
    if not fits(ordinary):
        return ordinary, [], "ordinary overflow"
    union = _join(ordinary + direct)
    if fits(union):
        return union, [], None
    kept = _join(direct)
    if not fits(kept):
        return ordinary, [], "direct overflow"
    attempts = []
    for ref in ordinary:
        candidate = _join([*kept, ref])
        accepted = fits(candidate)
        attempts.append(accepted)
        if accepted:
            kept = candidate
    return kept, attempts, None


class CollectedNavigator(ClaimNavigator):
    """Keep located direct matches alongside ordinary selections when space allows.

    Set include_direct=False to change only the presentation of the ordinary
    ranges. This path does not solicit drafts, questions or interpretations.
    """

    def __init__(self, reader, count=None, *, include_direct=True):
        super().__init__(reader, count)
        if type(include_direct) is not bool:
            raise TypeError("Expected a boolean for include_direct")
        self.include_direct = include_direct

    def contribute(self, job, snapshot=None):
        self._matches = []
        self._chosen = []
        try:
            return super().contribute(job, snapshot)
        finally:
            del self._chosen, self._matches

    def _scan(self, key, goal):
        clues, related = super()._scan(key, goal)
        self._matches = [r for r, (strength, _) in clues.items() if strength == "direct"]
        return clues, related

    def _select(self, job, snapshot, chosen, render, room):
        # Keep the list itself. The ordinary reader can still pop the last
        # selection after measuring the merged message.
        self._chosen = chosen
        return super()._select(job, snapshot, chosen, render, room)

    def _deliver(self, key, message, job, links, ranges):
        contributors = self._chosen + [
            Range(**link["ref"]) for link in links if link["via"] == "complete paragraph"
        ]
        priority = _ordered(ranges, contributors)
        direct = self._matches if self.include_direct else []
        padded = [_edges(self.tree, r) for r in direct]

        def render(refs):
            return _message(job, self.tree, key, refs)

        def fits(refs):
            return self.count(render(sorted(refs, key=lambda r: (r.ordinal, r.start)))) <= self.room

        final, attempts, fallback = _pack(priority, padded, fits)
        final = _join(final)
        self.reader.record(
            dict(
                action="collect",
                key=key,
                include_direct=self.include_direct,
                contributors=list(map(asdict, contributors)),
                priority=list(map(asdict, priority)),
                direct=list(map(asdict, direct)),
                expanded=list(map(asdict, padded)),
                admissions=attempts,
                skipped=[asdict(r) for r, ok in zip(priority, attempts) if not ok],
                lost=list(map(asdict, _lost(ranges, final))),
                fallback=fallback,
            )
        )
        if fallback == "ordinary overflow":
            return ContentNavigator._deliver(self, key, message, job, links, ranges)
        self.reader.record(
            dict(action="ranges", key=key, path="collected", ranges=list(map(asdict, final)))
        )
        prompt = render(final)
        self.reader.record(
            dict(
                action="measure",
                key=key,
                tokens=self.count(prompt),
                reserve=self.limit * 2,
                template=256,
                window=self.reader.window,
            )
        )
        reply = self._ask("work", key, "1", prompt)
        if reply is None:
            raise _IncompleteReply("Incomplete or over-budget model response")
        return reply
