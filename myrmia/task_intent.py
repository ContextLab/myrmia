"""Interpret the edition path language, without access to proposed answers.

The only authority here is the request byte stream. Unknown clauses block a
translation. The byte parser and the vocabulary are part of the trust boundary.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from hashlib import sha256
import re

from .task_graph import require
from .task_logic import Goal


@dataclass(frozen=True)
class Clause:
    begin: int
    end: int
    kind: str
    args: tuple


@dataclass(frozen=True)
class Probe:
    step: int
    left: Goal
    right: Goal
    facts: tuple
    predictions: tuple


@dataclass(frozen=True)
class Contrast(Probe):
    def local(self):
        """Minimal one-fact test of each disputed step in isolation."""
        for i, (a, b) in enumerate(zip(self.left.relation, self.right.relation)):
            if a != b:
                edge = self.facts[i - 1]
                yield Probe(
                    i,
                    Goal(edge[1], ("path", a)),
                    Goal(edge[1], ("path", b)),
                    (edge,),
                    ((edge[3],), ()),
                )


@dataclass(frozen=True)
class Specification:
    digest: str
    clauses: tuple[Clause, ...]
    status: str
    question: str
    readings: tuple[Goal, ...] = ()
    contrasts: tuple[Contrast, ...] = ()
    goal: Goal | None = None


def _number(s):
    if not re.fullmatch("[1-9][0-9]{0,75}", s):
        raise ValueError
    return int(s)


def _name(s):
    if not s or not s[0].isalpha() or not s.isalnum():
        raise ValueError
    return s


def _path(words):
    return tuple(map(_name, words.split(" then ")))


def _parse(s):
    """Commands carry subject, default, ordered labels and optional local scopes."""
    if s.startswith("Use edition "):
        return "default", (_number(s.removeprefix("Use edition ")),)
    if s.startswith("Use either edition "):
        x, y = s.removeprefix("Use either edition ").split(" or edition ")
        return "choice", (_number(x), _number(y))
    if s.startswith("The selected edition is "):
        return "selection", (_number(s.removeprefix("The selected edition is ")),)
    if s.startswith("For step "):
        n, x = s.removeprefix("For step ").split(" use edition ")
        return "override", (_number(n), _number(x))
    if s.startswith("Start at "):
        return "subject", (_name(s.removeprefix("Start at ")),)
    if s.startswith("Return everyone reached from "):
        start, tail = s.removeprefix("Return everyone reached from ").split(" by ", 1)
        labels, x = tail.split(" in edition ")
        return "query", (_name(start), _number(x), _path(labels), ())

    body, suffix = s.rsplit(" and return every endpoint", 1)
    if suffix:
        raise ValueError
    if body.startswith("In edition "):
        x, rest = body.removeprefix("In edition ").split(", from ")
        start, labels = rest.split(" follow ", 1)
        return "query", (_name(start), _number(x), _path(labels), ())
    if body.startswith("Follow "):
        return "query", (None, None, _path(body.removeprefix("Follow ")), ())
    if not body.startswith("From "):
        raise ValueError
    start, rest = body.removeprefix("From ").split(" follow ", 1)
    if " in edition " not in rest:
        return "query", (_name(start), None, _path(rest), ())
    labels = []
    scopes = []
    for step in rest.split(" then "):
        label, x = step.split(" in edition ")
        labels.append(_name(label))
        scopes.append(_number(x))
    return "query", (_name(start), None, tuple(labels), tuple(scopes))


def _clauses(blocks, digest):
    # Periods cannot occur inside tokens. Do not decode partial UTF-8 sequences.
    begin = 0
    carry = bytearray()

    def clause():
        left = len(carry) - len(carry.lstrip())
        raw = carry.strip()
        s = raw.decode("utf8")
        try:
            kind, args = _parse(s)
        except ValueError:
            kind, args = "unknown", ()
        return Clause(begin + left, begin + left + len(raw), kind, args)

    for block in blocks:
        require(type(block) is bytes, "Expected original request bytes")
        digest.update(block)
        pos = 0
        while (stop := block.find(b".", pos)) >= 0:
            carry.extend(block[pos:stop])
            yield clause()
            begin += len(carry) + 1
            carry.clear()
            pos = stop + 1
        carry.extend(block[pos:])
    if carry.strip():
        yield clause()


def _distinguish(a, b):
    """A single simple path in a fresh universe. Every edge is necessary.

    There are n distinct intermediate/end IDs (integers), none equal to
    the initial subject (text). Hence the only n-hop path follows all n
    supplied edges in order. The other reading fails at its first mismatch.
    """
    chain = []
    current = a.start
    for n, (_, edition, label) in enumerate(a.relation[1:], 1):
        chain.append((edition, current, label, n))
        current = n
    step = next(i for i, (x, y) in enumerate(zip(a.relation, b.relation)) if x != y)
    return Contrast(step, a, b, tuple(chain), ((current,), ()))


def discover(blocks):
    """Consume *all* request blocks. A definition must close every obligation."""
    digest = sha256()
    clauses = tuple(_clauses(blocks, digest))

    def result(status, question, *args):
        return Specification(digest.hexdigest(), clauses, status, question, *args)

    def values(kind):
        return [c.args for c in clauses if c.kind == kind]

    if values("unknown"):
        return result("unassigned", "What does each unassigned instruction require?")
    queries = values("query")
    if not queries:
        return result("missing", "Which path should be followed?")
    if len(queries) != 1:
        return result("conflict", "Which single path query governs?")
    subject, default, labels, explicit = queries[0]
    subjects = {x for (x,) in values("subject")}
    if subject is not None:
        subjects.add(subject)
    if len(subjects) > 1:
        return result("conflict", "Which starting subject governs?")

    defaults = {x for (x,) in values("default")}
    if default is not None:
        defaults.add(default)
    choices = set(values("choice"))
    selections = {x for (x,) in values("selection")}
    if (
        len(defaults) > 1
        or len(choices) > 1
        or (defaults and choices)
        or (explicit and (defaults or choices))
        or (selections and not choices)
    ):
        return result("conflict", "Which edition directive governs?")
    overrides = dict(enumerate(explicit, 1))
    for i, x in values("override"):
        if i > len(labels) or overrides.setdefault(i, x) != x:
            return result("conflict", f"Check the edition for step {i}.")

    if not subjects:
        return result("missing", "Where does the path start?")
    (start,) = subjects
    if choices:
        (options,) = choices
        if options[0] == options[1] or len(overrides) == len(labels):
            return result("conflict", "Which step needs a choice of editions?")
    elif defaults:
        options = tuple(defaults)
    elif len(overrides) == len(labels):
        options = (None,)
    else:
        i = next(i for i in range(1, len(labels) + 1) if i not in overrides)
        return result("missing", f"Which edition applies to step {i}?")

    def reading(d):
        return Goal(
            start,
            ("path", *(("edge", overrides.get(i, d), name) for i, name in enumerate(labels, 1))),
        )

    readings = tuple(map(reading, options))
    first = readings[0]
    if choices:
        probes = (_distinguish(*readings),)
        question = (
            f"Which default edition applies at step {probes[0].step}, {options[0]} or {options[1]}?"
        )
        if not selections:
            return result("ambiguous", question, readings, probes)
        if len(selections) != 1 or not selections.issubset(options):
            return result("conflict", question, readings, probes)
        goal = readings[options.index(next(iter(selections)))]
    else:
        # A near miss tests the final join even when there is no open choice.
        _, edition, label = first.relation[-1]
        other = ("edge", 2 if edition == 1 else 1, label)
        probes = (_distinguish(first, Goal(start, (*first.relation[:-1], other))),)
        goal = first
    return result("defined", "", readings, probes, goal)


def _identical(a, b):
    if type(a) is not type(b):
        return False
    if type(a) is tuple:
        return len(a) == len(b) and all(_identical(x, y) for x, y in zip(a, b))
    if type(a) in (Specification, Clause, Contrast, Goal):
        return all(_identical(getattr(a, f.name), getattr(b, f.name)) for f in fields(a))
    return a == b


def verify(blocks, spec):
    """Replay from raw instructions, including exact scope and evidence intervals."""
    require(_identical(discover(blocks), spec), "Changed interpretation")
    return True
