"""One unassisted local delivery observation. See plans/allocation/queued-trial.md."""

from hashlib import sha256
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import time

from myrmia import Client, file_sets
from myrmia.balances import reconcile

MODEL = "qwen4:35b-a3b-dflash2-nvfp4"
DIGEST = "43527c09f44fa6a1a93595f6f666bdd36de03411cb3eee8848dfc8c6f6087b56"
ENDPOINT = "http://127.0.0.1:11434/v1"
CASE = {
    "request.txt": "2715f913a8433fa676f1dd100906f1bbb168d57c04c40dad8ca6406700d7bbbe",
    "project/orders.csv": "27a2bd7888f4820da309bab72d8a6a86f657a06f8b6b354dc3d4d9598e37d82f",
    "key.json": "37f14fafa3104349f63bdff3632995a3193bf33a4b1db04e620f38ffa58f8b45",
}


SECOND = {
    "request.txt": "cfdfef6b64debe07009f958221bd6b5c0c1442cb553c33d738170447a4c6219d",
    "project/shifts.txt": "93bcacd1f1e7e37118d7eca364171d8e1f4e528e1abace834f1c07f7e46b6da7",
    "key.json": "7ab781bcdc173e6a092ecf4bc4dbbadc3c6cf59cd13979cde7134f090e14422e",
}


def save(path, data):
    with path.open("x") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def digest(raw):
    return sha256(raw).hexdigest()


def files(root):
    paths = sorted(root.rglob("*"))
    assert not any(p.is_symlink() for p in paths)
    return {p.relative_to(root).as_posix(): digest(p.read_bytes()) for p in paths if p.is_file()}


