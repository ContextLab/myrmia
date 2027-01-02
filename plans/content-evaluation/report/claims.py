"""Serve a closed comparison of ordinary, restricted and reopened writing."""

import argparse
from collections import Counter
import csv
from hashlib import sha256
from itertools import groupby
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace

import study
from fresh import seals as common_seals
from revision import recorded
from study import bodies, checked, read, rows, serve
from myrmia.content_access import Range
from claim_scores import CASES, METHODS, report
from claim_trace import conclusion, eligible, passages
from claim_locations import inspect as locations


# These retrospective observations belong only to this exact recording.
RECORDING = "c416adf7f44402a2cbbcb95deacef49b60b85cf3c18cdcb5a11080ec7f11af17"
OZ = {
    394: "Qwen marked Glinda’s request to Mombi as direct evidence. The original resolves who could do the transformation.",
    409: "Here the retelling credits a kind sorceress. This is the second half of the comparison the user requested.",
    445: "Qwen saw both clues. It kept Mombi’s consent but dropped Glinda’s request. It confused Glinda undoing Jellia’s disguise with reversing the spell on Tip.",
    447: "The last comparison returned an empty list. The selection code broke ties by recency. The later chapter and file positions got priority.",
    448: "Neither phrase from the two readers reached the writer. It credited Glinda with the reversal, although she asked Mombi to do it. Both full-input attempts got this part right.",
    450: "Myrmia kept the first draft and its incorrect attribution. The earlier reader observations remained in the notebook.",
}


def seals(root):
    common_seals(root)
    subprocess.run(
        ["shasum", "-a", "256", "-c", root / "evidence.sha256"],
        check=True,
        cwd=serve.ROOT,
        stdout=subprocess.DEVNULL,
    )


def segment(c, ref):
    r = Range(**ref)
    entries = [*c["sources"], ["prompt", "User", c["request"]]]
    checked(1 <= r.ordinal <= len(entries))
    kind, name, body = entries[r.ordinal - 1]
    checked((kind, name[:96]) == (r.kind, r.name))
    checked(0 <= r.start < r.end <= len(body.encode()))
    return body.encode()[r.start : r.end].decode()


def describe(c, m, log, physical, calls):
    """One canonical link per real call. A replayed call keeps its original number."""
    tag = c["id"]
    slots = [i for i, e in enumerate(log) if "reply" in e]
    refs = {e["path"]: e["ranges"] for e in log if e["action"] == "ranges"}
    ids = []
    replayed = []
    split = next((i for i, e in enumerate(log) if e["action"] == "checking"), len(log))
    for start, stop in zip(slots, [*slots[1:], len(log)] if slots else [], strict=True):
        e = log[start]
        if "reused" in e:
            n = e["reused"]
            checked(
                m == "R" and start < split and calls[n]["case"] == tag and calls[n]["method"] == "G"
            )
            checked(calls[n]["prompt"] == e["prompt"] and calls[n]["text"] == e["reply"]["text"])
            replayed.append(n)
            continue
        call = recorded(e, tag, m, next(physical))
        n = call["number"]
        checked(n == len(calls) + 1)
        ids.append(n)
        after = log[start + 1 : stop]
        retry = (
            stop < len(log)
            and "error" in e
            and log[stop]["limit"] > e["limit"]
            and all(e[k] == log[stop][k] for k in ("action", "path", "prompt"))
        )
        key = "answer" if e["action"] in ("work", "alternate", "checklist") else e["path"]
        shown = refs.get(key, [])
        for r in shown:
            checked(Range(**r).label() + segment(c, r) in e["prompt"])
        for item in after:
            if item["action"] != "finding" or not item["result"]:
                continue
            checked(e["action"] == "investigate" and item["path"] == e["path"])
            for source in item["result"]["evidence"]:
                ref = source["ref"]
                checked(segment(c, ref) == source["quote"])
                with_context = dict(
                    ref,
                    start=ref["start"] - len(source["before"].encode()),
                    end=ref["end"] + len(source["after"].encode()),
                )
                checked(
                    segment(c, with_context) == source["before"] + source["quote"] + source["after"]
                )
                checked(
                    any(
                        r["ordinal"] == ref["ordinal"]
                        and r["key"] == ref["key"]
                        and r["start"] <= with_context["start"]
                        and r["end"] >= with_context["end"]
                        for r in shown
                    )
                )
        call.update(tag=tag, error=e.get("error"), retry=retry, ranges=shown)
        c["changes"][n] = after
        calls[n] = call
    checked(bool(ids) or m == "R")
    c["calls"][m] = ids
    c["initial"][m] = log[: slots[0]] if slots else log
    if m == "R":
        checked(replayed == c["shared"])
        if split == len(log):
            c["split"] = log[slots[-1] + 1 :] if slots else log
        else:
            c["split"] = log[split : next((i for i in slots if i > split), len(log))]
    if m == "G":
        c["shared"] = [log[i]["number"] for i in slots if i < split]
        c["goal"] = next((e["text"] for e in log if e["action"] == "task"), None)
    results = [e["text"] for e in log if e["action"] == "result"]
    checked(results == ([] if c["answers"][m] is None else [c["answers"][m]]))
    appended = [e for e in log if e["action"] == "append"]
    checked(
        [e["kind"] for e in appended]
        == [s[0] for s in c["sources"]] + ["prompt"] + ["response"] * len(results)
    )
    if results:
        checked(log[-1] == appended[-1] and log[-2]["action"] == "result")
        checked(appended[-1]["size"] == len(results[0].encode()))
        checked(appended[-1]["before"] == log[-2]["key"])
    else:
        checked(log[-1]["action"] == "failure")
    c["delivery"][m] = next((e for e in log if e["action"] == "delivery"), None)


