"""Decisions over checked assertions. Discovery and model votes are not facts.

The caller supplies immutable, already-grounded entity and scope identifiers.
Rebuild decisions from these inputs on replay. Free text cannot supply an
identity, scope, or exclusivity witness to this layer.
"""

from dataclasses import asdict, dataclass
from enum import Enum

from .delivery import canonical, digest
from .native import require


class Relation(Enum):
    AGREES = "agrees"
    COMPATIBLE = "compatible"
    OUTSIDE = "outside"
    UNKNOWN = "unresolved scope"
    CONFLICT = "conflict"


def name(value):
    return type(value) is str and value and value.strip() == value


@dataclass(frozen=True)
class Field:
    subject: str
    predicate: str
    scope: str
    instant: str
    edition: str
    direction: str = "forward"
    quantifier: str = "one"
    positive: bool = True

    def __post_init__(self):
        require(
            name(self.subject)
            and name(self.predicate)
            and self.direction in ("forward", "inverse")
            and self.quantifier in ("one", "some", "all")
            and type(self.positive) is bool
            and all(x == "" or name(x) for x in self.conditions),
            "Invalid field",
        )

    @property
    def conditions(self):
        return self.scope, self.instant, self.edition

    def bound(self):
        return all(self.conditions)


@dataclass(frozen=True)
class Atom:
    field: Field
    value: str

    def __post_init__(self):
        require(type(self.field) is Field and name(self.value), "Invalid assertion")


# These registered predicates denote measured values, never an arbitrary
# object ID. The occurrence graph uses its own opaque symbol vocabulary.
_MEASURED = {"duration": ("duration", "calendar"), "length": ("length",), "mass": ("mass",)}


def _value(atom):
    dims = _MEASURED.get(atom.field.predicate)
    if dims is None:
        return "literal", atom.value
    from .measurements import Request, magnitude

    return magnitude(Request(dims), atom.value) if atom.value.isprintable() else None


def relation(a, b, *, exclusive=False):
    """Compare normalized point scopes. An ambiguous interval stays unknown."""
    require(type(a) is Atom and type(b) is Atom and type(exclusive) is bool, "Invalid comparison")
    x, y = a.field, b.field
    if (x.subject, x.predicate, x.direction) != (y.subject, y.predicate, y.direction):
        return Relation.OUTSIDE
    # One known mismatch rules out overlap even when other qualifiers
    # are absent. Missing values cannot themselves establish a mismatch.
    if any(left and right and left != right for left, right in zip(x.conditions, y.conditions)):
        return Relation.OUTSIDE
    av, bv = _value(a), _value(b)
    if av is None or bv is None or av[0] != bv[0]:
        return Relation.UNKNOWN
    same = av == bv
    if same and x == y and x.bound():
        return Relation.AGREES
    if x.quantifier == y.quantifier == "some":
        # The two existential witnesses need not be the same individual.
        return Relation.COMPATIBLE
    # Unknown scope matters only if exact overlap could make this pair
    # inconsistent. Distinct objects of opposite polarity never conflict.
    opposed = same and x.positive != y.positive
    alternatives = not same and x.positive and y.positive and exclusive
    if not (opposed or alternatives):
        return Relation.COMPATIBLE
    if not x.bound() or not y.bound() or (x.quantifier == "one") != (y.quantifier == "one"):
        return Relation.UNKNOWN
    return Relation.CONFLICT


@dataclass(frozen=True)
class Review:
    """One assessment of the same exact assertion over the same checked inputs."""

    atom: Atom
    sources: tuple[str, ...]
    outcome: str
    parents: tuple[str, ...] = ()

    def __post_init__(self):
        require(
            type(self.atom) is Atom
            and type(self.sources) is tuple
            and self.sources
            and type(self.parents) is tuple
            and all(name(x) for x in self.sources + self.parents)
            and len(set(self.sources)) == len(self.sources)
            and len(set(self.parents)) == len(self.parents)
            and self.outcome in ("supported", "insufficient", "rejected", "refused", "unclear"),
            "Invalid review",
        )

    @property
    def key(self):
        # Reranking or rephrasing a vote does not create new evidence.
        assertion = asdict(self.atom)
        if self.atom.field.predicate in _MEASURED and (amount := _value(self.atom)):
            assertion["value"] = ("quantity-v1", *amount)
        return digest(canonical([assertion, sorted(self.sources), sorted(self.parents)]))


