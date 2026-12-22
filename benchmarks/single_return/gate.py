"""Check the frozen installed copy and observable local resource state."""

import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from zipfile import ZipFile

from benchmarks import queued_trial as trial
from benchmarks.fixed_audit import audit_receipts

if not __debug__:
    raise RuntimeError("Observation requires Python assertions")


def installed(root, frozen):
    [wheel] = root.glob("*.whl")
    assert hashlib.sha256(wheel.read_bytes()).hexdigest() == frozen["wheel"]
    python = root / "env/bin/python"
    assert trial.command(python, "--version") == frozen["python"]
    package = (
        Path(trial.command(python, "-I", "-c", "import myrmia;print(myrmia.__file__)"))
        .resolve()
        .parent
    )
    assert package.is_relative_to(root / "env")
    with ZipFile(wheel) as source:
        names = {f for f in source.namelist() if f.startswith("myrmia/") and not f.endswith("/")}
        assert names == set(trial.command("git", "ls-files", "myrmia").splitlines())
        for name in names:
            assert (
                (package.parent / name).read_bytes() == source.read(name) == Path(name).read_bytes()
            )
    assert (root / "packet").read_bytes() == Path(
        "plans/allocation/single-return/packet.txt"
    ).read_bytes()
    for name in trial.command("git", "ls-files", "docs").splitlines():
        assert (
            Path(name).read_bytes()
            == (root / "guides" / Path(name).relative_to("docs")).read_bytes()
        )


def resources(base):
    # A snapshot can detect existing clients. It cannot exclude an unseen later client.
    check = subprocess.run(
        ["/usr/sbin/lsof", "-nP", "-t", "-iTCP:11434", "-sTCP:ESTABLISHED"], capture_output=True
    )
    assert check.returncode in (0, 1) and not check.stderr
    key = trial.digest(trial.ENDPOINT.encode()) + ".0"
    leases = [home / ".cache/myrmia/service" / key for home in (Path.home(), base / "home")]
    s = trial.service()
    s.update(
        disk=shutil.disk_usage(base).free,
        memory=int(re.search(r"(\d+)%", trial.command("memory_pressure", "-Q"))[1]),
        connected=len(check.stdout.splitlines()),
        unresolved=any(p.exists() and p.stat().st_size for p in leases),
    )
    return s


def validate(s, *, before):
    assert not s["unresolved"] and not s["connected"]
    if before:
        assert s["disk"] >= 20 * 2**30 and s["memory"] >= 15
    assert s["version"]["version"] == "0.40.25" and s["installed"]["digest"] == trial.DIGEST
    if s["active"]:
        trial.loaded(s)


def terminal(tr, usage, worker, level):
    """Require known settlement before any client or server can reconcile the copy."""
    assert not tr["balance"]["held"] and not tr["balance"]["discrepancies"]
    for event in tr["events"]:
        if event["kind"] == "response":
            raise RuntimeError("Unexpected operator response")
    assert not tr["run"] or tr["run"]["status"] in (
        "completed",
        "failed",
        "halted",
        "needs_test",
    )

    def rows(k):
        return [e["data"] for e in tr["events"] if e["kind"] == k]

    assert rows("bypass") == [dict(helper="OpenJev", reason="sole_model") for _ in rows("selected")]
    assert not rows("openjev") and not any(e["type"] == "openjev" for e in tr["run_events"])
    if tr["run"]:
        assert tr["run_id"] and tr["run"]["id"] == tr["run_id"]
    else:
        assert tr["run_id"] is None and tr["status"] == "stopped"
    count = audit_receipts(tr, usage, worker, reasoning=level)
    # A failed context refresh is different from an oversized request at a known window.
    assert not any("previous" in event for event in rows("context_stop"))
    assert not any(e["turn"] == "timeout" for e in rows("service"))
    for send in rows("send"):
        wire = send["payload"]
        if wire.get("reasoning_effort") == "medium":
            assert level == "medium-files" and send["role"]["kind"] == "verify"
            assert (
                wire["max_tokens"] == 4096
                and send["generation"]["policy"]
                in ("ollama-single-review-v1", "ollama-file-review-v1")
                and send["review_window"]["active"] == 262144
            )
        else:
            assert wire.get("reasoning_effort") == "none"
    return count


def signoff(directory, role):
    report = directory / f"{role}-inspection.json"
    ready = directory / (f"{role}-ready.json" if role in ("C", "D") else f"{role}-complete.json")
    details = json.loads(report.read_bytes())
    assert details["verdict"] == "complete" and details["role"] == role and details["reviewer"]
    root = Path((directory / role).read_text().strip())
    records = {
        str(p.relative_to(root)): trial.digest(p.read_bytes())
        for i in ("1", "2", "3")
        for p in (root / i / "captures").rglob("*")
        if p.is_file()
    }
    assert all(any(k.startswith(f"{i}/captures/") for k in records) for i in range(1, 4))
    return dict(
        role=role,
        verdict="complete",
        reviewer=details["reviewer"],
        report=trial.digest(report.read_bytes()),
        ready=trial.digest(ready.read_bytes()),
        captures=trial.digest(json.dumps(records, sort_keys=True).encode()),
    )


def require_signoff(directory, role):
    approval = json.loads((directory / f"{role}-checked.json").read_bytes())
    assert signoff(directory, role).items() <= approval.items() and len(approval["calls"]) == 3


if __name__ == "__main__":
    d = Path(".benchmarks/single-return")
    role = sys.argv[1]
    assert role in ("C", "D")
    frozen = json.loads((d / "frozen.json").read_text())
    assert not frozen["rehearsal"] and trial.command("git", "rev-parse", "HEAD") == frozen["commit"]
    assert not trial.command("git", "status", "--porcelain")
    require_signoff(d, "B" if role == "C" else "C")
    root = Path((d / role).read_text().strip())
    installed(root, frozen)
    assert (root / "setting.txt").read_text() == ("auto" if role == "D" else "medium-files")
    for n, expected in enumerate(frozen["inputs"], 1):
        base = root / str(n)
        assert all(not any((base / k).iterdir()) for k in ("home", "captures", "state"))
        assert expected == json.loads((base / "source.json").read_text())
        assert expected["prompt"] == trial.digest((base / "prompt").read_bytes())
        assert expected["inputs"] == {
            p.name: trial.digest(p.read_bytes()) for p in (base / "inputs").glob("*")
        }
    result = resources(root / "1")
    validate(result, before=True)
    with (d / (role + "-ready.json")).open("x") as file:
        json.dump(result, file)
    print(root)
