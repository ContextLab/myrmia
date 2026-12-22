"""Keep answer keys and independent audits outside the planner and capture process."""

import secrets
import sys

from benchmarks import queued_trial as trial
from .protocol import ROOT, comparisons, decision, gate, tally
from .run import BASE, read, questions, reconcile


def key(folder):
    result = {}
    for author, hashes in read(ROOT / "hashes.json").items():
        file = folder / (author + "-key.json")
        assert trial.digest(file.read_bytes()) == hashes["key"]
        result.update(read(file))
    return result


def check_inputs(cases, answers):
    assert set(answers) == {r["id"] for r in cases}
    deviations = []
    for a in "ab":
        group = [r for r in cases if r["id"].startswith(a)]
        names = [p for r in group for p in answers[r["id"]]]
        if sum(" " in p for p in names) < 2 or all(p.isascii() for p in names):
            deviations.append(a + " names")
        for attached in (True, False):
            sizes = sorted(len(answers[r["id"]]) for r in group if bool(r["files"]) == attached)
            if sizes != [0, 0, 0, 1, 1, 2]:
                deviations.append(a + " composition")
        for r in group:
            if len(r["files"]) > 2 or any(p not in r["goal"] for p in answers[r["id"]]):
                deviations.append(r["id"])
    return deviations


def review_rows(data):
    for row in data["freeze"]["rows"]:
        case = row["case"]
        if row["state"] != "draft":
            continue
        for arm in "AB":
            name = case["id"] + arm
            choice = decision(case, arm, data["replies"][name])
            if choice["plan"] is not None:
                yield name, case, choice


def packets(data, order):
    values = {name: (case, item) for name, case, item in review_rows(data)}
    assert len(order) == len(values) and set(order) == set(values)
    plans = {}
    requests = {}
    for i, name in enumerate(order, 1):
        code = f"p{i:02}"
        case, item = values[name]
        plans[code] = dict(goal=case["goal"], files=case["files"], plan=item["plan"])
        requests[code] = dict(paths=item["paths"], proposals=item["proposals"], error=item["error"])
    return plans, requests


def reviewed(votes, code):
    v = votes[code]
    assert set(v) == {"ok", "reason"} and type(v["ok"]) is bool and isinstance(v["reason"], str)
    assert v["ok"] or v["reason"].strip()
    return v["ok"]


def evaluate(data, answers, labels, order, opinions):
    rows = data["freeze"]["rows"]
    cases = [row["case"] for row in rows]
    deviations = check_inputs(cases, answers)
    assert len(labels) == 2 and all(set(v) == set(answers) for v in labels)
    disagreements = [k for k in answers if any(v[k] != answers[k] for v in labels)]
    results = comparisons(rows, data["replies"], answers)
    plans, _ = packets(data, order)
    assert set(opinions) == {"plans", "proposals"}
    vetoes = dict(A=[], B=[])
    for phase, votes in opinions.items():
        assert len(votes) == 2
        for i, v in enumerate(votes, 1):
            assert set(v) == set(plans)
            for code, name in zip(plans, order, strict=True):
                if not reviewed(v, code):
                    vetoes[name[-1]].append([phase, i, name])
    scores = {k: tally(results, k) for k in ("intake", "A", "B")}
    numerical = {k: gate(results, k) for k in "AB"}
    selected = next(
        (k for k in "BA" if numerical[k] and not (vetoes[k] or deviations or disagreements)), None
    )
    return dict(
        deviations=deviations,
        disagreements=disagreements,
        items=results,
        scores=scores,
        numerical=numerical,
        vetoes=vetoes,
        selected=selected,
    )


def sealed(folder):
    return {
        n: trial.digest((folder / (n + ".json")).read_bytes())
        for n in ("verified", "order", "plans", "proposals")
    }


def prepare():
    data = read(BASE / "verified.json")
    assert data == reconcile()
    order = [name for name, _, _ in review_rows(data)]
    secrets.SystemRandom().shuffle(order)
    plans, requests = packets(data, order)
    trial.save(BASE / "order.json", order)
    trial.save(BASE / "plans.json", plans)
    trial.save(BASE / "proposals.json", requests)
    trial.save(BASE / "sealed.json", sealed(BASE))


def summary(folder):
    data = read(folder / "verified.json")
    assert questions(folder / "questions") == [r["case"] for r in data["freeze"]["rows"]]
    order = read(folder / "order.json")
    assert sealed(folder) == read(folder / "sealed.json")
    assert packets(data, order) == (read(folder / "plans.json"), read(folder / "proposals.json"))
    votes = {
        phase: [read(folder / f"{phase}-{i}.json") for i in (1, 2)]
        for phase in ("labels", "plans", "proposals")
    }
    result = evaluate(data, key(folder), votes.pop("labels"), order, votes)
    return result


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        prepare()
    elif sys.argv[1:] == ["score"]:
        assert read(BASE / "verified.json") == reconcile()
        trial.save(BASE / "grade.json", summary(BASE))
    else:
        raise ValueError("Expected prepare or score")
