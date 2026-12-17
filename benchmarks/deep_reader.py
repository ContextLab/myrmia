"""Run a 16-log, four-level order-sensitive integration trial on local Llama 3."""

from benchmarks import study_gate
import argparse
import json
from io import BytesIO
from time import monotonic

from myrmia import Client

# Independent oracle uses direct per-crate tracing, never the implementation's compose().
SHIFTS = (
    "CADB",
    "ADBC",
    "BCDA",
    "ACDB",
    "DBAC",
    "CDAB",
    "DCBA",
    "CBAD",
    "ABDC",
    "BADC",
    "DABC",
    "ADCB",
    "BCAD",
    "CABD",
    "BDCA",
    "CDBA",
)
GOAL = "Where do the four original crates end up after the recorded handoffs in order?"


def logs(change):
    routes = SHIFTS[:-1] + (("ADBC" if change else SHIFTS[-1]),)
    for index, route in enumerate(routes):
        cancelled = SHIFTS[(index + 3) % len(routes)]
        notes = [
            f"Archive {index + 1:02d}. Four crates arrive from the previous harbor. The outbound dock name becomes the next harbor's inbound name.",
            f"Cancelled plan: {cancelled}. The earlier plan has no effect. A second inventory confirmed the crate labels are intact.",
            "Rain interrupted unloading. Paper records were moved upstairs. The evening crew found all four crates accounted for.",
            "An archived copy was sent to the other ports and a duplicate retained. Duplicates do not authorize a second transfer.",
            "At departure, the supervisor checked the destination log against the signed handoff. Use only the approved entry.",
        ]
        notes.insert(1 + (index * 7) % 5, "Transfer: " + route)
        yield f"harbor-{index + 1:02d}.txt", BytesIO(("\n".join(notes) + "\n").encode())


def oracle(routes):
    result = ""
    for start in "ABCD":
        dock = start
        for route in routes:
            dock = route["ABCD".index(dock)]
        result += dock
    return result


def audit(reader, rid, change):
    study_gate.legacy_entry("deep_reader.audit")
    state = reader.view(rid)
    if state["status"] != "complete":
        raise ValueError(state["error"])
    routes = SHIFTS[:-1] + (("ADBC" if change else SHIFTS[-1]),)
    records = {}
    scores = {}
    with reader.connection(rid) as db:
        for row in db.execute("SELECT * FROM nodes ORDER BY id"):
            proof = json.loads(row["receipt"])
            value = proof["transfer"]
            if row["role"] == "read":
                ordered = [row["file"]]
            else:
                ordered = []
                for child in db.execute(
                    "SELECT id FROM nodes WHERE parent=? ORDER BY id", (row["id"],)
                ):
                    ordered.extend(records[child[0]])
            records[row["id"]] = ordered
            expected = oracle([routes[k] for k in ordered])
            if value["verified"] != expected:
                raise AssertionError((row["id"], value, expected))
            scores.setdefault(row["level"], []).append(value["proposal"] == expected)
    if records[state["root"]] != list(range(16)) or max(scores) < 4 or state["covered"] != 16:
        raise AssertionError("Expected every log and three merge levels plus the writer")
    return dict(
        checked=oracle(routes),
        calls=state["calls"],
        bytes=state["credited"],
        by_level={level: [sum(v), len(v)] for level, v in scores.items()},
        raw_writer=state["nodes"][0]["receipt"]["transfer"]["proposal"],
    )


def main():
    study_gate.legacy_entry("deep_reader.main")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state", required=True)
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--endpoint", default="http://127.0.0.1:8080/v1")
    p.add_argument("--model", default="llama3.2:3b")
    p.add_argument("--serve", action="store_true")
    args = p.parse_args()
    with Client(args.state, max_workers=1) as client, client.board(args.port) as url:
        worker = next(
            (
                w["id"]
                for w in client.workers()
                if w["endpoint"] == args.endpoint and w["model"] == args.model
            ),
            None,
        ) or client.add_worker(args.model, endpoint=args.endpoint)
        reader = client.complete_reader
        for change in (False, True):
            run = reader.stage(
                logs(change),
                worker=worker,
                goal=GOAL,
                operation="transfers",
                slots=1,
                context=1024,
                max_calls=35,
            )
            print(f"{url}/static/complete.html?id={run['id']}", flush=True)
            start = monotonic()
            reader.start(run["id"])
            reader.wait(run["id"])
            print(
                json.dumps(audit(reader, run["id"], change)),
                round(monotonic() - start, 2),
                flush=True,
            )
        if args.serve:
            import threading

            try:
                threading.Event().wait()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    study_gate.legacy_entry("deep_reader.main")
    main()
