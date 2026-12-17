"""Test local routing on the published BANKING77 split, reserving calibration data."""

from benchmarks import study_gate
import argparse
import csv
import hashlib
from pathlib import Path

from myrmia.routing import ConfidenceGate, IntentClassifier

DIGESTS = {
    "train": "b06e26ac675513959a63135f11b94ea7786ed02da65db93a5650d8838cbc664b",
    "test": "d12d6e3bc4c3103966ae786dc435913c0c563dfa328f5a3646d0e62cfeeb474d",
}


def read(path, split):
    study_gate.legacy_entry("intents.read")
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGESTS[split]:
        raise ValueError("Expected the original BANKING77 " + split + " CSV")
    with path.open(encoding="utf-8", newline="") as file:
        return [(row["text"], row["category"]) for row in csv.DictReader(file)]


def calibrate(train):
    fit, calibration = [], []
    for text, label in train:
        digest = hashlib.sha256(text.casefold().strip().encode()).digest()
        (calibration if int.from_bytes(digest, "big") % 5 == 0 else fit).append((text, label))
    model = IntentClassifier.fit(fit)
    items = model.predict([t for t, _ in calibration])
    gate = ConfidenceGate.fit(
        (
            (s if label else None, label == key)
            for (label, s), (_, key) in zip(items, calibration, strict=True)
        ),
        max_error=0.05,
    )
    print("fit", len(fit), "calibration", len(calibration), "cutoff", gate.cutoff)
    return model, gate


def evaluate(train, test):
    model, gate = calibrate(train)
    seen = {t.strip().casefold() for t, _ in train}
    predictions = model.predict([t for t, _ in test])
    for fresh in (False, True):
        pairs = [
            (label == key, bool(label and gate.accepts(score)))
            for (label, score), (text, key) in zip(predictions, test, strict=True)
            if not fresh or text.strip().casefold() not in seen
        ]
        print(
            "novel" if fresh else "all",
            len(pairs),
            "correct",
            sum(c for c, _ in pairs),
            "accepted",
            sum(a for _, a in pairs),
            "accepted correct",
            sum(c and a for c, a in pairs),
        )


if __name__ == "__main__":
    study_gate.legacy_entry("intents.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("train", type=Path)
    parser.add_argument("test", type=Path)
    args = parser.parse_args()
    evaluate(read(args.train, "train"), read(args.test, "test"))
