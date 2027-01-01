"""Local viewer for the closed second-reader diagnostic."""

import argparse
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import study
from study import bodies, checked, read, rows, wire

LIB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LIB))
from reopen_recording import closed  # noqa: E402


def recording(root):
    closed(root)
    fresh = root.parent / "fresh"
    closed(fresh)
    pages = root.parent / "reopen" / "audited"
    calls = {}
    events = {}
    index = []
    runs = {}
    for (n, sent, received), event in zip(
        bodies(root / "study"), rows(root / "study/events.jsonl"), strict=True
    ):
        checked(n == event["number"] == len(calls) + 1)
        tag = event["run"]
        case, method = tag.split("-")
        if tag not in runs:
            p = read(pages / (tag + ".json"))
            c = read(fresh / "cases" / (case + ".json"))
            events["start-" + tag] = [dict(prompt=c["request"], sources=c["sources"])]
            runs[tag] = dict(
                case=case,
                method=method,
                writer=p["writer"],
                first=n,
                pages=len(p["modes"]["all"]),
                kept=0,
                reported=0,
            )
        info = runs[tag]
        page = event["path"]
        msg = p["modes"]["all"][page - 1]
        checked(event["key"] == p["root"] and msg["ranges"] == event["ranges"])
        checked(event["prompt"] == msg["prompt"])
        payload = json.loads(sent)
        result = json.loads(received)
        checked(payload == event["reply"]["request"])
        checked(payload["messages"] == [dict(role="user", content=event["prompt"])])
        checked(event["reply"]["text"] == result["message"]["content"])
        items = event["result"]["items"]
        kept = sum("error" not in item for item in items)
        info["kept"] += kept
        info["reported"] += len(items)
        msg = dict(
            number=n,
            tag=tag,
            case=case,
            method=method,
            page=page,
            kept=kept,
            reported=len(items),
            status=event["result"]["status"],
        )
        index.append(msg)
        call = calls[n] = dict(
            **msg,
            model=payload["model"],
            prompt=event["prompt"],
            text=event["reply"]["text"],
            items=items,
            ranges=event["ranges"],
            sent=wire(sent),
            received=wire(received),
            inputs=event["reply"]["input_tokens"],
            outputs=event["reply"]["output_tokens"],
        )
        events["call-" + str(n)] = [call]
    checked(len(calls) == 499 and len(runs) == 40 and sum(r["pages"] for r in runs.values()) == 499)
    checked(sum(r["kept"] for r in index) == 62 and sum(r["reported"] for r in index) == 108)
    for r in runs.values():
        checked(all(index[r["first"] + i - 1]["page"] == i + 1 for i in range(r["pages"])))
    return SimpleNamespace(calls=calls, summary=dict(runs=runs, calls=index)), events


def server(root, port, feedback, model=None):
    data, events = recording(root)

    def review(event):
        r = data.summary["runs"][event["tag"]]
        return dict(
            writer=r["writer"],
            validated=event["kept"],
            effect="Only locations recorded. The draft was never changed.",
        )

    sources = {
        name: (LIB / (name + ".py")).read_text() for name in ("draft_check", "second_reading")
    }
    previous = study.HERE
    try:
        study.HERE = LIB / "report" / "drafts"
        return study.viewer(data, events, sources, review, feedback, port, model)
    finally:
        study.HERE = previous


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--port", type=int, default=47881)
    args = parser.parse_args()
    server(args.root.resolve(), args.port, args.root / "feedback").serve_forever()
