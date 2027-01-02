"""Walk each independent history, including calls served from an earlier recording."""

import argparse
from collections import Counter
import csv
from itertools import groupby
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import study
from claims import seals, segment, verify_reviews
from decision_scores import CASES, METHODS, report, eligible, conclusion, evidence
from revision import recorded
from study import bodies, checked, read, rows, serve


# After closure only. Never use this commentary on a different recording.
MATERIAL = "51cadbbe523495566334e899edd91d69710458e6140b5d010ad8f186833e8a71"
COMMENTS = {
    1770: (
        "The draft",
        "The answer says either shop will do. Search the exact prompt for “Start at Plover Press”. The writer already saw the correction.",
    ),
    1773: (
        "The plan",
        "After a cutoff, Qwen proposed five checks. The fifth asks whether the order is really optional. The user supplied no checklist.",
    ),
    1778: (
        "The correction",
        "Qwen found three exact phrases from the organizer’s update. Myrmia located them without needing a source number from the model.",
    ),
    1779: (
        "The rewrite",
        "The new slip correctly starts at Plover Press. The check limited to the draft’s own excerpts also fixed the error. This one request accounted for the full gain in required parts over the first draft.",
    ),
    1812: (
        "Without checks",
        "The grouped excerpts include the updated order. Qwen says either shop can come first and adds unsupported advice. Restoring a passage cannot ensure that Qwen will use it.",
    ),
    1429: (
        "The first draft",
        "Qwen credits Glinda with undoing the spell. The earlier ranking dropped Glinda’s request for Mombi to do it.",
    ),
    1432: (
        "The questions",
        "Qwen proposed six checks. Some ask about a different spell, or introduce a different person as the one being transformed.",
    ),
    1434: (
        "The wrong event",
        "The checker found words about the royal family of Ev. The question concerns Ozma’s own transformation. A real quotation can support an irrelevant claim.",
    ),
    1439: (
        "The rewrite",
        "The rewrite kept both errors. It credited Glinda in the first book and Ozma herself in the retelling. Neither attribution answers the question correctly.",
    ),
    1692: (
        "Both clues restored",
        "Find “I must ask Mombi” and “kind sorceress” in the prompt. Qwen saw both. It attributes the Wizard’s visit to the wrong book and still gives Glinda credit for the transformation.",
    ),
}
GUIDES = {"h3": [1770, 1773, 1778, 1779, 1812], "b3": [1429, 1432, 1434, 1439, 1692]}


def verified_inputs(root):
    """Verify all original physical bodies before identifying the reused calls."""
    wire = bodies(root / "study")
    previous = {}
    whole = {}
    for name, group in groupby(rows(root / "study/events.jsonl"), key=lambda e: e["run"]):
        t, m = name.split("-")
        log = list(group)
        if m in "UV":
            whole[t, m] = log
        for e in log:
            if "number" in e:
                previous[e["number"]] = (e, recorded(e, t, m, next(wire)))
    checked(next(wire, None) is None)
    return previous, whole


def describe(case, m, log, prior, current, transport, calls):
    tag = case["id"]
    ids = case["calls"][m] = []
    slots = [i for i, e in enumerate(log) if "reply" in e]
    case["initial"][m] = log[: slots[0]]
    refs = {e["path"]: e["ranges"] for e in log if e["action"] == "ranges"}
    for start, end in zip(slots, slots[1:] + [len(log)], strict=True):
        e = log[start]
        if m in "UV" or "old" in e:
            source = "previous"
            original, record = prior[e.get("old", e.get("number"))]
            checked(record["method"] == (m if m in "UV" else "G"))
        elif "shared" in e:
            source = "shared"
            original, record = current[e["shared"]]
            checked(record["method"] == {"D": "T", "R": "C"}[m])
        else:
            source = "new"
            checked(e["number"] == len(current) + 1)
            original, record = current[e["number"]] = (e, recorded(e, tag, m, next(transport)))

        def bare(item):
            return {k: v for k, v in item.items() if k not in ("run", "shared", "number", "old")}

        checked(bare(e) == bare(original) and record["case"] == tag)
        n = len(calls) + 1
        action = e["action"]
        path = e["path"]
        if action in ("work", "alternate", "checklist"):
            path = "collected" if action == "work" and "collected" in refs else "answer"
        ranges = refs.get(path, [])
        for ref in ranges:
            checked(segment(case, ref) in e["prompt"])
        retry = bool(
            end < len(log)
            and "error" in e
            and log[end]["limit"] > e["limit"]
            and all(e[k] == log[end][k] for k in ("action", "path", "prompt"))
        )
        calls[n] = dict(
            record,
            tag=tag,
            method=m,
            number=n,
            physical=record["number"],
            source=source,
            origin=record["method"],
            ranges=ranges,
            retry=retry,
            error=e.get("error"),
        )
        case["changes"][n] = log[start + 1 : end]
        ids.append(n)
        if any(row["action"] in ("delivery", "collect") for row in case["changes"][n]):
            case.setdefault("decision_step", {})[m] = n
    case["delivery"][m] = next((e for e in log if e["action"] in ("collect", "delivery")), None)
    answer = case["answers"][m]
    checked(
        [e["text"] for e in log if e["action"] == "result"] == ([] if answer is None else [answer])
    )
    appended = [e for e in log if e["action"] == "append"]
    checked(
        [e["kind"] for e in appended]
        == [s[0] for s in case["sources"]] + ["prompt"] + ["response"] * int(answer is not None)
    )
    if answer is not None:
        checked(appended[-1]["size"] == len(answer.encode()) and appended[-1] == log[-1])
    if m == "C":
        for draft, action in (("B", "work"), ("A", "alternate")):
            k = next(i for i in reversed(ids) if calls[i]["action"] == action)
            checked(calls[k]["text"].strip() == case["answers"][draft])
            case["calls"][draft] = [k]


