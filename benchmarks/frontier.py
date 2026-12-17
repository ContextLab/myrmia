"""Compare delegation policies on independent, single-question local calls."""

from __future__ import annotations

from benchmarks import study_gate
import hashlib
import json
import math
import urllib.request
from pathlib import Path

from . import scale

SOURCES = {
    "arc": (
        "allenai/ai2_arc",
        "ARC-Challenge/test",
        "62f03257e737aed263f55c6abf87c7bb0028a44a6bdd2a26eb1279eb42c1d1e9",
    ),
    "book": (
        "allenai/openbookqa",
        "main/test",
        "cd5483e366daa230c1c87bbdc512d8b7229f14f6dd04d19fc8b1a3855aaaa8a3",
    ),
    "cs": (
        "tau/commonsense_qa",
        "data/validation",
        "bdbd9bf9cc4d2349b24901038b2ab2f58e10e4e507ad2fd425dca55cd3cb6660",
    ),
}
LETTERS = "ABCDE"
COUNT = 256
ARMS = {"small": scale.SMALL, "rotated": scale.SMALL, "large": scale.LARGE}


def cases(folder, *, count=COUNT):
    study_gate.legacy_entry("frontier.cases")
    import pyarrow.parquet as pq

    for dataset, (_, _, digest) in SOURCES.items():
        path = folder / f"{dataset}.parquet"
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected {dataset} file")
        rows = pq.read_table(path).to_pylist()
        rows.sort(
            key=lambda row: hashlib.sha256(("myrmia-route-v1/" + row["id"]).encode()).digest()
        )
        for row in rows[:count]:
            options = row["choices"]
            gold = options["label"].index(row["answerKey"])
            yield (
                dataset,
                row["id"],
                row.get("question") or row["question_stem"],
                options["text"],
                gold,
            )


def prompt(question, choices, rotated):
    order = list(range(len(choices)))
    if rotated:
        order = order[1:] + order[:1]
    listing = "\n".join(f"{LETTERS[i]}. {choices[j]}" for i, j in enumerate(order))
    return (
        "Choose the single best answer. Respond with only the letter of the correct choice.\n"
        f"{question}\n{listing}\nAnswer:"
    ), order


def infer(model, question, choices, rotated):
    study_gate.legacy_entry("frontier.infer")
    text, _ = prompt(question, choices, rotated)
    payload = dict(
        model=model,
        messages=[dict(role="user", content=text)],
        stream=False,
        think=False,
        logprobs=True,
        options=dict(temperature=0, seed=42, num_ctx=2048, num_predict=1),
    )
    req = urllib.request.Request(
        scale.API + "chat", json.dumps(payload).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=120) as response:
        result = json.load(response)
    answer = result["message"]["content"]
    scores = result.get("logprobs") or []
    prob = (
        math.exp(scores[0]["logprob"])
        if len(scores) == 1 and scores[0]["token"] == answer
        else None
    )
    return dict(
        text=answer,
        score=prob,
        tokens_in=result["prompt_eval_count"],
        tokens_out=result["eval_count"],
        finish=result["done_reason"],
    )


def collect(folder, arm):
    study_gate.legacy_entry("frontier.collect")
    target = folder / f"{arm}.jsonl"
    done = target.read_text().splitlines() if target.exists() else []
    loaded = scale.check_models()
    model = ARMS[arm]
    with target.open("a") as out, scale.session(model, loaded):
        for i, (dataset, key, question, choices, _) in enumerate(cases(folder)):
            info = dict(dataset=dataset, id=key, arm=arm, model=model)
            if i < len(done):
                previous = json.loads(done[i])
                if any(previous[k] != v for k, v in info.items()):
                    raise ValueError("Unexpected record in partial run")
                continue
            record = infer(model, question, choices, arm == "rotated")
            print(json.dumps(dict(**info, **record)), file=out, flush=True)
            if i % 25 == 0:
                print(arm, i, record, flush=True)


def answer(record, size, rotated=False):
    text = record["text"].strip()
    if len(text) != 1 or text not in LETTERS[:size]:
        return None
    return (LETTERS.index(text) + int(rotated)) % size


