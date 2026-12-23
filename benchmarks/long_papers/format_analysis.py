"""Reconcile dispatch, spending, independent reviews and published caller outcomes."""

import json
from collections import Counter, defaultdict
from itertools import combinations

from benchmarks.field_return.report import rows
from benchmarks.short_papers import paired

from . import format_reader as reader
from . import planning

ROOT = reader.ROOT
PUBLIC = reader.PUBLIC
ARMS = "APD"


def readings(prefix, source, count, *, start=0):
    """Rebuild shuffled packets. Keep raw judgments and keys private."""
    grades = ROOT / "grades"
    assert reader.guides() == reader.load(grades / "guides.json")
    results = defaultdict(list)
    for i in range(start, start + count):
        folder = ROOT / f"{prefix}-{i}"
        stem = "judge-" if prefix == "judges" else ""
        keys = reader.load(grades / f"{stem}key-{i}.json")
        assert sorted(keys) == sorted(source)
        packets = reader.load(folder / "blind.json")
        assert packets == [source[k] for k in keys]
        if not keys:
            continue
        votes = sorted(reader.load(folder / "votes.json"), key=lambda v: v["index"])
        for index, (key, v) in enumerate(zip(keys, votes, strict=True)):
            assert v["index"] == index and v["reason"].strip()
            if prefix == "reader":
                fields = ("supported", "missing_visual")
            else:
                fields = ("real_fix", "spurious", "covered")
                assert v["decision"] in ("approve", "reject", "neither")
            assert all(type(v[f]) is bool for f in fields)
            results[key].append(
                {f: v[f] for f in fields + (("decision",) if prefix == "judges" else ())}
            )
    return dict(results)


def judgment_proof():
    """Only expose a combined digest, never a digest per private assessment."""
    paths = [ROOT / "grades/guides.json", PUBLIC / "inspection.json"]
    for prefix, stem in (("judges", "judge-"), ("reader", "")):
        for i in range(3):
            if prefix == "reader" and i == 2 and not (ROOT / "grades/key-2.json").exists():
                continue
            paths.append(ROOT / "grades" / f"{stem}key-{i}.json")
            folder = ROOT / f"{prefix}-{i}"
            paths.append(folder / "blind.json")
            if reader.load(paths[-1]):
                paths.append(folder / "votes.json")
    return reader.trial.digest("".join(reader.trial.digest(p.read_bytes()) for p in paths).encode())


def majority(votes):
    for vote in votes:
        if votes.count(vote) > len(votes) // 2:
            return vote
    return None