def recording(root):
    old = root.parent / "claims"
    seals(root)
    seals(old)
    previous, whole = verified_inputs(old)
    transport = bodies(root / "study")
    archive = read(old / "study/done.json")["results"]
    done = read(root / "study/done.json")
    count = read(root / "counts.json")
    with (root / "votes.csv").open(newline="") as f:
        votes = list(csv.DictReader(f))
    table = {(row["case"], row["method"]): row for row in votes}
    scores = report(votes, count)
    checked(scores == read(root / "scores.json"))
    marks = read(root / "locked.json")
    order = read(root / "order.json")
    reviews = read(root / "inspections.json")
    cases, calls, current, audits = {}, {}, {}, {}
    events = groupby(rows(root / "study/events.jsonl"), key=lambda e: e["run"])
    for tag in CASES:
        case = read(root / "cases" / (tag + ".json"))
        checked(case == read(old / "cases" / (tag + ".json")))
        answers = {m: (archive if m in "UVBA" else done["results"])[tag + "-" + m] for m in METHODS}
        case.update(
            answers=answers,
            calls={},
            initial={},
            changes={},
            delivery={},
            comments=[],
            grades={m: [] for m in METHODS},
            reviews=[reviews[tag + "-" + i] for i in "12"],
        )
        cases[tag] = case
        logs = {}
        for _ in range(4):
            name, group = next(events)
            method = name[-1]
            checked(name == tag + "-" + method and method not in logs)
            logs[method] = list(group)
            describe(case, method, logs[method], previous, current, transport, calls)
        checked(set(logs) == set("TDCR"))
        for m in "UV":
            describe(case, m, whole[tag, m], previous, current, transport, calls)
        verify_reviews(root, case, order, marks, table)
        packet = read(root / "process" / (tag + ".json"))
        checked(
            packet["events"] == logs
            and all(packet[k] == case[k] for k in ("sources", "request", "answers"))
        )
        audit = audits[tag] = read(root / "evidence" / (tag + ".json"))
        checked(json.loads(json.dumps(evidence(logs))) == audit["quotes"])
        for m in "DC":
            audit[m] = dict(
                new=eligible(scores, tag, answers, logs, m),
                harm=eligible(scores, tag, answers, logs, m, loss=True),
            )
        case["evidence"] = audit
        case["goal"] = next((e["text"] for e in logs["C"] if e["action"] == "task"), None)
    checked(
        next(events, None) is None
        and next(transport, None) is None
        and len(current) == done["count"]
    )
    verdict = json.loads(json.dumps(conclusion(scores, audits, reviews)))
    checked(verdict == read(root / "conclusion.json"))
    published = sha256((root / "study/physical.jsonl").read_bytes()).hexdigest() == MATERIAL
    if published:
        for tag, ids in GUIDES.items():
            checked(all(calls[n]["case"] == tag for n in ids))
    summary = dict(
        guides=GUIDES if published else {},
        notes=COMMENTS if published else {},
        decisions=True,
        score=scores,
        decision=verdict,
        native=read(root / "native.json"),
        cases=[
            dict(id=t, stream=bool(c.get("stream")), calls=c["calls"]) for t, c in cases.items()
        ],
        calls=[
            {k: v[k] for k in ("case", "method", "number", "action", "path", "physical", "source")}
            for v in calls.values()
        ],
        activity=Counter(v["source"] for v in calls.values()),
    )
    return SimpleNamespace(calls=calls, cases=cases, summary=summary)


def server(root, port, feedback, model=None):
    data = recording(root.resolve())
    events = {f"call-{n}": [r] for n, r in data.calls.items()}
    for t, c in data.cases.items():
        events["start-" + t] = [dict(prompt=c["request"], sources=c["sources"])]
        events["case-" + t] = [
            {k: v for k, v in c.items() if k not in ("sources", "request", "changes")}
        ]
        for n, change in c["changes"].items():
            events[f"after-{n}"] = [change]
            events[f"ranges-{n}"] = [[segment(c, r) for r in data.calls[n]["ranges"]]]

    def review(call):
        case = data.cases[call["case"]]
        following = json.dumps(case["changes"][call["number"]], ensure_ascii=False).encode()
        return dict(
            changes=following[:8000].decode(errors="ignore"),
            omitted=len(following) > 8000,
            later=[r["summary"] for r in case["reviews"]],
        )

    sources = {
        n: (serve.ROOT / "myrmia" / (n + ".py")).read_text()
        for n in (
            "content_collected",
            "content_verified",
            "content_claims",
            "content_evidence",
            "content_navigator",
        )
    }
    reader = (serve.ROOT / "myrmia/content_reader.py").read_text()
    sources["content_reader._call"] = reader[
        reader.index("    def _call(") : reader.index("    def _reduce(")
    ]
    previous = study.HERE
    try:
        study.HERE = Path(__file__).resolve().parent / "drafts"
        return study.viewer(data, events, sources, review, feedback, port, model)
    finally:
        study.HERE = previous


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--port", default=47885, type=int)
    args = parser.parse_args()
    server(args.root.resolve(), args.port, args.root / "feedback").serve_forever()
