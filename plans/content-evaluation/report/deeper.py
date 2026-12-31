"""Read the completed W/O/S comparison and its independent reviews on localhost."""

import argparse
from itertools import groupby
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace

from revision import walkthrough
from study import bodies, checked, read, rows, serve, viewer

CURRENT = ("W", "O", "S")
PRIOR = {"U": "W", "V": "W2", "B": "O"}
METHODS = (*CURRENT, *PRIOR)


def seals(root):
    names = "frozen rehearsal untouched replay packets locked process inspected scores coverage"
    earlier = root.parent / "revision"
    checked(not (root / ".launch-lock").exists() and (root / "standby/ended").is_file())
    checked((root / "standby/exitcode").read_text().strip() == "0")
    subprocess.run(
        [
            "shasum",
            "-a",
            "256",
            "-c",
            *(root / (name + ".sha256") for name in names.split()),
            earlier / "untouched.sha256",
            earlier / "keys.sha256",
        ],
        check=True,
        cwd=serve.ROOT,
        stdout=subprocess.DEVNULL,
    )


def trace(case, method, log, physical, calls, replay):
    """Connect every physical reading to the inputs and the next chronological call."""
    walkthrough(case, method, log, physical, calls)
    numbers = case["calls"][method]
    by_path = {}
    selections = {}
    for e in log:
        if e["action"] == "ranges":
            selections[e["path"]] = e
    for n in numbers:
        c = calls[n]
        if c["action"] == "gather":
            by_path.setdefault(c["path"], []).append(n)
    for n in numbers:
        c = calls[n]
        # Keep large raw event arrays in the case record, separate from question context.
        records = case["records"][str(n)] = c.pop("records")
        for e in records:
            if e["action"] == "reading" and e["path"] == c["path"]:
                c["decision"] = e
        if c["action"] == "gather":
            path = c["path"]
            c["ranges"] = selections[path]["ranges"]
            c["parent"] = by_path[path.rsplit(".", 1)[0]][-1] if "." in path else None
            c["children"] = []
            if c.get("decision", {}).get("split"):
                c["children"] = [by_path[path + "." + i][0] for i in "12"]
            c["observations"] = [e for e in records if e["action"] == "anchor"]
        if c["action"] == "work" and "answer" in selections:
            c["ranges"] = selections["answer"]["ranges"]
        c["retry"] = (
            n != numbers[-1]
            and calls[n + 1]["action"] == c["action"]
            and calls[n + 1]["path"] == c["path"]
            and calls[n + 1]["prompt"] == c["prompt"]
            and bool(c["error"])
        )
    if method in "OS":
        lineage = next((e["rows"] for e in log if e["action"] == "lineage"), [])
        links = selections.get("answer", {}).get("links", [])
        case["paths"][method] = dict(
            calls=by_path,
            lineage=lineage,
            links=links,
            redundant=replay["redundant"],
        )


def example(calls):
    """Limit the caption annotation to the recording whose facts it discusses."""
    lines = [
        "4–5. A gallery, with the frass box and the firework.",
        "8–9. Gallery into blotch, with the bramble sequence across the middle.",
        "A gallery and Gallery into blotch are trading places in their entirety.",
    ]
    for n in [245, 257, 260, 267, 275, 276]:
        r = calls[n]
        checked(r["case"] == "h2")
        shown = [x for x in lines if x in r["prompt"]]
        checked(shown == (lines[:2] if n == 260 else lines[2:] if n == 267 else lines))
        if n in (245, 275, 276):
            checked(r["action"] == "work" and "8–9" in r["text"] and "4–5" not in r["text"])
        r["page_lines"] = shown


