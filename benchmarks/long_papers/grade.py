"""Offline evaluation and blind reading packets. Never expose labels during generation."""

import json
import os
import random
import sys
from itertools import combinations
from statistics import mean

from benchmarks import intent, short_grade, short_observe
from benchmarks import queued_trial as trial
from benchmarks import short_papers as short

from . import observe, process, study


def metrics(rows, *, automatic=True, arms="ABD"):
    def means(group):
        return (
            {
                key: mean(short.metrics(row)[key] for row in group)
                for key in ("answer", "text_evidence", "full_evidence")
            }
            if group
            else None
        )

    summary = {}
    for arm in arms:
        group = [r[arm] for r in rows]
        attempted = [r for r in group if r.get("calls")]
        summary[arm] = {
            "assigned": means(group),
            "attempted": means(attempted),
            "closed": sum("calls" in row for row in group),
            "attempted_with_receipts": len(attempted),
            "quarantined": sum(row["status"] == "quarantined" for row in group),
            "coverage": {
                key: sum(row.get(key) is not None for row in attempted)
                for key in ("cached", "reasoning")
            },
            "gradeable": sum(not r["full"]["missing"] for r in group),
            "returns": sum(r.get("returned", False) for r in group),
            "closed_totals": {
                k: sum(r.get(k, 0) for r in group)
                for k in ("calls", "input", "generated", "usd", "seconds")
            },
        }
        if arm != "D":
            summary[arm]["clean"] = sum(r.get("process", {}).get("clean", False) for r in group)
    for a, b in combinations(arms, 2):
        pairs = [(short.metrics(r[a]), short.metrics(r[b])) for r in rows]
        delta = {k: short.paired([x[k] - y[k] for x, y in pairs]) for k in pairs[0][0]}
        if automatic and b != "D":
            delta["clean"] = short.paired(
                [
                    r[a].get("process", {}).get("clean", False)
                    - r[b].get("process", {}).get("clean", False)
                    for r in rows
                ]
            )
        summary[a + "-" + b] = delta
    return summary


def validate(case, digest, arm, packet):
    raw = (case / "capture.json").read_bytes()
    assert digest == trial.digest(raw) == json.loads((case / "closed.json").read_bytes())["digest"]
    assert json.loads((case / "input.json").read_bytes()) == {
        "prompt": packet.prompt,
        "text": packet.text,
    }
    data = json.loads(raw)
    if arm == "D":
        assert data["record"]["payload"] == short_observe.direct_payload(short.request(packet))
    else:
        trace = data["trace"]
        worker = trace["request"]["options"]["worker"]
        assert (
            observe.check(
                trace, data["usage"], worker, packet, protect=arm == "P", labels=arm == "L"
            )
            == data["calls"]
        )
    return data


def selected(paper, question):
    [qa] = [q for q in paper["qas"] if q["question_id"] == question]
    return dict(paper, qas=[qa])


def coverage(rows, arms="ABD"):
    """No predictions, paired differences or intervals for unobserved items."""
    return {
        arm: {
            "assigned_count": len(rows),
            "closed": sum("calls" in row[arm] for row in rows),
            "quarantined": sum(row[arm]["status"] == "quarantined" for row in rows),
            "stopped_before_dispatch": sum(
                row[arm]["status"] == "stopped before dispatch" for row in rows
            ),
            "unattempted": sum(row[arm]["status"] == "unattempted" for row in rows),
        }
        for arm in arms
    }


def score(root, plan=study.ORIGINAL):
    frozen = json.loads((root / "freeze.json").read_bytes())
    intent.clean(frozen["revision"])
    assert frozen == dict(study.manifest(plan), packages=study.packages(root / "packages", plan))
    tasks = study.tasks(plan)
    allocation = plan.allocation
    arms = "LAD" if plan == study.PASSAGE_TRIAL else ("APD" if allocation else "ABD")
    followup = plan == study.FOLLOWUP or allocation
    assert frozen["assigned"] == [item for item, packet in tasks]
    complete = (root / "finished.json").exists()
    assert complete != (root / "stop.json").exists()
    terminal = json.loads((root / ("finished.json" if complete else "stop.json")).read_bytes())
    order = [f"{i}-{arm}" for i, (item, _) in enumerate(tasks) for arm in item["order"]]
    end = len(order) if complete else order.index(terminal["case"])
    assert list(terminal["captures"]) == order[:end]
    if allocation:
        from .live import validate_closures

        validate_closures(root, terminal)
    train = json.loads(short.verified(study.DATA / study.qasper.TRAIN))
    native = short_grade.evaluator(study.DATA)
    rows, envelopes = [], []
    for i, (item, packet) in enumerate(tasks):
        pair = {"item": item}
        rows.append(pair)
        for arm in item["order"]:
            key = f"{i}-{arm}"
            answer = None
            result = {}
            if key in terminal["captures"]:
                data = validate(root / key, terminal["captures"][key], arm, packet)
                if followup and arm == "D":
                    assert data["reported_model"] == trial.MODEL
                result = {
                    k: data[k]
                    for k in (
                        "calls",
                        "input",
                        "generated",
                        "seconds",
                        "usd",
                        "cached",
                        "reasoning",
                    )
                }
                result["returned"] = (
                    data["record"]["content"] if arm == "D" else data["returned"]
                ) is not None
                if arm != "D":
                    result["process"] = process.measure(data, packet.text)
                    if plan in (study.FORMAT_TRIAL, study.PASSAGE_TRIAL):
                        from .format_trial import verify

                        result["format"] = verify(data, packet.prompt)
                if plan == study.PASSAGE_TRIAL:
                    from . import passage_trial

                    result["labels"] = passage_trial.audit(data, packet, arm)
                answer = data["answer"]
                result["eligible"] = answer is not None
                result["status"] = "observed" if data["calls"] else "before dispatch"
                result["digest"] = terminal["captures"][key]
            else:
                assert not complete
                result["status"] = "quarantined" if key == terminal["case"] else "unattempted"
                if followup:
                    if key == terminal["case"] and terminal.get("claimed") is False:
                        result["status"] = "stopped before dispatch"
                    pair[arm] = result
                    continue
            paper = train[item["paper"]]
            if followup:
                paper = selected(paper, item["question"])
            result.update(short.scores(native, packet, item, paper, answer))
            pair[arm] = result
            if not result["full"]["missing"]:
                envelopes.append(
                    (key, {"prompt": packet.prompt, "paper": packet.text, "answer": answer})
                )
    return {
        "complete": complete,
        "revision": frozen["revision"],
        "rows": rows,
        "summary": coverage(rows, arms)
        if followup and not complete
        else metrics(rows, automatic=not followup, arms=arms),
    }, envelopes


def blind(folder, envelopes):
    for i in range(2):
        batch = envelopes.copy()
        random.SystemRandom().shuffle(batch)
        reviewer = folder.parent / f"reader-{i}"
        reviewer.mkdir(mode=0o700)
        trial.save(reviewer / "blind.json", [x[1] for x in batch])
        trial.save(folder / f"key-{i}.json", [x[0] for x in batch])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable verification")
    os.umask(0o077)
    plan = study.protocol(sys.argv[1:])
    results, envelopes = score(plan.series, plan)
    dest = plan.series.parent / "grades"
    dest.mkdir(mode=0o700)
    blind(dest, envelopes)
    trial.save(dest / "results.json", results)
    print(json.dumps(results["summary"], indent=2))
