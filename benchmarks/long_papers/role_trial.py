"""Collect paired first-turn review calls using sealed independent labels."""

import os
import re
import sys

from benchmarks import intent
from benchmarks import queued_trial as trial
from benchmarks.single_return import gate

from . import live, review_trial
from . import role_inputs as inputs
from .audit import load
from .reader import checked
from .review_inputs import digest
from .run import begin

SERIES = inputs.SERIES
PROOF = inputs.PRIVATE / "proof.json"


def targets(key, visible, full):
    # A visible rejection must also have a verified defect on full-source review.
    baseline = visible if visible == full else "uncertain"
    result = {"C": baseline, "S": baseline, "F": full}
    if key.startswith("control-"):
        expected = {"good": "PASS", "bad": "FAIL"}[key.rsplit("-", 1)[1]]
        for arm, value in result.items():
            if value != expected or full != expected:
                result[arm] = "uncertain"
    return result


def excerpt_access(item):
    """Count repeated passages per review. A line locator is not a paragraph ID."""
    paper = item["packet"]["paper"].splitlines()
    notes = item["task"]["source_notes"]
    excerpts = notes.splitlines()
    labeled = missing = elsewhere = 0
    for entry in excerpts:
        locator, text = entry.split(" ", 1)
        number = int(re.fullmatch(r"paper[.]txt:(\d+)", locator)[1])
        assert 1 <= number <= len(paper)
        source = paper[number - 1]
        assert text and text in source
        marker = re.match(r"^\[E\d+\]", source)
        if marker:
            labeled += 1
            missing += marker[0] not in text
            elsewhere += marker[0] not in notes
    return {
        "passages": len(excerpts),
        "labeled": labeled,
        "missing_here": missing,
        "missing_throughout": elsewhere,
    }


def manifest(data, revision):
    visible = inputs.seal("visible", data)
    full = inputs.seal("full", data)
    order = []
    items = {}
    for i, (key, item) in enumerate(data.items()):
        order.extend(key + "-" + arm for arm in inputs.ORDERS[i % len(inputs.ORDERS)])
        items[key] = {
            "capture": item["capture"],
            "history": item["history"],
            "excerpt_access": excerpt_access(item) if item["history"] else None,
            "body": digest(item["body"]),
            "paper": digest(item["packet"]["paper"]),
            "payloads": {a: digest(p) for a, p in item["requests"].items()},
            "targets": targets(key, visible[key], full[key]),
        }
    blocked = {
        arm: [
            k
            for k, v in items.items()
            if k.startswith("control-") and v["targets"][arm] == "uncertain"
        ]
        for arm in "CSF"
    }
    return {
        "model": trial.MODEL,
        "digest": trial.DIGEST,
        "context": 262144,
        "service": "0.40.25",
        "revision": revision,
        "bindings": inputs.binding(data),
        "seals": {
            k: trial.digest((inputs.PRIVATE / (k + ".json")).read_bytes())
            for k in ("visible", "full")
        },
        "timeout": 180,
        "order": order,
        "items": items,
        "blocked": blocked,
    }


def preparation(frozen):
    """Reproduce pre-inference counts without publishing documents or judge keys."""
    return {
        "plan": frozen["bindings"]["plan"],
        "seals": frozen["seals"],
        "blocked": frozen["blocked"],
        "cases": {
            k: {field: v[field] for field in ("history", "excerpt_access", "targets")}
            for k, v in frozen["items"].items()
        },
    }


def proof(folder):
    assert (folder / "finished.json").exists() != (folder / "stop.json").exists()
    return trial.files(folder)


def collect(data, frozen):
    intent.clean(frozen["revision"])
    assert not PROOF.exists()
    assert len(frozen["order"]) == len(set(frozen["order"])) == 51
    print("Unresolved controls before collection", frozen["blocked"], flush=True)
    with live.service_lanes() as locked:
        begin(SERIES)
        trial.save(SERIES / "freeze.json", frozen)
        try:
            review_trial.sweep(SERIES, frozen, data, locked=locked)
        finally:
            if (SERIES / "finished.json").exists() or (SERIES / "stop.json").exists():
                trial.save(PROOF, proof(SERIES))


def verify(folder, frozen, data):
    complete = (folder / "finished.json").exists()
    terminal = load(folder / ("finished.json" if complete else "stop.json"))
    review_trial.coverage(frozen["order"], terminal, complete)
    records = {}
    if terminal["captures"]:
        initial = load(folder / "initial.json")
        gate.validate(initial, before=True)
        assert bool(initial["active"]) != (folder / "load.json").exists()
        lanes = initial["idle_lanes"]
        assert ".0" in lanes

        def snapshot(path):
            info = load(path)
            gate.validate(info, before=True)
            trial.loaded(info)
            assert info["idle_lanes"] == lanes

        snapshot(folder / "loaded.json")
    for name, sig in terminal["captures"].items():
        path = folder / name
        key, arm = name.rsplit("-", 1)
        item = data[key]
        snapshot(path / "before.json")
        snapshot(path / "after.json")
        assert load(path / "claim.json")["payload"] == frozen["items"][key]["payloads"][arm]
        capture = checked(path / "capture.json", sig)
        stats = review_trial.validate(capture, item, arm, frozen["timeout"])
        records[name] = (item, capture, stats)
    return terminal, records


def inspect():
    assert load(PROOF) == proof(SERIES)
    data = inputs.cases()
    frozen = load(SERIES / "freeze.json")
    assert frozen == manifest(data, frozen["revision"])
    assert preparation(frozen) == load(inputs.PUBLIC / "preparation.json")
    return frozen, *verify(SERIES, frozen, data)


def packets(records, full):
    group = {}
    for name, (item, capture, _) in records.items():
        if name.endswith("-F") != full:
            continue
        packet = inputs.packet(item, full)
        reply = capture["record"]
        group[name] = dict(packet, reply=reply["content"], tools=reply["tools"])
    return group


def prepare():
    _, _, records = inspect()
    root = inputs.PRIVATE / "judges"
    root.mkdir(mode=0o700)
    orders = {}
    for level in ("visible", "full"):
        group = packets(records, level == "full")
        if group:
            for i in range(3):
                name = f"{level}-{i}"
                orders[name] = inputs.distribute(root / name, group)
    trial.save(root / "orders.json", orders)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    os.umask(0o077)
    if sys.argv[1:] == ["prepare"]:
        prepare()
    elif sys.argv[1:] == ["inspect"]:
        print(len(inspect()[2]), "closed")
    elif sys.argv[1:] in (["check"], ["collect"]):
        data = inputs.cases()
        frozen = manifest(data, trial.command("git", "rev-parse", "HEAD"))
        assert preparation(frozen) == load(inputs.PUBLIC / "preparation.json")
        print(
            len(frozen["order"]),
            "calls planned. Unresolved controls",
            frozen["blocked"],
            flush=True,
        )
        if sys.argv[1:] == ["collect"]:
            collect(data, frozen)
    else:
        raise SystemExit("Choose check, collect, inspect or prepare")
