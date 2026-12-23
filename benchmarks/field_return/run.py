"""Serial maintainer pass. Each intake and every capture has a single writer."""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from benchmarks import queued_trial as t
from benchmarks.single_return import gate
from myrmia.usage import summarize

from .freeze import BASE, ROUTES, TOOLS, check, read, save, verify

PUBLIC = Path(gate.__file__).parent
CLI = ["myrmia", "--state-dir", "state"]


def meta(base, name, *, before=False):
    stats = gate.resources(base)
    save(base / "captures" / (name + ".json"), {"time": time.time(), **stats})
    gate.validate(stats, before=before)


def execute(base, label, args, *, attempt=False):
    out = base / "captures" / label
    args = list(map(str, args))
    start = time.time()
    env = {
        "HOME": str(base / "home"),
        "PATH": str(base.parent / "env/bin") + ":/usr/bin:/bin",
        "LANG": "en_US.UTF-8",
        "CHROMIUM": os.environ["CHROMIUM"],
    }
    with (
        out.with_suffix(".stdout").open("xb") as stdout,
        out.with_suffix(".stderr").open("xb") as stderr,
    ):
        result = subprocess.run(args, env=env, cwd=base, stdout=stdout, stderr=stderr, check=False)
    save(
        out.with_suffix(".json"),
        {"args": args, "start": start, "end": time.time(), "exit": result.returncode},
    )
    text = out.with_suffix(".stdout").read_text()
    print(base.name, label, result.returncode, len(text), flush=True)
    if not attempt:
        result.check_returncode()
    return text.strip()


def validate(trace, expected, route):
    opts = trace["request"]["options"]
    assert trace["request"]["origin"] == "ask"
    assert t.digest(trace["request"]["goal"].encode()) == expected["prompt"]
    assert opts["queue_only"] and opts["plan"] and opts["sole_model"] and not opts["allow_cloud"]
    assert opts["worker"] == "local" and opts["max_calls"] == 16 and opts["deadline"] == "10m"
    assert opts.get("has_project") == (route == "directory")
    assert opts["format"] == "auto" and opts["check"] is None
    assert not any(
        opts.get(k)
        for k in (
            "documents",
            "preserve_recheck",
            "shared_pool",
            "protect_tree_recheck",
            "confirm_delivery",
            "project_tokenizer",
        )
    )
    return gate.terminal(trace, summarize(trace["events"]), "local", "auto")


def start(base, expected, route, rehearsal):
    out = base / "captures"
    assert all(not any((base / k).iterdir()) for k in ("home", "state", "captures"))
    meta(base, "pre", before=True)
    execute(
        base,
        "register",
        CLI
        + [
            "workers",
            "add",
            "--id",
            "local",
            "--kind",
            "openai",
            "--endpoint",
            t.ENDPOINT,
            "--model",
            t.MODEL,
            "--cost",
            "0",
        ],
    )
    shutil.copy(PUBLIC / "register.py", out)
    worker = json.loads(execute(base, "configure", ["python", "captures/register.py"]))
    assert (
        worker["model"] == t.MODEL
        and worker["endpoint"] == t.ENDPOINT
        and worker["reasoning"] == "auto"
    )
    check(base, expected)
    if rehearsal:
        shutil.copy(TOOLS / "rehearse.py", out)
    prefix = ["python", "captures/rehearse.py"] if rehearsal else []
    if route in ("inline", "missing"):
        args = CLI + [
            "ask",
            (base / "prompt").read_text(),
            "--queue",
            "--worker",
            "local",
            "--sole-model",
        ]
        if route == "missing":
            args += ["--input", "minutes.txt"]
        rid = execute(base, "request", prefix + args, attempt=True)
        if re.fullmatch("run-[a-z0-9]+", rid):
            execute(base, "wait", prefix + CLI + ["wait", rid], attempt=True)
    else:
        shutil.copy(TOOLS / "request.py", out)
        execute(base, "request", prefix + ["python", "captures/request.py", route], attempt=True)
    # Keep the original state untouched even if reopening reconciles a run.
    (base / "state").rename(base / "closed")
    shutil.copytree(base / "closed", base / "state")
    try:
        meta(base, "post")
    finally:
        # A failed service check stops the series, but keep first public
        # evidence for the already attempted case on the closed-state copy.
        capture(base, expected, route)


