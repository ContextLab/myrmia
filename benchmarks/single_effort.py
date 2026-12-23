"""Paired first-response experiment on one local model. Never dispatch on replay."""

from collections import Counter
import json
import os
from pathlib import Path
import random
import re
import sys
from unittest.mock import patch

from myrmia import file_verdicts, shared_pool, project
from myrmia.controller import Controller
from . import named_recheck as fixture, recheck_report
from .named_recheck import runner, intent, require, service, trial

ROOT = Path(__file__).resolve().parents[1] / "plans/allocation/single-effort"
ORDERS = ("ABDC", "BCAD", "CDBA", "DACB")
CAP = 4096
BATCH = 1800
SEEDS = (5528, 3813)


def validate(raw_bytes, body, *, verifier):
    """Only the pinned medium envelope can include one separate, private string."""
    effort = body["reasoning_effort"]
    require(__debug__ and verifier and body["max_tokens"] == CAP, "Wrong study settings")
    if effort == "none":
        return runner.check(raw_bytes, body, verifier=True)
    require(effort == "medium", "Unknown setting")
    raw = json.loads(raw_bytes, object_pairs_hook=shared_pool.unique)
    [choice] = raw["choices"]
    message = choice["message"]
    private = message.pop("reasoning", None)
    require(isinstance(private, str) and private.strip(), "No reasoning signal")
    usage = raw["usage"]
    details = usage.get("completion_tokens_details", {})
    require(type(details) is dict, "Invalid breakdown")
    counts = [d.pop("reasoning_tokens") for d in (usage, details) if "reasoning_tokens" in d]
    # Run all of the ordinary strict checks on the public fields. The separate
    # counts are checked here since they can exhaust a length-limited reply.
    reply = runner.check(service.encoded(raw), body, verifier=True)
    count = counts[0] if counts else None
    total = usage["completion_tokens"]
    require(
        all(type(n) is int and n == count and 0 < n <= total for n in counts)
        and (count != total or (reply["finish"] == "length" and not reply["reply"].strip())),
        "Invalid reasoning counts",
    )
    reply["reasoning"] = dict(separate_field=True, nonempty=True, reported=count)
    return reply


def setup(case, quality, version, *, marker=None):
    name = case["path"]
    body = case[quality]
    with patch.object(file_verdicts, "VERSION", version):
        capture = fixture.fixture(case, body, False, inspect_replay=recheck_report.inspect_replay)
    steps = capture["steps"]
    payload = steps[-1]["payload"]
    [message] = payload["messages"]
    text = message["content"]
    marker = marker or (
        f"\nOutput path: {name}\nFile contents:\n{body}\nEnd of file."
        if version
        else f"\nOUTPUT:\n## {name}\n{body}\n"
    )
    require(
        payload
        == dict(
            model=trial.MODEL,
            messages=[dict(role="user", content=text)],
            temperature=0.2,
            stream=False,
            max_tokens=1024,
            reasoning_effort="none",
        )
        and text.count(marker) == 1
        and "GOAL: " + case["prompt"] + "\n" in text
        and (file_verdicts.INSTRUCTION in text) == bool(version)
        and len(service.encoded(payload)) + CAP + 1024 < 262144,
        "Review boundary",
    )
    files = case["files"]
    if files:
        directory = json.loads(text.split(project.HELP + "\n")[1].splitlines()[0])
        paths = sorted(files)
        require(
            directory["files"]
            == [[i, p, len(files[p].encode()), "text"] for i, p in enumerate(paths)]
            and len(paths) == directory["count"] == 2
            and directory["next"] is None
            and sorted(directory["samples"], key=lambda x: x["id"])
            == [dict(id=i, start=0, text=files[p], next=None) for i, p in enumerate(paths)],
            "Lost evidence",
        )
    return capture, text.replace(marker, "<draft>")


def schedule(cases, *, prepare=setup, seed=8924, none_cap=CAP):
    require(
        len(cases) == len({r["path"] for r in cases}) == 12
        and sum(bool(r["files"]) for r in cases) == 8
        and Counter(r["category"] for r in cases) == dict(calculation=4, omission=4, unsupported=4),
        "Coverage",
    )
    order = list(range(12))
    random.Random(seed).shuffle(order)
    fixtures, calls, common, initial = {}, {}, {}, {}
    counts = Counter()
    for visit in (0, 1):
        for pos, i in enumerate(order):
            quality = "good" if (pos + visit) % 2 == 0 else "bad"
            case = cases[i]
            require(case["good"] != case["bad"], "Unchanged draft")
            key = f"{i + 1:02}-{quality}"
            fixtures[key] = []
            for version in (0, 1):
                capture, masked = prepare(case, quality, version)
                require(common.setdefault((i, version), masked) == masked, "Different inputs")
                opening = [s["payload"] for s in capture["steps"][:2]]
                require(initial.setdefault(i, opening) == opening, "Different setup")
                fixtures[key].append(capture)
            for arm in ORDERS[counts[quality] % 4]:
                capture = fixtures[key][int(arm in "CD")]
                payload = capture["steps"][-1]["payload"]
                calls[key + "-" + arm] = dict(
                    payload,
                    max_tokens=CAP if arm in "BD" else none_cap,
                    reasoning_effort="medium" if arm in "BD" else "none",
                )
            counts[quality] += 1
    return fixtures, calls


