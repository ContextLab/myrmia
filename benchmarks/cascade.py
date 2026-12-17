"""Fit on the earlier UCI samples, then compare referral rules on disjoint batches."""

from benchmarks import study_gate
import json
from pathlib import Path
from . import scale

N = 24


def samples(path):
    study_gate.legacy_entry("cascade.samples")
    train = scale.batches(path) + scale.batches(path, True)
    seen = {text.casefold() for batch in train for text, _ in batch.values()}
    fresh = []
    for key, (text, label) in scale.ordered_cases(path).items():
        if text.casefold() not in seen:
            fresh.append((key, (text, label)))
            seen.add(text.casefold())
    return train, [dict(fresh[i : i + scale.WIDTH]) for i in range(0, N * scale.WIDTH, scale.WIDTH)]


def collect(path, target):
    study_gate.legacy_entry("cascade.collect")
    train, test = samples(path)
    with target.open("x") as out:
        for i, batch in enumerate(train + test):
            texts = [t for t, _ in batch.values()]
            response = scale.call(scale.SMALL, texts, confidence=True)
            split = []
            if i >= len(train):
                split = [
                    scale.call(scale.SMALL, texts[k : k + scale.CHUNK])
                    for k in range(0, len(texts), scale.CHUNK)
                ]
            print(
                json.dumps(dict(ids=list(batch), small=response, split=split)), file=out, flush=True
            )
            print(i, sum(s is not None for s in response["scores"]), flush=True)


def fit(train, rows):
    from myrmia.routing import ConfidenceGate

    return ConfidenceGate.fit(
        (
            (score, pred == key)
            for batch, row in zip(train, rows, strict=True)
            for score, pred, (_, key) in zip(
                row["small"]["scores"],
                scale.labels(row["small"]["text"], scale.WIDTH),
                batch.values(),
                strict=True,
            )
        ),
        max_error=0.02,
    )


def routes(gate, row):
    pred = scale.labels(row["small"]["text"], scale.WIDTH)
    split = scale.predictions(dict(arm="split", calls=row["split"]))
    return {
        "confidence": gate.referrals(row["small"]["scores"]),
        "disagreement": scale.disagreements(pred, split),
    }


def compare(path, source, target):
    study_gate.legacy_entry("cascade.compare")
    train, test = samples(path)
    rows = list(map(json.loads, source.read_text().splitlines()))
    if [r["ids"] for r in rows] != [list(b) for b in train + test]:
        raise ValueError("Unexpected review IDs")
    gate = fit(train, rows[: len(train)])
    print(gate, flush=True)
    with target.open("x") as out:
        for i, (batch, row) in enumerate(zip(test, rows[len(train) :], strict=True)):
            texts = [t for t, _ in batch.values()]
            choices = routes(gate, row)
            result = dict(ids=list(batch))
            for arm in (
                ["confidence", "disagreement"] if i % 2 == 0 else ["disagreement", "confidence"]
            ):
                indices = choices[arm]
                result[arm] = dict(
                    indices=indices,
                    call=scale.call(scale.LARGE, [texts[j] for j in indices]) if indices else None,
                )
            result["large"] = scale.call(scale.LARGE, texts)
            print(json.dumps(result), file=out, flush=True)
            print(i, [len(v) for v in choices.values()], flush=True)


def matched(row):
    """Use the old rule only for its per-batch count, then rank by score."""
    scores = row["small"]["scores"]
    n = len(
        scale.disagreements(
            scale.labels(row["small"]["text"], scale.WIDTH),
            scale.predictions(dict(arm="split", calls=row["split"])),
        )
    )
    return sorted(
        sorted(range(len(scores)), key=lambda i: -1 if scores[i] is None else scores[i])[:n]
    )


def match_budget(path, source, target):
    study_gate.legacy_entry("cascade.match_budget")
    train, test = samples(path)
    rows = list(map(json.loads, source.read_text().splitlines()))
    if [r["ids"] for r in rows] != [list(b) for b in train + test]:
        raise ValueError("Unexpected review IDs")
    with target.open("x") as out:
        for i, (batch, row) in enumerate(zip(test, rows[len(train) :], strict=True)):
            texts = [t for t, _ in batch.values()]
            indices = matched(row)
            result = dict(
                ids=list(batch),
                indices=indices,
                call=scale.call(scale.LARGE, [texts[j] for j in indices]) if indices else None,
            )
            print(json.dumps(result), file=out, flush=True)
            print(i, len(indices), flush=True)


