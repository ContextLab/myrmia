"""Compare three and four articles on paired HotpotQA questions, or replay offline."""

from benchmarks import study_gate
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile

from myrmia import Client, OLLAMA
from myrmia.workers import OpenAICompatWorker
from myrmia.workers.openai_compat import _get_json

from . import hotpot, passage, scale

MODEL_SHA256 = "dde5aa3fc5ffc17176b5e8bdc82f587b24b2678c6c66101bf7da77af9f7ccdff"
SAMPLE_SHA256 = "9f391c7642aa6de2d34d7580319323ca438b32b96fd35b306efaefaf770da3b8"


def sample(dataset):
    # Skip the published 64 and 256 exploratory questions before filtering.
    study_gate.legacy_entry("article_count.sample")
    pool = hotpot.sample(dataset, 600)[320:]
    cases = [row for row in pool if len(row["context"]["title"]) == 10][:256]
    canonical = json.dumps(cases, sort_keys=True, separators=(",", ":")).encode()
    if hashlib.sha256(canonical).hexdigest() != SAMPLE_SHA256:
        raise ValueError("Expected the original 256 paired questions")
    return cases


def pairs(cases):
    for i, row in enumerate(cases):
        for mode in ("linked", "four") if i % 2 == 0 else ("four", "linked"):
            yield row, mode


def local_model(gguf=None, port=18194):
    """Check the model served by Ollama or by a local llama-server process."""
    study_gate.legacy_entry("article_count.local_model")
    if gguf is None:
        models = _get_json(scale.API + "tags")["models"]
        digest = next((m["digest"] for m in models if m["name"] == scale.SMALL), None)
        if digest != scale.WEIGHTS[scale.SMALL]:
            raise ValueError("Expected the original local llama3.2:3b weights")
        endpoint = OLLAMA
    else:
        base = f"http://127.0.0.1:{port}"
        props = _get_json(base + "/props")
        if (
            props.get("model_alias") != scale.SMALL
            or Path(props.get("model_path", "")).resolve() != gguf.resolve()
        ):
            raise ValueError("Expected llama-server to serve the specified model file")
        digest = hashlib.sha256()
        with gguf.open("rb") as model_file:
            for block in iter(lambda: model_file.read(1 << 20), b""):
                digest.update(block)
        if digest.hexdigest() != MODEL_SHA256:
            raise ValueError("Unexpected GGUF weights")
        endpoint = base + "/v1"
    return OpenAICompatWorker("local", model=scale.SMALL, endpoint=endpoint)


def collect(cases, output, model):
    study_gate.legacy_entry("article_count.collect")
    with output.open("x") as file, tempfile.TemporaryDirectory() as tmp, Client(tmp) as client:
        for i, (case, mode) in enumerate(pairs(cases), 1):
            result = passage.predict(client, model, case["question"], case["context"], mode)
            if result["error"] and not result["error"].startswith("Generation reached"):
                raise RuntimeError(result["error"])
            record = dict(
                id=case["id"], model=scale.SMALL, digest=scale.WEIGHTS[scale.SMALL], **result
            )
            print(json.dumps(record), file=file, flush=True)
            print(i, mode, result["seconds"], result["error"], flush=True)


def coverage_changes(groups):
    """Separate extra evidence from changes on questions already fully covered."""
    changes = Counter()
    for short, long in zip(groups["linked"], groups["four"], strict=True):
        if short["id"] != long["id"]:
            raise ValueError("Unpaired questions")
        if short["audit"]["retained"] == short["audit"]["expected"]:
            group = "already complete"
        elif long["audit"]["retained"] == long["audit"]["expected"]:
            group = "newly complete"
        else:
            group = "still incomplete"
        changes[group, long["scores"]["em"] - short["scores"]["em"]] += 1
    return changes


def paired_usage(groups):
    """Compare token totals on identical questions with usage on both sides."""
    paired = [
        (a["calls"][0]["usage"], b["calls"][0]["usage"])
        for a, b in zip(groups["linked"], groups["four"], strict=True)
        if a["calls"][0]["usage"] and b["calls"][0]["usage"]
    ]
    return dict(
        questions=len(paired),
        three=sum(a["total_tokens"] for a, b in paired),
        four=sum(b["total_tokens"] for a, b in paired),
    )


def replay(cases, path):
    study_gate.legacy_entry("article_count.replay")
    groups = {"linked": [], "four": []}
    with path.open() as data:
        for (case, mode), line in zip(pairs(cases), data, strict=True):
            groups[mode].append(passage.score(case, json.loads(line), mode))
    for mode, group in groups.items():
        print(mode, passage.totals(group))
    print("four vs three", passage.compare(groups["four"], groups["linked"]))
    print("by coverage (exact answer change)", coverage_changes(groups))
    print("same questions with token counts", paired_usage(groups))
    return groups


if __name__ == "__main__":
    study_gate.legacy_entry("article_count.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--collect", type=Path, help="Run inference into a new file")
    parser.add_argument(
        "--gguf", type=Path, help="Check and use this local llama-server model instead of Ollama"
    )
    parser.add_argument("--port", type=int, help="llama-server port (default 18194)")
    args = parser.parse_args()
    if args.port is not None and not args.gguf:
        parser.error("--port is for --gguf")
    if args.gguf and not args.collect:
        parser.error("--gguf is for --collect")
    cases = sample(args.dataset)
    if args.collect:
        collect(cases, args.collect, local_model(args.gguf, args.port or 18194))
    replay(cases, args.collect or Path("docs/assets/article-count.jsonl"))
