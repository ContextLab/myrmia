"""Rebuild the read-only examples from a recorded data bundle and the original novels."""

import argparse
import gzip
import json
import os
from pathlib import Path

from examples.books import novels
from myrmia import ContentTree

BUNDLE = Path(__file__).with_name("recordings.json.gz")
EXPERIMENT = Path(__file__).with_name("experiment.json.gz")
COMPACT = Path(__file__).with_name("compact.json.gz")
MIDDLE = Path(__file__).with_name("middle.json.gz")
COMBINED = Path(__file__).with_name("combined.json.gz")
CONVERSATION = Path(__file__).with_name("conversation.json.gz")
MANUAL = Path(__file__).with_name("manual-review.json.gz")
CHECKS = Path(__file__).with_name("checks.json.gz")
RELATIONSHIPS = Path(__file__).with_name("relationships.json.gz")
MANAGEMENT = Path(__file__).with_name("management.json.gz")


def restore(folder: Path, bundle=BUNDLE):
    # Never merge a recording into another run or touch an existing feedback file.
    with gzip.open(bundle, "rt", encoding="utf-8") as f:
        recording = json.load(f)
    library = novels(True)
    folder.mkdir(parents=True, exist_ok=False)
    for name, history in recording["histories"].items():
        if not name.replace("-", "").isalnum():
            raise ValueError("Invalid history name")
        with ContentTree(
            folder / (name + ".db"), page_bytes=history["width"], fanout=history["fanout"]
        ) as tree:
            for item in history["sources"]:
                text = item["text"] if "text" in item else library[item["name"]]
                root = tree.append(item["kind"], item["name"], text)
                if root != item["root"]:
                    raise ValueError("This input does not match the recorded snapshot.")
    for name, events in recording["events"].items():
        if not name.replace("-", "").isalnum():
            raise ValueError("Invalid recording name")
        with (folder / (name + ".jsonl")).open("x", encoding="utf-8") as f:
            for event in events:
                print(json.dumps(event, ensure_ascii=False), file=f)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    mode = parser.add_mutually_exclusive_group()
    for flag, bundle, description in (
        ("experiment", EXPERIMENT, "the paired comparison and general work examples"),
        ("management", MANAGEMENT, "the content manager trials"),
        ("relationships", RELATIONSHIPS, "the relationship tests"),
        ("checks", CHECKS, "the independent question checks"),
        ("manual", MANUAL, "the file and prompt comparison"),
        ("history", CONVERSATION, "a growing conversation"),
        ("small", COMPACT, "a pasted guide at 4K and 16K"),
        ("middle", MIDDLE, "a mid-message change of plan"),
        ("combined", COMBINED, "two files, a streamed user message and a follow-up"),
    ):
        mode.add_argument(
            "--" + flag,
            action="store_const",
            const=bundle,
            dest="bundle",
            help="Replay " + description,
        )
    args = parser.parse_args()
    restore(args.folder, args.bundle or BUNDLE)
