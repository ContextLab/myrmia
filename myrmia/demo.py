"""Bundled demonstrations and the CSV repair exercise."""

import csv
import tempfile
import time
from pathlib import Path

from .controller import Controller, create_run_tree, poll_until_settled
from .feedback import submit_feedback
from .store import Store
from .workers import discover_models, register_scripted_responder
from .workers.openai_compat import local_chat_model

SECONDS_CSV = "event,time_s\nA,2\n"
MILLISECONDS_CSV = "event,time_ms\nB,1500\n"
SECONDS_MS_EXPECTED = "event,time_ms\nA,2000\n"
REPORT_EXPECTED = "event,time_ms\nB,1500\nA,2000\n"


def _respond(request, paced=False):
    ws = Path(request.workspace)
    role = request.meta["task_id"].split(":")[-1]
    if paced:
        time.sleep({"read-seconds": 1, "read-ms": 1.6, "merge-repair": 12}.get(role, 1))
    if role in ("read-seconds", "read-ms"):
        seconds = role == "read-seconds"
        src = "seconds.csv" if seconds else "milliseconds.csv"
        dest = "seconds_ms.csv" if seconds else "milliseconds_ms.csv"
        rows = list(csv.reader((ws / src).read_text().splitlines()))[1:]
        rows = [(event, int(t) * (1000 if seconds else 1)) for event, t in rows]
    elif role == "merge-repair":
        dest = "normalized.csv"
        rows = list(csv.reader((ws / "report.csv").read_text().splitlines()))[1:]
        rows = sorted(
            ((e, int(t) * 1000 if e == "A" else int(t)) for e, t in rows), key=lambda row: row[1]
        )
    else:
        dest = "report.csv"
        repaired = list(ws.glob("child-*-repair-*.txt"))
        rows = []
        for child in repaired or sorted(ws.glob("child-*.txt")):
            rows.extend(list(csv.reader(child.read_text().splitlines()))[1:])
        # Seed the units mistake only for the first integration.
        rows = sorted(
            ((e, int(t) // 1000 if not repaired and e == "A" else int(t)) for e, t in rows),
            key=lambda row: row[1],
        )
    output = "event,time_ms\n" + "".join(f"{e},{t}\n" for e, t in rows)
    (ws / dest).write_text(output)
    return output


register_scripted_responder("csv-demo", _respond)
register_scripted_responder("csv-walkthrough", lambda request: _respond(request, True))


def submit_demo(store, paced=False, worker=None, max_calls=8):
    if not worker:
        worker = "csv-walkthrough" if paced else "csv-demo"
        store.upsert_worker(
            worker, "scripted", "Scripted demo", model=worker, est_cost_per_call=0.0
        )
    with tempfile.TemporaryDirectory() as tmp, store.atomic():
        for name, data in [("seconds.csv", SECONDS_CSV), ("milliseconds.csv", MILLISECONDS_CSV)]:
            Path(tmp, name).write_text(data)
        run_id = f"csv-{len(store.list_runs()) + 1:03d}"
        plan = {
            "root": {
                "id": "merge",
                "title": "Assemble report",
                "worker": worker,
                "goal": "Merge the child exports into report.csv by time_ms, using the normalized repair if available.",
                "check": "Sort events by elapsed time",
                "expected": {"name": "report.csv", "content": REPORT_EXPECTED},
                "children": ["read-seconds", "read-ms"],
                "repair": {
                    "title": "Normalize timestamps",
                    "goal": "Convert A from seconds to milliseconds, sort and write normalized.csv.",
                    "expected": {"name": "normalized.csv", "content": REPORT_EXPECTED},
                },
            },
            "tasks": [
                {
                    "id": "read-seconds",
                    "title": "Read seconds export",
                    "worker": worker,
                    "goal": "Convert time_s in seconds.csv to milliseconds. Write event,time_ms to seconds_ms.csv.",
                    "expected": {"name": "seconds_ms.csv", "content": SECONDS_MS_EXPECTED},
                    "inputs": [str(Path(tmp, "seconds.csv"))],
                },
                {
                    "id": "read-ms",
                    "title": "Read milliseconds export",
                    "worker": worker,
                    "goal": "Write the event,time_ms columns of milliseconds.csv to milliseconds_ms.csv.",
                    "expected": {"name": "milliseconds_ms.csv", "content": MILLISECONDS_CSV},
                    "inputs": [str(Path(tmp, "milliseconds.csv"))],
                },
            ],
        }
        return create_run_tree(
            store,
            "Merge two instrument exports into a single chronological report.",
            title="Instrument timeline",
            run_id=run_id,
            plan=plan,
            max_calls=max_calls,
            deadline_s=600,
        )


def run_demo(args):
    from .cli import default_state_dir

    store = Store(args.state_dir or default_state_dir())
    worker = None
    if args.workers != "scripted":
        for service, port in [("lmstudio", 1234), ("ollama", 11434)]:
            if args.workers not in (service, "auto"):
                continue
            endpoint = f"http://127.0.0.1:{port}/v1"
            try:
                model = next(m for m in discover_models(endpoint, timeout=5) if local_chat_model(m))
            except (OSError, ValueError, StopIteration):
                continue
            worker = store.upsert_worker(
                "demo-" + service,
                "openai",
                service,
                endpoint=endpoint,
                model=model,
                est_cost_per_call=0,
            )
            break
        if not worker and args.workers != "auto":
            raise SystemExit("No chat model discovered")
    feedback = args.scenario == "feedback"
    submit = submit_feedback if feedback else submit_demo
    calls = args.max_calls if args.max_calls is not None else (18 if feedback else 8)
    rid = submit(store, worker=worker, max_calls=calls)
    print(f"run: {rid}", flush=True)
    try:
        controller = Controller(store)
    except RuntimeError:
        run = poll_until_settled(store, rid, timeout=610)
    else:
        try:
            run = controller.run_until_complete(rid, timeout=610)
        finally:
            controller.close()
    print(f"{run['status']} · {run['calls_made']} calls · {Path(store.state_dir, 'runs', rid)}")
    if run["status"] != "completed":
        raise SystemExit(run["error"] or "Run incomplete")
    if feedback:
        (report,) = Path(store.state_dir, "runs", rid, "artifacts").glob("*/priorities.txt")
        print(report.read_text(), end="")
