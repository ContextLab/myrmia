"""Public development set. The hand answers and the verifier are never worker inputs."""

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
from .prompt_quality import server

ROOT = Path(__file__).resolve().parent
SOURCES = [ROOT / f"worker_ten_{name}.json" for name in "ab"]
LIMIT = 12


def reference(case):
    # Evaluate a join directly on the source rows, independent of Myrmia's plan.
    names = [case["start"]]
    steps = []
    for edition, relation in case["edges"]:
        matches = [
            (i, j)
            for i, (_, rows) in enumerate(case["files"], 1)
            for j, (n, x, r, y) in enumerate(rows)
            if n == edition and x in names and r == relation
        ]
        names = sorted({case["files"][i - 1][1][j][3] for i, j in matches})
        steps.append(dict(sources=matches, result=names))
    require(
        [s["result"] for s in steps] == case["steps"], f"Reference disagreement for {case['id']}"
    )
    return steps


def cases():
    questions = [q for path in SOURCES for q in json.loads(path.read_text())]
    require(len(questions) == len({q["id"] for q in questions}) == 10)
    for case in questions:
        reference(case)
    return questions


def inputs(case):
    goal = Goal(case["start"], ("path", *(("edge", n, r) for n, r in case["edges"])))
    pages = tuple(tuple(map(tuple, rows)) for _, rows in case["files"])
    return goal, pages


class Observed(PathWorker):
    """Instrument the existing worker without changing prompts or routing."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.attempts = []
        self.handoffs = []

    def _ask(self, text, expected, role):
        first = self.stats["calls"]
        node = len(self.space.nodes) + 1
        value = super()._ask(text, expected, role)
        self.attempts.append(
            dict(
                role=role,
                node=node,
                ended=self.space.nodes[node - 1].get("status"),
                reason=self.space.nodes[node - 1].get("reason"),
                begin=first,
                end=self.stats["calls"],
                expected=expected,
                status=self.events[-1][1],
                accepted=value,
            )
        )
        return value

    def _step(self, subjects, edge, pages, index, total):
        start = self.stats["exact"]
        value = super()._step(subjects, edge, pages, index, total)
        self.handoffs.append(
            dict(
                step=index,
                subjects=subjects,
                edge=edge,
                result=value,
                repairs=self.stats["exact"] - start,
            )
        )
        return value


def trial(case, model, arm, meter, fits):
    goal, pages = inputs(case)
    truth = case["steps"][-1]
    prompts = []

    def predict(text):
        prompts.append(text)
        return meter(text)

    start = time.monotonic()
    row = dict(case=case["id"], model=model, arm=arm, expected=truth)
    if arm == "direct":
        meter.constrained = True
        text = render(goal, pages)
        row["eligible"] = fits(text)
        answer = None
        if row["eligible"]:
            try:
                answer = json.loads(predict(text))
            except json.JSONDecodeError:
                pass
    else:
        worker = None
        if arm != "exact":
            meter.constrained = "workspace"
            worker = Observed(predict, fits=fits, max_calls=LIMIT, scope_rows=arm == "revised")
        with tempfile.TemporaryDirectory() as folder:
            with Client(folder) as client:
                graph = client.stage_query(
                    goal,
                    [
                        (label, json.dumps(rows, ensure_ascii=False).encode())
                        for label, rows in case["files"]
                    ],
                    project="ten",
                    block_size=48,
                    fanout=2,
                )
                rid = graph.id
                if worker:
                    space = graph.workspace()
                    original = space.request
                    requests = row["tools"] = []

                    def observe(node, command, *, size):
                        entry = dict(node=node, call=len(prompts) - 1, command=command, size=size)
                        requests.append(entry)
                        try:
                            result = original(node, command, size=size)
                        except Exception as exc:
                            entry["failure"] = type(exc).__name__
                            raise
                        entry["result"] = result
                        return result

                    space.request = observe
                result = graph.evaluate(worker=worker)
                answer = list(result.answer)
                require(graph.check(result) and answer == truth, case["id"])
                row["explanation"] = graph.explain()
                if worker:
                    row.update(
                        attempts=worker.attempts,
                        handoffs=worker.handoffs,
                        counters=dict(worker.stats),
                    )
                    require(worker.stats["calls"] == len(prompts) <= LIMIT)
                    for h in worker.handoffs:
                        require(list(h["result"]) == case["steps"][h["step"] - 1])
            with Client(folder) as client:
                require(client.task_graph(rid, project="ten").verified_result() == result)
                row["reopened"] = True
    require(len(prompts) == len(meter.records), "Unaccounted call")
    row.update(
        seconds=round(time.monotonic() - start, 3),
        answer=answer,
        correct=answer == truth,
        prompts=prompts,
        trace=meter.records,
    )
    return row


def fingerprint():
    import myrmia

    paths = [
        *SOURCES,
        Path(__file__),
        ROOT / "small_worker.py",
        ROOT / "prompt_quality.py",
        *(
            Path(myrmia.__file__).parent / f"task_{stem}.py"
            for stem in ("logic", "graph", "query", "prompts", "context")
        ),
    ]
    return {p.name: sha256(p.read_bytes()).hexdigest() for p in paths}


def emit(row):
    print(json.dumps(row, ensure_ascii=False, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--server", default="/Applications/Ollama.app/Contents/Resources/llama-server"
    )
    parser.add_argument(
        "--phase",
        required=True,
        choices=("baseline", "revised", "unscoped", "exact"),
        help="Use 151ad7c for the original baseline. Unscoped uses current instructions with all rows.",
    )
    parser.add_argument("models", nargs="*")
    args = parser.parse_args()
    questions = cases()
    files = fingerprint()
    if args.phase == "exact":
        emit(dict(files=files))
        for case in questions:
            emit(trial(case, "python", "exact", local.Meter(), None))
    else:
        require(args.models and set(args.models) <= set(local.MODELS))
        for model in args.models:
            with server(args.server, model) as weight:
                emit(dict(files=files, model=model, weight=weight, phase=args.phase))
                for case in questions:
                    if args.phase == "baseline":
                        emit(trial(case, model, "direct", local.Meter(), local.fits))
                    emit(trial(case, model, args.phase, local.Meter(), local.fits))
