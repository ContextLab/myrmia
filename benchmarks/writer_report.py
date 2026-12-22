"""Recompute the paired writer comparison from the public, offline walkthrough."""

from collections import Counter
from hashlib import sha256
import json

from myrmia import decisions
from . import writer_trial as trial

CANDIDATE = "85a36b6ebd57099df5a3d547c9fe96b713d41116"


def audit_capture(row, case, arm, model):
    trace = row["trace"]
    calls = row["adapter"]
    usage = row["usage"]
    assert trace["request"]["goal"] == case["prompt"]
    assert row["arm"] == arm and row["rubric"] == case["rubric"]
    assert len(trace["tasks"]) == 1
    assert len(row["notes"]) == len(calls) + 3
    initial = row["initial"]
    assert initial["status"] == trace["run"]["status"] and initial["id"] == trace["run_id"]
    assert initial["start"] <= trace["created"] <= initial["end"]
    assert row["recovery"]["first"] == row["recovery"]["reopened"]
    # Recover the exact snapshot serialization from the displayed fields.
    source = {f["path"]: f["body"] for f in row["inputs"]}
    assert source == case["files"]
    outputs = {f["path"]: f["body"] for f in row["files"]}
    versions = row["versions"]
    hashes = {p: sha256(v.encode()).hexdigest() for p, v in versions.items()}
    assert hashes == row["recovery"]["hashes"]
    for f in row["inputs"] + row["files"]:
        assert f["sha256"] == sha256(f["body"].encode()).hexdigest()
    snap = dict(
        trace=trace,
        usage=usage,
        originals=source,
        outputs=outputs,
        versions=versions,
        hashes=hashes,
    )
    assert (
        sha256(json.dumps(snap, ensure_ascii=False, indent=2).encode()).hexdigest()
        == row["recovery"]["first"]
    )

    def records(k):
        return [e["data"] for e in trace["events"] if e["kind"] == k]

    assert records("limits") == [dict(calls=16, deadline=trace["created"] + 600)]
    assert trace["balance"]["uncommitted"] == 16 - len(calls)
    assert not trace["balance"]["held"] and not trace["balance"]["discrepancies"]
    assert not records("response")
    assert not usage["unpriced_calls"] and usage["estimated_usd"] == 0
    assert len(records("assignment")) == 1 and not records("assignment")[0]["fields"]["subtasks"]
    for wire, s, r, u in zip(
        calls, records("send"), records("receive"), usage["calls"], strict=True
    ):
        assert s["call"] == r["call"] == u["call"]
        assert wire["payload"] == s["payload"] and not wire["flags"]
        assert wire["model"] == model == wire["payload"]["model"]
        assert all(wire[k] == r[k] for k in ("model", "content", "tools", "finish", "usage"))
        text = "\n".join(m["content"] for m in s["payload"]["messages"])
        assert case["prompt"] in text
        assert all(json.dumps(body, ensure_ascii=False) in text for body in source.values())
        assert u["input_tokens"] == wire["usage"]["prompt_tokens"]
        assert u["generated_tokens"] == wire["usage"]["completion_tokens"]
    return outputs


def audit(row, case, arm, model):
    outputs = audit_capture(row, case, arm, model)
    calls = row["adapter"]
    trace = row["trace"]
    versions = row["versions"]
    assert trace["result_manifest"]["items"][0]["target"] == case["destination"]

    def records(k):
        return [e["data"] for e in trace["events"] if e["kind"] == k]

    writer = calls[1]["payload"]["messages"][0]["content"]
    assert (decisions.WRITER_HINT in writer) == (arm == "candidate")
    assert writer.startswith(decisions.HINT) == (arm == "reference")
    assert len(row["grades"]) == 2 and all(type(g["pass"]) is bool for g in row["grades"])
    ok = all(g["pass"] for g in row["grades"])
    if case["kind"] == "ready":
        assert not trace["pending"]
        assert set(versions.values()) == {calls[1]["content"]}
        assert bool(outputs) == bool(trace["result_manifest"]["publication"])
        if outputs:
            (path,) = outputs
            assert path.split("/", 2)[2] == case["destination"]
            assert versions[path] == outputs[path]
        assert not ok or outputs
    else:
        assert not versions and not outputs
        (q,) = trace["pending"]
        assert q["scope"] == case["prompt"] and q["call"] == records("send")[1]["call"]
        assert not ok or q["decision_kind"] == case["kind"]
    return ok


def main():
    if not __debug__:
        raise SystemExit("Use Python without -O.")
    html = (trial.MANIFEST.parent / "walkthrough.html").read_text(encoding="utf8")
    data = json.loads(html.split('id="observation">')[1].split("</script>")[0])
    assert trial.digest(trial.MANIFEST) == data["freeze"]["cases"] == trial.CASES
    assert data["freeze"]["builds"]["reference"]["commit"] == trial.BASE
    assert data["freeze"]["builds"]["candidate"]["commit"] == CANDIDATE
    assert (
        data["freeze"]["observer"]
        == "ed293aeea67b09d1147e9614dc4574b85f8d5aeed2537d1178aa64840fc26a16"
    )
    totals = {arm: Counter() for arm in ("reference", "candidate")}
    assert len(data["rows"]) == 16
    for order, (case, arm) in enumerate(trial.schedule(trial.read(trial.MANIFEST)), 1):
        r = data["rows"][case["id"] + "-" + arm]
        assert order == r["order"]
        ok = audit(r, case, arm, data["model"])
        stats = totals[arm]
        stats["delivery" if case["kind"] == "ready" else "pause"] += int(ok)
        stats["publications"] += int(bool(r["files"]))
        stats["wrong"] += int(bool(r["files"]) and not ok)
        stats["calls"] += len(r["adapter"])
        stats["elapsed_s"] += r["initial"]["end"] - r["initial"]["start"]
        stats["cached_input"] += sum(u["cached_input"] or 0 for u in r["usage"]["calls"])
        stats["observer_s"] += sum(w["overhead"] for w in r["adapter"])
        for key in ("input_tokens", "generated_tokens", "recorded_service_s"):
            stats[key] += r["usage"][key]
        print(order, case["id"], arm, [g["pass"] for g in r["grades"]])
    for arm, stats in totals.items():
        print(arm, dict(stats))
        assert (stats["delivery"], stats["pause"], stats["wrong"]) == (1, 3, 1)


if __name__ == "__main__":
    main()
