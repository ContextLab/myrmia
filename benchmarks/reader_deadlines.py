"""Reproduce the reader timing comparison offline, with no model requests."""

from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys
from unittest.mock import patch

from myrmia import resources
from . import section_time

PUBLIC = Path("plans/allocation")
PRIVATE = Path(".benchmarks")
HERE = PUBLIC / "reader-deadlines"
SECTION = "read:section:14"
INTERRUPTED = "reader-capacity/P"
PARTIAL = "f538e3e537a592d1aa95c0fea3a07b76d76b6fca96ac8e031197ced8538b3cea"


def checked(path, digest):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Changed input {path}")
    return json.loads(raw)


def sources():
    """Walk the pinned lists, not the captures that happen to be available."""
    for study, terminal in (
        ("long-papers", "stop.json"),
        ("paper-followup", "finished.json"),
        ("live-planning", "stop.json"),
        ("format-trial", "finished.json"),
    ):
        proof = json.loads((PUBLIC / study / "proof.json").read_bytes())
        key = "terminal" if study == "long-papers" else "series/" + terminal
        stop = checked(PRIVATE / study / "series" / terminal, proof[key])
        for arm, digest in stop["captures"].items():
            if not arm.endswith("-D"):
                yield study, arm, digest
    study = "reader-capacity"
    proof = json.loads((PUBLIC / study / "results.json").read_bytes())
    root = PRIVATE / study / "series"
    stop = checked(root / "failure.json", proof["receipt"])
    assert stop["closed"] == list("AWDS") and stop["attempted"] == list("AWDSP")
    for arm in "AWS":
        digest = stop["seals"][arm + ".json"]
        assert proof["arms"][arm]["receipt"] == digest
        yield study, arm, checked(root / (arm + ".json"), digest)["capture.json"]
    yield study, "P", PARTIAL


def extract():
    data = {}
    for study, arm, digest in sources():
        case = f"{study}/{arm}"
        path = PRIVATE / study / "series" / arm / "capture.json"
        events = checked(path, digest)["trace"]["events"]
        reads = []
        decisions = []
        for i, event in enumerate(events):
            row = event["data"]
            if row.get("service_class") != SECTION:
                continue
            if event["kind"] == "service" and row["turn"] == "answer":
                assert row["complete"]
                reads.append(row["elapsed_s"])
            if event["kind"] != "allowance" or not row.get("section_extra_s"):
                continue
            send, service, end = events[i + 1 : i + 4]
            assert [send["kind"], service["kind"]] == ["send", "service"]
            tx, obs = send["data"], service["data"]
            assert tx["role"] == row["role"]
            assert obs["call"] == tx["call"] == end["data"]["call"]
            kind = obs["turn"]
            assert (
                obs["service_class"]
                == {
                    "answer": SECTION,
                    "tool": "tool",
                    "incomplete": "failed:" + SECTION,
                    "cached": "cached:" + SECTION,
                    "timeout": SECTION,
                }[kind]
            )
            assert obs["complete"] == (kind in ("answer", "cached", "tool"))
            if kind != "timeout":
                assert end["kind"] == "receive"
            else:
                assert case == INTERRUPTED and obs["turn"] == "timeout"
                assert end["kind"] == "transport_error"
            pace = row["pace"]
            assert pace["first_free_s"] == pace["timeout_reserve_s"] == 0
            decisions.append(
                dict(
                    remaining=row["remaining_s"],
                    save=pace["save_s"],
                    floors=row["floors"],
                    weights=row["weights"],
                    assigned=row["seconds"],
                    dispatched=tx["timeout_s"],
                    duration=obs["elapsed_s"],
                    turn=kind,
                )
            )
        data[case] = dict(digest=digest, reads=reads, decisions=decisions)
    return data


def windows(row, fraction):
    # Independent calculation for measured active sections, zero lower bounds.
    floors = row["floors"]
    weights = row["weights"]
    spare = row["remaining"] - row["save"] - sum(floors)
    assert spare > 0 and floors[0] >= resources.DISPATCH_TARGET
    extra = min(fraction * floors[0], spare / 100)
    total = sum(w for f, w in zip(floors, weights, strict=True) if not f)
    result = [f or (spare - extra) * (w / total) for f, w in zip(floors, weights)]
    result[0] += extra
    assert math.isclose(row["save"] + sum(result), row["remaining"])
    for cost, weight, value in zip(floors[1:], weights[1:], result[1:]):
        if cost:
            assert cost == value
        else:
            assert value + 1e-10 >= 0.99 * spare * weight / total
    return result


