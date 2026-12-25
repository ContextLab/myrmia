"""Unattended trial of cross-source lookup using the original record text."""

import argparse
import json
import os
from pathlib import Path

from examples.content.trials import HERE, record
from examples.content.window import MODEL, bounded, fresh, tokenizer


def cases():
    return json.loads((HERE / "cases" / "links.json").read_text())


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--focus", action="store_true", help="Only test linked records without additional excerpts"
    )
    args = parser.parse_args()
    counter = tokenizer(MODEL)
    args.folder.mkdir(parents=True, exist_ok=False)
    results = []
    if not args.focus:
        results.extend(record(args.folder, c, "single", MODEL) for c in cases())
        results.extend(bounded(args.folder, c, counter) for c in cases())
    previous = [c for c in fresh() if c["id"] == "dispatch"]
    for case in [*cases(), *previous]:
        results.append(bounded(args.folder, case, counter, follow_links=True, focus=args.focus))
    if not all(results):
        raise SystemExit("Recorded incomplete attempts")


if __name__ == "__main__":
    main()
