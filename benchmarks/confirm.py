"""Fresh paired calls with frozen Flash cutoffs, separate from the exploratory curves."""

from benchmarks import study_gate
import argparse
import json
import time
from pathlib import Path

from . import compute, flash, frontier, scale

CUTOFF = {"arc": 0.7433, "book": 0.7228, "cs": 0.7569}
N = 32


def cases(folder):
    study_gate.legacy_entry("confirm.cases")
    initial = set()
    fresh = []
    for i, case in enumerate(frontier.cases(folder, count=frontier.COUNT + N)):
        if i % (frontier.COUNT + N) < frontier.COUNT:
            initial.add(" ".join(case[2].lower().split()))
        else:
            fresh.append(case)
    prompts = {" ".join(item[2].lower().split()) for item in fresh}
    if len(prompts) != len(CUTOFF) * N or prompts & initial:
        raise ValueError("Expected new, distinct question texts")
    yield from fresh


def collect(folder, port, output):
    study_gate.legacy_entry("confirm.collect")
    questions = list(cases(folder))
    flash.ask(port, "Which is even?", ["Two", "Three"])
    with output.open("x") as out:
        for dataset, key, question, choices, gold in questions:
            record = flash.ask(port, question, choices)
            print(
                json.dumps(
                    dict(dataset=dataset, id=key, options=len(choices), gold=gold, **record),
                    separators=(",", ":"),
                ),
                file=out,
                flush=True,
            )


def complete(folder, source, output):
    study_gate.legacy_entry("confirm.complete")
    rows = compute.read(source)
    with output.open("x") as out, scale.session(scale.LARGE, scale.check_models()):
        frontier.infer(scale.LARGE, "Which is even?", ["Two", "Three"], False)
        for (d, key, q, choices, gold), r in zip(cases(folder), rows, strict=True):
            if (r["dataset"], r["id"], r["options"], r["gold"]) != (d, key, len(choices), gold):
                raise ValueError("Unexpected Flash record")
            start = time.monotonic_ns()
            answer = frontier.infer(scale.LARGE, q, choices, False)
            large = dict(answer, model=scale.LARGE, arm="large", wall=time.monotonic_ns() - start)
            print(json.dumps(dict(r, large=large), separators=(",", ":")), file=out, flush=True)


def report(rows, previous):
    keys = {(r["dataset"], r["id"]) for r in rows}
    if (
        len(keys) != len(rows)
        or keys.intersection((r["dataset"], r["id"]) for r in previous)
        or len(rows) != len(CUTOFF) * N
        or any(sum(r["dataset"] == d for r in rows) != N for d in CUTOFF)
    ):
        raise ValueError("Expected distinct fresh questions from each set")
    scores = dict.fromkeys(("flash", "large", "routed"), 0)
    times = scores.copy()
    tokens = scores.copy()
    wins = losses = referrals = 0
    for r in flash.pair(rows, rows):
        large = r["large"]
        frontier.validate(large, "large")
        if (
            type(large["wall"]) is not int
            or large["wall"] <= 0
            or not 0 <= r["gold"] < r["options"] <= len(frontier.LETTERS)
        ):
            raise ValueError("Invalid timing or choice set")
        for arm in ("flash", "large"):
            scores[arm] += frontier.prediction(r, arm) == r["gold"]
            tokens[arm] += r[arm]["tokens_in"] + r[arm]["tokens_out"]
            times[arm] += r[arm]["wall"]
        refer = r["flash"]["score"] < CUTOFF[r["dataset"]]
        referrals += refer
        for arm in ("flash", "large") if refer else ("flash",):
            tokens["routed"] += r[arm]["tokens_in"] + r[arm]["tokens_out"]
            times["routed"] += r[arm]["wall"]
        correct = frontier.prediction(r, "large" if refer else "flash") == r["gold"]
        reference = frontier.prediction(r, "large") == r["gold"]
        scores["routed"] += correct
        wins += correct and not reference
        losses += reference and not correct
    return dict(
        correct=scores,
        referrals=referrals,
        tokens=tokens,
        seconds={k: round(v / 1e9, 3) for k, v in times.items()},
        wins=wins,
        losses=losses,
        interval=frontier.interval(wins, losses, len(rows)),
        saving=round(100 * (1 - times["routed"] / times["large"]), 2),
    )


def main():
    study_gate.legacy_entry("confirm.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path(".benchmarks/frontier"))
    parser.add_argument("--port", type=int, default=3000)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--output", type=Path, help="New directory for two local runs")
    group.add_argument("--rescore", type=Path, default=Path("docs/assets/confirm.jsonl"))
    args = parser.parse_args()
    if args.output:
        args.output.mkdir()
        first = args.output / "flash.jsonl"
        collect(args.folder, args.port, first)
        args.rescore = args.output / "confirm.jsonl"
        complete(args.folder, first, args.rescore)
    print(report(compute.read(args.rescore), compute.read(Path("docs/assets/frontier.jsonl"))))


if __name__ == "__main__":
    study_gate.legacy_entry("confirm.main")
    main()
