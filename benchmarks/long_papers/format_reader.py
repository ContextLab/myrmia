"""Rebuild the private paper walkthrough and prepare independent reading packets."""

import json
import os
import random
import sys

from benchmarks import queued_trial as trial
from benchmarks.field_return import report

from . import followup, live_reader, study
from .reader import checked

PLAN = study.FORMAT_TRIAL
ROOT = PLAN.series.parent
PUBLIC = PLAN.plan.parent
PAGE = ROOT / "walkthrough.html"
RUBRIC = PUBLIC.parent / "paper-review/grading.md"


def load(path):
    return json.loads(path.read_bytes())


def sources():
    files = [ROOT / "grades/results.json"]
    series = PLAN.series
    files.extend(series.glob("*.json"))
    files.extend(series.glob("[0-5]-[APD]/*.json"))
    return {str(p.relative_to(ROOT)): trial.digest(p.read_bytes()) for p in sorted(files)}


def records():
    proof = load(PUBLIC / "proof.json")
    assert proof == sources()
    records = followup.observations(ROOT, plan=PLAN, public=PUBLIC)
    for key, case in records.items():
        if case.get("status") == "quarantined":
            name = f"series/{key}/failure.json"
            if name in proof:
                fault = checked(ROOT / name, proof[name])
                case["stop"] = {k: fault[k] for k in ("phase", "error", "started")}
    return records


def questions(cases):
    answers = {}
    verdicts = {}
    for key, case in cases.items():
        if "data" not in case:
            continue
        d = case["data"]
        if not case["score"]["full"]["missing"]:
            answers[key] = {
                "prompt": case["source"]["prompt"],
                "paper": case["source"]["inputs"]["paper.txt"],
                "answer": d["answer"],
            }
        if case["arm"] == "D":
            continue
        for i, step in enumerate(d["steps"], 1):
            group = d["trace"]["events"][slice(*step["span"])]
            [send] = report.rows(group, "send")
            if send["role"]["kind"] == "verify":
                [reply] = report.rows(group, "receive")
                verdicts[f"{key}/{i}"] = {
                    "messages": send["payload"]["messages"],
                    "tools": send["payload"].get("tools", []),
                    "reply": reply["content"],
                }
    return answers, verdicts


def guides():
    return {
        p.name: trial.digest(p.read_bytes()) for p in [PLAN.plan, PUBLIC / "assessment.md", RUBRIC]
    }


def prepare():
    """Seal grading inputs once. Keep all assignment keys and raw packets private."""
    proof = sources()
    grades = ROOT / "grades"
    trial.save(PUBLIC / "proof.json", proof)
    trial.save(
        PUBLIC / "results.json", checked(grades / "results.json", proof["grades/results.json"])
    )
    trial.save(grades / "guides.json", guides())
    cases = records()
    answers, verdicts = questions(cases)
    for i in range(2):
        keys = load(grades / f"key-{i}.json")
        assert sorted(keys) == sorted(answers)
        assert load(ROOT / f"reader-{i}/blind.json") == [answers[k] for k in keys]
    for i in range(3):
        folder = ROOT / f"judges-{i}"
        folder.mkdir(mode=0o700)
        keys = list(verdicts)
        random.SystemRandom().shuffle(keys)
        trial.save(grades / f"judge-key-{i}.json", keys)
        trial.save(folder / "blind.json", [verdicts[k] for k in keys])
    print(len(answers), "answers and", len(verdicts), "review turns")


def render(cases):
    """Focus the repair preview on local feedback. Preserve earlier readers."""
    page = live_reader.render(cases)
    marker = r'"\nReview feedback ("'
    head, sep, tail = page.rpartition(marker)
    assert sep and "const marker = " in head.splitlines()[-1]
    feedback = r'"\nLocal format feedback ("'
    return head + f"(text.includes({feedback}) ? {feedback} : {marker})" + tail


def replay():
    cases = records()
    page = render(cases)
    assert report.record(page) == cases
    PAGE.write_text(page)
    print(PAGE)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable verification")
    os.umask(0o077)
    if sys.argv[1:] == ["prepare"]:
        prepare()
    elif not sys.argv[1:]:
        replay()
    else:
        raise SystemExit("Use prepare once, then omit the argument for replay.")
