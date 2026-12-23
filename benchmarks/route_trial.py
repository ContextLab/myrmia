"""One paired local trial. Capture and reconcile deliveries without scoring them."""

from functools import partial
import json
from pathlib import Path
import re
import sys

from myrmia import child_assignment, file_sets, route_agreement
from benchmarks import assignment, queued_trial as trial
from benchmarks.paired_recovery import rows
from benchmarks.work_order.protocol import decode
from benchmarks.work_order.run import read as read, revision

ROOT = Path("plans/allocation/route-agreement")
BASE = Path(".benchmarks/route-agreement")
OUT = BASE / "attempt"
GROUPS = {"east": 6, "west": 6, "source": 4}
VERSIONS = {"A": 0, "B": 1}


def questions(base=None):
    lines = (ROOT / "cases.sha256").read_text().splitlines()
    hashes = {name: digest for digest, name in (line.split() for line in lines)}
    assert len(lines) == len(GROUPS) and set(hashes) == {f"{g}.json" for g in GROUPS}
    cases = []
    for group, size in GROUPS.items():
        name = group + ".json"
        raw = ((base or BASE) / name).read_bytes()
        assert trial.digest(raw) == hashes[name], name
        items = decode(raw)
        assert isinstance(items, list) and len(items) == size
        ordered = sorted(items, key=lambda item: item["id"])
        for i, case in enumerate(ordered, 1):
            assert case["id"] == f"{group[0]}{i}" and case["prompt"].strip()
            assert "expected" in case and "checks" in case
            files = case.get("files", {})
            assert isinstance(files, dict) and bool(files) == (group == "source")
            assert all(isinstance(text, str) for text in files.values())
            cases.append(case)
    return cases


def schedule(cases):
    return {
        case["id"] + arm: case for i, case in enumerate(cases) for arm in ("BA" if i % 2 else "AB")
    }


def register():
    pin = revision()
    assert child_assignment.VERSION == route_agreement.VERSION == 0
    assert Path(route_agreement.__file__).resolve() == Path("myrmia/route_agreement.py").resolve()
    order = list(schedule(questions()))
    assert len(order) == 32
    return dict(
        **pin,
        settings=assignment.OPTIONS,
        versions=VERSIONS,
        model=trial.MODEL,
        reasoning="auto",
        endpoint=trial.ENDPOINT,
        digest=trial.DIGEST,
        window=262144,
        service="0.40.25",
        inputs={
            str(path): trial.digest(path.read_bytes())
            for path in (ROOT / "README.md", ROOT / "cases.sha256")
        },
        order=order,
    )


def _unfinished(payload, finish):
    """The adapter rejects these replies before inspecting native tools."""
    if finish == "length":
        return (
            f"Generation reached the {payload['max_tokens']:,}-token limit. "
            "This turn ended without a complete response."
        )
    if finish == "content_filter":
        return "The provider filtered the response."
    if finish not in ("stop", "tool_calls"):
        return f"Incomplete model turn ({finish})"
    return None


def _draft_refused(trace, reply, payload, reason):
    # Drafts have no attempt. A truncated draft may be discarded, leaving
    # a fully qualified request to proceed with its original assignment.
    if reply["role"]["kind"] != "draft" or payload.get("tools"):
        return False
    if reply["finish"] == "length":
        events = iter(trace["events"])
        for event in events:
            if event["kind"] == "receive" and event["data"]["call"] == reply["call"]:
                break
        following = next((e for e in events if e["kind"] != "clock"), None)
        if following and following["kind"] == "discarded_plan":
            return following["data"] == dict(reason=reason)
    if reason is None:
        rounds = len(rows(trace, "receive"))
        reason = (
            f"tool call after {rounds} round(s) without completion: "
            + json.dumps(reply["tools"])[:500]
        )
    error = trace["events"][-1]
    return (
        trace["status"] == "stopped"
        and not trace["run_id"]
        and rows(trace, "send")[-1]["call"] == reply["call"]
        and error["kind"] == "error"
        and error["data"] == dict(type="ValueError", message=reason)
    )


def check_tools(trace):
    # Invalid groups fail before executing even their first operation. Keep the
    # full proposal in the trace, but require receipts only for executed tools.
    attempts = {a["id"]: a for a in trace["attempts"]}
    payloads = {s["call"]: s["payload"] for s in rows(trace, "send")}
    turns = {s["call"]: s["turn"] for s in rows(trace, "service")}
    received = rows(trace, "receive")
    executed = {result["call"] for result in rows(trace, "tool_result")}
    last = {r["role"].get("attempt"): r["call"] for r in received}
    rejected = set()
    for reply in received:
        if not reply["tools"] or reply["call"] in executed:
            continue
        aid = reply["role"].get("attempt")
        if last[aid] != reply["call"]:
            continue
        payload = payloads[reply["call"]]
        reason = _unfinished(payload, reply["finish"])
        if reason is not None and turns[reply["call"]] != "incomplete":
            continue
        if aid is None:
            if _draft_refused(trace, reply, payload, reason):
                rejected.add(reply["call"])
            continue
        a = attempts.get(aid, {})
        if a.get("status") != "failed":
            continue
        error = a.get("error") or ""
        if reason is not None:
            if error == reason:
                rejected.add(reply["call"])
        elif error in (
            "Mixed command and native tools",
            "Invalid decision or tool turn",
            "Invalid or mixed decision request",
            "Malformed native tool call",
            "Malformed file-set response",
            "Expected a final acknowledgement after the file set",
            "Invalid review continuation",
        ) or error.startswith(("Invalid file set:", "tool call after ")):
            rejected.add(reply["call"])
    trial.check_tools(
        dict(
            events=[
                e
                for e in trace["events"]
                if e["kind"] != "receive" or e["data"]["call"] not in rejected
            ]
        )
    )


