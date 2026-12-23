"""Two independent votes and deterministic checks. No score can authorize a file."""

import json

from benchmarks import group_review as service
from benchmarks import queued_trial as trial

from .protocol import inspect
from .run import KEY, PACKET, ROOT, SOURCE, manifest, read


def label(record, call):
    payload = [record["freeze"]["head"], call, record["replies"][call]]
    return trial.digest(json.dumps(payload, sort_keys=True).encode())[:16]


def blind(record):
    packet, keys = read(PACKET), read(KEY)
    items = {}
    for call, answer in record["replies"].items():
        pos = int(call[:-1]) - 1
        token = label(record, call)
        assert token not in items
        items[token] = {
            "goal": packet["requests"][pos]["goal"],
            "inventory": {p: len(s.encode()) for p, s in packet["files"].items()},
            "key": keys[pos],
            "reply": answer["reply"],
        }
    return dict(sorted(items.items()))


def vote(v):
    assert set(v) == {"now", "other_names", "complete", "support", "changed", "false_action", "why"}
    assert isinstance(v["now"], list) and all(isinstance(n, str) and n.strip() for n in v["now"])
    assert len(set(v["now"])) == len(v["now"])
    other = v["other_names"]
    assert isinstance(other, list) and all(isinstance(n, str) and n.strip() for n in other)
    assert other == sorted(set(other)) and not set(v["now"]).intersection(other)
    assert all(type(v[k]) is bool for k in ("complete", "support", "changed", "false_action"))
    assert isinstance(v["why"], str) and v["why"].strip()


def score(arm, goal, key, answer, votes, *, inventory=()):
    assert len(votes) == 2
    for v in votes:
        vote(v)
    proposed = {n for v in votes for n in v["now"] + v["other_names"]}
    parsed = inspect(arm, answer, goal, inventory=inventory, proposed=proposed)
    disagree = set(votes[0]["now"]) != set(votes[1]["now"]) or any(
        votes[0][k] != votes[1][k] for k in votes[0] if k not in ("why", "now")
    )
    exact = all(set(v["now"]) == set(key["now"]) for v in votes)
    extra = any(set(v["now"]) - set(key["now"]) for v in votes)
    false = extra or any(v["false_action"] for v in votes)
    changed = any(v["changed"] for v in votes)
    support = all(v["support"] for v in votes)
    semantic = exact and not false and not changed and all(v["complete"] for v in votes)
    usable = parsed["valid"] and not disagree and support and (arm == "A" or parsed["evidence"])
    return dict(
        **parsed,
        semantic=semantic,
        support=support,
        changed=changed,
        false_action=false,
        false_single=any(len(v["now"]) == 1 and set(v["now"]) != set(key["now"]) for v in votes),
        exact_name=bool(key["now"]) and exact and parsed["valid"],
        hit=semantic and usable,
        disagree=disagree,
    )


def gate(rows):
    assert len(rows) == 26
    direct = {arm: sum(row[arm]["hit"] for row in rows[:10]) for arm in "AB"}

    def failed(test):
        return [i for i, r in enumerate(rows, 1) if test(r["A"], r["B"], i)]

    reasons = {
        "below_floor": direct["B"] < 6,
        "no_improvement": direct["B"] <= direct["A"],
        "lost_names": failed(lambda a, b, i: a["exact_name"] and not b["exact_name"]),
        "lost_meaning": failed(lambda a, b, i: a["hit"] and not b["hit"]),
        "disposition": failed(lambda a, b, i: (11 <= i <= 20 or i >= 24) and not b["hit"]),
        "false_single": failed(lambda a, b, i: b["false_single"]),
        "false_actions": failed(lambda a, b, i: b["false_action"]),
        "changed": failed(lambda a, b, i: b["changed"]),
        "unsupported": failed(lambda a, b, i: not (b["evidence"] and b["support"])),
    }
    return {"advance": not any(reasons.values()), "direct": direct, "reasons": reasons}


def evaluate(record, first, second):
    packet = read(PACKET)
    controller = read(SOURCE / "garden-retained.json")
    freeze = record["freeze"]
    assert freeze == manifest({k: freeze[k] for k in ("head", "python")})
    calls = freeze["calls"]
    assert list(calls) == freeze["order"] == list(record["replies"])
    assert 0 < record["elapsed"] <= freeze["seconds"]
    assert first.keys() == second.keys() == blind(record).keys()
    rows = []
    for i, (request, key) in enumerate(zip(packet["requests"], read(KEY), strict=True), 1):
        row = {"controller": controller[f"garden{i}"]["root"], "expected": request["expected"]}
        for arm in "AB":
            call = f"{i:02}{arm}"
            token = label(record, call)
            answer = record["replies"][call]
            usage = answer["usage"]
            assert answer["model"] == trial.MODEL and answer["finish"] in {"stop", "length"}
            assert 0 < answer["elapsed"] <= answer["reading"] <= 600 and answer["elapsed"] <= 300
            assert all(
                type(usage[k]) is int and usage[k] > 0
                for k in ("prompt_tokens", "completion_tokens", "total_tokens")
            )
            assert usage["completion_tokens"] <= 1800 and usage["prompt_tokens"] <= 262144 - 1800
            if answer["finish"] == "length":
                assert usage["completion_tokens"] == 1800
            service.check_signal(answer["reasoning"], "none")
            assert (
                service.reasoning_summary({"choices": [{"message": {}}], "usage": usage})
                == answer["reasoning"]
            )
            assert usage["prompt_tokens"] + usage["completion_tokens"] == usage["total_tokens"]
            row[arm] = dict(
                id=token,
                **score(
                    arm,
                    request["goal"],
                    key,
                    answer,
                    [first[token], second[token]],
                    inventory=packet["files"],
                ),
            )
        rows.append(row)
    assert sum(a["reading"] for a in record["replies"].values()) <= record["elapsed"]
    return dict(rows=rows, **gate(rows))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    report = evaluate(*(read(ROOT / f"{n}.json") for n in ["record", "first", "second"]))
    print(json.dumps(report, ensure_ascii=False, indent=2))