def missing(trace, stderr):
    if trace is None:
        return {"durable": False, "reason": "No submission was saved"}
    errors = [e["data"] for e in trace["events"] if e["kind"] == "error"]
    return {
        "explicit": "minutes.txt" in stderr and "No such file" in stderr,
        "durable": any(
            e["type"] == "FileNotFoundError" and "minutes.txt" in e["message"] for e in errors
        ),
        "stopped": trace["status"] == "stopped",
        "no_run": not trace["run"] and not trace["run_id"],
        "no_inference": not trace["balance"]["dispatched"]
        and not any(e["kind"] == "send" for e in trace["events"]),
        "no_publication": not trace["result_manifest"]["publication"],
    }


def capture(base, expected, route):
    out = base / "captures"
    listing = json.loads(execute(base, "initial-list", CLI + ["trace"]))
    if not listing:
        err = (out / "request.stderr").read_text()
        assert read(out / "request.json")["exit"] and (
            "usage: myrmia" in err
            and "error:" in err
            or "TypeError: Client.submit_prompt() got an unexpected keyword argument" in err
        )
        save(out / "no-intake.json", {"attempted": True, "submission": None})
        if route == "missing":
            save(out / "missing.json", missing(None, err))
        return
    [entry] = listing
    initial = json.loads(execute(base, "initial-trace", CLI + ["trace", entry["id"]]))
    shutil.copy(PUBLIC / "first.py", out)
    execute(base, "read", ["python", "captures/first.py", "first"])
    assert read(out / "first/trace.json") == initial
    assert read(out / "first/usage.json") == summarize(initial["events"])
    if route == "missing":
        save(out / "missing.json", missing(initial, (out / "request.stderr").read_text()))
    count = validate(initial, expected, route)
    print(
        "settled",
        base.name,
        initial["run"]["status"] if initial["run"] else initial["status"],
        count,
        flush=True,
    )


def board(base, width):
    out = base / "captures"
    label = "serve" + width
    args = CLI + ["serve", "--port", "0"]
    start = time.time()
    env = {
        "HOME": str(base / "home"),
        "PATH": str(base.parent / "env/bin") + ":/usr/bin:/bin",
        "LANG": "en_US.UTF-8",
    }
    with (out / (label + ".stderr")).open("xb") as err:
        server = subprocess.Popen(
            args, stdout=subprocess.PIPE, stderr=err, cwd=base, env=env, text=True
        )
        try:
            line = server.stdout.readline()
            (out / (label + ".stdout")).write_text(line)
            url = re.search("http://127.0.0.1:[0-9]+", line)[0]
            execute(
                base,
                "board" + width,
                [os.environ["BPY"], "captures/board.py", url, "captures/" + width, width],
            )
        finally:
            server.send_signal(signal.SIGINT)
            extra = server.communicate(timeout=15)[0]
            with (out / (label + ".stdout")).open("a") as f:
                f.write(extra)
            save(
                out / (label + ".json"),
                {"args": args, "start": start, "end": time.time(), "exit": server.returncode},
            )


def recover(base):
    out = base / "captures"
    if (out / "no-intake.json").exists():
        assert json.loads(execute(base, "empty-reopen", CLI + ["trace"])) == []
        return
    initial = read(out / "first/trace.json")
    (base / "state").rename(base / "first-state")
    shutil.copytree(base / "closed", base / "state")
    assert json.loads(execute(base, "other", CLI + ["trace", initial["id"]])) == initial
    execute(base, "listing", CLI + ["results", initial["id"]])
    shutil.copy(PUBLIC / "board.py", out)
    for w in ("1280", "390"):
        board(base, w)
        execute(base, "reopen" + w, ["python", "captures/first.py", "after" + w])
        assert t.files(out / "first") == t.files(out / ("after" + w))
    shutil.copy(PUBLIC / "verify.py", out)
    execute(base, "verify", ["python", "captures/verify.py"])
    meta(base, "closed")


def run(stage, directory=BASE):
    assert __debug__ and stage in ("start", "recover")
    root, frozen = verify(directory, "maintainer")
    if stage == "recover":
        assert read(directory / "start.json")["commit"] == frozen["commit"]
    for i, (expected, route) in enumerate(zip(frozen["inputs"], ROUTES, strict=True), 1):
        base = root / str(i)
        if stage == "start":
            start(base, expected, route, frozen["rehearsal"])
        else:
            recover(base)
        check(base, expected)
    save(directory / (stage + ".json"), {"time": time.time(), "commit": frozen["commit"]})


if __name__ == "__main__":
    run(sys.argv[1])