def registration(*, root=ROOT, build=schedule):
    require(__debug__, "Enable assertions")
    head = trial.command("git", "rev-parse", "HEAD")
    intent.clean(head)
    cases = runner.load(root / "cases.json")
    fixtures, calls = build(cases)
    directory = root.relative_to(ROOT.parents[2]).as_posix()
    paths = trial.command("git", "ls-files", "myrmia", "benchmarks", directory).splitlines()
    return dict(
        head=head,
        python=sys.version,
        seconds=BATCH,
        timeout=30,
        model=trial.MODEL,
        digest=trial.DIGEST,
        version="0.40.25",
        window=262144,
        endpoint=trial.ENDPOINT,
        cases=cases,
        fixtures=fixtures,
        calls=calls,
        order=list(calls),
        inputs={
            p: trial.digest(Path(p).read_bytes())
            for p in paths
            if p.endswith(".py") or p.startswith(directory + "/")
        },
        wire={k: trial.digest(service.encoded(v)) for k, v in calls.items()},
    )


def attempted(reply):
    """Count a leading PASS separately even when the quote or finish is invalid."""
    return bool(re.match(r"(?i)^PASS\b", reply["reply"].strip()))


def decision(case, quality, reply):
    if reply["finish"] != "stop":
        return "length"
    text = reply["reply"]
    if not text.strip():
        return "empty"
    passed, _ = Controller._rubric_verdict({}, case[quality], text)
    return "approve" if passed is True else "reject" if passed is False else "unresolved"


def ballot(cases, replies, seed):
    keys = []
    for k, r in replies.items():
        number, quality, _ = k.split("-")
        if decision(cases[int(number) - 1], quality, r) == "reject":
            keys.append(k)
    keys.sort()
    random.Random(seed).shuffle(keys)
    mapping = {f"set{SEEDS.index(seed) + 1}-review{i}": k for i, k in enumerate(keys, 1)}
    packet = {}
    for label, k in mapping.items():
        number, quality, _ = k.split("-")
        case = cases[int(number) - 1]
        packet[label] = dict(
            prompt=case["prompt"],
            files=case["files"],
            draft=case[quality],
            review=replies[k]["reply"],
        )
    return mapping, packet


def counts(cases, replies, votes):
    """Evaluate the frozen first-response rule. A helpful FAIL still is not a repair."""
    require(len(votes) == 2, "Both graders required")
    results = {}
    for seed, vote in zip(SEEDS, votes, strict=True):
        mapping, _ = ballot(cases, replies, seed)
        require(set(mapping) == set(vote), "Unmatched vote")
        for label, key in mapping.items():
            v = vote[label]
            require(
                type(v["useful"]) is bool and isinstance(v["reason"], str) and v["reason"].strip(),
                "Missing grade",
            )
            results.setdefault(key, []).append(v["useful"])
    totals = {}
    for arm in "ABCD":
        scores = Counter()
        for i, case in enumerate(cases, 1):
            for quality in ("good", "bad"):
                key = f"{i:02}-{quality}-{arm}"
                r = replies[key]
                ok = quality == "good"
                result = decision(case, quality, r)
                scores[quality + "_" + result] += 1
                scores[quality + "_attempted"] += int(attempted(r))
                if result == "approve" and ok and case["files"]:
                    scores["sourced"] += 1
                if result == "reject":
                    if len(set(results[key])) > 1:
                        scores["disagreement"] += 1
                    if not ok and all(results[key]):
                        scores["useful"] += 1
                        scores[case["category"]] += 1
        totals[arm] = scores
    require(len(replies) == 96 and len(cases) == 12, "Incomplete batch")
    return totals


def score(cases, replies, votes):
    totals = counts(cases, replies, votes)
    base = totals["A"]
    candidates = []
    for arm, s in totals.items():
        if (
            arm != "A"
            and s["good_approve"] >= max(10, base["good_approve"] + 2)
            and s["sourced"] >= 6
            and not s["bad_approve"]
            and s["useful"] >= max(9, base["useful"])
            and min(s[k] for k in ("calculation", "omission", "unsupported")) >= 2
        ):
            candidates.append(arm)

    def rank(a):
        s = totals[a]
        return (
            s["bad_approve"],
            -s["good_approve"],
            -s["useful"],
            a in "BD",
            sum(r["elapsed"] for k, r in replies.items() if k.endswith("-" + a)),
        )

    return dict(
        totals=totals,
        advance=min(candidates, key=rank, default=None),
        reference=min("AC", key=rank),
    )


def verified(out):
    return runner.verified(
        out, register=registration, verifier=True, validator=validate, include_elapsed=True
    )


def main(action, out, *, register=registration, validator=validate):
    os.umask(0o077)
    require(
        __debug__ and out.resolve().is_relative_to(Path(".benchmarks").resolve()),
        "Private capture only",
    )
    settings = dict(register=register, verifier=True, validator=validator)
    if action == "freeze":
        out.mkdir(mode=0o700)
        trial.save(out / "freeze.json", register())
    elif action == "run":
        runner.run(out, **settings)
    elif action == "verify":
        record, replies = runner.verified(out, include_elapsed=True, **settings)
        for seed in SEEDS:
            _, packet = ballot(record["cases"], replies, seed)
            trial.save(out.with_name(out.name + f"-{seed}.json"), packet)
        print(len(replies), "checks and", len(packet), "rejections per grader")
    else:
        raise ValueError("Expected freeze, run or verify")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