def validate(record, arm):
    """Apply the same checks during raw collection and offline replay."""
    if (
        record["model"] != ARMS[arm]
        or record["arm"] != arm
        or not isinstance(record["text"], str)
        or record["finish"] not in ("stop", "length")
        or type(record["tokens_in"]) is not int
        or not 0 < record["tokens_in"] < 2048
        or type(record["tokens_out"]) is not int
        or record["tokens_out"] != 1
        or (
            record["score"] is not None
            and (type(record["score"]) not in (float, int) or not 0 <= record["score"] <= 1)
        )
    ):
        raise ValueError("Invalid model, answer, score or token counts")


def load_calls(folder, arm):
    study_gate.legacy_entry("frontier.load_calls")
    records = list(map(json.loads, (folder / f"{arm}.jsonl").read_text().splitlines()))
    for record in records:
        validate(record, arm)
    return records


def combine(dataset_folder, folder):
    """Check the IDs and remap every answer back to the original option order."""
    streams = [load_calls(folder, arm) for arm in ARMS]
    seen = set()
    for case, *responses in zip(cases(dataset_folder), *streams, strict=True):
        dataset, key, question, choices, gold = case
        if (
            (dataset, key) in seen
            or not 2 <= len(choices) <= len(LETTERS)
            or any((r["dataset"], r["id"]) != (dataset, key) for r in responses)
        ):
            raise ValueError("Mismatched or duplicate question")
        seen.add((dataset, key))
        item = dict(dataset=dataset, id=key, options=len(choices), gold=gold)
        for arm, r in zip(ARMS, responses, strict=True):
            item[arm] = {
                k: r[k]
                for k in ("model", "arm", "finish", "text", "score", "tokens_in", "tokens_out")
            }
        yield item


def prediction(row, arm):
    return answer(row[arm], row["options"], arm == "rotated")


def confidence(row, policy):
    """Compute routing features solely from small-worker outputs."""
    first = prediction(row, "small")
    if first is None:
        return None
    if policy == "single":
        return row["small"]["score"]
    if policy not in {"agreement", "double"}:
        raise ValueError("Invalid policy")
    if first != prediction(row, "rotated"):
        return None
    if policy == "agreement":
        return 1.0
    scores = [row[arm]["score"] for arm in ("small", "rotated")]
    return min(scores) if None not in scores else None


def calibrate(rows, held_out, policy, loss):
    from myrmia import DelegationPolicy

    return DelegationPolicy.fit(
        (
            (
                confidence(row, policy),
                prediction(row, "small") == row["gold"],
                prediction(row, "large") == row["gold"],
            )
            for row in rows
            if row["dataset"] != held_out
        ),
        max_loss=loss,
    )


def interval(wins, losses, total):
    """Conservative paired interval via simultaneous 97.5% Wilson limits.

    Use bounds for the probability of a gain and a loss separately. This
    retains uncertainty when no discordant observations were seen.
    """
    from statistics import NormalDist

    z = NormalDist().inv_cdf(0.9875)

    def wilson(count):
        p = count / total
        center = p + z * z / (2 * total)
        half = z * math.sqrt((p * (1 - p) + z * z / (4 * total)) / total)
        return [(center + sign * half) / (1 + z * z / total) for sign in (-1, 1)]

    a, b = wilson(wins), wilson(losses)
    return [round(100 * (a[0] - b[1]), 2), round(100 * (a[1] - b[0]), 2)]


def select(row, method, gate):
    """Return the exact call sequence without reading the gold label or Qwen response."""
    if method in ("small", "large"):
        return (method,)
    if method not in ("single", "agreement", "double"):
        raise ValueError("Unknown method")
    calls = ["small"]
    if method in ("double", "agreement"):
        if prediction(row, "small") is None or (
            method == "double" and not gate.accepts(row["small"]["score"])
        ):
            return ("small", "large")
        calls.append("rotated")
    if not gate.accepts(confidence(row, method)):
        calls.append("large")
    return tuple(calls)


