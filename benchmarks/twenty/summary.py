"""Recompute paired delivery, review and usage measures from the public records."""

from collections import Counter
from statistics import median

from observe import read
from report import ROOT

ARMS = ("direct", "reference", "candidate")


def route(run):
    if any(
        (e["data"].get("answer_checks") or {}).get("scope")
        for e in run["events"]
        if e["kind"] == "run / review_contract"
    ):
        return "scoped"
    if any(c["role"] == "integrate" for c in run["calls"]):
        return "document"
    return "ordinary"


def tally(cases, arm):
    rows = [c["runs"][arm] for c in cases]
    calls = [call for row in rows for call in row["calls"]]
    events = [event for row in rows for event in row["events"]]
    scoped = [
        e["data"]
        for e in events
        if e["kind"] == "run / review_contract"
        and (e["data"].get("answer_checks") or {}).get("scope")
    ]
    seconds = [r["first"]["seconds"] for r in rows]

    def count(key):
        return Counter(value for row in rows for value in row[key])

    return dict(
        outcomes=Counter(r["grade"] for r in rows),
        routes=Counter((route(r), r["grade"]) for r in rows) if arm != "direct" else {},
        per_start=Counter(len(r["calls"]) for r in rows),
        files=Counter(r["grade"] for c, r in zip(cases, rows, strict=True) if c["files"]),
        first=Counter(r["first"]["status"] for r in rows),
        messages=sum(len(c["payload"]["messages"]) for c in calls),
        roles=Counter(c["role"] for c in calls),
        finish=Counter(c["finish"] for c in calls),
        identity=Counter(c["identity"] for c in calls),
        users_with_files=sum(bool(c["files"]) for c in cases),
        reopened=sum(r["first"].get("text") in r["artifacts"] for r in rows),
        writers=count("writers"),
        checks=count("checks"),
        decisions=Counter(e["data"]["verdict"] for e in events if e["kind"] == "run / check"),
        scoped=len(scoped),
        repair_starts=sum(any(c["role"] == "repair" for c in r["calls"]) for r in rows),
        rechecked=sum(sum(c["role"] == "verify" for c in r["calls"]) > 1 for r in rows),
        dispositions=Counter(
            s
            for c in calls
            if c["role"] == "verify"
            for s in ["FIXED", "DISMISSED"]
            if "1 " + s in c["reply"]
        ),
        scoped_rechecks=sum(bool(c["failures"]) for c in scoped),
        skipped=sum(e["data"]["blank_lines"] for e in events if e["kind"] == "review_spacing"),
        stops_after_correct=sum(
            r["grade"] == "Absent" and r["writers"][-1:] == ["correct"] for r in rows
        ),
        seconds=round(sum(seconds), 2),
        median=round(median(seconds), 2),
        service_s=round(sum(c["elapsed"] or 0 for c in calls), 2),
        queue_s=round(sum(c.get("queue") or 0 for c in calls), 2),
        sent=len(calls),
        reported=sum(c["usage"] is not None for c in calls),
        inputs=sum((c["usage"] or {}).get("prompt_tokens", 0) for c in calls),
        generated=sum((c["usage"] or {}).get("completion_tokens", 0) for c in calls),
        visible=sum(c["visible_estimate"] or 0 for c in calls),
        remainder=sum(c["remainder_estimate"] or 0 for c in calls),
        cached=sum(
            (c["usage"] or {}).get("prompt_tokens_details", {}).get("cached_tokens", 0)
            for c in calls
        ),
        children=sum(bool(task["parent_id"]) for row in rows for task in row["tasks"]),
    )


def compare(cases):
    for arm in ARMS:
        print(arm, tally(cases, arm))
    for i, arm in enumerate(ARMS):
        for other in ARMS[i + 1 :]:
            pair = Counter(
                tuple(c["runs"][a]["grade"] == "Correct" for a in (arm, other)) for c in cases
            )
            print(arm, other, pair)
    for c in cases:
        print(c["id"], c["title"], *(c["runs"][a]["grade"] for a in ARMS))


if __name__ == "__main__":
    compare(read(ROOT / "observations.json")["cases"])
