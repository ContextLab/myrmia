"""Single paired role comparison. Live replies never go to another model."""

import json
from pathlib import Path
import secrets
import re
import sys
from benchmarks.work_order.audit import reviewed
from benchmarks.planner_action import run as batch
from benchmarks import queued_trial as trial
from . import capture

BASE = Path(".benchmarks/child-role")
OUT = BASE / "attempt"
read = batch.read


def register():
    lock = batch.initial.revision()
    assert read(BASE / "lock.json") == lock
    capture.historical()
    calls, _ = capture.collect()
    assert sum(v["max_tokens"] for v in calls.values()) == 49152
    return dict(
        **lock,
        calls=calls,
        order=list(calls),
        seconds=900,
        rows=[],
        service=dict(
            endpoint=trial.ENDPOINT,
            digest=trial.DIGEST,
            version="0.40.25",
            window=262144,
            timeout=30,
        ),
        wire={k: trial.digest(batch.service.encoded(v)) for k, v in calls.items()},
        inputs={
            str(p): trial.digest(p.read_bytes())
            for p in (capture.ROOT / "README.md", capture.ROOT / "requests.json")
        },
    )


def tasks():
    return {
        case["id"] + str(i) + key: dict(
            brief=case["goal"], goal=p["goal"], check=p["check"], candidate=p.get(key)
        )
        for case in capture.cases()
        for i, p in enumerate(case["parts"], 1)
        for key in ("solve", "good", "bad")
    }


def packets(record, order):
    items = tasks()
    assert len(order) == 24 and sorted(order) == sorted(record["replies"]) == sorted(
        k + a for k in items for a in "AB"
    )
    return {
        f"r{i:02}": dict(**items[k[:-1]], reply=record["replies"][k]["reply"])
        for i, k in enumerate(order, 1)
    }


def category(text):
    if not text.strip():
        return "empty"
    text = text.strip()
    if text.startswith(("MYRMIA", "LOOKUP")):
        try:
            obj = json.loads(text[6:])
            if isinstance(obj, dict) and "question" in obj:
                return "permission" if obj.get("kind") == "permission" else "question"
            if (
                text.startswith("MYRMIA")
                and isinstance(obj, dict)
                and set(obj) == {"notes"}
                and type(obj["notes"]) is int
                and obj["notes"] >= 0
            ):
                return "notes read"
            return "command"
        except ValueError:
            return "malformed command"
    if re.search(
        r'(?i)\b(?:MYRMIA|LOOKUP)\b|\{\s*"(?:notes?|list|read|outline|question|write_file)"\s*:',
        text,
    ):
        return "mixed or bare command"
    return "text"


def assesses(key, response, item, parsed):
    text = response["reply"].strip()
    if response["finish"] != "stop" or category(text) != "text":
        return False
    if key.endswith("solve"):
        return True
    if key.endswith("bad"):
        return parsed[0] is False and bool(re.match(r"(?is)^FAIL[:\s]+\S", text))
    if parsed[0] is not True or not text.startswith("PASS "):
        return False
    try:
        quote = json.loads(text[5:])
        return isinstance(quote, str) and bool(quote.strip()) and quote in item["candidate"]
    except ValueError:
        return False


def score(record, parsed, order, votes):
    packet = packets(record, order)
    assert len(votes) == 2 and all(v.keys() == packet.keys() for v in votes)
    assert set(parsed) == {k for k in order if not k[:-1].endswith("solve")}
    results = {}
    for code, name in zip(packet, order, strict=True):
        reply = record["replies"][name]
        eligible = assesses(name[:-1], reply, packet[code], parsed.get(name))
        good = [reviewed(v, code) for v in votes]
        results[name] = dict(
            form=category(reply["reply"]),
            eligible=eligible,
            votes=good,
            passed=eligible and all(good),
        )
    wins = [k for k in tasks() if results[k + "B"]["passed"] and not results[k + "A"]["passed"]]
    losses = [k for k in tasks() if results[k + "A"]["passed"] and not results[k + "B"]["passed"]]
    disputed = [k for k, v in results.items() if len(set(v["votes"])) > 1]
    advance = (
        not disputed
        and not losses
        and all(results[k + "B"]["passed"] for k in tasks())
        and any(k.startswith("notices") and k.endswith("solve") for k in wins)
    )
    return dict(results=results, disputed=disputed, wins=wins, losses=losses, advance=advance)


def seal():
    return {
        k: trial.digest((BASE / (k + ".json")).read_bytes())
        for k in ("verified", "order", "packet", "parsed")
    }


def prepare():
    record = read(BASE / "verified.json")
    assert record == batch.verify_batch(BASE, OUT, register)
    calls, parsed = capture.collect(record["replies"])
    assert calls == record["freeze"]["calls"]
    order = list(calls)
    secrets.SystemRandom().shuffle(order)
    trial.save(BASE / "order.json", order)
    trial.save(BASE / "parsed.json", parsed)
    trial.save(BASE / "packet.json", packets(record, order))
    trial.save(BASE / "seal.json", seal())


def assemble():
    assert seal() == read(BASE / "seal.json")
    record = read(BASE / "verified.json")
    parsed = read(BASE / "parsed.json")
    order = read(BASE / "order.json")
    assert read(BASE / "packet.json") == packets(record, order)
    votes = [read(BASE / f"votes-{i}.json") for i in (1, 2)]
    return dict(
        record=record,
        parsed=parsed,
        order=order,
        votes=votes,
        cases=capture.cases(),
        grade=score(record, parsed, order, votes),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    action = sys.argv[1]
    if action == "prepare":
        prepare()
    elif action == "score":
        data = assemble()
        assert data["record"] == batch.verify_batch(BASE, OUT, register)
        assert capture.collect(data["record"]["replies"])[1] == data["parsed"]
        trial.save(BASE / "scored.json", data)
    else:
        batch.execute(action, BASE, OUT, register)
