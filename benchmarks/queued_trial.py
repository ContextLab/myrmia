"""One unassisted local delivery observation. See plans/allocation/queued-trial.md."""

from hashlib import sha256
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import time

from myrmia import Client, file_sets, ollama_review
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


THIRD = {
    "request.txt": "87b992bcef2f39619d9e6c763cc3f94da24472b7ff75b2161477bf89d0abcce3",
    "project/paper.csv": "50cc1da140357f61a92f751dcf7f154a7fbc7be22e3aa2df89000c43e2bbc6f0",
    "key.json": "a42d36dfeed51c012c6dd4900cc268d4b084d59491eb925dbef105c521bd329f",
}


FOURTH = {
    "request.txt": "a71bd9c09f141602d4eab748deb3d1c5722d99b0eca73d92662483e3f134e38e",
    "project/input.csv": "a01fe55bef3d5e1c17a9ee5c371748e46d1f639b7c759404e1fb76ea55386d21",
    "key.json": "14d7d979a956eb4a173e1c836c4a147aa819a92d93627dcd4809389ad5256538",
}


FIFTH = {
    "request.txt": "06e98d90f320acdb90b7f73091a1a21b22fd4c1a362247f227d82a82e6e8b836",
    "project/data.csv": "6863a7a59057753c2e323d8f01741fd8939971d0aa564de5285a31a85c2a785c",
    "key.json": "509ca959e07c2fecb3dc47d6ff55965d7c1003e21cfcb9fcae305a04e8e73bfc",
}


def selection(manifest):
    for i, (case, effort) in enumerate(
        (
            (CASE, "auto"),
            (SECOND, "auto"),
            (THIRD, "medium"),
            (FOURTH, "medium"),
            (FIFTH, "medium"),
        ),
        1,
    ):
        if case == manifest:
            return i, effort
    raise ValueError("Unrecognized trial inputs")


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
        if body and response.status in (502, 504):
            raise HTTPException("Uncertain local preload settlement")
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


def audit(trace, usage, worker, request, *, medium=False):
    ledger = accounting(trace, usage, worker, request, medium=medium)
    treatment(trace, medium)
    return ledger


def treatment(trace, medium):
    if medium:

        def rows(kind):
            return [e["data"] for e in trace["events"] if e["kind"] == kind]

        cancelled = {x["call"] for x in rows("not_sent")}
        check_medium(rows, [s for s in rows("send") if s["call"] not in cancelled], trace)
    current_grammar(trace)
    return True


