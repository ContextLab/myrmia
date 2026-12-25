"""Build a local walkthrough from completed, separately scored QASPER trials."""

import hashlib
import json
from pathlib import Path
from statistics import mean
import sys

from examples.content.audit import require
from examples.content.record import MODEL, read_events


def results(rows, mode):
    runs = [r[mode] for r in rows]
    paragraphs = [p for run in runs for p in run["delivery"] if p["ids"]]
    return dict(
        completed=sum(r["audit"]["finished"] for r in runs),
        malformed=sum(r["malformed"] for r in runs),
        no_support=sum(not r["delivery"] for r in runs),
        unmapped=sum(r["unmapped"] for r in runs),
        seen=sum(p["seen"] for p in paragraphs),
        mapped=len(paragraphs),
        calls=sum(r["calls"] for r in runs),
        max_input=max(r["max_input"] for r in runs),
        **{
            scope: {
                metric: mean(r[scope][metric] for r in runs) for metric in ("answer", "evidence")
            }
            for scope in ("full", "text")
        },
    )


def describe(run):
    a, e = run["full"]["answer"], run["full"]["evidence"]
    return f"Answer {a:.3f} · Evidence {e:.3f}"


def attempt(folder, row, mode, hashes):
    name = mode + "-" + row["id"]
    run = row[mode]
    log = read_events(folder / (name + ".jsonl"))
    digest = hashlib.sha256(json.dumps(log, sort_keys=True).encode()).hexdigest()
    require(digest == run["recording"], "Recording changed")
    hashes[name] = digest

    def step(action, path=None):
        return next(
            (
                i
                for i, e in enumerate(log, 1)
                if e["action"] == action
                and not e.get("error")
                and (path is None or path == e.get("path"))
            ),
            None,
        )

    grade = describe(run)
    if not run["audit"]["finished"]:
        grade += " · Failed to finish"
    elif run["malformed"]:
        grade += " · Invalid answer format"
    return dict(
        name=name,
        label="4K" if mode == "relate" else "16K",
        grade=grade,
        request=1,
        read=step("gather"),
        task=step("task"),
        connect=step("connect"),
        checklist=step("checklist"),
        selected=step("ranges", "answer"),
        final=step("work") or step("failure"),
        answer=run["answer"] or "No completed answer",
        calls=run["calls"],
        tokens=run["tokens"],
        max_input=run["max_input"],
    )


def build(folder):
    rows = json.loads((folder / "scores.json").read_text())
    logs = folder / "recordings"
    hashes = {}
    items = []
    for row in rows:
        small, large = [attempt(logs, row, mode, hashes) for mode in ("relate", "single")]
        evidence = []
        for a, b in zip(row["relate"]["delivery"], row["single"]["delivery"], strict=True):
            require(a["text"] == b["text"] and a["ids"] == b["ids"], "Evidence changed")
            seen = " · ".join(
                label + (" complete" if rec["seen"] else " missing or partial")
                for rec, label in [(a, "4K"), (b, "16K")]
            )
            evidence.append(
                dict(name=", ".join(a["ids"]) or "Unmapped", text=a["text"], present=seen)
            )
        items.append(
            dict(
                group=f"Paper {row['id'][-2:]} · {row['ids']['tokens']:,} input tokens",
                title=row["title"],
                question=row["prompt"].split("\n\nReturn one JSON object")[0],
                note="Full input at 16K · " + large["grade"],
                attempts=[small, large],
                key="\n".join(row["references"]),
                evidence=evidence,
            )
        )
    stats = {mode: results(rows, mode) for mode in ("relate", "single")}
    print(json.dumps(stats, indent=2))
    small, large = stats.values()
    summary = (
        f"4K · {describe(small)}. 16K · {describe(large)}. "
        f"The smaller window delivered {small['seen']} of {small['mapped']} mapped supporting paragraphs in full with their IDs. "
        f"Replies rejected for formatting · {small['malformed']} at 4K and {large['malformed']} at 16K. "
        "Those zeros make it hard to compare answer quality."
    )
    method = (
        f"{len(rows)} QASPER training questions selected by ID and length. Each paper followed its question in one message. "
        "Each call had a 4,096- or 16,384-token context window. The first method alternated. Both began with 512 answer tokens. "
        "The smaller window could read repeatedly. The larger one got the full input at once. "
        "No one inspected or changed the runs while they were under way.\n\n"
        "The published evaluator scores overlap from 0 to 1. Answer F1 measures words shared with a reference. "
        "Evidence F1 compares the cited paragraphs with the annotated ones, including captions. "
        "These are averages over all questions. Invalid replies and failures score zero. "
        "Exact delivery counts each distinct annotated paragraph per question once. Partial text can suffice. "
        f"Unmapped paragraphs excluded from delivery totals · {small['unmapped']}. "
        f"Questions without supporting paragraphs · {small['no_support']}. "
        f"Calls at 4K and 16K · {small['calls']} and {large['calls']}. "
        "The model received no answer key. Scoring and review began after the batch ended."
    )
    result = dict(
        headline="Can Myrmia answer questions about whole papers?",
        model=MODEL,
        summary=summary,
        method=method,
        relationships=items,
        recordings=hashes,
    )
    (logs / "paper-report.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    build(Path(sys.argv[1]))
