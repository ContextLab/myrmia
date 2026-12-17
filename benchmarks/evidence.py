"""Small development cases. Run python -m benchmarks.evidence cross 1."""

from benchmarks import study_gate
from myrmia import ledger
from myrmia import Client
from myrmia.freight import freight
import sys
import io
import json


def fixture(mode):
    if mode == "single":
        docs = {
            "part.txt": "Iris won the poetry prize in Paris in 1997.\nOwen won the award the next year."
        }
        goal = "In which city did Iris win the poetry prize? Give only the city."
    elif mode == "cross":
        docs = {
            str(i) + ".txt": v
            for i, v in enumerate(
                [
                    "The photograph's owner is Mira.",
                    "The color of a tulip is red.",
                    "A tulip is a flower.",
                    "The bus is late.",
                    "Coffee comes in a cup.",
                    "Hugo won the game.",
                    "The photograph has faded.",
                    "The city of birth of Mira is Helsinki.",
                ]
            )
        }
        goal = "In which city was the owner of the photograph born? Answer with the city."
    else:
        docs = freight("A" if mode == "A" else "B")
        if mode == "missing":
            del docs["part-8.txt"]
        if mode == "conflict":
            docs["part-9.txt"] = (
                "Glossary. Chilled food is class A. Use this classification at both depots."
            )
        goal = "Which depot, East or West, can ship chilled food? Give only the depot name."
    return docs, goal


def main(mode, slots):
    study_gate.legacy_entry("evidence.main")
    docs, goal = fixture(mode)
    with Client(".benchmarks/evidence-build/demo-" + mode, max_workers=2) as client:
        r = client.complete_reader
        p = r.stage(
            [(n, io.BytesIO(t.encode())) for n, t in docs.items()],
            goal=goal,
            worker="native",
            operation="evidence",
            context=1024,
            max_calls=100,
            slots=slots,
        )
        print("id", p["id"])
        r.start(p["id"])
        v = r.wait(p["id"])
        print(v["status"], v["error"], v["calls"], v["answer"], v.get("diagnostic"))
        with r.connection(p["id"]) as db:
            for row in db.execute("select seq,role,output from ev_turns"):
                print(*row)
            if v["status"] in ("complete", "unresolved"):
                print(ledger.replay(r, p["id"]))
            passed = assess(db, mode, v, docs)
            if not passed:
                raise SystemExit("Development case failed")


def assess(db, mode, view, docs):
    """Check the actual cited source intervals independently of the model judgment."""
    study_gate.legacy_entry("evidence.assess")
    if view["covered"] != len(docs) or view["credited"] != sum(
        len(t.encode()) for t in docs.values()
    ):
        return False
    expected = {"single": "Paris", "cross": "Helsinki", "B": "West", "A": "East"}.get(mode)
    if not expected:
        if view["status"] != "unresolved" or view["answer"] is not None:
            return False
        reason = view["diagnostic"]["code"]
        # Do not pass a generic abstention as a diagnosed missing link.
        if mode == "missing":
            return reason == "missing_dependency" and {5, 6} <= {
                r["file"] for r in view["references"] if r["start"] == 0
            }
        return reason == "disputed" and {7, 8} <= {
            r["file"] for r in view["references"] if r["start"] == 0
        }
    if view["status"] != "complete" or view["answer"].splitlines()[0].strip() != expected:
        return False
    required = {"single": {0}, "cross": {0, 7}}.get(mode, set(range(8)))
    cited = set()
    for row in db.execute(
        "SELECT sources FROM ev_decisions JOIN ev_results ON decision=ev_decisions.id"
    ):
        for uid in json.loads(row[0]):
            file, start, end = db.execute(
                "SELECT file,start,end FROM ev_units WHERE id=?", (uid,)
            ).fetchone()
            line = list(docs.values())[file].splitlines()[0].encode()
            if start == 0 and end >= len(line):
                cited.add(file)
    return required <= cited


if __name__ == "__main__":
    study_gate.legacy_entry("evidence.main")
    if len(sys.argv) != 3 or sys.argv[1] not in {
        "single",
        "cross",
        "A",
        "B",
        "missing",
        "conflict",
    }:
        raise SystemExit("Choose a case and specify one or two slots")
    main(sys.argv[1], int(sys.argv[2]))
