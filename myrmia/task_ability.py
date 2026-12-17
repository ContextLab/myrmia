"""Conservative local routing on trusted, independently labelled measurements.

A population error bound is conditional on the frozen sampling and routing
policy. No unchecked answer is licensed, even when that bound is small.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from hashlib import sha256
import math
import re

from .task_graph import _id, _integer, _json, require


def _digest(value):
    return sha256(_json(value).encode()).hexdigest()


def _hash(x):
    return type(x) is str and re.fullmatch("[0-9a-f]{64}", x) is not None


@dataclass(frozen=True)
class Profile:
    model: str
    runtime: str
    tokenizer: str
    prompt: str
    policy: str
    generator: str
    operator: str
    language: str
    difficulty: int
    depth: int
    choices: int
    context: int
    reserve: int
    load: int

    def __post_init__(self):
        require(
            all(
                _hash(x)
                for x in (
                    self.model,
                    self.runtime,
                    self.tokenizer,
                    self.prompt,
                    self.policy,
                    self.generator,
                )
            )
            and _id(self.operator)
            and _id(self.language)
            and all(
                _integer(x)
                for x in (
                    self.difficulty,
                    self.depth,
                    self.choices,
                    self.context,
                    self.reserve,
                    self.load,
                )
            )
            and self.load + self.reserve + 8 <= self.context,
            "Invalid capability profile",
        )

    @property
    def identity(self):
        return _digest(["profile-1", asdict(self)])


@dataclass(frozen=True)
class Trial:
    profile: str
    world: str
    expected: str
    # Empty is unrouted. A sole None is a malformed prediction.
    raw: tuple


@dataclass(frozen=True)
class Counts:
    answered: int
    errors: int
    abstained: int
    unrouted: int

    @property
    def upper(self):
        # With 300 worlds even one error cannot qualify. Use the exact
        # zero-error upper endpoint, not a normal approximation.
        if self.errors or self.answered < 299:
            return None
        return -math.expm1(math.log(0.05) / self.answered)


@dataclass(frozen=True)
class Receipt:
    profile: str
    calibration: Counts
    evaluation: Counts
    observations: str
    identity: str

    def verify(self):
        for counts in (self.calibration, self.evaluation):
            require(
                type(counts) is Counts
                and all(_integer(x, 0, 300) for x in asdict(counts).values())
                and counts.errors <= counts.answered
                and counts.answered + counts.abstained + counts.unrouted == 300,
                "Invalid counts",
            )
        require(
            _hash(self.profile)
            and _hash(self.observations)
            and _hash(self.identity)
            and self.identity
            == _seal(self.profile, self.calibration, self.evaluation, self.observations),
            "Changed capability receipt",
        )

    @property
    def upper(self):
        self.verify()
        a, b = self.calibration.upper, self.evaluation.upper
        return None if a is None or b is None else max(a, b)


def _seal(profile, a, b, observations):
    return _digest(["ability-1", profile, asdict(a), asdict(b), observations])


def prediction(value):
    """Treat any non-text or non-UTF-8 model response as a malformed attempt."""
    if type(value) is not str:
        return None
    try:
        value.encode()
    except UnicodeError:
        return None
    return value


def _raw(raw):
    require(
        type(raw) is tuple and len(raw) <= 1 and (not raw or raw[0] is None or type(raw[0]) is str),
        "Expected at most the first prediction",
    )


def measure(profile, calibration, evaluation):
    """For the trusted observer. Controller anchors the returned receipt separately."""
    require(type(profile) is Profile, "Expected a frozen profile")
    seen = set()
    identity = profile.identity

    def count(rows):
        require(type(rows) is tuple and len(rows) == 300, "Expected 300 independent worlds")
        answered = errors = abstained = unrouted = 0
        for t in rows:
            require(
                type(t) is Trial
                and _hash(t.profile)
                and t.profile == identity
                and _hash(t.world)
                and t.world not in seen
                and _id(t.expected)
                and t.expected != "ABSTAIN",
                "Invalid or repeated trial",
            )
            seen.add(t.world)
            _raw(t.raw)
            if not t.raw:
                unrouted += 1
            elif t.raw[0] == "ABSTAIN":
                abstained += 1
            else:
                answered += 1
                errors += t.raw[0] != t.expected
        return Counts(answered, errors, abstained, unrouted)

    a, b = count(calibration), count(evaluation)
    data = _digest(
        [
            [asdict(replace(x, raw=tuple(map(prediction, x.raw)))) for x in group]
            for group in (calibration, evaluation)
        ]
    )
    return Receipt(identity, a, b, data, _seal(identity, a, b, data))


@dataclass(frozen=True)
class Demand:
    target: str
    difficulty: int
    prompt: int
    profile: str


@dataclass(frozen=True)
class Control:
    target: str
    profile: str
    prompt: str
    expected: str
    prediction: str | None


@dataclass(frozen=True)
class Assessment:
    profile: str
    receipt: str | None
    passed: bool
    upper: float | None
    demand: Demand
    evidence: tuple


def assess(demand, profile, controls, receipt=None):
    """Use independent, distinct local contrasts. A single failed probe vetoes the route."""
    require(
        type(demand) is Demand
        and type(profile) is Profile
        and _hash(demand.profile)
        and demand.profile == profile.identity
        and not split(profile, demand.difficulty, demand.prompt, covered=True),
        "Task does not fit profile",
    )
    target = demand.target
    require(
        _hash(target) and type(controls) is tuple and len(controls) >= 3,
        "Missing controls",
    )
    current = profile.identity
    prompts = {target}
    expected = set()
    passed = True
    for probe in controls:
        require(
            type(probe) is Control
            and _hash(probe.target)
            and probe.target == target
            and _hash(probe.profile)
            and probe.profile == current
            and _hash(probe.prompt)
            and probe.prompt not in prompts
            and _id(probe.expected)
            and (probe.prediction is None or type(probe.prediction) is str),
            "Invalid control",
        )
        prompts.add(probe.prompt)
        expected.add(probe.expected)
        passed &= probe.prediction == probe.expected
    require("ABSTAIN" in expected and len(expected) >= 3, "Insufficient contrasts")
    evidence = (
        profile,
        tuple(replace(c, prediction=prediction(c.prediction)) for c in controls),
        receipt,
    )
    if receipt is None:
        return Assessment(current, None, passed, None, demand, evidence)
    require(type(receipt) is Receipt, "Expected an observer receipt")
    receipt.verify()
    bound = (
        receipt.upper
        if passed and receipt.profile == current and demand.prompt <= profile.load
        else None
    )
    return Assessment(current, receipt.identity, passed, bound, demand, evidence)


def split(profile, difficulty, prompt, *, covered):
    """Choose axes before dispatch, given measured prompt tokens including wrappers."""
    require(
        type(profile) is Profile
        and _integer(difficulty)
        and _integer(prompt)
        and type(covered) is bool,
        "Invalid fit",
    )
    if not covered:
        return ("unavailable",)
    needed = []
    if difficulty > profile.difficulty:
        needed.append("task")
    if prompt + profile.reserve + 8 > profile.context:
        needed.append("object")
    return tuple(needed)


@dataclass(frozen=True)
class Outcome:
    raw: tuple
    value: str | None
    origin: str
    upper: float | None


def resolve(demand, assessment, raw, checked):
    """The checker supplies an independently established answer, or None for a gap."""
    _raw(raw)
    raw = tuple(map(prediction, raw))
    require(
        type(assessment) is Assessment
        and type(assessment.passed) is bool
        and (not raw or assessment.passed),
        "Vetoed worker",
    )
    require(
        type(assessment.evidence) is tuple
        and len(assessment.evidence) == 3
        and _json(asdict(assessment)) == _json(asdict(assess(demand, *assessment.evidence))),
        "Changed assessment",
    )
    require(checked is None or (_id(checked) and checked != "ABSTAIN"), "Invalid verified answer")
    if checked is None:
        return Outcome(raw, None, "unresolved", None)
    if raw and raw[0] == checked:
        return Outcome(raw, raw[0], "checked-worker", assessment.upper)
    return Outcome(raw, checked, "tool", None)
