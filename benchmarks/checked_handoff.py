"""Local development check of verified handoffs on independent synthetic data."""

from benchmarks import study_gate
import argparse
import io
import json
import random
import string
from pathlib import Path

from myrmia import Client, ledger
from myrmia.native import require


def example():
    rng = random.Random(311287)
    a, b, c, d = [
        "".join(rng.choices(string.ascii_letters + string.digits, k=102)) for _ in range(4)
    ]
    return [
        f"{c} maps to {d}.\n",
        f"{a} maps to {b}.\n",
        f"{b} ends at Oslo.\n",
        f"{d} ends at Cairo.\n",
    ], f"Starting at {a}, what is the final destination? Give the city name with the full path in citations."


def main(folder):
    study_gate.legacy_entry("checked_handoff.main")
    docs, goal = example()
    folder.mkdir(parents=True, exist_ok=False, mode=0o700)
    with Client(folder, max_workers=1) as client:
        reader = client.complete_reader
        run = reader.stage(
            [(f"{i}.txt", io.BytesIO(text.encode())) for i, text in enumerate(docs)],
            goal=goal,
            worker="native",
            operation="evidence",
            format="answer",
            context=1024,
            fraction=0.6,
            max_calls=40,
            slots=1,
        )["id"]
        print(run, flush=True)
        reader.start(run)
        state = reader.wait(run)
        print(state["status"], state["error"], state["calls"])
        with reader.connection(run) as db:
            trace = [
                tuple(r)
                for r in db.execute(
                    "SELECT role,output FROM ev_turns WHERE role IN ('choose','binding','advance','conclude','rival','review') ORDER BY seq"
                )
            ]
            print(json.dumps(trace), flush=True)
            require(
                state["status"] == "complete" and state["answer"].splitlines()[0] == "Oslo",
                "Wrong destination",
            )
            require(state["credited"] == sum(len(t.encode()) for t in docs), "Incomplete delivery")
            require(
                trace[:6]
                == [
                    (role, val)
                    for key in "BA"
                    for role, val in [("choose", key), ("binding", "YES"), ("advance", key)]
                ],
                "Bad transition",
            )
            require(ledger.replay(reader, run)["status"] == "complete", "Replay failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    main(parser.parse_args().folder)