def compare(data):
    verified = [x for k, r in data.items() if k != INTERRUPTED for x in r["reads"]]
    earlier = json.loads(section_time.TIMING.read_bytes())
    cases = [d for k, r in data.items() if k != INTERRUPTED for d in r["decisions"]]
    n = len(cases)
    cases.extend(data[INTERRUPTED]["decisions"])
    [stop] = [r for r in cases if r["turn"] == "timeout"]
    assert stop == data[INTERRUPTED]["decisions"][-1]
    assert len(verified) == 85 and len(cases) == 39
    assert Counter(r["turn"] for r in cases[:n]) == dict(answer=23, tool=3, cached=6, incomplete=3)
    assert [r["turn"] for r in cases[n:]] == ["answer"] * 3 + ["timeout"]
    assert all(math.isfinite(x) and x > 0 for x in verified)
    losses = [r["assigned"] - r["dispatched"] for r in cases]
    assert min(losses) >= 0 and max(losses) < 0.015
    for r in cases:
        assert math.isclose(windows(r, 0.25)[0], r["assigned"])
    print(len(verified), "verified durations, max", max(verified))
    print(len(data[INTERRUPTED]["reads"]), "earlier replies on interrupted assignment excluded")
    print(len(cases), "extended decisions, max dispatch loss", max(losses))
    eligible = []
    for f in (0, 0.25, 0.5, 0.75, 1):
        covers = True
        for name, r in (("earlier", earlier), ("interrupted", stop)):
            seconds = windows(r, f)[0]
            counts = [sum(x < seconds - t for x in verified) for t in (0.003, 0.015)]
            covers &= min(counts) == len(verified)
            print(f"{f:4.0%} {name:12} {seconds:6.3f} s, fits at 3 and 15 ms", counts)
        fits = [
            r["duration"] < windows(r, f)[0] - loss
            for r, loss in zip(cases[:-1], losses[:-1], strict=True)
        ]
        print(
            "  recorded turns within original context",
            sum(fits[:n]),
            "of",
            n,
            "closed,",
            sum(fits[n:]),
            "of 3 observed before timeout",
        )
        if covers and all(fits[:n]):
            eligible.append(f)
    assert min(eligible) == resources.SECTION_HEADROOM == 0.5
    return [earlier, *cases]


def pressure(fraction, seconds, *, fixed=None):
    """Five measured readers and two equally weighted, unmeasured jobs."""
    with patch.object(resources, "SECTION_HEADROOM", fraction):
        if fixed is None:
            return section_time.pressure(seconds, use_extra=True)["left_after_save"]
        history = [(5.0, True)] * 3
        for i, duration in enumerate(fixed):
            cost = resources.profile({"read": history})["read"]["conservative"]
            active = resources.service_windows(
                seconds, [cost] * (len(fixed) - i) + [0, 0], protected=1, section=True
            )[0]
            if duration >= active:
                raise ValueError("Reader timed out")
            history.append((duration, True))
            seconds -= duration
        return seconds - 1


def validate(data):
    for row in compare(data):
        actual = resources.service_windows(
            row["remaining"],
            row["floors"],
            weights=row["weights"],
            protected=row["save"],
            section=True,
        )
        assert all(math.isclose(a, b) for a, b in zip(actual, windows(row, 0.5), strict=True))
    for f in (0.25, 0.5):
        try:
            pressure(f, 55)
        except ValueError as exc:
            assert str(exc) == resources.MANDATORY_MISS
        else:
            raise AssertionError("Expected mandatory work to stop")
        assert math.isclose(pressure(f, 100), 35.7184571826586)
        left = pressure(f, 600)
        assert (left / 2 > 235) == (f == 0.25)
        fixed = pressure(f, 600, fixed=[7, 9, 10, 10, 12])
        assert fixed == 551
        print(f"{f:.0%} remaining seconds under full use {left:.3f}, identical demand {fixed}")


def timed():
    for fraction in (0.25, 0.5):
        with patch.object(resources, "SECTION_HEADROOM", fraction):
            for delay, tool in ((0.45, False), (0.7, False), (0.9, False), (0.45, True)):
                result = section_time.timed(True, delay, tool=tool)
                print(fraction, delay, tool, result, flush=True)
                expected = delay < 0.6 or (delay == 0.7 and fraction == 0.5)
                if (result["timeout"] > delay) != expected:
                    raise RuntimeError("Inconclusive timing. Delay missed the intended window.")
                assert (result["status"] == "completed") == expected


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable checks")
    if sys.argv[1:] == ["extract"]:
        print(json.dumps(extract(), sort_keys=True, indent=2))
    elif not sys.argv[1:]:
        validate(json.loads((HERE / "timings.json").read_bytes()))
    elif sys.argv[1:] == ["timed"]:
        timed()
    else:
        raise SystemExit("Choose extract, timed or omit for public replay")
