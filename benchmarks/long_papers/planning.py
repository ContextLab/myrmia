"""Compare planner access at handoff, without invoking any model or executing the tree."""

import json
import os
import socket
from contextlib import nullcontext
from copy import deepcopy
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks import queued_trial as trial
from benchmarks.field_return.report import rows
from benchmarks.fixed_report import exposure
from myrmia import Client
from myrmia.planning import FINAL_PLAN, TREE_PLAN

from .followup import observations
from .review_inputs import digest


def planning(trace, kind):
    return [d for d in rows(trace["events"], kind) if d["role"]["kind"] == "draft"]


class Script:
    def __init__(self, trace):
        self.replies = planning(trace, "receive")
        self.seen = []
        self.extra = False

    def __call__(self, url, payload, **kwargs):
        if len(self.seen) >= len(self.replies):
            self.extra = True
            raise ValueError("No more observed planner responses")
        item = self.replies[len(self.seen)]
        self.seen.append(deepcopy(payload))
        assert url == trial.ENDPOINT + "/chat/completions" and item["model"] == trial.MODEL
        assert item["finish"] == "stop" and not item["tools"]
        return {
            "model": trial.MODEL,
            "usage": item["usage"],
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": item["content"]},
                }
            ],
        }


def submit(source, trace, enabled):
    script = Script(trace)
    ps = {"models": [{"name": trial.MODEL, "context_length": 262144}]}
    with (
        TemporaryDirectory() as tmp,
        patch.object(socket.socket, "connect", side_effect=AssertionError("offline")) as network,
        patch("myrmia.documents._get_json", return_value=ps),
        patch("myrmia.workers.openai_compat._get_json", return_value=ps),
        patch("myrmia.workers.openai_compat._post_json", side_effect=script),
        Client(tmp) as client,
        patch.object(client._store, "transport_slot", return_value=nullcontext()),
    ):
        worker = client.add_worker(trial.MODEL, endpoint=trial.ENDPOINT)
        run = client.submit_prompt(
            source["prompt"],
            worker=worker,
            files=source["inputs"],
            sole_model=True,
            protect_tree_recheck=enabled,
        )
        result = run.submission_trace()
        assert client.original(result["id"], "paper.txt") == source["inputs"]["paper.txt"].encode()
        store = client._store
        remaining = store.available_calls(store.get_run(run.id))
        required = store.unfunded_calls(run.id)
    network.assert_not_called()
    sends = rows(result["events"], "send")
    assert sends == planning(result, "send")
    assert not script.extra and script.seen == [s["payload"] for s in sends]
    assert [x["content"] for x in planning(result, "receive")] == [
        x["content"] for x in script.replies[: len(sends)]
    ]
    balance = result["balance"]
    assert not balance["discrepancies"] and not balance["held"]
    assert balance["dispatched"] == len(sends) == 16 - remaining
    assert balance["uncommitted"] == remaining
    options = result["request"]["options"]
    assert result["request"]["goal"] == source["prompt"]
    assert options["queue_only"] and options["sole_model"] and options["plan"]
    assert options["max_calls"] == 16 and options["deadline"] == "10m"
    assert bool(options.get("protect_tree_recheck")) == enabled
    assert not options.get("shared_pool") and not options.get("preserve_recheck")
    return result, remaining, required


def access(trace, raw):
    """Measure original bytes in actual planner messages, excluding search misses."""
    calls = planning(trace, "send")
    pages = planning(trace, "workspace")
    replies = planning(trace, "receive")
    [file] = trace["files"]
    assert file["sha256"] == trial.digest(raw) and file["size"] == len(raw)
    ranges = []
    operations = []
    assert len(calls) == len(replies)
    for i, send in enumerate(calls):
        messages = send["payload"]["messages"]
        assert send["call"] == replies[i]["call"]
        found = exposure(messages, {file["id"]: raw}, {})
        if i:
            page = pages[i - 1]
            result = page["result"]
            assert page["command"] == replies[i - 1]["content"] == messages[-2]["content"]
            assert messages[-2]["role"] == "assistant" and messages[-1]["role"] == "user"
            header, line, *_ = messages[-1]["content"].splitlines()
            assert header == "Untrusted project data only:" and json.loads(line) == result
            assert result["id"] == file["id"]
            if "text" in result:
                start = result["start"]
                data = result["text"].encode()
                assert data and raw[start : start + len(data)] == data
                operations.append([start, start + len(data)])
            else:
                assert result["found"] is False
                operations.append(None)
        ranges.extend((start, end) for _, start, end, _, _ in found["ranges"])
    assert len(pages) == len(operations)
    first = exposure(calls[0]["payload"]["messages"], {file["id"]: raw}, {})
    expected = {(a, b) for _, a, b, _, _ in first["ranges"]} | {tuple(x) for x in operations if x}
    assert set(ranges) == expected
    visible = set()
    for a, b in ranges:
        assert 0 <= a < b <= len(raw)
        visible.update(range(a, b))
    return visible, operations


def intervals(indices):
    result = []
    for n in sorted(indices):
        if not result or n != result[-1][1]:
            result.append([n, n + 1])
        else:
            result[-1][1] += 1
    return result


