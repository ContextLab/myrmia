"""Try a local specialist before invoking a language model on UCI reviews."""

from benchmarks import study_gate
import argparse
import json
from pathlib import Path
from myrmia import ConfidenceGate, IntentClassifier
from . import scale, cascade


def prepare(path):
    study_gate.legacy_entry("prefilter.prepare")
    calibration, test = cascade.samples(path)
    seen = {text.casefold() for batch in calibration + test for text, _ in batch.values()}
    examples = []
    for text, label in scale.ordered_cases(path).values():
        if text.casefold() not in seen:
            examples.append((text, label))
            seen.add(text.casefold())
    model = IntentClassifier.fit(examples)
    labels = [(text, key) for batch in calibration for text, key in batch.values()]
    outputs = model.predict([text for text, _ in labels])
    gate = ConfidenceGate.fit(
        ((s if p else None, p == k) for (p, s), (_, k) in zip(outputs, labels, strict=True)),
        max_error=0.02,
    )
    print("calibration", len(labels), "training", len(examples), "cutoff", gate.cutoff)
    requests = []
    for batch in test:
        guesses = model.predict([text for text, _ in batch.values()])
        requests.append(
            dict(
                ids=list(batch),
                predictions="".join(p or "?" for p, _ in guesses),
                indices=[i for i, (p, s) in enumerate(guesses) if not p or not gate.accepts(s)],
            )
        )
    return test, requests


def pending(batches, requests):
    """Keep each referral within its original batch for paired resampling."""
    study_gate.legacy_entry("prefilter.pending")
    for batch, request in zip(batches, requests, strict=True):
        ids = [request["ids"][i] for i in request["indices"]]
        if ids:
            yield ids, [batch[key][0] for key in ids]


def collect(path, output):
    study_gate.legacy_entry("prefilter.collect")
    batches, requests = prepare(path)
    loaded = scale.check_models()
    with output.open("x") as out, scale.session(scale.LARGE, loaded):
        for ids, texts in pending(batches, requests):
            call = scale.call(scale.LARGE, texts)
            print(json.dumps(dict(ids=ids, **call)), file=out, flush=True)
            print("sent", len(texts), flush=True)


def evaluate(path, folder, source):
    study_gate.legacy_entry("prefilter.evaluate")
    batches, requests = prepare(path)
    baseline = cascade.read_rows(folder, "large", batches)
    calls = list(map(json.loads, source.read_text().splitlines()))
    labels = []
    for (ids, _), call in zip(pending(batches, requests), calls, strict=True):
        if call["ids"] != ids:
            raise ValueError("Mismatched referral IDs")
        labels.extend(scale.labels(call["text"], len(ids)))
    scores = []
    direct = []
    local = kept_errors = 0
    start = 0
    for batch, request, record in zip(batches, requests, baseline, strict=True):
        gold = [label for _, label in batch.values()]
        ref = scale.labels(record["large"]["text"], scale.WIDTH)
        direct.append(sum(a == b for a, b in zip(gold, ref, strict=True)))
        merged = list(request["predictions"])
        local += sum(a == b for a, b in zip(gold, merged, strict=True))
        kept_errors += sum(
            a != b and j not in request["indices"]
            for j, (a, b) in enumerate(zip(gold, merged, strict=True))
        )
        for j in request["indices"]:
            merged[j] = labels[start]
            start += 1
        scores.append(sum(a == b for a, b in zip(gold, merged, strict=True)))
    print(
        "local",
        local,
        "retained errors",
        kept_errors,
        "sent",
        len(labels),
        "hybrid",
        sum(scores),
        "baseline",
        sum(direct),
        "tokens",
        scale.usage(calls),
    )
    print("paired by original batches", scale.paired(scores, direct))


if __name__ == "__main__":
    study_gate.legacy_entry("prefilter.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--folder", type=Path, default=Path("docs/assets"))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--output", type=Path)
    group.add_argument("--rescore", type=Path)
    args = parser.parse_args()
    if args.output:
        collect(args.dataset, args.output)
    evaluate(args.dataset, args.folder, args.output or args.rescore)
