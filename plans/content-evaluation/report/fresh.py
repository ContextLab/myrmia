"""Read-only viewer of the longer, repeated whole-input comparison."""

import argparse
from collections import defaultdict
import csv
import json
from itertools import groupby
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

from revision import walkthrough
from study import bodies, checked, read, rows, serve, viewer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fresh_scores import CASES, METHODS, report  # noqa: E402


def seals(root):
    checks = "cases keys frozen rehearsal untouched replay packets locked process inspected scores"
    checked(not (root / ".launch-lock").exists())
    checked((root / "standby/ended").read_text().strip())
    checked((root / "standby/exitcode").read_text().strip() == "0")
    subprocess.run(
        ["shasum", "-a", "256", "-c", *(root / (k + ".sha256") for k in checks.split())],
        check=True,
        cwd=serve.ROOT,
        stdout=subprocess.DEVNULL,
    )


def describe(case, method, events, wire, calls):
    walkthrough(case, method, events, wire, calls)
    ids = case["calls"][method]
    checked(ids)
    refs = {e["path"]: e for e in events if e["action"] == "ranges"}
    for n in ids:
        call = calls[n]
        after = case["records"][str(n)] = call.pop("records")
        call["retry"] = bool(
            n != ids[-1]
            and call["error"]
            and all(calls[n + 1][k] == call[k] for k in ("action", "path", "prompt"))
            and calls[n + 1]["limit"] > call["limit"]
        )
        if call["action"] == "work" and not call["error"]:
            (saved,) = [e for e in after if e["action"] == "result"]
            (change,) = [e for e in after if e["action"] == "append" and e["kind"] == "response"]
            checked(saved["text"] == call["text"].strip() == case["answers"][method])
            checked(
                change["size"] == len(saved["text"].encode()) and change["before"] == saved["key"]
            )
        if call["action"] == "gather":
            call["ranges"] = refs[call["path"]]["ranges"]
            call["observations"] = [e for e in after if e["action"] == "anchor"]
        if call["action"] == "work" and "answer" in refs:
            call["ranges"] = refs["answer"]["ranges"]
            case["paths"][method] = dict(links=refs["answer"].get("links", []), lineage=[])


def load(root):
    seals(root)
    done = read(root / "study/done.json")
    results = done["results"]
    reviews = read(root / "inspected.json")
    grades = read(root / "locked.json")
    order = read(root / "order.json")
    with (root / "votes.csv").open(newline="") as f:
        table = list(csv.DictReader(f))
    score = report(table)
    checked(score == read(root / "scores.json"))
    by_id = {(r["case"], r["method"]): r for r in table}
    physical = bodies(root / "study")
    calls = {}
    cases = {}
    for name, events in groupby(rows(root / "study/events.jsonl"), key=lambda r: r["run"]):
        tag, m = name.split("-")
        if tag not in cases:
            cases[tag] = dict(
                **read(root / "cases" / (tag + ".json")),
                calls={},
                records={},
                paths={},
                answers={j: results[tag + "-" + j] for j in METHODS},
                grades=defaultdict(list),
                comments=[],
                process=reviews[tag],
            )
        case = cases[tag]
        checked(m not in case["calls"])
        describe(case, m, list(events), physical, calls)
    checked(len(calls) == done["count"] and next(physical, None) is None)
    checked(tuple(cases) == CASES)
    index = []
    for tag, c in cases.items():
        checked(set(c["calls"]) == set(METHODS))
        for suffix in "12":
            key = tag + "-" + suffix
            packet = read(root / "blind" / (key + ".json"))
            checked(all(packet[k] == c[k] for k in ("request", "sources")))
            checked(c.setdefault("reference", packet["reference"]) == packet["reference"])
            c["comments"].append(grades[key]["reference"])
            for m, value in c["answers"].items():
                label = order[key][m]
                checked(packet["answers"][label] == value)
                c["grades"][m].append(grades[key]["answers"][label])
        for m, pair in c["grades"].items():
            row = by_id[tag, m]
            checked(row["valid"] == "".join(str(int(grades[tag + "-" + i]["valid"])) for i in "12"))
            checked(row["missing"] == str(int(not (c["answers"][m] or "").strip())))
            checked(row["over"] == str(int(any(calls[n]["limit"] > 1024 for n in c["calls"][m]))))
            checked(row["overall"] == "".join(v["mark"] for v in pair))
            checked(
                row["parts"].split()
                == ["".join(p) for p in zip(*(v["parts"] for v in pair), strict=True)]
            )
        first = min(nums[0] for nums in c["calls"].values())
        whole = [calls[c["calls"][m][0]] for m in "UVW"]
        checked(all(e["sent"]["body"] == whole[0]["sent"]["body"] for e in whole))
        index.append(
            dict(id=tag, first=first, tokens=whole[0]["tokens"][0], stream=c.get("stream", False))
        )
    public = [
        {key: r[key] for key in ("number", "case", "method", "action", "path", "status")}
        for r in calls.values()
    ]
    seals(root)
    return SimpleNamespace(
        calls=calls, cases=cases, summary=dict(kind="fresh", cases=index, calls=public, score=score)
    )


def server(root, port, feedback, model=None):
    data = load(root)
    events = {f"call-{n}": [r] for n, r in data.calls.items()}
    events.update({f"case-{tag}": [c] for tag, c in data.cases.items()})

    def review(call):
        c = data.cases[call["case"]]
        m = call["method"]
        n = call["number"]
        records = c["records"][str(n)]
        compact = json.dumps(records, ensure_ascii=False).encode()
        if len(compact) > 12000:
            records = dict(
                start=compact[:6000].decode(errors="ignore"),
                middle="omitted",
                end=compact[-6000:].decode(errors="ignore"),
            )
        return dict(
            following_records=records,
            next_call=data.summary["calls"][n] if n < len(data.calls) else "End of study",
            process=c["process"].get(m, c["process"]["summary"]),
            grades=c["grades"][m],
        )

    sources = {
        n: (serve.ROOT / "myrmia" / (n + ".py")).read_text()
        for n in ("content_navigator", "content_findings", "content_window")
    }
    reader = (serve.ROOT / "myrmia/content_reader.py").read_text()
    sources["content_reader._call"] = reader[
        reader.index("    def _call(") : reader.index("    def _reduce(")
    ]
    return viewer(data, events, sources, review, feedback, port, model)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--port", type=int, default=47880)
    args = parser.parse_args()
    server(args.root.resolve(), args.port, args.root / "feedback").serve_forever()
