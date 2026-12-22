"""Reconstruct all 24 diagnostic requests offline. No access to the inference service."""

import json
from pathlib import Path
import sys

from . import named_recheck as study, step_view
from .fixed_report import exposure
from .named_recheck import ROOT, runner, rows, require, trial, service

STAMP = "5de937b3d91d451034c2f7887a9e2696b29aad31597faf7823462416dcd94ca0"


def inspect_replay(trace, folder, body):
    [result] = trace["results"]
    [task] = trace["tasks"]
    [version] = result["files"]
    [assignment] = rows(trace, "assignment")
    [suggestion] = rows(trace, "owner_suggestion")
    hints = rows(trace, "owner_context")
    content = json.dumps(suggestion, separators=(",", ":"))
    require(
        suggestion == {k: study.PLAN[k] for k in ("instructions", "check")}
        and [h["role"]["kind"] for h in hints] == ["solve", "verify"]
        and all(
            h["included"]
            and h["role"] == send["role"]
            and send["payload"]["messages"][-1]["content"].endswith(content)
            for h, send in zip(hints, rows(trace, "send")[1:], strict=True)
        ),
        "Missing planner suggestions",
    )
    [check] = (folder / "checks").glob("*.txt")
    tags = [event["type"] for event in trace["run_events"]]
    require(
        not task["parent_id"]
        and task["status"] == "blocked"
        and result["task"] == task["id"]
        and not result["current"]
        and (folder / version).read_bytes() == body.encode()
        and check.read_text().rstrip() == "NO VERDICT\n" + trace["run"]["error"] + "\n" + version
        and len(rows(trace, "workspace")) == 0
        and [tags.count(t) for t in ("task_created", "artifact_version", "check", "blocked")]
        == [1] * 4
        and not assignment["fields"]["subtasks"]
        and assignment["fields"]["instructions"] == ""
        and assignment["fields"]["check"] == trace["request"]["goal"]
        and trace["balance"]["dispatched"] == trace["balance"]["recorded"] == 3
        and trace["balance"]["charged"] == 0,
        "Replay effects changed",
    )


def exchange(payload, files, live=False):
    messages = payload["messages"]
    inputs = {i: files[name].encode() for i, name in enumerate(sorted(files))}
    ranges = [r for r in exposure(messages, inputs, {})["ranges"] if r[3] == "original"]
    require(
        sorted((i, a, b) for i, a, b, _, _ in ranges)
        == [(i, 0, len(source)) for i, source in inputs.items()],
        "File exposure",
    )
    return dict(
        payload=payload,
        tools=None if live else step_view.operations(messages),
        samples=[
            dict(path=sorted(files)[i], start=a, end=b, message=m) for i, a, b, _, m in ranges
        ],
    )


def guide():
    raw = (ROOT / "observations.json").read_bytes()
    require(__debug__ and trial.digest(raw) == STAMP, "Check the public record")
    data = json.loads(raw)
    cases = runner.load(ROOT / "cases.json")
    fixtures, calls = study.schedule(cases, inspect_replay=inspect_replay)
    require(list(calls) == list(data["rows"]) and 0 < data["elapsed"] <= 1200, "Wrong batch")
    replies = {}
    result = {}
    for seq, (key, payload) in enumerate(calls.items(), 1):
        saved = data["rows"][key]
        receipt = saved["raw"].encode()
        fixture = fixtures[key]
        wire = service.encoded(payload)
        require(
            0 < saved["elapsed"] <= 30
            and trial.digest(receipt) == saved["response"]
            and trial.digest(wire) == saved["request"]
            and trial.digest(service.encoded(fixture)) == saved["fixture"],
            "Unmatched request or receipt",
        )
        replies[key] = runner.check(receipt, payload, verifier=True)
        n, v = key.split("-")
        case = cases[int(n) - 1]
        files = case["files"]
        steps = [
            dict(
                exchange(s["payload"], files),
                role=s["role"],
                reply=s["receipt"]["choices"][0]["message"]["content"],
            )
            for s in fixture["steps"]
        ]
        steps.append(
            dict(
                exchange(payload, files, True),
                role="external checker",
                instruction=study.INSTRUCTION,
                wire=wire.decode(),
                hash=saved["request"],
                elapsed=saved["elapsed"],
                **replies[key],
            )
        )
        result[key] = dict(
            title=f"{seq:02} · {case['path']} · {'A' if seq <= 12 else 'B'}",
            prompt=case["prompt"],
            mate=n + ("-bad" if v == "good" else "-good"),
            files=files,
            steps=steps,
            error=fixture["error"],
            key=case["error"] if v == "bad" else "The reference draft meets the request.",
            votes=[],
        )
    frozen = dict(order=list(calls), cases=cases)
    score = study.score(frozen, replies, data["votes"])
    require(score == data["score"], "Grades changed")
    decisions = study.decisions(frozen, replies)
    for key, item in result.items():
        item.update(parser=decisions[key]["status"], grade=score["rows"][key])
    for seed, votes in zip((793, 1207), data["votes"], strict=True):
        mapping, _ = study.ballot(frozen, replies, seed)
        for label, key in mapping.items():
            result[key]["votes"].append(votes[label])
    return result


def render(cases):
    return step_view.render(cases, experiment=Path(__file__).with_suffix(".js").read_text())


if __name__ == "__main__":
    html = render(guide())
    if len(sys.argv) > 1:
        with Path(sys.argv[1]).open("x") as file:
            file.write(html)
    else:
        require((ROOT / "walkthrough.html").read_text() == html, "Walkthrough changed")
        print("Verified all 24 checks offline.")
