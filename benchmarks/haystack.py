"""Compare one long prompt with exact-phrase source lookup on the same Oz questions."""

from benchmarks import study_gate
import argparse
import hashlib
import json
import re
import tempfile
import time
from pathlib import Path

from examples.books import novels
from myrmia import Client
from . import needles, server

# Spread unique quoted clues through an equal-sized bundle of genuine Oz passages.
# Keep passages short enough for both arms to fit the full input without truncation.
WIDTH = 2600
SLOTS = 20


def bundle(files, question, index):
    study_gate.legacy_entry("haystack.bundle")
    corpus = "\n".join(files.values())
    terms = re.findall('"([^"]+)"', question)
    blocks = [corpus[i : i + WIDTH] for i in range(0, len(corpus) - WIDTH, WIDTH)]
    blocks = [b for b in blocks if all(t.lower() not in b.lower() for t in terms)]
    blocks.sort(key=lambda b: hashlib.sha256(f"oz-long/{index}/{b}".encode()).digest())
    selected = blocks[:SLOTS]
    slots = []
    for j, term in enumerate(terms):
        pos = corpus.lower().index(term.lower())
        start = max(0, min(pos - WIDTH // 2, len(corpus) - WIDTH))
        slot = (index * 7 + j * 11) % SLOTS
        selected[slot] = corpus[start : start + WIDTH]
        slots.append(slot)
    source = "\n\n".join(selected)
    if any(source.lower().count(t.lower()) != 1 for t in terms):
        raise ValueError("Expected one copy of each clue")
    return source, slots


def prompt(question, source):
    instruction = (
        "Give exactly two answers in question order, separated by a comma."
        if question.count('"') == 4
        else "Give one answer only."
    )
    return (
        f"Find the answer in these passages from the Oz books.\nQuestion: {question}\n"
        f"{source}\nQuestion: {question}\n{instruction} Copy the requested words only. No explanation or citations."
    )


def lookup(run, question):
    study_gate.legacy_entry("haystack.lookup")
    return "\n\n".join(
        hit["text"]
        for phrase in re.findall('"([^"]+)"', question)
        for hit in run.lookup(phrase, limit=2, size=864)
    )


def collect(port, model, output, modes):
    study_gate.legacy_entry("haystack.collect")
    files = novels(True)
    start = time.monotonic()
    with (
        tempfile.TemporaryDirectory() as folder,
        Client(folder, max_workers=8) as client,
        output.open("x") as f,
    ):
        run = needles.index(client, files) if "lookup" in modes else None
        print("setup seconds", time.monotonic() - start, flush=True)
        for i, case in enumerate(needles.CASES):
            for mode in modes[:: 1 if i % 2 == 0 else -1]:
                source, slots = bundle(files, case.question, i)
                if mode == "lookup":
                    source = lookup(run, case.question)
                response = server.call(port, model, prompt(case.question, source), limit=64)
                row = dict(case=i + 1, mode=mode, slots=slots if mode == "long" else [], **response)
                print(json.dumps(row), file=f, flush=True)
                print(row, flush=True)


if __name__ == "__main__":
    study_gate.legacy_entry("haystack.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--model", default=server.MODEL)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--modes", nargs="+", choices=["long", "lookup"], default=["long", "lookup"]
    )
    args = parser.parse_args()
    collect(args.port, args.model, args.output, args.modes)
