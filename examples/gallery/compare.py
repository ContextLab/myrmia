"""Compare saved Chromium observations without assuming the last attempt wins."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


def load(folder, version):
    if not version.isidentifier():
        raise ValueError("Use a version name without a path")
    source = (folder / f"{version}.html").read_bytes()
    report = json.loads((folder / f"{version}.checks.json").read_text())
    if report["sha256"] != hashlib.sha256(source).hexdigest():
        raise ValueError(f"Stale checks for {version}")
    if not report["checks"] or not all(
        isinstance(k, str) and k and type(ok) is bool for k, ok in report["checks"]
    ):
        raise ValueError(f"Missing or invalid evidence for {version}")
    return report


def compare(before, after):
    """Preserve repeated observations. A missing prior pass requires review."""

    if (
        not before.get("task")
        or not before.get("suite")
        or any(before[key] != after.get(key) for key in ("task", "suite"))
    ):
        raise ValueError("Run the same browser suite on both versions before comparing")

    def coverage(record):
        return Counter(
            label
            for label, _ in record["checks"]
            if not label.startswith(("Page error · ", "Stopped at "))
        )

    def passes(record):
        return Counter(label for label, ok in record["checks"] if ok)

    old, new = passes(before), passes(after)
    lost, gained = list((old - new).elements()), list((new - old).elements())
    failures = [label for label, ok in after["checks"] if not ok]
    missing = list((coverage(before) - coverage(after)).elements())
    if failures or lost or missing:
        decision = "Hold for review"
    elif gained:
        decision = "More checks passed. Compare the designs"
    else:
        decision = "No measured gain. Keep the baseline"
    return dict(decision=decision, lost=lost, gained=gained, failures=failures, missing=missing)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("before")
    parser.add_argument("after")
    args = parser.parse_args()
    print(
        json.dumps(compare(load(args.folder, args.before), load(args.folder, args.after)), indent=2)
    )
