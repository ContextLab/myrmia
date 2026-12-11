"""Bundled end-to-end demo: merge two instrument exports (issue #1's first experiment).

Runs the CSV merge scenario from the README quickstart as a real task tree:
two reader child tasks with executable checks, then a root integration task
whose check verifies the assembled report. Works with scripted workers
(zero credits) or a real local model (LM Studio / Ollama).
"""
import json
import os
import sys

from .store import Store
from .controller import Controller
from . import store as st
from .workers import register_scripted_responder, discover_models

SECONDS_CSV = "event,time_s\nA,2\n"
MILLISECONDS_CSV = "event,time_ms\nB,1500\n"
SECONDS_MS_EXPECTED = "event,time_ms\nA,2000\n"
MILLISECONDS_MS_EXPECTED = "event,time_ms\nB,1500\n"
REPORT_EXPECTED = "event,time_ms\nB,1500\nA,2000\n"

# Semantic check: compare parsed CSV rows (content + order), not raw bytes.
# A trailing newline is not part of the acceptance criterion.
def _csv_eq_check(expected_file, actual_file):
    return ("python3 -c \"import csv,sys;"
            f"a=list(csv.reader(open('{expected_file}')));"
            f"b=list(csv.reader(open('{actual_file}')));"
            "sys.exit(0 if a==b else 1)\"")


def _csv_demo_responder(request):
    """Deterministic responder performing real file IO in the workspace.

    Branches on the task id carried in request.meta (robust), falling back to
    goal keywords. Note: "milliseconds.csv" contains "seconds.csv" as a
    substring, so keyword matching alone is unsafe.
    """
    from .workers import WorkerResult
    ws = request.workspace
    task_id = (request.meta or {}).get("task_id", "")
    goal = request.prompt
    role = None
    if task_id.endswith(":read-seconds") or task_id.endswith("read-seconds"):
        role = "seconds"
    elif task_id.endswith(":read-ms") or task_id.endswith("read-ms"):
        role = "ms"
    elif role is None:
        # Fallback: keyword match on the goal line only (not the whole prompt).
        first_line = goal.splitlines()[1] if len(goal.splitlines()) > 1 else goal
        if "seconds.csv" in first_line and "milliseconds.csv" not in first_line:
            role = "seconds"
        elif "milliseconds.csv" in first_line and "seconds.csv" not in first_line:
            role = "ms"
    if role == "seconds":
        src = os.path.join(ws, "seconds.csv")
        with open(src) as f:
            rows = [line.strip() for line in f.read().strip().splitlines()[1:] if line.strip()]
        out = "event,time_ms\n" + "".join(
            f"{r.split(',')[0]},{int(r.split(',')[1]) * 1000}\n" for r in rows)
        with open(os.path.join(ws, "seconds_ms.csv"), "w") as f:
            f.write(out)
        return WorkerResult(ok=True, content=out)
    if role == "ms":
        src = os.path.join(ws, "milliseconds.csv")
        with open(src) as f:
            rows = [line.strip() for line in f.read().strip().splitlines()[1:] if line.strip()]
        out = "event,time_ms\n" + "".join(r + "\n" for r in rows)
        with open(os.path.join(ws, "milliseconds_ms.csv"), "w") as f:
            f.write(out)
        return WorkerResult(ok=True, content=out)
    # Root integration: merge every child output, sort by time_ms.
    rows = []
    for name in sorted(os.listdir(ws)):
        if name.startswith("child-") and name.endswith(".txt"):
            with open(os.path.join(ws, name)) as f:
                for line in f.read().strip().splitlines()[1:]:
                    if line.strip():
                        rows.append(line.strip())
    rows.sort(key=lambda r: int(r.split(",")[1]))
    out = "event,time_ms\n" + "".join(r + "\n" for r in rows)
    with open(os.path.join(ws, "report.csv"), "w") as f:
        f.write(out)
    return WorkerResult(ok=True, content=out)


register_scripted_responder("csv-demo", _csv_demo_responder)


def _write_inputs(state_dir):
    inputs_dir = os.path.join(state_dir, "demo-inputs")
    os.makedirs(inputs_dir, exist_ok=True)
    files = {
        "seconds.csv": SECONDS_CSV,
        "milliseconds.csv": MILLISECONDS_CSV,
        "expected_seconds_ms.csv": SECONDS_MS_EXPECTED,
        "expected_milliseconds_ms.csv": MILLISECONDS_MS_EXPECTED,
        "expected_report.csv": REPORT_EXPECTED,
    }
    paths = {}
    for name, content in files.items():
        path = os.path.join(inputs_dir, name)
        with open(path, "w") as f:
            f.write(content)
        paths[name] = path
    return paths


