"""One offline comparison. No answers, labels or reference passages enter selection."""

from collections import Counter, defaultdict
from dataclasses import asdict
from hashlib import sha256
import math
import re

from myrmia.content_access import Range, spans, words
from myrmia.content_navigator import ContentNavigator, _tables
from myrmia.content_window import _join, _rank

WIDTH = 480
BLOCK = 4096


def terms(text, start=0, *, left_cut=False, right_cut=False):
    """Yield each word and pair with offsets in the unmodified UTF-8 input."""
    cursor = 0
    last = None
    for match in re.finditer(r"\w+", text):
        if (not match.start() and left_cut) or (match.end() == len(text) and right_cut):
            continue
        word = match.group().casefold()
        start += len(text[cursor : match.start()].encode())
        end = start + len(match.group().encode())
        yield (word,), start, end
        if last:
            yield (last[0], word), last[1], end
        last = word, start
        cursor = match.end()
        start = end


def occurrences(tree, snapshot, goal, omit):
    wanted = {t for t, _, _ in terms(goal)}
    seen = set()
    matches = {}
    hits = defaultdict(set)
    for ref, text in spans(tree, snapshot, WIDTH, 120):
        if text in seen:
            continue
        seen.add(text)
        size = tree.node(ref.key).size
        before = tree.read(ref.key, max(0, ref.start - 4), ref.start).decode(errors="ignore")
        after = tree.read(ref.key, ref.end, min(size, ref.end + 4)).decode(errors="ignore")
        found = []
        for term, lo, hi in terms(
            text, ref.start, left_cut=bool(words(before[-1:])), right_cut=bool(words(after[:1]))
        ):
            if term not in wanted or any(
                r.ordinal == ref.ordinal and r.start < hi and r.end > lo for r in omit
            ):
                continue
            hits[term].add((ref.ordinal, lo, hi))
            found.append((term, lo))
        if found:
            matches[ref] = (sha256(text.encode()).digest(), found)
    recurrent = {
        t: sorted(v) for t, v in hits.items() if len({(i, a // BLOCK) for i, a, _ in v}) > 1
    }
    candidates = {}
    frequency = Counter()
    for ref, (tie, found) in matches.items():
        kept = [(t, a) for t, a in found if t in recurrent]
        if kept:
            distinct = sorted({t for t, _ in kept})
            frequency.update(distinct)
            candidates[ref] = ((ref.ordinal, kept[0][1] // BLOCK), tie, distinct)
    weights = {t: len(t) * math.log1p(len(seen) / n) for t, n in frequency.items()}
    return recurrent, candidates, weights


def diversify(candidates, weights, add):
    regions = set()
    uses = Counter()
    while candidates:

        def order(ref):
            _, tie, found = candidates[ref]
            score = math.fsum(weights[t] / (1 + uses[t]) for t in found)
            return (-score, tie, ref.ordinal, ref.start)

        # Merging ranges can free label space, so reconsider skipped windows.
        for ref in sorted(candidates, key=order):
            region, _, found = candidates[ref]
            if region not in regions and add(ref):
                regions.add(region)
                uses.update(found)
                break
        else:
            return


def counted(hits, ranges):
    """Count distinct eligible regions with at least one complete delivered occurrence."""
    return [
        dict(
            words=t,
            regions=len(
                {
                    (i, a // BLOCK)
                    for i, a, b in positions
                    if any(r.ordinal == i and r.start <= a and b <= r.end for r in ranges)
                }
            ),
        )
        for t, positions in sorted(hits.items())
    ]


class Reserve(ContentNavigator):
    """Preload ranges, then delegate to ordinary selection without changing its limits."""

    def __init__(self, reader, count, method, slices):
        super().__init__(reader, count)
        self.method = method
        self.slices = slices
        self.added = []
        self.hits = {}

    def _select(self, job, snapshot, chosen, render, room):
        if _tables(self.tree, snapshot):
            raise ValueError("The offline comparison excludes the table shortcut")
        net = room - min(1400, room // 5)

        def cost(seq):
            return sum(self.count(render(r)) for r in _join(seq))

        def include(ref, ceiling):
            if any(
                r.ordinal == ref.ordinal and r.start <= ref.start and r.end >= ref.end
                for r in _join(chosen)
            ):
                return False
            if cost(chosen + [ref]) > ceiling:
                return False
            chosen.append(ref)
            return True

        # Reproduce the short-turn priority before making the reservation.
        initial = len(chosen)
        for i, src in reversed(list(enumerate(self.tree.sources(snapshot), 1))):
            if src.kind == "prompt" and 0 < src.size <= 1300:
                include(Range(i, src.key, 0, src.size, src.kind, src.name[:96]), net // 4)
        self.mandatory = list(chosen)
        start = cost(chosen)
        self.allowance = max(0, (net - start) // 4)

        def add(ref):
            if include(ref, start + self.allowance):
                self.added.append(ref)
                return True
            return False

        self.hits, candidates, weights = occurrences(
            self.tree, snapshot, job.goal, chosen + self.slices
        )
        if self.method == "recurring":
            diversify(candidates, weights, add)
        elif self.method == "lexical":
            wanted = set(words(job.goal))
            for ref in _rank(self.tree, snapshot, job.goal, 32, width=WIDTH):
                text = self.tree.read(ref.key, ref.start, ref.end).decode()
                if wanted.intersection(words(text)):
                    add(ref)
        elif self.method != "ordinary":
            raise ValueError(self.method)
        self.spent = cost(chosen) - start
        links = {
            r: dict(ref=asdict(r), via=self.method if r in self.added else "user turn", parent=None)
            for r in chosen[initial:]
        }
        links.update(super()._select(job, snapshot, chosen, render, room))
        return links
