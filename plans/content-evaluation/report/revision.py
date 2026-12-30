"""Review the finished two-pass study. Nothing here runs the tested methods again."""

import argparse
from collections import Counter
from itertools import groupby
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace

from myrmia.content_access import Range
from study import bodies, checked, read, rows, serve, viewer, wire

METHODS = ("O", "A", "P", "W", "W2")


def seals(root):
    names = "frozen keys rehearsal untouched replay packets locked process inspected scores"
    subprocess.run(
        ["shasum", "-a", "256", "-c", *(root / (name + ".sha256") for name in names.split())],
        check=True,
        cwd=serve.ROOT,
        stdout=subprocess.DEVNULL,
    )


def recorded(event, case, method, pair):
    number, src, dst = pair
    sent, received = json.loads(src), json.loads(dst)
    reply = event["reply"]
    checked(number == event["number"] and sent == reply["request"])
    checked(sent["messages"] == [dict(role="user", content=event["prompt"])])
    checked(sent["model"] == event["model"] == reply["model"] == received["model"])
    checked(
        received["message"]["content"] == reply["text"]
        and received["done_reason"] == reply["finish"]
    )
    checked(
        received["prompt_eval_count"] == reply["input_tokens"]
        and received["eval_count"] == reply["output_tokens"]
    )
    checked(
        sent["options"]["num_ctx"] == event["window"]
        and sent["options"]["num_predict"] == event["limit"]
    )
    return dict(
        case=case,
        method=method,
        number=number,
        action=event["action"],
        path=event["path"],
        prompt=event["prompt"],
        text=reply["text"],
        model=reply["model"],
        status=reply["finish"],
        window=event["window"],
        limit=event["limit"],
        time=received["created_at"],
        tokens=[reply["input_tokens"], reply["output_tokens"]],
        sent=wire(src),
        received=wire(dst),
    )


def unpack(source, records):
    pieces = []
    for e in records:
        if e["action"] != "piece":
            continue
        block = ""
        for row in e["ranges"]:
            r = Range(**row)
            kind, name, text = source[r.ordinal - 1]
            checked((kind, name[:96]) == (r.kind, r.name))
            block += r.label() + text.encode()[r.start : r.end].decode()
        checked(e["number"] == len(pieces) + 1)
        pieces.append(block)
    return pieces


def walkthrough(case, method, log, physical, calls):
    """Associate the stored state changes between one call and the next with the first."""
    slots = [i for i, e in enumerate(log) if "reply" in e]
    goal = next((e["text"] for e in log if e["action"] == "task"), case["request"])
    parts = unpack([*case["sources"], ["prompt", "User", case["request"]]], log)
    nums = []
    prior = None
    for i, j in zip(slots, [*slots[1:], len(log)], strict=True):
        event = log[i]
        call = recorded(event, case["id"], method, next(physical))
        n = call["number"]
        checked(n == len(calls) + 1)
        nums.append(n)
        after = log[i + 1 : j]
        actions = Counter(e["action"] for e in after)
        change = next((e for e in after if e["action"] == "draft"), None)
        if event["action"] == "revise":
            a, b = map(int, event["path"].split("-"))
            before = "No draft yet." if prior is None else "Current draft\n" + prior
            checked(
                call["prompt"].endswith(
                    before
                    + f"\n\nOriginal passages {a} and {b} of {len(parts)}\n"
                    + parts[a - 1]
                    + parts[b - 1]
                    + "\nEnd of passages\n\nCurrent request\n"
                    + goal
                )
            )
            call.update(
                before=prior,
                pair=[a, b],
                total=len(parts),
                originals=[parts[a - 1], parts[b - 1]],
                goal=goal,
            )
            if change:
                new = change["text"]
                checked(change["path"] == call["path"] and call["status"] == "stop")
                checked(new == (prior if change["kept"] else call["text"].strip()))
                call["edit"] = (
                    "kept"
                    if change["kept"]
                    else "same"
                    if prior == new
                    else "replaced"
                    if prior
                    else "first"
                )
                prior = new
        if actions["adjacent"]:
            checked(method == "P" and prior == case["answers"]["A"])
            case["adjacent"] = n
        call.update(
            changes=actions,
            records=after,
            initial=log[:i] if i == slots[0] else [],
            error=event.get("error"),
            failure=next((e["reason"] for e in after if e["action"] == "failure"), None),
        )
        calls[n] = call
    result = [e["text"] for e in log if e["action"] == "result"]
    checked(result == ([] if case["answers"][method] is None else [case["answers"][method]]))
    if method == "P":
        checked(bool(case["adjacent"]) == (case["answers"]["A"] is not None))
        checked(not result or result == [prior])
    case["calls"][method] = nums


