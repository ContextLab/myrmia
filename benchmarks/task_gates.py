"""Quality decisions over complete, independently observed study projections.

Does not select cases, open data, issue permits, infer reviewer independence
or accept a worker's self-reported outcomes. Identities, order, costs, v1
scoring and mapping of blind decisions come from the separate observers.
"""

from collections import Counter
from math import ceil, lcm
from fractions import Fraction
import random
from statistics import median, stdev

from .task_matrix import reviewer_id

ARMS = ("reader", "matched", "prefix", "full", "evidence")
GATED = ARMS[:3]
LABELS = ("supported", "insufficient", "missing", "invalid", "contradicted", "abstained")
RUBRIC = frozenset(
    (
        "chronology",
        "attribution",
        "continuity",
        "coherence",
        "causality",
        "subjects",
        "salience",
        "substantive",
        "layout",
        "citations",
        "unclipped",
        "consistent",
        "all_plots",
    )
)


def require(value, reason):
    if not value:
        raise ValueError(reason)


def _name(s):
    return type(s) is str and s == s.strip() and bool(s)


def _schedule_keys(keys):
    require(
        all(_name(k) for k in keys)
        and Counter(keys.values()) == Counter(base=3, namesake=3, missing=3, conflict=3),
        "schedule inventory",
    )


def offline(keys, control, candidate):
    """Each item is the independent delivery oracle's hit and rival coverage."""
    _schedule_keys(keys)

    def hits(obs, enforce):
        require(list(obs) == list(keys), "incomplete offline arm")
        selected = set()
        for k, pair in obs.items():
            require(
                type(pair) is tuple
                and len(pair) == 2
                and type(pair[0]) is bool
                and type(pair[1]) is bool
                and (not enforce or pair[1]),
                "missing mandatory rival or invalid delivery",
            )
            if pair[0]:
                selected.add(k)
        return selected

    return hits(control, False) < hits(candidate, True)


def scheduling(keys, control, candidate):
    """Live study only. Require diagnostic, alignment and rival checks in both arms."""
    _schedule_keys(keys)

    def arm(rows):
        require(list(rows) == list(keys), "incomplete live arm")
        hits = set()
        costs = []
        for key, row in rows.items():
            kind = keys[key]
            negative = kind in ("missing", "conflict")
            require(
                set(row) == {"diagnosis", "supported", "tokens", "issued", "rivals", "aligned"}
                and row["rivals"] is True
                and row["aligned"] is True
                and type(row["tokens"]) is int
                and row["tokens"] > 0
                and type(row["issued"]) is bool
                and row["supported"] is row["issued"]
                and row["diagnosis"] == (kind if negative else None)
                and not (negative and row["issued"]),
                "invalid live observation",
            )
            if row["issued"]:
                hits.add(key)
            costs.append(row["tokens"])
        return hits, median(costs)

    before, cost = arm(control)
    after, new_cost = arm(candidate)
    return "linked" if before < after and new_cost <= cost else "ordinary"


def _score(v):
    require(type(v) in (int, float) and 0 <= v <= 1, "invalid joint score")
    return v


def _panel(rows, ids):
    require(
        tuple(rows) == tuple(ids) and all(_name(i) and set(rows[i]) == set(ARMS) for i in ids),
        "incomplete or reordered panel",
    )


def size(dev):
    require(len(dev) == 16, "development panel size")
    _panel(dev, tuple(dev))
    for row in dev.values():
        for v in row.values():
            _score(v)
    sigma = max(stdev(row["evidence"] - row[m] for row in dev.values()) for m in GATED)
    return max(128, ceil(((1.96 + 0.842) * sigma / 0.05) ** 2))


