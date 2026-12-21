"""Derive shareable measurements without releasing the source documents or replies."""

from pathlib import Path
import json
import hashlib
import shutil
import tempfile
from myrmia import Client

from audit import read, digest, audit, replay, assignments


def reopen(path, trace):
    """Only inspect copies. No replacement ask, reconnect or retry."""
    with tempfile.TemporaryDirectory() as folder:
        state = Path(folder) / "copy"
        shutil.copytree(path / "state", state)
        with Client(state) as c:
            (sub,) = c.submissions()
            for name, body in read(path / "ask.json").get("files", {}).items():
                assert c.original(sub["id"], name) == body.encode()
            artifacts = c.run(sub["run_id"]).artifacts() if sub["run_id"] else []
            captures = sorted(path.glob("opened-*"))
            assert sorted(f.read_bytes() for f in artifacts) == sorted(
                f.read_bytes() for f in captures
            )
            reopened = c.trace(sub["id"])
            assert reopened["events"] == trace["events"]
            joined = reopened["balance"]
            assert not joined["discrepancies"], (path, joined)
            if path.parent.name == "paired" and "linked_turns" in joined:
                assert joined["linked_turns"] == len(
                    [e for e in trace["events"] if e["kind"] == "send" and "turn" in e["data"]]
                )

            return [digest(f) for f in captures]


def prefix(trace):
    """Compare frozen setup and content, excluding IDs, timestamps and switch."""
    options = dict(trace["request"]["options"])
    for key in ["worker", "preserve_recheck"]:
        options.pop(key, None)
    material = [options, trace["request"]["goal"]]
    for e in trace["events"]:
        d = dict(e["data"])
        for k in ("worker", "deadline", "enabled", "skip", "remaining_s"):
            d.pop(k, None)
        material.append((e["kind"], d))
        if e["kind"] in {"draft_choice", "direct"}:
            break
    return hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()


def measure(root, row, grades):
    name = row["name"]
    path = root / ("baseline" if row["arm"] == "base" else "paired") / name
    trace = read(path / "trace.json")
    exposed = reopen(path, trace)
    events = trace["events"]
    usage = read(path / "usage.json")
    suggestions = {}
    sends = []
    advice = []
    assigned = {}
    context = None
    files = read(path / "ask.json").get("files", {})
    for e in events:
        d = e["data"]
        if e["kind"] == "owner_suggestion":
            suggestions = d
        if e["kind"] == "assignment":
            assigned = d["fields"]
        if e["kind"] == "context":
            context = d["window"]
        if e["kind"] == "allowance":
            allowance = d
        if e["kind"] != "send":
            continue
        text = "\n".join(m["content"] for m in d["payload"]["messages"])
        u = next(c for c in usage["calls"] if c["call"] == d["call"])
        if u["role"] == "solve":
            advice.append(
                dict(
                    proposed=sorted(suggestions),
                    found_verbatim=[
                        key for key, value in suggestions.items() if value and value in text
                    ],
                    assignment_title_present=bool(
                        assigned.get("title") and assigned["title"] in text
                    ),
                )
            )
        f = d.get("phase_forecast", {})
        sends.append(
            dict(
                role=u["role"],
                service=allowance["service_class"],
                remaining=allowance["remaining_s"],
                seconds=u["service_s"],
                cutoff=d["timeout_s"],
                queue=u["queue_s"],
                mandatory=allowance["mandatory"],
                slots=allowance["slot_limit"],
                forecast=f,
                context=context,
                finish=u["finish"],
                identity=u["identity"],
                cached=u["cached_input"],
                prompt=u["input_tokens"],
                combined=u["generated_tokens"],
                reasoning=u["reasoning_tokens"],
                limits=u["generation"],
                whole_files_verbatim=sum(body in text for body in files.values()),
                whole_files_including_json=sum(
                    body in text or json.dumps(body, ensure_ascii=False)[1:-1] in text
                    for body in files.values()
                ),
                balance=d.get("balance"),
            )
        )
    size = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    window = read(path / "end.json")["utc"] - read(path / "start.json")["utc"]
    gradeset = grades.get(name, {})
    # Keep independent observations separate from the adjudicated delivery.
    observed = (
        read(root / "internal1.json").get(name) if (root / "internal1.json").exists() else None
    )
    writer_grades = observed["writers"][:] if observed else []
    if row["status"] == "returned" and gradeset and observed:
        writer_grades[-1] = gradeset["grade"]
    return dict(
        **row,
        root_candidates=writer_grades if observed else None,
        reader_grades=[gradeset[k]["grade"] for k in ("reader1", "reader2")] if gradeset else [],
        artifact_hashes=exposed,
        prefix_hash=prefix(trace),
        wall=window,
        files=len(files),
        disk=size,
        local_usd=usage["estimated_usd"],
        advice=advice,
        turns=sends,
        fixtures=replay(trace) if row["case"] >= 9 else [],
        grade=grades.get(name, {}).get("grade"),
    )


def compare(rows):
    by_name = {r["name"]: r for r in rows}
    for a in rows:
        if a["arm"] != "A" or not (b := by_name.get(a["name"][:-1] + "B")):
            continue

        def inputs(r):
            d = dict(r["decision"] or {})
            for key in ("enabled", "skip", "remaining_s", "known_service_s"):
                d.pop(key, None)
            return d

        changed = bool((b["decision"] or {}).get("skip"))
        assert not (a["decision"] or {}).get("skip")
        result = None
        if a["grade"] and b["grade"]:
            delta = int(b["grade"] == "correct") - int(a["grade"] == "correct")
            result = {-1: "loss", 0: "tie", 1: "win"}[delta]
        yield dict(
            case=a["case"],
            budget=a["budget"],
            a=a["grade"],
            b=b["grade"],
            matched=inputs(a) == inputs(b) and a["prefix_hash"] == b["prefix_hash"],
            change=changed,
            delta=result,
        )


def summary(root):
    grades = read(root / "grades.json") if (root / "grades.json").exists() else {}
    rows = [measure(root, r, grades) for r in audit(root)]
    return dict(
        freeze=digest(root / "freeze.json"),
        seed=read(root / "freeze.json")["seed"],
        hardware=read(root / "hardware.json"),
        order=read(root / "freeze.json")["order"],
        sources={
            d: digest(root / d / "source.json")
            for d in ("baseline", "paired")
            if (root / d).exists()
        },
        assignments=list(assignments(root)),
        trials=rows,
        pairs=list(compare(rows)),
    )


if __name__ == "__main__":
    print(json.dumps(summary(Path.cwd()), indent=2))