def check_publication(trace, files):
    report = trace["result_manifest"] or {}
    pub = report.get("publication")
    if not pub:
        assert not files
        return
    root = trace["run"]["root_task_id"]
    version = pub["version"]
    assert pub["current"] and pub["task"] == root and trace["run"]["status"] == "completed"
    [candidate] = [item for item in report["candidates"] if item["version"] == version]
    assert candidate["task"] == root
    assert candidate["files"] == [f"versions/{version}/{k}" for k in files]
    checks = [
        decode(event["detail"])
        for event in trace["run_events"]
        if event["type"] == "check" and event["task_id"] == root
    ]
    assert checks and checks[-1]["attempt"] == version
    [check] = [c for c in checks if c["attempt"] == version]
    assert check["passed"] is True and check["verdict"] == "PASS"
    assert check["files"] == candidate["files"]
    slot = version + "-review"
    reviews = [r for r in rows(trace, "receive") if r["role"].get("attempt") == slot]
    assert reviews and reviews[-1]["role"]["kind"] == "verify"
    review = reviews[-1]
    assert review["role"]["task"] == root and review["finish"] == "stop" and not review["tools"]
    assert re.search(r"(?im)^\s*PASS\b", review["content"])
    # The controller records at most 2,000 characters of a passing review.
    assert review["content"].strip()[:2000] == check["evidence"]
    if rows(trace, "file_set"):
        assert candidate["complete"] and candidate["manifest"] == pub["manifest"]
        [binding] = [b for b in rows(trace, "file_review") if b["slot"] == slot]
        raw = {name: text.encode() for name, text in files.items()}
        assert file_sets.verdict(raw, review["content"], grammar=binding["grammar"])[0] is True
        writes = [
            t
            for t in rows(trace, "tool_result")
            if t["role"].get("attempt") == pub["version"] and t["write"]
        ]
        assert len({t["call"] for t in writes}) == 1 and writes[-1]["write_complete"]
        assert sorted((t["write"] for t in writes), key=lambda f: f["path"]) == sorted(
            pub["manifest"], key=lambda f: f["path"]
        )


def check_binding(trace, sources):
    [bound] = rows(trace, "route_bound")
    [before, after] = rows(trace, "requirements")
    [effective] = rows(trace, "requested_files")
    assert before["qualification"] == "unresolved" and not before["outputs"]
    assert effective["filenames"] == bound["filenames"] and not effective.get("confirmed")
    assert after["outputs"] == ["named file"] and not rows(trace, "owner_suggestion")
    [draft] = [s for s in rows(trace, "send") if s["role"]["kind"] == "draft"]
    [reply] = [r for r in rows(trace, "receive") if r["call"] == draft["call"]]
    assert draft["call"] == bound["call"] and reply["complete_plan"] and reply["finish"] == "stop"
    if sources:
        message = draft["payload"]["messages"][-1]["content"]
        overview = decode(message.rsplit("\n", 1)[-1])
        assert overview["next"] is None and overview["count"] == len(sources)
        samples = overview["samples"]
        assert len(samples) == len(sources)
        for file in trace["files"]:
            [sample] = [s for s in samples if s["id"] == file["id"]]
            assert sample["start"] == 0 and sample["next"] is None
            assert sample["text"] == sources[file["path"]]


def verify_case(case, data, arm, *, level="auto", project=False):
    count = assignment.verify_receipts(case, data, level=level, project=project)
    trace = data["trace"]
    opts = trace["request"]["options"]
    assert opts.get("route_agreement", 0) == VERSIONS[arm]
    assert not any(
        opts.get(k)
        for k in ("child_assignment", "documents", "preserve_recheck", "protect_tree_recheck")
    )
    assert all(
        a["finished_at"] and a["status"] in ("charged", "cancelled", "failed", "late")
        for a in trace["attempts"]
    )
    # A token-limit finish is a settled reply even though the timing sample
    # is incomplete. gate.terminal rejects unsettled calls and timeouts.
    assert all(s["complete"] == (s["turn"] != "incomplete") for s in rows(trace, "service"))
    assert data["usage"]["priced_subtotal_usd"] == 0
    assert data["candidate_digests"] == data["digests"]
    sources = case.get("files", {})
    assert len(trace["files"]) == len(sources)
    assert (
        data["original_digests"]
        == {p: trial.digest(text.encode()) for p, text in sources.items()}
        == {entry["path"]: entry["sha256"] for entry in trace["files"]}
    )
    if rows(trace, "route_bound"):
        assert arm == "B"
        check_binding(trace, sources)
    check_tools(trace)
    check_publication(trace, data["files"])
    return count


def observe(folder, case, arm):
    return assignment.observe(
        folder,
        case,
        experiment=route_agreement,
        version=VERSIONS[arm],
        verify=partial(verify_case, arm=arm),
    )


def run():
    assignment.batch(
        BASE,
        OUT,
        register,
        lambda: schedule(questions()),
        lambda folder, case, key: observe(folder, case, key[-1]),
    )


if __name__ == "__main__":
    if sys.argv[1:] != ["run"]:
        raise SystemExit("Use run for a new one-shot attempt.")
    run()
