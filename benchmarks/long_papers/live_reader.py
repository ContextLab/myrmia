"""Replay the stopped allocation study, keeping the QASPER inputs private."""

import json
import os

from benchmarks import guided
from benchmarks.field_return import report

from . import followup, study
from .reader import checked

PLAN = study.ALLOCATION
PUBLIC = PLAN.plan.parent.parent / "live-planning"
ROOT = PLAN.series.parent
PAGE = ROOT / "walkthrough.html"


def observations(root=ROOT):
    proof = json.loads((PUBLIC / "proof.json").read_bytes())
    for path, digest in proof.items():
        checked(root / path, digest)
    cases = followup.observations(root, plan=PLAN, public=PUBLIC)
    for key, case in cases.items():
        if case.get("status") == "quarantined":
            name = f"series/{key}/failure.json"
            fault = checked(root / name, proof[name])
            case["stop"] = {k: fault[k] for k in ("phase", "error", "started")}
    return cases


def render(records):
    # Leave the byte-pinned A/B/D reader intact. Replace its fixed route legend
    # only in the script, after the escaped record body.
    page = followup.render(records)
    head, script = page.rsplit("const arms = ", 1)
    legend, rest = script.split("\n", 1)
    assert json.dumps(followup.ARMS["B"]) in legend
    labels = {"A": "Default Myrmia", "P": "Protected planning", "D": "Direct Qwen"}
    return guided.present(head + "const arms = " + json.dumps(labels) + ";\n" + rest)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable verification")
    os.umask(0o077)
    records = observations()
    page = render(records)
    assert report.record(page) == records
    PAGE.write_text(page)
    print(PAGE)
