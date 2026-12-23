"""Observe live dispatches without exporting prompt, response or task text."""

from collections import Counter
import json
from math import isclose
import re

from .capacity_trial import require

FIRST = re.compile(r"~(\d+) shared spare calls? after turn 1\.")
NEXT = re.compile(r"Estimated shared spare calls after this turn: (\d+)\.")


def estimate(send):
    messages = send["payload"]["messages"]
    if "pool_parent" in send:
        # A retained first-turn estimate is not an update.
        matches = NEXT.findall(messages[-1]["content"])
    else:
        matches = FIRST.findall(next(m["content"] for m in messages if m["role"] == "user"))
    require(len(matches) <= 1, "Ambiguous spare estimate")
    return int(matches[0]) if matches else None


def extension(allowance, send, service):
    floor = allowance["floors"][0]
    assigned = allowance["seconds"]
    extra = allowance["section_extra_s"]
    require(
        send["role"] == allowance["role"]
        and allowance["service_class"].startswith("read:section:")
        and isclose(assigned, floor + extra)
        and 0 < extra <= floor * 0.5 + 1e-8,
        "Unexpected reader extension",
    )
    # Both policies have the same spare-time cap. Reuse the actual capped
    # increment whenever it is smaller than 25% of the measured floor.
    old = floor + min(extra, floor * 0.25)
    loss = assigned - send["timeout_s"]
    prior_dispatch = max(0, old - loss)
    return dict(
        floor=floor,
        assigned=assigned,
        dispatch_loss=loss,
        prior_dispatch=prior_dispatch,
        prior_would_fit=None
        if service["turn"] == "timeout"
        else service["elapsed_s"] <= prior_dispatch,
    )


def calls(trace, pooled):
    events = trace["events"]
    numbers = {}
    result = []
    for i, e in enumerate(events):
        if e["kind"] != "send":
            continue
        send = e["data"]
        service, end = events[i + 1 : i + 3]
        obs = service["data"]
        require(
            service["kind"] == "service"
            and obs["call"] == send["call"] == end["data"]["call"]
            and end["kind"] == ("transport_error" if obs["turn"] == "timeout" else "receive"),
            "Unlinked observation",
        )
        bal = send["balance"]
        row = dict(
            call=len(result) + 1,
            role=send["role"]["kind"],
            service_class=obs["service_class"],
            turn=obs["turn"],
            duration=obs["elapsed_s"],
            dispatched_s=send["timeout_s"],
            uncommitted=bal["uncommitted"],
            held=bal.get("held"),
            optional=bal.get("optional"),
            required=bal.get("required"),
        )
        if "pool_parent" in send:
            row["continuation_of"] = numbers[send["pool_parent"]]
        numbers[send["call"]] = row["call"]
        if pooled:
            row["estimate"] = estimate(send)
        before = events[i - 1]
        if before["kind"] == "allowance" and before["data"].get("section_extra_s"):
            row["extension"] = extension(before["data"], send, obs)
        result.append(row)
    require(
        sum("extension" in r for r in result)
        == sum(bool(e["data"].get("section_extra_s")) for e in events if e["kind"] == "allowance"),
        "Unmatched extended allowance",
    )
    return result


def diagnostics(data, key):
    out = dict(seconds=data["seconds"], usd=data["usd"])
    if key == "D":
        return out
    trace = data["trace"]
    turns = calls(trace, key in "PW")
    require(len(turns) == data["calls"], "Wrong dispatch count")
    out["dispatches"] = turns
    out["turns"] = dict(Counter(r["turn"] for r in turns))
    out["checks"] = dict(
        Counter(
            json.loads(e["detail"])["verdict"] for e in trace["run_events"] if e["type"] == "check"
        )
    )
    return out
