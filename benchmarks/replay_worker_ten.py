"""Replay one capture with its original runner on PYTHONPATH, without inference.

The saved prompt list stands in for context-fit decisions. This re-executes
the controller, all workspace commands, the graph checks and a fresh reopen.
It cannot independently measure token counts, model behavior or elapsed time.
"""

import argparse
import json
from pathlib import Path

from benchmarks import worker_ten


class Replay:
    def __init__(self, row):
        self.row = row
        self.records = []

    def fits(self, text):
        # The original worker priced even the response to command 12.
        # The next prompt was never sent when the budget was exhausted.
        if len(self.records) == worker_ten.LIMIT and text.startswith("Workspace response"):
            return not self.row["counters"].get("no_room")
        # A single window is priced before adding earlier windows to it.
        return any(prompt.endswith(text) for prompt in self.row["prompts"])

    def __call__(self, text):
        index = len(self.records)
        if text != self.row["prompts"][index]:
            raise ValueError(f"Different prompt at call {index}")
        call = self.row["trace"][index]
        self.records.append(call)
        return call["response"] if call["finish"] == "stop" else ""


def replay(path):
    cases = {c["id"]: c for c in worker_ten.cases()}
    files = worker_ten.fingerprint()
    trials = calls = 0
    with path.open(encoding="utf-8") as source:
        for number, line in enumerate(source, 1):
            row = json.loads(line)
            if "files" in row:
                if files != row["files"]:
                    raise ValueError(f"{path}:{number} needs the original code and questions")
                continue
            meter = Replay(row)
            actual = worker_ten.trial(
                cases[row["case"]], row["model"], row["arm"], meter, meter.fits
            )
            for value in (actual, row):
                del value["seconds"]
            actual = json.loads(json.dumps(actual))
            if actual != row:
                changes = [k for k in actual.keys() | row.keys() if actual.get(k) != row.get(k)]
                raise ValueError(f"{path}:{number} changed {changes}")
            trials += 1
            calls += len(meter.records)
    print(f"{path.name} matched {trials} trials and {calls} recorded calls")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path, nargs="+")
    for capture in parser.parse_args().captures:
        replay(capture)
