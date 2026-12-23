"""Compare the current JSON rule with the original closed paper assignments offline."""

import hashlib
import json
from collections import Counter

from myrmia import document_format

from . import followup, live_reader, reader


def assess(label, source, data):
    t = data["trace"]
    goal = source["prompt"]
    assert goal == t["request"]["goal"]
    rule = document_format.recognize(goal)
    root = t["run"]["root_task_id"]

    def records(kind):
        return [
            json.loads(e["detail"])
            for e in t["run_events"]
            if e["task_id"] == root and e["type"] == kind
        ]

    def contents(send):
        return "\n".join(m["content"] for m in send["payload"]["messages"] if m.get("content"))

    sends = [e["data"] for e in t["events"] if e["kind"] == "send"]
    replies = {e["data"]["call"]: e["data"] for e in t["events"] if e["kind"] == "receive"}
    assert len(replies) == len(sends)
    result = {
        "case": label,
        "recognized": bool(rule),
        "calls": len(sends),
        "returned": data["returned"] is not None,
    }
    versions = records("artifact_version")
    if not versions:
        assert not records("check") and not records("artifact_published")
        return dict(result, form="no draft")
    [version] = versions
    [path] = version["files"]
    draft = data["drafts"][path]
    attempt = version["attempt"]
    [check] = records("check")
    assert check["attempt"] == attempt and check["files"] == [path]

    def turns(slot):
        return [
            (i, s)
            for i, s in enumerate(sends, 1)
            if s["role"].get("attempt") == slot and s["role"].get("task") == root
        ]

    number, writer = turns(attempt)[-1]
    reviews = turns(attempt + "-review")
    assert number < reviews[0][0] and reviews[-1][0] == len(sends)
    reply = replies[writer["call"]]
    assert reply["role"] == writer["role"] and reply["content"] == draft
    assert all("\nANSWER:\n" + draft + "\n" in contents(s) for _, s in reviews)
    child = next(
        json.loads(e["detail"])["attempt"]
        for e in reversed(t["run_events"])
        if e["task_id"] != root and e["type"] == "artifact_published"
    )
    summary = data["drafts"][f"versions/{child}/summary.txt"]

    def lines(send):
        return [line for line in contents(send).splitlines() if line.startswith("paper.txt:")]

    excerpts = lines(writer)
    assert summary.strip() and summary in contents(writer) and excerpts
    assert all(summary in contents(s) and lines(s) == excerpts for _, s in reviews)
    balance = writer["balance"]
    assert balance["held"] == 1 and balance["optional"] == t["balance"]["ceiling"] - number - 1
    error = document_format.problem(rule, draft) if rule else None
    if not rule:
        form = "unrecognized"
    elif not error:
        form = "conforming"
    elif "Missing required" in error:
        form = "missing fields"
    elif draft.strip().startswith("\x60\x60\x60"):
        form = "fenced"
    else:
        form = "other invalid"
    return dict(
        result,
        form=form,
        sha256=hashlib.sha256(draft.encode()).hexdigest(),
        writer=number,
        reviews=[i for i, _ in reviews],
        verdict=check["verdict"],
        optional=balance["optional"],
        rejected=bool(error),
        pair_fits_count=bool(error and balance["optional"] >= 1),
        goal_visible=[goal in contents(writer), all(goal in contents(s) for _, s in reviews)],
        same_child_summary=True,
        matching_source_lines=len(excerpts),
        child_heading=[
            "## child-" in contents(writer),
            all("## child-" in contents(s) for _, s in reviews),
        ],
    )


def audit():
    if not __debug__:
        raise RuntimeError("Enable assertions for archive checks")
    original = reader.observations()
    rows = [assess("original/0-A", original["source"], original["row"])]
    for name, cases in [
        ("followup", followup.observations()),
        ("allocation", live_reader.observations()),
    ]:
        for key, case in sorted(cases.items()):
            if case["arm"] != "D" and "data" in case:
                rows.append(assess(name + "/" + key, case["source"], case["data"]))
    drafts = [r for r in rows if "writer" in r]
    return {
        "forms": dict(Counter(r["form"] for r in rows)),
        "rejected": sum(r["rejected"] for r in drafts),
        "pair_fits_count": sum(r["pair_fits_count"] for r in drafts),
        "verdicts": dict(Counter(r["verdict"] for r in drafts)),
        "rows": rows,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, sort_keys=True))