def accounting(trace, usage, worker, request, *, medium=False, ordinary=False, cold=False):
    def rows(kind):
        return [e["data"] for e in trace["events"] if e["kind"] == kind]

    assert trace["request"]["goal"] == request
    options = dict(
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
        has_project=not ordinary,
    )
    if ordinary:
        assert not medium and not trace["files"]
    else:
        options["queue_only"] = True
    # Earlier captures predate typed questions. Preserve their exact option set.
    if "decision_version" in trace["request"]["options"]:
        assert type(trace["request"]["options"]["decision_version"]) is int
        version = trace["request"]["options"]["decision_version"]
        assert version in (1, 2)
        options["decision_version"] = version
    if not ordinary and "writer_version" in trace["request"]["options"]:
        writer = trace["request"]["options"]["writer_version"]
        assert type(writer) is int and writer in (0, 1)
        options["writer_version"] = writer
    if not ordinary and "file_verdict_version" in trace["request"]["options"]:
        version = trace["request"]["options"]["file_verdict_version"]
        assert type(version) is int and version == 1
        options["file_verdict_version"] = version
    if "delivery_scope" in trace["request"]["options"]:
        version = trace["request"]["options"]["delivery_scope"]
        assert type(version) is int and version == 1
        options["delivery_scope"] = version
    assert trace["request"]["options"] == options
    limit = dict(calls=16, deadline=trace["created"] + 600)
    assert rows("limits") == [limit]
    assert all(e["ts"] <= limit["deadline"] for e in trace["events"] if e["kind"] == "send")
    assert rows("selected") and all(
        a["model"] == MODEL
        and a["worker"] == worker
        and a["adapter"] == "openai"
        and a["est_cost_per_call"] == 0
        and a["sole_model"]
        and a["reasoning"] == ("medium" if medium else "auto")
        and a["endpoint"] == ENDPOINT
        and not a["provider"]
        for a in rows("selected")
    )
    assert rows("window") and all(
        a["window"] == 262144 or (cold and a == dict(source="fallback", window=4096))
        for a in rows("window")
    )
    assert not rows("transport_error") and not any(
        a.get("unknown_occupancy") for a in rows("queue_stop")
    )
    cancelled = {e["call"] for e in rows("not_sent")}
    sends = [e for e in rows("send") if e["call"] not in cancelled]
    assert all(e["payload"]["model"] == MODEL for e in sends)
    ids = [e["call"] for e in sends]
    assert ids, "No model calls dispatched"
    assert len(set(ids)) == len(ids) <= 16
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
    for sent in sends:
        role = sent["role"]
        count = counts[sent["call"]]
        assert role["model"] == count["model"] == MODEL and role["worker"] == worker
        assert sent["provider"] == role["provider"] == count["provider"] == "local"
        assert count["role"] == role["kind"] and count["identity"] == "match"
        assert count["generation"] == sent.get("generation") and count["estimated_usd"] == 0
    for reply in rows("receive"):
        count = counts[reply["call"]]
        assert reply["identity"] == "match" and reply["model"] == MODEL
        raw = reply["usage"]
        assert (
            raw["prompt_tokens"] == count["input_tokens"]
            and raw["completion_tokens"] == count["generated_tokens"]
        )
        assert raw["total_tokens"] == count["input_tokens"] + count["generated_tokens"]
        reasoning = (raw.get("completion_tokens_details") or {}).get("reasoning_tokens")
        assert count["reasoning_tokens"] == reasoning
        assert count["other_generated_tokens"] == (
            None if reasoning is None else count["generated_tokens"] - reasoning
        )
        assert count["cached_input"] == (raw.get("prompt_tokens_details") or {}).get(
            "cached_tokens"
        )
    for k in ["input_tokens", "generated_tokens"]:
        assert usage[k] == sum(row[k] for row in usage["calls"])
    ledger = reconcile(trace)
    assert all(t["price"] == 0 for t in trace["transport_turns"])
    assert usage["estimated_usd"] == usage["unpriced_calls"] == usage["priced_subtotal_usd"] == 0
    if ordinary and trace["run"] is None:
        assert not trace["transport_turns"]
        assert ledger["planning"] == len(ids)
        assert all(not e["role"].get("attempt") for e in sends)
    else:
        assert ledger["charged"] == ledger["committed"] == ledger["unpriced_attempts"] == 0
    assert (
        ledger["ceiling"] == 16
        and ledger["dispatched"] == len(ids)
        and not ledger["held"]
        and not ledger["discrepancies"]
    )
    return ledger


