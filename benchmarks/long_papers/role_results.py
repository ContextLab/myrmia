"""Describe the sealed, stopped first-turn review trial. Never impute a missing reply."""

import json
from collections import Counter

from benchmarks import queued_trial as trial

from . import review_grade, role_score, role_trial
from .review_inputs import parse
from .role_inputs import PRIVATE, PUBLIC, digest, load, read_votes


def votes(records):
    root = PRIVATE / "judges"
    orders = load(root / "orders.json")
    results = {}
    expected = {}
    for level in ("visible", "full"):
        packets = role_trial.packets(records, level == "full")
        if not packets:
            continue
        for i in range(3):
            name = f"{level}-{i}"
            expected[name] = digest(load(root / f"{name}-key.json"))
            for key, rating in read_votes(root / name, packets).items():
                review_grade.assessment(rating)
                results.setdefault(key, []).append(rating)
    assert orders == expected and set(results) == set(records)
    return results


def objections(records):
    packets = {
        k: dict(role_trial.inputs.packet(item, True), reply=capture["record"]["content"])
        for k, (item, capture, stats) in records.items()
        if stats["verdict"] == "FAIL"
    }
    result = read_votes(PRIVATE / "objections/review", packets)
    for row in result.values():
        assert type(row["valid"]) is bool and isinstance(row["problems"], list)
        assert row["valid"] == (not row["problems"])
    return result


def report():
    frozen, terminal, records = role_trial.inspect()
    assert load(PUBLIC / "proof.json") == load(role_trial.PROOF)
    ratings = votes(records)
    checks = objections(records)
    adjudication = load(PRIVATE / "adjudication-reviewed.json")
    assert set(adjudication) == set(records)
    results = {}
    for name, (item, capture, stats) in records.items():
        key, arm = name.rsplit("-", 1)
        target = frozen["items"][key]["targets"][arm]
        audit = adjudication[name]
        if name in checks:
            assert audit["full_verified"] == checks[name]["valid"]
            assert audit["spurious"] != checks[name]["valid"]
        raw = parse(item["task"], item["body"], capture["record"]["content"])
        results[name] = role_score.decision(stats, raw, target, ratings[name], audit)
    stop = review_grade.stopped_usage(role_trial.SERIES, terminal)
    if stop:
        path = role_trial.SERIES / stop["case"]
        for phase in ("before", "after"):
            p = path / (phase + ".json")
            if p.exists():
                state = load(p)
                stop[phase] = {k: state[k] for k in ("connected", "unresolved")}
    full = "case" not in terminal
    summary = {
        k: sum(row[k] for row in results.values())
        for k in (
            "input",
            "generated",
            "seconds",
            "usd",
            "parsed",
            "justified_final",
            "substitution",
            "approval_concern",
        )
    }
    summary["verdicts"] = dict(Counter(r["verdict"] for r in results.values()))
    summary["commands"] = dict(Counter(r["command"] for r in results.values()))
    for field in ("cached", "reasoning"):
        known = [r[field] for r in results.values() if r[field] is not None]
        summary[field] = {"reported": len(known), "total": sum(known) if known else None}
    return {
        "revision": frozen["revision"],
        "planned": len(frozen["order"]),
        "complete": full,
        "assessments": digest(
            [trial.files(PRIVATE / "judges"), trial.files(PRIVATE / "objections"), adjudication]
        ),
        "closed": len(results),
        "interrupted": stop,
        "error": terminal.get("error"),
        "order": list(results),
        "unstarted": frozen["order"][len(results) + int(stop is not None) :],
        "rows": results,
        "closed_totals": summary,
        **role_score.compare(results, complete=full),
    }


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    print(json.dumps(report(), indent=2, sort_keys=True))
