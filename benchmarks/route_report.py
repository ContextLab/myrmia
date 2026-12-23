"""Offline replay and result reconciliation for the paired routing experiment."""

import json
from pathlib import Path
from benchmarks import assignment_report as shared, route_grades as grading, route_trial as study
from benchmarks.assignment import gate
from benchmarks.fixed_report import exposure
from benchmarks.route_trial import BASE, ROOT, OUT, read, trial, rows
from benchmarks.work_order.protocol import decode

HEAD = "023837f1cf6ddd60c88a29d20dd88bf06fc9e4e0"
STAMP = "1716f7899deba0c12184458d442403595011498cfe08d600921fe6a4dd80ff1c"
PAGE = ROOT / "walkthrough.html"


def record():
    return decode(PAGE.read_text().split(shared.START, 1)[1].split("</script>", 1)[0])


def check_resources(info, before):
    gate.validate(info, before=before)
    trial.loaded(info)
    return dict(
        disk=info["disk"],
        memory=info["memory"],
        version=info["version"],
        active=info["active"][0]["digest"],
        context=info["active"][0]["context_length"],
        connected=info["connected"],
        unresolved=info["unresolved"],
    )


def excerpts(case, trace):
    files = {f["id"]: case["files"][f["path"]].encode() for f in trace["files"]}
    return (
        [exposure(s["payload"]["messages"], files, {}) for s in rows(trace, "send")]
        if files
        else []
    )


def assemble():
    return assemble_pairs(study.questions(ROOT), BASE, OUT, grading.compare)


def assemble_pairs(cases, base, out, compare, extra=(), score=None, *, prepare=grading.packet):
    freeze = read(out / "freeze.json")
    complete = read(out / "complete.json")
    assert list(complete) == freeze["order"] == list(study.schedule(cases))
    initial = read(out / "initial.json")
    gate.validate(initial, before=True)
    if not initial["active"]:
        from benchmarks.name_trial import validate_load

        validate_load(read(out / "load.json"))
        gate.validate(read(out / "preload-resources.json"), before=True)
    records, resources = {}, {}
    for key in freeze["order"]:
        folder = out / key
        path = folder / "verified.json"
        assert trial.digest(path.read_bytes()) == complete[key]
        row = read(path)
        assert row["first"] == read(folder / "first.json")
        resources[key] = {
            phase: check_resources(read(folder / (phase + ".json")), phase == "before")
            for phase in ("before", "after")
        }
        for phase in ("initial", "reopened"):
            assert row["trace"] == read(folder / f"{phase}-trace.json")
            assert row["usage"] == read(folder / f"{phase}-usage.json")
            assert row["digests"] == read(folder / f"{phase}-files.json")
            assert {k: row[k] for k in ("original_digests", "candidate_digests", *extra)} == read(
                folder / f"{phase}-evidence.json"
            )
            for ref in ((row["trace"]["result_manifest"] or {}).get("publication") or {}).get(
                "files", []
            ):
                assert (folder / phase / ref).read_bytes() == row["files"][
                    ref.split("/", 2)[2]
                ].encode()
        records[key] = row
    readers = [
        [read(base / f"{name}-{i}.json") for name in ("mapping", "packet", "votes")] for i in [1, 2]
    ]
    scores = grading.bind_votes(cases, records, readers, prepare=prepare)
    if score:
        scores = {
            k: score(c, records[k], scores[k]["votes"]) for k, c in study.schedule(cases).items()
        }
    return dict(
        freeze=freeze,
        cases=cases,
        records=records,
        scores=scores,
        resources=resources,
        comparison=compare(cases, scores),
        excerpts={k: excerpts(c, records[k]["trace"]) for k, c in study.schedule(cases).items()},
    )


def verify(data):
    return verify_pairs(data, STAMP, HEAD, ROOT, study, grading)


def verify_pairs(data, stamp, head, root, protocol, scorer):
    assert shared.digest(data) == stamp
    freeze = data["freeze"]
    assert freeze["head"] == head and freeze["digest"] == trial.DIGEST
    assert all(trial.digest(Path(k).read_bytes()) == v for k, v in freeze["inputs"].items())
    assert data["cases"] == protocol.questions(root)
    order = study.schedule(data["cases"])
    assert list(data["records"]) == freeze["order"] == list(order)
    count = 0
    for key, case in order.items():
        row = data["records"][key]
        count += protocol.verify_case(case, row, key[-1])
        assert data["excerpts"][key] == excerpts(case, row["trace"])
        for phase in ("before", "after"):
            info = data["resources"][key][phase]
            assert not info["connected"] and not info["unresolved"]
            assert info["active"] == trial.DIGEST and info["context"] == freeze["window"]
            assert info["version"]["version"] == freeze["service"]
            if phase == "before":
                assert info["memory"] >= 15 and info["disk"] >= 20 * 2**30
        result = data["scores"][key]
        assert result == scorer.score(case, row, result["votes"])
    assert data["comparison"] == scorer.compare(data["cases"], data["scores"])
    return count


def render(data):
    return shared.render(data)


def total(records, field):
    if field == "priced_subtotal_usd":
        values = [r["usage"][field] for r in records]
    else:
        key = "service_s" if field == "recorded_service_s" else field
        values = [call.get(key) for r in records for call in r["usage"]["calls"]]
    return None if None in values else round(sum(values), 2)


def summarize(data, groups=("e", "w", "s", "")):
    for group in groups:
        for arm in "AB":
            keys = [k for k in data["records"] if k.startswith(group) and k.endswith(arm)]
            scores = [data["scores"][k] for k in keys]
            records = [data["records"][k] for k in keys]
            print(
                group or "all",
                arm,
                len(keys),
                {
                    f: sum(s[f] for s in scores)
                    for f in ("content", "paths", "reviewed", "passed", "recovered")
                },
                sum(len(r["usage"]["calls"]) for r in records),
                "calls",
                round(sum(r["first"]["seconds"] for r in records), 2),
                "seconds",
                {
                    f: total(records, f)
                    for f in (
                        "input_tokens",
                        "cached_input",
                        "generated_tokens",
                        "reasoning_tokens",
                        "recorded_service_s",
                        "priced_subtotal_usd",
                    )
                },
            )
    print(json.dumps(data["comparison"], indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    data = record()
    print(verify(data), "calls")
    assert PAGE.read_text() == render(data)
    summarize(data)
