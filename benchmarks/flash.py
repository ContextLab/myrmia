"""Optional local OpenJev Flash 9B comparison with the paired Qwen calls."""

from benchmarks import study_gate
import argparse
import json
from pathlib import Path
import time
import urllib.request

from myrmia import DelegationPolicy

from . import compute, frontier

MODEL = "OpenJev-Flash-9B-MLX-4bit"
SHIM = "81a22f1b1b89"
EXPECTED = (
    f"{MODEL} T=1.07 noul=1.074766,0.0 flags="
    '{"perms":1,"stagger":true,"loop_break":false,"compact":false,"compact_cap":0,'
    '"layout":"","pad":0,"targeted":true,"instr_style":"pyrepr"}'
    f" shim=shim.py@{SHIM}"
)


def ask(port, question, choices):
    # Keys must be unique even on questions containing duplicate choices.
    study_gate.legacy_entry("flash.ask")
    options = dict(zip(frontier.LETTERS[: len(choices)], choices, strict=True))
    payload = dict(
        model="openjev",
        state={"question": question},
        questions={
            "answer": dict(
                type="choice",
                instructions="Which option best answers the question?",
                criteria=options,
            )
        },
    )
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/systemone",
        json.dumps(payload).encode(),
        {"Content-Type": "application/json"},
    )
    start = time.monotonic_ns()
    with urllib.request.urlopen(request, timeout=120) as f:
        response = json.load(f)
    wall = time.monotonic_ns() - start
    if response["model"] != EXPECTED or response["usage"]["output_tokens"] != 0:
        raise ValueError("Check the local model, helper version and Flash calibration")
    answer = response["answers"]["answer"]
    probabilities = answer["probabilities"]
    if probabilities.keys() != options.keys():
        raise ValueError("Unexpected option labels")
    return dict(
        model=MODEL,
        text=answer["choice"],
        probabilities=probabilities,
        wall=wall,
        tokens_in=response["usage"]["input_tokens"],
    )


def collect(folder, output, port):
    study_gate.legacy_entry("flash.collect")
    ask(port, "Which is even?", ["two", "three"])
    cases = list(frontier.cases(folder))
    with output.open("x") as out:
        for i, (dataset, key, question, choices, _) in enumerate(cases):
            record = ask(port, question, choices)
            print(
                json.dumps(dict(dataset=dataset, id=key, **record), separators=(",", ":")),
                file=out,
                flush=True,
            )
            if i % 32 == 0:
                print(i, record, flush=True)


def pair(rows, records):
    for row, record in zip(rows, records, strict=True):
        probs = record["probabilities"]
        text = record["text"]
        if (
            record["dataset"] != row["dataset"]
            or record["id"] != row["id"]
            or record["model"] != MODEL
            or probs.keys() != set(frontier.LETTERS[: row["options"]])
            or text not in probs
            or any(type(p) not in (int, float) or not 0 <= p <= 1 for p in probs.values())
            or abs(sum(probs.values()) - 1) > 0.0003
            or probs[text] != max(probs.values())
            or type(record["wall"]) is not int
            or type(record["tokens_in"]) is not int
            or record["wall"] <= 0
            or record["tokens_in"] <= 0
        ):
            raise ValueError("Invalid OpenJev prediction or question mismatch")
        yield dict(row, flash=dict(record, score=probs[text], tokens_out=0))


def fit(rows, held_out, loss, first_pass):
    """Split the calibration loss budget between stages, keeping Qwen as reference."""
    train = [r for r in rows if r["dataset"] != held_out]
    gates = {}
    for arm in ("small", "flash") if first_pass else ("flash",):

        def decision(r):
            if arm == "flash" and "small" in gates and accepts(r, "small", gates["small"]):
                # Keep skipped examples in the denominator. No Flash loss is possible here.
                return None, False, False
            return (
                r[arm]["score"] if frontier.prediction(r, arm) is not None else None,
                frontier.prediction(r, arm) == r["gold"],
                frontier.prediction(r, "large") == r["gold"],
            )

        gates[arm] = DelegationPolicy.fit(
            map(decision, train), max_loss=loss / 2 if first_pass else loss
        ).gate
    return gates


def accepts(row, arm, gate):
    return frontier.prediction(row, arm) is not None and gate.accepts(row[arm]["score"])


def select(row, gates):
    if gates is None:
        return ("flash",)
    calls = []
    for arm, gate in gates.items():
        calls.append(arm)
        if accepts(row, arm, gate):
            return tuple(calls)
    return (*calls, "large")


def report(rows, records, timings):
    frontier.report(rows)
    times = compute.index(rows, timings)
    paired = list(pair(rows, records))
    baseline = sum(times[r["dataset"], r["id"], "large"]["wall"] for r in paired[:: compute.STRIDE])
    for loss in (None, 0, 0.01, 0.02, 0.03, 0.05):
        for first_pass in (False, True) if loss is not None else (False,):
            gates = {
                d: fit(paired, d, loss, first_pass) if loss is not None else None
                for d in frontier.SOURCES
            }
            correct = dict.fromkeys(frontier.SOURCES, 0)
            timed = dict.fromkeys(("small", "flash", "large"), 0)
            flash_calls = referrals = tokens = wall = wins = losses = 0
            for i, r in enumerate(paired):
                dataset = r["dataset"]
                used = select(r, gates[dataset])
                final = frontier.prediction(r, used[-1]) == r["gold"]
                reference = frontier.prediction(r, "large") == r["gold"]
                correct[dataset] += final
                wins += final and not reference
                losses += reference and not final
                flash_calls += "flash" in used
                referrals += "large" in used
                for arm in used:
                    tokens += r[arm]["tokens_in"] + r[arm]["tokens_out"]
                    if i % compute.STRIDE == 0:
                        timed[arm] += 1
                        wall += (
                            r[arm]["wall"]
                            if arm == "flash"
                            else times[dataset, r["id"], arm]["wall"]
                        )
            yield dict(
                loss=loss,
                llama_first=first_pass,
                n=len(paired),
                correct=sum(correct.values()),
                per_set=correct,
                wins=wins,
                losses=losses,
                flash=flash_calls,
                referrals=referrals,
                tokens=tokens,
                timed_n=len(paired[:: compute.STRIDE]),
                timed_calls=timed,
                seconds=round(wall / 1e9, 3),
                saved=round(100 * (1 - wall / baseline), 2),
            )


def main():
    study_gate.legacy_entry("flash.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, default=Path("docs/assets"))
    parser.add_argument("--folder", type=Path, default=Path(".benchmarks/frontier"))
    parser.add_argument(
        "--timings", type=Path, help="Matched Ollama timings from benchmarks.compute"
    )
    parser.add_argument("--port", type=int, default=3000)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--output", type=Path, help="Collect fresh local predictions")
    group.add_argument("--rescore", type=Path)
    args = parser.parse_args()
    if args.output:
        collect(args.folder, args.output, args.port)
    for result in report(
        compute.read(args.assets / "frontier.jsonl"),
        compute.read(args.output or args.rescore or args.assets / "flash.jsonl"),
        compute.read(args.timings or args.assets / "compute.jsonl"),
    ):
        print(result)


if __name__ == "__main__":
    main()
