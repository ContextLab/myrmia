"""One sealed planner action trial with two independent calls per request."""

from functools import partial
import os
from pathlib import Path
import sys
from benchmarks import name_trial, queued_trial as trial, group_review as service
from benchmarks.work_order import run as initial
from . import codec, probes

BASE = Path(".benchmarks/planner-action")
OUT = BASE / "attempt"
ROOT = Path("plans/allocation/planner-action")
read = initial.read


def questions():
    tasks = read(ROOT / "requests.json")
    assert [q["id"] for q in tasks] == ["c1", "c2", "c3", "c4"]
    return tasks


def capture():
    initial.controls()
    probes.exercise()
    rows = [initial.capture({k: v for k, v in q.items() if k != "expected"}) for q in questions()]
    assert all(row["state"] == "draft" and not row["imposed"] for row in rows)
    return rows


def schedule(rows):
    pairs = list(probes.scripted()) + [(r["case"]["id"], codec.paired(r)) for r in rows]
    calls = {}
    for i, (label, pair) in enumerate(pairs):
        assert pair["P"] == {k: v for k, v in pair["S"].items() if k != "response_format"}
        for arm in "SP" if i % 2 else "PS":
            calls[label + arm] = pair[arm]
    assert len(calls) == 22
    for b in calls.values():
        assert b["model"] == trial.MODEL and b["max_tokens"] == 1800 and b["temperature"] == 0
        assert b["reasoning_effort"] == "none" and b["stream"] is False
        assert len(service.encoded(b)) + 1800 + 4096 < 262144
    return calls


def register():
    revision = initial.revision()
    assert revision == read(BASE / "lock.json")
    rows = capture()
    calls = schedule(rows)
    return dict(
        **revision,
        rows=rows,
        calls=calls,
        order=list(calls),
        seconds=900,
        service=dict(
            endpoint=trial.ENDPOINT,
            digest=trial.DIGEST,
            version="0.40.25",
            window=262144,
            timeout=30,
        ),
        wire={n: trial.digest(service.encoded(b)) for n, b in calls.items()},
        inputs={
            str(p): trial.digest(p.read_bytes())
            for p in (ROOT / "README.md", ROOT / "requests.json")
        },
    )


def verify_batch(base, out, register):
    freeze, replies = name_trial.verified(
        out, register=register, verifier=True, include_elapsed=True
    )
    initial.confirm_resources(freeze, base=base, out=out)
    return dict(
        freeze=freeze,
        replies=replies,
        elapsed=read(out / "complete.json")["elapsed"],
        preload=not read(out / "before.json")["active"],
    )


def execute(action, base, out, register):
    if not __debug__:
        raise RuntimeError("Assertions required")
    os.umask(0o077)
    if action == "freeze":
        base.mkdir(mode=0o700)
        trial.save(base / "lock.json", initial.revision())
        record = register()
        out.mkdir(mode=0o700)
        trial.save(out / "freeze.json", record)
    elif action == "run":
        name_trial.run(
            out,
            register=register,
            verifier=True,
            seconds=900,
            admit=partial(initial.admit, base=base, out=out),
        )
        status = initial.gate.resources(base)
        trial.save(base / "after.json", status)
        initial.gate.validate(status, before=False)
    elif action == "export":
        trial.save(base / "verified.json", verify_batch(base, out, register))
    else:
        raise ValueError(action)


def reconcile():
    return verify_batch(BASE, OUT, register)


def main(action):
    execute(action, BASE, OUT, register)


if __name__ == "__main__":
    main(sys.argv[1])
