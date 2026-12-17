"""Dispatch boundary for the evidence-reader study.

Trust roots belong to the controller, never to a queued job. Historical entry
points do not bind inputs, budgets and approvals and cannot consume a permit.
Offline and live work use distinct single-use authorizations. Ordinary client
jobs do not go through this module.
"""

from __future__ import annotations

import hmac
import json
import os
from pathlib import Path
import re
import time

import myrmia
from myrmia.delivery import canonical, digest
from benchmarks import task_matrix

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = Path(myrmia.__file__).resolve().parent
PLAN = "959b6155ec68d7f464dc774f72dcad0e39b5cab8d777b103557d6f33abfcc541"


def required():
    return (r.name for r in task_matrix.rows())


def matrix_digest():
    need(digest((ROOT / "plans/trustgraph-integration.md").read_bytes()) == PLAN)
    inherited = {
        n: digest((ROOT / "plans" / n).read_bytes())
        for n in ("evidence-integration.md", "lean-ledger.md")
    }
    need(task_matrix.commitment() == task_matrix.PIN)
    return digest(canonical([2, PLAN, inherited, task_matrix.PIN, list(required())]))


def build():
    """Pin all runtime, test and study sources, including untracked modules."""
    files = {}
    for name in (
        "pyproject.toml",
        "MANIFEST.in",
        "docs/conf.py",
        "README.md",
        "CONTRIBUTING.md",
        "examples/data/README.md",
        "examples/data/penguins.csv",
        "examples/data/ridgecrest.json",
        "examples/oz/README.md",
        "LICENSE",
        ".readthedocs.yaml",
    ):
        path = ROOT / name
        need(not path.is_symlink())
        if path.is_file():
            files[name] = digest(path.read_bytes())
    for folder in ("myrmia", "benchmarks", "tests", "examples", "docs"):
        base = ROOT / folder
        need(not base.is_symlink())
        for path in sorted(base.rglob("*")):
            rel = path.relative_to(base)
            if "__pycache__" in rel.parts or (folder == "docs" and rel.parts[0] == "_build"):
                continue
            need(not path.is_symlink())
            if not path.is_file() or path == ROOT / "benchmarks/oz_events.py":
                continue
            code = path.suffix in {".py", ".lean", ".js", ".mjs", ".html", ".css"}
            shipped = folder == "myrmia" or (
                folder == "docs" and path.suffix in {".md", ".rst", ".png", ".json", ".jsonl"}
            )
            if (code or shipped) and path.name != ".DS_Store":
                files[str(path.relative_to(ROOT))] = digest(path.read_bytes())
    if RUNTIME != (ROOT / "myrmia").resolve():
        need((RUNTIME / "__init__.py").is_file())
        for path in sorted(RUNTIME.rglob("*")):
            rel = path.relative_to(RUNTIME)
            if "__pycache__" in rel.parts or path.name == ".DS_Store":
                continue
            need(not path.is_symlink())
            if path.is_file():
                files["installed/" + rel.as_posix()] = digest(path.read_bytes())
    return digest(canonical([files, matrix_digest()]))


def need(ok):
    if not ok:
        raise PermissionError("Study authorization missing, stale or outside its approved scope")


def legacy_entry(name):
    """Frozen legacy runners have no way to honor a new signed resource contract."""
    raise PermissionError(f"{name} is unbound. Use the reviewed study dispatcher.")


def seal(key, body):
    return dict(body=body, tag=hmac.digest(key, canonical(body), "sha256").hex())


def verify(key, record, fields):
    # Never return a reference to a mutable queue or caller's ticket.
    record = json.loads(canonical(record))
    need(type(record) is dict and set(record) == {"body", "tag"})
    body = record["body"]
    need(type(body) is dict and set(body) == set(fields.split()))
    need(
        type(record["tag"]) is str
        and record["tag"].isascii()
        and hmac.compare_digest(record["tag"], seal(key, body)["tag"])
    )
    return body


