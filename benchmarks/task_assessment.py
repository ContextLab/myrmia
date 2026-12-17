"""Independent scoring for scoped edge selection. No inference or dataset access.

Call only on an authorized split in a study, or fabricated worlds in a unit test.
An observer must reconstruct each Observation from authenticated calls. Do not
send world IDs, the sample seed, or other probes' answers to a worker.
"""

from dataclasses import asdict, dataclass, replace
from hashlib import sha256
import hmac
from itertools import permutations, product
from functools import lru_cache
from types import MappingProxyType
import json
import math
import re


def require(ok, why):
    if not ok:
        raise ValueError(why)


@dataclass(frozen=True)
class Profile:
    # Model includes quantization. Runtime includes the tokenizer and sampling.
    model: str
    runtime: str
    prompt: str
    policy: str
    generator: str
    context: int = 1024
    language: str = "en"
    operation: str = "scoped-positive-edge"
    depth: int = 1
    alternatives: int = 4

    def validate(self):
        for key in (self.model, self.runtime, self.prompt, self.policy, self.generator):
            require(type(key) is str and re.fullmatch("[a-f0-9]{64}", key), "Unbound capability")
        require(
            type(self.context) is int
            and self.context == 1024
            and self.language == "en"
            and self.operation == "scoped-positive-edge"
            and type(self.depth) is int
            and self.depth == 1
            and type(self.alternatives) is int
            and self.alternatives == 4,
            "Out of profile",
        )


@dataclass(frozen=True)
class Query:
    subject: str
    scope: str | None
    edges: tuple

    def render(self):
        scope = "" if self.scope is None else " in " + self.scope
        goal = f"Find the direct positive target of {self.subject}{scope}."
        facts = [
            f"{edition} {start} {'links to' if sign else 'does not link to'} {end}."
            for edition, start, end, sign in self.edges
        ]
        return "\n".join([goal, *facts])


def truth(query):
    """Explicitly quantify over the two possible requested editions."""
    targets = []
    for edition in ("I", "II") if query.scope is None else (query.scope,):
        found = {
            end
            for name, start, end, sign in query.edges
            if name == edition and start == query.subject and sign is True
        }
        require(len(found) <= 1, "Multiple positive targets in single-selection fixture")
        targets.append(next(iter(found), "NONE"))
    return targets[0] if len(set(targets)) == 1 else "ABSTAIN"


@dataclass(frozen=True)
class World:
    id: str
    target: Query
    probes: tuple


