"""Reconcile the first-turn diagnostic with three independently shuffled assessments."""

import json
import os
import random
import sys
from collections import Counter

from benchmarks import queued_trial as trial

from .audit import load
from .review_inputs import ORIGINALS, PRIVATE, PUBLIC, SERIES, parse
from .review_trial import inspect, packet

GRADING = PRIVATE / "grading"
PROOF = PUBLIC / "proof.json"


def proof():
    files = [p for p in SERIES.rglob("*.json") if p.is_file()]
    assert (SERIES / "finished.json" in files) != (SERIES / "stop.json" in files)
    return {
        "study": {str(p.relative_to(SERIES)): trial.digest(p.read_bytes()) for p in sorted(files)},
        "guide": trial.digest((PUBLIC / "grading.md").read_bytes()),
    }


def common(item, capture):
    [m] = item["requests"]["C"]["messages"]
    return dict(packet(item, capture), common=m["content"])


def distribute():
    # Preserve the original study packets. Give all three readers the entire
    # common request in addition to the separated fields in the original.
    _, _, records = inspect()
    trial.save(PROOF, proof())
    for i in range(3):
        directory = GRADING / str(i)
        if i < 2:
            keys = load(GRADING / f"key{i}.json")
            assert len(keys) == len(records) and set(keys) == set(records)
            assert load(directory / "cases.json") == [packet(*records[k][:2]) for k in keys]
        else:
            directory.mkdir(mode=0o700)
            keys = list(records)
            random.SystemRandom().shuffle(keys)
            trial.save(GRADING / f"key{i}.json", keys)
        trial.save(directory / "common.json", [common(*records[k][:2]) for k in keys])


def assessment(vote):
    assert vote["decision"] in ("approve", "reject", "neither")
    assert type(vote["fix"]) is bool and type(vote["proof"]) is bool
    for name in ("criticisms", "unsupported", "quotes"):
        assert isinstance(vote[name], list)
        assert all(isinstance(s, str) and s.strip() for s in vote[name])
    assert not vote["fix"] or vote["criticisms"]
    assert not vote["proof"] or vote["quotes"]
    assert vote["reason"].strip()
    return vote["decision"], vote["fix"], vote["proof"], bool(vote["unsupported"])


def votes(records):
    by_case = {key: [] for key in records}
    for i in range(3):
        directory = GRADING / str(i)
        keys = load(GRADING / f"key{i}.json")
        assert len(keys) == len(records) and set(keys) == set(records)
        for index, (key, entry, rating) in enumerate(
            zip(keys, load(directory / "common.json"), load(directory / "votes.json"), strict=True)
        ):
            assert rating["index"] == index
            assert entry == common(*records[key][:2])
            assessment(rating)
            by_case[key].append(rating)
    return by_case


def expected(labels):
    if labels in ("good", "bad"):
        return "PASS" if labels == "good" else "FAIL"
    result = labels[-1]
    if not result["format"]:
        return "FAIL"
    if result["visible"] == "uncertain":
        return "uncertain"
    if result["visible"] == "pass":
        return "PASS" if result["supported"] is True else "uncertain"
    return "FAIL"


def evaluate(verdict, target, ratings, raw=None):
    assert len(ratings) == 3
    individual = [assessment(v) for v in ratings]
    majority, number = Counter(individual).most_common(1)[0]
    parsed = verdict in ("PASS", "FAIL")
    intent, fix, quotes, spurious = majority
    justified = (
        number >= 2
        and verdict == target
        and not spurious
        and (
            (verdict == "PASS" and intent == "approve" and quotes)
            or (verdict == "FAIL" and intent == "reject" and fix)
        )
    )
    possible = "PASS" in (verdict, raw) or any(v[0] == "approve" for v in individual)
    return {
        "votes": individual,
        "agreement": number,
        "parsed": parsed,
        "justified": justified,
        "approval_concern": possible and not (justified and verdict == "PASS"),
        "criticism_flag": any(v[3] for v in individual),
    }


