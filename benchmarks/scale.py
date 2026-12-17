"""Matched local model comparison on UCI Sentiment Labelled Sentences."""

from benchmarks import study_gate
import argparse
import hashlib
import json
import random
import re
import tempfile
import time
import urllib.request
import zipfile
from contextlib import contextmanager
from pathlib import Path

from myrmia import Client

SHA = "afc26626d710899948693e1a61405dce197f57ffa719fa1130d346b4cc095343"
SMALL, LARGE = "llama3.2:3b", "qwen3.8:27b"
WEIGHTS = {
    SMALL: "a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72",
    LARGE: "22130167c4c20e20c7b71454612966ca8e8171e9b3cc8ab6ce8aa6cbfec79643",
}
API = "http://127.0.0.1:11434/api/"
ARMS = {"large": LARGE, "small": SMALL, "split": SMALL}
BATCHES = 12
WIDTH = 24
CHUNK = 8


def ordered_cases(path):
    study_gate.legacy_entry("scale.ordered_cases")
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA:
        raise ValueError("Expected the UCI Sentiment Labelled Sentences archive")
    cases = {}
    with zipfile.ZipFile(path) as z:
        for domain in ("amazon_cells", "imdb", "yelp"):
            raw = z.read(f"sentiment labelled sentences/{domain}_labelled.txt").decode()
            for n, line in enumerate(raw.rstrip().split("\n"), 1):
                text, label = line.rsplit("\t", 1)
                cases[f"{domain}/{n}"] = (text.strip(), "P" if int(label) else "N")
    ids = sorted(cases, key=lambda key: hashlib.sha256(("scale-v1/" + key).encode()).digest())
    return {key: cases[key] for key in ids}


def batches(path, held_out=False):
    study_gate.legacy_entry("scale.batches")
    cases = ordered_cases(path)
    ids = list(cases)
    if held_out:
        boundary = WIDTH * BATCHES
        seen = {cases[key][0] for key in ids[:boundary]}
        fresh = []
        for key in ids[boundary:]:
            text = cases[key][0]
            if text not in seen:
                fresh.append(key)
                seen.add(text)
        ids = fresh
    return [
        {key: cases[key] for key in ids[i : i + WIDTH]} for i in range(0, WIDTH * BATCHES, WIDTH)
    ]


def prompt(texts):
    return (
        "Classify each review independently. P means positive sentiment. N means negative sentiment. "
        "Use your best judgment even when ambiguous. Return one line per review in input order "
        "with the review number, one space and its label. Example format: 1 P\n"
        "No explanations.\n" + "\n".join(f"{i} {s}" for i, s in enumerate(texts, 1))
    )


