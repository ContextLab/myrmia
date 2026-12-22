"""One classification per unmodified user message. See plans/allocation/intent-comparison.md."""

import json
import os
from pathlib import Path
import random
import re
import sys
import time

from benchmarks import group_review as service, queued_trial as trial
from myrmia import allocation, file_sets, ollama_review, project

ROOT = service.ROOT / "intent"
PLAN = service.ROOT / "intent-comparison.md"
HASH = {
    "development": "025e142d73269c700705f9c6861836192339174debf0fdd9f9ceab06f9e86c43",
    "controls": "7f473626f1b7a9cae121ec5fb6a25a22b8545a7ed8956f66426931dfb431f065",
    "held": "3659f53ffe23133055a629a61bdfdd297fe06804668d1121b2ae2370e6a7c1f9",
}
RULE = """Identify the new text files the user explicitly asks you to deliver.
Return only a JSON array of their exact relative paths in first mention order, once each.
Preserve spelling, capitalization, spaces and folders. Do not include surrounding quotes.
Do not include sources, earlier files, mentions in examples, downloads, forbidden files,
or filenames discussed as advice. Do not invent names. If no named new files are
requested, return []. Classify the request only. Do not carry it out.
Input filenames (JSON): """
SUFFIX = r"\.(?ai:txt|md|csv|json|py|css|js|xml|tsv)"
TOKEN = re.compile(
    rf"""(?<![^\s(\[{{])(?:([`'"])((?:(?!\1)[^\n])+?{SUFFIX})\1|([\w./-]+{SUFFIX}))"""
    r"(?=$|\s|[.,:;!?]*(?:[)\]}]|\s|$))"
)


def load(name, path):
    raw = path.read_bytes()
    if trial.digest(raw) != HASH[name]:
        raise ValueError("Input hash mismatch")
    return json.loads(raw)


def development():
    rows = load("development", ROOT / "development.json")
    for ordinal, manifest in [("third", trial.THIRD), ("fourth", trial.FOURTH)]:
        folder = ROOT.parent / f"{ordinal}-queued-results" / "case"
        assert trial.files(folder) == manifest
        inputs = [p.removeprefix("project/") for p in manifest if p.startswith("project/")]
        rows.append(
            dict(
                goal=(folder / "request.txt").read_bytes().decode(),
                inputs=inputs,
                outputs=list(json.loads((folder / "key.json").read_bytes())["expected_files"]),
            )
        )
    return rows + load("controls", ROOT / "controls.json")


def payload(goal, inputs):
    return dict(
        model=trial.MODEL,
        reasoning_effort="none",
        temperature=0,
        max_tokens=192,
        messages=[
            dict(role="system", content=RULE + json.dumps(inputs, ensure_ascii=False)),
            dict(role="user", content=goal),
        ],
    )


def current(goal, inputs):
    files = [dict(id=i, text=True, path=p) for i, p in enumerate(inputs)]
    return list(dict.fromkeys(allocation._requirements(goal, files)[0]))


def literal(goal, inputs):
    paths = [m[2] or m[3] for m in TOKEN.finditer(goal)]
    return list(dict.fromkeys(p for p in paths if p not in inputs))


def decode(text):
    try:
        value = json.loads(text)
        json.dumps(value, ensure_ascii=False).encode("utf8")
    except (ValueError, RecursionError):
        return None
    return value if isinstance(value, list) and all(isinstance(p, str) for p in value) else None


def guard(proposal, goal, inputs):
    if proposal is None:
        return None
    if proposal != [p for p in literal(goal, inputs) if p in proposal]:
        return None
    try:
        allocation.validate_destinations(proposal)
        project.validate_paths(inputs + proposal)
    except ValueError:
        return None
    return proposal


def score(predicted, expected):
    if predicted is None:
        return "invalid"
    if predicted == expected:
        return "exact"
    if set(predicted) - set(expected):
        return "extra"
    if not predicted:
        return "missed"
    if len(predicted) != len(set(predicted)):
        return "invalid"
    return "partial" if len(predicted) < len(expected) else "order"


def measured(function, *args):
    start = time.monotonic()
    result = function(*args)
    return result, time.monotonic() - start


def envelope(data):
    """Accept the pinned Ollama chat shape only. Unknown fields stay private."""
    raw = json.loads(data, object_pairs_hook=file_sets.unique)
    assert set(raw) <= {
        "id",
        "object",
        "created",
        "model",
        "system_fingerprint",
        "choices",
        "usage",
    }
    assert isinstance(raw["choices"], list)
    [choice] = raw["choices"]
    assert set(choice) <= {"index", "message", "finish_reason"}
    assert set(choice["message"]) == {"role", "content"}
    usage = raw["usage"]
    assert set(usage) <= {
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
        "prompt_tokens_details",
        "completion_tokens_details",
        "reasoning_tokens",
    }
    for field, key in [
        ("prompt_tokens_details", "cached_tokens"),
        ("completion_tokens_details", "reasoning_tokens"),
    ]:
        if field in usage:
            details = usage[field]
            assert isinstance(details, dict) and set(details) <= {key}
            if key in details:
                assert type(details[key]) is int
    if "reasoning_tokens" in usage:
        assert type(usage["reasoning_tokens"]) is int
    assert usage["prompt_tokens"] + 192 <= 262144
    return raw


