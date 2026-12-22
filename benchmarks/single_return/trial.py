import hashlib
from pathlib import Path
from . import gate
from benchmarks import queued_trial as t
from myrmia.usage import summarize
import sys
import os
import signal
import time
import json
import subprocess
import re
import shutil

scripts = Path(__file__).parent
assert __debug__ and len(sys.argv) in (3, 4)
role = sys.argv[2]
assert role in ("A", "B")
d = Path(sys.argv[3]) if len(sys.argv) == 4 else Path(".benchmarks/single-return")
root = Path((d / role).read_text().strip())
level = (root / "setting.txt").read_text()
assert level == ("auto" if role == "A" else "medium-files")

frozen = json.loads((d / "frozen.json").read_text())
assert frozen["rehearsal"] == (len(sys.argv) == 4)
assert t.command(root / "env/bin/python", "--version") == frozen["python"]
if not frozen["rehearsal"]:
    assert t.command("git", "rev-parse", "HEAD") == frozen["commit"] and not t.command(
        "git", "status", "--porcelain"
    )
if role == "B":
    assert (d / "A-checked.json").is_file()
for name, digest in frozen["procedure"].items():
    assert hashlib.sha256((scripts / name).read_bytes()).hexdigest() == digest
assert hashlib.sha256(next(root.glob("*.whl")).read_bytes()).hexdigest() == frozen["wheel"]
assert __debug__
marker = d / (role + "-complete.json")
assert sys.argv[1] in ("check", "start")
if sys.argv[1] == "check":
    assert json.loads(marker.read_bytes())["procedure"] == frozen["procedure"]