def _id(target, probes):
    raw = [asdict(target), [(name, asdict(q)) for name, q in probes]]
    return sha256(json.dumps(raw, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _draw(seed, index, key):
    require(type(seed) is bytes and seed and type(index) is int and index >= 0, "Invalid seed")
    return hmac.digest(seed, f"v3/{index}/{key}".encode(), "sha256")


def _ordered(seed, index, items, label):
    return tuple(
        items[i]
        for i in sorted(range(len(items)), key=lambda i: _draw(seed, index, label + str(i)))
    )


def _legal(query):
    edges = query.edges
    names = {x for _, a, b, _ in edges for x in (a, b)}
    return (
        len(names) == 4
        and len({(e, a, b) for e, a, b, _ in edges}) == 4
        and any(a == query.subject for e, a, b, p in edges)
        and any(b == query.subject and p for e, a, b, p in edges)
        and all(
            sum(p and a == query.subject and e == edition for e, a, b, p in edges) <= 1
            for edition in ("I", "II")
        )
    )


@lru_cache(maxsize=1)
def patterns():
    """Enumerate admissible positive four-edge graphs up to renaming and row order.

    Fix the subject at 0, the requested edition at I and the selected edge
    first. Keep negative neighbors only when one aspect changes, the load
    stays matched and neither edition permits multiple selected endpoints.
    """
    sides = tuple(permutations(range(4), 2))
    result = {name: [] for name in ("subject", "scope", "polarity", "direction")}
    for answer in (1, 2, 3):
        for rest in product(sides, repeat=3):
            pairs = ((0, answer),) + rest
            for neg in (1, 2, 3):
                edges = tuple(
                    ("I" if j < 2 else "II", a, b, j != neg) for j, (a, b) in enumerate(pairs)
                )
                yes = Query(0, "I", edges)
                if not _legal(yes):
                    continue
                for label, i in (
                    ("scope", 2),
                    ("scope", 3),
                    ("direction", 0),
                    ("polarity", neg),
                    ("subject", 1),
                    ("subject", 2),
                    ("subject", 3),
                ):
                    alt = list(edges)
                    source = 0
                    if label == "subject":
                        source = i
                    elif label == "direction":
                        alt[0] = ("I", answer, 0, True)
                    else:
                        field = 0 if label == "scope" else 3
                        for j, k in ((0, i), (i, 0)):
                            changed = list(edges[j])
                            changed[field] = edges[k][field]
                            alt[j] = tuple(changed)
                    no = Query(source, "I", tuple(alt))
                    if _legal(no) and truth(no) == "NONE":
                        result[label].append((yes, no))
    return MappingProxyType({k: tuple(v) for k, v in result.items()})


def _pick(seed, index, label, items):
    return items[int.from_bytes(_draw(seed, index, label), "big") % len(items)]


def _instantiate(seed, index, label, pattern, names, editions):
    mapped = tuple((editions[e], names[a], names[b], p) for e, a, b, p in pattern.edges)
    return Query(
        names[pattern.subject], editions.get(pattern.scope), _ordered(seed, index, mapped, label)
    )


def control_pair(seed, index):
    """One random member enters the sample. Marginals alone do not determine the key."""
    names = tuple("P" + _draw(seed, index, f"name{j}").hex()[:12] for j in range(4))
    names = _ordered(seed, index, names, "entity")
    editions = dict(zip(("I", "II"), _ordered(seed, index, ("I", "II"), "edition")))
    reason = _pick(seed, index, "dimension", tuple(patterns()))
    yes, no = _pick(seed, index, "pair", patterns()[reason])
    return (
        reason,
        _instantiate(seed, index, "target", yes, names, editions),
        _instantiate(seed, index, "target", no, names, editions),
    )


@lru_cache(maxsize=1)
def _controls():
    pool = {key: [] for key in ("positive", "negative", "ambiguous", "common", "absent")}
    for yes, no in patterns()["scope"] + patterns()["direction"] + patterns()["polarity"]:
        pool["positive"].append(yes)
        pool["negative"].append(no)
        for q in (yes, no):
            unscoped = replace(q, scope=None)
            value = truth(unscoped)
            pool[{"NONE": "absent", "ABSTAIN": "ambiguous"}.get(value, "common")].append(unscoped)
    return pool


def example(seed, index):
    """Generate one independent world. Its probes do not enter the sample separately."""
    _, positive, negative = control_pair(seed, index)
    target = positive if _draw(seed, index, "match")[0] < 128 else negative
    editions = {"I": target.scope, "II": "I" if target.scope == "II" else "II"}

    def probe(name, options):
        pool = _controls()[_pick(seed, index, name + "-kind", options)]
        # Disjoint entities prevent a scored probe from giving away either
        # the selected binding or the full set of local exclusion witnesses.
        names = (
            target.subject,
            *("P" + _draw(seed, index, f"control/{name}/{i}").hex()[:12] for i in range(3)),
        )
        return _instantiate(
            seed, index, name, _pick(seed, index, name + "/graph", pool), names, editions
        )

    probes = (
        ("change", probe("change", ("positive", "common"))),
        ("negative", probe("negative", ("negative", "absent"))),
        ("ambiguous", probe("ambiguous", ("ambiguous",))),
    )
    return World(_id(target, probes), target, probes)


def _validate(world):
    require(world.id == _id(world.target, world.probes), "Changed world")
    require(
        tuple(k for k, _ in world.probes) == ("change", "negative", "ambiguous"), "Missing probe"
    )
    queries = (world.target, *(q for _, q in world.probes))
    all_names = set()
    subject = world.target.subject
    scope = world.target.scope
    require(scope in ("I", "II"), "Unknown edition")
    for index, q in enumerate(queries):
        names = {item for _, a, b, _ in q.edges for item in (a, b)}
        require(
            len(names) == 4 and all(re.fullmatch("P[0-9a-f]{12}", n) for n in names),
            "Invalid names",
        )
        require(
            not all_names or all_names.intersection(names) == {subject},
            "Probe reveals target facts",
        )
        all_names.update(names)
        require(
            q.subject == subject and (q.scope is None if index == 3 else q.scope in (scope, None)),
            "Changed request",
        )
        require(len(q.edges) == 4 and len(set(q.edges)) == 4, "Changed load")
        for edition, start, end, sign in q.edges:
            require(
                edition in ("I", "II")
                and start in names
                and end in names
                and start != end
                and type(sign) is bool,
                "Invalid edge",
            )
        current = [(a, b, p) for e, a, b, p in q.edges if e == scope]
        require(
            len(current) == 2
            and sum(p for _, _, _, p in q.edges) == 3
            and any(b == subject and p for _, a, b, p in q.edges)
            and any(a == subject for _, a, b, p in q.edges),
            "Missing foil",
        )
    correct, change, negative, ambiguous = map(truth, queries)
    require(
        correct != change and change in all_names and negative == "NONE" and ambiguous == "ABSTAIN",
        "Invalid distinguishing probes",
    )
    return frozenset(all_names)


@dataclass(frozen=True)
class Observation:
    world: str
    profile: Profile
    probes: tuple
    routed: bool
    raw: tuple
    final: str | None
    used: bool


def upper(errors, answered):
    """One-sided exact 95% Clopper–Pearson upper limit, for independent cases."""
    require(type(errors) is type(answered) is int and 0 <= errors <= answered, "Invalid counts")
    if answered == 0:
        return None
    if errors == answered:
        return 1.0
    if errors == 0:
        return -math.expm1(math.log(0.05) / answered)
    # Bisection of P_p[X <= errors] = .05. Avoid overflow for extreme tails.
    coefficients = [math.log(math.comb(answered, i)) for i in range(errors + 1)]
    left, right = 0.0, 1.0
    for _ in range(55):
        p = (left + right) / 2
        if p in (left, right):
            break
        mass = math.fsum(
            math.exp(c + i * math.log(p) + (answered - i) * math.log1p(-p))
            for i, c in enumerate(coefficients)
        )
        if mass > 0.05:
            left = p
        else:
            right = p
    return right


@dataclass(frozen=True)
class Score:
    worlds: int
    answered: int
    errors: int
    abstained: int
    unrouted: int
    completed: int
    vetoed: int
    used: int
    withheld: int
    negative: int
    malformed: int
    raw_none: int
    veto_recovered: int

    @property
    def conditional_upper(self):
        return upper(self.errors, self.answered)

    @property
    def qualified(self):
        return self.answered >= 299 and self.conditional_upper <= 0.01

    def metrics(self):
        return dict(
            **asdict(self),
            coverage=self.answered / self.worlds,
            unconditional_accuracy=(self.answered - self.errors) / self.worlds,
            completion=self.completed / self.worlds,
            diagnostic_raw_error_upper=self.conditional_upper,
            end_to_end_error_upper=upper(self.worlds - self.completed, self.worlds),
            noncoverage_upper=upper(self.worlds - self.answered, self.worlds),
            wrong_publications=self.worlds - self.completed - self.withheld,
            issued=self.worlds - self.withheld,
            wrong_among_issued_upper=upper(
                self.worlds - self.completed - self.withheld, self.worlds - self.withheld
            ),
        )


def assess(profile, worlds, observations):
    """Score the pre-verification raw proposal separately from the checked policy."""
    profile.validate()
    require(worlds and len(worlds) == len(observations), "Partial cohort")
    answered = errors = abstained = unrouted = completed = vetoed = used = withheld = negative = 0
    malformed = raw_none = veto_recovered = 0
    seen = set()
    ids = set()
    for w, r in zip(worlds, observations):
        names = _validate(w)
        require(not seen.intersection(names) and w.id not in ids, "Reused source world")
        ids.add(w.id)
        seen.update(names)
        names = {x for _, a, b, _ in w.target.edges for x in (a, b)}
        require(r.world == w.id and r.profile == profile, "Cohort or profile mismatch")
        r.profile.validate()
        require(type(r.used) is type(r.routed) is bool, "Invalid selection")
        require(
            type(r.raw) is tuple and bool(r.raw) == r.routed and len(r.raw) <= 3,
            "Invalid proposal count",
        )
        require(
            type(r.probes) is tuple
            and all(type(item) is tuple and len(item) == 2 for item in r.probes),
            "Unstable probes",
        )
        require(tuple(k for k, _ in r.probes) == tuple(k for k, _ in w.probes), "Probe order")
        passed = all(
            type(value) is str and value == truth(q)
            for (_, value), (_, q) in zip(r.probes, w.probes)
        )
        require(passed or not r.routed, "Vetoed worker")
        vetoed += not passed
        gold = truth(w.target)
        negative += gold == "NONE"
        first = r.raw[0] if r.routed else None
        if not r.routed:
            unrouted += 1
        elif type(first) is str and first == "ABSTAIN":
            abstained += 1
        else:
            answered += 1
            raw_none += type(first) is str and first == "NONE"
            malformed += type(first) is not str or first not in names and first != "NONE"
            errors += type(first) is not str or first != gold
        correct = type(r.final) is str and r.final == gold
        veto_recovered += not passed and correct
        completed += correct
        withheld += r.final is None
        require(
            not r.used or (correct and passed and type(first) is str and first == gold),
            "Unsupported proposal credited",
        )
        used += r.used
    return Score(
        len(worlds),
        answered,
        errors,
        abstained,
        unrouted,
        completed,
        vetoed,
        used,
        withheld,
        negative,
        malformed,
        raw_none,
        veto_recovered,
    )


@dataclass(frozen=True)
class Assessment:
    profile: Profile
    calibration: Score
    evaluation: Score

    @property
    def calibrated(self):
        return self.calibration.qualified and self.evaluation.qualified

    @property
    def passed(self):
        s = self.evaluation
        c = self.calibration
        return (
            c.worlds == c.completed + c.withheld == 300
            and s.worlds == s.completed == 300
            and s.used > 0
            and 0 < s.negative < s.worlds
        )

    def transfers_to(self, profile):
        return (
            self.calibrated
            and self.passed
            and type(profile) is Profile
            and json.dumps(asdict(self.profile), sort_keys=True)
            == json.dumps(asdict(profile), sort_keys=True)
        )


def confirm(profile, calibration, observations, evaluation, heldout):
    require(len(calibration) == len(evaluation) == 300, "Incomplete split")
    a = assess(profile, calibration, observations)
    b = assess(profile, evaluation, heldout)
    used = set().union(*(_validate(w) for w in calibration))
    require(all(not used.intersection(_validate(w)) for w in evaluation), "Contaminated evaluation")
    return Assessment(profile, a, b)


SIZES = {"development": 100, "calibration": 300, "evaluation": 300}


def commit_splits(development, calibration, evaluation):
    """Commit secret split seeds before generating any non-test world."""
    seeds = (development, calibration, evaluation)
    require(
        all(type(k) is bytes and len(k) == 32 for k in seeds) and len(set(seeds)) == 3,
        "Need three independent 256-bit split seeds",
    )
    return {name: sha256(seed).hexdigest() for name, seed in zip(SIZES, seeds)}


def check_split(commitments, name, seed, worlds):
    require(
        set(commitments) == set(SIZES)
        and len(set(commitments.values())) == 3
        and all(type(e) is str and re.fullmatch("[0-9a-f]{64}", e) for e in commitments.values()),
        "Unbound split",
    )
    require(
        name in SIZES
        and type(seed) is bytes
        and len(seed) == 32
        and hmac.compare_digest(commitments[name], sha256(seed).hexdigest()),
        "Wrong seed",
    )
    require(len(worlds) == SIZES[name], "Wrong split size")
    for i, world in enumerate(worlds):
        _validate(world)
        require(world == example(seed, i), "Selection or order changed")


def observe(profile, world, events):
    """Project a single authenticated, ordered call history, never a scored draft.

    Each triple contains an event type, exact submitted query (without the fixed
    wrapper) and actual output. The final two entries come from the independent
    checker and its lineage scan. A verifier still has to authenticate the
    template, actual order, fresh contexts and successful use of the first call.
    """
    _validate(world)
    require(type(events) in (list, tuple) and 6 <= len(events) <= 9, "Incomplete trace")
    probes = []
    for (name, q), (kind, text, raw) in zip(world.probes, events):
        require(name == kind and text == q.render(), "Wrong control")
        probes.append((name, raw))
    require(all(text == world.target.render() for _, text, _ in events[3:]), "Changed target")
    require(
        events[3][0] == "route"
        and events[-2][0] == "checked"
        and events[-1][0] == "used"
        and all(k == "target" for k, _, _ in events[4:-2]),
        "Illegal selection order",
    )
    result = Observation(
        world.id,
        profile,
        tuple(probes),
        events[3][2],
        tuple(out for _, _, out in events[4:-2]),
        events[-2][2],
        events[-1][2],
    )
    assess(profile, [world], [result])
    return result


@dataclass(frozen=True)
class Cost:
    world: str
    tokens: tuple
    elapsed_ms: int
    peak: int
    disk: int


def usage(observations, costs):
    require(len(observations) == len(costs) > 0, "Missing charges")
    calls = tokens = elapsed = peak = disk = inputs = outputs = 0
    for r, c in zip(observations, costs):
        require(r.world == c.world and 3 + len(r.raw) == len(c.tokens) <= 6, "Changed charges")
        replies = tuple(answer for _, answer in r.probes) + r.raw
        require(len(replies) == len(c.tokens), "Missing replies")
        for (a, b), reply in zip(c.tokens, replies):
            require(
                type(a) is type(b) is int and a > 0 and b >= 0 and a + b <= 1024, "Unpriced call"
            )
            require(b > 0 or reply in (None, ""), "Uncharged output")
            inputs += a
            outputs += b
            tokens += a + b
        require(
            type(c.elapsed_ms) is type(c.peak) is type(c.disk) is int
            and 0 < c.elapsed_ms <= 90000
            and 0 < c.peak <= 8 << 30
            and 0 <= c.disk <= 4 << 30,
            "Unpriced usage",
        )
        calls += len(c.tokens)
        elapsed += c.elapsed_ms
        peak = max(peak, c.peak)
        disk += c.disk
    require(calls <= 4200 and elapsed <= 63000000, "Study ceiling")
    return dict(
        calls=calls,
        tokens=tokens,
        input_tokens=inputs,
        output_tokens=outputs,
        elapsed_ms=elapsed,
        peak=peak,
        disk=disk,
    )


@dataclass(frozen=True)
class TransferCheck:
    baseline: Profile
    changed: Profile
    detected: bool
    transferred: bool

    def verify(self, profile):
        self.baseline.validate()
        self.changed.validate()
        require(
            self.baseline == profile
            and self.changed == replace(profile, model=self.changed.model)
            and self.changed.model != profile.model
            and self.detected is True
            and self.transferred is False,
            "No observed model identity veto",
        )


def evaluate(profile, commitments, cohorts, identity):
    """Full study gate, after dispatch and independent authentication.

    Never call confirm alone to accept a study. All three frozen splits,
    including the preregistered seed commitments and charges, are required.
    """
    require(type(identity) is TransferCheck, "Missing policy control")
    identity.verify(profile)
    require(set(cohorts) == set(SIZES), "Incomplete study")
    all_names = set()
    groups = {}
    observations = []
    charges = []
    for name in SIZES:
        seed, worlds, traces, costs = cohorts[name]
        check_split(commitments, name, seed, worlds)
        require(len(worlds) == len(traces) == len(costs), "Incomplete trials")
        seen = set().union(*(_validate(w) for w in worlds))
        require(not all_names.intersection(seen), "Cross-split contamination")
        all_names.update(seen)
        outputs = [observe(profile, w, trace) for w, trace in zip(worlds, traces)]
        # Keep the two directions of the decision visible separately.
        strata = {}
        for sign in ("positive", "negative"):
            members = [
                i
                for i, w in enumerate(worlds)
                if (truth(w.target) == "NONE") == (sign == "negative")
            ]
            require(members, "Missing stratum")
            strata[sign] = assess(
                profile, [worlds[i] for i in members], [outputs[i] for i in members]
            ).metrics()
            strata[sign]["usage"] = usage(
                [outputs[i] for i in members], [costs[i] for i in members]
            )
        score = assess(profile, worlds, outputs)
        groups[name] = dict(score=score.metrics(), strata=strata, usage=usage(outputs, costs))
        observations.extend(outputs)
        charges.extend(costs)
    result = confirm(
        profile,
        cohorts["calibration"][1],
        observations[100:400],
        cohorts["evaluation"][1],
        observations[400:],
    )
    passed = result.passed and all(
        group["score"]["wrong_publications"] == 0 for group in groups.values()
    )
    return dict(
        passed=passed,
        calibrated=result.calibrated and passed,
        confirmed_upper=result.evaluation.conditional_upper
        if passed and result.calibrated
        else None,
        profile=asdict(profile),
        groups=groups,
        usage=usage(observations, charges),
    )
