"""Search a fixed set of original bytes, then locate literal quotes in the shown text."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, replace
import heapq
from itertools import zip_longest
import math

from .content_access import Range, spans, words
from .content_window import _join


def shown_name(ref):
    """Use only the characters the original writer could see in Range.label()."""
    length = len(ref.name)
    name = ref.name
    while len(repr(name).encode()) > 240:
        length //= 2
        name = ref.name[:length] + "…"
    if f" {name!r} bytes " not in ref.label():
        raise ValueError("Unexpected source label")
    return name


def visible(tree, snapshot, ranges):
    """Copy the writer's actual ranges before branching. Offsets exclude the end."""
    ranges = list(ranges)
    result = []
    for ref in ranges:
        if (
            not isinstance(ref, Range)
            or any(type(v) is not int for v in (ref.ordinal, ref.start, ref.end))
            or not 0 < ref.ordinal <= tree.node(snapshot).count
        ):
            raise ValueError("Invalid range in writer input")
        node = tree.source(snapshot, ref.ordinal - 1)
        if (
            (ref.key, ref.kind, ref.name) != (node.key, node.kind, node.name[:96])
            or node.kind == "binary"
            or not 0 <= ref.start < ref.end <= node.size
        ):
            raise ValueError("Invalid reference in writer input")
        raw = tree.read(ref.key, ref.start, ref.end)
        raw.decode()
        result.append((ref, raw))
    if _join(ranges) != ranges:
        raise ValueError("Writer ranges must be ordered and merged")
    return tuple(result)


def _windows(pieces, width=960):
    """Only look at the already copied bytes, including when computing frequencies."""
    for ref, raw in pieces:
        at = 0
        while at < len(raw):
            text = raw[at : at + width].decode(errors="ignore")
            end = at + len(text.encode())
            yield replace(ref, start=ref.start + at, end=ref.start + end), text
            if end == len(raw):
                break
            at = end - width // 5
            while raw[at] & 0xC0 == 0x80:
                at += 1


def _ranked(windows, queries, limit=16):
    """Two passes with the same bounded search for both sources of windows."""
    terms = [words(q) for q in queries]
    wanted = {w for seq in terms for w in seq}
    seen = Counter()
    size = 0
    for _, text in windows():
        seen.update(set(words(text)) & wanted)
        size += 1
    weight = {w: math.log(1 + (size - seen[w] + 0.5) / (seen[w] + 0.5)) for w in wanted}
    heaps = [[] for _ in terms]
    for serial, (r, text) in enumerate(windows()):
        # Match ContentWindow._rank, including names and the preference for
        # user messages. The restricted branch must compute its own weights.
        tokens = words(text + " " + shown_name(r))
        present = set(tokens)
        pairs = set(zip(tokens, tokens[1:]))
        for seq, heap in zip(terms, heaps, strict=True):
            common = present.intersection(seq)
            value = sum(weight[w] for w in sorted(common))
            value += sum(
                (weight[a] + weight[b]) / 2 for a, b in zip(seq, seq[1:]) if (a, b) in pairs
            )
            if r.kind == "prompt":
                value += 1
            row = (value, serial, r)
            if len(heap) < limit:
                heapq.heappush(heap, row)
            elif row > heap[0]:
                heapq.heapreplace(heap, row)
    return [[r for _, _, r in sorted(h, reverse=True)] for h in heaps]


def excerpts(tree, snapshot, prior, queries, render, fits):
    """With tree=None search and render from the clipped writer inputs alone."""
    if tree is None:

        def windows():
            return _windows(prior)

        def body(ref):
            for p, raw in prior:
                if (
                    p.ordinal == ref.ordinal
                    and p.key == ref.key
                    and p.start <= ref.start
                    and ref.end <= p.end
                ):
                    return raw[ref.start - p.start : ref.end - p.start]
            raise ValueError("Range outside original writer input")
    else:

        def windows():
            return spans(tree, snapshot, 960, 192)

        def body(ref):
            return tree.read(ref.key, ref.start, ref.end)

    ranked = _ranked(windows, queries)
    ranked.append([r for r, _ in reversed(prior)])
    chosen = []
    pieces = ()
    seen = set()
    for row in zip_longest(*ranked):
        for r in row:
            if r is None or r in seen:
                continue
            seen.add(r)
            merged = _join(chosen + [r])
            if merged == chosen:
                continue
            candidate = tuple((ref, body(ref)) for ref in merged)
            if fits(render(candidate)):
                pieces = candidate
                chosen = merged
            elif not chosen:
                # A long job can leave less room than even the highest-ranked
                # window needs. Try its best smaller excerpts before a weaker hit.
                for width in (480, 240, 120):
                    if r.end - r.start <= width:
                        continue
                    smaller = _ranked(lambda: _windows(candidate, width), queries, limit=1)
                    for hits in smaller:
                        if hits:
                            excerpt = ((hits[0], body(hits[0])),)
                            if fits(render(excerpt)):
                                pieces, chosen = excerpt, hits
                                break
                    if chosen:
                        break
    return pieces


def locate(pieces, entry, quote):
    """Match one literal byte string in a displayed entry, never across a gap."""
    if type(entry) is not int or not isinstance(quote, str) or not quote.strip():
        raise ValueError("Expected a nonempty quotation with an entry number")
    needle = quote.encode()
    hit = None
    for ref, raw in pieces:
        if ref.ordinal != entry:
            continue
        at = raw.find(needle)
        if at < 0:
            continue
        if hit is not None or raw.find(needle, at + 1) >= 0:
            raise ValueError("Ambiguous quotation")
        end = at + len(needle)
        # Keep nearby source labels distinct from the harness coordinates.
        line = raw.rfind(b"\n", 0, at) + 1
        left = max(0, at - 144)
        if left > line >= at - 256:
            left = line
        lead = raw[left:at].decode(errors="ignore")
        following = raw[end : end + 80].decode(errors="ignore")
        exact = replace(ref, start=ref.start + at, end=ref.start + end)
        hit = dict(ref=asdict(exact), quote=quote, before=lead, after=following)
    if hit is None:
        raise ValueError("Quotation absent from the displayed entry")
    return hit
