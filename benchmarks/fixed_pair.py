"""Freeze and supervise two first-stop observations from a separate wheel interpreter."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from zipfile import ZipFile

from . import fixed_client as observer, intent, queued_trial as trial
from .fixed_audit import audit, views
from .spending.paper_transport import require

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "plans/stage-0/observations.json"
ORDER = ("figure", "tram")
OPTIONS = dict(model=trial.MODEL, endpoint=trial.ENDPOINT)


def load(path):
    return json.loads(path.read_bytes())


def inputs(base, case):
    expected = load(INDEX)["cases"][case]
    request = (base / "request.txt").read_bytes()
    info = observer.inventory(base / "input")
    entries = sorted((k, v["sha256"]) for k, v in info.items())
    require(
        trial.digest(request) == expected["request"]["sha256"]
        and trial.digest(json.dumps(entries, separators=(",", ":")).encode())
        == expected["tree_sha256"]
        and len(info) == expected["files"]
        and sum(v["bytes"] for v in info.values()) == expected["input_bytes"],
        "Changed input",
    )
    return dict(goal=request.decode(), files=info)


def freeze(source, env):
    require(__debug__, "Enable assertions")
    head = trial.command("git", "rev-parse", "HEAD")
    intent.clean(head)
    [wheel] = env.glob("*.whl")
    py = env / "env/bin/python"
    install = Path(
        trial.command(
            str(py),
            "-I",
            "-c",
            "import myrmia,sys;assert sys.version_info[:2]==(3,12);print(myrmia.__file__)",
        )
    ).parent
    require(install.is_relative_to(env / "env"), "Unexpected installation")
    with ZipFile(wheel) as archive:
        contents = {
            p[7:]: archive.read(p)
            for p in archive.namelist()
            if p.startswith("myrmia/") and not p.endswith("/")
        }
        tracked = trial.command("git", "ls-files", "myrmia").splitlines()
        require(set(contents) == {p[7:] for p in tracked}, "Package membership")
        for p, b in contents.items():
            require(
                b == (install / p).read_bytes() == (ROOT / "myrmia" / p).read_bytes(),
                "Wheel mismatch",
            )
        require(
            not [
                p
                for p in install.rglob("*.py")
                if p.relative_to(install).as_posix() not in contents
            ],
            "Additional modules",
        )
    return dict(
        head=head,
        observer=trial.digest(Path(observer.__file__).read_bytes()),
        options=OPTIONS,
        digest=trial.DIGEST,
        wheel=trial.digest(wheel.read_bytes()),
        python=trial.command(str(py), "-I", "-V"),
        order=list(ORDER),
        cases={k: inputs(source / k, k) for k in ORDER},
    )


def service(folder, name):
    info = trial.service()
    info["free"] = shutil.disk_usage(folder).free
    info["memory"] = int(re.search(r"(\d+)%", trial.command("memory_pressure", "-Q"))[1])
    info["when"] = time.time()
    marker = Path.home() / ".cache/myrmia/service" / (trial.digest(trial.ENDPOINT.encode()) + ".0")
    info["unresolved"] = marker.exists() and marker.stat().st_size != 0
    observer.save(folder, name, info)
    require(
        info["version"] == {"version": "0.40.25"}
        and info["installed"]["digest"] == trial.DIGEST
        and not info["unresolved"]
        and isinstance(info["active"], list),
        "Unexpected service",
    )
    if info["active"]:
        trial.loaded(info)
    if name == "before":
        require(info["free"] >= 20 * 2**30 and info["memory"] >= 15, "Resources")


def verify(folder, case, expected):
    require(inputs(folder, case) == expected, "Input drift")
    entry = load(folder / "entry.json")
    require(entry["prompt"] == expected["goal"] and entry["sole_model"], "Caller change")
    setup = load(folder / "setup.json")
    require(setup["worker"] == entry["worker"], "Worker mismatch")
    require(
        entry["arguments"] == ["worker", "sole_model", "files" if case == "tram" else "project"],
        "Arguments",
    )
    if case == "figure":
        require(entry["project"] == "input" and entry["files"] is None, "Project missing")
    if case == "tram":
        require(
            list(entry["files"]) == sorted(expected["files"]) and entry["project"] is None,
            "Mapping order",
        )
        require(
            {k: trial.digest(v.encode()) for k, v in entry["files"].items()}
            == {k: v["sha256"] for k, v in expected["files"].items()},
            "Mapping mismatch",
        )
    first = load(folder / "initial/trace.json")
    settled = load(folder / "settled.json")
    again = load(folder / "reopened/trace.json")
    require(settled == again, "Restart changed trace")
    for key in ("id", "run_id", "created", "files", "request"):
        require(first[key] == again[key], "Submission changed")
    for key in ("events", "run_events", "results"):
        require(first[key] == again[key][: len(first[key])], "Initial history changed")
    records = {}
    for part, data in (("initial", first), ("reopened", again)):
        stage = folder / part
        require(load(stage / "archived.json") == expected["files"], "Input missing from archive")
        records[part] = observer.inventory(stage / "files")
        views(data, lambda k, stage=stage: load(stage / (k + ".json")), records[part])
    for name, info in records["initial"].items():
        require(records["reopened"].get(name) == info, "Changed saved version")
    if first == again and first["run_id"]:
        require(
            load(folder / "initial/snapshot.json") == load(folder / "reopened/snapshot.json"),
            "Restart snapshot",
        )
    result = load(folder / "outcome.json")
    errors = [e["data"] for e in first["events"] if e["kind"] == "error"]
    if result["status"] == "returned":
        require(not errors, "Unexpected caller error")
        [ref] = load(folder / "initial/current.json")
        require(
            result["text"] == (folder / "initial/files" / ref).read_text(encoding="utf8"),
            "Caller result",
        )
    else:
        require(
            result["status"] == "exception" and result["details"]["submission_id"] == first["id"],
            "Exception",
        )
        require(
            errors == [dict(type=result["type"], message=result["message"][:2000])],
            "Caller error mismatch",
        )
        if result["type"] == "PromptError":
            e = result["details"]
            require(
                e["run_id"] == first["run_id"]
                and e["status"] == first["run"]["status"]
                and {"category", "task_id", "hint"} <= e.keys(),
                "Prompt error",
            )
    calls = audit(
        again, load(folder / "reopened/usage.json"), entry["worker"], expected["goal"], case
    )
    return dict(
        calls=calls,
        late_change=first != again,
        submission=again["id"],
        status=load(folder / "outcome.json")["status"],
        seconds=load(folder / "observation.json")["seconds"],
    )


def run(source, env, out):
    with (out / "attempt").open("x"):
        start = time.monotonic()
        finished = {}
        times = {}
        last = start

        def step(name):
            nonlocal last, stage
            now = time.monotonic()
            times[stage] = now - last
            last = now
            stage = name

        stage = "registration"
        secondary = None
        try:
            frozen = freeze(source, env)
            require(frozen == load(out / "freeze.json"), "Preflight changed")
            for case in ORDER:
                step(case + "/copy")
                folder = out / case
                folder.mkdir()
                shutil.copytree(source / case / "input", folder / "input")
                shutil.copyfile(source / case / "request.txt", folder / "request.txt")
                require(inputs(folder, case) == frozen["cases"][case], "Copy mismatch")
                step(case + "/before")
                service(folder, "before")
                step(case + "/observe")
                try:
                    with (folder / "terminal.log").open("xb") as log:
                        subprocess.run(
                            [
                                str(env / "env/bin/python"),
                                "-I",
                                observer.__file__,
                                json.dumps(dict(OPTIONS, case=case)),
                            ],
                            check=True,
                            cwd=folder,
                            env=dict(
                                {
                                    key: os.environ[key]
                                    for key in ("HOME", "PATH", "TMPDIR", "LANG")
                                    if key in os.environ
                                },
                                MYRMIA_OPENJEV="off",
                            ),
                            stdout=log,
                            stderr=subprocess.STDOUT,
                        )
                except BaseException:
                    try:
                        service(folder, "after")
                    except BaseException as after:
                        secondary = dict(
                            stage=case + "/after", error=type(after).__name__, message=str(after)
                        )
                    raise
                step(case + "/after")
                service(folder, "after")
                step(case + "/verify")
                finished[case] = verify(folder, case, frozen["cases"][case])
                print(case, finished[case], flush=True)
                step(case + "/recheck")
                require(frozen == freeze(source, env), "Study changed")
            step("complete")
            observer.save(
                out,
                "complete",
                dict(finished=finished, times=times, elapsed=time.monotonic() - start),
            )
        except BaseException as error:
            step(stage)
            observer.save(
                out,
                "stop",
                dict(
                    finished=finished,
                    stage=stage,
                    times=times,
                    error=type(error).__name__,
                    message=str(error),
                    secondary=secondary,
                    elapsed=time.monotonic() - start,
                ),
            )
            raise


if __name__ == "__main__":
    os.umask(0o077)
    action, src, environment, destination = sys.argv[1:]
    source, env, out = (Path(s).resolve() for s in [src, environment, destination])
    if action == "freeze":
        config = freeze(source, env)
        out.mkdir(mode=0o700)
        observer.save(out, "freeze", config)
    elif action == "run":
        run(source, env, out)
    else:
        raise SystemExit("Use freeze or run")
