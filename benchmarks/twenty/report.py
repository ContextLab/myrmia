"""Make a portable public record from local evidence and adjudicated grades."""

import json
from pathlib import Path
from observe import digest, read

ROOT = Path(__file__).resolve().parents[2] / "plans/allocation/twenty-results"
VIEW = Path(__file__).with_name("viewer.html")


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def page(data):
    # Literal model and file text must not terminate the inert JSON script tag.
    return VIEW.read_text(encoding="utf-8").replace(
        "__RECORDS__", compact(data).replace("<", r"\u003c")
    )


def timeline(trace, run_events, base):
    out = []
    for e in trace["events"]:
        out.append(dict(at=round(e["ts"] - base, 5), kind=e["kind"], data=e["data"], id=e["id"]))
    for e in run_events:
        out.append(
            dict(
                at=round(e["ts"] - base, 5),
                kind="run / " + e["type"],
                data=e["detail"],
                task=e["task_id"],
                id=e["id"],
            )
        )
    return sorted(out, key=lambda e: e["at"])


def harness_calls(events):
    sends = [e for e in events if e["kind"] == "send"]
    replies = {e["data"]["call"]: e for e in events if e["kind"] == "receive"}
    service = {e["data"]["call"]: e["data"] for e in events if e["kind"] == "service"}
    checks = {e["data"]["attempt"]: e["data"] for e in events if e["kind"] == "run / check"}
    calls = []
    for e in sends:
        send = e["data"]
        uid = send["call"]
        role = send["role"]
        response = replies.get(uid, {}).get("data", {})
        call = dict(
            id=uid,
            role=role["kind"],
            task=role.get("task"),
            attempt=role.get("attempt"),
            start=e["at"],
            elapsed=service.get(uid, {}).get("elapsed_s"),
            queue=send.get("queue_s"),
            cutoff=send["timeout_s"],
            generation=send.get("generation"),
            payload=send["payload"],
            basis=send.get("basis_sources"),
            prior=send.get("prior_drafts"),
            finish=response.get("finish"),
            identity=response.get("identity"),
            reported=response.get("model"),
            reply=response.get("content"),
            usage=response.get("usage"),
            phases=response.get("phases"),
        )
        if "arithmetic" in send:
            call["arithmetic"] = send["arithmetic"]
        if role["kind"] == "verify" and role.get("attempt"):
            # Only the last response in a continued review is judged.
            if not any(
                s["at"] > e["at"] and s["data"]["role"].get("attempt") == role["attempt"]
                for s in sends
            ):
                call["check"] = checks.get(role["attempt"].removesuffix("-review"))
        calls.append(call)
    return calls


def capture(p, arm, spec, counts):
    first = read(p / "first.json")
    args = read(p / "ask.json")
    start = read(p / "start.json")
    assert start["freeze"] == digest("freeze.json")
    server = read(p.parent / "setup.json")
    model = server["models"][0]["id"]
    assert Path(model).name == spec["model"]
    setup = dict(
        group=p.parent.name,
        model=model,
        worker=server["models"][0]["meta"],
        startup=server["seconds"],
        build=spec["builds"].get(arm),
        started=start["utc"],
    )
    artifacts = [f.read_bytes().decode() for f in sorted(p.glob("opened-*"))]
    tasks = []
    if arm == "direct":
        calls = []
        events = []
        if first["status"] != "overflow":
            call = dict(
                id="direct",
                role="direct",
                payload=args,
                elapsed=first["seconds"],
                cutoff=600,
                reply=first.get("text"),
                finish=first.get("finish"),
                reported=first.get("model"),
                identity="match" if model == first.get("model") else "unknown",
                usage=first.get("usage"),
                phases=first.get("timings"),
            )
            calls.append(call)
            events = [
                dict(at=0, kind="direct request", data=args),
                dict(at=first["seconds"], kind="direct outcome", data=first),
            ]
    else:
        t = read(p / "trace.json")
        run_events = read(p / "events.json") if (p / "events.json").exists() else []
        events = timeline(t, run_events, start["utc"])
        calls = harness_calls(events)
        tasks = t["tasks"]
        setup.update(
            submission=t["id"],
            created=t["created"],
            request=t["request"],
            files=t["files"],
            status=t["status"],
            run=t["run"],
            pending=t["pending"],
            usage=read(p / "usage.json"),
        )
    for call in calls:
        visible = counts.get(str(p), {}).get(call["id"])
        completion = (call["usage"] or {}).get("completion_tokens")
        call.update(
            visible_estimate=visible,
            remainder_estimate=completion - visible
            if visible is not None and completion is not None
            else None,
        )
    result = dict(
        setup=setup,
        first=first,
        args=args,
        calls=calls,
        artifacts=artifacts,
        tasks=tasks,
        events=events,
    )
    raw = compact(result).replace(model, spec["model"])
    for token in (
        "/Users/",
        "/private/var/",
        "/var/folders/",
        "<think>",
        "reasoning_content",
        "Bearer ",
        "sk-proj-",
    ):
        if token in raw:
            raise ValueError(f"Inspect {p} before export: {token}")
    return json.loads(raw)


def build():
    spec = read("freeze.json")
    assert all(digest(k) == v for k, v in spec["hashes"].items())
    cases = read("cases.json")
    counts = read("counts.json")
    grades = read("adjudicated.json")
    for case in cases:
        case["runs"] = {}
    for b in spec["order"]:
        for i in b["ids"]:
            p = Path(b["group"]) / f"{i:02}"
            record = capture(p, b["arm"], spec, counts)
            record.update(grades[str(p)])
            for call, note in zip(record["calls"], record.pop("notes"), strict=True):
                call["note"] = note
            cases[i - 1]["runs"][b["arm"]] = record
    data = dict(freeze=spec, cases=cases)
    (ROOT / "observations.json").write_text(compact(data) + "\n", encoding="utf-8")
    (ROOT / "index.html").write_text(page(data), encoding="utf-8")


if __name__ == "__main__":
    build()