errors = []
for i in range(1, 4):
    base = root / str(i)
    out = base / "captures"
    env = dict(
        HOME=str(base / "home"),
        PATH=str(root / "env/bin") + ":/usr/bin:/bin",
        LANG="en_US.UTF-8",
        CHROMIUM=os.environ["CHROMIUM"],
    )
    expected = json.loads((base / "source.json").read_text())
    assert expected == frozen["inputs"][i - 1]
    assert hashlib.sha256((base / "prompt").read_bytes()).hexdigest() == expected["prompt"]
    assert {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (base / "inputs").glob("*")
    } == expected["inputs"]
    if i == 3:
        assert not (base / "meeting-notes.txt").exists()
    cli = ["myrmia", "--state-dir", "state"]

    def record(label, data):
        with (out / (label + ".json")).open("x") as f:
            json.dump(data, f, indent=2)

    def run(label, args):
        start = time.time()
        with (
            (out / (label + ".stdout")).open("xb") as stdout,
            (out / (label + ".stderr")).open("xb") as stderr,
        ):
            p = subprocess.run(args, env=env, cwd=base, stdout=stdout, stderr=stderr)
        record(label, dict(args=args, start=start, end=time.time(), exit=p.returncode))
        a = (out / (label + ".stdout")).read_text()
        print(
            i,
            label,
            p.returncode,
            (a[:80] if label != "read" else a[:900]),
            (out / (label + ".stderr")).read_text()[:280],
            flush=True,
        )
        if sys.argv[1] == "check" and p.returncode:
            errors.append([i, label, p.returncode])
        elif label not in ("request", "wait"):
            assert not p.returncode, (label, p.returncode)
        return a.strip()

    def meta(label):
        s = gate.resources(base)
        record(label, dict(time=time.time(), **s))
        gate.validate(s, before=label == "pre")

    if sys.argv[1] == "start":
        assert not any(out.iterdir())
        gate.installed(root, frozen)
        meta("pre")
        run(
            "register",
            cli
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
        assert not json.loads((out / "register.json").read_text())["exit"]
        shutil.copy(scripts / "register.py", out)
        worker = json.loads(run("configure", ["python", "captures/register.py"]))
        assert (
            worker["model"] == t.MODEL
            and worker["endpoint"] == t.ENDPOINT
            and worker["reasoning"] == level
        )
        if i in (1, 2):
            shutil.copy(scripts / "request.py", out)
            call = "request.py"
            if frozen["rehearsal"]:
                call = "rehearse.py"
                shutil.copy(scripts / call, out)
            run("request", ["python", "captures/" + call])
        else:
            prefix = cli
            if frozen["rehearsal"]:
                shutil.copy(scripts / "rehearse.py", out)
                prefix = ["python", "captures/rehearse.py", *cli[1:]]
            r = run(
                "request",
                prefix
                + [
                    "ask",
                    (base / "prompt").read_text(),
                    "--queue",
                    "--worker",
                    "local",
                    "--sole-model",
                ]
                + (["--input", "meeting-notes.txt"] if i == 3 else []),
            )
            if re.fullmatch("run-[a-z0-9]+", r):
                assert not frozen["rehearsal"]
                run("wait", cli + ["wait", r])
        # A Client may reconcile pending receipts. Preserve the closed state first.
        (base / "state").rename(base / "closed")
        shutil.copytree(base / "closed", base / "state")
        meta("post")
        listing = json.loads(run("initial-list", cli + ["trace"]))
        if not listing:
            # Only a provable rejection before product entry has no terminal record.
            raw = (out / "request.stderr").read_text()
            assert json.loads((out / "request.json").read_bytes())["exit"] and (
                ("usage: myrmia" in raw and "error:" in raw)
                or "TypeError: Client.submit_prompt() got an unexpected keyword argument" in raw
            )
            record(
                "no-intake",
                dict(attempted=True, submission=None, run=None, limits=None, publication=None),
            )
            continue
        [entry] = listing
        initial = json.loads(run("initial-trace", cli + ["trace", entry["id"]]))
        usage = summarize(initial["events"])
        gate.terminal(initial, usage, "local", level)
        shutil.copy(scripts / "first.py", out)
        run("read", ["python", "captures/first.py", "first"])
        tr = json.loads((out / "first/trace.json").read_bytes())
        assert tr == initial and tr["request"]["goal"] == (base / "prompt").read_text()
        assert usage == json.loads((out / "first/usage.json").read_bytes())
        opts = tr["request"]["options"]
        assert (
            opts["plan"]
            and opts["sole_model"]
            and not opts["allow_cloud"]
            and opts["worker"] == "local"
        )
        assert opts["max_calls"] == 16 and opts["deadline"] == "10m"
        assert not any(
            opts.get(name)
            for name in (
                "confirm_delivery",
                "protect_tree_recheck",
                "shared_pool",
                "preserve_recheck",
            )
        )
        assert (
            opts.get("has_project") == (i == 2)
            and opts["check"] is None
            and opts["format"] == "auto"
        )
        if i == 3:

            def rows(k):
                return [e["data"] for e in tr["events"] if e["kind"] == k]

            record(
                "missing-control",
                dict(
                    stopped=tr["status"] == "stopped",
                    no_run=not tr["run_id"],
                    no_sends=not rows("send"),
                    no_publication=not tr["result_manifest"]["publication"],
                    error=rows("error"),
                    missing=any(
                        e["type"] == "FileNotFoundError" and "meeting-notes.txt" in e["message"]
                        for e in rows("error")
                    ),
                ),
            )
    elif sys.argv[1] == "check":
        if (out / "no-intake.json").exists():
            assert json.loads(run("empty-reopen", cli + ["trace"])) == []
            record("unavailable", dict(board=None, reason="No saved submission", credit=False))
            continue
        initial = json.loads((out / "first/trace.json").read_bytes())
        sid = initial["id"]
        # Use a fresh copy at the original relative path. Preserve both originals.
        (base / "state").rename(base / "first-state")
        shutil.copytree(base / "closed", base / "state")
        meta("recovery-start")
        run("other", cli + ["trace", sid])
        run("listing", cli + ["results", sid])

        assert json.loads((out / "other.stdout").read_bytes()) == initial
        for w in ["1280", "390"]:
            label = "serve" + w
            start = time.time()
            args = cli + ["serve", "--port", "0"]
            with (out / (label + ".stderr")).open("xb") as err:
                p = subprocess.Popen(
                    args, stdout=subprocess.PIPE, stderr=err, env=env, cwd=base, text=True
                )
                try:
                    line = p.stdout.readline()
                    (out / (label + ".stdout")).write_text(line)
                    url = re.search("http://127.0.0.1:[0-9]+", line)[0]
                    shutil.copy(scripts / "board.py", out)
                    run(
                        "board" + w,
                        [os.environ["BPY"], "captures/board.py", url, "captures/" + w, w],
                    )
                finally:
                    p.send_signal(signal.SIGINT)
                    extra = p.communicate(timeout=15)[0]
                    with (out / (label + ".stdout")).open("a") as f:
                        f.write(extra)
                    record(label, dict(args=args, start=start, end=time.time(), exit=p.returncode))
            run("reopen" + w, ["python", "captures/first.py", "after" + w])
            meta("closed" + w)
            assert not json.loads((out / ("reopen" + w + ".json")).read_bytes())["exit"]

            def capture(folder):
                return {item.name: item.read_bytes() for item in folder.iterdir() if item.is_file()}

            assert capture(out / "first") == capture(out / ("after" + w))

        meta("closed")
        shutil.copy(scripts / "verify.py", out)
        run("verify", ["python", "captures/verify.py"])

if sys.argv[1] == "start":
    with marker.open("x") as f:
        json.dump(dict(procedure=frozen["procedure"], time=time.time()), f)
else:
    if errors:
        (d / (role + "-recovery-failures.json")).write_text(json.dumps(errors))
        raise ValueError(errors)
    # A leads to another maintainer run. B needs observer signoff before C.
    result = "B-recovered.json" if role == "B" else "A-checked.json"
    with (d / result).open("x") as f:
        json.dump(dict(time=time.time()), f)
