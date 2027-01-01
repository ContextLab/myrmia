"""Link closed comparison votes to each writer, request and post-run inspection."""

import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace

import study
from study import bodies, checked, read, rows, wire
from retained import closed, LIB, verified
from choice_scores import report
from choose_answer import vote


def recording(root):
    closed(root)
    subprocess.run(
        ["shasum", "-a", "256", "-c", root / "scores.sha256", root / "inspections.sha256"],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    old, pairs, _ = verified(root.parent / "keepwrite")
    with (root / "ballots.csv").open() as f:
        scores = report(csv.DictReader(f))
    checked(json.loads(json.dumps(scores)) == read(root / "scores.json"))
    answers = read(root / "messages.json")
    done = read(root / "study/done.json")["results"]
    comments = read(root / "inspections.json")
    calls = {}
    events = {}
    runs = {}
    index = []
    for (n, raw, result), event in zip(
        bodies(root / "study"), rows(root / "study/events.jsonl"), strict=True
    ):
        t = event["run"]
        checked(n == event["number"] == len(index) + 1)
        payload = json.loads(raw)
        checked(payload == event["reply"]["request"])
        response = json.loads(result)
        checked(response["message"]["content"] == event["reply"]["text"])
        check, dataset = event["prompt"].split("\n", 1)
        data = json.loads(dataset)
        order = event["order"]
        checked(payload["messages"] == [dict(role="user", content=event["prompt"])])
        checked(
            data
            == dict(
                request=answers[t]["goal"],
                answers={str(i): answers[t]["answers"][m] for i, m in enumerate(order, 1)},
            )
        )
        m, why = vote(event["reply"], order)
        checked((m, why) == (event["decision"], event["status"]))
        if t not in runs:
            trial = scores["trials"][t]
            runs[t] = dict(
                first=n,
                calls=[],
                kept=trial["kept"],
                rule=trial["rule"],
                changes=scores["all"]["changed"].get(t),
            )
            src = pairs[t + "-B"]["original"]
            events["start-" + t] = [dict(prompt=src["request"], sources=src["sources"])]
            candidates = {}
            for a, body in answers[t]["answers"].items():
                g = pairs[t + ("-B" if a in "BA" else "-O")]
                r = g["answers"][a]
                checked(body == r["text"])
                if a in "BO":
                    port, writer = 47880, g["writer"]
                else:
                    port, writer = 47882, r["calls"][-1]
                    checked(old[writer]["text"].strip() == body)
                candidates[a] = dict(text=body, port=port, writer=writer, grades=r["grades"])
            checked(done[t]["text"] == candidates[trial["kept"]]["text"])
            events["options-" + t] = [dict(candidates=candidates, reviews=comments.get(t, []))]
        runs[t]["calls"].append(n)
        brief = dict(number=n, tag=t, order=order, decision=m, status=why)
        index.append(brief)
        calls[n] = dict(
            **brief,
            prompt=event["prompt"],
            text=event["reply"]["text"],
            sent=wire(raw),
            received=wire(result),
            model=payload["model"],
            inputs=response["prompt_eval_count"],
            outputs=response["eval_count"],
            goal=data["request"],
            instructions=check,
        )
        events["call-" + str(n)] = [calls[n]]
    checked(len(index) == 82 and len(runs) == 20)
    summary = dict(calls=index, runs=runs, choosing=True)
    return SimpleNamespace(calls=calls, summary=summary), events


def server(root, port, feedback, model=None):
    data, events = recording(root)

    def review(event):
        group = data.summary["runs"][event["tag"]]
        info = events["options-" + event["tag"]][0]
        return dict(
            outcome=group,
            inspections=info["reviews"],
            selected_answer=info["candidates"][group["kept"]],
            effect="Individual votes are independent. The final tally picks an existing answer.",
        )

    previous = study.HERE
    try:
        study.HERE = LIB / "report" / "drafts"
        return study.viewer(
            data,
            events,
            dict(chooser=(LIB / "choose_answer.py").read_text()),
            review,
            feedback,
            port,
            model,
        )
    finally:
        study.HERE = previous


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--port", type=int, default=47883)
    args = parser.parse_args()
    server(args.root.resolve(), args.port, args.root / "feedback").serve_forever()
