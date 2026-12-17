"""Reconstruct development proofs without trusting file contents. No model calls.

This verifies propositions and tactics, not authorship. The worker MAC is
checked at generation time. The exported record contains no signing keys.
"""

import argparse
import json
from pathlib import Path
import time

from myrmia.delivery import canonical, digest
from myrmia.mathematics import Bound, Kernel, Writer, chain, program
from myrmia.native import require
from .hard_math import GOALS


class Replay(Writer):
    def __init__(self, folder):
        from benchmarks import study_gate
        # The checked-in individual proof examples are public correctness fixtures.
        if folder.resolve() != study_gate.ROOT / "plans/proof-examples":
            study_gate.legacy_entry("check_math.external")
        self.kernel = Kernel(install=False)
        self.turns = json.loads((folder / "turns.json").read_bytes())
        self.backend = self.turns[0]["receipt"]["backend"]
        self.pos = 0

    def generate(self, text, grammar, limit):
        t = self.turns[self.pos]
        self.pos += 1
        req = dict(text=text, grammar=grammar, limit=limit, slot=0, seq=self.pos)
        proof = t["receipt"]
        require(
            canonical(req) == canonical(t["request"])
            and proof["request"] == digest(canonical(req))
            and proof["output"] == digest(t["reply"].encode())
            and proof["observed"] == proof["submitted"] == digest(canonical(proof["tokens"]))
            and type(proof["prefill"]) is int
            and proof["prefill"] == len(proof["tokens"])
            and isinstance(proof["tokens"], list)
            and proof["tokens"]
            and all(type(t) is int and t >= 0 for t in proof["tokens"])
            and proof["epoch"]
            and proof["backend"] == self.backend
            and self.backend
            and type(proof["slot"]) is int
            and proof["slot"] == req["slot"]
            and type(proof["generated"]) is int
            and 0 < proof["generated"] <= limit
            and proof["prefill"] + limit + 8 <= 1024,
            "Changed proof request or turn",
        )
        return t["reply"]


def verify(folder):
    writer = Replay(folder)
    result = {}
    for name in ("transitive", "tri", "odds", "linear", "false"):
        goal = GOALS[name]
        if name == "transitive":
            code, history = writer.transitivity(goal)
        else:
            code, history = writer.prove(goal, attempts=3 if name == "false" else 8)
        if name == "false":
            require(not code and not (folder / "false.lean").exists(), "False theorem published")
            from myrmia.mathematics import DEFINITIONS

            require(
                goal.conclusion == "oddSum n = n * n + 1" and not goal.premises, "Changed negative"
            )
            code = (
                DEFINITIONS
                + "theorem result : oddSum 0 ≠ 0 * 0 + 1 := by decide\n#print axioms result\nend Myrmia\n"
            )
            require(writer.kernel._check(code)[0], "Bad counterexample")
            name = "counterexample"
        require(
            code and code.encode() == (folder / (name + ".lean")).read_bytes(),
            "Changed theorem or proof",
        )
        result[name] = dict(attempts=len(history), sha256=digest(code.encode()))
    bounds = [
        Bound(200000 + i * 13, 199990 + i * 12, bool(i % 2), 700100 + i * 21) for i in range(40)
    ]
    code, info = chain(writer, bounds, 1200, measure=False)
    require(
        code.encode() == (folder / "chain.lean").read_bytes() and writer.pos == len(writer.turns),
        "Changed chain or extra turns",
    )
    unsupported = code.replace(": x0 + 1200 ≤", ": x0 + 1201 ≤")
    valid, reason = writer.kernel._check(unsupported)
    require(
        not valid
        and "Type mismatch" in reason
        and "x0 + 1200 ≤ x40" in reason
        and "x0 + 1201 ≤ x40" in reason,
        "Unexpected stronger-bound outcome",
    )
    # A concrete equality witness for each minimum difference.
    x = 0
    for i, b in enumerate(bounds):
        y = x + 10 + i + (i % 2)
        require(
            x + b.left + b.offset + int(b.strict) == y + b.right + b.offset,
            "Changed minimum witness",
        )
        x = y
    require(x == 1200, "Changed total")
    info.pop("statement_tokens")
    result["chain"] = dict(sha256=digest(code.encode()), stronger_rejected=True, witness=x, **info)
    return result


def baseline():
    """Use Lean's omega directly on the same arithmetic problems."""
    from benchmarks import study_gate

    study_gate.legacy_entry("check_math.baseline")
    kernel = Kernel(install=False)
    times = {}
    for name, goal in GOALS.items():
        start = time.monotonic()
        result = kernel.verify(goal, "omega")[0]
        times[name] = dict(proved=result, seconds=round(time.monotonic() - start, 3))

    class Omega:
        @staticmethod
        def prove(goal, attempts):
            return program(goal, "omega"), [{"script": "omega"}]

    baseline = Omega()
    baseline.kernel = kernel
    bounds = [
        Bound(200000 + i * 13, 199990 + i * 12, bool(i % 2), 700100 + i * 21) for i in range(40)
    ]
    start = time.monotonic()
    # The assembled file includes every lemma. Lean checks them all in one invocation.
    code, info = chain(baseline, bounds, 1200, measure=False)
    times["chain"] = dict(proved=True, seconds=round(time.monotonic() - start, 3), **info)
    return times


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?")
    args = parser.parse_args()
    print(json.dumps(verify(args.folder) if args.folder else baseline(), indent=2))
