"""Score all recorded slots. Keep review packets separate until both phases finish."""

import secrets
import sys
from benchmarks.work_order.audit import reviewed
from . import codec, probes, run


def scores(record):
    f = record["freeze"]
    expected = {name: op for name, _, op in probes.PROBES}
    cases = {c["id"]: c for c in run.questions()}
    assert f["order"] == list(record["replies"]) == list(f["calls"])
    results = {}
    for name, r in record["replies"].items():
        key, arm = name[:-1], name[-1]
        spec = f["calls"][key + "S"]["response_format"]["json_schema"]["schema"]
        task = cases.get(key)
        if key == "format" and arm == "P":
            match = r["finish"] == "stop" and r["reply"].strip() == "ORCHARD"
            results[name] = dict(
                shape=None, accepted=None, action=None, plan=None, error=None, match=match
            )
            continue
        item = codec.evaluate(r, spec, task or dict(goal="", files=probes.FIXTURE))
        if key == "format":
            item.update(accepted=None, error=None if item["shape"] else item["error"])
            match = item["shape"]
        elif task:
            match = (
                item["accepted"]
                and item["plan"] is not None
                and [p["path"] for p in item["action"]["new_files"]] == task["expected"]
            )
        else:
            match = item["accepted"] and item["action"] == expected[key]
        results[name] = dict(**item, match=match)
    return results


def candidates(results):
    ids = {c["id"] for c in run.questions()}
    return [k for k, r in results.items() if k[:-1] in ids and r["plan"] is not None]


def packets(results, order):
    assert sorted(order) == sorted(candidates(results))
    tasks = {c["id"]: c for c in run.questions()}
    plans, proposals = {}, {}
    for i, name in enumerate(order, 1):
        case = tasks[name[:-1]]
        item = results[name]
        label = f"p{i:02}"
        plans[label] = dict(goal=case["goal"], files=case["files"], plan=item["plan"])
        proposals[label] = item["raw_proposals"]
    return dict(plans=plans, proposals=proposals)


def grade(record, order, votes):
    results = scores(record)
    packets_by_phase = packets(results, order)
    assert votes.keys() == packets_by_phase.keys()
    for phase, readers in votes.items():
        assert len(readers) == 2
        for reader in readers:
            assert reader.keys() == packets_by_phase[phase].keys()
            for i, name in enumerate(order, 1):
                results[name].setdefault(phase, []).append(reviewed(reader, f"p{i:02}"))
    passed = {
        arm: all(
            item["match"] and all(item.get("plans", [])) and all(item.get("proposals", []))
            for name, item in results.items()
            if name.endswith(arm) and name[:-1] != "format"
        )
        for arm in "PS"
    }
    control = all(results["format" + arm]["match"] for arm in "PS")
    return dict(results=results, control=control, passed=passed, eligible=control and passed["S"])


def sealed():
    return {
        name: run.trial.digest((run.BASE / (name + ".json")).read_bytes())
        for name in ("verified", "order", "plans", "proposals")
    }


def export():
    record = run.read(run.BASE / "verified.json")
    assert record == run.reconcile()
    results = scores(record)
    order = candidates(results)
    secrets.SystemRandom().shuffle(order)
    for k, v in dict(order=order, **packets(results, order)).items():
        run.trial.save(run.BASE / (k + ".json"), v)

    run.trial.save(run.BASE / "sealed.json", sealed())


def assemble():
    assert sealed() == run.read(run.BASE / "sealed.json")
    record = run.read(run.BASE / "verified.json")
    order = run.read(run.BASE / "order.json")
    votes = {}
    for phase, data in packets(scores(record), order).items():
        assert data == run.read(run.BASE / (phase + ".json"))
        votes[phase] = [run.read(run.BASE / f"{phase}-{i}.json") for i in (1, 2)]
    return dict(record=record, order=order, votes=votes, grade=grade(record, order, votes))


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in (["prepare"], ["score"]):
        raise RuntimeError("Use prepare or score with assertions enabled")
    if sys.argv[1] == "prepare":
        export()
    else:
        data = assemble()
        assert data["record"] == run.reconcile()
        run.trial.save(run.BASE / "scored.json", data)
        print({k: v for k, v in data["grade"].items() if k != "results"})