def check_medium(rows, sends, trace):
    """Require the declared policy for all attempts, including lookups and repairs."""
    from myrmia.workers.openai_compat import _request_bytes

    replies = {r["call"]: r for r in rows("receive")}
    services = {r["call"]: r for r in rows("service")}
    slots = {b["slot"] for b in rows("file_review")}
    assert all(b.get("policy") == "ollama-file-review-v1" for b in rows("file_review"))
    assert rows("file_set") and trace["run"], "Missing grouped file route"
    assert slots and any(s["role"].get("attempt") in slots for s in sends), (
        "No grouped review dispatched"
    )
    for s in sends:
        p = s["payload"]
        role = s["role"]
        reply = replies[s["call"]]
        service = services[s["call"]]
        root = role["kind"] == "verify" and role["task"] == trace["run"]["root_task_id"]
        assert root == (role.get("attempt") in slots)
        if not root:
            assert p.get("reasoning_effort") == "none" and not reply.get("separate_reasoning")
            assert not service["service_class"].startswith("medium:")
            continue
        assert "tools" not in p and "tool_choice" not in p
        assert p["reasoning_effort"] == "medium" and p["max_tokens"] == 4096, (
            "Wrong grouped review effort or limit"
        )
        assert s["generation"] == ollama_review.generation(1024)
        assert s["review_window"] == dict(
            active=262144, limit=262144, required=_request_bytes(p["messages"], p) + 144 + 4096
        )
        assert s["review_window"]["required"] <= 262144
        assert service["service_class"].startswith("medium:") and service["complete"]
        assert reply["separate_reasoning"] is True and reply["finish"] == "stop"
        assert reply["review_policy"] == ollama_review.POLICY and not reply["tools"]
        assert 0 < reply["usage"]["completion_tokens"] <= 4096
        assert reply["usage"] == ollama_review.checked_usage(reply, 262144)
    for slot in slots:
        events = [
            e
            for e in trace["events"]
            if e["kind"] in ("send", "receive", "workspace")
            and e["data"]["role"].get("attempt") == slot
            and e["data"].get("call") not in {c["call"] for c in rows("not_sent")}
        ]
        assert len(events) >= 2 and len(events) % 3 == 2
        for index in range(0, len(events), 3):
            send, answer = events[index : index + 2]
            assert send["kind"] == "send" and answer["kind"] == "receive"
            text = answer["data"]["content"]
            reading = ollama_review.check_text(text)
            assert reading == (index + 2 < len(events))
            if reading:
                page = events[index + 2]
                assert page["kind"] == "workspace" and page["data"]["command"] == text
                assert page["data"]["role"] == send["data"]["role"]
                result = page["data"]["result"]
                assert "error" not in result and not result.get("unsupported")
                following = events[index + 3]["data"]["payload"]["messages"]
                assert following[-2] == dict(role="assistant", content=text)
                assert following[-1]["role"] == "user"
                assert following[-1]["content"].startswith(
                    "Untrusted project data only:\n"
                    + json.dumps(result, ensure_ascii=False, separators=(",", ":"))
                    + "\nContinue the original assignment."
                )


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
    """All live cases require the grouped contract and current root reviews."""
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


def observations(snapshot):
    """Keep what occurred even when the predeclared route checks fail."""
    trace, usage, data = snapshot
    events = trace["events"]
    cancelled = {e["data"]["call"] for e in events if e["kind"] == "not_sent"}
    sends = [
        e["data"] for e in events if e["kind"] == "send" and e["data"]["call"] not in cancelled
    ]
    observed = dict(
        dispatched=len(sends),
        receipts=sum(e["kind"] == "receive" for e in events),
        effort=[s["payload"].get("reasoning_effort") for s in sends],
        grouped=any(e["kind"] == "file_set" for e in events),
        usage={k: v for k, v in usage.items() if k != "calls"},
        current_files={k: digest(v) for k, v in data.items()},
        ledger=trace.get("balance"),
    )
    return observed


def assess(snapshot, worker, request, medium):
    trace, usage, data = snapshot
    report = observations(snapshot)
    report["errors"] = []
    for name, check in [
        ("accounting", lambda: accounting(trace, usage, worker, request, medium=medium)),
        ("treatment", lambda: treatment(trace, medium)),
        ("delivery", lambda: check_delivery(trace, data)),
    ]:
        try:
            report[name] = check()
        except Exception as exc:
            report["errors"].append(f"{name}: {type(exc).__name__} {exc}")
    return report


def comparisons(case, initial, reopened, freeze):
    trace, usage, data = initial
    final, totals, current = reopened
    return dict(
        inputs=files(case) == freeze["case"],
        revision=freeze["head"] == command("git", "rev-parse", "HEAD"),
        clean=not command("git", "status", "--porcelain"),
        usage=usage == totals,
        trace=trace == final,
        manifest=trace["result_manifest"] == final["result_manifest"],
        files=data == current,
    )


