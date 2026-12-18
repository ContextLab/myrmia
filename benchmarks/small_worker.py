"""Public development comparisons. No data files or remote inference."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import time
from urllib.request import Request, urlopen

from myrmia import Client
from myrmia.task_decision import open_decision
from myrmia.task_lookup import Lookup
from myrmia.task_graph import require
from myrmia.native import WEIGHTS as LLAMA
from myrmia.native import checksum
from .task_cases import dispatch_cases, dispatch_oracle, permute


MODELS = {
    "llama3b": "sha256-" + LLAMA,
    "openjev9b": "sha256-6209cf51aec005b00cb80fdfef1b961adde57d5a8f181a377bd3882a4668b91d",
    "qwen35b": "Qwen4-35B-A3B-Q4_K_M.gguf",
}


def post(path, **data):
    req = Request(
        "http://127.0.0.1:18543/" + path,
        json.dumps(data).encode(),
        {"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=120) as response:
        return json.load(response)


def fits(text):
    # Reserve a further 128 tokens for the chat wrapper, output and margin.
    return len(post("tokenize", content=text)["tokens"]) <= 896


class Meter:
    def __init__(self):
        self.records = []
        self.constrained = False

    def __call__(self, text):
        require(fits(text), "Prompt too large")
        schema = {"type": "array", "items": {"type": "string"}}
        if self.constrained == "path":
            schema = {
                "type": "object",
                "properties": {"start": {"type": "string"}, "moves": schema},
                "required": ["start", "moves"],
                "additionalProperties": False,
            }
        if self.constrained in ("workspace", "joins"):
            number = {"type": "integer", "minimum": 0}
            pair = {"type": "array", "items": number, "minItems": 2, "maxItems": 2}
            ops = dict(
                files=number,
                parts=pair,
                read=pair,
                node=pair,
                notes=number,
                note={"type": "string"},
            )
            if self.constrained == "joins":
                ops.update(
                    jobs=number, job={"type": "array", "items": [{"type": "string"}, number]}
                )
                schema = {
                    "type": "array",
                    "items": {
                        "oneOf": [{"type": t} for t in ("boolean", "string", "null")] + [schema]
                    },
                    "minItems": 1,
                    "maxItems": 1,
                }
            schema = {
                "oneOf": [schema]
                + [
                    {
                        "type": "object",
                        "properties": {name: spec},
                        "required": [name],
                        "additionalProperties": False,
                    }
                    for name, spec in ops.items()
                ]
            }
        data = post(
            "v1/chat/completions",
            messages=[dict(role="user", content=text)],
            temperature=0,
            seed=42,
            max_tokens=48,
            **({"json_schema": schema} if self.constrained else {}),
        )
        require(Path(data["model"]).name == model_file.name, "Unexpected local model")
        choice = data["choices"][0]
        usage = data["usage"]
        require(usage["prompt_tokens"] + 48 <= 1024, "Context overrun")
        output = choice["message"]["content"]
        self.records.append(
            dict(
                prompt=sha256(text.encode()).hexdigest(),
                response=output,
                finish=choice["finish_reason"],
                inputs=usage["prompt_tokens"],
                outputs=usage["completion_tokens"],
            )
        )
        return output if choice["finish_reason"] == "stop" else ""


@contextmanager
def measure(label, arm):
    meter = Meter()
    row = dict(case=label, arm=arm)
    lookup = Lookup(meter, fits=fits, max_rows=3, max_calls=32, replan=arm == "replan")
    start = time.perf_counter()
    yield meter, lookup, row
    row["seconds"] = round(time.perf_counter() - start, 3)
    if arm in ("split", "replan"):
        require(lookup.stats["calls"] == len(meter.records), "Missing model call")
        row["route"] = dict(lookup.stats)
    row["calls"] = len(meter.records)
    row["inputs"] = sum(c["inputs"] for c in meter.records)
    row["outputs"] = sum(c["outputs"] for c in meter.records)
    row["trace"] = meter.records
    print(json.dumps(row), flush=True)


def decisions(client):
    for domain in (0, 1):
        for index, case in enumerate(dispatch_cases(domain)):
            expected, why = dispatch_oracle(case)
            for order in ("original", "shuffled"):
                parts = case.parts
                if order == "shuffled":
                    parts = tuple(permute(parts, "E3", 8 * domain + index))
                label = f"policy-{domain}-{index}-{order}"
                arms = ["exact"]
                if order == "original" and index in (0, 1, 2, 3, 4, 5):
                    arms += ["single", "split"]
                for arm in arms:
                    with measure(label, arm) as (meter, lookup, row):
                        if arm == "single":
                            text = "\n".join(parts)
                            require(not fits(text), "Unexpected short input")
                            row["status"] = "does not fit"
                            continue
                        run = client.stage_decision(parts, project="development")
                        result = run.solve(lookup=lookup if arm in ("split", "replan") else None)
                        require(result == open_decision(run.graph).result(), "Reopen mismatch")
                        require(
                            result.destinations == ((expected[0],) if expected[0] else ())
                            and result.eligible is expected[1]
                            and result.status == why.split()[0],
                            "Reference disagreement",
                        )
                        if why.startswith("failed"):
                            require(
                                len(result.failed) == 1
                                and case.parts[int(why[-1]) - 1].startswith(
                                    f"Test {result.failed[0]} "
                                ),
                                "Wrong cause",
                            )
                        row.update(
                            status=result.status,
                            answer=[result.destinations, result.eligible],
                            failed=result.failed,
                            correct=True,
                        )


def paths(client, arms):
    facts = [
        [1, "Ada", "mentor", "Ben"],
        [1, "Ada", "mentor", "Cal"],
        [2, "Ben", "editor", "Dee"],
        [2, "Cal", "editor", "Eve"],
        [1, "Cal", "editor", "Finn"],
        [2, "Ada", "mentor", "Gus"],
    ]
    for edition, expected in ((1, ["Finn"]), (2, ["Dee", "Eve"])):
        query = f"From Ada follow mentor in edition 1 then editor in edition {edition} and return every endpoint."
        docs = [("facts", json.dumps(facts).encode())]
        for arm in arms:
            with measure(f"path-{edition}", arm) as (meter, lookup, row):
                if arm in ("single", "json", "guided"):
                    meter.constrained = arm != "single"
                    prompt = (
                        query
                        + " Rows are [edition,source,relation,target]. Reply with a JSON array of sorted names only.\n"
                        + json.dumps(facts)
                    )
                    if arm == "guided":
                        prompt = (
                            "Find editors in the directory below. First collect Ada's mentors "
                            "from edition 1 only. For each of those people, look up their editor "
                            f"in edition {edition} only. Skip anyone without that entry. Return "
                            "only the resulting editors as a sorted JSON array of names.\n"
                            + "\n".join(f"Edition {s}. {x}'s {r} is {y}." for s, x, r, y in facts)
                        )
                    output = meter(prompt)
                    try:
                        values = json.loads(output)
                    except ValueError:
                        values = None
                else:
                    graph = client.stage_query(query, docs, project="development", block_size=16)
                    answer = graph.evaluate(
                        lookup=lookup if arm in ("split", "replan") else None, install=False
                    )
                    require(graph.verified_result() == answer, "Unverified result")
                    values = list(answer.answer)
                    require(values == expected, "Incorrect answer")
                    row["lean"] = True
                row.update(correct=values == expected, answer=values)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=MODELS)
    parser.add_argument(
        "--paths",
        nargs="+",
        choices=("single", "json", "guided", "exact", "split", "replan"),
        help="run just these path comparisons",
    )
    args = parser.parse_args()
    folder = Path.home() / (
        ".lmstudio/models/lmstudio-community/Qwen4-35B-A3B-GGUF"
        if args.model == "qwen35b"
        else ".ollama/models/blobs"
    )
    model_file = folder / MODELS[args.model]
    fingerprint = checksum(model_file)
    if args.model != "qwen35b":
        require(model_file.name == "sha256-" + fingerprint, "Unexpected weights")
    names = [
        "benchmarks/small_worker.py",
        "benchmarks/task_cases.py",
        "myrmia/task_decision.py",
        "myrmia/task_lookup.py",
        "myrmia/task_logic.py",
        "myrmia/task_rules.py",
    ]
    print(
        json.dumps(
            dict(
                files={n: sha256(Path(n).read_bytes()).hexdigest() for n in names},
                weights=fingerprint,
                model=args.model,
                context=1024,
                threads=4,
                seed=42,
            )
        ),
        flush=True,
    )
    with tempfile.TemporaryDirectory() as directory, Client(directory) as client:
        paths(client, args.paths or ("single", "json", "exact", "split"))
        if not args.paths:
            decisions(client)
