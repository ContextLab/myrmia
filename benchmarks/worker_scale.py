"""Measure the same graph with no model, then exercise cross-file batches locally."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import time

from myrmia import Client
from myrmia.task_graph import require
from myrmia.task_logic import Goal
from myrmia.task_prompts import PathWorker, render
from . import small_worker as local
from .prompt_quality import cases, server


def long_case():
    # The useful rows straddle both halves of both files. No filler whitespace.
    first = [(1, f"author{i}", "mentor", f"person{i}") for i in range(48)]
    second = [(2, f"person{i}", "editor", f"editor{i}") for i in range(48)]
    first[0] = (1, "Ada", "mentor", "Ben")
    first[-1] = (1, "Ada", "mentor", "Cal")
    second[0] = (2, "Cal", "editor", "Eve")
    second[-1] = (2, "Ben", "editor", "Dee")
    goal = Goal("Ada", ("path", ("edge", 1, "mentor"), ("edge", 2, "editor")))
    return "long", goal, (tuple(first), tuple(second)), ("Dee", "Eve")


def trial(problem, model=None, *, replan=False):
    name, goal, pages, expected = problem
    meter = local.Meter()
    meter.constrained = "workspace"
    prompts = []

    def predict(text):
        prompts.append(text)
        return meter(text)

    worker = None
    tokens = None
    if model:
        tokens = len(local.post("tokenize", content=render(goal, pages))["tokens"])
        require(tokens > 1024, "Single call unexpectedly fits")
        worker = PathWorker(predict, fits=local.fits, max_calls=16, replan=replan)
    docs = [("facts", json.dumps(page).encode()) for page in pages]
    before = time.monotonic()
    with tempfile.TemporaryDirectory() as folder, Client(folder) as client:
        graph = client.stage_query(goal, docs, project="paths", block_size=48, fanout=2)
        result = graph.evaluate(worker=worker)
        recovered = client.task_graph(graph.id, project="paths").verified_result()
        require(result == recovered and result.answer == expected, "Reopened answer mismatch")
        if worker:
            require(
                worker.stats["object_splits"]
                and worker.stats["calls"] == len(prompts) == len(meter.records)
            )
        return dict(
            case=name,
            model=model or "exact",
            answer=result.answer,
            expected=expected,
            correct=True,
            seconds=round(time.monotonic() - before, 3),
            whole_tokens=tokens,
            counters=dict(worker.stats) if worker else {},
            events=worker.events if worker else [],
            prompts=prompts,
            trace=meter.records,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--server", default="/Applications/Ollama.app/Contents/Resources/llama-server"
    )
    parser.add_argument("--replan", action="store_true")
    parser.add_argument("models", nargs="*", choices=local.MODELS)
    args = parser.parse_args()
    for case in (*cases(), long_case()):
        print(json.dumps(trial(case)), flush=True)
    for model in args.models:
        with server(args.server, model) as weight:
            print(
                json.dumps(
                    dict(
                        model=model,
                        weights=weight,
                        files={
                            n: sha256(Path(n).read_bytes()).hexdigest()
                            for n in (
                                "benchmarks/worker_scale.py",
                                "benchmarks/small_worker.py",
                                "myrmia/task_prompts.py",
                                "myrmia/task_context.py",
                            )
                        },
                    )
                ),
                flush=True,
            )
            print(json.dumps(trial(long_case(), model, replan=args.replan)), flush=True)
