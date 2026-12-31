"""Revisit a full or unsuccessful reading in smaller pieces without losing the parent."""

from __future__ import annotations

from dataclasses import asdict, replace
import json
import re

from .content_navigator import (
    ContentNavigator,
    SCAN,
    _groups,
    _matches,
    _related,
    _strict_json,
    reading_frame,
)
from .content_reader import _IncompleteReply


def _split(group):
    """Split displayed byte mass into quarters or better, preserving inherited overlap."""
    total = sum(r.end - r.start for r, _ in group)
    quarter = (total + 3) // 4

    def distance(byte):
        return abs(2 * byte - total), byte

    used = 0
    boundaries = []
    for index, (ref, _) in enumerate(group):
        end = used + ref.end - ref.start
        if quarter <= end <= total - quarter:
            boundaries.append((distance(end), index + 1))
        if 2 * used <= total < 2 * end:
            middle, base = index, used
        used = end
    if boundaries:
        _, i = min(boundaries)
        return group[:i], group[i:]

    # A cut through 'ineligible' must never turn it into a hit for 'eligible'.
    ref, body = group[middle]
    safe = []
    at = base
    for i, ch in enumerate(body):
        if (
            i
            and quarter <= at <= total - quarter
            and not re.fullmatch(r"\w\w", body[i - 1 : i + 1])
        ):
            safe.append((at, i))
        at += len(ch.encode())
    if not safe:
        return None
    cut, _ = min(safe, key=lambda p: distance(p[0]))
    lo, a = next(p for p in safe if p[0] >= cut - 64)
    hi, b = next(p for p in reversed(safe) if p[0] <= cut + 64)
    left = (replace(ref, end=ref.start + hi - base), body[:b])
    right = (replace(ref, start=ref.start + lo - base), body[a:])
    return group[:middle] + [left], [right] + group[middle + 1 :]


def _observations(text):
    """First preserve the ordinary parser's rows, then classify the full response."""
    try:
        raw = json.loads(text)
    except ValueError:
        return [], "invalid"
    if not isinstance(raw, list):
        return [], "invalid"
    if not raw:
        return [], "empty"
    fields = SCAN["items"]["required"]
    rows = [
        {k: x[k] for k in fields}
        for x in raw[:12]
        if isinstance(x, dict) and all(isinstance(x.get(k), str) for k in fields)
    ]
    try:
        _strict_json(text)
    except ValueError:
        return rows, "invalid"
    if (
        raw != rows
        or len(rows) > SCAN["maxItems"]
        or any(
            row["strength"] not in ("direct", "related") or not all(v.strip() for v in row.values())
            for row in rows
        )
    ):
        return rows, "invalid"
    return rows, "full" if len(rows) == SCAN["maxItems"] else "complete"


class ContentDeeper(ContentNavigator):
    """Opt-in navigator. The writer and ranking still use the ordinary strategy.

    Pass a ContentFindings observer as the reader's recorder to keep the separate
    notebook. The additional reads can substantially increase time and model calls.
    """

    def _read_group(self, key, path, group, header, suffix):
        record = self.reader.record
        record(dict(action="ranges", key=key, path=path, ranges=[asdict(r) for r, _ in group]))
        block = "".join(r.label() + body for r, body in group)
        prompt = header + block + suffix
        size = self.count(prompt)
        tokens = self.count(block)
        rows = []
        if size > self.room:
            reason = "oversize"
        else:
            try:
                raw = self.reader._call(
                    "gather", key, path, prompt, self.limit, measured=size + 256, schema=SCAN
                )
            except _IncompleteReply:
                reason = "incomplete"
            else:
                rows, reason = _observations(raw)
        for number, row in enumerate(rows, 1):
            matches = list(dict.fromkeys(_matches(group, row["quote"])))
            if len(matches) > 4:
                matches = []
            record(
                dict(
                    action="anchor",
                    unique=True,
                    key=key,
                    path=path,
                    **row,
                    matches=[asdict(r) for r in matches],
                )
            )
            if matches:
                yield matches, row, _related(group, row["relation"]), [path, number]
        children = None
        if reason == "complete":
            leaf = "sufficient"
        elif tokens <= 640:
            leaf = "small"
        else:
            children = _split(group)
            leaf = None if children else "indivisible"
        record(
            dict(
                action="reading",
                key=key,
                path=path,
                tokens=tokens,
                reason=reason,
                split=bool(children),
                leaf=leaf,
            )
        )
        for n, child in enumerate(children or (), 1):
            yield from self._read_group(key, f"{path}.{n}", child, header, suffix)

    def _scan(self, key, goal):
        header, suffix = reading_frame(goal)
        clues, related = {}, {}
        origins, hints = {}, {}
        groups = _groups(self.tree, key, header + suffix, self.count, self.room)
        for n, group in enumerate(groups, 1):
            for matches, row, hint, origin in self._read_group(
                key, f"read {n}", group, header, suffix
            ):
                for ref in matches:
                    if hint:
                        related[ref] = hint
                        hints[ref] = origin
                    if ref not in clues or row["strength"] == "direct":
                        clues[ref] = (row["strength"], row["relation"][:360])
                        origins[ref] = origin
        self.reader.record(
            dict(
                action="lineage",
                key=key,
                rows=[dict(ref=asdict(r), clue=origins[r], hint=hints.get(r)) for r in clues],
            )
        )
        return clues, related
