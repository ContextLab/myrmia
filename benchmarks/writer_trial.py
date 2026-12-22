"""Paired file studies. See plans/allocation/{writer-questions,file-verdicts}.md.

The coordinator owns the grades. Each isolated process receives just one prompt
and the corresponding sources. Only its installed wheel provides Myrmia.
"""

from copy import deepcopy
from hashlib import sha256
import json
import math
import re
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

BASE = "5e1defe33b8ad71c2a5193ccb795e4491c663843"
CASES = "b2dbdb147167f7466fb2710a65a062e28e30806699e8b4b6bcbfc1bf2d495832"
SOURCE = Path(__file__).resolve()
ROOT = SOURCE.parents[1]
MANIFEST = ROOT / "plans/allocation/writer-comparison/cases.json"


FILE_BASE = "11ee28245411ce4514bf9f2607aaefe46dd15e85"
FILE_CASES = "b61c7ad36ba4f14a1c346bda57539f3ea058d3b5e1dba104c3b37b4c6edb8152"
FILE_MANIFEST = ROOT / "plans/allocation/file-comparison/cases.json"


def screen(data):
    """Do not export marked private text, including JSON-escaped delimiters."""
    from myrmia.ollama_review import MARKER

    text = json.dumps(data, ensure_ascii=False)
    decoded = re.sub(r"\\+u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), text)
    if MARKER.search(decoded.replace("\\", "")):
        raise ValueError("Unexpected private text")


def write(path, data):
    screen(data)
    with Path(path).open("x", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def read(path):
    return json.loads(Path(path).read_bytes())


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


class Observe:
    """Copy public fields only. Never change the transport's result or failure."""

    def __init__(self, post):
        from myrmia.workers.openai_compat import _visible

        self.visible = _visible
        self.post = post
        self.records = []

    def __call__(self, url, payload, *args, **kwargs):
        start = time.perf_counter()
        record = {}
        self.records.append(record)
        try:
            clean = self.visible(payload)
            screen(clean)
            if clean != payload:
                raise ValueError("Unexpected private input")
            record.update(url=url, payload=deepcopy(clean))
        except Exception as exc:
            record["capture_error"] = type(exc).__name__
        overhead = time.perf_counter() - start
        try:
            reply = self.post(url, payload, *args, **kwargs)
        except BaseException as exc:
            record.update(error=type(exc).__name__, overhead=overhead)
            raise
        start = time.perf_counter()
        try:
            (choice,) = reply["choices"]
            msg = self.visible(choice["message"])
            screen(msg)
            screen(reply["usage"])
            if msg.get("role") != "assistant" or not isinstance(
                msg.get("content"), (str, type(None))
            ):
                raise ValueError("Unexpected response")
            record.update(
                model=reply["model"],
                flags=[
                    key
                    for key in ("refusal", "error", "truncated", "function_call")
                    if any(obj.get(key) for obj in (reply, choice, msg))
                ],
                content=msg.get("content"),
                tools=deepcopy(msg.get("tool_calls")),
                finish=choice["finish_reason"],
                usage=self.visible(reply["usage"]),
            )
        except Exception as exc:
            record["capture_error"] = type(exc).__name__
        record["overhead"] = overhead + (time.perf_counter() - start)
        return reply


def snapshot(client, outcome=None, calls=None):
    submissions = client.submissions()
    if not submissions:
        # Only an observed exception before intake can explain a missing row.
        # Match the registered worker as well, to detect a lost database.
        assert (
            outcome
            and outcome.get("error")
            and "id" not in outcome
            and "submission_id" not in outcome
        )
        assert calls == [] and not client.runs()
        assert [w["id"] for w in client.workers()] == [outcome["worker"]]
        return dict(no_submission=True, worker=outcome["worker"], error=outcome["error"])
    (row,) = submissions
    t = client.trace(row["id"])
    originals = {f["path"]: client.original(row["id"], f["path"]).decode() for f in t["files"]}
    versions = {}
    if t["run_id"]:
        run = client.run(t["run_id"])
        for item in t["results"]:
            for path in item["files"]:
                versions[path] = run.file(path).read_bytes().decode()
    outputs = {}
    if publication := t["result_manifest"]["publication"]:
        assert publication["current"]
        outputs = {path: versions[path] for path in publication["files"]}
    return dict(
        trace=t,
        usage=client.usage(row["id"]),
        originals=originals,
        outputs=outputs,
        versions=versions,
        hashes={k: sha256(v.encode()).hexdigest() for k, v in versions.items()},
    )


def observe(phase):
    import myrmia
    from myrmia.workers import openai_compat as compat

    assert Path(myrmia.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
    if phase == "reopen":
        with myrmia.Client("state") as client:
            write("reopen.json", snapshot(client, read("operator.json"), read("adapter.json")))
        return
    config = read("request.json")
    observer = Observe(compat._post_json)
    with myrmia.Client("state") as client:
        assert not client.submissions()
        worker = client.add_worker(config["model"], endpoint=config["endpoint"])
        source = "inputs" if Path("inputs").is_dir() else None
        outcome = dict(start=time.time(), python=sys.version, worker=worker)
        with patch.object(compat, "_post_json", observer):
            try:
                run = client.submit_prompt(
                    config["prompt"], project=source, worker=worker, sole_model=True
                )
                outcome["id"] = run.id
                run.wait(only=True)
                outcome["status"] = run.status
            except Exception as e:
                outcome["error"] = dict(type=type(e).__name__, message=str(e))
                if hasattr(e, "submission_id"):
                    outcome["submission_id"] = e.submission_id
        outcome["end"] = time.time()
        write("operator.json", outcome)
        write("adapter.json", observer.records)
        write("first.json", snapshot(client, outcome, observer.records))


def check(folder, case, service):
    first = read(folder / "first.json")
    assert first == read(folder / "reopen.json")
    outcome = read(folder / "operator.json")
    if "worker" in outcome:
        staged = {p.name: p.read_bytes() for p in (folder / "inputs").glob("*")}
        assert staged == {name: body.encode() for name, body in case["files"].items()}
        assert read(folder / "request.json") == dict(
            model=service.MODEL, endpoint=service.ENDPOINT, prompt=case["prompt"]
        )
    if first.get("no_submission"):
        assert outcome["error"] and "id" not in outcome and "submission_id" not in outcome
        assert first == dict(no_submission=True, worker=outcome["worker"], error=outcome["error"])
        assert read(folder / "adapter.json") == []
        return 0
    t = first["trace"]
    assert t["request"]["goal"] == case["prompt"]
    if "submission_id" in outcome:
        assert outcome["submission_id"] == t["id"]
    if "id" in outcome or "error" not in outcome:
        assert t["run"] and t["run_id"] == outcome["id"]
    options = t["request"]["options"]
    assert options["queue_only"] and options["sole_model"] and options["plan"]
    assert not options["allow_cloud"] and options["format"] == "auto"
    assert (options["max_calls"], options["deadline"]) == (16, "10m")
    calls = read(folder / "adapter.json")

    def events(name):
        return [e["data"] for e in t["events"] if e["kind"] == name]

    if first["originals"] != case["files"]:
        # Archive failures have a durable submission and error but no inputs.
        assert outcome["error"] and outcome["submission_id"] == t["id"]
        assert not t["run_id"] and not t["run"] and t["status"] == "stopped"
        assert not t["files"] and not first["originals"] and not calls and not events("send")
        error = outcome["error"]
        assert dict(type=error["type"], message=error["message"][:2000]) in events("error")
    cancelled = {e["call"] for e in events("not_sent")}
    sends = [e for e in events("send") if e["call"] not in cancelled]
    actual = [w for w in calls if w.get("error") != "NotSent"]
    assert len(cancelled) == len(events("not_sent"))
    assert all("capture_error" not in w for w in calls)
    unsent = [s["payload"] for s in events("send") if s["call"] in cancelled]
    for w in calls:
        if w.get("error") == "NotSent":
            unsent.remove(w["payload"])
    assert len({s["call"] for s in sends}) == len(sends)
    for wire, s, r, u, sample in zip(
        actual, sends, events("receive"), first["usage"]["calls"], events("service"), strict=True
    ):
        assert sample["call"] == s["call"]
        # Truncation is an observed model outcome. It cannot train a successful
        # service-time estimate, but its matched receipt still counts.
        assert sample["turn"] != "timeout"
        assert sample["complete"] == (sample["turn"] != "incomplete")
        elapsed = sample["elapsed_s"]
        assert math.isfinite(elapsed) and elapsed >= 0 and elapsed == u["service_s"]
        assert "capture_error" not in wire and "error" not in wire
        assert wire["url"] == service.ENDPOINT + "/chat/completions"
        assert s["call"] == r["call"] == u["call"]
        assert wire["payload"] == s["payload"]
        assert wire["model"] == s["payload"]["model"] == service.MODEL
        assert r["identity"] == "match"
        for field in ("content", "tools", "model", "finish", "usage"):
            assert wire[field] == r[field]
        assert u["input_tokens"] == wire["usage"]["prompt_tokens"]
        assert u["generated_tokens"] == wire["usage"]["completion_tokens"]
        usage = wire["usage"]
        prompt, generated, total = (
            usage[key] for key in ("prompt_tokens", "completion_tokens", "total_tokens")
        )
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
        assert all(type(v) is int for v in (prompt, generated, total))
        assert prompt > 0 and 0 <= generated <= wire["payload"]["max_tokens"]
        assert prompt + generated == total and prompt + wire["payload"]["max_tokens"] <= 262144
        assert cached is None or (type(cached) is int and 0 <= cached <= prompt)
    balance = t["balance"]
    assert not balance["discrepancies"] and not balance["held"] and not balance["without_reply"]
    assert balance["dispatched"] == len(sends) <= 16
    assert not first["usage"]["unpriced_calls"] and first["usage"]["estimated_usd"] == 0
    deadline = t["created"] + 600
    if t["run"] or sends or events("limits"):
        assert events("limits") == [dict(calls=16, deadline=deadline)]
    if t["run"]:
        if "error" not in outcome:
            assert outcome["status"] == t["run"]["status"]

        assert balance["uncommitted"] == 16 - len(sends)
        assert t["created"] <= t["run"]["deadline"] <= deadline
    for event in t["events"]:
        if event["kind"] == "send" and event["data"]["call"] not in cancelled:
            assigned = event["data"]["role"].get("task")
            assert event["ts"] <= (t["run"]["deadline"] if assigned else deadline)
    return len(sends)


def schedule(cases):
    for i, case in enumerate(cases):
        for arm in ("reference", "candidate") if i % 2 == 0 else ("candidate", "reference"):
            yield case, arm


def compare(root, manifest, cases, base):
    from benchmarks import queued_trial as service

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    assert digest(manifest) == cases and not git("status", "--porcelain")
    assert not root.is_relative_to(ROOT)
    root.mkdir(mode=0o700)
    builds = {}
    for arm, head in (("reference", base), ("candidate", git("rev-parse", "HEAD"))):
        target = root / arm
        target.mkdir()
        archive = subprocess.check_output(["git", "archive", head], cwd=ROOT)
        subprocess.run(["tar", "xf", "-"], cwd=target, input=archive, check=True)
        subprocess.run(["uv", "build", "--offline", "--wheel"], cwd=target, check=True)
        (wheel,) = (target / "dist").glob("*.whl")
        subprocess.run(["uv", "venv", "--offline", "--python", "3.12", target / "env"], check=True)
        subprocess.run(
            ["uv", "pip", "install", "--offline", "--python", target / "env/bin/python", wheel],
            check=True,
        )
        builds[arm] = dict(commit=head, wheel=digest(wheel))
    write(root / "freeze.json", dict(builds=builds, cases=cases, observer=digest(SOURCE)))
    for n, (case, arm) in enumerate(schedule(read(manifest)), 1):
        folder = root / f"{n:02d}"
        folder.mkdir()
        home = folder / "home"
        home.mkdir()
        for name, body in case["files"].items():
            (folder / "inputs").mkdir(exist_ok=True)
            (folder / "inputs" / name).write_bytes(body.encode())
        write(
            folder / "request.json",
            dict(model=service.MODEL, endpoint=service.ENDPOINT, prompt=case["prompt"]),
        )
        binary = root / arm / "env/bin/python"
        env = dict(PATH="/usr/bin:/bin", HOME=str(home), MYRMIA_OPENJEV="off", LANG="en_US.UTF-8")
        before = service.service()
        write(folder / "before.json", before)
        assert before["installed"]["digest"] == service.DIGEST
        if before["active"]:
            service.loaded(before)
        assert digest(SOURCE) == read(root / "freeze.json")["observer"]
        try:
            for phase in ("submit", "reopen"):
                with (folder / (phase + ".log")).open("xb") as log:
                    result = subprocess.run(
                        [binary, "-I", SOURCE, phase],
                        cwd=folder,
                        env=env,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                    )
                write(folder / (phase + "-exit.json"), result.returncode)
                result.check_returncode()
        finally:
            after = service.service()
            write(folder / "after.json", after)
            assert after["installed"]["digest"] == service.DIGEST
        count = check(folder, case, service)
        if after["active"] or count:
            service.loaded(after)
        print(n, case["id"], arm, count, flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O")
    if sys.argv[1:] in (["submit"], ["reopen"]):
        observe(sys.argv[1])
    elif len(sys.argv) == 3 and sys.argv[1] in ("compare", "file-compare"):
        from myrmia.admission import Pool

        with Pool().reserve():
            spec = (
                (FILE_MANIFEST, FILE_CASES, FILE_BASE)
                if sys.argv[1] == "file-compare"
                else (MANIFEST, CASES, BASE)
            )
            compare(Path(sys.argv[2]).resolve(), *spec)
    else:
        raise SystemExit(
            "python -m benchmarks.writer_trial {compare,file-compare} NEW_OUTSIDE_DIRECTORY"
        )
