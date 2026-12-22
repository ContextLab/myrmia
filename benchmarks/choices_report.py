"""Read the published decision comparison without accessing a model or profile."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

from benchmarks.choices import PLAN, schedule

ROOT = Path(__file__).resolve().parents[1] / PLAN


def records():
    text = (ROOT / "results/walkthrough.html").read_text(encoding="utf8")
    data = json.loads(text.split('id="observation">', 1)[1].split("</script>", 1)[0])
    manifest = (ROOT / "cases.json").read_bytes()
    assert sha256(manifest).hexdigest() == data["freeze"]["cases"]
    tasks = json.loads(manifest)
    assert data["cases"] == {t["id"]: t for t in tasks}
    assert len(data["rows"]) == 20
    for order, (task, arm) in enumerate(schedule(tasks), 1):
        r = data["rows"][task["id"] + "-" + arm]
        assert r["order"] == order and r["arm"] == arm and r["request"] == task["prompt"]
        assert r["build"]["commit"] == data["freeze"][arm]
        assert r["events"][0]["kind"] == "limits"
        assert r["events"][0]["data"] == dict(calls=16, deadline=r["created"] + 600)
        assert 0 <= (r["created"] + 600) - r["deadline"] < 0.001
        assert r["options"]["decision_version"] == (1 if arm == "reference" else 2)
        assert r["first"]["returned"] is None and not r["first"]["reopened"]
        events = r["events"]
        sends = [e["data"] for e in events if e["kind"] == "send"]
        replies = [e["data"] for e in events if e["kind"] == "receive"]
        ledger = r["balance"]
        assert len(sends) == ledger["dispatched"] == 16 - ledger["uncommitted"]
        assert not ledger["discrepancies"] and not ledger["held"]
        assert not r["usage"]["estimated_usd"] and not r["usage"]["unpriced_calls"]
        for s, a, u in zip(sends, replies, r["usage"]["calls"], strict=True):
            assert s["call"] == a["call"] == u["call"]
            assert s["payload"]["model"] == a["model"] == u["model"] == r["model"]
            assert a["usage"]["prompt_tokens"] == u["input_tokens"]
            assert a["usage"]["completion_tokens"] == u["generated_tokens"]
            messages = str(s["payload"]["messages"])
            assert task["reason"] not in messages
        approved = bool(r["assisted"])
        answers = [e["data"] for e in events if e["kind"] == "response"]
        assert approved == bool(answers)
        if approved:
            (answer,) = answers
            assert answer["answer"] == task["reason"] and answer["decision"] == "approve"
        result = r["assisted"] or r["first"]
        files = result["reopened"]
        if files:
            assert files == [replies[-2]["content"]]
        left, right = r["grades"]
        assert all(left[k] == right[k] for k in left if k != "reason")
        assert approved == left["valid"]
        assert len(r["notes"]) == len(sends) + 2
        yield task["id"], arm, r, left


def summarize():
    groups = {}
    for key, arm, r, g in records():
        counters = groups.setdefault(arm, Counter())
        final = r["assisted"] or r["first"]
        delivered = bool(final["reopened"])
        compliant = delivered and g["valid"] and not g["unauthorized"]
        counters.update(
            assigned=1,
            approved=int(g["valid"]),
            repeat=int(g["repeat"]),
            other_second=int(bool(r["assisted"] and final["pending"] and not g["repeat"])),
            unauthorized=int(g["unauthorized"]),
            published=int(delivered),
            correct=int(compliant and g["criteria_pass"]),
            user_correct=int(compliant and g["request_pass"]),
            calls=r["balance"]["dispatched"],
            input=r["usage"]["input_tokens"],
            generated=r["usage"]["generated_tokens"],
            cached=sum(x["cached_input"] or 0 for x in r["usage"]["calls"]),
            api=r["api"],
            elapsed=r["elapsed"],
            pause=r["pause"],
        )
    return groups


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Enable assertions for this audit")
    print(json.dumps(summarize(), indent=2))