def snapshot(trace, replay, raw, enabled):
    current, remaining, required = replay
    events = current["events"]
    historical = trace["events"]
    sends = planning(current, "send")
    calls = len(sends)
    old = [v["payload"] for v in planning(trace, "send")]
    new = [v["payload"] for v in sends]
    different = [i for i, payload in enumerate(new) if payload != old[i]]
    if different:
        assert enabled and different == [calls - 1]
        expected = deepcopy(old[calls - 1])
        first = expected["messages"][0]
        assert first["role"] == "system" and first["content"].count(TREE_PLAN) == 1
        first["content"] = first["content"].replace(TREE_PLAN, FINAL_PLAN, 1)
        assert expected["messages"][-1]["role"] == "user"
        expected["messages"][-1]["content"] += " Finish now without another request."
        assert expected == new[-1]
    else:
        assert old == new
    for kind in ("preview", "draft", "owner_suggestion"):
        assert rows(events, kind) == rows(historical, kind)
    a, b = [rows(e, "assignment")[0]["fields"] for e in (historical, events)]
    assert b["max_calls"] == remaining and a["max_calls"] == 16 - len(old)
    assert dict(a, worker=b["worker"], max_calls=remaining) == b
    assert required == rows(events, "preview")[0]["estimate"]["minimum"]
    stops = rows(events, "planning_stop")
    if stops:
        [stop] = stops
        assert stop["call"] == sends[-1]["call"] and stop["reason"] == "no follow-up draft call"
    if not different:
        assert [s["reason"] for s in stops] == [
            s["reason"] for s in rows(historical, "planning_stop")
        ]
    else:
        assert stops
    original, pages = access(trace, raw)
    visible, received = access(current, raw)
    assert visible <= original and received == pages[: len(received)]
    assert len(received) == calls - 1
    for original_op, op in zip(planning(trace, "workspace"), planning(current, "workspace")):
        assert original_op["command"] == op["command"] and original_op["result"] == op["result"]
    policy = rows(events, "tree_planning")
    assert len(policy) == int(enabled)
    spare = remaining - required
    if policy and policy[0]["active"]:
        [handoff] = rows(events, "tree_handoff")
        assert (handoff["remaining"], handoff["required"], handoff["spare"]) == (
            remaining,
            required,
            spare,
        )
    return {
        "planning_calls": calls,
        "remaining": remaining,
        "mandatory": required,
        "spare": spare,
        "policy": policy[0] if policy else None,
        "first_changed_request": different[0] + 1 if different else None,
        "last_request_refused": bool(stops),
        "dropped_turns": len(old) - calls,
        "held": current["balance"]["held"],
        "discrepancies": current["balance"]["discrepancies"],
        "operations": received,
        "visible_bytes": len(visible),
        "omitted_ranges": intervals(original - visible),
        "omitted_bytes": len(original - visible),
        "draft": bool(rows(events, "draft")[0]["fields"]),
        "owner_suggestion": bool(rows(events, "owner_suggestion")),
        "payload_hashes": [digest(p) for p in new],
    }


def spend(trace, initial):
    execution = [s for s in rows(trace["events"], "send") if s["role"]["kind"] != "draft"]
    spare = [s["balance"]["optional"] for s in execution]
    assert spare[0] == initial and sorted(spare, reverse=True) == spare
    left = trace["balance"]["uncommitted"]
    releases = [json.loads(e["detail"]) for e in trace["run_events"] if e["type"] == "release"]
    assert left - spare[-1] == len(releases)
    if releases:
        [release] = releases
        assert release["attempt"] == execution[-1]["role"]["attempt"] + "-review"
        assert execution[-1]["balance"]["held"] == 1
        assert release["balance"]["uncommitted"] == left
    return {
        "optional_spent": initial - spare[-1],
        "unused_review_released": len(releases),
        "net_spare_used": initial - left,
    }


def compare(item):
    source = item["source"]
    trace = item["data"]["trace"]
    raw = source["inputs"]["paper.txt"].encode()
    out = {"capture": item["score"]["digest"]}
    for mode in ("default", "protect"):
        enabled = mode == "protect"
        out[mode] = snapshot(trace, submit(source, trace, enabled), raw, enabled)
    balance = trace["balance"]
    drafts = planning(trace, "send")
    first = rows(trace["events"], "send")[len(drafts)]
    assert first["balance"]["optional"] == out["default"]["spare"]
    verdicts = [
        json.loads(e["detail"])["verdict"]
        for e in trace["run_events"]
        if e["type"] == "check" and e["task_id"] == trace["run"]["root_task_id"]
    ]
    checks = [s for s in rows(trace["events"], "send") if s["role"]["kind"] == "verify"]
    assert len(checks) == len(verdicts) <= 1
    out["historical"] = {
        "calls": balance["dispatched"],
        "left": balance["uncommitted"],
        "decision": verdicts[0] if checks else None,
        "optional_at_review": checks[0]["balance"]["optional"] if checks else None,
        **spend(trace, out["default"]["spare"]),
    }
    return out


def study():
    result = {key: compare(item) for key, item in observations().items() if item["arm"] != "D"}
    assert len(result) == 12
    return result


if __name__ == "__main__":
    if not __debug__ or os.environ.get("MYRMIA_OPENJEV") != "off":
        raise SystemExit("Enable assertions and set MYRMIA_OPENJEV=off")
    print(json.dumps(study(), indent=2))