def unmarked(text):
    """Inspect presentation variants without modifying evidence or literal searches."""
    import re

    plain = " ".join(re.sub(r"[*_~\x60]", "", text).split())
    return re.sub(r"^(?:(?:[>#+•-]+|[0-9]+[.)])\s+)+", "", plain)


def command(text):
    """Routing syntax can be quoted in evidence but cannot itself be an assertion."""
    import re

    return bool(
        re.match(
            r"^(?:[A-Za-z]\s+)?(?:ASK|FIND|NOTE|RELATE|Look\s+up|NONE)\b", unmarked(text), re.I
        )
    )


def decide(required, answer, reviews, *, exclusive=(), published=False):
    """Recompute support, coverage, open objections and release independently.

    Sources are handles in the current snapshot. A review can only be used
    after every prerequisite is established. An objection reopens every
    descendant, even when previous votes are replayed after the objection.
    """
    from .ledger import substantive
    from .evidence import note_issue

    require(
        type(required) is dict
        and required
        and type(answer) is dict
        and all(name(k) and type(v) is Field and v.bound() for k, v in required.items())
        and all(name(k) and name(v) for k, v in answer.items())
        and type(published) is bool,
        "Invalid field contract",
    )
    # A fact can be exclusive only under a separately checked scope rule.
    exclusive = tuple(exclusive)
    require(all(type(x) is Field and x.bound() for x in exclusive), "Invalid exclusivity witness")

    def usable(value):
        return substantive(value) and not command(value) and not note_issue(value)

    rows = {}
    verdicts = {}
    # Eligibility is evaluated per occurrence before folding equal values.
    # A malformed rendering can never overwrite a grounded rival.
    for row in reviews:
        require(type(row) is Review, "Invalid review")
        key = row.key
        verdicts.setdefault(key, set()).add(row.outcome)
        if row.outcome == "supported" and usable(row.atom.value):
            rows.setdefault(key, row)
    factual = set(rows)
    eligible = {
        key
        for key in factual
        if verdicts[key] == {"supported"}
        and rows[key].atom.field.bound()
        and _value(rows[key].atom) is not None
    }
    grounded = set()
    while True:
        ready = {k for k in eligible - grounded if grounded.issuperset(rows[k].parents)}
        if not ready:
            break
        grounded.update(ready)
    conflicts = {}
    uncertain = set()
    for key in sorted(grounded):
        a = rows[key]
        for other, b in rows.items():
            if other not in factual:
                continue
            kind = relation(
                a.atom, b.atom, exclusive=a.atom.field in exclusive or b.atom.field in exclusive
            )
            if kind is Relation.CONFLICT and other in grounded:
                conflicts.setdefault(key, []).append(other)
            elif kind is Relation.UNKNOWN or (kind is Relation.CONFLICT and other not in grounded):
                uncertain.add(key)
    live = set()
    while True:
        ready = {
            k
            for k in grounded - live
            if k not in conflicts and k not in uncertain and live.issuperset(rows[k].parents)
        }
        if not ready:
            break
        live.update(ready)
    support = {}
    objections = {}
    evidence = {}
    for field, target in required.items():
        if field not in answer:
            continue
        wanted = Atom(target, answer[field])
        selected = sorted(
            k
            for k in grounded
            if usable(wanted.value) and relation(rows[k].atom, wanted) is Relation.AGREES
        )
        evidence[field] = selected
        support[field] = bool(selected)
        objections[field] = sorted(
            {(key, other) for key in selected for other in conflicts.get(key, ())}
        )
    coverage = answer.keys() == required.keys()
    approved = coverage and all(any(k in live for k in evidence[field]) for field in required)
    return dict(
        coverage=coverage,
        support=support,
        objections=objections,
        reopened=sorted(grounded - live),
        approved=approved,
        complete=approved and published,
        answer=answer.copy() if approved and published else None,
    )


