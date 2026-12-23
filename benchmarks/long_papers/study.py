"""Construct two isolated packages and freeze inputs without opening validation."""

import json
import subprocess
import sys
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


def papers(train):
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
    for order, (pid, qid, size, packet) in zip(permutations("ABD"), eligible[:6], strict=True):
        yield (
            {
                "paper": pid,
                "question": qid,
                "order": "".join(order),
                "bytes": size,
                "prompt": short.hashed(packet.prompt),
                "rendered": short.hashed(packet.text),
                "direct": short.hashed(short.request(packet)),
                "references": short.hashed(json.dumps(packet.references, sort_keys=True)),
            },
            packet,
        )


def tasks():
    return list(papers(json.loads(short.verified(DATA / qasper.TRAIN))))


def build(dest):
    """Apply the candidate only in a disposable import tree."""
    assert not subprocess.check_output(["git", "diff", BASE, "--", "myrmia"], cwd=ROOT)
    for arm in "AB":
        folder = dest / arm
        folder.mkdir(parents=True)
        for name in trial.command("git", "-C", ROOT, "ls-files", "myrmia").splitlines():
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ROOT / name).read_bytes())
    subprocess.run(
        ["git", "apply", "--no-index", str(HERE / "guidance.patch")], cwd=dest / "B", check=True
    )
    return packages(dest)


def packages(dest):
    a, b = (trial.files(dest / arm) for arm in "AB")
    assert a.keys() == b.keys()
    assert {p for p in a if a[p] != b[p]} == {
        "myrmia/submission.py",
        "myrmia/workers/openai_compat.py",
    }
    return {"A": a, "B": b}


def manifest():
    return {
        "base": BASE,
        "revision": trial.command("git", "rev-parse", "HEAD"),
        "python": sys.version,
        "plan": trial.digest(PLAN.read_bytes()),
        "patch": trial.digest((HERE / "guidance.patch").read_bytes()),
        "model": trial.MODEL,
        "digest": trial.DIGEST,
        "service": "0.40.25",
        "context": 262144,
        "seed": None,
        "endpoint": trial.ENDPOINT,
        "data": json.loads(short.MANIFEST.read_bytes())["hashes"],
        "assigned": [item for item, _ in tasks()],
    }
