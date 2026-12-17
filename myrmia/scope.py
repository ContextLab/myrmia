"""Support for a question under source-relative, explicitly grounded readings.

The caller supplies the material interpretations, confirmed speaker paths,
and complete jointly supported groups. No world is inferred by combining
separately possible groups. These rules neither discover a reading from prose
nor prove that a set of readings exhausts the original text.
"""

from dataclasses import asdict, dataclass

from .adjudication import Atom, Field, Relation, name, relation
from .delivery import canonical, digest
from .native import require


def _names(values):
    return type(values) is tuple and all(name(s) for s in values)


def _conditions(items):
    require(
        type(items) is tuple
        and all(_names(i) and len(i) == 2 for i in items)
        and len(dict(items)) == len(items),
        "Invalid interpretation conditions",
    )


def _terms(values, voice):
    require(type(values) is tuple and values and _names(voice), "Invalid scoped claim")
    for i, term in enumerate(values):
        require(
            type(term) is Atom
            and term.field.bound()
            and term.field.quantifier == "one"
            and relation(term, term) is Relation.AGREES,
            "Unbound scope term",
        )
        require(
            all(
                relation(term, prior) not in (Relation.CONFLICT, Relation.UNKNOWN)
                for prior in values[:i]
            ),
            "Incompatible joint assertion",
        )


@dataclass(frozen=True)
class Assertion:
    """One grounded assertion, or one explicitly documented joint possibility.

    Voice lists attributing speakers from outermost to innermost. Empty
    means the direct evidence frame. Source handles include any operators.
    """

    terms: tuple[Atom, ...]
    sources: tuple[str, ...]
    voice: tuple[str, ...] = ()
    possible: bool = False

    def __post_init__(self):
        _terms(self.terms, self.voice)
        require(
            _names(self.sources)
            and self.sources
            and len(set(self.sources)) == len(self.sources)
            and type(self.possible) is bool,
            "Invalid source group",
        )


@dataclass(frozen=True)
class Reading:
    """One live interpretation. Conditions label resolutions of ambiguity."""

    assertions: tuple[Assertion, ...]
    conditions: tuple[tuple[str, str], ...] = ()
    exclusive: tuple[Field, ...] = ()

    def __post_init__(self):
        _conditions(self.conditions)
        require(
            type(self.assertions) is tuple
            and all(type(a) is Assertion for a in self.assertions)
            and type(self.exclusive) is tuple
            and all(
                type(f) is Field and f.bound() and f.positive and f.quantifier == "one"
                for f in self.exclusive
            ),
            "Invalid reading",
        )


@dataclass(frozen=True)
class Question:
    """Actual facts, a speaker's suggestions, or suggestions still open.

    A guard represents a condition already permitted by the task and
    declared to the reader. It must travel with any conditional answer.
    """

    terms: tuple[Atom, ...]
    intent: str = "actual"
    voice: tuple[str, ...] = ()
    guard: tuple[tuple[str, str], ...] = ()

    def __post_init__(self):
        _terms(self.terms, self.voice)
        _conditions(self.guard)
        require(self.intent in ("actual", "suggested", "open"), "Unknown intent")


@dataclass(frozen=True)
class Decision:
    status: str
    commitment: str
    examined: int
    applicable: int

    @property
    def supported(self):
        return self.status == "supported"


def _supports(question, reading):
    """Require one joint witness for a suggestion. Facts can be conjoined."""
    relevant = [a for a in reading.assertions if a.voice == question.voice]
    facts = [term for a in relevant if not a.possible for term in a.terms]

    def incompatible(x, y):
        exclusive = x.field in reading.exclusive or y.field in reading.exclusive
        return relation(x, y, exclusive=exclusive) in (Relation.UNKNOWN, Relation.CONFLICT)

    def covers(terms):
        return all(
            any(relation(t, want) is Relation.AGREES for t in terms) for want in question.terms
        )

    if question.intent == "actual":
        return covers(facts) and not any(
            incompatible(t, want) for t in facts for want in question.terms
        )
    for candidate in relevant:
        if not candidate.possible or not covers(candidate.terms):
            continue
        if any(
            incompatible(t, u) for i, t in enumerate(candidate.terms) for u in candidate.terms[:i]
        ):
            continue
        if question.intent == "open" and any(
            incompatible(t, u) for t in facts for u in candidate.terms
        ):
            continue
        return True
    return False


def decide(question, readings, *, budget=None):
    """Fold an ordered stream of complete readings with a bounded receipt.

    Budget counts interpretations. Exceeding it yields no conclusion.
    Re-evaluation requires the external, original evidence stream.
    """
    require(
        type(question) is Question and (budget is None or type(budget) is int and budget >= 0),
        "Invalid scope check",
    )
    head = digest(canonical(["scope-v1", asdict(question), budget]))
    examined = applicable = 0
    ok = True
    for row in readings:
        if budget is not None and examined >= budget:
            return Decision("exhausted", head, examined, applicable)
        require(type(row) is Reading, "Missing scope evidence")
        examined += 1
        conditions = dict(row.conditions)
        # An unspecified dimension cannot eliminate a live reading.
        outside = any(k in conditions and conditions[k] != v for k, v in question.guard)
        verdict = None
        if not outside:
            applicable += 1
            verdict = all(k in conditions for k, _ in question.guard) and _supports(question, row)
            ok &= verdict
        head = digest(canonical([head, asdict(row), verdict]))
    return Decision("supported" if applicable and ok else "unresolved", head, examined, applicable)


def replay(receipt, question, readings, *, budget=None):
    actual = decide(question, readings, budget=budget)
    require(
        type(receipt) is Decision and canonical(asdict(receipt)) == canonical(asdict(actual)),
        "Changed scope evidence or decision",
    )
    return actual
