"""Matched prompt comparisons with local models, synthetic names and exact answers."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.request import urlopen

from myrmia import Client
from myrmia.native import checksum
from myrmia.task_graph import require
from myrmia.task_logic import Goal, execute, verify
from myrmia.task_prompts import PathWorker, RuleWorker, render
from . import small_worker as local


def cases():
    directory = (
        (1, "Ada", "mentor", "Ben"),
        (1, "Ada", "mentor", "Cal"),
        (2, "Ben", "editor", "Dee"),
        (2, "Cal", "editor", "Eve"),
        (1, "Cal", "editor", "Finn"),
        (2, "Ada", "mentor", "Gus"),
    )
    stops = (
        (2, "Jet", "visits", "Hill"),
        (2, "Jet", "visits", "Lake"),
        (3, "Hill", "near", "Park"),
        (3, "Lake", "near", "Park"),
        (1, "Lake", "near", "City"),
        (4, "Park", "near", "Hill"),
    )
    for tag, start, first, last, rows, expect in (
        (
            "directory",
            "Ada",
            (1, "mentor"),
            "editor",
            directory,
            ((1, ("Finn",)), (2, ("Dee", "Eve"))),
        ),
        ("stops", "Jet", (2, "visits"), "near", stops, ((3, ("Park",)), (4, ()))),
    ):
        for scope, answer in expect:
            goal = Goal(start, ("path", ("edge", *first), ("edge", scope, last)))
            pages = (rows[:3], rows[3:])
            proof = execute(goal, pages)
            require(verify(goal, pages, proof) and proof.answer == answer, "Wrong reference")
            yield tag + str(scope), goal, pages, answer


@contextmanager
def server(exe, model):
    folder = Path.home() / (
        ".lmstudio/models/lmstudio-community/Qwen4-35B-A3B-GGUF"
        if model == "qwen35b"
        else ".ollama/models/blobs"
    )
    local.model_file = folder / local.MODELS[model]
    weight = checksum(local.model_file)
    args = [
        exe,
        "--host",
        "127.0.0.1",
        "--port",
        "18543",
        "-m",
        str(local.model_file),
        "--device",
        "none",
        "-ngl",
        "0",
        "-c",
        "1024",
        "-np",
        "1",
        "-t",
        "4",
        "-tb",
        "4",
        "--no-repack",
        "--no-op-offload",
        "--no-warmup",
        "--reasoning",
        "off",
    ]
    with subprocess.Popen(args, stdout=subprocess.DEVNULL) as process:
        try:
            for i in range(120):
                time.sleep(1)
                require(process.poll() is None, "Local model failed to load")
                try:
                    with urlopen("http://127.0.0.1:18543/health", timeout=2) as r:
                        if json.load(r)["status"] == "ok":
                            break
                except OSError:
                    pass
            else:
                raise TimeoutError("Model startup exceeded budget")
            yield weight
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()


def collect(model, stage):
    if stage == "joins":
        from myrmia.admission import Pool
        from .task_cases import dispatch_cases, dispatch_oracle

        for domain in (0, 1):
            case = next(dispatch_cases(domain))
            expected, _ = dispatch_oracle(case)
            meter = local.Meter()
            meter.constrained = "joins"
            prompts = []

            def predict(text):
                prompts.append(text)
                return meter(text)

            worker = RuleWorker(predict, fits=local.fits, max_calls=24)
            before = time.monotonic()
            with tempfile.TemporaryDirectory() as folder, Client(folder) as client:
                client._controller.local_pool = Pool(Path(folder) / "offline.lock")
                run = client.stage_decision(case.parts, project="joins")
                result = run.solve(worker=worker)
                answer = (result.destinations[0], result.eligible)
                require(
                    answer == expected and len(result.destinations) == 1 and result == run.result()
                )
                require(len(prompts) == len(meter.records) == worker.stats["calls"])
                yield dict(
                    model=model,
                    stage=stage,
                    case=domain,
                    expected=expected,
                    answer=answer,
                    correct=True,
                    prompts=prompts,
                    trace=meter.records,
                    counters=dict(worker.stats),
                    seconds=round(time.monotonic() - before, 3),
                )
        return
    conditions = [(False, "rows"), (True, "rows"), (False, "sentences"), (True, "sentences")]
    for i, (case, goal, pages, expected) in enumerate(cases()):
        for detailed, layout in (
            conditions[i:] + conditions[:i] if stage == "direct" else [(True, "rows")]
        ):
            meter = local.Meter()
            meter.constrained = True if stage == "direct" else "workspace"
            prompts = []

            def predict(text):
                prompts.append(text)
                return meter(text)

            before = time.monotonic()
            extra = {}
            if stage == "direct":
                text = render(goal, pages, detailed=detailed, layout=layout)
                require(local.fits(text), "Prompt does not fit")
                raw = predict(text)
                try:
                    value = json.loads(raw)
                except ValueError:
                    value = None
            else:
                worker = PathWorker(predict, fits=local.fits, max_calls=12)
                with tempfile.TemporaryDirectory() as folder, Client(folder) as client:
                    graph = client.stage_query(
                        goal,
                        [("facts", json.dumps(page).encode()) for page in pages],
                        project="paths",
                        block_size=48,
                    )
                    result = graph.evaluate(worker=worker)
                    require(
                        result == graph.verified_result() and result.answer == expected,
                        "Incorrect checked result",
                    )
                    value = list(result.answer)
                    extra = dict(events=worker.events, counters=dict(worker.stats))
            require(len(prompts) == len(meter.records), "Unaccounted model call")
            yield dict(
                model=model,
                stage=stage,
                case=case,
                detailed=detailed,
                layout=layout,
                expected=expected,
                answer=value,
                correct=value == list(expected),
                seconds=round(time.monotonic() - before, 3),
                prompts=prompts,
                trace=meter.records,
                **extra,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--server", default="/Applications/Ollama.app/Contents/Resources/llama-server"
    )
    parser.add_argument("--stage", choices=["direct", "harness", "joins"], required=True)
    parser.add_argument("models", nargs="+", choices=local.MODELS)
    args = parser.parse_args()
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
                                "benchmarks/prompt_quality.py",
                                "benchmarks/small_worker.py",
                                "myrmia/task_prompts.py",
                                "myrmia/task_context.py",
                            )
                        },
                    )
                ),
                flush=True,
            )
            for row in collect(model, args.stage):
                print(json.dumps(row), flush=True)