def verify_delivery(c, calls, table):
    ids = c["calls"]
    shared = c["shared"]

    def finished(numbers, action):
        tries = [calls[n] for n in numbers if calls[n]["action"] == action]
        if not tries or tries[-1]["error"]:
            return None
        checked(tries[-1]["status"] == "stop" and bool(tries[-1]["text"].strip()))
        return tries[-1]["text"].strip()

    attempts = {m: ids[m] for m in "GUV"}
    attempts["R"] = shared + ids["R"]
    for m, action, excluded in (("B", "work", "alternate"), ("A", "alternate", "work")):
        attempts[m] = [n for n in shared if calls[n]["action"] not in (excluded, "questions")]
        checked(c["answers"][m] == finished(attempts[m], action))
    for m in "GR":
        end = c["delivery"][m]
        rewrite = finished(ids[m], "compose")
        checked((end is None and rewrite is None) or (end and end["fallback"] == (rewrite is None)))
        checked(c["answers"][m] == (rewrite if rewrite else c["answers"]["B"]))
    for m in "UV":
        checked(c["answers"][m] == finished(ids[m], "work"))
    for m, ns in attempts.items():
        checked(bool(int(table[c["id"], m]["over"])) == any(calls[n]["limit"] > 1024 for n in ns))


def verify_reviews(root, c, order, marks, table):
    t = c["id"]
    for i in "12":
        k = t + "-" + i
        packet = read(root / "blind" / (k + ".json"))
        checked(all(packet[key] == c[key] for key in ("request", "sources")))
        checked(c.setdefault("reference", packet["reference"]) == packet["reference"])
        c["comments"].append(marks[k]["reference"])
        for m, v in c["answers"].items():
            label = order[k][m]
            checked(packet["answers"][label] == v)
            c["grades"][m].append(marks[k]["answers"][label])
    for m, pair in c["grades"].items():
        row = table[t, m]
        checked(row["valid"] == "".join(str(int(marks[t + "-" + i]["valid"])) for i in "12"))
        checked(row["overall"] == "".join(v["mark"] for v in pair))
        checked(row["extra"] == "".join(str(int(v["extra"])) for v in pair))
        checked(
            row["parts"].split()
            == ["".join(p) for p in zip(*(v["parts"] for v in pair), strict=True)]
        )
        checked(int(row["bytes"]) == len((c["answers"][m] or "").encode()))
        delivery = c["delivery"].get(m)
        checked(bool(int(row["fallback"])) == bool(delivery and delivery["fallback"]))


