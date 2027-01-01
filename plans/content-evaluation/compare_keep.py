"""Reconcile both votes with prior locked grades and count opportunities for repeated gains."""

import csv
from fractions import Fraction
import json
from pathlib import Path
import sys

from fresh_scores import parse, votes
from keep_scores import table, values, require

LIB = Path(__file__).resolve().parent


def load(path):
    with path.open(newline="") as file:
        return list(csv.DictReader(file))


def compare(path):
    earlier = parse(load(LIB / "fresh-votes.csv"))
    current, invalid, missing = table(load(path))
    require(not invalid)
    restored = {
        (r["case"], r["method"]): {int(v.split("/")[0]) for v in r["added"].split()}
        for r in load(LIB / "keep-clues.csv")
        if r["room"] == "3008"
    }
    result = {}
    marked = []
    available = []
    sums = {}
    for tag, g in current.items():
        prior = votes(earlier[tag], False)
        part_count = len(g["A"]) - 2
        keys = [f"part{i + 1}" for i in range(part_count)] + ["complete", "substance"]

        def bits(m):
            if m in "UVW":
                return tuple(int(m in prior[k]) for k in keys)
            return g[m]

        def score(methods):
            row = [values(bits(m)) for m in methods]
            totals = sums.setdefault(methods, [Fraction(0), 0, 0])
            for j in range(3):
                totals[j] += sum(x[j] for x in row)
            return ["".join(str(v) for v in bits(m)) for m in methods]

        result[tag] = {m: score(m) for m in ("UVW", "BO", "AC", "DE")}
        result[tag]["changed_credit"] = {
            m: [key for k, key in enumerate(keys) if (m in prior[key]) != bool(g[m][k])]
            for m in "BO"
        }
        for j, k in enumerate(keys):
            if (
                j < part_count
                and not tag.startswith("p")
                and all(j + 1 in restored[tag, m] for m in "BO")
            ):
                marked.append(tag + "." + k)
                if not any(g[m][j] or tag + "-" + m in missing for m in "AC"):
                    available.append(tag + "." + k)
        for methods in ("AC", "DE"):
            result[tag]["whole_gaps_" + methods] = [
                k
                for j, k in enumerate(keys)
                if sum(m in prior[k] for m in "UVW") >= 2 and not any(g[m][j] for m in methods)
            ]
    summary = {
        methods: dict(
            parts=float(parts / (len(current) * len(methods))),
            complete=complete,
            substance=substance,
        )
        for methods, (parts, complete, substance) in sums.items()
    }
    return dict(
        restored_twice=marked,
        eligible_marked=available,
        missing=missing,
        summary=summary,
        cases=result,
    )


if __name__ == "__main__":
    print(json.dumps(compare(Path(sys.argv[1])), indent=2))
