"""Link each closed writer call to the earlier reader observations and originals."""

import argparse
from itertools import groupby
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace

from myrmia import ContentTree
from myrmia.content_access import Range
from myrmia.content_connections import connections
from myrmia.content_findings import Finding
from revision import load as prior_readings, recorded
from study import bodies, checked, read, rows, serve, viewer

METHODS = ("O", "D", "I", "N", "X", "W", "W2")


def seals(root):
    names = "frozen rehearsal untouched replay packets locked process inspected scores"
    subprocess.run(
        ["shasum", "-a", "256", "-c", *(root / (name + ".sha256") for name in names.split())],
        check=True,
        cwd=serve.ROOT,
        stdout=subprocess.DEVNULL,
    )


def later_lookup(entries, info):
    """Run a new local word lookup for display only, outside the recording."""
    links = []
    with ContentTree(":memory:", page_bytes=3000) as tree:
        for entry in entries:
            tree.append(*entry)
        checked(tree.root == info["request"])
        for i, record in enumerate(info["items"], 1):
            item = dict(record)
            for key in ("group", "matches"):
                item[key] = tuple(Range(**r) for r in item[key])
            finding = Finding(**item)
            for hit in connections(tree, finding):
                if not hit.other_entry:
                    continue
                r = hit.source
                original = entries[r.ordinal - 1][2].encode()
                words = original[r.start : r.end].decode()
                checked(tree.read(r.key, r.start, r.end).decode() == words)
                links.append(
                    dict(
                        position=i,
                        entry=r.ordinal,
                        start=r.start,
                        end=r.end,
                        words=words,
                        left=original[max(0, r.start - 140) : r.start].decode(errors="ignore"),
                        right=original[r.end : r.end + 140].decode(errors="ignore"),
                    )
                )
    return links


def compare(root, tag, case, prior, current):
    info = read(root / "details" / (tag + ".json"))
    entries = [*case["sources"], ["prompt", "User", case["request"]]]
    readers = {}
    ordinary = []
    for n in case["calls"]["O"]:
        call = prior.calls[n]
        if call["action"] == "gather" and not call["error"]:
            readers[call["path"]] = n
        for event in call["records"]:
            if event["action"] == "ranges" and event["path"] == "answer":
                ordinary.append(event["ranges"])
    (before,) = ordinary
    ranges = dict(info["ranges"], D=before)
    observations = []
    for finding in info["items"]:
        locations = []
        n = readers[finding["path"]]
        for m in finding["matches"]:
            kind, name, text = entries[m["ordinal"] - 1]
            checked((kind, name[:96]) == (m["kind"], m["name"]))
            words = text.encode()[m["start"] : m["end"]].decode()
            checked(words in prior.calls[n]["prompt"])
            seen = [
                arm
                for arm, refs in ranges.items()
                if any(
                    (r["ordinal"], r["key"]) == (m["ordinal"], m["key"])
                    and r["start"] <= m["start"]
                    and m["end"] <= r["end"]
                    for r in refs
                )
            ]
            checked(all(k in seen for k in "INX"))
            checked(all(words in current[k] for k in seen))
            locations.append(dict(**m, text=words, seen=seen))
        observations.append(
            dict(
                reader=n,
                relation=finding["relation"],
                quote=finding["quote"],
                strength=finding["strength"],
                locations=locations,
            )
        )
    return dict(
        findings=observations,
        later=later_lookup(entries, info),
        goal=info["goal"],
        radius=info["radius"],
        ranges=ranges,
        roots=[info["request"], info["saved"]],
    )