def read_rows(folder, name, batches):
    study_gate.legacy_entry("cascade.read_rows")
    rows = list(map(json.loads, (folder / f"router-{name}.jsonl").read_text().splitlines()))
    if [r["ids"] for r in rows] != [list(batch) for batch in batches]:
        raise ValueError("Unexpected review IDs or incomplete comparison")
    return rows


def replay(path, folder):
    study_gate.legacy_entry("cascade.replay")
    train, test = samples(path)
    rows = read_rows(folder, "small", train + test)
    large = read_rows(folder, "large", test)
    limited = read_rows(folder, "matched", test)
    for i, row in enumerate(rows):
        if len(row["split"]) != (0 if i < len(train) else scale.WIDTH // scale.CHUNK):
            raise ValueError("Wrong number of split calls")
        labels = scale.labels(row["small"]["text"], scale.WIDTH)
        for score, label in zip(row["small"]["scores"], labels, strict=True):
            if score is not None and (not 0 <= score <= 1 or label == "?"):
                raise ValueError("Invalid confidence or unavailable prediction")
    gate = fit(train, rows[: len(train)])
    print(
        "cutoff",
        gate.cutoff,
        "calibration calls",
        scale.usage([r["small"] for r in rows[: len(train)]]),
    )
    arms = ("small", "large", "disagreement", "confidence", "matched")
    counts = {arm: [] for arm in arms}
    referrals = {arm: [] for arm in arms}
    calls = {arm: [] for arm in arms}
    missed = {arm: 0 for arm in arms}
    for batch, row, full, fixed in zip(test, rows[len(train) :], large, limited, strict=True):
        key = "".join(label for _, label in batch.values())
        base = scale.labels(row["small"]["text"], scale.WIDTH)
        counts["small"].append(sum(x == y for x, y in zip(base, key, strict=True)))
        counts["large"].append(
            sum(
                x == y
                for x, y in zip(scale.labels(full["large"]["text"], scale.WIDTH), key, strict=True)
            )
        )
        calls["small"].append(row["small"])
        calls["large"].append(full["large"])
        for arm, indices in {**routes(gate, row), "matched": matched(row)}.items():
            entry = fixed if arm == "matched" else full[arm]
            if entry["indices"] != indices or bool(indices) != bool(entry["call"]):
                raise ValueError("Incorrect referrals or missing independent call")
            merged = list(base)
            if indices:
                calls[arm].append(entry["call"])
                for j, label in zip(
                    indices, scale.labels(entry["call"]["text"], len(indices)), strict=True
                ):
                    merged[j] = label
            referrals[arm].extend(indices)
            missed[arm] += sum(
                x != y and j not in indices for j, (x, y) in enumerate(zip(base, key, strict=True))
            )
            counts[arm].append(sum(x == y for x, y in zip(merged, key, strict=True)))
    for arm in arms:
        extra = [] if arm in ("small", "large") else calls["small"].copy()
        if arm in ("disagreement", "matched"):
            extra.extend(c for row in rows for c in row["split"])
        print(
            arm,
            sum(counts[arm]),
            "first 23",
            sum(counts[arm][:-1]),
            "referred",
            len(referrals[arm]),
            "retained errors",
            missed[arm],
            "usage",
            scale.usage(calls[arm] + extra),
            "primary",
            scale.usage(calls[arm]),
        )
    for arm, baseline in (
        ("confidence", "large"),
        ("confidence", "disagreement"),
        ("matched", "disagreement"),
        ("confidence", "small"),
    ):
        print(arm, "minus", baseline, scale.paired(counts[arm], counts[baseline]))
    return counts


def main():
    study_gate.legacy_entry("cascade.main")
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    option = parser.add_mutually_exclusive_group(required=True)
    option.add_argument("--rescore", type=Path, help="Folder with three router JSONL files")
    option.add_argument("--output", type=Path, help="New folder for local inference")
    args = parser.parse_args()
    if args.output:
        loaded = scale.check_models()
        args.output.mkdir()
        small = args.output / "router-small.jsonl"
        with scale.session(scale.SMALL, loaded):
            collect(args.dataset, small)
        with scale.session(scale.LARGE, loaded):
            compare(args.dataset, small, args.output / "router-large.jsonl")
            match_budget(args.dataset, small, args.output / "router-matched.jsonl")
    replay(args.dataset, args.output or args.rescore)


if __name__ == "__main__":
    study_gate.legacy_entry("cascade.main")
    main()
