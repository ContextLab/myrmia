"""Rank product fixes from three weeks of synthetic notes app feedback."""

from collections import Counter
import re
import tempfile
import time
from pathlib import Path

from . import documents
from .runs import create_run_tree
from .store import new_id
from .workers import register_scripted_responder

TITLE = "Feedback triage"
GOAL = "Which problem in our notes app affects the most users? Rank fixes by users affected."
# Each row represents a distinct cohort, with one representative quote.
FEEDBACK = {
    "R1": (18, "My phone still shows yesterday’s notes."),
    "T1": (9, "Looking up a phrase returns nothing."),
    "R2": (8, "Typing the exact title gives zero results."),
    "T2": (16, "Changes on desktop never reach my phone."),
    "R3": (7, "The PDF I downloaded is blank."),
    "T3": (8, "The downloaded PDF has no pages."),
    "R4": (12, "My tablet never receives edits from my laptop."),
    "T4": (9, "My exact title returns unrelated results."),
    "R5": (10, "I cannot find notes by keyword anymore."),
    "T5": (4, "My CSV download has no rows."),
    "R6": (5, "The saved CSV is empty."),
    "T6": (14, "My devices show different drafts."),
}
FIXES = {"sync": "Fix sync", "search": "Improve search", "export": "Repair exports"}
# Separate answer keys. A failed comparison can include expected text in repair feedback.
CHANNELS = {
    "reviews": ("app reviews", "R", "R1=sync, R2=search, R3=export, R4=sync, R5=search, R6=export"),
    "tickets": (
        "support tickets",
        "T",
        "T1=search, T2=sync, T3=export, T4=search, T5=export, T6=sync",
    ),
}
EXPECTED = """Top priority: Fix sync (60 of 120 users)
1. Fix sync: 60 users (50%)
2. Improve search: 36 users (30%)
3. Repair exports: 24 users (20%)
"""


def weekly_report(week):
    entries = []
    for key, (count, quote) in list(FEEDBACK.items())[4 * (week - 1) : 4 * week]:
        channel = "App reviews" if key.startswith("R") else "Support tickets"
        entries.append(
            f"Notes app / week {week} / {channel} / cohort {key}\n"
            "Status: open. Assigned to product triage for the next release planning meeting.\n"
            "Source: English-language feedback collected after the latest app update.\n"
            "Counting method: one report per account, grouped by primary complaint. "
            "Repeat submissions and follow-up replies were removed across both channels. "
            "Each user appears in only one cohort across all three weeks.\n"
            "Privacy: account names, device IDs and contact information removed.\n"
            "Cohort ID | Affected users | Representative comment\n"
            f"{key} | {count} | {quote}"
        )
    return "\n\n".join(entries) + "\n"


def records(text):
    rows = re.findall(r"^([RT]\d+) \| (\d+) \| (.+[.?!])$", text, re.MULTILINE)
    return {key: (int(count), quote) for key, count, quote in rows}


def classify(quote):
    """Small offline substitute for the two model calls, specific to this fixture."""
    for pattern, label in (
        ("PDF|CSV|download", "export"),
        ("title|results|keyword|phrase", "search"),
        ("phone|devices|tablet", "sync"),
    ):
        if re.search(pattern, quote, re.I):
            return label
    raise ValueError(f"No rule for {quote}")


def rank(folder, rows):
    totals = Counter()
    for key in CHANNELS:
        (path,) = folder.glob(f"child-*__{key}-0.txt")
        for cohort, label in re.findall(r"([RT]\d+)=(\w+)", path.read_text()):
            totals[label] += rows[cohort][0]
    total = sum(totals.values())
    winner, count = totals.most_common(1)[0]
    lines = [f"Top priority: {FIXES[winner]} ({count} of {total} users)"]
    for i, (label, count) in enumerate(totals.most_common(), 1):
        lines.append(f"{i}. {FIXES[label]}: {count} users ({count / total:.0%})")
    return "\n".join(lines) + "\n"


def analyze(request):
    role = request.meta["task_id"].split(":")[-1]
    if role.startswith("doc-"):
        source = request.prompt.split("<source>\n", 1)[1].rsplit("\n</source>", 1)[0]
        return "\n".join(f"{k} | {n} | {q}" for k, (n, q) in records(source).items())

    folder = Path(request.workspace)
    (digest,) = folder.glob("child-*__doc-*.txt")
    rows = records(digest.read_text())
    if role in CHANNELS:
        prefix = CHANNELS[role][1]
        output = ", ".join(
            f"{key}={classify(quote)}"
            for key, (_, quote) in sorted(rows.items())
            if key.startswith(prefix)
        )
        filename = role + ".txt"
    else:
        output = rank(folder, rows)
        filename = "priorities.txt"
    (folder / filename).write_text(output)
    return output


def paced_analysis(request):
    time.sleep(1.4 if request.meta["direct"] else 2)
    return analyze(request)


register_scripted_responder("feedback-demo", analyze)
register_scripted_responder("feedback-live", paced_analysis)


def submit_feedback(store, *, paced=False, worker=None, max_calls=18):
    """Share a digest between two classifiers and verify a weighted ranking."""
    scripted = "feedback-live" if paced else "feedback-demo"
    with tempfile.TemporaryDirectory() as tmp, store.atomic():
        existing = store.get_worker(scripted)
        if existing and (existing["kind"], existing["model"]) != ("scripted", scripted):
            raise ValueError("Feedback demo worker ID is in use")
        store.upsert_worker(
            scripted, "scripted", "Python · feedback triage", model=scripted, est_cost_per_call=0
        )
        paths = []
        for week in range(1, 4):
            path = Path(tmp, f"week-{week}.txt")
            path.write_text(weekly_report(week))
            paths.append(str(path))
        plan = dict(
            root=dict(
                id="rank",
                title="Rank product fixes",
                goal=GOAL,
                worker=scripted,
                children=list(CHANNELS),
                expected=dict(name="priorities.txt", content=EXPECTED),
            ),
            tasks=[],
        )
        for key, (name, prefix, answer) in CHANNELS.items():
            plan["tasks"].append(
                dict(
                    id=key,
                    title=f"Classify {name}",
                    worker=worker or scripted,
                    goal=f"Classify only the six {name} ({prefix}1 through {prefix}6) by the "
                    "problem described. Choose one lowercase label per comment: sync (edits "
                    "across devices), search (finding notes), or export (saving files). "
                    "Output exactly one line in ID order, comma and space separated. "
                    f"Start directly with {prefix}1= and omit the filename and any header. "
                    "Format example for unrelated IDs: X1=search, X2=sync, X3=export",
                    expected=dict(name=key + ".txt", content=answer),
                )
            )
        plan, _ = documents.attach(
            plan,
            paths,
            store.get_worker(scripted),
            GOAL,
            None,
            tmp,
            TITLE,
            max_calls,
            documents.DocumentOptions(
                context=5500, section_bytes=2000, overlap_bytes=180, summary_bytes=850, fanout=2
            ),
        )
        return create_run_tree(
            store,
            GOAL,
            title=TITLE,
            plan=plan,
            run_id=new_id("feedback"),
            max_calls=max_calls,
            deadline_s=600,
        )