def load(root):
    seals(root)
    old = root.parent / "revision"
    prior = prior_readings(old)
    folder = root / "study"
    done = read(folder / "done.json")
    scores = read(root / "scores.json")
    judges = read(root / "locked.json")
    keys = read(root / "order.json")
    reviews = read(root / "inspected.json")
    physical = bodies(folder)
    calls = {}
    cases = {}
    summary = []
    for name, group in groupby(rows(folder / "events.jsonl"), key=lambda e: e["run"]):
        tag, m = name.split("-")
        log = list(group)
        old_case = prior.cases[tag]
        if tag not in cases:
            prompts = read(root / "inputs" / (tag + ".json"))["prompts"]
            earlier = old_case["calls"]
            checked(
                all(
                    prompts["D"] == prior.calls[n]["prompt"]
                    for n in earlier["O"]
                    if prior.calls[n]["action"] == "work"
                )
            )
            cases[tag] = dict(
                id=tag,
                request=old_case["request"],
                sources=old_case["sources"],
                stream=old_case.get("stream", False),
                calls={},
                earlier={k: earlier[k] for k in ("O", "W", "W2")},
                process=reviews[tag],
                answers={k: old_case["answers"][k] for k in ("O", "W", "W2")},
                reference=old_case["reference"],
                comments=[],
                grades={k: [] for k in METHODS},
                historical=scores["historical"][tag],
                **compare(root, tag, old_case, prior, prompts),
            )
        c = cases[tag]
        checked(m in "DINX" and m not in c["calls"])
        c["calls"][m] = []
        c["answers"][m] = done["results"][name]
        for i, event in enumerate(log[:-1]):
            call = recorded(event, tag, m, next(physical))
            n = call["number"]
            checked(n == len(calls) + 1 and call["prompt"] == prompts[m])
            last = i == len(log) - 2
            call.update(error=event.get("error"), effect=log[-1] if last else None)
            if not last:
                checked(call["status"] == "length" and log[i + 1]["prompt"] == call["prompt"])
            calls[n] = call
            c["calls"][m].append(n)
        checked(c["calls"][m] and log[-1].get("text") == c["answers"][m])
    checked(len(cases) == 12 and len(calls) == done["count"] and next(physical, None) is None)
    for tag, c in cases.items():
        checked(set(c["calls"]) == set("DINX"))
        for i in "12":
            key = tag + "-" + i
            packet = read(root / "blind" / (key + ".json"))
            checked(all(packet[k] == c[k] for k in ("request", "sources", "reference")))
            c["comments"].append(judges[key]["reference"])
            for m in METHODS:
                label = keys[key][m]
                checked(packet["answers"][label] == c["answers"][m])
                c["grades"][m].append(judges[key]["answers"][label])
        votes = {m: "".join(x["mark"] for x in c["grades"][m]) for m in METHODS}
        checked(votes == scores["votes"][tag])
        first = min(nums[0] for nums in c["calls"].values())
        located = [f for f in c["findings"] if f["locations"]]
        lost = sum(all("D" not in m["seen"] for m in f["locations"]) for f in located)
        summary.append(dict(id=tag, first=first, located=len(located), lost=lost, grades=votes))
    checked(sum(c["located"] for c in summary) == 200 and sum(c["lost"] for c in summary) == 33)
    totals = {}
    for key in ("primary", "limited"):
        totals[key] = {}
        for metric, good in (("complete", "P"), ("substance", "PT")):
            totals[key][metric] = {
                m: sum(
                    bool(c["answers"][m])
                    and (key == "primary" or tag + "-" + m not in scores["over"])
                    and all(g["mark"] in good for g in c["grades"][m])
                    for tag, c in cases.items()
                )
                for m in METHODS
            }
            checked(totals[key][metric] == scores[key][metric]["totals"])
    public = [
        {k: call[k] for k in ("number", "case", "method", "status")} for call in calls.values()
    ]
    seals(root)
    return SimpleNamespace(
        calls=calls,
        cases=cases,
        summary=dict(
            kind="handoff",
            calls=public,
            cases=summary,
            totals=totals,
            over=scores["over"],
            valid=scores["valid"],
            advance=scores["advance"],
            identical=scores["identical"],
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
        n: (serve.ROOT / n).read_text()
        for n in ["myrmia/content_findings.py", "plans/content-evaluation/handoff.py"]
    }
    return viewer(data, events, sources, review, feedback, port, model)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--port", type=int, default=47877)
    args = parser.parse_args()
    server(args.root, args.port, args.root / "feedback").serve_forever()