def local(route, body=None):
    conn = HTTPConnection("127.0.0.1", 11434, timeout=180 if body else 5)
    try:
        conn.request(
            "POST" if body else "GET",
            "/api/" + route,
            json.dumps(body) if body else None,
            {"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        assert response.status == 200
        return json.loads(response.read())
    finally:
        conn.close()


def service():
    [entry] = [m for m in local("tags")["models"] if m["name"] == MODEL]
    active = local("ps")["models"]
    return dict(version=local("version"), installed=entry, active=active)


def loaded(info):
    assert info["installed"]["digest"] == DIGEST
    [row] = info["active"]
    assert row["name"] == MODEL and row["digest"] == DIGEST and row["context_length"] == 262144


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def snapshot(client, folder, phase, manifest=None):
    rows = client.submissions()
    save(folder / f"{phase}-submissions.json", rows)
    [row] = rows
    sid = row["id"]
    trace = client.trace(sid)
    save(folder / f"{phase}-trace.json", trace)
    usage = client.usage(sid)
    save(folder / f"{phase}-usage.json", usage)
    data = {}
    if row["run_id"]:
        run = client.run(row["run_id"])
        save(folder / f"{phase}-events.json", run.events())
        report = run.result_manifest()
        save(folder / f"{phase}-results.json", report)
        paths = run.artifacts()
        assert len(paths) == len(set(paths))
        for path in paths:
            ref = path.relative_to(folder / "state" / "runs" / run.id)
            assert len(ref.parts) > 2 and ref.parts[0] == "artifacts"
            name = Path(*ref.parts[2:]).as_posix()
            assert name not in data and ".." not in ref.parts
            data[name] = path.read_bytes()
            dest = folder / phase / ref
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as stream:
                stream.write(data[name])
        pub = report["publication"]
        assert paths == [run.file(f) for f in (pub["files"] if pub else [])]
        assert report == trace["result_manifest"]
        if pub and "manifest" in pub:
            [candidate] = [c for c in report["candidates"] if c["version"] == pub["version"]]
            assert candidate["files"] == [f"versions/{pub['version']}/{k}" for k in data]
            for name, ref in zip(data, candidate["files"]):
                assert run.file(ref).read_bytes() == data[name]
    save(folder / f"{phase}-files.json", {k: digest(v) for k, v in data.items()})
    for ref, value in (CASE if manifest is None else manifest).items():
        if ref.startswith("project/"):
            assert digest(client.original(sid, ref.removeprefix("project/"))) == value
    return trace, usage, data


def observe(client, folder, case, worker, request):
    start = time.monotonic()
    try:
        run = client.submit_prompt(
            request, worker=worker, project=case / "project", sole_model=True
        )
    except Exception as exc:
        first = dict(status="exception", phase="submit", error=type(exc).__name__, detail=str(exc))
        save(folder / "submit.json", dict(first, seconds=time.monotonic() - start))
    else:
        save(folder / "submit.json", dict(id=run.id, seconds=time.monotonic() - start))
        waiting = time.monotonic()
        try:
            result = run.wait(timeout=max(0, 660 - (waiting - start)), only=True)
            first = dict(status=result.status, id=result.id, phase="wait")
        except Exception as exc:
            first = dict(
                status="exception",
                id=run.id,
                phase="wait",
                error=type(exc).__name__,
                detail=str(exc),
            )
        first["wait_seconds"] = time.monotonic() - waiting
    first["seconds"] = time.monotonic() - start
    save(folder / "first.json", first)
    return first


def audit(trace, usage, worker, request):
    def rows(kind):
        return [e["data"] for e in trace["events"] if e["kind"] == kind]

    assert trace["request"]["goal"] == request
    assert trace["request"]["options"] == dict(
        queue_only=True,
        worker=worker,
        sole_model=True,
        check=None,
        format="auto",
        max_calls=16,
        deadline="10m",
        allow_cloud=False,
        documents=None,
        plan=True,
        preserve_recheck=False,
        protect_tree_recheck=False,
        shared_pool=False,
        has_project=True,
    )
    limit = dict(calls=16, deadline=trace["created"] + 600)
    assert rows("limits") == [limit]
    assert all(e["ts"] <= limit["deadline"] for e in trace["events"] if e["kind"] == "send")
    assert rows("selected") and all(
        a["model"] == MODEL
        and a["worker"] == worker
        and a["sole_model"]
        and a["reasoning"] == "auto"
        and a["endpoint"] == ENDPOINT
        and not a["provider"]
        for a in rows("selected")
    )
    assert rows("window") and all(a["window"] == 262144 for a in rows("window"))
    assert not rows("transport_error") and not any(
        a.get("unknown_occupancy") for a in rows("queue_stop")
    )
    current_grammar(trace)
    cancelled = {e["call"] for e in rows("not_sent")}
    sends = [e for e in rows("send") if e["call"] not in cancelled]
    assert all(e["payload"]["model"] == MODEL for e in sends)
    ids = [e["call"] for e in sends]
    assert len(set(ids)) == len(ids) and 0 < len(ids) <= 16
    for records in [
        rows("receive"),
        [s for s in rows("service") if s["call"] not in cancelled],
        usage["calls"],
    ]:
        assert sorted(ids) == sorted(a["call"] for a in records)
    inflight = {}
    for event in trace["events"]:
        row = event["data"]
        if event["kind"] == "send" and row["call"] not in cancelled:
            assert row["role"] not in inflight.values()
            inflight[row["call"]] = row["role"]
        elif event["kind"] == "receive":
            assert row["call"] in inflight and inflight.pop(row["call"]) == row["role"]
    assert not inflight
    counts = {a["call"]: a for a in usage["calls"]}
    for reply in rows("receive"):
        count = counts[reply["call"]]
        assert reply["identity"] == "match" and reply["model"] == MODEL
        raw = reply["usage"]
        assert (
            raw["prompt_tokens"] == count["input_tokens"]
            and raw["completion_tokens"] == count["generated_tokens"]
        )
        assert raw["total_tokens"] == count["input_tokens"] + count["generated_tokens"]
    for k in ["input_tokens", "generated_tokens"]:
        assert usage[k] == sum(row[k] for row in usage["calls"])
    ledger = reconcile(trace)
    assert (
        ledger["ceiling"] == 16
        and ledger["dispatched"] == len(ids)
        and not ledger["held"]
        and not ledger["discrepancies"]
    )
    return ledger


def check_tools(trace):
    """Bind executed operations to ordered native requests, even on failed attempts."""
    pending = {}
    for event in trace["events"]:
        row = event["data"]
        if event["kind"] == "receive" and row.get("tools"):
            pending[row["call"]] = (row["role"], list(row["tools"]), set())
        elif event["kind"] == "tool_result":
            assert row["call"] in pending
            role, tools, seen = pending[row["call"]]
            assert tools and role == row["role"]
            tool = tools.pop(0)
            assert tool["id"] == row["tool_call_id"] and tool["id"] not in seen
            seen.add(tool["id"])
            fn = tool["function"]
            assert fn["name"] == row["tool"]
            if row.get("write"):
                assert row["tool"] == "write_file"
                args = json.loads(fn["arguments"], object_pairs_hook=file_sets.unique)
                assert row["write"] == file_sets.identity(args["path"], args["content"].encode())
                if row["write_complete"]:
                    assert not tools
    missing = {key: [t.get("id") for t in tools] for key, (_, tools, _) in pending.items() if tools}
    if missing:
        raise ValueError(
            f"Proposed tools without execution receipts. Check for rejected calls: {missing}"
        )


def current_grammar(trace):
    """Both live cases require the grouped contract and current root reviews."""
    pub = trace["result_manifest"]["publication"]
    grouped = [e for e in trace["events"] if e["kind"] == "file_set"]
    if not grouped and not pub and not any(e["kind"] == "file_review" for e in trace["events"]):
        return
    assert len(grouped) == 1 and trace.get("run")
    root = trace["run"]["root_task_id"]
    if pub:
        assert pub["task"] == root
    slots = set()
    for event in trace["events"]:
        d = event["data"]
        if event["kind"] == "file_review":
            assert type(d.get("grammar")) is int and d["grammar"] == 2
            assert d["slot"] not in slots
            slots.add(d["slot"])
        if event["kind"] in ("send", "receive") and d["role"]["kind"] == "verify":
            assert (d["role"]["attempt"] in slots) == (d["role"]["task"] == root)


def check_delivery(trace, data):
    current_grammar(trace)
    check_tools(trace)
    report = trace["result_manifest"]
    pub = report["publication"]
    if not pub:
        assert not data
        return False
    assert (
        report["run_status"] == "completed" and pub["current"] and pub["complete"] and pub["intact"]
    )
    assert len(data) == 2
    [candidate] = [c for c in report["candidates"] if c["version"] == pub["version"]]
    assert candidate["complete"] and candidate["manifest"] == pub["manifest"]
    assert (
        list(data) == [e["path"] for e in pub["manifest"]] == [i["target"] for i in report["items"]]
    )
    assert all(
        e["sha256"] == digest(data[e["path"]]) and e["size"] == len(data[e["path"]])
        for e in pub["manifest"]
    )
    [binding] = [
        e["data"]
        for e in trace["events"]
        if e["kind"] == "file_review" and e["data"]["slot"] == pub["version"] + "-review"
    ]
    version = pub["version"]
    details = [
        json.loads(e["detail"])
        for e in trace["run_events"]
        if e["type"] == "check" and e["task_id"] == pub["task"]
    ]
    [check] = [c for c in details if c["attempt"] == version]
    assert (
        check["passed"] is True
        and check["verdict"] == "PASS"
        and check["files"] == candidate["files"]
    )
    reviews = [
        e["data"]
        for e in trace["events"]
        if e["kind"] == "receive" and e["data"]["role"].get("attempt") == version + "-review"
    ]
    last = reviews[-1]
    assert (
        last["role"]["kind"] == "verify"
        and file_sets.verdict(data, last["content"], grammar=binding["grammar"])[0] is True
    )
    writes = [
        e["data"]
        for e in trace["events"]
        if e["kind"] == "tool_result"
        and e["data"]["role"].get("attempt") == version
        and e["data"].get("write")
    ]
    assert len({e["call"] for e in writes}) == 1 and writes[-1]["write_complete"]
    assert all(e["tool"] == "write_file" for e in writes)
    assert sorted([e["write"] for e in writes], key=lambda e: e["path"]) == sorted(
        pub["manifest"], key=lambda e: e["path"]
    )
    return True


def evidence(case, worker, request, initial, reopened, freeze):
    trace, usage, data = initial
    final, totals, current = reopened
    assert (
        files(case) == freeze["case"]
        and freeze["head"] == command("git", "rev-parse", "HEAD")
        and not command("git", "status", "--porcelain")
    )
    ledger = audit(trace, usage, worker, request)
    assert ledger == audit(final, totals, worker, request) and usage == totals
    assert trace["result_manifest"] == final["result_manifest"] and data == current
    delivered = check_delivery(trace, data)
    assert check_delivery(final, current) == delivered
    return dict(ledger=ledger, delivery=delivered)


def main(case, folder):
    import myrmia

    assert __debug__
    assert Path(myrmia.__file__).resolve() == Path("myrmia/__init__.py").resolve()
    assert not command("git", "status", "--porcelain")
    os.umask(0o077)
    assert not folder.resolve().is_relative_to(case.resolve())
    folder.mkdir(mode=0o700)
    manifest = files(case)
    assert manifest in (CASE, SECOND)
    request = (case / "request.txt").read_bytes().decode()
    freeze = dict(
        head=command("git", "rev-parse", "HEAD"),
        launch=digest(Path(__file__).read_bytes()),
        case=manifest,
        case_id=1 if manifest == CASE else 2,
        utc=time.time(),
        python=sys.version,
        host=platform.platform(),
        hardware=command("sysctl", "machdep.cpu.brand_string", "hw.memsize", "hw.ncpu"),
        policy=digest(Path("plans/allocation/queued-trial.md").read_bytes()),
        second_policy=digest(Path("plans/allocation/second-queued-trial.md").read_bytes()),
    )
    save(folder / "freeze.json", freeze)
    before = service()
    before.update(
        disk=shutil.disk_usage(folder).free,
        free_percent=int(re.search(r"(\d+)%", command("memory_pressure", "-Q"))[1]),
    )
    save(folder / "setup.json", before)
    assert before["installed"]["digest"] == DIGEST
    assert before["disk"] >= 20 * 2**30 and before["free_percent"] >= 15
    if not before["active"]:
        save(folder / "load.json", local("generate", dict(model=MODEL, stream=False)))
    ready = service()
    save(folder / "ready.json", ready)
    loaded(ready)
    with Client(folder / "state") as client:
        assert not client.submissions() and MODEL in client.discover(endpoint=ENDPOINT)
        worker = client.add_worker(MODEL, endpoint=ENDPOINT)
        save(folder / "attempt.json", dict(worker=worker, utc=time.time()))
        outcome = observe(client, folder, case, worker, request)
        print(outcome, flush=True)
        checks = dict(
            first=outcome["status"],
            within_observation_limit=outcome["seconds"] <= 660,
            correctness="unassessed",
            errors=[],
        )

        def capture(c, phase):
            try:
                return snapshot(c, folder, phase, manifest)
            except Exception as exc:
                checks["errors"].append(f"{phase}: {type(exc).__name__} {exc}")

        initial = capture(client, "initial")
    try:
        after = service()
        save(folder / "after.json", after)
        loaded(after)
    except Exception as exc:
        checks["errors"].append(f"post-trial service: {type(exc).__name__} {exc}")
    final = None
    try:
        with Client(folder / "state") as reopened:
            final = capture(reopened, "reopened")
    except Exception as exc:
        checks["errors"].append(f"reopen: {type(exc).__name__} {exc}")
    grade = folder / "blind"
    grade.mkdir()
    try:
        if final:
            current = final[2]
            for name, raw in current.items():
                path = grade / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as f:
                    f.write(raw)
            assert files(grade) == {k: digest(v) for k, v in current.items()}
        if initial and final:
            if "id" in outcome:
                submitted = json.loads((folder / "submit.json").read_bytes())
                assert (
                    submitted["id"] == outcome["id"] == initial[0]["run_id"] == final[0]["run_id"]
                )
            checks.update(evidence(case, worker, request, initial, final, freeze))
    except Exception as exc:
        import traceback

        checks["errors"].append(traceback.format_exc())
        print(type(exc).__name__, str(exc))
    checks["verified_delivery"] = bool(
        not checks["errors"]
        and checks["within_observation_limit"]
        and checks["first"] == "completed"
        and checks.get("delivery")
    )
    save(folder / "checks.json", checks)
    print("Verified delivery", checks["verified_delivery"])
    if checks["errors"]:
        raise SystemExit("Observation checks failed. Keep the original attempt.")


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 3:
        sys.exit("Use python -m benchmarks.queued_trial CASE NEW_PRIVATE_DIRECTORY without -O")
    main(*[Path(x).resolve() for x in sys.argv[1:]])