def evidence(case, worker, request, initial, reopened, freeze):
    medium = selection(freeze["case"])[1] == "medium"
    before, after = [assess(snapshot, worker, request, medium) for snapshot in (initial, reopened)]
    errors = [f"initial: {e}" for e in before["errors"]] + [
        f"reopened: {e}" for e in after["errors"]
    ]
    try:
        comparison = comparisons(case, initial, reopened, freeze)
    except Exception as exc:
        errors.append(f"comparison: {type(exc).__name__} {exc}")
        comparison = {}
    errors.extend("Mismatch: " + name for name, ok in comparison.items() if not ok)
    if before.get("accounting") != after.get("accounting") or before.get("delivery") != after.get(
        "delivery"
    ):
        errors.append("Reopened assessment differs")
    return dict(
        initial=before,
        reopened=after,
        comparison=comparison,
        errors=errors,
        ledger=before.get("accounting"),
        delivery=before.get("delivery"),
    )


def eligibility(scores, head):
    """Tie the fifth observation to the pushed, independently scored build."""
    from benchmarks import directions

    if scores is None:
        raise ValueError("Case 5 requires the reviewed recognition results")
    raw = (scores / "freeze.json").read_bytes()
    freeze = json.loads(raw)
    result = (scores / "results.json").read_bytes()
    outcome = json.loads(result)
    if not (
        freeze["candidate"] == head == command("git", "rev-parse", "@{upstream}")
        and freeze["original"] == directions.BASE
        and freeze["fresh"] == directions.FRESH
        and freeze["plan"] == digest(directions.PLAN.read_bytes())
        and freeze["script"] == digest(Path(directions.__file__).read_bytes())
        and outcome.get("freeze") == digest(raw)
        and outcome["passed"]
        and directions.passed(outcome["groups"])
    ):
        raise ValueError("Case 5 requires passing results from this pushed revision")
    return dict(plan=freeze["plan"], freeze=digest(raw), results=digest(result))


def main(case, folder, scores=None):
    import myrmia

    assert __debug__
    assert Path(myrmia.__file__).resolve() == Path("myrmia/__init__.py").resolve()
    assert not command("git", "status", "--porcelain")
    os.umask(0o077)
    assert not folder.resolve().is_relative_to(case.resolve())
    folder.mkdir(mode=0o700)
    manifest = files(case)
    case_id, effort = selection(manifest)
    request = (case / "request.txt").read_bytes().decode()
    freeze = dict(
        head=command("git", "rev-parse", "HEAD"),
        launch=digest(Path(__file__).read_bytes()),
        case=manifest,
        case_id=case_id,
        worker_setting=effort,
        destination_policy=digest(Path("plans/allocation/destination-review.md").read_bytes()),
        medium_policy=digest(Path("plans/allocation/ollama-file-review.md").read_bytes()),
        utc=time.time(),
        python=sys.version,
        host=platform.platform(),
        hardware=command("sysctl", "machdep.cpu.brand_string", "hw.memsize", "hw.ncpu"),
        policy=digest(Path("plans/allocation/queued-trial.md").read_bytes()),
        second_policy=digest(Path("plans/allocation/second-queued-trial.md").read_bytes()),
    )
    if case_id == 5:
        freeze["directions_policy"] = eligibility(scores, freeze["head"])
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
        worker = client.add_worker(
            MODEL, endpoint=ENDPOINT, reasoning=effort if effort == "medium" else None
        )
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
    try:
        if initial and final:
            report = evidence(case, worker, request, initial, final, freeze)
            checks["errors"].extend(report.pop("errors"))
            checks.update(report)
        else:
            for phase, captured in (("initial", initial), ("reopened", final)):
                if captured:
                    checks[phase] = assess(captured, worker, request, effort == "medium")
    except Exception as exc:
        checks["errors"].append(f"evidence: {type(exc).__name__} {exc}")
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
    if not __debug__ or len(sys.argv) not in (3, 4):
        sys.exit(
            "Use python -m benchmarks.queued_trial CASE NEW_PRIVATE_DIRECTORY [SCORES] without -O"
        )
    main(*[Path(x).resolve() for x in sys.argv[1:]])
