"""One series, one worker, one fresh profile and process per assignment."""

import json
import os
import subprocess
import sys
import time
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import intent
from benchmarks import queued_trial as trial
from benchmarks.single_return import gate

from . import study


def env(folder, packages, arm):
    home = folder / "home"
    home.mkdir()
    package = packages / ("B" if arm == "B" else "A")
    return {
        "HOME": str(home),
        "PATH": os.environ["PATH"],
        "PYTHONPATH": os.pathsep.join([str(package), str(study.ROOT)]),
        "MYRMIA_OPENJEV": "off",
        "PAPER_ARM": arm,
        "MYRMIA_STATE": str(home / "state"),
        "PYTHONNOUSERSITE": "1",
    }


def invoke(folder, packages, arm, *args):
    subprocess.run(
        [sys.executable, "-B", "-P", *args], cwd=folder, check=True, env=env(folder, packages, arm)
    )


def rehearse(plan=study.ORIGINAL):
    if plan.allocation:
        from .live import rehearse as exercise

        return exercise(plan)
    with TemporaryDirectory() as d:
        root = Path(d)
        packages = root / "copies"
        frozen = study.build(packages, plan)
        prompts = []
        for arm in "ABD":
            folder = root / arm
            folder.mkdir()
            invoke(folder, packages, arm, "-m", "tests.test_long_papers")
            if arm != "D":
                data = json.loads((folder / "capture.json").read_bytes())
                # The writer and checker see filenames scoped to the synthetic run.
                for event in data["trace"]["events"]:
                    if event["kind"] == "send":
                        for message in event["data"]["payload"]["messages"]:
                            message["content"] = message["content"].replace(
                                "child-" + data["trace"]["run_id"] + "__", "child-RUN__"
                            )
                prompts.append(
                    [e["data"]["payload"] for e in data["trace"]["events"] if e["kind"] == "send"]
                )
        changes = 0
        for a, b in zip(*prompts, strict=True):
            if a == b:
                continue
            x, y = [p.pop("messages") for p in (a, b)]
            assert a == b and len(x) == len(y) == 1
            prefix, marker, _ = x[0]["content"].partition("\n\nReply only MYRMIA ")
            assert marker and y[0]["content"].startswith(prefix + "\n\nFiles and notes")
            assert all(
                word in y[0]["content"][len(prefix) :]
                for word in ("normal reply", "list", "read", "notes", "note", "MYRMIA", "LOOKUP")
            )
            changes += 1
        assert changes == 6 and frozen == study.packages(packages)
        print(
            "Matched 5 readers, 1 merge, unchanged planning, writing, review and generation limits"
        )


def resources(folder, name, *, cold=False, locked=None):
    info = gate.resources(folder)
    if locked is not None:
        from .live import check_lanes

        info["idle_lanes"] = check_lanes(locked, folder)
    trial.save(folder / (name + ".json"), info)
    gate.validate(info, before=True)
    if not cold:
        trial.loaded(info)
    return info


def begin(folder):
    folder.mkdir(mode=0o700)
    trial.save(folder / "start.json", {"utc": time.time()})


def measure(case, packages, arm, index, plan, locked=None):
    resources(case, "before", locked=locked)
    flags = ["--followup"] if plan == study.FOLLOWUP else []
    if plan == study.PASSAGE_TRIAL:
        flags = ["--passage-trial"]
    elif plan.allocation:
        flags = ["--format-trial" if plan == study.FORMAT_TRIAL else "--allocation"]
    start = time.monotonic()
    try:
        invoke(case, packages, arm, "-m", "benchmarks.long_papers.observe", str(index), *flags)
    except BaseException as error:
        try:
            resources(case, "after", locked=locked)
        except Exception as after:
            raise error from after
        raise
    elapsed = time.monotonic() - start
    resources(case, "after", locked=locked)
    return elapsed


def series(plan=study.ORIGINAL):
    folder = plan.series
    study.check_base(plan)
    frozen = study.manifest(plan)
    intent.clean(frozen["revision"])
    subprocess.run([sys.executable, "-m", "benchmarks.long_papers.control"], check=True)
    folder.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    lane = nullcontext()
    if plan.allocation:
        from .live import service_lanes

        lane = service_lanes()
    # The child has a fresh home and takes its own ordinary service lease.
    with lane as locked:
        begin(folder)
        packages = folder / "packages"
        frozen["packages"] = study.build(packages, plan)
        trial.save(folder / "freeze.json", frozen)
        sweep(plan, frozen, locked)


def progress(*parts):
    try:
        print(*parts, flush=True)
    except OSError:
        pass  # The terminal record is independent of console availability.


def sweep(plan, frozen, locked=None):
    folder = plan.series
    packages = folder / "packages"
    order = [f"{i}-{arm}" for i, row in enumerate(frozen["assigned"]) for arm in row["order"]]
    digests = {}
    seals = {}
    allocation = plan.allocation

    def terminal():
        return {"closures": {key: seals[key] for key in digests}} if allocation else {}

    try:
        tasks = study.tasks(plan)
        assert frozen["assigned"] == [item for item, _ in tasks]
        info = resources(folder, "initial", cold=True, locked=locked)
        if not info["active"]:
            trial.save(folder / "load.json", {"utc": time.time()})
            trial.local("generate", {"model": trial.MODEL, "stream": False})
        resources(folder, "loaded", locked=locked)
        for name in order:
            index, arm = name.split("-")
            packet = tasks[int(index)][1]
            case = folder / name
            begin(case)
            progress("Starting", name)
            intent.clean(frozen["revision"])
            assert study.packages(packages, plan) == frozen["packages"]
            trial.save(case / "input.json", {"prompt": packet.prompt, "text": packet.text})
            elapsed = measure(case, packages, arm, index, plan, locked)
            intent.clean(frozen["revision"])
            assert study.packages(packages, plan) == frozen["packages"]
            raw = (case / "capture.json").read_bytes()
            calls = json.loads(raw)["calls"]
            digest = trial.digest(raw)
            closure = {"seconds": elapsed, "digest": digest}
            if allocation:
                from .live import closure_files

                closure["files"] = closure_files(case)
            trial.save(case / "closed.json", closure)
            if allocation:
                seals[name] = trial.digest((case / "closed.json").read_bytes())
            digests[name] = digest
            progress("Closed", name, calls, "calls", round(elapsed, 2), "s")
    except BaseException as exc:
        if len(digests) < len(order):
            current = order[len(digests)]
            trial.save(
                folder / "stop.json",
                {
                    **terminal(),
                    "case": current,
                    "error": type(exc).__name__,
                    "captures": digests,
                    "claimed": (folder / current / "worker-start.json").is_file(),
                },
            )
        else:
            trial.save(
                folder / "finished.json", {**terminal(), "captures": digests, "utc": time.time()}
            )
        raise
    trial.save(folder / "finished.json", {**terminal(), "captures": digests, "utc": time.time()})


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable verification")
    os.umask(0o077)
    plan = study.protocol(sys.argv[2:])
    if sys.argv[1:2] == ["rehearse"]:
        rehearse(plan)
    elif sys.argv[1:2] == ["series"]:
        series(plan)
    else:
        raise SystemExit("Choose rehearse or series")
