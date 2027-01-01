"""Score anonymous selections against previously locked ordinary answers."""

from collections import Counter
import csv
from fractions import Fraction
import json
from pathlib import Path
import sys

from choose_answer import orders, select
from keep_scores import CASES, require, table, values


FIELDS = ("call", "case", "order", "status", "pick", "sizes", "inputs", "outputs")


def schedule():
    for i in range(6):
        for t in CASES:
            keys = "BOA" if t == "c5" else "BOAC"
            seq = orders(len(keys))
            if i < len(seq):
                yield t, "".join(keys[k] for k in seq[i])


def results(rows):
    votes = {t: [] for t in CASES}
    sizes = {}
    positions = {str(n): Counter() for n in (3, 4)}
    counts = Counter()
    for n, (r, (t, order)) in enumerate(zip(rows, schedule(), strict=True), 1):
        require(
            set(r) == set(FIELDS) and r["case"] == t and r["order"] == order and int(r["call"]) == n
        )
        require(23 <= int(r["inputs"]) <= 3456 + 23 and 0 <= int(r["outputs"]) <= 384)
        size = tuple(map(int, r["sizes"].split()))
        require(len(size) == len(order) and min(size) > 0 and sizes.setdefault(t, size) == size)
        pick = r["pick"]
        status = r["status"]
        require(status in ("voted", "cutoff", "abstained", "invalid"))
        require((status == "voted" and pick in set(order)) or (status != "voted" and pick == ""))
        if status in ("voted", "abstained"):
            require(int(r["outputs"]) > 0)
        votes[t].append(pick or None)
        if pick:
            positions[str(len(order))][order.index(pick) + 1] += 1
        else:
            positions[str(len(order))][status] += 1
        counts[status] += 1
    trials = {}
    for t, seq in votes.items():
        group = "BOA" if t == "c5" else "BOAC"
        chosen, rule = select(group, seq)
        length = dict(zip(group, sizes[t], strict=True))
        trials[t] = dict(
            kept=chosen,
            rule=rule,
            votes=dict(Counter(v or "-" for v in seq)),
            shortest=min(group, key=length.get),
            longest=max(group, key=length.get),
        )
    return trials, positions, counts


def evaluate(trials, marks):
    methods = {
        k: [] for k in ("B", "O", "A", "C", "mean", "uniform", "shortest", "longest", "kept")
    }
    chance = {}
    changed = {}
    winners = Counter()
    for t, record in trials.items():
        available = "BOA" if t == "c5" else "BOAC"
        g = marks[t]
        pts = {m: values(g[m]) for m in "BOAC"}
        for key in ("shortest", "longest", "kept"):
            pts[key] = pts[record[key]]
        for key, group in (("mean", "BOAC"), ("uniform", available)):
            pts[key] = tuple(Fraction(sum(pts[m][i] for m in group), len(group)) for i in range(3))
        for key in methods:
            methods[key].append(pts[key])
        selected = g[record["kept"]]
        before = g["B"]
        if selected != before:
            keys = [f"part{i + 1}" for i in range(len(before) - 2)] + ["complete", "substance"]
            changed[t] = dict(
                gain=[k for k, a, b in zip(keys, before, selected, strict=True) if b > a],
                loss=[k for k, a, b in zip(keys, before, selected, strict=True) if b < a],
            )
        fractions = [pts[m][0] for m in available]
        if min(fractions) != max(fractions):
            chance[t] = dict(
                best=pts["kept"][0] == max(fractions),
                uniform=str(Fraction(fractions.count(max(fractions)), len(available))),
            )
        winners[record["rule"]] += 1
    scores = {
        k: [Fraction(sum(v), len(v)) for v in zip(*group, strict=True)]
        for k, group in methods.items()
    }
    keep = scores["kept"]
    possible = all(
        keep[0] - scores[key][0] >= Fraction(1, 20)
        and keep[1] >= scores[key][1]
        and keep[2] >= scores[key][2]
        for key in ("B", "mean")
    ) and keep[0] > max(scores[key][0] for key in ("longest", "shortest"))
    return dict(
        requests=len(trials),
        scores={k: list(map(float, v)) for k, v in scores.items()},
        winners=dict(winners),
        variable=chance,
        selected_best=sum(v["best"] for v in chance.values()),
        expected_best=float(sum(Fraction(v["uniform"]) for v in chance.values())),
        changed=changed,
        numerically_eligible=possible,
    )


def report(rows):
    with Path(__file__).with_name("keep-votes.csv").open() as f:
        marks, invalid, missing = table(csv.DictReader(f))
    require(not invalid and missing == ["c5-C"])
    trials, positions, counts = results(rows)
    primary = evaluate(trials, marks)
    reduced = evaluate({t: v for t, v in trials.items() if t != "c5"}, marks)
    return dict(
        all=primary,
        without_c5=reduced,
        trials=trials,
        positions=positions,
        counts=counts,
        numerically_eligible=primary["numerically_eligible"] and reduced["numerically_eligible"],
    )


if __name__ == "__main__":
    with Path(sys.argv[1]).open() as f:
        print(json.dumps(report(csv.DictReader(f)), indent=2))
