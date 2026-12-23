"""Offline accounting for a second installation of the operator cohort."""

import json
import sys
from collections import Counter

from benchmarks.queued_trial import DIGEST, MODEL
from myrmia.shared_pool import command_summary

from . import flow, report
from .freeze import STUDY

ROOT = STUDY.parent / "attachment-delivery"
PAGE = ROOT / "walkthrough.html"
HEAD = "30b843f9a519fe4ded34f0a2e9a1af6b8a16e47e"


def check(data):
    meta = data["meta"]
    assert meta["commit"] == HEAD and meta["rehearsal"] is False
    assert meta["digest"] == DIGEST and meta["model"] == MODEL
    for key, row in data["rows"].items():
        case = data["cases"][int(key[1]) - 1]
        assert row["flow"] == flow.link(row, case)
    report.verify_study(data, study=ROOT)


def account(row):
    t, usage = row["trace"], row["usage"]
    counts = Counter()
    received = report.rows(t["events"], "receive")
    by_call = {r["call"]: r for r in received}
    for s, item in zip(row["steps"], row["flow"], strict=True):
        if not item["sent"]:
            continue
        reply = by_call[t["events"][s["span"][0]]["data"]["call"]]
        counts[item["node"] or reply["role"]["kind"]] += 1
    assert sum(counts.values()) == t["balance"]["dispatched"]
    published = flow.children(t, row["drafts"])
    commands = [v["call"] for v in published.values() if command_summary(row["drafts"][v["path"]])]
    usage_keys = (
        "input_tokens",
        "generated_tokens",
        "reasoning_tokens",
        "recorded_service_s",
        "estimated_usd",
    )
    return {
        "passed": row["passed"],
        "status": (t["run"] or t)["status"],
        "files": list(row["files"]),
        "calls": sum(counts.values()),
        "roles": dict(counts),
        "ceiling": t["balance"]["ceiling"],
        "uncommitted": t["balance"]["uncommitted"],
        "held": t["balance"]["held"],
        "caller_seconds": row["seconds"],
        "usage": {k: usage[k] for k in usage_keys},
        "windows": report.rows(t["events"], "window"),
        "intermediate_publications": len(published),
        "command_shaped": commands,
    }


def summarize(data):
    outcomes = {k: account(v) for k, v in data["rows"].items()}
    summary = {}
    for name, numbers in (
        ("files", "12345"),
        ("attachments", "23"),
        ("directories", "45"),
        ("inline", "1"),
        ("absent", "6"),
    ):
        group = [r["passed"] for k, r in outcomes.items() if k[1] in numbers]
        summary[name] = {"passed": sum(group), "attempts": len(group)}
    summary["paired_attachment"] = any(all(outcomes[o + n]["passed"] for o in "AB") for n in "23")
    summary["calls"] = sum(o["calls"] for o in outcomes.values())
    for field in ("input_tokens", "generated_tokens", "recorded_service_s", "estimated_usd"):
        summary[field] = sum(o["usage"][field] or 0 for o in outcomes.values())
    return {"total": summary, "outcomes": outcomes}


def replay(build=False):
    original = PAGE.read_text()
    data = report.record(original)
    check(data)
    html = report.render(data)
    result = summarize(data)
    file = ROOT / "summary.json"
    summary = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if build:
        PAGE.write_text(html)
        file.write_text(summary)
    else:
        assert original == html and file.read_text() == summary
    return data


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in ([], ["build"]):
        raise SystemExit("Use Python assertions. Optional argument: build")
    print(json.dumps(summarize(replay(bool(sys.argv[1:])))["total"], indent=2))