def history(data):
    """Charge each actual send once. Count holds and unused reservations separately."""
    trace = data["trace"]
    service = trace["events"]
    plans = rows(service, "tree_planning")
    allocation = rows(service, "allocation")
    root = (trace["run"] or {}).get("root_task_id")
    planner = set()
    sent_plan = 0
    extra = []
    calls = []
    attempts = defaultdict(list)
    releases = []
    ledger = Counter()
    role_counts = Counter()
    roles = defaultdict(Counter)
    cache_coverage = Counter()
    for event in trace["run_events"]:
        name = event["type"]
        if name not in ("reserve", "release", "tool_round", "charge"):
            continue
        detail = json.loads(event["detail"])
        attempt = detail["attempt"]
        if name == "release":
            assert attempts[attempt].pop() == "reserve"
            releases.append(
                {
                    "review": attempt.endswith("-review"),
                    "remaining": detail["balance"]["uncommitted"],
                }
            )
        ledger[name] += 1
        if name in ("reserve", "tool_round"):
            attempts[attempt].append(name)
    minima = rows(service, "preview")
    selected = None
    if allocation:
        final = allocation[-1]
        selected = next(o for o in final["options"] if o["parts"] == final["selected"])
    for n, (s, link) in enumerate(zip(data["steps"], data["flow"], strict=True), 1):
        group = service[slice(*s["span"])]
        [send] = rows(group, "send")
        [reply] = rows(group, "receive")
        role = send["role"]
        kind = role["kind"]
        name = link["node"] or kind
        role_counts[name] += 1
        roles[name].update(
            input=reply["usage"]["prompt_tokens"], generated=reply["usage"]["completion_tokens"]
        )
        cached = (reply["usage"].get("prompt_tokens_details") or {}).get("cached_tokens")
        if cached is not None:
            roles[name]["cached"] += cached
            cache_coverage[name] += 1
        line = {
            "call": n,
            "role": name,
            "kind": kind,
            "time": s["service"]["elapsed_s"],
            "timeout": send["timeout_s"],
            "optional_at_send": send["balance"].get("optional"),
            "held": send["balance"].get("held"),
            "operations": len(rows(group, "workspace")),
            "notes": len(rows(group, "note")),
            "excerpts": len(link["ranked"]),
            "linked_children": sum(bool(c["message"]) for c in link["children"]),
        }
        if kind == "draft":
            sent_plan += 1
            for _, a, b, *_ in s["ranges"]:
                planner.update(range(a, b))
        else:
            attempt = role["attempt"]
            line["booking"] = attempts[attempt].pop(0)
            # Repairs and their reviews require new reservations, even after a release.
            if (
                line["booking"] == "tool_round"
                or kind == "repair"
                or (s.get("review_of") and calls[s["review_of"] - 1]["kind"] == "repair")
            ):
                extra.append(n)
        allowance = s["allowance"]
        line.update(
            remaining_s=allowance.get("remaining_s"),
            unknown_calls=allowance.get("pace", {}).get("unknown_calls"),
            complete=s["service"]["complete"],
        )
        if allowance.get("section_extra_s"):
            line.update(
                extra=allowance["section_extra_s"],
                floor=allowance["request_floor_s"],
                nominal=allowance["seconds"],
                complete_sample=s["service"]["turn"] != "incomplete",
            )
        if s.get("review_of"):
            line["review_of"] = s["review_of"]
        if s.get("local_failure"):
            line["local_failure"] = s["local_failure"]
        calls.append(line)
    assert len(calls) == data["calls"] == trace["balance"]["dispatched"]
    assert sent_plan == trace["balance"]["planning"]
    assert not trace["balance"]["held"] and not trace["balance"]["discrepancies"]
    for k in ("input", "generated"):
        assert sum(v[k] for v in roles.values()) == data[k]
    assert ledger["reserve"] == ledger["charge"] + ledger["release"]
    assert ledger["charge"] + ledger["tool_round"] + sent_plan == len(calls)
    assert all(not a for a in attempts.values())
    spare = unfilled = None
    if selected:
        spare = final["available_calls"] - selected["minimum"]
        unfilled = selected["minimum"] - (len(calls) - sent_plan - len(extra)) - len(releases)
        assert unfilled >= 0
        assert spare - len(extra) + len(releases) + unfilled == trace["balance"]["uncommitted"]
    for role, count in role_counts.items():
        if cache_coverage[role] != count:
            roles[role]["cached"] = None
    if data["cached"] is not None:
        assert sum(v["cached"] for v in roles.values()) == data["cached"]
    cap = plans[0]["draft_limit"] if plans else None
    checks = [
        json.loads(e["detail"])
        for e in trace["run_events"]
        if e["type"] == "check" and e["task_id"] == root
    ]
    return {
        "roles": dict(role_counts),
        "tokens": dict(roles),
        "calls": calls,
        "planning": sent_plan,
        "draft_limit": cap,
        "reached": cap is not None and sent_plan == cap,
        "refused": len(rows(service, "planning_stop")),
        "planner_bytes": len(planner),
        "planner_ranges": planning.intervals(planner),
        "preview": minima[0]["estimate"] if minima else None,
        "required": selected["minimum"] if selected else None,
        "spare": spare,
        "unfilled": unfilled,
        "forecast": selected["timing"] if selected else None,
        "extra_calls": extra,
        "releases": releases,
        "ledger": dict(ledger),
        "remaining": trace["balance"]["uncommitted"],
        "checks": [{"verdict": c["verdict"], "local": bool(c.get("local_format"))} for c in checks],
        "error": data["error"],
    }


