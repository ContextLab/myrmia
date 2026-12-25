"""Run both windows on a prepared file. No access to answer keys or scores."""

import json
from pathlib import Path
import sys

from examples.content.relationships import MODEL, run, tokenizer


def observe(folder):
    cases = json.loads((folder / "inputs.json").read_text())
    count = tokenizer(MODEL)
    target = folder / "recordings"
    target.mkdir()
    failures = []
    for index, case in enumerate(cases):
        modes = ("relate", "single")
        for mode in reversed(modes) if index % 2 else modes:
            if not run(target, case, count, mode):
                failures.append((case["id"], mode))
    (folder / "finished.json").write_text(json.dumps(dict(cases=len(cases), failures=failures)))


if __name__ == "__main__":
    observe(Path(sys.argv[1]))
