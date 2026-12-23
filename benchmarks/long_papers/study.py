"""Construct two isolated packages and freeze inputs without opening validation."""

import json
import subprocess
import sys
from dataclasses import dataclass
from itertools import permutations
from pathlib import Path

from benchmarks import queued_trial as trial
from benchmarks import short_papers as short
from benchmarks.spending import qasper

BASE = "e515e3b4cfae224e26d5ae536cd0eda0c7a0f7ce"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / ".benchmarks/spending"
SERIES = ROOT / ".benchmarks/long-papers/series"
PLAN = ROOT / "plans/allocation/long-papers/plan.md"


@dataclass(frozen=True)
class Protocol:
    base: str
    series: Path
    plan: Path
    offset: int
    orders: tuple[str, ...]

    @property
    def allocation(self):
        return self in (ALLOCATION, FORMAT_TRIAL, PASSAGE_TRIAL)


ORIGINAL = Protocol(BASE, SERIES, PLAN, 0, tuple(map("".join, permutations("ABD"))))
FOLLOWUP = Protocol(
    "da74e8ba85625386d1f9f0d26d27d418138f0b99",
    ROOT / ".benchmarks/paper-followup/series",
    ROOT / "plans/allocation/paper-followup/plan.md",
    6,
    ("DAB", "ABD", "BDA", "DBA", "BAD", "ADB"),
)


ALLOCATION = Protocol(
    "be8d2e0c16720ea5f633242ead482ded99e9c76f",
    ROOT / ".benchmarks/live-planning/series",
    ROOT / "plans/allocation/paper-planning/live.md",
    12,
    ("DAP", "APD", "PDA", "DPA", "PAD", "ADP"),
)


FORMAT_TRIAL = Protocol(
    "9ee317880040d18faf1046eb229e0afa166e4039",
    ROOT / ".benchmarks/format-trial/series",
    ROOT / "plans/allocation/format-trial/plan.md",
    18,
    ALLOCATION.orders,
)


PASSAGE_TRIAL = Protocol(
    "a13f9f83b606ff898758b039c4b570418ac2fa01",
    ROOT / ".benchmarks/passage-trial/series",
    ROOT / "plans/allocation/passage-labels/live.md",
    24,
    ("DAL", "ALD", "LDA", "DLA", "LAD", "ADL"),
)


def protocol(args):
    if not args:
        return ORIGINAL
    if args == ["--followup"]:
        return FOLLOWUP
    if args == ["--allocation"]:
        return ALLOCATION
    if args == ["--format-trial"]:
        return FORMAT_TRIAL
    if args == ["--passage-trial"]:
        return PASSAGE_TRIAL
    raise SystemExit("Choose --followup, --allocation, --format-trial or --passage-trial")


def papers(train, plan=ORIGINAL):
    reserved = {row["paper"] for row, _ in short.assignment(train)}
    eligible = []
    for pid in sorted(train, key=qasper.rank)[12:]:
        if pid in reserved:
            continue
        paper = train[pid]
        item = min(paper["qas"], key=lambda q: qasper.rank(q["question_id"]))
        packet = qasper.render(paper, item["question"])
        size = len(packet.text.encode())
        if 46000 <= size <= 85000:
            eligible.append((pid, item["question_id"], size, packet))
    assert len(eligible) == 54
    chosen = eligible[plan.offset : plan.offset + 6]
    for order, (pid, qid, size, packet) in zip(plan.orders, chosen, strict=True):
        yield (
            {
                "paper": pid,
                "question": qid,
                "order": order,
                "bytes": size,
                "prompt": short.hashed(packet.prompt),
                "rendered": short.hashed(packet.text),
                "direct": short.hashed(short.request(packet)),
                "references": short.hashed(json.dumps(packet.references, sort_keys=True)),
            },
            packet,
        )


def tasks(plan=ORIGINAL):
    items = list(papers(json.loads(short.verified(DATA / qasper.TRAIN)), plan))
    if plan in (FORMAT_TRIAL, PASSAGE_TRIAL):
        from myrmia.document_format import recognize

        matches = [2, 4, 5] if plan == FORMAT_TRIAL else [1, 3, 4]
        assert [i for i, (_, packet) in enumerate(items) if recognize(packet.prompt)] == matches
    return items


def check_base(plan):
    assert not subprocess.check_output(["git", "diff", plan.base, "--", "myrmia"], cwd=ROOT)


def build(dest, plan=ORIGINAL):
    """Apply the candidate only in a disposable import tree."""
    check_base(plan)
    for arm in "A" if plan.allocation else "AB":
        folder = dest / arm
        folder.mkdir(parents=True)
        for name in trial.command("git", "-C", ROOT, "ls-files", "myrmia").splitlines():
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ROOT / name).read_bytes())
    if plan.allocation:
        return packages(dest, plan)
    subprocess.run(
        ["git", "apply", "--no-index", str(HERE / "guidance.patch")], cwd=dest / "B", check=True
    )
    return packages(dest)


def packages(dest, plan=ORIGINAL):
    if plan.allocation:
        assert list(dest.iterdir()) == [dest / "A"]
        return {"A": trial.files(dest / "A")}
    a, b = (trial.files(dest / arm) for arm in "AB")
    assert a.keys() == b.keys()
    assert {p for p in a if a[p] != b[p]} == {
        "myrmia/submission.py",
        "myrmia/workers/openai_compat.py",
    }
    return {"A": a, "B": b}


def manifest(plan=ORIGINAL):
    return {
        "base": plan.base,
        "revision": trial.command("git", "rev-parse", "HEAD"),
        "python": sys.version,
        "plan": trial.digest(plan.plan.read_bytes()),
        "patch": None if plan.allocation else trial.digest((HERE / "guidance.patch").read_bytes()),
        "model": trial.MODEL,
        "digest": trial.DIGEST,
        "service": "0.40.25",
        "context": 262144,
        "seed": None,
        "endpoint": trial.ENDPOINT,
        "data": json.loads(short.MANIFEST.read_bytes())["hashes"],
        "assigned": [item for item, _ in tasks(plan)],
    }