def load(root):
    seals(root)
    old = root.parent / "revision"
    earlier = read(old / "study/done.json")["results"]
    done = read(root / "study/done.json")
    scores = read(root / "scores.json")
    judges = read(root / "locked.json")
    keys = read(root / "order.json")
    process = read(root / "inspected.json")
    checks = read(root / "observations.json")
    visibility = read(root / "coverage.json")
    physical = bodies(root / "study")
    cases = {}
    calls = {}
    for name, events in groupby(rows(root / "study/events.jsonl"), key=lambda e: e["run"]):
        tag, method = name.split("-")
        if tag not in cases:
            cases[tag] = dict(
                **read(old / "cases" / (tag + ".json")),
                calls={},
                records={},
                paths={},
                answers={
                    **{m: done["results"][tag + "-" + m] for m in CURRENT},
                    **{m: earlier[tag + "-" + original] for m, original in PRIOR.items()},
                },
                process=process[tag],
                comments=[],
                grades={m: [] for m in METHODS},
                coverage={m: visibility[tag + "-" + m] for m in "OS"},
            )
        c = cases[tag]
        checked(method in CURRENT and method not in c["calls"])
        trace(c, method, list(events), physical, calls, checks["runs"][name])
    checked(
        len(cases) == 12
        and len(calls) == done["count"] == checks["tally"]["calls"]
        and next(physical, None) is None
    )
    summary = []
    example(calls)
    coverage = {
        m: sum(
            x.get("visibility", {}).get("writer", {}).get("full", 0)
            for k, x in visibility.items()
            if k.endswith(m)
        )
        for m in "OS"
    }
    checked(
        all(
            sum(
                len(x.get("locations", {}).get("writer", {}))
                for k, x in visibility.items()
                if k.endswith(m)
            )
            == 112
            for m in "OS"
        )
    )
    matched = changed = 0
    for tag, c in cases.items():
        checked(set(c["calls"]) == set(CURRENT))
        for path, numbers in c["paths"]["O"]["calls"].items():
            first = calls[numbers[0]]
            second = calls[c["paths"]["S"]["calls"][path][0]]
            checked(first["sent"]["body"] == second["sent"]["body"])
            matched += 1
            changed += first["text"] != second["text"]
            for this, other in [(first, second), (second, first)]:
                this["repeat"] = dict(
                    number=other["number"], text=other["text"], status=other["status"]
                )
        for suffix in "12":
            key = tag + "-" + suffix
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
        counts = c["coverage"]["S"]["counts"]
        summary.append(
            dict(
                id=tag,
                first=min(nums[0] for nums in c["calls"].values()),
                grades=grades,
                splits=counts.get("splits", 0),
                children=counts["child_groups"],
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
            if k in ("number", "case", "method", "action", "path", "status", "children", "parent")
        }
        for call in calls.values()
    ]
    seals(root)
    return SimpleNamespace(
        calls=calls,
        cases=cases,
        summary=dict(
            kind="deeper",
            coverage=coverage,
            matched=matched,
            changed=changed,
            cases=summary,
            calls=public,
            totals=totals,
            valid=scores["valid"],
            over=scores["over"],
            advance=scores["advance"],
            limited={k: scores["limited"][k]["totals"] for k in totals},
        ),
    )


def attach_parts(root, data, events):
    """Optionally link a later retrospective audit, isolated from the original grades."""
    folder = root.parent / "retention"
    receipt = folder / "report.sha256"
    if not receipt.exists():
        return
    subprocess.run(
        ["shasum", "-a", "256", "-c", receipt],
        cwd=serve.ROOT,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    report = read(folder / "report.json")
    checked(report.keys() == data.cases.keys())
    for tag, item in report.items():
        case = data.cases[tag]
        checked(item["answers"] == {m: case["answers"][m] for m in "UVWBO"})
        checked(all(item["calls"][m] == case["calls"][m][-1] for m in "WO"))
        events["parts-" + tag] = [item]
    data.summary["parts"] = sorted(report)


def server(root, port, feedback, model=None):
    data = load(root)
    events = {f"call-{n}": [v] for n, v in data.calls.items()}
    events.update({f"case-{n}": [v] for n, v in data.cases.items()})
    attach_parts(root, data, events)

    def review(call):
        c = data.cases[call["case"]]
        return {k: c[k] for k in ("process", "grades", "comments")}

    sources = {
        n: (serve.ROOT / "myrmia" / (n + ".py")).read_text()
        for n in ("content_deeper", "content_navigator", "content_findings", "content_window")
    }
    return viewer(data, events, sources, review, feedback, port, model)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--port", type=int, default=47878)
    args = parser.parse_args()
    server(args.root, args.port, args.root / "feedback").serve_forever()