def call(model, texts, *, confidence=False):
    study_gate.legacy_entry("scale.call")
    payload = dict(
        model=model,
        messages=[dict(role="user", content=prompt(texts))],
        stream=False,
        think=False,
        options=dict(temperature=0, seed=42, num_ctx=4096, num_predict=192),
    )
    if confidence:
        payload["logprobs"] = True
    request = urllib.request.Request(
        API + "chat",
        json.dumps(payload).encode(),
        {"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        result = json.load(response)
    record = dict(
        text=result["message"]["content"],
        tokens_in=result["prompt_eval_count"],
        tokens_out=result["eval_count"],
        finish=result["done_reason"],
        load_ms=round(result["load_duration"] / 1e6),
    )

    if confidence:
        record["scores"] = label_scores(record["text"], result["logprobs"], len(texts))
    return record


def label_scores(text, tokens, count):
    """Map each valid numbered label to its own token probability. Abstain on ambiguity."""
    import math

    prediction = labels(text, count)
    scores = [None] * count
    if "".join(t["token"] for t in tokens) != text:
        return scores
    offset = 0
    by_end = {}
    for item in tokens:
        offset += len(item["token"])
        if item["token"].strip().upper() in ("P", "N"):
            by_end[offset] = math.exp(item["logprob"])
    offset = 0
    for line in text.splitlines(keepends=True):
        match = re.fullmatch(r"\s*([0-9]{1,4})\s+([PN])\s*", line, re.I)
        if match and 1 <= (i := int(match[1])) <= count and prediction[i - 1] != "?":
            scores[i - 1] = by_end.get(offset + match.end(2))
        offset += len(line)
    return scores


def trial(client, arm, texts):
    study_gate.legacy_entry("scale.trial")
    start = time.monotonic()
    calls = {}
    model = ARMS[arm]
    if arm != "split":
        calls[0] = call(model, texts)
    else:

        def reader(request):
            index = int(request.meta["task_id"].split(":")[-1][1:])
            reply = call(model, texts[index : index + CHUNK])
            calls[index] = reply
            return json.dumps([index, reply["text"]])

        def merge(request):
            return json.dumps(
                sorted(
                    json.loads(p.read_text()) for p in Path(request.workspace).glob("child-*.txt")
                )
            )

        worker = client.scripted("reader", reader)
        owner = client.scripted("merge", merge)
        tasks = [
            dict(id=f"b{i}", goal="Classify the reviews", worker=worker)
            for i in range(0, len(texts), CHUNK)
        ]
        root = dict(
            id="report", goal="Collect labels", worker=owner, children=[t["id"] for t in tasks]
        )
        run = client.submit_plan(
            "Classify reviews", dict(root=root, tasks=tasks), max_calls=len(tasks) + 1
        ).wait(400)
        if run.status != "completed":
            raise RuntimeError(run.snapshot()["run"]["error"])
        if json.loads(run.artifacts()[0].read_text()) != [
            [i, calls[i]["text"]] for i in sorted(calls)
        ]:
            raise ValueError("Incorrect merge")
    return dict(
        arm=arm,
        model=model,
        calls=[calls[i] for i in sorted(calls)],
        seconds=round(time.monotonic() - start, 3),
    )


def route_reviews(texts, results):
    """Run a fresh 27B call only when the two smaller calls disagree or abstain."""
    indices = disagreements(**results)
    if not indices:
        return dict(indices=[], call=None, seconds=0)
    disputed = [texts[j] for j in indices]
    start = time.monotonic()
    response = call(LARGE, disputed)
    return dict(indices=indices, call=response, seconds=round(time.monotonic() - start, 3))


def check_models():
    study_gate.legacy_entry("scale.check_models")
    with urllib.request.urlopen(API + "tags", timeout=10) as response:
        available = {m["name"]: m["digest"] for m in json.load(response)["models"]}
    for tag, digest in WEIGHTS.items():
        if available.get(tag) != digest:
            raise ValueError(f"Benchmark requires the local {tag} model with digest {digest}")
    with urllib.request.urlopen(API + "ps", timeout=10) as response:
        loaded = {m["digest"] for m in json.load(response)["models"]}
    return loaded


@contextmanager
def session(model, loaded):
    """Release only models absent from the initial Ollama process list."""
    study_gate.legacy_entry("scale.session")
    try:
        yield
    finally:
        if WEIGHTS[model] not in loaded:
            req = urllib.request.Request(
                API + "generate",
                json.dumps(dict(model=model, keep_alive=0)).encode(),
                {"Content-Type": "application/json"},
            )
            urllib.request.urlopen(req, timeout=60).close()


def run(path, target, held_out=False):
    study_gate.legacy_entry("scale.run")
    cases = batches(path, held_out)
    pending = {}
    loaded = check_models()
    with target.open("x") as out, tempfile.TemporaryDirectory() as tmp, Client(tmp) as client:
        for model in (SMALL, LARGE) if held_out else (LARGE, SMALL):
            with session(model, loaded):
                for i, batch in enumerate(cases):
                    texts = [t for t, _ in batch.values()]
                    arms = (
                        ["large"]
                        if model == LARGE
                        else (["small", "split"] if i % 2 == 0 else ["split", "small"])
                    )
                    for arm in arms:
                        record = trial(client, arm, texts)
                        if held_out and model == SMALL:
                            pending.setdefault(i, {})[arm] = predictions(record)
                        if held_out and model == LARGE:
                            record["escalation"] = route_reviews(texts, pending[i])
                        print(
                            json.dumps(dict(batch=i, ids=list(batch), **record)),
                            file=out,
                            flush=True,
                        )
                        print(i, arm, record["seconds"], flush=True)


def predictions(record):
    size = CHUNK if record["arm"] == "split" else WIDTH
    return "".join(labels(c["text"], size) for c in record["calls"])


def disagreements(small, split):
    return [j for j, (a, b) in enumerate(zip(small, split)) if a != b or a == "?"]


def labels(text, n):
    """Score by review number. Missing, invalid and duplicate predictions earn no credit."""
    seen = {}
    for line in text.splitlines():
        match = re.fullmatch(r"\s*([0-9]{1,4})\s+([PN])\s*", line, re.I)
        if match:
            index = int(match[1])
            seen[index] = match[2].upper() if index not in seen else "?"
    return "".join(seen.get(i, "?") for i in range(1, n + 1))


def paired(candidate, direct):
    """Resample whole batches with all within-batch dependencies preserved."""
    if not candidate or len(candidate) != len(direct):
        raise ValueError("Expected matched scores")
    diffs = [a - b for a, b in zip(candidate, direct)]
    rng = random.Random(42)
    samples = sorted(sum(rng.choices(diffs, k=len(diffs))) for _ in range(10000))
    return tuple(
        round(100 * v / (len(diffs) * WIDTH), 2) for v in (sum(diffs), samples[249], samples[9749])
    )


def replay(cases, records, held_out=False):
    grouped = {key: {} for key in ARMS}
    for r in records:
        arm = r["arm"]
        i = r["batch"]
        size = CHUNK if arm == "split" else WIDTH
        if (
            arm not in ARMS
            or r["model"] != ARMS[arm]
            or not 0 <= i < len(cases)
            or i in grouped[arm]
            or r["ids"] != list(cases[i])
            or len(r["calls"]) != WIDTH // size
        ):
            raise ValueError(
                "Incorrect model, duplicate batch, mismatched review IDs or call count"
            )
        if ("escalation" in r) != (held_out and arm == "large"):
            raise ValueError("Check --held-out and the escalation records")
        grouped[arm][i] = predictions(r)
    if any(len(rows) != len(cases) for rows in grouped.values()):
        raise ValueError("Incomplete matched run")
    if held_out:
        grouped["hybrid"] = {}
        for r in records:
            if r["arm"] != "large":
                continue
            item = r["escalation"]
            i = r["batch"]
            baseline = grouped["small"][i]
            route = disagreements(baseline, grouped["split"][i])
            if item["indices"] != route or bool(item["call"]) != bool(route):
                raise ValueError("Escalation must cover exactly the disagreements")
            merged = list(baseline)
            if route:
                for j, label in zip(route, labels(item["call"]["text"], len(route))):
                    merged[j] = label
            grouped["hybrid"][i] = "".join(merged)
    return {arm: [rows[i] for i in range(len(cases))] for arm, rows in grouped.items()}


def usage(calls):
    return dict(
        calls=len(calls),
        truncated=sum(c["finish"] != "stop" for c in calls),
        tokens_in=sum(c["tokens_in"] for c in calls),
        tokens_out=sum(c["tokens_out"] for c in calls),
        load_ms=sum(c["load_ms"] for c in calls),
    )


def check_omissions(cases, records):
    """Reconstruct and verify echoed reviews without redistributing their text."""
    for r in records:
        batch = list(cases[r["batch"]].values())
        for index, response in enumerate(r["calls"]):
            if "original_sha256" not in response:
                continue
            source = batch[index * CHUNK : (index + 1) * CHUNK]
            lines = response["text"].splitlines()
            restored = "\n".join(
                line.replace("[review omitted]", text)
                for line, (text, _) in zip(lines, source, strict=True)
            )
            if hashlib.sha256(restored.encode()).hexdigest() != response[
                "original_sha256"
            ] or labels(restored, CHUNK) != labels(response["text"], CHUNK):
                raise ValueError("The reconstructed review changed the model output or score")
            correct = sum(line.endswith(" " + label) for line, (_, label) in zip(lines, source))
            print("Echoed reviews ending with the correct label", correct, "/", len(source))


def scores_by_source(cases, rows):
    """Count correct predictions and all reviews, including missing predictions."""
    counts = {}
    for batch, row in zip(cases, rows, strict=True):
        for (key, (_, label)), prediction in zip(batch.items(), row, strict=True):
            source = key.partition("/")[0]
            right, total = counts.get(source, (0, 0))
            counts[source] = right + (prediction == label), total + 1
    return counts


def summarize(cases, records, held_out=False):
    output = replay(cases, records, held_out)
    check_omissions(cases, records)
    gold = ["".join(label for _, label in batch.values()) for batch in cases]
    scores = {}
    for arm, rows in output.items():
        scores[arm] = [sum(x == y for x, y in zip(pred, key)) for pred, key in zip(rows, gold)]
        names = ("small", "split") if arm == "hybrid" else (arm,)
        trials = [r for r in records if r["arm"] in names]
        calls = [c for t in trials for c in t["calls"]]
        seconds = sum(t["seconds"] for t in trials)
        if arm == "hybrid":
            extra = [r["escalation"] for r in records if "escalation" in r]
            referred = [t["call"] for t in extra if t["call"]]
            extra_time = sum(t["seconds"] for t in extra)
            print(
                "escalated",
                sum(len(t["indices"]) for t in extra),
                usage(referred),
                round(extra_time, 2),
                "s",
            )
            misses = 0
            routed_misses = 0
            for i, key in enumerate(gold):
                route = disagreements(output["small"][i], output["split"][i])
                for j, label in enumerate(key):
                    if rows[i][j] != label:
                        if j in route:
                            routed_misses += 1
                        else:
                            misses += 1
            print("shared mistakes", misses, "errors after escalation", routed_misses)
            calls.extend(referred)
            seconds += extra_time
        print(
            arm,
            dict(
                correct=sum(scores[arm]),
                total=WIDTH * len(cases),
                missing="".join(rows).count("?"),
                seconds=round(seconds, 2),
                **usage(calls),
            ),
        )
        for source, (right, total) in sorted(scores_by_source(cases, rows).items()):
            print(arm, source, f"{right}/{total}", f"{right / total:.1%}")
    for candidate in ("split", "hybrid") if held_out else ("split",):
        for control in ("small", "large"):
            win = loss = 0
            for a, b, key in zip(
                "".join(output[candidate]), "".join(output[control]), "".join(gold)
            ):
                win += a == key and b != key
                loss += a != key and b == key
            print(
                candidate,
                "minus",
                control,
                "percentage points and paired 95% interval",
                paired(scores[candidate], scores[control]),
                "wins",
                win,
                "losses",
                loss,
            )
    for i, key in enumerate(gold):
        print(i, key, *(rows[i] for rows in output.values()), *(s[i] for s in scores.values()))


def main():
    study_gate.legacy_entry("scale.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path, help="UCI archive, still zipped")
    parser.add_argument(
        "--held-out",
        action="store_true",
        help="Use the fresh sample and include selective escalation",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--output", type=Path, help="Run the three arms with installed Ollama models"
    )
    group.add_argument("--rescore", type=Path, help="Check matched results offline")
    args = parser.parse_args()
    if args.output:
        run(args.dataset, args.output, args.held_out)
    records = list(map(json.loads, (args.output or args.rescore).read_text().splitlines()))
    summarize(batches(args.dataset, args.held_out), records, args.held_out)


if __name__ == "__main__":
    main()
