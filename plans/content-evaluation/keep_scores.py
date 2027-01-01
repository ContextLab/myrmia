"""Paired writing scores. The sampling unit is always an entire user request."""

import csv
from fractions import Fraction
import json
from pathlib import Path
from random import Random
import sys

from fresh_scores import CASES, METRICS

METHODS = "BOACDE"
PAIRS = (("B", "A", "D"), ("O", "C", "E"))
FIELDS = ("case", "method", "overall", "parts", "valid", "missing")


# Frozen reference lengths and 3,008-token assignments from fresh-votes.csv
# and keep-clues.csv. Any change to the comparison needs a new study.
REQUIREMENTS = {
    family + str(i): n
    for family, sizes in {
        "p": (2, 2, 2, 2, 2),
        "b": (4, 2, 4, 3, 3),
        "c": (3, 3, 3, 3, 3),
        "h": (3, 4, 4, 4, 3),
    }.items()
    for i, n in enumerate(sizes, 1)
}
UNCHANGED = set("b1B c1O p2B p2O p3B p3O h3B h3O h4B h4O".split())
SELECTED = set("p1B p1O b2B c2O h2B h2O b3B b3O c3B c3O p4B b4B c4B p5B h5O".split())


def require(cond):
    if not cond:
        raise ValueError("Incomplete or inconsistent vote or coverage data")


def table(rows):
    data = {tag: {} for tag in CASES}
    valid = {}
    missing = []
    for r in rows:
        require(set(r) == set(FIELDS))
        case, method = r["case"], r["method"]
        require(case in data and method in set(METHODS) and method not in data[case])
        code = r["valid"]
        require(code in {"00", "01", "10", "11"} and valid.setdefault(case, code) == code)
        items = r["parts"].split()
        require(len(items) == REQUIREMENTS[case])
        require(r["missing"] in ("0", "1"))
        blank = r["missing"] == "1"
        if blank:
            missing.append(case + "-" + method)
        marks = r["overall"]
        require(len(marks) == 2 and set(marks) <= set("PTFA"))
        require(all(len(item) == 2 and set(item) <= set("PFA") for item in items))
        for j, g in enumerate(marks):
            vote = [v[j] for v in items]
            if blank:
                require(g == "F" and set(vote) == {"F"})
            else:
                require((g == "A") == (code[j] == "0"))
                require(all((v == "A") == (code[j] == "0") for v in vote))
            if g in "PT":
                require(set(vote) == {"P"})
        data[case][method] = tuple(int(v == "PP") for v in items) + (
            int(marks == "PP"),
            int(set(marks) <= set("PT")),
        )
    require(all(set(v) == set(METHODS) for v in data.values()))
    return data, sorted(k for k, v in valid.items() if v != "11"), sorted(missing)


def values(v):
    return Fraction(sum(v[:-2]), len(v) - 2), v[-2], v[-1]


def sample(totals, draws):
    """Sum fixed-size integer scores inside each sampled cluster. Ignore empty draws."""
    n = sum(t[0] for t in totals)
    if not n:
        return dict(pairs=0)
    base = [sum(t[i] for t in totals) / (12 * n) for i in range(1, 7)]
    samples = [[] for _ in METRICS]
    delta = [(t[0], t[4] - t[1], t[5] - t[2], t[6] - t[3]) for t in totals]
    for ids in draws:
        count = x = y = z = 0
        for i in ids:
            a, b, c, d = delta[i]
            count += a
            x += b
            y += c
            z += d
        if count:
            for h, v in zip(samples, (x, y, z)):
                h.append(v / (12 * count))
    k = len(samples[0])
    require(k)
    result = dict(pairs=n, empty_draws=len(draws) - k)
    for i, name in enumerate(METRICS):
        v = sorted(samples[i])
        result[name] = dict(
            ordinary=base[i],
            expanded=base[i + 3],
            difference=sum(d[i + 1] for d in delta) / (12 * n),
            interval=[v[(k - 1) // 40], v[(39 * k - 1) // 40]],
        )
    return result


def report(rows, coverage):
    data, ungradable, missing = table(rows)
    if ungradable:
        return dict(invalid=ungradable, comparison=None, missing=missing)
    overall = {}
    pairs = {}
    for v in coverage:
        if v["room"] != "3008":
            continue
        key = v["case"], v["method"]
        require(key not in pairs and v["changed"] in ("0", "1"))
        require(int(v["selected_before"]) >= 0)
        pairs[key] = (
            "selected"
            if int(v["selected_before"]) > 0
            else "other"
            if v["changed"] == "1"
            else "unchanged"
        )
        require((pairs[key] == "unchanged") == (v["changed"] == "0") and v["selected_after"] == "0")
    require(set(pairs) == {(tag, m) for tag in CASES for m in "BO"})
    require({"".join(k) for k, group in pairs.items() if group == "selected"} == SELECTED)
    require({"".join(k) for k, group in pairs.items() if group == "unchanged"} == UNCHANGED)
    groups = {key: [] for key in ["all", "changed", "unchanged", "selected", "other"]}
    repeated_gain = []
    repeated_loss = []
    controls = [t for t in missing if t[-1] in "AC"]
    for tag in CASES:
        records = data[tag]
        totals = {k: [0] * 7 for k in groups}
        details = overall[tag] = {}
        for original, m, e in PAIRS:
            kind = pairs[tag, original]
            before, after = records[m], records[e]
            scores = [1] + [int(12 * v) for v in (*values(before), *values(after))]
            for k in {"all", kind, "unchanged" if kind == "unchanged" else "changed"}:
                totals[k] = [a + b for a, b in zip(totals[k], scores)]
            keys = [f"part{i + 1}" for i in range(len(before) - 2)] + ["complete", "substance"]
            details[original] = dict(
                kind=kind,
                gain=[key for key, a, b in zip(keys, before, after) if b > a],
                loss=[key for key, a, b in zip(keys, before, after) if a > b],
            )
        for k in groups:
            groups[k].append(totals[k])
        for direction, arr in [("gain", repeated_gain), ("loss", repeated_loss)]:
            for key in keys:
                if all(key in details[s][direction] for s in "BO"):
                    arr.append(tag + "." + key)
    rng = Random(7)
    draws = [[rng.randrange(5) * 4 + j for j in range(4) for _ in range(5)] for _ in range(20000)]
    scores = {k: sample(ts, draws) for k, ts in groups.items()}
    candidates = [
        v
        for v in repeated_gain
        if not v.startswith("p")
        and ".part" in v
        and all(overall[v[:2]][m]["kind"] != "unchanged" for m in "BO")
    ]
    possible = (
        not controls
        and not repeated_loss
        and bool(candidates)
        and all(
            scores[group]["parts"]["difference"] > 0
            and all(scores[group][m]["difference"] >= 0 for m in ("complete", "substance"))
            for group in ("all", "changed")
        )
    )
    return dict(
        scores=scores,
        details=overall,
        missing=missing,
        repeated_gain=repeated_gain,
        repeated_loss=repeated_loss,
        requires_trace=candidates,
        numerically_eligible=possible,
    )


if __name__ == "__main__":
    with Path(sys.argv[1]).open() as f, Path(__file__).with_name("keep-clues.csv").open() as c:
        print(json.dumps(report(csv.DictReader(f), csv.DictReader(c)), indent=2))
