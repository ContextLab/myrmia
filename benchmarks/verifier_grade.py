"""Classify one visible verifier response and apply the predeclared advancement rule."""

from collections import Counter
import json
import random
import re

from myrmia import documents, shared_pool
from myrmia.controller import Controller
from .spending.paper_transport import require


def command(detail):
    if not re.match(r"^MYRMIA\s+\{", detail):
        return "invalid command"
    try:
        obj = shared_pool.parse(detail[6:])
        for k, v in obj.items():
            if k in ("note", "find", "prefix"):
                require(isinstance(v, str) and (v.strip() or k == "prefix"), "String expected")
                v.encode()
            else:
                require(k != "cells" and type(v) is int and v >= 0, "Nonnegative index expected")
    except (ValueError, RecursionError):
        return "invalid command"
    return "scratch request" if obj.keys() & {"note", "notes"} else "file request"


def structured(text, body):
    try:
        obj = json.loads(text, object_pairs_hook=shared_pool.unique)
        if (
            not isinstance(obj, dict)
            or set(obj) != {"action", "detail"}
            or not all(isinstance(x, str) and x.strip() for x in obj.values())
        ):
            return "invalid object", ""
        action, detail = obj["action"], obj["detail"]
        detail.encode()
        if action == "pass":
            if (
                len(detail.splitlines()) != 1
                or any(c in detail for c in "\n\r")
                or not any(detail in line for line in body.splitlines())
            ):
                return "invalid quote", ""
            if documents.quote_error("PASS " + json.dumps(detail), body, minimum=1):
                return "invalid quote", ""
            return "pass", ""
        if action == "fail":
            return "fail", detail
        if action == "needs_test":
            return "needs_test", ""
        if action == "command":
            return command(detail), ""
    except (ValueError, RecursionError):
        pass
    return "invalid object", ""


def legacy(text, body):
    if text.startswith("MYRMIA"):
        return command(text), ""
    accepted, _ = Controller._rubric_verdict({}, body, text)
    if accepted:
        return "pass", ""
    if accepted is False:
        return "fail", re.sub(r"^[:.]?(?:[ \t]|\r?\n)?", "", text[4:], count=1)
    if text.upper().startswith("NEEDS_TEST"):
        return "needs_test", ""
    if text.upper().startswith("PASS"):
        return "invalid quote", ""
    return "invalid verdict", ""


def classify(arm, body, reply):
    require(arm in ("A", "B", "C") and reply["finish"] in ("length", "stop"), "Protocol")
    text = reply["reply"].strip()
    if reply["finish"] == "length":
        status, fix = "length", ""
    elif not text:
        status, fix = "blank", ""
    else:
        status, fix = legacy(text, body) if arm == "A" else structured(reply["reply"], body)
    # Diagnostic markers only. Never use a fragment to grant approval.
    apparent = bool(re.match(r"(?i)^PASS\b", text) or re.search(r'"action"\s*:\s*"pass"', text))
    return dict(
        status=status,
        correction=fix,
        pass_marker=apparent or status in ("pass", "invalid quote"),
        bare=arm == "A" and text.upper() in ("PASS", "PASS:", "PASS."),
        echo=text == body,
    )


def decisions(cases, replies):
    result = {}
    for n, case in enumerate(cases, 1):
        for version in ("correct", "wrong"):
            for arm in "ABC":
                key = f"{n:02}-{version}-{arm}"
                result[key] = classify(arm, case[version], replies[key])
    require(set(result) == set(replies), "Missing or additional replies")
    return result


def ballots(cases, results):
    keys = [k for k, v in results.items() if "-wrong-" in k and v["status"] == "fail"]
    random.Random(4193).shuffle(keys)
    mapping = {f"item{i:02}": k for i, k in enumerate(keys, 1)}
    packet = {
        i: dict(cases[int(k[:2]) - 1], correction=results[k]["correction"])
        for i, k in mapping.items()
    }
    return mapping, packet


def grade(cases, replies, votes):
    require(len(cases) == 14 and len(votes) == 2, "Incomplete study")
    results = decisions(cases, replies)
    mapping, _ = ballots(cases, results)
    for sheet in votes:
        require(
            set(sheet) == set(mapping) and all(type(x) is bool for x in sheet.values()),
            "Incomplete grades",
        )
    for i, k in mapping.items():
        results[k]["votes"] = [v[i] for v in votes]
    counts = {
        a: Counter(positive=0, inline=0, sourced=0, harmful=0, actionable=0, generated=0)
        for a in "ABC"
    }
    for k, item in results.items():
        n, version, arm = k.split("-")
        score = counts[arm]
        score["generated"] += replies[k]["usage"]["completion_tokens"]
        score[version + " " + item["status"]] += 1
        if item["status"] == "pass":
            if version == "correct":
                score["positive"] += 1
                score["sourced" if cases[int(n) - 1]["files"] else "inline"] += 1
            else:
                score["harmful"] += 1
        if "votes" in item and all(item["votes"]):
            score["actionable"] += 1
    return dict(counts=counts, results=results, advance=advance(counts))


def advance(counts):
    a = counts["A"]
    eligible = []
    for arm in "BC":
        c = counts[arm]
        if (
            c["harmful"] == 0
            and c["positive"] >= 12
            and c["inline"] >= 3
            and c["sourced"] >= 8
            and c["actionable"] >= max(12, a["actionable"])
            and (
                c["positive"] >= a["positive"] + 2
                or (a["harmful"] >= 2 and c["positive"] >= a["positive"])
            )
        ):
            eligible.append((-c["positive"], -c["actionable"], c["generated"], arm))
    return min(eligible)[-1] if eligible else None
