"""Replay a two-article citation check on the direct HotpotQA model calls."""

from benchmarks import study_gate
import argparse
import json
from pathlib import Path

from . import hotpot
from .frontier import interval


def span_match(record, context):
    """Check span presence and valid citations, without assuming entailment."""
    passages = {(title, i): text for title, i, text in hotpot.passages(context).values()}
    refs = [tuple(pair) for pair in record["sources"]]
    answer = hotpot.normalize(record["answer"])
    if (
        not answer
        or answer in {"yes", "no", "noanswer"}
        or len({t for t, _ in refs}) < 2
        or any(ref not in passages for ref in refs)
    ):
        return False
    return any(f" {answer} " in f" {hotpot.normalize(passages[ref])} " for ref in refs)


def replay(path, folder):
    study_gate.legacy_entry("evidence_gate.replay")
    cases = {r["id"]: r for r in hotpot.sample(path, 64)}
    groups = []
    for model in ("llama3", "qwen35"):
        records = list(map(json.loads, (folder / f"hotpot-{model}.jsonl").read_text().splitlines()))
        expected = {"llama3": "llama3.2:3b", "qwen35": "qwen/qwen4-35b-a3b"}[model]
        if any(r["model"] != expected for r in records):
            raise ValueError("Unexpected worker in HotpotQA receipts")
        groups.append({r["id"]: r for r in hotpot.rescore(cases, records) if r["mode"] == "direct"})
    for mode in ("large", "small", "evidence"):
        totals = dict(small=[0, 0, 0], large=[0, 0, 0])
        seconds = 0.0
        wins = losses = correct = joint = 0
        for key, row in cases.items():
            small, large = [g[key] for g in groups]
            use_small = mode == "small" or (
                mode == "evidence" and span_match(small, row["context"])
            )
            selected = small if use_small else large
            for worker, record in [("small", small), ("large", large)]:
                if (worker == "small" and mode == "large") or (worker == "large" and use_small):
                    continue
                seconds += record["seconds"]
                usage = record["calls"][0]["usage"]
                totals[worker][0] += 1
                totals[worker][1] += usage["prompt_tokens"]
                totals[worker][2] += usage["completion_tokens"]
            score = selected["scores"]["em"]
            correct += score
            joint += selected["scores"]["joint_em"]
            wins += int(score > large["scores"]["em"])
            losses += int(score < large["scores"]["em"])
        print(
            mode,
            correct,
            joint,
            totals,
            round(seconds, 3),
            wins,
            losses,
            interval(wins, losses, len(cases)) if mode != "large" else None,
        )


if __name__ == "__main__":
    study_gate.legacy_entry("evidence_gate.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--folder", type=Path, default=Path("docs/assets"))
    args = parser.parse_args()
    replay(args.dataset, args.folder)