def _pick_openai_worker(store, preference):
    """Register a worker row for a live OpenAI-compatible endpoint."""
    endpoints = {"lmstudio": "http://127.0.0.1:1234/v1",
                 "ollama": "http://127.0.0.1:11434/v1"}
    for name in preference:
        endpoint = endpoints.get(name)
        if not endpoint:
            continue
        try:
            models = discover_models(endpoint, timeout=5)
        except Exception:
            continue
        chat_models = [m for m in models if "embed" not in m.lower()]
        if not chat_models:
            continue
        model = chat_models[0]
        wid = f"demo-{name}"
        store.upsert_worker(wid, "openai", f"{name} ({model})",
                            endpoint=endpoint, model=model, tier=1,
                            enabled=True, est_cost_per_call=0.0)
        return wid, model, endpoint
    return None, None, None


def run_demo(args):
    state_dir = args.state_dir or os.path.join(os.path.expanduser("~"), ".sippy")
    store = Store(state_dir)
    paths = _write_inputs(state_dir)

    preference = []
    if args.workers in ("lmstudio", "auto"):
        preference.append("lmstudio")
    if args.workers in ("ollama", "auto"):
        preference.append("ollama")

    worker_id = None
    if args.workers == "scripted":
        store.upsert_worker("demo-scripted", "scripted", "Scripted CSV demo",
                            tier=1, enabled=True, model="csv-demo",
                            est_cost_per_call=0.0)
        worker_id = "demo-scripted"
    elif preference:
        worker_id, model, endpoint = _pick_openai_worker(store, preference)
        if worker_id is None and args.workers != "auto":
            print(f"no chat model found at {[e for e in preference]}", file=sys.stderr)
            sys.exit(1)
        if worker_id is None:
            print("auto: no live endpoint found; falling back to scripted",
                  file=sys.stderr)
            store.upsert_worker("demo-scripted", "scripted", "Scripted CSV demo",
                                tier=1, enabled=True, model="csv-demo",
                                est_cost_per_call=0.0)
            worker_id = "demo-scripted"

    plan = {
        "root": {
            "id": "merge",
            "title": "Merge instrument exports",
            "goal": ("Merge the two instrument exports into report.csv in "
                     "chronological order by time_ms. The columns must be "
                     "event,time_ms."),
            "check_cmd": _csv_eq_check("expected_report.csv", "report.csv"),
            "worker": worker_id,
            "children": ["read-seconds", "read-ms"],
            "inputs": ["expected_report.csv"],
        },
        "tasks": [
            {
                "id": "read-seconds",
                "title": "Read seconds export",
                "goal": ("Read seconds.csv and convert each time_s value to "
                         "milliseconds, writing event,time_ms to seconds_ms.csv."),
                "check_cmd": _csv_eq_check("expected_seconds_ms.csv", "seconds_ms.csv"),
                "worker": worker_id,
                "inputs": ["seconds.csv", "expected_seconds_ms.csv"],
            },
            {
                "id": "read-ms",
                "title": "Read milliseconds export",
                "goal": ("Read milliseconds.csv and normalize its header to "
                         "event,time_ms, writing milliseconds_ms.csv."),
                "check_cmd": _csv_eq_check("expected_milliseconds_ms.csv", "milliseconds_ms.csv"),
                "worker": worker_id,
                "inputs": ["milliseconds.csv", "expected_milliseconds_ms.csv"],
            },
        ],
    }
    # Resolve input paths for the plan.
    for spec in [plan["root"], *plan["tasks"]]:
        spec["inputs"] = [paths[i] for i in spec.get("inputs", [])]

    controller = Controller(store, scripted_responders={"csv-demo": _csv_demo_responder})
    try:
        run_id = controller.submit(
            goal=plan["root"]["goal"], check_cmd=plan["root"]["check_cmd"],
            cloud_budget=0.0, max_calls=8, plan=plan)
        print(f"run: {run_id}")
        run = controller.run_until_complete(run_id, timeout=600)
        print(f"status: {run['status']}" + (f" ({run['error']})" if run["error"] else ""))
        print(f"charged: {run['budget_charged']}  calls: {run['calls_made']}/{run['max_calls']}")
        for task in store.list_tasks(run_id=run_id):
            print(f"  task {task['id']}: {task['status']}"
                  + (f"  error={task['error']}" if task["error"] else ""))
        art_dir = os.path.join(store.state_dir, "runs", run_id, "artifacts")
        if os.path.isdir(art_dir):
            print("artifacts:")
            for name in sorted(os.listdir(art_dir)):
                print(f"  {name}")
        if run["status"] != st.RUN_COMPLETED:
            sys.exit(1)
    finally:
        controller.close()