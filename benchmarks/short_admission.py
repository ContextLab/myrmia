"""One recorded smoke failure. See plans/allocation/short-admission.md."""

from datetime import datetime
import json
import os
from pathlib import Path
import platform
import sys
import time

from . import short_observe as observer
from . import short_papers as study
from . import queued_trial as trial
from .intent import clean

ORIGINAL = "de844f5570bfc955bfcc50e1af97c6cb335359ad"
EXPIRES = datetime.fromisoformat("2026-12-22T06:12:33.057994-05:00").timestamp()
AMENDMENT = {
    "plans/allocation/short-admission.md",
    "benchmarks/short_admission.py",
    "tests/test_short_admission.py",
}
SMOKE = {
    "before.json": "aa80f7610674ddaf23910c7a9e2f742b288bbe42b613919bd68efe83521acb03",
    "freeze.json": "bcdd355b353e283bf3443ca257447610e5865b11b832f2792d3c4c319c2b9b7e",
    "load-attempt.json": "1a155a6630405e0f5a42a1f6ec862d91d229bf0c3ccf4138a197a4a9f6bee6d1",
    "ready.json": "d41e69820e28dac55b75a25401f9823b95bb9c390adce841ca9801b9cae62574",
    "smoke/client/attempt.json": "7a6388300ed8b8b60f8c627c1f647531c7ca9ce65063e180aecf2c561b70f063",
    "smoke/client/capture.json": "d2d959a943d82dcb0a5a1238b093924e7a9e50c260fa08847dd52f7cd2b02925",
    "smoke/direct/attempt.json": "ed0941b182caed4193cabc5f620899a21b909d445fd878e03ebfe32d457f1b37",
    "smoke/direct/capture.json": "f7370d8c107d74f378b06a239e81aafdb83d771fb46f2b7c92f9ee5a4ecc4f38",
}


def inspect_pair(direct, client):
    assert direct["payload"] == observer.direct_payload(observer.SMOKE)
    assert direct["flags"] == [[]] and direct["finish"] == "stop"
    assert (direct["calls"], direct["input"], direct["generated"], direct["usd"]) == (1, 91, 19, 0)
    assert client["error"] == "PromptError" and client["returned"] is None
    assert not client["delivered"] and client["answer"] is None and not client["flags"]
    assert (client["calls"], client["input"], client["generated"], client["usd"]) == (
        3,
        877,
        150,
        0,
    )
    trace = client["trace"]
    worker = trace["request"]["options"]["worker"]
    trial.accounting(trace, client["usage"], worker, observer.SMOKE, ordinary=True)
    replies = [e["data"] for e in trace["events"] if e["kind"] == "receive"]
    assert [r["role"]["kind"] for r in replies] == ["draft", "solve", "verify"]
    assert replies[1]["content"] == replies[2]["content"] == direct["reply"] == direct["answer"]
    assert trace["run"]["status"] == "failed" and trace["run"]["error"].startswith(
        "verifier verdict unclear"
    )
    assert study.qasper.prediction(None, "smoke", direct["reply"]) is None


def verify(root, folder):
    if not __debug__ or folder.resolve() != Path(".benchmarks/short-first").resolve():
        raise ValueError("Only the original observation is eligible")
    if (folder / "measured").exists() or trial.files(folder) != SMOKE:
        raise ValueError("Unexpected observation or already attempted")

    def read(name):
        return json.loads((folder / name).read_bytes())

    freeze = read("freeze.json")
    assert freeze["head"] == ORIGINAL and freeze["hashes"] == observer.source_hashes()
    assert freeze["runtime"] == sys.version and freeze["platform"] == platform.platform()
    assert freeze["data"] == {
        k: trial.digest(study.verified(root / k)) for k in (study.qasper.TRAIN, "evaluator.py")
    }
    selected = study.assignment(json.loads(study.verified(root / study.qasper.TRAIN)))
    assert [r for r, p in selected] == freeze["assigned"]
    trial.loaded(read("ready.json"))
    inspect_pair(read("smoke/direct/capture.json"), read("smoke/client/capture.json"))
    return selected


def setup(folder):
    info = observer.local.verify_service()
    trial.save(folder / "preflight.json", info)
    if not isinstance(info["active"], list):
        raise ValueError("Invalid active inventory")
    if not info["active"]:
        if time.time() < EXPIRES:
            raise ValueError("Unexpected unload before expiry")
        trial.save(folder / "reload.json", dict(utc=time.time()))
        trial.local("generate", dict(model=trial.MODEL, stream=False))
    trial.save(folder / "confirmed.json", observer.ready())


def main(root, folder):
    import myrmia

    if not __debug__:
        raise RuntimeError("Checks required")
    os.umask(0o077)
    assert Path(myrmia.__file__).resolve() == Path("myrmia/__init__.py").resolve()
    head = trial.command("git", "rev-parse", "HEAD")
    clean(head)
    assert head == trial.command("git", "rev-parse", "@{upstream}")
    assert (
        set(trial.command("git", "diff", "--name-only", ORIGINAL, head).splitlines()) == AMENDMENT
    )
    selected = verify(root, folder)
    trial.save(
        folder / "admission.json",
        dict(
            head=head,
            original=ORIGINAL,
            records=SMOKE,
            amendment={k: trial.digest(Path(k).read_bytes()) for k in AMENDMENT},
            utc=time.time(),
        ),
    )
    setup(folder)
    measured = folder / "measured"
    measured.mkdir()
    trial.save(measured / "start.json", dict(utc=time.time()))
    for i, (row, packet) in enumerate(selected):
        for arm in row["order"]:
            clean(head)
            observer.sample(measured / f"{i:02}-{arm}", arm, study.request(packet))
    clean(head)
    assert all(trial.digest((folder / k).read_bytes()) == v for k, v in SMOKE.items())
    trial.save(folder / "finished.json", dict(utc=time.time(), captures=trial.files(measured)))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
