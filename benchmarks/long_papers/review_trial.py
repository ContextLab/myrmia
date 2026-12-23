"""First-reply diagnostic. Never open the historical state for writing."""

import os
import random
import re
import sys
import time
from pathlib import Path

from benchmarks import intent
from benchmarks import queued_trial as trial
from benchmarks.short_observe import bounded, screen
from benchmarks.single_return import gate
from myrmia.admission import Pool

from .audit import load
from .observe import Wire
from .reader import checked
from .review_inputs import PRIVATE, SERIES, cases, digest, manifest, parse
from .run import begin, progress, resources


def numeric_usage(raw, limit):
    """Keep only independently valid accounting, even when a reply is unusable."""
    if not isinstance(raw, dict) or raw.get("model") != trial.MODEL:
        return None
    usage = raw.get("usage")
    if not isinstance(usage, dict):
        return None
    counts = [usage.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens")]
    if any(type(n) is not int for n in counts):
        return None
    sent, received, total = counts
    if not (0 < sent <= 262144 - limit and 0 <= received <= limit and sent + received == total):
        return None

    def detail(group, field, maximum):
        reports = [
            obj[field]
            for obj in (usage, usage.get(group))
            if isinstance(obj, dict) and obj.get(field) is not None
        ]
        if reports and all(
            type(n) is int and n == reports[0] and 0 <= n <= maximum for n in reports
        ):
            return reports[0]
        return None

    return {
        "input": sent,
        "generated": received,
        "usd": 0,
        "cached": detail("prompt_tokens_details", "cached_tokens", sent),
        "reasoning": detail("completion_tokens_details", "reasoning_tokens", received - 1),
    }


def measure(path, payload, timeout, *, locked=None):
    resources(path, "before", locked=locked)
    wire = Wire()
    post = wire.post
    costs = []

    def account(*args, **kwargs):
        raw = post(*args, **kwargs)
        usage = numeric_usage(raw, payload["max_tokens"])
        if usage is not None:
            costs.append(usage)
        return raw

    wire.post = account
    trial.save(path / "claim.json", {"payload": digest(payload), "utc": time.time()})
    start = time.monotonic()
    try:
        bounded(
            lambda: wire(trial.ENDPOINT + "/chat/completions", payload, timeout=timeout), timeout
        )
    except BaseException as error:
        try:
            if len(costs) == 1:
                trial.save(path / "usage.json", dict(costs[0], seconds=time.monotonic() - start))
            resources(path, "after", locked=locked)
        except Exception as check:
            raise error from check
        raise
    elapsed = time.monotonic() - start
    [record] = wire.calls
    [flags] = wire.flags
    assert not wire.failed and record["payload"] == payload
    return {
        "record": record,
        "seconds": elapsed,
        "reported_model": wire.reported_model,
        "flags": flags,
    }


def validate(capture, item, arm, timeout):
    record = capture["record"]
    screen(record)
    assert record["payload"] == item["requests"][arm]
    assert capture["reported_model"] == trial.MODEL and 0 <= capture["seconds"] <= timeout
    usage = record["usage"]
    assert usage["total_tokens"] == usage["prompt_tokens"] + usage["completion_tokens"]
    assert (
        usage["prompt_tokens"] > 0
        and 0 <= usage["completion_tokens"] <= record["payload"]["max_tokens"]
    )
    text = record["content"] or ""
    flags = capture["flags"]
    eligible = not flags and record["finish"] == "stop" and not record["tools"]
    verdict = parse(item["task"], item["body"], text) if eligible else "flagged"
    return {
        "verdict": verdict,
        "seconds": capture["seconds"],
        "input": usage["prompt_tokens"],
        "generated": usage["completion_tokens"],
        "cached": (usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
        "reasoning": (usage.get("completion_tokens_details") or {}).get(
            "reasoning_tokens", usage.get("reasoning_tokens")
        ),
        "tool": bool(record["tools"] or re.match(r"^(?:MYRMIA|LOOKUP)\s+\{", text.strip())),
        "flags": flags,
        "finish": record["finish"],
        "usd": 0,
    }


def sweep(folder, frozen, pairs, *, locked=None):
    done = {}
    name = None
    try:
        info = resources(folder, "initial", cold=True, locked=locked)
        if not info["active"]:
            trial.save(folder / "load.json", {"utc": time.time()})
            trial.local("generate", {"model": trial.MODEL, "stream": False})
        resources(folder, "loaded", locked=locked)
        for name in frozen["order"]:
            key, arm = name.rsplit("-", 1)
            item = pairs[key]
            path = folder / name
            begin(path)
            payload = item["requests"][arm]
            assert digest(payload) == frozen["items"][key]["payloads"][arm]
            capture = measure(path, payload, frozen["timeout"], locked=locked)
            trial.save(path / "capture.json", capture)
            resources(path, "after", locked=locked)
            validate(capture, item, arm, frozen["timeout"])
            done[name] = trial.digest((path / "capture.json").read_bytes())
            progress(len(done), name)
    except BaseException as error:
        trial.save(
            folder / "stop.json", {"case": name, "error": type(error).__name__, "captures": done}
        )
        raise
    trial.save(folder / "finished.json", {"captures": done})


def service_lane():
    # Also refuse a locked empty lane, e.g. during a writer to reviewer handoff.
    key = trial.digest(trial.ENDPOINT.encode()) + ".0"
    return Pool(Path.home() / ".cache/myrmia/service" / key).reserve()


def collect():
    pairs = cases()
    revision = trial.command("git", "rev-parse", "HEAD")
    intent.clean(revision)
    frozen = manifest(pairs, revision)
    with service_lane():
        begin(SERIES)
        trial.save(SERIES / "freeze.json", frozen)
        sweep(SERIES, frozen, pairs)


def coverage(order, terminal, complete):
    closed = list(terminal["captures"])
    n = len(closed)
    assert closed == order[:n]
    if complete:
        assert n == len(order)
    elif terminal["case"] is None:
        assert not closed
    else:
        assert terminal["case"] in order[max(0, n - 1) : n + 1]


def inspect(folder=SERIES):
    pairs = cases()
    frozen = load(folder / "freeze.json")
    assert frozen == manifest(pairs, frozen["revision"])
    complete = (folder / "finished.json").exists()
    assert complete != (folder / "stop.json").exists()
    terminal = load(folder / ("finished.json" if complete else "stop.json"))
    order = frozen["order"]
    coverage(order, terminal, complete)
    records = {}
    for name, sig in terminal["captures"].items():
        key, arm = name.rsplit("-", 1)
        path = folder / name
        for side in ("before", "after"):
            info = load(path / (side + ".json"))
            gate.validate(info, before=True)
            trial.loaded(info)
        assert load(path / "claim.json")["payload"] == frozen["items"][key]["payloads"][arm]
        capture = checked(path / "capture.json", sig)
        stats = validate(capture, pairs[key], arm, frozen["timeout"])
        records[name] = (pairs[key], capture, stats)
    return frozen, terminal, records


def packet(item, capture):
    return {
        "question": item["packet"]["question"],
        "visible": item["packet"]["visible"],
        "candidate": item["body"],
        "reply": capture["record"]["content"],
    }


def blind():
    _, _, records = inspect()
    root = PRIVATE / "grading"
    root.mkdir(mode=0o700)
    for i in range(2):
        names = list(records)
        random.SystemRandom().shuffle(names)
        d = root / str(i)
        d.mkdir(mode=0o700)
        trial.save(root / f"key{i}.json", names)
        trial.save(d / "cases.json", [packet(*records[k][:2]) for k in names])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    os.umask(0o077)
    if sys.argv[1:] == ["collect"]:
        collect()
    elif sys.argv[1:] == ["blind"]:
        blind()
    elif sys.argv[1:] == ["check"]:
        pairs = cases()
        print(len(pairs), "paired inputs verified")
    else:
        raise SystemExit("Choose check, collect or blind")
