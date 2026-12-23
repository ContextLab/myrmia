"""Apply the isolated three-route comparison to the frozen festival desk request."""

import json
import os
import sys
from types import SimpleNamespace

from . import capacity_report, paper_series as series, study
from .capacity_trial import read, require, service, settings, trial

ROOT = study.ROOT / ".benchmarks/festival"
PUBLIC = study.ROOT / "plans/allocation/festival"
PRODUCT = "1492ea273217e1def0ce5bde2aa9f10223a2bbe4"
ORDER = "ADP"


def assignment():
    files = {
        name: (PUBLIC / name).read_bytes()
        for name in ("prompt.txt", "paper.txt", "key.md", "plan.md")
    }
    packet = SimpleNamespace(
        prompt=files["prompt.txt"].decode().removesuffix("\n"), text=files["paper.txt"].decode()
    )
    return dict(
        paper="festival",
        order=ORDER,
        model=trial.MODEL,
        digest=trial.DIGEST,
        product=PRODUCT,
        settings={k: settings(k) for k in ORDER},
        inputs={k: trial.digest(v) for k, v in files.items()},
    ), packet


def run():
    require(not trial.command("git", "status", "--porcelain"), "Use a clean checkout")
    require(trial.command("git", "rev-parse", "HEAD:myrmia") == PRODUCT, "Product changed")
    item = assignment()
    ROOT.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not ROOT.exists(), "Attempt exists")
    service.headroom(service.resources(ROOT.parent), loading=True)
    ROOT.mkdir(mode=0o700)
    series.execute(ROOT / "series", trial.command("git", "rev-parse", "HEAD"), [item])


def prepare(root):
    item = assignment()
    replayed = series.replay_assignments(root, [item])
    _, source = item
    results = replayed[0][2] if replayed else {}
    replies = {
        trial.digest(answer.encode()): answer
        for _, answer in results.values()
        if answer is not None
    }
    packet = dict(
        prompt=source.prompt,
        attachment=source.text,
        key=(PUBLIC / "key.md").read_text(),
        replies=dict(sorted(replies.items())),
    )
    return results, packet


def walkthrough(root, results):
    """Use the existing step reader. Adapt only the script after the escaped recording."""
    _, source = assignment()
    grades = {k: dict(eligible=text is not None) for k, (_, text) in results.items()}
    html = capacity_report.reading(root / "0", source, results, grades, index=0)
    head, marker, script = html.rpartition("const arms = ")
    require(marker and "row.score.malformed" in script, "Missing paper template")
    start = script.index("row.score.malformed")
    end = script.index("\n  );", start)
    script = (
        script[:start]
        + """row.score.eligible
      ? "Eligible for independent review. See the festival report."
      : "No eligible reply. See the recorded outcome above.","""
        + script[end:]
    )
    for old, new in (
        ("QASPER training", "Festival desk exercise"),
        ('"Paper " + (Number(key.split("-")[0]) + 1)', '"Festival"'),
        ("Benchmark question and format", "Original visitor request"),
        ("Full paper", "Full packet"),
        ("The paper follows", "The packet follows"),
        ("including the paper", "including the packet"),
        ("No paper passage", "No packet passage"),
        ("Native scores and automatic checks", "Eligibility"),
        ("Recorded costs and scoring", "Recorded costs and eligibility"),
    ):
        require(old in script, "Changed template: " + old)
        script = script.replace(old, new)
    return head + marker + script


def report(root):
    results, packet = prepare(root)
    blind = root.parent / "blind.json"
    if not blind.exists():
        trial.save(blind, packet)
    require(read(blind) == packet, "Changed review copy")
    if results:
        (root.parent / "walkthrough.html").write_text(walkthrough(root, results))
    rows = {}
    for arm in ORDER:
        folder = root / "0" / arm
        if arm not in results:
            rows[arm] = dict(state="interrupted" if folder.exists() else "unstarted")
            continue
        info, answer = results[arm]
        entry = dict(
            info,
            state="closed",
            reply=None if answer is None else trial.digest(answer.encode()),
            seal=trial.digest((root / "0" / (arm + ".json")).read_bytes()),
        )
        if arm != "D":
            events = read(folder / "capture.json")["trace"]["events"]
            for kind in ("draft", "assignment"):
                entry[kind] = [
                    len((e["data"]["fields"] or {}).get("subtasks") or [])
                    for e in events
                    if e["kind"] == kind
                ]
        rows[arm] = entry
    stopped = (root / "stop.json").exists()
    return dict(
        commit=read(root / "freeze.json")["commit"],
        stopped=stopped,
        terminal=trial.digest((root / ("stop.json" if stopped else "complete.json")).read_bytes()),
        review=trial.digest(blind.read_bytes()),
        arms=rows,
    )


if __name__ == "__main__":
    os.umask(0o077)
    require(__debug__, "Enable verification")
    if sys.argv[1:] == ["run"]:
        run()
    elif sys.argv[1:] == ["report"]:
        print(json.dumps(report(ROOT / "series"), indent=2))
    else:
        raise SystemExit("Choose run or report")
