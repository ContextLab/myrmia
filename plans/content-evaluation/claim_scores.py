"""Paired comparisons on held-out requests. Use only after the blind votes are locked."""

from collections import defaultdict
import csv
from fractions import Fraction
import json
from pathlib import Path
from random import Random
import sys


CASES = tuple(f + str(i) for i in range(1, 4) for f in "pbch")
METHODS = "UVBAGR"
FIELDS = ("case", "method", "valid", "parts", "overall", "extra", "bytes", "over", "fallback")
METRICS = ("parts", "complete", "substance", "extra")


def require(ok):
    if not ok:
        raise ValueError("Invalid claim comparison data")


def parse(rows, counts):
    out = defaultdict(dict)
    valid = {}
    for r in rows:
        require(set(r) == set(FIELDS))
        t, m = r["case"], r["method"]
        require(t in CASES and m in set(METHODS) and m not in out[t])
        flags = r["valid"]
        require(flags in ("00", "01", "10", "11") and valid.setdefault(t, flags) == flags)
        parts = r["parts"].split()
        require(
            len(parts) == counts[t] and 2 <= len(parts) <= 4 and (t[0] != "p" or len(parts) == 2)
        )
        top = r["overall"]
        extra = r["extra"]
        size = int(r["bytes"])
        require(size >= 0 and len(top) == 2 and set(top) <= set("PTFA"))
        require(len(extra) == 2 and set(extra) <= set("01"))
        require(all(len(v) == 2 and set(v) <= set("PFA") for v in parts))
        require(r["over"] in ("0", "1") and r["fallback"] in ("0", "1"))
        require(r["fallback"] == "0" or (size and m in "GR"))
        for i, g in enumerate(top):
            votes = {v[i] for v in parts}
            if not size:
                require(g == "F" and votes == {"F"} and extra[i] == "0")
            elif flags[i] == "0":
                require(g == "A" and votes == {"A"} and extra[i] == "0")
            else:
                require(g != "A" and "A" not in votes)
                if g in "PT":
                    require(votes == {"P"} and extra[i] == "0")
        out[t][m] = r
    require(
        set(out) == set(CASES) == set(counts) and all(set(d) == set(METHODS) for d in out.values())
    )
    for t, d in out.items():
        for method in "GR":
            if d[method]["fallback"] == "1":
                require(
                    all(d[method][k] == d["B"][k] for k in ("bytes", "parts", "overall", "extra"))
                )
    return out, [t for t in CASES if valid[t] != "11"]


def bits(row, stress=False):
    parts = tuple(int(v == "PP") for v in row["parts"].split())
    top = row["overall"]
    if stress and row["over"] == "1":
        return (0,) * (len(parts) + 2)
    return parts + (int(top == "PP"), int(set(top) <= set("PT")))


def vector(row, stress):
    v = bits(row, stress)
    return (Fraction(sum(v[:-2]), len(v) - 2), v[-2], v[-1], int("1" in row["extra"]))


def average(items):
    return tuple(Fraction(sum(seq), len(seq)) for seq in zip(*items, strict=True))


def summary(out, stress):
    data = {}
    losses = []
    whole_losses = []
    changes = {}
    for t in CASES:
        d = out[t]
        values = {m: vector(d[m], stress) for m in METHODS}
        values["whole"] = average([values[k] for k in "UV"])
        longer = max("BA", key=lambda m: int(d[m]["bytes"]))
        values["longer"] = values[longer]
        data[t] = values
        passed = {m: bits(d[m], stress) for m in METHODS}
        keys = [f"part{i + 1}" for i in range(len(passed["B"]) - 2)] + ["complete", "substance"]
        changes[t] = dict(
            longer=longer,
            passes={k: "".join(m for m in METHODS if passed[m][i]) for i, k in enumerate(keys)},
            failed_both={
                key: "".join(m for m in METHODS if d[m]["parts"].split()[i] == "FF")
                for i, key in enumerate(keys[:-2])
            },
            difference={
                m: {key: float(values["G"][i] - values[m][i]) for i, key in enumerate(METRICS)}
                for m in ("B", "longer", "R", "whole")
            },
        )
        for i, key in enumerate(keys):
            if all(passed[m][i] for m in "UV") and not passed["G"][i]:
                whole_losses.append(t + "." + key)
                if passed["B"][i]:
                    losses.append(t + "." + key)
    means = {m: average([data[t][m] for t in CASES]) for m in data[CASES[0]]}
    g = means["G"]
    eligible = (
        not losses
        and all(g[i] >= means["whole"][i] for i in range(3))
        and all(
            g[0] > means[m][0]
            and g[1] >= means[m][1]
            and g[2] >= means[m][2]
            and g[3] <= means[m][3]
            for m in ("B", "longer", "R")
        )
    )
    rates = {m: dict(zip(METRICS, map(float, v), strict=True)) for m, v in means.items()}
    return dict(
        rates=rates,
        protected_losses=losses,
        whole_losses=whole_losses,
        numerical=eligible,
        cases=changes,
    ), data


def intervals(data):
    rng = Random(7)
    draws = [[4 * rng.randrange(3) + j for j in range(4) for _ in range(3)] for _ in range(20000)]
    result = {}
    for m in ("B", "longer", "R", "whole"):
        comparison = {}
        for j, k in enumerate(METRICS):
            # 24 is divisible by 2, 3, 4 and their doubles.
            diff = [int(24 * (data[t]["G"][j] - data[t][m][j])) for t in CASES]
            sums = sorted(sum(diff[i] for i in selection) for selection in draws)
            comparison[k] = [sums[i] / (24 * len(CASES)) for i in (499, 19499)]
        result[m] = comparison
    return result


def report(rows, counts):
    d, bad = parse(rows, counts)
    if bad:
        return dict(invalid=bad, comparison=None)
    primary, data = summary(d, False)
    return dict(
        primary=primary,
        intervals=intervals(data),
        stress=summary(d, True)[0],
        missing=[t + "-" + m for t in CASES for m in METHODS if not int(d[t][m]["bytes"])],
        split_extra=[t + "-" + m for t in CASES for m in METHODS if len(set(d[t][m]["extra"])) > 1],
    )


if __name__ == "__main__":
    with Path(sys.argv[1]).open() as f:
        print(
            json.dumps(
                report(csv.DictReader(f), json.loads(Path(sys.argv[2]).read_bytes())), indent=2
            )
        )
