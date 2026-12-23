"""Apply the isolated three-route comparison to the frozen festival desk request."""

import json
import os
import sys

from . import paper_series as series, study
from .capacity_trial import read, require, trial
from .work_request import WorkRequest

ROOT = study.ROOT / ".benchmarks/festival"
PRODUCT = "1492ea273217e1def0ce5bde2aa9f10223a2bbe4"
CASE = WorkRequest(
    "festival", PRODUCT, "Festival", "Festival desk exercise", "Original visitor request"
)
assignment = CASE.assignment
prepare = CASE.prepare
walkthrough = CASE.walkthrough
report = CASE.report


def run():
    CASE.run(ROOT)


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