def compare(table):
    """Pair paper blocks across all three routes. Never evaluate partial series."""
    assert set(table) == {f"{i}-{arm}" for arm in ARMS for i in range(6)}
    deltas = {}
    for a, b in combinations(ARMS, 2):
        group = [(table[f"{i}-{a}"], table[f"{i}-{b}"]) for i in range(6)]
        metrics = ["strict"]
        if b != "D":
            metrics.append("audited_clean")
        deltas[f"{a}-{b}"] = {k: paired([int(x[k]) - int(y[k]) for x, y in group]) for k in metrics}
    return deltas


def analyze(cases, answers, verdicts, audit):
    table = {}
    assert set(audit) == {k for k, c in cases.items() if "data" in c and c["arm"] != "D"}
    for key, case in cases.items():
        if "data" not in case:
            continue
        score = case["score"]
        votes = answers.get(key, [])
        assert len(votes) == (0 if score["full"]["missing"] else 2)
        row = {"strict": len(votes) == 2 and all(v["supported"] for v in votes)}
        if not score["returned"]:
            row["outcome"] = "absent"
        elif not score["eligible"]:
            row["outcome"] = "excluded"
        elif score["malformed"]:
            row["outcome"] = "malformed"
        else:
            assert key in answers
            row["outcome"] = "supported" if row["strict"] else "unsupported"
        if case["arm"] != "D":
            row.update(history(case["data"]))
            auto = score["process"]["clean"]
            manual = audit[key]
            assert type(manual["clean"]) is bool
            row["audited_clean"] = auto and manual["clean"]
            writers = score["format"]["writers"]
            local = [w for w in writers if w["local"]]
            assert len(local) == sum(c["local"] for c in row["checks"])
            assert manual["justified_local"] == [w["calls"][-1] for w in local]
            row.update(
                recognized=score["format"]["recognized"],
                checked=any(w.get("checked_route") for w in writers),
                local_rejections=len(local),
                pairs=sum(w["pair_fits"] for w in local),
                within_both_limits=sum(w["pair_fits"] and w["within_repair_limit"] for w in local),
                revisions=sum("next_writer" in w for w in local),
                corrections=sum(w.get("corrected", False) for w in local),
                corrected_returns=sum(w.get("corrected_and_returned", False) for w in local),
                supported_recovery=bool(
                    row["strict"] and any(w.get("corrected_and_returned") for w in local)
                ),
            )
        table[key] = row
    result = {
        "assignments": table,
        "answers": answers,
        "review_turns": {k: {"votes": vs, "majority": majority(vs)} for k, vs in verdicts.items()},
    }
    if len(table) == 18:
        result["paired"] = compare(table)
        result["outcomes"] = {
            arm: dict(Counter(v["outcome"] for key, v in table.items() if key.endswith("-" + arm)))
            for arm in ARMS
        }
        result["local"] = {
            arm: {
                field: sum(int(row[field]) for k, row in table.items() if k.endswith("-" + arm))
                for field in (
                    "recognized",
                    "checked",
                    "local_rejections",
                    "pairs",
                    "within_both_limits",
                    "revisions",
                    "corrections",
                    "corrected_returns",
                    "supported_recovery",
                )
            }
            for arm in "AP"
        }
    return result


def report():
    cases = reader.records()
    eligible, turns = reader.questions(cases)
    answers = readings("reader", eligible, 2)
    verdicts = readings("judges", turns, 3)
    audit = reader.load(PUBLIC / "inspection.json")
    disputes = {k: eligible[k] for k, votes in answers.items() if votes[0] != votes[1]}
    result = analyze(cases, answers, verdicts, audit)
    result["adjudications"] = readings("reader", disputes, 1, start=2) if disputes else {}
    result["judgment_proof"] = judgment_proof()
    return result


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable verification")
    print(json.dumps(report(), indent=2, sort_keys=True))