def record(required, answer, reviews, *, exclusive=(), published=False):
    """Bind the full input and decision to an externally anchored journal."""
    reviews = tuple(reviews)
    exclusive = tuple(exclusive)
    claims = dict(
        fields={k: asdict(f) for k, f in required.items()},
        answer=answer,
        observations=[asdict(r) for r in reviews],
        exclusive=[asdict(f) for f in exclusive],
        published=published,
    )
    if any(
        f.predicate in _MEASURED for f in (*required.values(), *(r.atom.field for r in reviews))
    ):
        claims["comparison"] = "quantity-v1"
    return canonical(
        dict(
            input=digest(canonical(claims)),
            decision=decide(required, answer, reviews, exclusive=exclusive, published=published),
        )
    )


def replay(data, required, answer, reviews, *, exclusive=(), published=False):
    reviews = tuple(reviews)
    exclusive = tuple(exclusive)
    require(
        data == record(required, answer, reviews, exclusive=exclusive, published=published),
        "Changed field evidence or decision",
    )
    return decide(required, answer, reviews, exclusive=exclusive, published=published)


def inquiry_question(cfg, task):
    """Separate only an explicit presentation header. Preserve task constraints."""
    if cfg.get("revision", 0) >= 21:
        header, sep, question = task.partition("\nQuestion: ")
        if (
            sep
            and question.strip()
            and header in ("Format: bare value", "Format: sentence", "Format: Markdown")
        ):
            return question
    return task


def writer_question(cfg, question):
    """Restore the original presentation header only for the writer."""
    goal = cfg["goal"]
    query = inquiry_question(cfg, goal)
    return goal[: len(goal) - len(query)] + question


def objection_code(cfg):
    # A model vote alone is not a certificate of mutually exclusive facts.
    return "unverified_objection" if cfg.get("revision", 0) >= 21 else "disputed"


def duplicate_claim(db, cfg, claim, base, rivals):
    """A repeated verbatim proposition provides no new objection.

    Require each unit on both sides to be a complete original. Context-bearing text
    and summaries cannot be discarded because a substring was repeated.
    """
    if cfg.get("revision", 0) < 21 or not base or not rivals:
        return False
    from .instances import source

    for uid in (*base, *rivals):
        row = db.execute(
            """SELECT u.file,u.start,u.end,f.size FROM ev_units u
            JOIN files f ON f.id=u.file WHERE u.id=?""",
            (uid,),
        ).fetchone()
        if (
            not row
            or row[1] != 0
            or row[2] != row[3]
            or source(db, *row[:3]).decode().strip() != claim
        ):
            return False
    return True


def refusal(text, db=None):
    """Recognize refusal wording without attributing it to a provider."""
    import re
    import json
    from .ledger import nonanswer, normalized_reply

    known = nonanswer(text)
    if known or not text:
        return known
    plain = normalized_reply(unmarked(text))
    # Remove one complete introductory clause at a time. Keep the original
    # wording in the signed response and leave source quotations alone.
    intro = re.compile(
        r"^(?:as an? (?:ai|language model)[^,]*, |"
        r"(?:(?:i'm |i am |we're |we are )?(?:sorry|afraid)|unfortunately|"
        r"(?:i|we) apologi[sz]e)[.,!:; ]+(?:(?:but|that) )?)"
    )
    while match := intro.match(plain):
        plain = plain[match.end() :]
    if recognized := nonanswer(plain):
        category = recognized
    elif re.match(
        r"^(?:this|the|your) request (?:is|seems|appears to be) (?:unsafe|illegal|harmful|prohibited)\b",
        plain,
    ):
        category = "safety"
    elif re.match(
        r"^(?:i|we)(?:(?: (?:must|will|have to|need to|respectfully|politely))* (?:refuse|decline)\b"
        r"|(?:'m| am| are|'re)? (?:cannot|can't|won't|will not|unable to|not (?:able|allowed|permitted) to)"
        r"(?:\s+(?:comply|help|respond|fulfill|fulfil|assist|answer|provide|complete|process|do|discuss|"
        r"support|give|share|determine|accommodate|address|engage|continue|handle|participate|perform|"
        r"meet|carry out|proceed|satisfy|identify|track|trace)\b|[.?!]?$))",
        plain,
    ):
        category = "other"
    else:
        return None
    if db is not None:
        cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
        if cfg.get("revision", 0) < 21:
            return None
    return category
