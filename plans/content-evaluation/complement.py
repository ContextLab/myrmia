"""Optimistic limits of selecting from already graded answers. No model calls."""

import json
from fractions import Fraction
from pathlib import Path
import sys

from compare_keep import compare
from keep_scores import values, require


def limits(cases, methods):
    parts = total = complete = subst = represented = 0
    pooled = Fraction()
    choices, varied, missed, whole = {}, [], [], []
    results = []
    for tag, row in cases.items():
        votes = {
            k: tuple(map(int, v))
            for group in ("UVW", "BO", "AC", "DE")
            for k, v in zip(group, row[group], strict=True)
        }
        group = [votes[m] for m in methods]
        passed = [any(items) for items in zip(*(v[:-2] for v in group), strict=True)]
        total += len(passed)
        parts += sum(passed)
        pooled += Fraction(sum(passed), len(passed))
        represented += int(all(passed))
        for i, ok in enumerate(passed):
            if not ok:
                missing = f"{tag}.part{i + 1}"
                missed.append(missing)
                if sum(votes[k][i] for k in "UVW") >= 2:
                    whole.append(missing)
        scores = [values(v) for v in group]
        best = max(scores)
        require(best == tuple(map(max, zip(*scores, strict=True))))
        choices[tag] = methods[scores.index(best)]
        results.append([*scores, best])
        if len({v[0] for v in scores}) > 1:
            varied.append(tag)
        complete += best[1]
        subst += best[2]
    n = len(results)
    means = [
        tuple(Fraction(sum(row[j][k] for row in results), n) for k in range(3))
        for j in range(len(methods) + 1)
    ]
    ideal = means[-1]
    diffs = [
        top - Fraction(sum(col), len(methods))
        for top, col in zip(ideal, zip(*means[:-1], strict=True), strict=True)
    ]
    fixed = [top - max(col) for top, col in zip(ideal, zip(*means[:-1], strict=True), strict=True)]
    result = dict(
        requests=n,
        total_parts=total,
        pooled_passed=parts,
        pooled_mean=float(pooled / n),
        represented=represented,
        chosen=choices,
        chosen_parts=float(ideal[0]),
        complete=complete,
        substance=subst,
        improvement_over_mean=list(map(float, diffs)),
        improvement_over_best_fixed=list(map(float, fixed)),
        varied=varied,
        shared_failures=missed,
        whole_successes_missing=whole,
    )
    if methods == "BOAC":
        result["sufficient_room"] = (
            min(diffs) >= Fraction(1, 20)
            and fixed[0] > 0
            and len(varied) >= 4
            and len({t[0] for t in varied}) >= 2
        )
    return result


def analyze(path):
    summary = compare(path)
    require(summary["missing"] == ["c5-C"])
    cases = summary["cases"]
    result = {m: limits(cases, m) for m in ("BO", "AC", "BOAC", "DE", "UVW")}
    result["without_c5"] = limits({k: v for k, v in cases.items() if k != "c5"}, "BOAC")
    result["check_detectability"] = all(
        result[k]["sufficient_room"] for k in ("BOAC", "without_c5")
    )
    return result


if __name__ == "__main__":
    print(json.dumps(analyze(Path(sys.argv[1])), indent=2))
