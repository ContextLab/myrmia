"""Reproduce the paired diagnostic from public votes. No access to model answers."""

from collections import Counter
import csv
from fractions import Fraction
import json
from pathlib import Path
from random import Random
from statistics import mean
import sys


FAMILIES = "pbch"
CASES = tuple(f + str(i) for i in range(1, 6) for f in FAMILIES)
WHOLE, SHORT = "UVW", "BO"
METHODS = WHOLE + SHORT
METRICS = ("parts", "complete", "substance")
FIELDS = ("case", "method", "overall", "parts", "valid", "missing", "over")


def parse(rows):
    """Two letters per vote pair in reviewer order. A means ungradable."""
    out = {tag: {} for tag in CASES}
    counts = {}
    validity = {}
    for row in rows:
        case, method = row["case"], row["method"]
        if (
            set(row) != set(FIELDS)
            or case not in out
            or method not in set(METHODS)
            or method in out[case]
        ):
            raise ValueError("Unexpected row or duplicate attempt")
        valid = row["valid"]
        if valid not in ("00", "01", "10", "11") or valid != validity.setdefault(case, valid):
            raise ValueError("Invalid or inconsistent request validity")
        overall = row["overall"]
        parts = row["parts"].split()
        n = counts.setdefault(case, len(parts))
        if n != len(parts) or not 2 <= n <= 4 or (case.startswith("p") and n != 2):
            raise ValueError("Invalid or inconsistent number of requirements")
        if any(row[k] not in ("0", "1") for k in ("missing", "over")):
            raise ValueError("Expected binary flag")
        if (
            len(overall) != 2
            or set(overall) - set("PTFA")
            or any(len(pair) != 2 or set(pair) - set("PFA") for pair in parts)
        ):
            raise ValueError("Invalid vote")
        for i, mark in enumerate(overall):
            if row["missing"] == "1" and (mark != "F" or any(p[i] != "F" for p in parts)):
                raise ValueError("Missing answer received credit")
            if row["missing"] == "0" and (mark == "A") != (valid[i] == "0"):
                raise ValueError("Vote inconsistent with request validity")
            if any((p[i] == "A") != (mark == "A") for p in parts):
                raise ValueError("Ungradable votes disagree")
            if mark in "PT" and any(p[i] != "P" for p in parts):
                raise ValueError("Overall credit despite a failed part")
        out[case][method] = (overall, parts, row["missing"] == "1", row["over"] == "1", valid)
    if any(set(group) != set(METHODS) for group in out.values()):
        raise ValueError("Incomplete table")
    return out


def votes(group, stress):
    by_part = {f"part{i + 1}": [] for i in range(len(group["U"][1]))}
    by_part.update(complete=[], substance=[])
    for method in METHODS:
        pair, parts, missing, over, _ = group[method]
        if missing or (stress and over):
            continue
        for i, p in enumerate(parts):
            if p == "PP":
                by_part[f"part{i + 1}"].append(method)
        if pair == "PP":
            by_part["complete"].append(method)
        if set(pair) <= set("PT"):
            by_part["substance"].append(method)
    return {key: "".join(val) for key, val in by_part.items()}


def gaps(passed):
    """Exact differences make zero reproducible even for fractions of thirds."""
    details = {}
    for tag, record in passed.items():
        values = {}
        for metric in METRICS:
            fields = (
                [v for k, v in record.items() if k.startswith("part")]
                if metric == "parts"
                else [record[metric]]
            )
            by_method = {m: Fraction(sum(m in v for v in fields), len(fields)) for m in METHODS}
            values[metric] = mean(by_method[m] for m in SHORT) - mean(by_method[m] for m in WHOLE)
        details[tag] = values
    return details


def intervals(diffs):
    # Two to four parts, averaged across two or three attempts. A scale of 72
    # gives integer differences for every possible row, including three parts.
    scale = 72
    values = {metric: [int(diffs[tag][metric] * scale) for tag in CASES] for metric in METRICS}
    samples = {metric: [] for metric in METRICS}
    rng = Random(7)
    for _ in range(20_000):
        pick = [rng.randrange(5) * 4 + j for j in range(4) for _ in range(5)]
        for metric, data in values.items():
            samples[metric].append(sum(data[i] for i in pick))
    return {
        k: [v[i] / (len(CASES) * scale) for i in (499, 19499)]
        for k, data in samples.items()
        for v in [sorted(data)]
    }


def summary(groups, stress=False):
    invalid = [tag for tag in CASES if groups[tag]["U"][4] != "11"]
    if invalid:
        return dict(ungradable=invalid, requests=len(groups), comparison=None)
    passed = {tag: votes(groups[tag], stress) for tag in CASES}
    differences = gaps(passed)
    flags = {"loss": [], "gain": []}
    for tag, record in passed.items():
        for field, winners in record.items():
            w, s = (len(set(winners) & set(ids)) for ids in (WHOLE, SHORT))
            if w >= 2 and s == 0:
                flags["loss"].append(tag + "." + field)
            if s == 2 and w <= 1:
                flags["gain"].append(tag + "." + field)
    tables = {}
    for family in (*FAMILIES, "all"):
        tags = [tag for tag in CASES if family == "all" or tag.startswith(family)]
        by_metric = {}
        for metric in METRICS:
            scores = {}
            for m in METHODS:

                def rate(tag):
                    values = passed[tag]
                    if metric == "parts":
                        return mean(m in v for k, v in values.items() if k.startswith("part"))
                    return int(m in values[metric])

                scores[m] = mean(rate(tag) for tag in tags)
            peers = {m: scores[m] - mean(scores[n] for n in WHOLE if n != m) for m in WHOLE}
            by_metric[metric] = dict(
                rates=scores,
                whole_vs_peers=peers,
                difference=float(mean(differences[tag][metric] for tag in tags)),
            )
        tables[family] = dict(requests=len(tags), scores=by_metric)
    return dict(
        passes=passed,
        differences={k: {m: float(v) for m, v in row.items()} for k, row in differences.items()},
        flags=flags,
        tables=tables,
        intervals=intervals(differences),
    )


def report(rows):
    groups = parse(rows)
    counts = Counter()
    for group in groups.values():
        for overall, parts, missing, over, _ in group.values():
            counts["split_overall"] += overall[0] != overall[1]
            counts["split_parts"] += sum(p[0] != p[1] for p in parts)
            counts["missing"] += missing
            counts["over"] += over
    return dict(counts=dict(counts), primary=summary(groups), stress=summary(groups, True))


if __name__ == "__main__":
    with Path(sys.argv[1]).open(newline="", encoding="utf-8") as handle:
        print(json.dumps(report(csv.DictReader(handle)), indent=2))