def observe(folder, name, body):
    raw, elapsed = measured(service.call, body, folder, name, 30)
    assert elapsed <= 30 and raw == envelope((folder / (name + ".raw")).read_bytes())
    text = service.public_result(raw, body)
    text.encode("utf8")
    # Screen escaped markers even if the response is otherwise malformed JSON.
    visible = re.sub(r"\\u([0-9A-Fa-f]{4})", lambda m: chr(int(m[1], 16)), text)
    assert not ollama_review.MARKER.search(visible.replace(r"\/", "/"))
    for value in decode(text) or []:
        assert not ollama_review.MARKER.search(value)
    signal = service.reasoning_summary(raw)
    service.check_signal(signal, "none")
    counts = raw["usage"]
    return dict(
        payload=body,
        reply=text,
        seconds=elapsed,
        model=raw["model"],
        finish=raw["choices"][0]["finish_reason"],
        signal=signal,
        input=counts["prompt_tokens"],
        generated=counts["completion_tokens"],
        cached=(counts.get("prompt_tokens_details") or {}).get("cached_tokens"),
    )


def classify(row, record):
    args = row["goal"], row["inputs"]
    choices, seconds = {}, {}
    for name, f in (("current", current), ("literal", literal)):
        choices[name], seconds[name] = measured(f, *args)
    choices["raw"], parse = measured(decode, record["reply"])
    choices["guarded"], check = measured(guard, choices["raw"], *args)
    seconds.update(raw=record["seconds"] + parse, guarded=record["seconds"] + parse + check)
    scores = {k: score(v, row["outputs"]) for k, v in choices.items()}
    return dict(
        expected=row["outputs"],
        predictions=choices,
        scores=scores,
        seconds=seconds,
        call=record,
    )


def comparison(rows, method):
    delta = [
        int(r["scores"][method] == "exact") - int(r["scores"]["current"] == "exact") for r in rows
    ]
    rng = random.Random(37)
    draws = sorted(sum(rng.choices(delta, k=len(rows))) for _ in range(10000))
    return dict(
        wins=delta.count(1),
        losses=delta.count(-1),
        points=[round(x * 100 / len(rows), 2) for x in [sum(delta), draws[249], draws[9749]]],
    )


def run(rows, folder, head):
    folder.mkdir(mode=0o700)
    bodies = [payload(r["goal"], r["inputs"]) for r in rows]
    clean(head)
    trial.save(
        folder / "freeze.json",
        dict(
            head=head,
            plan=trial.digest(PLAN.read_bytes()),
            code=trial.digest(Path(__file__).read_bytes()),
            inputs=HASH,
            utc=time.time(),
            order=[trial.digest(service.encoded(b)) for b in bodies],
        ),
    )
    trial.save(folder / "payloads.json", bodies)
    started = time.monotonic()
    name = "setup"
    try:
        info = service.verify_service()
        trial.save(folder / "before.json", info)
        if not info["active"]:
            trial.save(
                folder / "load.json", trial.local("generate", dict(model=trial.MODEL, stream=False))
            )
        ready = service.verify_service()
        trial.save(folder / "ready.json", ready)
        trial.loaded(ready)
        results = []
        for i, (row, body) in enumerate(zip(rows, bodies, strict=True)):
            name = f"{i:02d}"
            record = observe(folder, name, body)
            trial.save(folder / (name + ".json"), record)
            results.append(classify(row, record))
            print(folder.name, name, round(record["seconds"], 3), flush=True)
        name = "postflight"
        info = service.verify_service()
        trial.save(folder / "after.json", info)
        trial.loaded(info)
        clean(head)
        trial.save(folder / "results.json", results)
    except Exception as exc:
        trial.save(
            folder / "stop.json",
            dict(item=name, kind=type(exc).__name__, elapsed=time.monotonic() - started),
        )
        raise


def clean(head):
    assert trial.command("git", "rev-parse", "HEAD") == head and not trial.command(
        "git", "status", "--porcelain"
    )


def main(held, folder):
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    os.umask(0o077)
    folder.mkdir(mode=0o700)
    head = trial.command("git", "rev-parse", "HEAD")
    rows = development()
    assert len(rows) == 48
    run(rows, folder / "development", head)
    reserved = load("held", held)
    assert len(reserved) == 24
    run(reserved, folder / "held", head)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("python -m benchmarks.intent HELD_JSON NEW_PRIVATE_FOLDER")
    main(*map(Path, sys.argv[1:]))
