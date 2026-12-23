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
        (
            'if (d.trace.run?.error) literal(result, d.trace.run.error, "prompt");',
            """const cause = d.trace.run?.error || (!d.trace.run && named(d.trace.events, "error").at(-1)?.message);
    if (cause) literal(result, cause, "prompt");""",
        ),
        ('" free · "', '" unused · "'),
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


def diagnostic(root):
    """Inspect the excluded A capture. Never add it to the closed comparison."""
    terminal = "c256f36252d9e8f69f05cd79fac32fd71c00b57aeecc9bc08e6e7355653cfdee"
    require(trial.digest((root / "stop.json").read_bytes()) == terminal, "Different interruption")
    results, blind = prepare(root)
    require(not results and not blind["replies"], "Expected an empty comparison")
    case = root / "0"
    folder = case / "A"
    cap = series.cap
    cold = read(case / "cold.json")
    cap.check_snapshot(cold, False)
    for name in (case / "loaded.json", folder / "before.json", folder / "after.json"):
        cap.check_snapshot(read(name), True)
    _, source = assignment()
    summary, answer = cap.audit(folder, "A", source, cold["endpoint"])
    series.check_protocol(case, "A")
    require(
        answer is None and summary["status"] == "planning_stop" and not summary["flagged"],
        "Unexpected result",
    )
    trace = read(folder / "capture.json")["trace"]

    def rows(kind):
        return [e["data"] for e in trace["events"] if e["kind"] == kind]

    sends = rows("send")
    reads = rows("workspace")
    require(
        len(reads) + 1 == len(sends) == 11
        and source.prompt in sends[0]["payload"]["messages"][1]["content"],
        "Unexpected sequence",
    )
    pos = 0
    for reply, op, nxt in zip(rows("receive")[:-1], reads, sends[1:], strict=True):
        page = op["result"]
        end = page["next"]
        previous, msg = nxt["payload"]["messages"][-2:]
        require(
            op["command"] == reply["content"] == previous["content"]
            and previous["role"] == "assistant"
            and msg["role"] == "user"
            and json.loads(msg["content"].splitlines()[1]) == page
            and json.loads(op["command"].removeprefix("MYRMIA ")) == dict(read=0, offset=pos)
            and page
            == dict(
                id=0,
                path="paper.txt",
                start=pos,
                text=source.text.encode()[pos:end].decode(),
                next=pos + 1024,
            ),
            "Read not delivered",
        )
        pos = end
    require(
        json.loads(rows("receive")[-1]["content"].removeprefix("MYRMIA "))
        == dict(read=0, offset=pos),
        "Unexpected final request",
    )
    page = walkthrough(root, {"A": (summary, None)})
    head, marker, script = page.rpartition("const arms = ")
    require(marker and '"Festival"' in script, "Changed label")
    script = script.replace('"Festival"', '"Festival · Interrupted · Excluded"').replace(
        "Festival desk exercise", "Interrupted festival attempt · Excluded from comparison"
    )
    (root.parent / "diagnostic.html").write_text(head + marker + script)
    return dict(
        state="interrupted",
        terminal=terminal,
        completed_reads=len(reads),
        bytes_delivered=pos,
        bytes_total=len(source.text.encode()),
        stop=rows("error")[0]["message"],
        **summary,
    )


if __name__ == "__main__":
    os.umask(0o077)
    require(__debug__, "Enable verification")
    if sys.argv[1:] == ["run"]:
        run()
    elif sys.argv[1:] == ["diagnostic"]:
        print(json.dumps(diagnostic(ROOT / "series"), indent=2))
    elif sys.argv[1:] == ["report"]:
        print(json.dumps(report(ROOT / "series"), indent=2))
    else:
        raise SystemExit("Choose run, report or diagnostic")
