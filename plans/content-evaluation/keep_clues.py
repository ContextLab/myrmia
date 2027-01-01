"""Restore missing quotations without removing any prior writer input."""

from dataclasses import asdict
from myrmia.content_navigator import _around, _paragraph
from myrmia.content_window import _join


def extend(tree, ranges, shared, selected, direct, render, count, *, room):
    """All ranges come from a single navigator and its fixed input snapshot.

    Keep the assignment's shared direction slices separate from excerpt ranges.
    Each candidate must fit after rendering all ranges in their final order.
    """
    current = list(ranges)
    message = render(current)
    if count(message) > room:
        raise ValueError("Original message exceeds available space")
    log = []

    def covered(r):
        return any(
            (a.ordinal, a.key) == (r.ordinal, r.key) and a.start <= r.start and r.end <= a.end
            for group in (current, shared)
            for a in group
        )

    def add(r, parent, reason):
        nonlocal current, message
        if covered(r):
            return False
        expanded = _join([*current, r])
        candidate = render(expanded)
        fits = count(candidate) <= room
        log.append(dict(reason=reason, source=asdict(parent), range=asdict(r), fits=fits))
        if fits:
            current, message = expanded, candidate
        return fits

    def expand(r):
        paragraph = _paragraph(tree, r)
        if paragraph and add(paragraph, r, "paragraph"):
            return
        for size in (160, 80, 40):
            if add(_around(tree, r, size), r, "nearby"):
                return

    def later(r):
        return -r.ordinal, -r.start

    def rank(r):
        return selected[r]["rank"], later(r)

    for reason, refs in [
        ("selected", sorted(selected, key=rank)),
        ("direct", sorted((r for r in direct if r not in selected), key=later)),
    ]:
        missing = [r for r in refs if not covered(r)]
        for r in missing:
            add(r, r, reason)
        # Filling a gap can eliminate a label and cost less than a bare insertion.
        for r in missing:
            expand(r)
    return current, message, log
