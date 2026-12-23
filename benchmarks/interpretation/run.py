"""Single-use local measurement. The public product is never invoked on a live model."""

import os
import sys
from functools import partial
from pathlib import Path

from benchmarks import group_review as service
from benchmarks import name_trial
from benchmarks import queued_trial as trial
from benchmarks.planner_action.run import verify_batch
from benchmarks.work_order import run as initial
from myrmia import resources

from .protocol import body

ROOT = Path("plans/allocation/interpretation")
SOURCE = ROOT.parent / "attachment-intent"
PACKET = SOURCE / "garden.json"
KEY = ROOT / "key.json"
BASE = Path(".benchmarks/interpretation")
OUT = BASE / "attempt"
SECONDS = 1800
read = initial.read


def schedule(packet):
    inventory = {name: len(data.encode()) for name, data in packet["files"].items()}
    calls = {}
    for i, row in enumerate(packet["requests"], 1):
        for arm in "AB" if i % 2 else "BA":
            calls[f"{i:02}{arm}"] = body(arm, row["goal"], inventory, row.get("check"))
    return calls


def register():
    revision = initial.revision()
    assert revision == read(BASE / "lock.json")
    return manifest(revision)


def manifest(revision):
    """Regenerate the entire registered packet without reading a host-specific lock."""
    assert (
        trial.digest(PACKET.read_bytes())
        == "5d453e15f129190b9edf5e2421055affbc65c01173ae7444cff81176785327db"
    )
    packet = read(PACKET)
    keys = read(KEY)
    calls = schedule(packet)
    assert len(keys) == len(packet["requests"]) == 26 and len(calls) == 52
    assert resources.ATTACHED_DRAFT_LIMIT == 300
    for i, (key, row) in enumerate(zip(keys, packet["requests"], strict=True), 1):
        assert all(n in row["goal"] for n in key["now"])
        if i <= 10 or 21 <= i <= 23:
            assert key["now"] == [row["expected"]]
        else:
            assert row["expected"] is None
    assert all(len(service.encoded(b)) + b["max_tokens"] + 4096 < 262144 for b in calls.values())
    inputs = [PACKET, KEY, SOURCE / "garden-retained.json", ROOT / "plan.md", ROOT / "grading.md"]
    return dict(
        **revision,
        inputs={str(p): trial.digest(p.read_bytes()) for p in inputs},
        order=list(calls),
        calls=calls,
        wire={k: trial.digest(service.encoded(b)) for k, b in calls.items()},
        seconds=SECONDS,
        chat_limit=resources.ATTACHED_DRAFT_LIMIT,
        reading_limit=600,
        service={
            "endpoint": trial.ENDPOINT,
            "digest": trial.DIGEST,
            "version": "0.40.25",
            "window": 262144,
        },
    )


def export():
    """Only export verified public replies and settings. Keep host details private."""
    verified = verify_batch(BASE, OUT, register)
    # The recorded reply includes public content, usage, finish, model, timing
    # and the presence or absence of reasoning fields, never their contents.
    trial.save(BASE / "record.json", verified)
    from .grading import blind

    trial.save(BASE / "blind.json", blind(verified))


def main(action):
    if not __debug__:
        raise RuntimeError("Assertions required")
    os.umask(0o077)
    if action == "freeze":
        BASE.mkdir(mode=0o700)
        trial.save(BASE / "lock.json", initial.revision())
        OUT.mkdir(mode=0o700)
        trial.save(OUT / "freeze.json", register())
    elif action == "run":
        name_trial.run(
            OUT,
            register=register,
            verifier=True,
            seconds=SECONDS,
            admit=partial(initial.admit, base=BASE, out=OUT),
        )
        status = initial.gate.resources(BASE)
        trial.save(BASE / "after.json", status)
        initial.gate.validate(status, before=False)
    elif action == "export":
        export()
    else:
        raise ValueError(action)


if __name__ == "__main__":
    main(sys.argv[1])