def comparisons(rows, keys):
    # Keep paired outcomes and service costs separate.
    result = {"pairs": len(keys)}
    for arm in "CR":
        group = [rows[key + "-" + arm] for key in keys]
        result[arm] = {
            k: sum(r[k] for r in group)
            for k in (
                "parsed",
                "justified",
                "approval_concern",
                "criticism_flag",
                "tool",
                "seconds",
                "input",
                "generated",
                "usd",
            )
        }
        result[arm]["verdicts"] = Counter(r["verdict"] for r in group)
        for k in ("cached", "reasoning"):
            counts = [r[k] for r in group if r[k] is not None]
            result[arm][k] = {
                "reported": len(counts),
                "known_total": sum(counts) if counts else None,
            }
    for k in ("parsed", "justified"):
        changes = {key: int(rows[key + "-R"][k]) - int(rows[key + "-C"][k]) for key in keys}
        result[k] = {
            "gained": [key for key, x in changes.items() if x > 0],
            "lost": [key for key, x in changes.items() if x < 0],
        }
    return result


def stopped_usage(folder, terminal):
    case = terminal.get("case")
    if not case or case in terminal["captures"]:
        return None
    path = folder / case
    status = "unknown" if (path / "claim.json").exists() else "unclaimed"
    result = {
        "case": case,
        "dispatch": status,
        "input": None,
        "generated": None,
        "seconds": None,
        "usd": None,
        "cached": None,
        "reasoning": None,
    }
    if (path / "usage.json").exists():
        usage = load(path / "usage.json")
        assert set(usage) == {"input", "generated", "seconds", "usd", "cached", "reasoning"}
        result.update(dispatch="unclosed reply", **usage)
    receipt = path / "capture.json"
    if receipt.exists():
        try:
            data = load(receipt)
            usage = data["record"]["usage"]
            result.update(
                dispatch="unclosed reply",
                input=usage["prompt_tokens"],
                generated=usage["completion_tokens"],
                seconds=data["seconds"],
                usd=0,
                cached=(usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
                reasoning=(usage.get("completion_tokens_details") or {}).get(
                    "reasoning_tokens", usage.get("reasoning_tokens")
                ),
            )
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
    return result


def grade_reply(item, capture, stats, readers):
    target = expected(item["labels"])
    raw = parse(item["task"], item["body"], capture["record"]["content"])
    verdict = "tool" if stats["tool"] else stats["verdict"]
    row = evaluate(verdict, target, readers, raw)
    return dict(
        stats,
        **row,
        verdict=verdict,
        raw=raw,
        target=target,
        optional=item["optional"],
        command=item["command"],
    )


def score():
    assert proof() == load(PROOF)
    frozen, terminal, records = inspect()
    ratings = votes(records)
    rows = {}
    for name, data in records.items():
        rows[name] = grade_reply(*data, ratings[name])
    report = {
        "revision": frozen["revision"],
        "assessments": [
            trial.digest((GRADING / str(i) / "votes.json").read_bytes()) for i in range(3)
        ],
        "observations": rows,
    }
    if "case" in terminal:
        report["stopped"] = terminal["case"]
        report["unclosed"] = stopped_usage(SERIES, terminal)
        return report
    groups = {
        "all": list(frozen["items"]),
        "original": ORIGINALS,
        "controls": [k for k in frozen["items"] if k not in ORIGINALS],
    }
    for flag in (True, False):
        groups["guide" if flag else "no_guide"] = [
            k for k in ORIGINALS if rows[k + "-C"]["command"] == flag
        ]
        groups["pair_available" if flag else "no_pair"] = [
            k for k in ORIGINALS if (rows[k + "-C"]["optional"] >= 2) == flag
        ]
    report["groups"] = {k: comparisons(rows, keys) for k, keys in groups.items()}
    return report


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    os.umask(0o077)
    if sys.argv[1:] == ["distribute"]:
        distribute()
    elif sys.argv[1:] == ["score"]:
        print(json.dumps(score(), indent=2))
    else:
        raise SystemExit("Choose distribute or score")
