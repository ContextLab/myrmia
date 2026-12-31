"""Look up details in a reader's note that are absent from its chosen quote."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
import re

from .content_access import Range
from .content_findings import Finding, _text


@dataclass(frozen=True)
class Connection:
    """A possible source, never a verdict. All offsets are half-open UTF-8 bytes."""

    relation_start: int
    relation_end: int
    source: Range
    other_entry: bool


def _tokens(text, *, left_cut=False, right_cut=False):
    result = []
    last = end = 0
    for m in re.finditer(r"\w+", text):
        start = end + len(text[last : m.start()].encode())
        end = start + len(m[0].encode())
        last = m.end()
        # At a cropped edge we cannot tell if a word was cut. Leave it out.
        if (left_cut and not m.start()) or (right_cut and last == len(text)):
            continue
        result.append((m[0].casefold(), start, end))
    return result


def connections(tree, finding: Finding):
    """Yield unique phrase locations within this finding's actual reading group.

    Supply a finding returned by ContentFindings.open. Repeated locations are
    ambiguous even when two identical sources have the same content address.
    Each relation word can start one lookup, longest match first.
    """
    if not finding.matches:
        return
    quoted = {m.ordinal for m in finding.matches}
    quote = [w for w, _, _ in _tokens(finding.quote)]
    terms = _tokens(finding.relation)
    index = defaultdict(list)
    for ref in finding.group:
        body = _text(tree, finding.snapshot, ref)
        words = _tokens(body, left_cut=ref.start > 0, right_cut=ref.end < tree.node(ref.key).size)
        for pos, (w, _, _) in enumerate(words):
            index[w].append((ref, words, pos))

    for i, (word, start, _) in enumerate(terms):
        longest = 0
        locations = set()
        for ref, words, pos in index.get(word, ()):
            length = 1
            while (
                pos + length < len(words)
                and i + length < len(terms)
                and words[pos + length][0] == terms[i + length][0]
            ):
                length += 1
            if length < longest:
                continue
            if length > longest:
                locations.clear()
                longest = length
            locations.add(
                replace(
                    ref, start=ref.start + words[pos][1], end=ref.start + words[pos + length - 1][2]
                )
            )
        if len(locations) != 1:
            continue
        if longest == 1 and not any(c.isdigit() or c == "_" for c in word):
            continue
        phrase = [t[0] for t in terms[i : i + longest]]
        if any(quote[j : j + longest] == phrase for j in range(len(quote) - longest + 1)):
            continue
        (source,) = locations
        yield Connection(start, terms[i + longest - 1][2], source, source.ordinal not in quoted)
