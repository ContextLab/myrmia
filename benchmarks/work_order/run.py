"""Freeze, run once, then reconcile first-draft calls on the pinned local service."""

from contextlib import contextmanager
import os
from pathlib import Path
import sys

from myrmia import admission
from benchmarks import intent, name_trial, queued_trial as trial, group_review as service
from benchmarks.single_return import gate
from .capture import capture, controls
from .protocol import ROOT, decode, proposed

BASE = Path(".benchmarks/work-order")
OUT = BASE / "attempt"
PACKET = BASE / "questions"
LOCK = BASE / "revision.json"


def read(path):
    return decode(path.read_bytes())


def questions(base):
    groups = []
    for author, hashes in read(ROOT / "hashes.json").items():
        raw = (base / (author + ".json")).read_bytes()
        assert trial.digest(raw) == hashes["questions"]
        group = decode(raw)
        assert len(group) == 12 and {q["id"] for q in group} == {
            f"{author}{i:02}" for i in range(1, 13)
        }
        assert all(
            set(q) == {"id", "goal", "files"} and q["goal"].strip() and isinstance(q["files"], dict)
            for q in group
        )
        groups.append(sorted(group, key=lambda q: q["id"]))
    cases = [
        q
        for i, pair in enumerate(zip(*groups, strict=True))
        for q in (pair[::-1] if i % 2 else pair)
    ]
    assert len({q["goal"] for q in cases}) == 24
    return cases


def schedule(rows):
    tasks = {}
    next_order = {"a": "AB", "b": "BA"}
    for item in rows:
        if item["state"] == "draft":
            name = item["case"]["id"]
            pairs = dict(A=item["first"], B=proposed(item["first"]))
            order = next_order[name[0]]
            next_order[name[0]] = order[::-1]
            for mode in order:
                tasks[name + mode] = pairs[mode]
    return tasks


def revision():
    head = trial.command("git", "rev-parse", "HEAD")
    intent.clean(head)
    return dict(head=head, python=sys.version)


def register():
    lock = read(LOCK)
    assert revision() == lock
    controls()
    rows = [capture(c) for c in questions(PACKET)]
    calls = schedule(rows)
    files = trial.command(
        "git", "ls-files", "myrmia", "benchmarks", "tests", "plans/allocation/work-order"
    ).splitlines()
    files.extend(str(p) for p in (LOCK, PACKET / "a.json", PACKET / "b.json"))
    inputs = {
        f: trial.digest(Path(f).read_bytes()) for f in files if f.endswith((".py", ".md", ".json"))
    }
    assert all(
        str(p) in inputs
        for root in ("myrmia", "benchmarks", "tests")
        for p in Path(root).rglob("*.py")
    )
    assert 0 < len(calls) <= 48 and all(
        len(service.encoded(b)) + 1800 + 4096 < 262144 for b in calls.values()
    )
    return dict(
        **lock,
        inputs=inputs,
        order=list(calls),
        rows=rows,
        calls=calls,
        seconds=1800,
        wire={n: trial.digest(service.encoded(b)) for n, b in calls.items()},
    )


@contextmanager
def admit(name, *, base=BASE, out=None):
    # Never use the fixture's isolated HOME to bypass the account-wide lease.
    import pwd

    assert Path.home().resolve() == Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
    status = gate.resources(base)
    trial.save((out or OUT) / (name + "-resources.json"), status)
    gate.validate(status, before=True)
    with admission.Capacity().lease(trial.ENDPOINT, 0.02, lambda: False):
        yield


def confirm_resources(freeze, *, base=BASE, out=OUT):
    initial = read(out / "before.json")
    labels = (["preload"] if not initial["active"] else []) + freeze["order"]
    for name in labels:
        gate.validate(read(out / (name + "-resources.json")), before=True)
    gate.validate(read(base / "after.json"), before=False)


def reconcile():
    freeze, replies = name_trial.verified(
        OUT, register=register, verifier=True, include_elapsed=True
    )
    confirm_resources(freeze)
    return dict(
        freeze=freeze,
        replies=replies,
        elapsed=read(OUT / "complete.json")["elapsed"],
        preload=not read(OUT / "before.json")["active"],
    )


def main(action):
    os.umask(0o077)
    if action == "lock":
        trial.save(LOCK, revision())
    elif action == "freeze":
        record = register()
        OUT.mkdir(mode=0o700)
        trial.save(OUT / "freeze.json", record)
        print(len(record["calls"]), "planned sends")
    elif action == "run":
        name_trial.run(OUT, register=register, verifier=True, admit=admit)
        status = gate.resources(BASE)
        trial.save(BASE / "after.json", status)
        gate.validate(status, before=False)
    elif action == "export":
        trial.save(BASE / "verified.json", reconcile())
    else:
        raise ValueError("Expected lock, freeze, run or export")


if __name__ == "__main__":
    assert len(sys.argv) == 2
    main(sys.argv[1])
