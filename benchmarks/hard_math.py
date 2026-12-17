"""Run small native Lean proof development checks in a fresh local directory."""

from benchmarks import study_gate
import argparse
from pathlib import Path
import time
from myrmia import Client
from myrmia.delivery import canonical
from myrmia.mathematics import Goal, Bound, Writer, chain, DEFINITIONS


GOALS = {
    "transitive": Goal(
        "a ≤ k",
        (
            "g ≤ i",
            "d ≤ f",
            "a ≤ c",
            "c ≤ e",
            "b ≤ d",
            "f ≤ g",
            "i ≤ k",
            "a ≤ b",
            "g ≤ j",
            "f ≤ h",
            "d ≤ e",
            "c ≤ h",
        ),
    ),
    "tri": Goal("2 * tri n = n * ( n + 1 )"),
    "odds": Goal("oddSum n = n * n"),
    "linear": Goal("2 * a + 3 ≤ c", ("a + 1 ≤ b", "2 * b < c")),
    "false": Goal("oddSum n = n * n + 1"),
}


def run(folder, names):
    study_gate.legacy_entry("hard_math.run")
    if len(set(names)) != len(names):
        raise ValueError("Choose distinct cases")
    folder.mkdir(parents=True, exist_ok=False)
    results = {}
    with Client(folder / "state", max_workers=1) as client, Writer(client, calls=342) as writer:
        for name in names:
            start = time.monotonic()
            offset = len(writer.turns)
            try:
                if name == "chain":
                    bounds = [
                        Bound(200000 + i * 13, 199990 + i * 12, bool(i % 2), 700100 + i * 21)
                        for i in range(40)
                    ]
                    code, info = chain(writer, bounds, 1200)
                    tampered = code.replace(": x0 + 1200 ≤", ": x0 + 1201 ≤")
                    rejected, feedback = writer.kernel._check(tampered)
                    info["rejected_stronger"] = (
                        not rejected
                        and "Type mismatch" in feedback
                        and "x0 + 1200 ≤ x40" in feedback
                        and "x0 + 1201 ≤ x40" in feedback
                    )
                    points = [0]
                    for b in bounds:
                        points.append(points[-1] + b.left - b.right + int(b.strict))
                    info["witness"] = points[-1]
                    info["premises_hold"] = all(
                        (
                            x + b.left + b.offset < y + b.right + b.offset
                            if b.strict
                            else x + b.left + b.offset <= y + b.right + b.offset
                        )
                        for x, y, b in zip(points[:-1], points[1:], bounds, strict=True)
                    )
                    ok = (
                        info["rejected_stronger"]
                        and info["premises_hold"]
                        and info["witness"] == 1200
                        and info["statement_tokens"] > 1024
                    )
                else:
                    if name == "transitive":
                        code, history = writer.transitivity(GOALS[name])
                    else:
                        code, history = writer.prove(
                            GOALS[name], attempts=8 if name != "false" else 3
                        )
                    info = dict(attempts=history)
                    ok = bool(code)
                    if name == "false":
                        false = GOALS[name]
                        if false != Goal("oddSum n = n * n + 1"):
                            raise ValueError(
                                "Update the counterexample for the changed negative fixture"
                            )
                        witness = (
                            DEFINITIONS
                            + "theorem result : oddSum 0 ≠ 0 * 0 + 1 := by decide\n#print axioms result\nend Myrmia\n"
                        )
                        info["zero_counterexample"] = writer.kernel._check(witness)[0]
                        (folder / "counterexample.lean").write_text(witness)
                        ok = not code and info["zero_counterexample"]
                if code:
                    (folder / (name + ".lean")).write_text(code)
                results[name] = dict(
                    passed=ok,
                    seconds=round(time.monotonic() - start, 2),
                    calls=len(writer.turns) - offset,
                    **info,
                )
                print(name, results[name], flush=True)
            except Exception as exc:
                results[name] = dict(passed=False, error=str(exc), calls=len(writer.turns) - offset)
                raise
            finally:
                (folder / "turns.json").write_bytes(canonical(writer.turns))
                (folder / "results.json").write_bytes(canonical(results))
    return all(r["passed"] for r in results.values())


if __name__ == "__main__":
    study_gate.legacy_entry("hard_math.main")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("names", choices=[*GOALS, "chain"], nargs="+")
    opts = p.parse_args()
    raise SystemExit(0 if run(opts.folder, opts.names) else 1)
