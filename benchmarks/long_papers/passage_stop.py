"""Reconcile the first excluded direct receipt. No model calls or answer scoring."""

import json
import os

from benchmarks.field_return import report
from benchmarks import queued_trial as trial, short_observe
from benchmarks.single_return import gate

from . import followup, format_reader, study
from .reader import checked

PLAN = study.PASSAGE_TRIAL
ROOT = PLAN.series.parent
PUBLIC = PLAN.plan.parent.parent / "passage-trial"
PAGE = ROOT / "walkthrough.html"


def sources():
    files = [
        ROOT / "grades/results.json",
        *PLAN.series.glob("*.json"),
        *PLAN.series.glob("[0-5]-[ALD]/*.json"),
    ]
    return {str(p.relative_to(ROOT)): trial.digest(p.read_bytes()) for p in sorted(files)}


def audit():
    proof = json.loads((PUBLIC / "proof.json").read_bytes())
    assert proof == sources()

    def read(name):
        key = "series/" + name + ".json"
        return checked(ROOT / key, proof[key])

    assignments = followup.observations(ROOT, plan=PLAN, public=PUBLIC)
    assert read("stop") == dict(
        case="0-D", error="ValueError", claimed=True, captures={}, closures={}
    )
    assert set(p.name for p in PLAN.series.iterdir() if p.is_dir()) == {"0-D", "packages"}
    assert not (PLAN.series / "0-D/closed.json").exists()
    assert "series/0-D/worker-start.json" in proof and not read("initial")["active"]
    scores = checked(ROOT / "grades/results.json", proof["grades/results.json"])
    tasks = study.tasks(PLAN)
    assert [item for item, _ in tasks] == read("freeze")["assigned"]
    assert scores["summary"] == {
        a: dict(
            assigned_count=6,
            closed=0,
            quarantined=int(a == "D"),
            stopped_before_dispatch=0,
            unattempted=5 if a == "D" else 6,
        )
        for a in "LAD"
    }
    for index, row in enumerate(scores["rows"]):
        for arm in "LAD":
            assert row[arm] == {
                "status": "quarantined" if index == 0 and arm == "D" else "unattempted"
            }
    for name in ("initial", "loaded", "0-D/before"):
        snapshot = read(name)
        gate.validate(snapshot, before=True)
        assert ".0" in snapshot["idle_lanes"]
        if name != "initial":
            trial.loaded(snapshot)
    after = read("0-D/after")
    assert sorted(m["name"] for m in after["active"]) == sorted([trial.MODEL, "llama3.2:3b"])
    try:
        gate.validate(after, before=True)
    except ValueError:
        [qwen] = [m for m in after["active"] if m["name"] == trial.MODEL]
        assert qwen["digest"] == trial.DIGEST and qwen["context_length"] == 262144
    else:
        raise AssertionError("Expected the second loaded model to stop the study")
    assert after["idle_lanes"] == read("0-D/before")["idle_lanes"]
    packet = tasks[0][1]
    assert read("0-D/input") == dict(prompt=packet.prompt, text=packet.text)
    receipt = read("0-D/capture")
    assert (
        receipt["reported_model"] == trial.MODEL and receipt["calls"] == 1 and receipt["usd"] == 0
    )
    assert receipt["record"]["payload"] == short_observe.direct_payload(study.short.request(packet))
    usage = receipt["record"]["usage"]
    assert usage["prompt_tokens"] == receipt["input"]
    assert usage["completion_tokens"] == receipt["generated"]
    assert usage["total_tokens"] == receipt["input"] + receipt["generated"]
    assert usage["prompt_tokens_details"]["cached_tokens"] == receipt["cached"]
    assignments["0-D"]["stop"] = dict(
        phase="post-call service isolation", started=1, error="A second model was loaded"
    )
    summary = dict(
        closed=0,
        excluded=1,
        unstarted=17,
        active_before=1,
        active_after=2,
        receipt={
            k: receipt[k]
            for k in ("calls", "input", "generated", "cached", "reasoning", "seconds", "usd")
        },
    )
    return assignments, summary


def render(assignments):
    page = format_reader.render(assignments)
    head, sep, tail = page.rpartition("const arms = ")
    assert sep
    _, body = tail.split("\n", 1)
    body = body.replace(" calls started. ", " call started. ")
    return (
        head
        + sep
        + json.dumps({"A": "Default Myrmia", "L": "Paragraph labels enabled", "D": "Direct Qwen"})
        + ";\n"
        + body
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable verification")
    os.umask(0o077)
    assignments, summary = audit()
    html = render(assignments)
    assert report.record(html) == assignments
    PAGE.write_text(html)
    print(json.dumps(summary, indent=2, sort_keys=True))
