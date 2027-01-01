"""Display matched short-window writing calls after closure and blind review."""

import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import study
from study import bodies, checked, read, rows, wire
from myrmia.content_access import Range

LIB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LIB))
from check_second_reading import coord, union  # noqa: E402
from keep_scores import PAIRS, report  # noqa: E402
from reopen_recording import closed  # noqa: E402


def additions(packet, case):
    """Subtract the ordinary excerpts and shared directions, using original byte offsets."""
    entries = [s[-1].encode() for s in case["sources"]] + [case["request"].encode()]
    before = union(map(coord, packet["original"]["ranges"] + packet["shared"]))
    added = []
    for item in packet["3008"]["ranges"]:
        i, low, high = coord(item)
        body = entries[i - 1]
        quote = body[low:high].decode()
        checked(Range(**item).label() + quote in packet["3008"]["prompt"])
        for j, a, b in before + [(i, high, high)]:
            if i != j or b <= low:
                continue
            if a > low:
                end = min(a, high)
                added.append(dict(entry=i, start=low, end=end, text=body[low:end].decode()))
            low = max(low, b)
            if low >= high:
                break
    return added


def inputs(folder):
    with (LIB / "keep-clues.csv").open() as f:
        coverage = list(csv.DictReader(f))
    with (folder / "votes.csv").open() as f:
        analysis = report(csv.DictReader(f), coverage)
    checked(analysis == read(folder / "scores.json"))
    votes = read(folder / "locked.json")
    assignment = read(folder / "order.json")
    paired = {}
    for case, details in analysis["details"].items():
        original = read(folder.parent / "fresh" / "cases" / (case + ".json"))
        for i in "12":
            key = case + "-" + i
            blind = read(folder / "blind" / (key + ".json"))
            checked(all(blind[k] == original[k] for k in ("sources", "request")))
            for parent, a, d in PAIRS:
                tag = case + "-" + parent
                comparison = paired.setdefault(
                    tag,
                    dict(case=case, original=original, tag=tag, answers={}, result=details[parent]),
                )
                reference = blind["reference"]
                checked(reference == comparison.setdefault("reference", reference))
                for method in (parent, a, d):
                    label = assignment[key][method]
                    answer = blind["answers"][label]
                    row = comparison["answers"].setdefault(
                        method, dict(text=answer, grades=[], calls=[])
                    )
                    checked(row["text"] == answer)
                    row["grades"].append(votes[key]["answers"][label])
    return paired, analysis


def verified(folder):
    closed(folder)
    closed(folder.parent / "fresh")
    subprocess.run(
        [
            "shasum",
            "-a",
            "256",
            "-c",
            *(folder / (n + ".sha256") for n in ("packets", "locked", "scores")),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    paired, analysis = inputs(folder)
    by_method = {m: (parent, m == b) for parent, a, b in PAIRS for m in (a, b)}
    calls = {}
    for (n, sent, received), event in zip(
        bodies(folder / "study"), rows(folder / "study/events.jsonl"), strict=True
    ):
        case, m = event["run"].split("-")
        parent, expanded = by_method[m]
        tag = case + "-" + parent
        group = paired[tag]
        if "writer" not in group:
            source = read(folder.parent / "keepclues/first" / (tag + ".json"))
            earlier = read(folder.parent / "reopen/audited" / (tag + ".json"))
            checked(earlier["draft"] == group["answers"][parent]["text"])
            group.update(
                writer=earlier["writer"], added=additions(source, group["original"]), source=source
            )
        source = group["source"]
        view = source["3008" if expanded else "original"]
        checked(event["number"] == n == len(calls) + 1 and event["key"] == source["root"])
        checked(event["prompt"] == view["prompt"] and event["ranges"] == view["ranges"])
        payload, reply = json.loads(sent), json.loads(received)
        checked(payload["messages"] == [dict(role="user", content=view["prompt"])])
        checked(reply["message"]["content"] == event["reply"]["text"])
        group["answers"][m]["calls"].append(n)
        calls[n] = dict(
            number=n,
            tag=tag,
            method=m,
            expanded=expanded,
            model=payload["model"],
            limit=event["limit"],
            prompt=event["prompt"],
            ranges=event["ranges"],
            shared=source["shared"],
            text=reply["message"]["content"],
            finish=reply["done_reason"],
            inputs=reply["prompt_eval_count"],
            outputs=reply["eval_count"],
            sent=wire(sent),
            received=wire(received),
        )
    for group in paired.values():
        for m, row in group["answers"].items():
            if m == group["tag"][-1]:
                continue
            nums = row["calls"]
            final = calls[nums[-1]]
            checked(
                len(nums) in (1, 2) and (len(nums) == 1 or calls[nums[0]]["finish"] == "length")
            )
            checked(
                row["text"]
                == (final["text"].strip() or None if final["finish"] == "stop" else None)
            )
    checked(len(calls) == 100 and len(paired) == 40)
    return calls, paired, analysis


def server(root, port, feedback, model=None):
    calls, paired, analysis = verified(root)
    subprocess.run(
        ["shasum", "-a", "256", "-c", root / "inspected.sha256"],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    reviews = read(root / "inspected.json")
    checked(
        set(reviews)
        == {
            tag
            for tag, g in paired.items()
            if g["result"]["kind"] != "unchanged" and (g["result"]["gain"] or g["result"]["loss"])
        }
    )
    events = {}
    index = []
    runs = {}
    for n, c in calls.items():
        tag = c["tag"]
        row = paired[tag]
        if tag not in runs:
            case = row["original"]
            events["start-" + tag] = [dict(prompt=case["request"], sources=case["sources"])]
            numbers = sorted(i for answer in row["answers"].values() for i in answer["calls"])
            runs[tag] = dict(writer=row["writer"], first=n, calls=numbers, **row["result"])
            events["pair-" + tag] = [
                dict(
                    answers=row["answers"],
                    trace=reviews.get(tag),
                    added=row["added"],
                    parts=[
                        p if isinstance(p, str) else p["requirement"]
                        for p in row["reference"]["parts"]
                    ],
                    log=row["source"]["3008"]["log"],
                )
            ]
        index.append(
            {key: c[key] for key in ("number", "tag", "method", "expanded", "finish", "limit")}
        )
        events["call-" + str(n)] = [c]
    data = SimpleNamespace(
        calls=calls, summary=dict(calls=index, runs=runs, writing=analysis["scores"])
    )

    def review(event):
        g = paired[event["tag"]]
        return dict(
            earlier_writer=g["writer"],
            result=g["result"],
            inspection=reviews.get(event["tag"]),
            added=g["added"] if event["expanded"] else [],
            grades_for_finished_answer=g["answers"][event["method"]]["grades"]
            if event["finish"] == "stop"
            else [],
            effect="A study record only. No changes to a conversation, other calls or shared files.",
        )

    previous = study.HERE
    try:
        study.HERE = LIB / "report" / "drafts"
        return study.viewer(
            data,
            events,
            dict(
                packing=(LIB / "keep_clues.py").read_text(), writing=(root / "write.py").read_text()
            ),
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
    parser.add_argument("--port", type=int, default=47882)
    args = parser.parse_args()
    server(args.root.resolve(), args.port, args.root / "feedback").serve_forever()
