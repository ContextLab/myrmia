"""Test whether the model can assemble new proofs from individual tactics."""

from benchmarks import study_gate
import argparse
import json
from pathlib import Path

from myrmia import Client
from myrmia.delivery import canonical
from myrmia.mathematics import Goal, Writer
from myrmia.native import require
from .check_math import Replay


PROBLEMS = {
    "mixed": Goal("oddSum n + n = 2 * tri n"),
    "product": Goal("2 * tri n + oddSum n = n * ( 2 * n + 1 )"),
}


def check(writer, folder, replay=False):
    study_gate.legacy_entry("compose_math.check")
    results = {}
    for name, goal in PROBLEMS.items():
        # Score each mode separately, even if the first one succeeds.
        for mode in ("compose", "prove"):
            label = name + "-" + mode
            proof, history = getattr(writer, mode)(goal, attempts=4)
            file = folder / (label + ".lean")
            if replay:
                require(
                    file.read_bytes() == proof.encode() if proof else not file.exists(),
                    "Unreproduced proof",
                )
            elif proof:
                file.write_text(proof)
            results[label] = dict(proved=bool(proof), attempts=history)
            if not replay:
                (folder / "turns.json").write_bytes(canonical(writer.turns))
                (folder / "results.json").write_bytes(canonical(results))
            print(label, bool(proof), len(history), flush=True)
    if replay:
        require(writer.pos == len(writer.turns), "Extra turns")
        require(
            results == json.loads((folder / "results.json").read_bytes()),
            "Attempt history changed",
        )
    return all(row["proved"] for row in results.values())


if __name__ == "__main__":
    study_gate.legacy_entry("compose_math.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    if args.replay:
        check(Replay(args.folder), args.folder, replay=True)
    else:
        args.folder.mkdir(parents=True, exist_ok=False)
        with (
            Client(args.folder / "state", max_workers=1) as client,
            Writer(client, calls=16) as writer,
        ):
            raise SystemExit(0 if check(writer, args.folder) else 1)