def recording(root):
    seals(root)
    done = read(root / "study/done.json")
    counts = read(root / "counts.json")
    with (root / "votes.csv").open(newline="") as f:
        table = list(csv.DictReader(f))
    scores = report(table, counts)
    checked(scores == read(root / "scores.json"))
    marks = read(root / "locked.json")
    reviews = read(root / "inspections.json")
    order = read(root / "order.json")
    by_id = {(r["case"], r["method"]): r for r in table}
    physical = bodies(root / "study")
    calls = {}
    cases = {}
    totals = Counter()
    status = {m: Counter() for m in "GR"}
    for name, group in groupby(rows(root / "study/events.jsonl"), key=lambda r: r["run"]):
        t, m = name.split("-")
        if t not in cases:
            cases[t] = dict(
                **read(root / "cases" / (t + ".json")),
                calls={},
                changes={},
                initial={},
                delivery={},
                answers={i: done["results"][t + "-" + i] for i in METHODS},
                grades={i: [] for i in METHODS},
                comments=[],
                reviews=[reviews[t + "-" + i] for i in "12"],
            )
        c = cases[t]
        checked(m not in c["calls"])
        logs = list(group)
        describe(c, m, logs, physical, calls)
        if m in status:
            texts = [s[-1].encode() for s in c["sources"]] + [c["request"].encode()]
            for record in locations(logs, texts):
                calls[record["call"]].setdefault("later_locations", []).append(record)
            packet = read(root / "process" / (t + ".json"))
            checked(packet["events"][m] == logs)
            checked(all(packet[k] == c[k] for k in ("answers", "request", "sources")))
            for e in logs:
                if e["action"] == "finding":
                    status[m][e["status"]] += 1
                if e["action"] == "pack":
                    status[m]["included" if e["included"] else "omitted"] += 1
                if e["action"] == "delivery" and e["fallback"]:
                    status[m]["fallback"] += 1
    checked(tuple(cases) == CASES and len(calls) == done["count"] and next(physical, None) is None)
    audits = {}
    index = []
    for t, c in cases.items():
        checked(set(c["calls"]) == set("UVGR"))
        a = c["calls"]
        checked(calls[a["U"][0]]["sent"] == calls[a["V"][0]]["sent"])
        verify_delivery(c, calls, by_id)
        verify_reviews(root, c, order, marks, by_id)
        logs = read(root / "process" / (t + ".json"))["events"]
        audit = audits[t] = read(root / "evidence" / (t + ".json"))
        for m in "GR":
            checked(json.loads(json.dumps(passages(logs[m]))) == audit["quotes"][m])
        audit["eligible"] = eligible(t, scores, c["answers"], logs)
        audit["losses"] = eligible(t, scores, c["answers"], logs, loss=True)
        c["audit"] = audit
        c["marks"] = scores["primary"]["cases"][t] if "primary" in scores else None
        index.append(
            dict(
                id=t,
                first=a["G"][0],
                tokens=calls[a["U"][0]]["tokens"][0],
                stream=c.get("stream", False),
            )
        )
    outcome = conclusion(scores, audits, reviews)
    checked(outcome == read(root / "conclusion.json"))
    public = []
    empty_plans = []
    for tag, c in cases.items():
        for number in c["calls"]["G"]:
            if any(e["action"] == "plan" and not e["points"] for e in c["changes"][number]):
                empty_plans.append(number)
    for n, call in calls.items():
        totals[call["method"]] += 1
        totals["over"] += call["limit"] > 1024
        totals["cutoff"] += call["status"] == "length"
        totals["retries"] += call["retry"]
        totals["empty"] += not call["text"].strip()
        public.append(
            {k: call[k] for k in ("number", "case", "method", "action", "path", "status")}
        )
    seals(root)
    published = sha256((root / "study/physical.jsonl").read_bytes()).hexdigest() == RECORDING
    summary = dict(
        claims=True,
        oz_notes=OZ if published else {},
        empty_plans=empty_plans,
        rejections=[
            n
            for n, call in calls.items()
            if call["method"] == "G"
            and any(
                q["status"] == "invalid" and q["matches"] == 1 and q["named"] != q["original"]
                for q in call.get("later_locations", ())
            )
        ],
        rewrites=[
            n
            for n, call in calls.items()
            if call["method"] == "G" and call["action"] == "compose" and not call["error"]
        ],
        cases=index,
        calls=public,
        score=scores,
        decision=outcome,
        activity=totals,
        checks=status,
        native=read(root / "native.json"),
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
        for n in ("content_claims", "content_evidence", "content_navigator")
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
    parser.add_argument("--port", default=47884, type=int)
    args = parser.parse_args()
    server(args.root.resolve(), args.port, args.root / "feedback").serve_forever()
