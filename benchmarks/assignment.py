"""One uncontrolled development batch, followed by offline receipt verification."""

from contextlib import nullcontext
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


def resources(base=BASE):
    info = gate.resources(base)
    prefix = trial.digest(trial.ENDPOINT.encode()) + "."
    info["unresolved"] = info["unresolved"] or any(
        p.stat().st_size
        for p in admission.Capacity().directory.glob(prefix + "*")
        if p.name[len(prefix) :].isdecimal()
    )
    return info


def health(folder, phase, *, before, base=BASE):
    info = resources(base)
    trial.save(folder / (phase + ".json"), info)
    gate.validate(info, before=before)
    if phase != "initial":
        trial.loaded(info)
    return info


def verify_case(case, data):
    opts = data["trace"]["request"]["options"]
    assert opts.get("child_assignment") == 1 and not data["trace"]["files"]
    return verify_receipts(case, data)


def verify_receipts(case, data, *, level="auto", project=False):
    trace, worker = data["trace"], data["worker"]
    req = trace["request"]
    assert req["goal"] == case["prompt"] and req["origin"] == "ask"
    opts = req["options"]
    assert all(opts[k] == v for k, v in OPTIONS.items())
    assert opts["queue_only"] and opts["format"] == "auto" and opts["worker"] == worker
    assert bool(opts.get("has_project")) is project
    assert not any(opts.get(k) for k in ("check", "allow_cloud", "confirm_delivery", "shared_pool"))
    count = gate.terminal(trace, data["usage"], worker, level)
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


def capture(client, folder, phase, case, extra=None):
    trace, usage, files = trial.snapshot(client, folder, phase, {})
    originals, candidates = {}, {}
    for name, text in case.get("files", {}).items():
        raw = client.original(trace["id"], name)
        assert raw == text.encode()
        originals[name] = trial.digest(raw)
    report = trace["result_manifest"] or {}
    if pub := report.get("publication"):
        # Single replies can have no manifest. Check the version actually
        # reviewed, separately from the bytes the caller can download.
        run = client.run(trace["run_id"])
        [item] = [c for c in report["candidates"] if c["version"] == pub["version"]]
        assert item["task"] == pub["task"] == trace["run"]["root_task_id"]
        assert item["files"] == [f"versions/{pub['version']}/{k}" for k in files]
        for name, ref in zip(files, item["files"], strict=True):
            raw = run.file(ref).read_bytes()
            assert raw == files[name]
            candidates[name] = trial.digest(raw)
    evidence = dict(original_digests=originals, candidate_digests=candidates)
    if extra:
        evidence.update(extra(client, trace))
    trial.save(folder / f"{phase}-evidence.json", evidence)
    return trace, usage, files, evidence


def observe(
    folder,
    case,
    *,
    experiment=child_assignment,
    version=1,
    verify=verify_case,
    extra=None,
    level="auto",
    project=None,
):
    folder = folder.resolve()
    state = folder / "state"
    assert not state.exists()
    with Client(state) as client:
        worker = client.add_worker(trial.MODEL, endpoint=trial.ENDPOINT, reasoning=level)
        started = time.monotonic()
        phase = "submit"
        try:
            source = dict(project=project) if project else dict(files=case.get("files"))
            with patch.object(experiment, "VERSION", version) if experiment else nullcontext():
                run = client.submit_prompt(case["prompt"], worker=worker, **source, **OPTIONS)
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
        trace, usage, files, evidence = capture(client, folder, "initial", case, extra)
        data = dict(
            worker=worker,
            first=first,
            trace=trace,
            usage=usage,
            files={k: v.decode() for k, v in files.items()},
            digests=read(folder / "initial-files.json"),
            **evidence,
        )
        verify(case, data)
    with Client(state) as reopened:
        recovered = capture(reopened, folder, "reopened", case, extra)
        assert recovered == (trace, usage, files, evidence)
    for path in folder.glob("initial-*.json"):
        other = folder / path.name.replace("initial-", "reopened-", 1)
        assert path.read_bytes() == other.read_bytes()
    trial.save(folder / "verified.json", data)
    return data


def batch(base, out, registration, scheduled, execute):
    if not __debug__:
        raise RuntimeError("Enable assertions.")
    assert Path.home().resolve() == Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
    os.umask(0o077)
    if out.exists():
        raise FileExistsError("An attempt already exists")
    freeze = registration()
    cases = scheduled()
    assert list(cases) == freeze["order"]
    base.mkdir(parents=True, exist_ok=True)
    status = resources(base)
    gate.validate(status, before=True)
    out.mkdir()
    trial.save(out / "freeze.json", freeze)
    status = health(out, "initial", before=True, base=base)
    if not status["active"]:
        with admit("preload", base=base, out=out):
            name_trial.preload(out, time.monotonic() + 30)
    receipts = {}
    for key, case in cases.items():
        assert registration() == freeze == read(out / "freeze.json")
        folder = out / key
        folder.mkdir()
        health(folder, "before", before=True, base=base)
        try:
            data = execute(folder, case, key)
        finally:
            health(folder, "after", before=False, base=base)
        receipts[key] = trial.digest((folder / "verified.json").read_bytes())
        print(key, data["first"]["status"], len(data["usage"]["calls"]), flush=True)
    assert registration() == freeze == read(out / "freeze.json")
    assert receipts == {k: trial.digest((out / k / "verified.json").read_bytes()) for k in cases}
    trial.save(out / "complete.json", receipts)


def run():
    batch(
        BASE,
        OUT,
        register,
        lambda: {q["id"]: q for q in questions()},
        lambda folder, case, key: observe(folder, case),
    )


if __name__ == "__main__":
    if sys.argv[1:] != ["run"]:
        raise SystemExit("Use run for a new one-shot attempt.")
    run()
