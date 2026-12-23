"""One uncontrolled development batch, followed by offline receipt verification."""

import os
import pwd
from pathlib import Path
import sys
import time
from unittest.mock import patch

from myrmia import Client, admission, child_assignment
from benchmarks import name_trial, queued_trial as trial
from benchmarks.paired_recovery import rows
from benchmarks.single_return import gate
from benchmarks.work_order.run import admit, read, revision

ROOT = Path("plans/allocation/child-assignment")
BASE = Path(".benchmarks/child-assignment")
OUT = BASE / "attempt"
OPTIONS = dict(sole_model=True, max_calls=16, deadline="10m", plan=True)


def questions():
    cases = read(ROOT / "requests.json")
    assert len({q["id"] for q in cases}) == len(cases) == 7
    return cases


def register():
    return dict(
        **revision(),
        settings=OPTIONS,
        version=1,
        model=trial.MODEL,
        endpoint=trial.ENDPOINT,
        digest=trial.DIGEST,
        window=262144,
        inputs={
            str(p): trial.digest(p.read_bytes())
            for p in (ROOT / "README.md", ROOT / "requests.json")
        },
        order=[q["id"] for q in questions()],
    )


def resources():
    info = gate.resources(BASE)
    prefix = trial.digest(trial.ENDPOINT.encode()) + "."
    info["unresolved"] = info["unresolved"] or any(
        p.stat().st_size
        for p in admission.Capacity().directory.glob(prefix + "*")
        if p.name[len(prefix) :].isdecimal()
    )
    return info


def health(folder, phase, *, before):
    info = resources()
    trial.save(folder / (phase + ".json"), info)
    gate.validate(info, before=before)
    if phase != "initial":
        trial.loaded(info)
    return info


def verify_case(case, data):
    trace, worker = data["trace"], data["worker"]
    req = trace["request"]
    assert req["goal"] == case["prompt"] and req["origin"] == "ask" and not trace["files"]
    opts = req["options"]
    assert all(opts[k] == v for k, v in OPTIONS.items())
    assert opts["queue_only"] and opts["format"] == "auto" and opts["worker"] == worker
    assert opts.get("child_assignment") == 1 and not any(
        opts.get(k)
        for k in ("check", "has_project", "allow_cloud", "confirm_delivery", "shared_pool")
    )
    count = gate.terminal(trace, data["usage"], worker, "auto")
    assert all(e["window"] == 262144 for e in rows(trace, "window"))
    first = data["first"]
    if trace["run"]:
        assert first["id"] == trace["run_id"] and first["status"] == trace["run"]["status"]
    else:
        assert first["status"] == "exception" and not data["files"]
    assert data["digests"] == {k: trial.digest(v.encode()) for k, v in data["files"].items()}
    spent = {e["attempt"] for e in trace["transport_turns"] if e["state"] == "spent"}
    attempts = {a["id"]: a for a in trace["attempts"]}
    for aid in spent:
        a = attempts[aid]
        assert a["finished_at"] and a["status"] in ("charged", "failed", "late")
        assert a["actual_cost"] == 0 and not a["unpriced"]
    pub = (trace["result_manifest"] or {}).get("publication")
    if pub and pub["current"]:
        assert pub["files"] == [f"artifacts/{pub['version']}/{k}" for k in data["files"]]
        if "manifest" in pub:
            assert pub["complete"] and pub["intact"]
            assert [f["path"] for f in pub["manifest"]] == list(data["files"])
            for f in pub["manifest"]:
                assert f["size"] == len(data["files"][f["path"]].encode())
                assert f["sha256"] == data["digests"][f["path"]]
    else:
        assert not data["files"]
    return count


def observe(folder, case):
    folder = folder.resolve()
    state = folder / "state"
    assert not state.exists()
    with Client(state) as client:
        worker = client.add_worker(trial.MODEL, endpoint=trial.ENDPOINT, reasoning="auto")
        started = time.monotonic()
        phase = "submit"
        try:
            with patch.object(child_assignment, "VERSION", 1):
                run = client.submit_prompt(case["prompt"], worker=worker, **OPTIONS)
            phase = "wait"
            run.wait(timeout=max(0, 660 - (time.monotonic() - started)), only=True)
            first = dict(status=run.status, id=run.id)
        except Exception as exc:
            first = dict(status="exception", phase=phase, error=type(exc).__name__, detail=str(exc))
            if phase != "submit" or not isinstance(exc, ValueError):
                trial.save(folder / "first.json", dict(first, seconds=time.monotonic() - started))
                # Do not reopen or retry uncertain work. Preserve available evidence.
                try:
                    trial.snapshot(client, folder, "interrupted", {})
                except Exception as error:
                    trial.save(
                        folder / "snapshot-error.json",
                        dict(error=type(error).__name__, detail=str(error)),
                    )
                raise
        first["seconds"] = time.monotonic() - started
        trial.save(folder / "first.json", first)
        trace, usage, files = trial.snapshot(client, folder, "initial", {})
        data = dict(
            worker=worker,
            first=first,
            trace=trace,
            usage=usage,
            files={k: v.decode() for k, v in files.items()},
            digests=read(folder / "initial-files.json"),
        )
        verify_case(case, data)
    with Client(state) as reopened:
        recovered = trial.snapshot(reopened, folder, "reopened", {})
        assert recovered == (trace, usage, files)
    trial.save(folder / "verified.json", data)
    return data


def run():
    if not __debug__:
        raise RuntimeError("Enable assertions.")
    assert Path.home().resolve() == Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
    os.umask(0o077)
    freeze = register()
    BASE.mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        raise FileExistsError("An attempt already exists")
    status = resources()
    gate.validate(status, before=True)
    OUT.mkdir()
    trial.save(OUT / "freeze.json", freeze)
    status = health(OUT, "initial", before=True)
    if not status["active"]:
        with admit("preload", base=BASE, out=OUT):
            name_trial.preload(OUT, time.monotonic() + 30)
    for case in questions():
        assert register() == freeze
        folder = OUT / case["id"]
        folder.mkdir()
        health(folder, "before", before=True)
        try:
            data = observe(folder, case)
        finally:
            health(folder, "after", before=False)
        print(case["id"], data["first"], len(data["usage"]["calls"]), flush=True)
    assert register() == freeze
    trial.save(
        OUT / "complete.json",
        {
            c["id"]: trial.digest((OUT / c["id"] / "verified.json").read_bytes())
            for c in questions()
        },
    )


if __name__ == "__main__":
    if sys.argv[1:] != ["run"]:
        raise SystemExit("Use run for a new one-shot attempt.")
    run()