def comparison(ids, sample, rows, audit):
    """Require the separately committed order, sample, v1 pairs and adjudicated support."""
    n = len(ids)
    require(n >= 128 and len(sample) == 64 and set(sample) <= set(ids), "invalid cohort")
    _panel(rows, ids)
    _panel(audit, sample)
    em = Counter()
    support = Counter()
    issued = Counter()
    for i in ids:
        for m in ARMS:
            v = rows[i][m]
            require(
                type(v) in (tuple, list) and len(v) == 2 and type(v[1]) is int and v[1] in (0, 1),
                "invalid v1 observation",
            )
            _score(v[0])
            em[m] += v[1]
            if i in audit:
                label = audit[i][m]
                require(label in LABELS, "unknown support")
                if label == "abstained":
                    require(v[0] == v[1] == 0, "score for abstention")
                else:
                    issued[m] += 1
                support[m] += label == "supported"
    passed = all(issued[m] for m in ARMS)
    contrasts = {}
    rng = random.Random(1024)
    # Use the exact recorded decimal scores. 0.25 minus 0.20 is exactly
    # five points. Binary subtraction can wrongly fail that boundary.
    diff = {
        m: [Fraction(str(rows[i]["evidence"][0])) - Fraction(str(rows[i][m][0])) for i in ids]
        for m in ARMS[:-1]
    }
    scale = lcm(*(v.denominator for values in diff.values() for v in values))
    diffs = {m: [int(v * scale) for v in values] for m, values in diff.items()}
    draws = {m: [] for m in diffs}
    for _ in range(20000):
        picks = rng.choices(range(n), k=n)
        for m, values in diffs.items():
            draws[m].append(sum(map(values.__getitem__, picks)))
    for m, values in diffs.items():
        d = sorted(draws[m])
        gain = sum(values) / (n * scale)
        backed = (
            issued[m] > 0
            and issued["evidence"] > 0
            and support["evidence"] >= support[m]
            and support["evidence"] * issued[m] >= support[m] * issued["evidence"]
        )
        contrasts[m] = dict(
            gain=gain,
            low=d[500] / (n * scale),
            high=d[19499] / (n * scale),
            em=(em["evidence"] - em[m]) / n,
            support=backed,
        )
        if m in GATED:
            passed &= (
                backed and 20 * sum(values) >= n * scale and d[500] > 0 and em["evidence"] >= em[m]
            )
    return dict(passed=passed, contrasts=contrasts, issued=dict(issued), supported=dict(support))


def literary(inventory, claims, votes, resolution=None, *, disputes=None):
    """Two blind reviews of every claim, hidden event and report criterion."""
    require(
        type(inventory) in (set, frozenset)
        and len(inventory) == 28
        and all(
            type(k) is tuple and len(k) == 2 and type(k[0]) is int and _name(k[1])
            for k in inventory
        )
        and inventory == {(i, key) for i in range(14) for key in ("conflict", "outcome")},
        "event inventory",
    )
    require(
        type(claims) in (set, frozenset)
        and claims
        and all(map(_name, claims))
        and claims.isdisjoint(RUBRIC),
        "claim inventory",
    )
    require(
        len(votes) == 2 and all(map(_name, votes)) and len({reviewer_id(n) for n in votes}) == 2,
        "missing readers",
    )
    expected = inventory | claims | RUBRIC

    def validate(row, keys):
        require(
            set(row) == keys
            and all(type(v) is bool for v in row.values())
            and all(type(k) is str or type(k[0]) is int for k in row),
            "invalid ballot",
        )

    a, b = votes.values()
    validate(a, expected)
    validate(b, expected)
    disputed = {k for k in a if a[k] != b[k]}
    if disputes is not None:
        # The collector compares complete ballots, including the exact claim
        # IDs and attribution flags. Equal headline votes can still disagree.
        require(
            type(disputes) in (set, frozenset)
            and disputed <= disputes <= expected
            # Only events have cited claims. Passing claims cannot carry
            # adverse flags. Rubric rows have no extra judgment fields.
            and all(k in inventory or (k in claims and not a[k]) for k in disputes - disputed)
            and all(type(k) is str or type(k[0]) is int for k in disputes),
            "incomplete dispute inventory",
        )
        disputed = disputes
    if not disputed:
        require(resolution is None, "extra adjudication")
        return all(a.values())
    require(
        type(resolution) is tuple
        and len(resolution) == 2
        and _name(resolution[0])
        and reviewer_id(resolution[0]) not in {reviewer_id(n) for n in votes},
        "missing independent adjudication",
    )
    validate(resolution[1], disputed)
    return all((a | resolution[1]).values())


def report_reviews(keys, output, claims, audits):
    """Require both independently sealed review projections on one report.

    The collector maps one-based volumes to zero-based positions and binds
    each blind ballot to its event key, report bytes and material claim set.
    """
    from .task_matrix import sha

    require(
        type(keys) is tuple
        and len(keys) == 2
        and all(map(sha, keys))
        and len(set(keys)) == 2
        and sha(output)
        and output not in keys,
        "invalid commitments",
    )
    require(type(audits) in (list, tuple) and len(audits) == 2, "missing review")
    results = []
    readers = set()
    adjudicators = set()
    for key, row in zip(keys, audits):
        require(
            set(row) == {"key", "output", "claims", "inventory", "votes", "resolution", "disputes"}
            and row["disputes"] is not None
            and row["key"] == key
            and row["output"] == output
            and row["claims"] == claims,
            "changed audit target",
        )
        results.append(
            literary(
                row["inventory"], claims, row["votes"], row["resolution"], disputes=row["disputes"]
            )
        )
        readers.update(reviewer_id(name) for name in row["votes"])
        if row["resolution"] is not None:
            adjudicators.add(reviewer_id(row["resolution"][0]))
    require(readers.isdisjoint(adjudicators), "conflicted adjudication")
    return dict(exposed=results[0], independent=results[1], passed=all(results))
