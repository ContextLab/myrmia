"""Bounded, independently checked proposals for a reusable relational leaf."""

from collections import Counter
import json
from threading import RLock
from .task_logic import _label
from .task_context import converse

from .task_graph import _integer, _json, require


def _prompt(key, rows):
    return (
        "Return a JSON array of zero-based row indices. Match ALL columns except "
        "the last against the key in order. Include every matching row, in order. "
        "Case and type matter. No matches means []. Output only the array.\n"
        + _json({"key": key, "rows": rows})
    )


def _controls(width):
    prefix = tuple(f"a{i}" for i in range(width - 1))
    x, y = (*prefix, "red"), (*prefix, "blue")
    a, b = (*x, "one"), (*y, "two")
    return ((x, (b, a), [1]), (y, (b, a, b), [0, 2]), (x, (b,), []))


def _pair(a, b):
    return (
        "Do these two strings match?\n"
        f"String 1: {json.dumps(a)}\nString 2: {json.dumps(b)}\n"
        'Respond with just "yes" or "no".'
    )


class Lookup:
    """One call budget per instance, including controls and failed replies.

    The caller provides a trusted local transport and optional exact context
    check. Control success only enables a proposal. It confers no accuracy bound.
    """

    def __init__(
        self, predict, *, fits=None, max_rows=8, max_calls=128, max_bytes=2048, replan=False
    ):
        require(type(replan) is bool)
        self.replan = replan
        require(callable(predict) and (fits is None or callable(fits)))
        require(_integer(max_calls, 0) and _integer(max_rows) and _integer(max_bytes))
        self.predict, self.fits = predict, fits
        self.max_rows, self.max_calls, self.max_bytes = max_rows, max_calls, max_bytes
        self.space = None
        self.stats = Counter()
        self._ready = {}
        self._pairs = {}
        self._lock = RLock()

    def bind(self, graph):
        with self._lock:
            require(
                self.space is None or self.space.graph is graph,
                "Use a fresh lookup for a new graph",
            )
            self.space = graph.workspace()

    def _target(self, text, file, offset):
        if not self.space:
            return text
        if file is None:
            purpose = "Select classification evidence for the decision. Rows are [edition,class]. "
        else:
            purpose = f"Follow one edge in file {file}. Rows are [edition,source,relation,target]. "
        return (
            self.space.instructions()
            + purpose
            + f"This batch begins at row {offset} (zero-based). Use only this batch. "
            "The controller combines matches across batches and checks each against the originals.\n"
            + text
        )

    def _fits(self, text):
        return len(text.encode()) <= self.max_bytes and (self.fits is None or self.fits(text))

    def _ask(self, text, expected, probe=False, pair=False):
        node = None
        try:
            if probe:
                self.stats["calls"] += 1
                self.stats["probes"] += 1
                raw = self.predict(text)
            else:
                node, raw = converse(self, text, "targets")
            if type(raw) is str and len(raw.encode()) <= self.max_bytes:
                if pair:
                    reply = raw.strip().casefold().removesuffix(".")
                    indices = {"yes": [0], "no": []}.get(reply)
                else:
                    indices = json.loads(raw)
                if (
                    type(indices) is list
                    and all(type(i) is int for i in indices)
                    and indices == expected
                ):
                    self.stats["passed" if probe else "accepted"] += 1
                    if not probe and self.space:
                        self.space.finish(node, "checked", indices)
                    return indices
        except Exception:
            self.stats["errors"] += 1
        if node:
            self.space.finish(node, "rejected")
        self.stats["vetoes" if probe else "wrong"] += 1
        return None

    def _qualify(self, width):
        if width not in self._ready:
            probes = [(_prompt(k, r), a) for k, r, a in _controls(width)]
            self._ready[width] = (
                self.max_calls - self.stats["calls"] > len(probes)
                and all(self._fits(text) for text, _ in probes)
                and all(self._ask(text, expected, True) is not None for text, expected in probes)
            )
        return self._ready[width]

    def _single(self, key, row, file, offset):
        """A failed set lookup can become a series of independent comparisons."""
        width = len(key)
        if width not in self._pairs:
            x = tuple(f"m{i}" for i in range(width - 1)) + ("cedar",)
            y = (*x[:-1], "pine")
            controls = [(_pair(x, y), []), (_pair(x, x), [0]), (_pair(y, x), [])]
            self._pairs[width] = (
                self.max_calls - self.stats["calls"] > len(controls)
                and all(self._fits(text) for text, _ in controls)
                and all(self._ask(text, want, True, True) is not None for text, want in controls)
            )
        if self._pairs[width] and self.stats["calls"] < self.max_calls:
            text = self._target(_pair(key, row[:-1]), file, offset)
            if self._fits(text):
                self.stats["comparisons"] += 1
                reply = self._ask(text, [0] if row[:-1] == key else [], pair=True)
                if reply is None:
                    self.stats["repaired"] += 1
                return reply
        self.stats["tool"] += 1
        return None

    def select(self, key, rows, *, file=None):
        """Reassemble checked page-local positions into original occurrence order."""
        key = tuple(key)
        rows = tuple(map(tuple, rows))
        require(
            key
            and all(map(_label, key))
            and all(len(row) == len(key) + 1 and all(map(_label, row)) for row in rows),
            "Expected a table of identifiers",
        )
        with self._lock:
            found = []
            todo = [(0, len(rows))] if rows else []
            while todo:
                lo, hi = todo.pop()
                text = (
                    self._target(_prompt(key, rows[lo:hi]), file, lo)
                    if hi - lo <= self.max_rows
                    else None
                )
                fits = text is not None and self._fits(text)
                if not fits and hi - lo > 1:
                    mid = (lo + hi) // 2
                    todo.extend(((mid, hi), (lo, mid)))
                    self.stats["splits"] += 1
                    continue
                expected = [i for i, row in enumerate(rows[lo:hi]) if row[:-1] == key]
                if fits and self.stats["calls"] < self.max_calls and self._qualify(len(key)):
                    proposal = self._ask(text, expected)
                    if proposal is not None:
                        found.extend(lo + i for i in proposal)
                        continue
                    if not self.replan:
                        self.stats["repaired"] += 1
                        found.extend(lo + i for i in expected)
                        continue
                    # This failed group and all later groups of the same arity
                    # must now qualify for a smaller operation independently.
                    self._ready[len(key)] = False
                    self.stats["demotions"] += 1
                if fits and self.stats["calls"] < self.max_calls:
                    self.stats["task_splits"] += 1
                    for i in range(lo, hi):
                        proposal = self._single(key, rows[i], file, i)
                        matched = rows[i][:-1] == key if proposal is None else bool(proposal)
                        if matched:
                            found.append(i)
                else:
                    self.stats["tool"] += 1
                    found.extend(lo + i for i in expected)
            return tuple(found)
