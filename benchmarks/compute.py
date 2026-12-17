"""Warm local compute-time replay using Ollama's evaluation and wall-time counters."""

from benchmarks import study_gate
import argparse
import json
from pathlib import Path
import time
import urllib.request

from . import cascade, frontier, prefilter, scale

STRIDE = 8


def timed(model, text, *, quiz, confidence):
    study_gate.legacy_entry("compute.timed")
    body = dict(
        model=model,
        messages=[dict(role="user", content=text)],
        stream=False,
        think=False,
        logprobs=confidence,
        options=dict(
            temperature=0, seed=42, num_ctx=2048 if quiz else 4096, num_predict=1 if quiz else 192
        ),
    )
    request = urllib.request.Request(
        scale.API + "chat", json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    start = time.monotonic_ns()
    with urllib.request.urlopen(request, timeout=180) as file:
        response = json.load(file)
    wall = time.monotonic_ns() - start
    return dict(
        wall=wall,
        **{
            k: response[k]
            for k in (
                "prompt_eval_count",
                "prompt_eval_duration",
                "eval_count",
                "eval_duration",
                "total_duration",
                "load_duration",
            )
        },
    )


def measure(folder, archive, assets, output):
    study_gate.legacy_entry("compute.measure")
    inputs = list(frontier.cases(folder))[::STRIDE]
    start = time.perf_counter()
    batches, requests = prefilter.prepare(archive)
    cpu = time.perf_counter() - start
    print("specialist setup and scoring, seconds", cpu, flush=True)
    alternatives = cascade.read_rows(assets, "large", batches)
    loaded = scale.check_models()
    with output.open("x") as file:
        for model in [scale.SMALL, scale.LARGE]:
            with scale.session(model, loaded):

                def record(task, key, arm, text, confidence=False):
                    result = timed(model, text, quiz=task != "reviews", confidence=confidence)
                    item = dict(dataset=task, id=key, arm=arm, model=model, **result)
                    print(json.dumps(item, separators=(",", ":")), file=file, flush=True)

                timed(model, "Choose a letter A or B.", quiz=True, confidence=True)
                for i, (dataset, key, question, choices, _) in enumerate(inputs):
                    arms = ["small", "rotated"] if model == scale.SMALL else ["large"]
                    for arm in arms:
                        record(
                            dataset,
                            key,
                            arm,
                            frontier.prompt(question, choices, arm == "rotated")[0],
                            True,
                        )
                    if i % 16 == 0:
                        print(model, "quiz", i, flush=True)
                timed(
                    model, scale.prompt(["Wonderful.", "Terrible."]), quiz=False, confidence=False
                )
                for i, (batch, request, other) in enumerate(
                    zip(batches, requests, alternatives, strict=True)
                ):
                    texts = [t for t, _ in batch.values()]
                    if model == scale.SMALL:
                        record("reviews", i, "small", scale.prompt(texts), True)
                        continue
                    groups = {
                        "large": texts,
                        "classifier": [texts[j] for j in request["indices"]],
                        "confidence": [texts[j] for j in other["confidence"]["indices"]],
                    }
                    names = list(groups)
                    for arm in names[i % 3 :] + names[: i % 3]:
                        if groups[arm]:
                            record("reviews", i, arm, scale.prompt(groups[arm]))
                    print(model, "reviews", i, flush=True)


REVIEW_ARMS = {
    "small": ("small",),
    "large": ("large",),
    "classifier": ("classifier",),
    "confidence": ("small", "confidence"),
}


def read(path):
    study_gate.legacy_entry("compute.read")
    return list(map(json.loads, path.read_text().splitlines()))


def index(rows, records):
    expected = {
        (r["dataset"], r["id"], arm): model
        for r in rows[::STRIDE]
        for arm, model in frontier.ARMS.items()
    }
    expected.update(
        {
            ("reviews", i, arm): scale.SMALL if arm == "small" else scale.LARGE
            for i in range(cascade.N)
            for arm in REVIEW_ARMS
        }
    )
    times = {}
    for r in records:
        key = r["dataset"], r["id"], r["arm"]
        if key not in expected or expected.pop(key) != r["model"]:
            raise ValueError("Unexpected timing, duplicate or wrong model")
        for field in (
            "wall",
            "prompt_eval_duration",
            "eval_duration",
            "load_duration",
            "total_duration",
            "prompt_eval_count",
            "eval_count",
        ):
            if (
                type(r[field]) is not int
                or r[field] < 0
                or (
                    field in ("wall", "total_duration", "prompt_eval_count", "eval_count")
                    and not r[field]
                )
            ):
                raise ValueError("Invalid counter")
        times[key] = r
    if expected:
        raise ValueError("Incomplete timing run")
    return times


def summarize(records):
    return dict(
        calls=len(records),
        wall=sum(r["wall"] for r in records) / 1e9,
        evaluation=sum(r["prompt_eval_duration"] + r["eval_duration"] for r in records) / 1e9,
    )


def report(rows, records, *, dataset=None):
    from myrmia import ConfidenceGate

    policies = frontier.report(rows)
    times = index(rows, records)
    quiz = {}
    for i, entry in enumerate(policies["arc"]):
        method = entry["method"]
        gates = {d: ConfidenceGate(group[i]["cutoff"]) for d, group in policies.items()}
        used = [
            times[r["dataset"], r["id"], arm]
            for r in rows[::STRIDE]
            if dataset is None or r["dataset"] == dataset
            for arm in frontier.select(r, method, gates[r["dataset"]])
        ]
        quiz[method if entry["loss"] is None else f"{method} {entry['loss']:.1%}"] = summarize(used)
    reviews = {
        name: summarize([times["reviews", i, a] for i in range(cascade.N) for a in arms])
        for name, arms in REVIEW_ARMS.items()
    }
    return {"quiz": quiz, "reviews": reviews}


def chart(rows, records):
    """Wall seconds per strategy on each timed subset, in frontier.report order."""
    study_gate.legacy_entry("compute.chart")
    return {
        dataset: [
            round(v["wall"], 5) for v in report(rows, records, dataset=dataset)["quiz"].values()
        ]
        for dataset in frontier.SOURCES
    }


def main():
    study_gate.legacy_entry("compute.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, default=Path("docs/assets"))
    parser.add_argument("--folder", type=Path, default=Path(".benchmarks/frontier"))
    parser.add_argument("--reviews", type=Path, default=Path(".benchmarks/reviews.zip"))
    parser.add_argument(
        "--chart", type=Path, help="Save per-dataset wall times for the interactive comparison"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--output", type=Path, help="Make new local Ollama calls")
    group.add_argument("--rescore", type=Path, help="Use existing timing records")
    args = parser.parse_args()
    if args.output:
        measure(args.folder, args.reviews, args.assets, args.output)
    rows = read(args.assets / "frontier.jsonl")
    records = read(args.output or args.rescore or args.assets / "compute.jsonl")
    results = report(rows, records)
    if args.chart:
        args.chart.write_text(json.dumps(chart(rows, records), indent=2) + "\n")
    print("Warm model calls only. Classifier excludes CPU preparation and scoring.")
    for task, policies in results.items():
        print(task, "calls, evaluation seconds, wall seconds, wall time saved")
        for name, data in policies.items():
            print(
                name,
                data["calls"],
                round(data["evaluation"], 3),
                round(data["wall"], 3),
                f"{1 - data['wall'] / policies['large']['wall']:.1%}",
            )


if __name__ == "__main__":
    main()
