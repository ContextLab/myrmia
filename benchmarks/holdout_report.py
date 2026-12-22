"""Replay the independent name study and measure the post-study span hypothesis."""

from collections import Counter
import json
from pathlib import Path
import re
from . import name_holdout as study
from .name_report import OPEN, CLOSE, require, digest, trial, service

ROOT = Path(__file__).resolve().parents[1] / "plans/allocation/name-independent"
STAMP = "27d49d674deb0740021580a5aac162a057e5629b76b2b8e305c62ca0a3cf1a13"


def record():
    return json.loads((ROOT / "walkthrough.html").read_text().split(OPEN, 1)[1].split(CLOSE, 1)[0])


def coverage(data):
    """Exploratory enumeration only. No rescoring, validation or model use."""
    answers = {r["id"]: set(r["expected"]) for r in data["grade"]["results"]}
    totals = Counter()
    for row in data["rows"]:
        if row["id"] not in answers:
            continue
        old, new = [], []
        for m in row["mentions"]:
            if m["supplied"]:
                continue
            old.extend(v["name"] for v in m["spans"] if v["selectable"])
            token = m["spans"][0]
            prefix = re.search(r"(?:[\w/-]+ ){0,3}$", row["goal"][: token["start"]])
            new.append(m["token"])
            new.extend(
                row["goal"][prefix.start() + s.start() : token["end"]]
                for s in re.finditer(r"[\w/-]+ ", prefix[0])
            )
        expected = answers[row["id"]]
        totals.update(
            old=len(old),
            new=len(new),
            old_missing=len(expected - set(old)),
            new_missing=len(expected - set(new)),
            old_possible=expected <= set(old),
            new_possible=expected <= set(new),
        )
    return dict(totals)


def verify(data):
    keys, resolved = study.audit(ROOT)
    rows = study.questions(ROOT / "inputs", study.load(study.ROOT / "name-questions.json"))
    require(
        data["rows"]
        == [dict(r, mentions=list(study.roles.mentions(r["goal"], r["inputs"]))) for r in rows],
        "Source or spans changed",
    )
    calls = study.schedule(rows)
    require(
        data["calls"] == calls and list(calls) == data["meta"]["order"] == list(data["replies"]),
        "Traffic mismatch",
    )
    last = 0
    costs = Counter()
    for name, r in data["replies"].items():
        require(
            trial.digest(service.encoded(calls[name])) == r["request"]
            and r["finish"] == "stop"
            and service.encoded(data["calls"][name]) == service.encoded(calls[name])
            and r["model"] == trial.MODEL
            and last <= r["sent"] <= r["finished"]
            and 0 < r["elapsed"] <= 30,
            "Exchange mismatch",
        )
        service.check_signal(r["reasoning"], "none")
        last = r["finished"]
        u = r["usage"]
        inp = u["prompt_tokens"]
        cached = u["prompt_tokens_details"]["cached_tokens"]
        out = u["completion_tokens"]
        require(
            0 <= cached <= inp and 0 < out <= 192 and inp + out == u["total_tokens"],
            "Usage changed",
        )
        costs.update(calls=1, inputs=inp, cached=cached, generated=out, seconds=r["elapsed"])
    report = study.evaluate(rows, data["replies"], keys)
    ok = study.advances(report, resolved=resolved)
    require(data["grade"] == dict(eligible=ok, results=report), "Score mismatch")
    require(digest(data) == STAMP, "Trace changed")
    return dict(
        eligible=ok,
        costs=costs,
        coverage=coverage(data),
        correct={
            k: sum(row["results"][k]["exact"] for row in report)
            for k in ("B", "current", "literal")
        },
    )


if __name__ == "__main__":
    print(json.dumps(verify(record()), indent=2))