def result(rows, method, gate=None, loss=None):
    """Replay with only the calls a specified policy would use."""
    used = {"small": [0, 0, 0], "large": [0, 0, 0]}

    def count(arm, row):
        totals = used["large" if arm == "large" else "small"]
        totals[0] += 1
        totals[1] += row[arm]["tokens_in"]
        totals[2] += row[arm]["tokens_out"]

    correct = baseline = wins = losses = direct = 0
    for row in rows:
        gold = row["gold"]
        big = prediction(row, "large") == gold
        little = prediction(row, "small") == gold
        baseline += big
        direct += little
        calls = select(row, method, gate)
        for arm in calls:
            count(arm, row)
        refer = "large" in calls
        final = big if refer else little
        correct += final
        wins += final and not big
        losses += big and not final
    n = len(rows)
    fraction = used["large"][0] / n
    return dict(
        method=method,
        loss=loss,
        cutoff=gate.cutoff if gate else None,
        n=n,
        correct=correct,
        wins=wins,
        losses=losses,
        gap=round(100 * (correct - baseline) / n, 2),
        interval=interval(wins, losses, n) if method != "large" else [0, 0],
        random_correct=round(fraction * baseline + (1 - fraction) * direct, 2),
        **used,
    )


def report(rows):
    from myrmia import ConfidenceGate

    if len(rows) != COUNT * len(SOURCES) or len({(r["dataset"], r["id"]) for r in rows}) != len(
        rows
    ):
        raise ValueError("Expected the complete paired sample without duplicate IDs")
    for row in rows:
        if not 2 <= row["options"] <= len(LETTERS) or not 0 <= row["gold"] < row["options"]:
            raise ValueError("Invalid choice set")
        for arm in ARMS:
            validate(row[arm], arm)
    output = {}
    for dataset in SOURCES:
        target = [r for r in rows if r["dataset"] == dataset]
        if len(target) != COUNT:
            raise ValueError("Incorrect sample size for " + dataset)
        results = [
            result(target, "large"),
            result(target, "small"),
            result(target, "agreement", ConfidenceGate(1)),
        ]
        for mode in ("single", "double"):
            for risk in (0, 0.01, 0.02, 0.03, 0.05, 0.075, 0.10, 0.15):
                gate = calibrate(rows, dataset, mode, risk).gate
                results.append(result(target, mode, gate, risk))
        output[dataset] = results
    return output


def download(folder):
    study_gate.legacy_entry("frontier.download")
    folder.mkdir(parents=True, exist_ok=True)
    for name, (repo, split, digest) in SOURCES.items():
        path = folder / f"{name}.parquet"
        if not path.exists():
            url = f"https://huggingface.co/datasets/{repo}/resolve/main/{split}-00000-of-00001.parquet?download=true"
            with urllib.request.urlopen(url, timeout=90) as response:
                data = response.read()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("Dataset digest changed")
            path.write_bytes(data)


def main():
    study_gate.legacy_entry("frontier.main")
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Directory for the three source Parquet files")
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--collect", action="store_true", help="Run or resume local inference")
    parser.add_argument("--records", type=Path, default=Path("docs/assets/frontier.jsonl"))
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.download:
        download(args.folder)
    if args.collect:
        if args.records.exists():
            parser.error("Select a fresh --records path")
        for arm in ARMS:
            collect(args.folder, arm)
        rows = list(combine(args.folder, args.folder))
        with args.records.open("x") as f:
            for row in rows:
                print(json.dumps(row, separators=(",", ":")), file=f)
    else:
        rows = list(map(json.loads, args.records.read_text().splitlines()))
        for case, row in zip(cases(args.folder), rows, strict=True):
            dataset, key, _, choices, gold = case
            if (row["dataset"], row["id"], row["options"], row["gold"]) != (
                dataset,
                key,
                len(choices),
                gold,
            ):
                raise ValueError("Record does not match the dataset")
    results = report(rows)
    unique = {
        (d, k) for d, k, _, options, _ in cases(args.folder) if len(set(options)) == len(options)
    }
    for d in SOURCES:
        clean = [r for r in rows if r["dataset"] == d and (d, r["id"]) in unique]
        gate = calibrate(rows, d, "single", 0.02).gate
        print(
            "Unique choices only",
            d,
            len(clean),
            result(clean, "large")["correct"],
            result(clean, "single", gate)["correct"],
        )
    if args.report:
        args.report.write_text(json.dumps(results, indent=2) + "\n")
    for name, group in results.items():
        for item in group:
            print(
                name,
                item["method"],
                item["loss"],
                item["correct"],
                item["gap"],
                item["interval"],
                item["small"],
                item["large"],
            )


if __name__ == "__main__":
    main()
