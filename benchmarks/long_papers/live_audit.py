"""Recompute anonymous individual outcomes of the stopped A/P/D comparison."""

import json
from collections import Counter

from benchmarks.field_return.report import rows

from . import live_reader as reader
from .planning import intervals
from .reader import checked


def usage(items):
    return {
        "input": sum(v["prompt_tokens"] for v in items),
        "generated": sum(v["completion_tokens"] for v in items),
        "cached": sum(v["prompt_tokens_details"]["cached_tokens"] for v in items),
    }


def inspect(data):
    """Check the observed tree structure before classifying optional work."""
    trace = data["trace"]
    events = trace["events"]
    plan = rows(events, "tree_planning")
    calls = rows(events, "send")
    planning = rows(events, "planning_call")
    assert len(planning) == trace["balance"]["planning"]
    assert not data["cancelled"] and len(calls) == data["calls"]
    [preview] = rows(events, "preview")
    admission = rows(events, "allocation")[-1]
    [choice] = [o for o in admission["options"] if o["parts"] == admission["selected"]]
    assert choice["reader_schedule"] == "tree"
    remaining = admission["available_calls"]
    spare = remaining - choice["minimum"]
    assert remaining == 16 - len(planning)
    if plan:
        assert rows(events, "tree_handoff") == [
            {
                "planning_calls": len(planning),
                "remaining": remaining,
                "required": choice["minimum"],
                "spare": spare,
                "shortfall": 0,
            }
        ]
    seen = set()
    ledger = {}
    for e in trace["run_events"]:
        if e["type"] in ("reserve", "tool_round"):
            detail = json.loads(e["detail"])
            ledger.setdefault(detail["attempt"], []).append(e["type"])
    classified = []
    optional = []
    time = []
    for i, (step, send, link) in enumerate(zip(data["steps"], calls, data["flow"], strict=True), 1):
        role = send["role"]
        group = events[slice(*step["span"])]
        [reply] = rows(group, "receive")
        assert send["call"] == reply["call"]
        if role["kind"] == "draft":
            assert i <= len(planning)
            for _, start, end, *_ in step["ranges"]:
                seen.update(range(start, end))
            continue
        kind = ledger[role["attempt"]].pop(0)
        if kind == "tool_round" or role["kind"] == "repair":
            optional.append(i)
        else:
            classified.append(link["node"] or role["kind"])
        allowance = step["allowance"]
        if extra := allowance.get("section_extra_s"):
            time.append(
                {
                    "call": i,
                    "extra": extra,
                    "floor": allowance["request_floor_s"],
                    "elapsed": step["service"]["elapsed_s"],
                }
            )
    assert not any(ledger.values())
    minimum = preview["estimate"]
    assert Counter(classified) == {
        "Section reader": minimum["sections"],
        "Summary merge": minimum["merges"],
        "integrate": 1,
        "verify": 1,
    }
    assert len(classified) == choice["minimum"]
    balance = trace["balance"]
    releases = sum(e["type"] == "release" for e in trace["run_events"])
    assert not releases and not balance["discrepancies"] and not balance["held"]
    assert spare - len(optional) == balance["uncommitted"]
    assert not data["flags"] and data["error"] == "PromptError" and not data["delivered"]
    assert not rows(events, "note")
    checks = [json.loads(e["detail"]) for e in trace["run_events"] if e["type"] == "check"]
    [final] = [c for c in checks if c["attempt"] + "-review" == calls[-1]["role"]["attempt"]]
    assert final["verdict"] == "NO VERDICT"
    return {
        "preview": minimum,
        "planning": len(planning),
        "limit": plan[0] if plan else None,
        "reached": bool(plan and len(planning) == plan[0]["draft_limit"]),
        "refused": len(rows(events, "planning_stop")),
        "visible_ranges": intervals(seen),
        "proposal": bool(rows(events, "draft")[0]["fields"]),
        "timing": choice["timing"],
        "available_seconds": choice["pace"]["available_s"],
        "mandatory": len(classified),
        "spare": spare,
        "optional_calls": optional,
        "unused_releases": releases,
        "extra_time": time,
        "writer_holds": [i for i, s in enumerate(calls, 1) if s["balance"].get("held")],
        "remaining": balance["uncommitted"],
        "review": final["verdict"],
        "error": data["error"],
    }


def audit(root=reader.ROOT):
    records = reader.observations(root)
    proof = json.loads((reader.PUBLIC / "proof.json").read_bytes())

    def read(path):
        return checked(root / path, proof[path])

    stop = read("series/stop.json")
    assert stop["case"] == "2-P" and stop["claimed"]
    failure = read("series/2-P/failure.json")
    assert failure["started"] == len(failure["known"]) == 5
    closed = {}
    receipts = []
    reviewers = {}
    eligible = {}
    for key, row in records.items():
        if row.get("status"):
            continue
        d = row["data"]
        score = row["score"]
        if row["arm"] == "D":
            assert d["flags"] == [[]] and score["returned"]
            receipts.append(d["record"]["usage"])
            closed[key] = {"malformed": score["malformed"]}
            if not score["full"]["missing"]:
                eligible[key] = {
                    "prompt": row["source"]["prompt"],
                    "paper": row["source"]["inputs"]["paper.txt"],
                    "answer": d["answer"],
                }
        else:
            closed[key] = inspect(d)
            events = d["trace"]["events"]
            for i, (s, r) in enumerate(
                zip(rows(events, "send"), rows(events, "receive"), strict=True), 1
            ):
                receipts.append(r["usage"])
                if s["role"]["kind"] == "verify":
                    reviewers[(key, i)] = {
                        "messages": s["payload"]["messages"],
                        "reply": r["content"],
                    }
    assert len(receipts) == 50
    grades = {}
    for prefix, n, source in (("reader", 2, eligible), ("judges", 3, reviewers)):
        for i in range(n):
            labels = read(f"grades/{'judge-' if prefix == 'judges' else ''}key-{i}.json")
            keys = [tuple(k) if isinstance(k, list) else k for k in labels]
            assert len(keys) == len(source) and set(keys) == source.keys()
            packets = read(f"{prefix}-{i}/blind.json")
            assert packets == [source[k] for k in keys]
            votes = sorted(read(f"{prefix}-{i}/votes.json"), key=lambda v: v["index"])
            assert [v["index"] for v in votes] == list(range(len(keys)))
            for k, v in zip(keys, votes, strict=True):
                fields = (
                    ("supported", "missing_visual")
                    if prefix == "reader"
                    else ("decision", "real_fix", "spurious", "covered")
                )
                label = k if prefix == "reader" else f"{k[0]} call {k[1]}"
                grades.setdefault(label, []).append({field: v[field] for field in fields})
    return {
        "closed": closed,
        "usage": usage(receipts),
        "quarantine": {
            "phase": failure["phase"],
            "error": failure["error"],
            "known": usage(failure["known"]),
        },
        "votes": grades,
    }


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable verification")
    print(json.dumps(audit(), indent=2))