def sha(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def spec_digest(name, spec):
    fields = "fixture oracle expected prompts tokenizer model backend seed limits reviewers".split()
    need(type(spec) is dict and set(spec) == set(fields))
    need(all(sha(spec[k]) for k in fields[:7]) and type(spec["seed"]) is int)
    need(
        type(spec["reviewers"]) is list
        and spec["reviewers"]
        and all(type(item) is str and item and item.strip() == item for item in spec["reviewers"])
        and len(set(map(task_matrix.reviewer_id, spec["reviewers"]))) == len(spec["reviewers"])
    )
    limits = spec["limits"]
    need(
        type(limits) is dict
        and set(limits) == set("calls tokens disk seconds memory".split())
        and all(type(v) is int and v >= 0 for v in limits.values())
    )
    return digest(canonical([name, spec]))


def claim(state, nonce, record):
    need(type(nonce) is str and re.fullmatch("[a-f0-9]{32}", nonce))
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with (state / nonce).open("xb") as marker:
            marker.write(canonical(record))
            marker.flush()
            os.fsync(marker.fileno())
    except FileExistsError:
        raise PermissionError("Authorization already consumed") from None
    if os.name == "posix":
        fd = os.open(state, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


class Dispatcher:
    """Use only controller-owned keys, state and handlers, never caller-supplied paths."""

    def __init__(
        self, state, approval_key, review_key, build_id, environment_id, specs, *, evidence=None
    ):
        need(all(type(k) is bytes and len(k) >= 32 for k in (approval_key, review_key)))
        need(approval_key != review_key and sha(build_id))
        self.evidence = evidence
        self.state = state
        self.approval_key = approval_key
        self.review_key = review_key
        self.build_id = build_id
        need(sha(environment_id) and set(specs) == set(required()))
        self.environment_id = environment_id
        self.specs = {k: spec_digest(k, v) for k, v in specs.items()}

    def _check_evidence(self, checks):
        """No offline access or dispatch without full replay against current sources."""
        need(self.evidence is not None)
        journal, read, oracle, environment = self.evidence
        need(type(journal) is task_matrix.Journal)
        need(
            journal.build == self.build_id == build()
            and journal.environment == self.environment_id == environment()
        )
        try:
            specs, artifacts = journal.release(read, oracle)
        except (ValueError, OSError, KeyError) as exc:
            raise PermissionError("Incomplete independent verification") from exc
        need(self.specs == {k: spec_digest(k, v) for k, v in specs.items()})
        need(artifacts == {name: item["artifact"] for name, item in checks.items()})
        need(self.build_id == build() and self.environment_id == environment())
        return journal.admission()

    def execute(self, job, authorization, release, handler):
        # Copy first. Nothing in the untrusted job is followed as a path.
        job, authorization, release = json.loads(canonical([job, authorization, release]))
        permit = verify(self.approval_key, authorization, "job release offline expires nonce")
        need(
            canonical(job) == canonical(permit["job"])
            and permit["release"] == digest(canonical(release))
        )
        review = verify(self.review_key, release, "build matrix environment verdict checks")
        need(review["build"] == self.build_id and review["matrix"] == matrix_digest())
        need(review["environment"] == self.environment_id and review["verdict"] == "clean")
        checks = review["checks"]
        need(
            type(checks) is dict
            and set(checks) == set(required())
            and all(
                type(row) is dict
                and set(row) == {"status", "artifact", "spec"}
                and row["status"] == "pass"
                and sha(row["artifact"])
                and row["spec"] == self.specs[k]
                for k, row in checks.items()
            )
            and len({row["artifact"] for row in checks.values()}) == len(checks)
        )
        need(
            set(job)
            == set(
                "name phase entry arms dataset output queue config calls seconds disk memory".split()
            )
        )
        need(job["name"] == "schedule" and job["arms"] == ["ordinary", "linked"])
        need(sha(job["dataset"]) and sha(job["config"]))
        need(
            type(job["queue"]) is list
            and job["queue"]
            and all(type(q) is str and q for q in job["queue"])
            and len(set(job["queue"])) == len(job["queue"])
        )
        need(type(job["output"]) is str and re.fullmatch("[A-Za-z0-9_-]{1,96}", job["output"]))
        need(all(type(job[k]) is int and job[k] > 0 for k in ("seconds", "disk", "memory")))
        need(type(job["calls"]) is int)
        if job["phase"] == "offline":
            need(
                job["entry"] == "scheduling.rank"
                and job["calls"] == 0
                and permit["offline"] is None
            )
        else:
            need(
                job["phase"] == "live"
                and job["entry"] == "scheduling.infer"
                and 0 < job["calls"] <= 1536
            )
            result = verify(self.review_key, permit["offline"], "design release result verdict")
            design = {k: job[k] for k in ("name", "arms", "dataset", "queue", "config")}
            need(
                result["design"] == digest(canonical(design))
                and result["release"] == permit["release"]
                and result["verdict"] == "pass"
                and sha(result["result"])
            )
        expiry = permit["expires"]
        need(type(expiry) is int and time.time() < expiry)
        admission = self._check_evidence(checks)
        try:
            with admission:
                need(time.time() < expiry)
                claim(self.state, permit["nonce"], permit)
        except ValueError as exc:
            raise PermissionError("Evidence withdrawn during admission") from exc
        deadline = min(expiry, time.time() + job["seconds"])
        need(time.time() < deadline)
        raw = handler.read(job["dataset"])
        need(type(raw) is bytes and digest(raw) == job["dataset"] and time.time() < deadline)
        if job["phase"] == "offline":
            output = handler.rank(raw, canonical(job), deadline)
        else:
            output = handler.infer(raw, canonical(job), deadline)
        need(type(output) is bytes and len(output) <= job["disk"] and time.time() < deadline)
        handler.write(job["output"], output)
        return digest(output)
