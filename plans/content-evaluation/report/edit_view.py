"""Serve the local change diagnostic after both sets of reviews have closed."""

import argparse
from itertools import groupby
import os
from pathlib import Path
from subprocess import run, DEVNULL
from types import SimpleNamespace

from revision import recorded
from study import bodies, checked, read, rows, serve, viewer

METHODS = ("O", "E1", "C1", "E2", "C2", "W")


def seals(root):
    checked(not (root / ".launch-lock").exists() and (root / "standby/ended").is_file())
    checked((root / "standby/exitcode").read_text().strip() == "0")
    names = "frozen rehearsal untouched replay stability packets locked process inspected scores"
    run(
        ["shasum", "-a", "256", "-c", *(root / (n + ".sha256") for n in names.split())],
        cwd=serve.ROOT,
        stdout=DEVNULL,
        check=True,
    )


def originals(root, inputs, marks):
    cases = {}
    for token, entry in read(root / "order.json").items():
        packet = read(root / "blind" / (token + ".json"))
        tag = entry["tag"]
        replies = {m: packet["answers"][entry["order"][m]] for m in METHODS}
        case = cases.setdefault(
            tag,
            dict(
                id=tag,
                calls={},
                attempts={},
                answers=replies,
                grades={},
                assignment=inputs[tag]["prompt"],
                reviews={},
            ),
        )
        checked(case["answers"] == replies and replies["O"] == inputs[tag]["draft"])
        for k in ("request", "sources", "reference"):
            checked(case.setdefault(k, packet[k]) == packet[k])
        i = token[-1]
        checked(i not in case["grades"] and packet["id"] == token)
        case["grades"][i] = {m: marks[token]["answers"][entry["order"][m]] for m in METHODS}
        case["reviews"][i] = marks[token]["reference"]
    return cases


def load(root):
    seals(root)
    study = root / "study"
    done = read(study / "done.json")
    checks = read(root / "observations.json")
    stability = read(root / "stability.json")
    scores = read(root / "scores.json")
    physical = bodies(study)
    cases = originals(root, read(root / "inputs.json"), read(root / "locked.json"))
    calls = {}
    table = []
    for name, events in groupby(rows(study / "events.jsonl"), key=lambda e: e["run"]):
        tag, i = name.split("-")
        c = cases[tag]
        opening, *log, closing = events
        result = done["results"][name]
        review = scores["process"][tag]["passes"][i]
        info = checks["runs"][name]
        checked(
            opening["action"] == "open"
            and closing == dict(run=name, action="result", root=opening["root"], **result)
        )
        checked(info["draft_first"] == opening["draft_first"] and len(log) == info["calls"])
        checked(review["decision"] == result["decision"] == info["decision"])
        checked(
            result["candidate"] == c["answers"]["E" + i]
            and result["checked"] == c["answers"]["C" + i]
        )
        edit = result["edit"]
        checked(review["edit"] == edit)
        if edit:
            draft = c["answers"]["O"]
            j = draft.index(edit["before"])
            checked(
                j == draft.rindex(edit["before"])
                and draft.replace(edit["before"], edit["after"], 1) == result["candidate"]
            )
        nums = []
        for idx, event in enumerate(log):
            call = recorded(event, tag, i, next(physical))
            n = call["number"]
            checked(n == len(calls) + 1)
            nums.append(n)
            checked(event["action"] == ("propose" if idx == 0 else "compare"))
            revised = None
            if idx:
                revised = "B" if (idx == 1) == info["draft_first"] else "A"
                checked(edit is not None and len(log) == 3)
            call.update(
                index=idx,
                opening=opening if not idx else None,
                revised=revised,
                choice=info["votes"][idx - 1] if idx else None,
                last=idx == len(log) - 1,
                decision=result["decision"] if idx == len(log) - 1 else None,
            )
            calls[n] = call
        checked(bool(nums) == (c["answers"]["O"] is not None))
        c["calls"][i] = nums
        c["attempts"][i] = dict(opening=opening, result=closing, review=review, info=info)
    checked(
        next(physical, None) is None and len(calls) == done["count"] == checks["tally"]["calls"]
    )
    for pair in stability["pairs"]:
        a, b = [calls[k] for k in pair["calls"]]
        checked(a["sent"]["body"] == b["sent"]["body"])
        checked(
            pair["same_text"] == (a["text"] == b["text"])
            and pair["same_finish"] == (a["status"] == b["status"])
        )
        a["repeat"], b["repeat"] = b["number"], a["number"]
    for tag, c in sorted(cases.items()):
        checked(set(c["attempts"]) == set(c["grades"]) == {"1", "2"})
        grades = {m: "".join(c["grades"][i][m]["mark"] for i in "12") for m in METHODS}
        checked(scores["votes"][tag] == grades)
        table.append(
            dict(
                id=tag,
                calls=c["calls"],
                decisions=[c["attempts"][i]["result"]["decision"] for i in "12"],
            )
        )
    checked(len(table) == 44)
    # The examples on the opening page describe this recording only.
    for metric in ("complete", "substance"):
        passed = scores[metric]["passed"]
        checked(passed["O"] == passed["C1"] == passed["C2"])
    checked(set(passed["O"]) - set(passed["W"]) == {"bb1", "bc2"})
    checked(set(passed["W"]) - set(passed["O"]) == {"ab6", "ah6"})
    checked(scores["missing"]["O"] == ["ac7"])
    summary = dict(
        kind="edits",
        cases=table,
        groups=scores["groups"]["all"],
        advance=scores["advance"],
        stability=stability["counts"],
        calls=[{k: r[k] for k in ("number", "case", "method", "index")} for r in calls.values()],
    )
    seals(root)
    return SimpleNamespace(cases=cases, calls=calls, summary=summary)


def server(root, port, feedback, model=None):
    data = load(root)
    events = {f"call-{n}": [r] for n, r in data.calls.items()}
    events.update({f"case-{tag}": [c] for tag, c in data.cases.items()})

    def review(call):
        c = data.cases[call["case"]]
        return dict(grades=c["grades"], decisions=c["attempts"], original_draft=c["answers"]["O"])

    sources = {"local_edit": (Path(__file__).resolve().parents[1] / "local_edit.py").read_text()}
    return viewer(data, events, sources, review, feedback, port, model)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--port", type=int, default=47879)
    args = parser.parse_args()
    server(args.root, args.port, args.root / "feedback").serve_forever()
