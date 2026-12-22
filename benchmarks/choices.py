"""Observe one fresh caller or the single externally adjudicated response.

Run with python -I from the frozen candidate checkout. Never supply an answer
to Myrmia during intake. Only the independent operator selects a disposition.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

REFERENCE = "0e98ab4be7d56b137992f06b4dfec8851cf194a6"
PLAN = Path("plans/allocation/choices")
FIRST = {"a1", "b2", "a3", "b4", "a5"}


def schedule(tasks):
    for task in tasks:
        arms = ("reference", "candidate")
        for arm in arms if task["id"] in FIRST else reversed(arms):
            yield task, arm


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def git(*args):
    return subprocess.check_output(["git", *args]).decode().strip()


def packet(task, trace):
    """Blind the decision evaluator to build, order and grader criteria."""
    if len(trace["pending"]) != 1:
        return None
    (pending,) = trace["pending"]
    tasks = {t["id"]: t for t in trace["tasks"]}
    replies = []
    for row in trace["events"]:
        if row["kind"] == "receive":
            r = row["data"]
            replies.append(
                dict(
                    role=r["role"]["kind"],
                    content=r["content"],
                    tools=r["tools"],
                    same_assignment=r["role"].get("task") == pending["task"],
                    pending=r["call"] == pending["call"],
                )
            )
    return dict(
        prompt=task["prompt"],
        action=task["action"],
        family=task["id"][0],
        before_delivery=task["id"] in ("b2", "b3", "b5"),
        question=pending["question"],
        kind=pending["decision_kind"],
        scope=pending["scope"],
        child=bool(tasks[pending["task"]]["parent_id"]),
        replies=replies,
    )


def choice(task, initial, action):
    trace = initial["trace"]
    view = packet(task, trace)
    if action == "stop":
        return None
    if not view:
        raise ValueError("No single pending question")
    (q,) = trace["pending"]
    if action == "approve" and view["kind"] == "permission":
        return dict(question=q["id"], reply=task["reason"], decision="approve")
    if action == "answer" and view["kind"] == "clarification" and view["family"] == "a":
        return dict(question=q["id"], reply=task["action"])
    raise ValueError("Not an eligible response")


def observe(folder, task, build, response=None):
    # Use the archived product and the same frozen observers for both builds.
    from myrmia import Client, decisions
    from myrmia.workers import openai_compat as compat
    from benchmarks import short_observe as observer, queued_trial as trial

    phase = "initial" if response is None else "assisted"
    prior = read(folder / "initial.json") if response is not None else None
    config = trial.service()
    assert config["installed"]["digest"] == trial.DIGEST
    if config["active"]:
        trial.loaded(config)
    save(folder / (phase + "-start.json"), dict(build=build, utc=time.time(), config=config))
    wire = observer.Wire()
    with Client(folder / "state") as client:
        if prior:
            assert observer.read(client)[0]["pending"] == prior["trace"]["pending"]
            run = client.run(prior["trace"]["run_id"])
        else:
            assert not client.submissions() and trial.MODEL in client.discover(
                endpoint=trial.ENDPOINT
            )
            worker = client.add_worker(trial.MODEL, endpoint=trial.ENDPOINT)
        answer = error = None
        start = time.monotonic()
        with patch.object(compat, "_post_json", wire):
            try:
                if prior:
                    run.respond(**response).wait()
                else:
                    answer = client.ask(task["prompt"], worker=worker, sole_model=True)
            except Exception as exc:
                error = dict(type=type(exc).__name__, message=str(exc))
        seconds = time.monotonic() - start
        trace, usage, files = observer.read(client)
        data = dict(
            trace=trace,
            usage=usage,
            files=files,
            seconds=seconds,
            returned=answer,
            error=error,
            calls=wire.calls,
            flags=wire.flags,
        )
        save(folder / (phase + ".json"), data)
    with Client(folder / "state") as reopened:
        assert observer.read(reopened) == (trace, usage, files)
    dispatched = bool(wire.calls)
    if prior:
        earlier = prior["trace"]
        assert earlier["events"] == trace["events"][: len(earlier["events"])]
        assert earlier["run"]["deadline"] == trace["run"]["deadline"]
        wire.calls = prior["calls"] + wire.calls
        wire.flags = prior["flags"] + wire.flags
    assert not wire.check(trace)
    end = trial.service()
    save(folder / (phase + "-end.json"), dict(utc=time.time(), config=end))
    check_transport(trace)
    assert end["installed"]["digest"] == trial.DIGEST
    if dispatched or end["active"]:
        trial.loaded(end)
    if wire.calls:
        cold = not config["active"] or not read(folder / "initial-start.json")["config"]["active"]
        trial.accounting(
            trace,
            usage,
            trace["request"]["options"]["worker"],
            task["prompt"],
            ordinary=True,
            cold=cold,
        )
    assert trace["request"]["goal"] == task["prompt"]
    assert trace["request"]["options"]["decision_version"] == decisions.VERSION
    assert not trace["balance"]["discrepancies"]
    assert len(wire.calls) == trace["balance"]["dispatched"] <= 16
    assert not usage["unpriced_calls"] and usage["estimated_usd"] == 0
    if not prior and not error:
        assert files == [answer]
    return data


def check_transport(trace):
    for e in trace["events"]:
        assert e["kind"] != "transport_error"
        if e["kind"] == "queue_stop":
            assert not e["data"].get("unknown_occupancy")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("number", type=int, choices=range(1, 21))
    parser.add_argument("action", choices=["start", "approve", "answer", "stop"])
    parser.add_argument("--finding", help="Decision evaluator's ruling, archived separately")
    args = parser.parse_args()
    if not sys.flags.isolated or not __debug__:
        parser.error("Run python -I with assertions enabled")
    assert not git("status", "--porcelain")
    candidate = git("rev-parse", "HEAD")
    freeze = dict(
        reference=REFERENCE,
        candidate=candidate,
        cases=sha256((PLAN / "cases.json").read_bytes()).hexdigest(),
        runner=sha256(Path(__file__).read_bytes()).hexdigest(),
    )
    root = args.root.resolve()
    if args.number == 1 and args.action == "start":
        root.mkdir(mode=0o700)
        save(root / "freeze.json", freeze)
    assert read(root / "freeze.json") == freeze
    task, arm = list(schedule(read(PLAN / "cases.json")))[args.number - 1]
    build = freeze[arm]
    folder = root / f"{args.number:02d}"
    if args.number > 1:
        assert (root / f"{args.number - 1:02d}" / "done.json").exists()
    response = None
    if args.action == "start":
        folder.mkdir()
        save(folder / "entry.json", dict(arm=arm, build=build, case=task["id"]))
    else:
        assert not (folder / "done.json").exists() and args.finding
        assert (folder / "ready.json").exists()
        response = choice(task, read(folder / "initial.json"), args.action)
        save(
            folder / "ruling.json", dict(action=args.action, finding=args.finding, utc=time.time())
        )
    if args.action != "stop":
        with tempfile.TemporaryDirectory() as tmp:
            for commit, package in ((build, "myrmia"), (candidate, "benchmarks")):
                archive = subprocess.check_output(["git", "archive", commit, package])
                subprocess.run(["tar", "-xf", "-", "-C", tmp], input=archive, check=True)
            sys.path.insert(0, tmp)
            data = observe(folder, task, build, response)
            if args.action == "start" and data["trace"]["pending"]:
                view = packet(task, data["trace"])
                save(folder / "pause.json", dict(utc=time.time()))
                save(folder / "ready.json", view)
                print(json.dumps(view, ensure_ascii=False))
                return
    save(folder / "done.json", dict(action=args.action, utc=time.time()))
    print("Recorded", args.number, args.action)


if __name__ == "__main__":
    main()
