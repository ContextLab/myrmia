"""Observer review before handoff or grading. No access to the live service."""

from pathlib import Path
import json
import re
import sys
import time

from . import gate
from benchmarks.queued_trial import digest


def local(base, path):
    archive = base.resolve() / "captures"
    record = (base / path).resolve(strict=True)
    assert record.is_relative_to(archive)
    return record


def captured(base, path):
    """Read only the assigned case's archived observations."""
    return json.loads(local(base, path).read_bytes())


def rejected(base, role, obs):
    """Check the original invocation and the following empty submission listing."""
    evidence = obs["before_entry"]
    assert not (obs.get("trace") or obs.get("usage"))
    if role in ("A", "B"):
        assert captured(base, "captures/no-intake.json")["submission"] is None
        assert evidence == dict(
            error="captures/request.stderr",
            listing="captures/initial-list.stdout",
            invocation="captures/request.json",
            inspection="captures/initial-list.json",
        )
    attempt = captured(base, evidence["invocation"])
    listing = captured(base, evidence["inspection"])
    assert attempt["args"] and attempt["exit"] and listing["args"] and listing["exit"] == 0
    assert attempt["start"] <= attempt["end"] <= listing["start"] <= listing["end"]
    assert captured(base, evidence["listing"]) == []
    error = local(base, evidence["error"]).read_text()
    assert ("usage: myrmia" in error and "error:" in error) or re.search(
        r"^TypeError: Client\.(?:ask|submit_prompt|submit)\(\) "
        r"(?:got an unexpected keyword argument|missing \d+ required "
        r"(?:keyword-only |positional )argument|got multiple values for argument|"
        r"takes .* positional arguments? but .* (?:was|were) given)",
        error,
        re.MULTILINE,
    )
    for path in (base / "captures").rglob("*"):
        if not path.is_file():
            continue
        try:
            item = json.loads(path.read_bytes())
        except (UnicodeError, ValueError):
            continue
        if isinstance(item, dict):
            assert not {"events", "request", "balance"} <= item.keys()
        if isinstance(item, list):
            assert not any(
                isinstance(row, dict) and str(row.get("id")).startswith("sub-") for row in item
            )


def audit(root, role, evidence, frozen):
    """Check all original traces before authorizing the next operator."""
    assert evidence["reviewer"] and evidence["verdict"] == "complete"
    assert len(evidence["attempts"]) == 3 and evidence["role"] == role
    level = "medium-files" if role in ("B", "C") else "auto"
    counts = []
    for n, (obs, original) in enumerate(
        zip(evidence["attempts"], frozen["inputs"], strict=True), 1
    ):
        base = root / str(n)
        assert digest((base / "prompt").read_bytes()) == original["prompt"]
        assert {p.name: digest(p.read_bytes()) for p in (base / "inputs").glob("*")} == original[
            "inputs"
        ]
        assert obs["checks"] and obs["resources"] and obs["terminal"]
        if obs.get("before_entry"):
            rejected(base, role, obs)
            counts.append(0)
            continue
        if role in ("A", "B"):
            assert obs["trace"] == "captures/first/trace.json"
            assert obs["usage"] == "captures/first/usage.json"
            assert obs["worker"] == "local"
            assert not (base / "captures/no-intake.json").exists()
        tr = captured(base, obs["trace"])
        usage = captured(base, obs["usage"])
        assert digest(tr["request"]["goal"].encode()) == original["prompt"]
        counts.append(gate.terminal(tr, usage, obs["worker"], level))
    return counts


if __name__ == "__main__":
    directory = Path(".benchmarks/single-return")
    role = sys.argv[1]
    assert role in ("A", "B", "C", "D")
    root = Path((directory / role).read_text().strip())
    frozen = json.loads((directory / "frozen.json").read_bytes())
    assert not frozen["rehearsal"]
    assert gate.trial.command("git", "rev-parse", "HEAD") == frozen["commit"]
    assert not gate.trial.command("git", "status", "--porcelain")
    gate.installed(root, frozen)
    report = directory / f"{role}-inspection.json"
    evidence = json.loads(report.read_bytes())
    if role == "B" and (directory / "B-recovered.json").is_file():
        assert not (directory / "B-recovery-failures.json").exists()
        assert not evidence.get("recovery_failed")
    elif role in ("A", "B"):
        failures = json.loads((directory / f"{role}-recovery-failures.json").read_bytes())
        assert failures and evidence["recovery_failed"] == failures
        assert all(name in ("board1280", "board390", "verify") for _, name, _ in failures)
        assert all(evidence["attempts"][i - 1]["no_recovery_credit"] for i, _, _ in failures)
    counts = audit(root, role, evidence, frozen)
    marker = gate.signoff(directory, role)
    marker.update(time=time.time(), calls=counts)
    with (directory / f"{role}-checked.json").open("x") as f:
        json.dump(marker, f, indent=2)
    print("Verified", role, counts)
