"""Offline grading only after observation, with no model calls or validation files."""

import importlib.util
import json
from pathlib import Path
import random
import sys

from . import queued_trial as trial, short_papers as study


def evaluator(root):
    code = study.verified(root / "evaluator.py")
    spec = importlib.util.spec_from_file_location("official", root / "evaluator.py")
    native = importlib.util.module_from_spec(spec)
    exec(compile(code, str(root / "evaluator.py"), "exec"), native.__dict__)
    from .spending.verify_papers import test_evaluator

    assert len(test_evaluator(native)) == 14
    return native


def grade(root, folder):
    if not __debug__:
        raise ValueError("Required score checks disabled")
    freeze = json.loads((folder / "freeze.json").read_bytes())
    from .short_observe import source_hashes

    assert freeze["hashes"] == source_hashes()
    measured = folder / "measured"
    complete = (folder / "finished.json").exists()
    if not (measured / "start.json").exists() or (
        not complete and not list(measured.glob("*/stop.json"))
    ):
        raise ValueError("Wait for a completed or stopped observation")
    if complete:
        assert (
            trial.files(measured) == json.loads((folder / "finished.json").read_bytes())["captures"]
        )
    train = json.loads(study.verified(root / study.qasper.TRAIN))
    tasks = study.assignment(train)
    assert freeze["assigned"] == [row for row, p in tasks]
    native = evaluator(root)
    outcomes = []
    envelopes = []
    for i, (row, packet) in enumerate(tasks):
        arms = {}
        for arm in row["order"]:
            case = measured / f"{i:02}-{arm}"
            capture = case / "capture.json"
            status = "unattempted"
            answer = None
            if (case / "stop.json").exists():
                assert not complete
                stop = json.loads((case / "stop.json").read_bytes())
                if stop["phase"] in ("preflight", "not sent") and not stop["dispatch_attempts"]:
                    status = "not sent"
                elif stop["phase"] == "dispatch uncertain":
                    status = "uncertain"
                else:
                    status = "observer failure"
                arms[arm] = {"stop": stop}
            elif capture.exists():
                data = json.loads(capture.read_bytes())
                assert json.loads((case / "attempt.json").read_bytes())["request"] == row["request"]
                answer = data["answer"]
                status = "captured" if data["calls"] else "pre-dispatch failure"
                arms[arm] = {
                    key: data[key]
                    for key in (
                        "flags",
                        "calls",
                        "seconds",
                        "input",
                        "generated",
                        "reasoning",
                        "cached",
                        "usd",
                    )
                }
            else:
                if complete:
                    raise ValueError("Incomplete capture")
                if case.exists():
                    status = "uncertain"
                arms[arm] = {}
            if answer is not None:
                envelopes.append((i, arm, dict(prompt=study.request(packet), output=answer)))
            arms[arm].update(
                status=status,
                delivered=answer is not None,
                **study.scores(native, packet, row, train[row["paper"]], answer),
            )
        outcomes.append(arms)
    random.SystemRandom().shuffle(envelopes)
    blind = folder / "blind"
    blind.mkdir()
    key = {}
    for j, (i, arm, item) in enumerate(envelopes):
        ref = f"answer-{j:02}.json"
        trial.save(blind / ref, item)
        key[ref] = [i, arm]
    trial.save(folder / "labels.json", key)
    trial.save(
        folder / "scores.json",
        dict(complete=complete, outcomes=outcomes, summary=study.summary(outcomes)),
    )


if __name__ == "__main__":
    grade(Path(sys.argv[1]), Path(sys.argv[2]))