def load(root):
    seals(root)
    folder = root / "study"
    done = read(folder / "done.json")
    scores = read(root / "scores.json")
    judges = read(root / "locked.json")
    keys = read(root / "order.json")
    process = read(root / "inspected.json")
    physical = bodies(folder)
    cases = {}
    calls = {}
    for name, events in groupby(rows(folder / "events.jsonl"), key=lambda e: e["run"]):
        tag, method = name.split("-")
        if tag not in cases:
            cases[tag] = dict(
                **read(root / "cases" / (tag + ".json")),
                calls={},
                adjacent=None,
                process=process[tag],
                answers={m: done["results"][tag + "-" + m] for m in METHODS},
                grades={m: [] for m in METHODS},
                comments=[],
            )
        c = cases[tag]
        checked(method not in c["calls"])
        walkthrough(c, method, list(events), physical, calls)
    checked(
        len(cases) == 12 and len(calls) == done["count"] == 666 and next(physical, None) is None
    )
    summary = []
    for tag, c in cases.items():
        checked(set(c["calls"]) == {"O", "P", "W", "W2"})
        for i in "12":
            key = tag + "-" + i
            packet = read(root / "blind" / (key + ".json"))
            checked(all(c[k] == packet[k] for k in ("request", "sources")))
            checked(c.setdefault("reference", packet["reference"]) == packet["reference"])
            c["comments"].append(judges[key]["reference"])
            for m, v in c["answers"].items():
                label = keys[key][m]
                checked(packet["answers"][label] == v)
                c["grades"][m].append(judges[key]["answers"][label])
        grades = {m: "".join(r["mark"] for r in c["grades"][m]) for m in METHODS}
        checked(grades == scores["votes"][tag])
        summary.append(
            dict(
                id=tag,
                first=min(s[0] for s in c["calls"].values()),
                grades=grades,
                missing=[m for m in METHODS if c["answers"][m] is None],
            )
        )
    totals = {}
    for field, good in (("complete", "P"), ("substance", "PT")):
        totals[field] = {
            m: sum(all(x in good for x in c["grades"][m]) for c in summary) for m in METHODS
        }
        checked(totals[field] == scores["primary"][field]["totals"])
    public = [
        {
            k: v
            for k, v in call.items()
            if k in ("number", "case", "method", "action", "pair", "edit", "status", "failure")
        }
        for call in calls.values()
    ]
    seals(root)
    return SimpleNamespace(
        calls=calls,
        cases=cases,
        summary=dict(
            kind="revision",
            cases=summary,
            calls=public,
            totals=totals,
            valid=scores["valid"],
            over=scores["over"],
        ),
    )


def server(root, port, feedback, model=None):
    data = load(root)
    events = {f"call-{n}": [v] for n, v in data.calls.items()}
    events.update({f"case-{n}": [v] for n, v in data.cases.items()})

    def review(call):
        c = data.cases[call["case"]]
        return {k: c[k] for k in ("process", "grades", "comments")}

    sources = {
        n: (serve.ROOT / "myrmia" / (n + ".py")).read_text()
        for n in ("content_revision", "content_navigator", "content_work")
    }
    return viewer(data, events, sources, review, feedback, port, model)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--port", type=int, default=47876)
    args = parser.parse_args()
    server(args.root, args.port, args.root / "feedback").serve_forever()
