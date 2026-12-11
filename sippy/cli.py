"""Sippy command line: submit, status, artifacts, guide, halt, serve, workers, demo."""
import argparse
import json
import os
import sys
import time

from . import store as st
from .store import Store
from .controller import Controller, parse_duration
from .workers import discover_models


def default_state_dir():
    return os.environ.get("SIPPY_STATE", os.path.join(os.path.expanduser("~"), ".sippy"))


def open_store(args):
    state_dir = getattr(args, "state_dir", None) or default_state_dir()
    return Store(state_dir)


def cmd_submit(args):
    from .controller import create_run_tree, poll_until_settled
    store = open_store(args)
    plan = None
    if args.plan:
        with open(args.plan) as f:
            plan = json.load(f)
    deadline_s = parse_duration(args.deadline)
    run_id = create_run_tree(
        store, args.goal, check_spec=args.check, check_cmd=args.check_cmd,
        cloud_budget=args.cloud_budget, max_calls=args.max_calls,
        deadline_s=deadline_s, inputs=args.input, plan=plan,
        worker_id=args.worker)
    print(run_id)
    if args.wait:
        # Drive the run ourselves if no controller is running; otherwise a
        # running `sippy serve` process drives it and we just poll.
        controller = None
        try:
            controller = Controller(store)
        except RuntimeError:
            pass
        try:
            if controller is not None:
                run = controller.run_until_complete(run_id, timeout=args.timeout)
            else:
                run = poll_until_settled(store, run_id, timeout=args.timeout)
            print(json.dumps({"run_id": run_id, "status": run["status"],
                              "error": run["error"]}, indent=2))
            if run["status"] != st.RUN_COMPLETED:
                sys.exit(1)
        finally:
            if controller is not None:
                controller.close()


def cmd_status(args):
    store = open_store(args)
    if args.run_id:
        run = store.get_run(args.run_id)
        if run is None:
            print(f"no such run: {args.run_id}", file=sys.stderr)
            sys.exit(1)
        print(json.dumps(run, indent=2))
        for task in store.list_tasks(run_id=args.run_id):
            print(f"  task {task['id']}: {task['status']}"
                  + (f"  error={task['error']}" if task["error"] else ""))
        for att in store.list_attempts(run_id=args.run_id):
            print(f"  attempt {att['id']} [{att['kind']}] {att['status']}"
                  f" est={att['est_cost']} actual={att['actual_cost']}")
    else:
        for run in store.list_runs():
            print(f"{run['id']}  {run['status']:<10} charged={run['budget_charged']}"
                  f"/{run['cloud_budget']}  calls={run['calls_made']}/{run['max_calls']}"
                  f"  {run['goal'][:60]}")


def cmd_artifacts(args):
    store = open_store(args)
    run_dir = os.path.join(store.state_dir, "runs", args.run_id)
    if not os.path.isdir(run_dir):
        print(f"no such run: {args.run_id}", file=sys.stderr)
        sys.exit(1)
    for root, dirs, files in os.walk(run_dir):
        for name in sorted(files):
            path = os.path.join(root, name)
            rel = os.path.relpath(path, run_dir)
            size = os.path.getsize(path)
            print(f"{rel}  ({size} bytes)")


def cmd_guide(args):
    store = open_store(args)
    run = store.get_run(args.run_id)
    if run is None:
        print(f"no such run: {args.run_id}", file=sys.stderr)
        sys.exit(1)
    gid = store.add_guidance(args.run_id, args.note, task_id=args.task)
    print(f"guidance #{gid} recorded; the owner will acknowledge it on the next"
          " attempt and recheck affected work")


def cmd_halt(args):
    from .controller import halt_run
    store = open_store(args)
    try:
        halt_run(store, args.run_id)
        print(f"halt requested for {args.run_id}; in-flight calls will be"
              " accounted for and never merged")
    except KeyError:
        print(f"no such run: {args.run_id}", file=sys.stderr)
        sys.exit(1)


def cmd_serve(args):
    from .board import serve
    store = open_store(args)
    controller = Controller(store)
    try:
        serve(store, controller, host=args.host, port=args.port)
    finally:
        controller.close()


def cmd_workers(args):
    store = open_store(args)
    if args.workers_cmd == "list":
        for w in store.list_workers():
            cost = w["est_cost_per_call"]
            cost_s = "unknown" if cost is None else f"${cost}"
            print(f"{w['id']:<24} {w['kind']:<8} tier={w['tier']}"
                  f" enabled={bool(w['enabled'])} cost/call={cost_s}"
                  f" model={w['model'] or ''} endpoint={w['endpoint'] or ''}")
        return
    if args.workers_cmd == "add":
        caps = args.capabilities.split(",") if args.capabilities else []
        store.upsert_worker(args.id, args.kind, args.name or args.id,
                            endpoint=args.endpoint, model=args.model,
                            cmd_template=args.cmd_template, tier=args.tier,
                            enabled=not args.disabled, capabilities=caps,
                            est_cost_per_call=args.cost)
        print(f"worker {args.id} registered")
        return
    if args.workers_cmd == "discover":
        endpoint = args.endpoint or "http://127.0.0.1:1234/v1"
        try:
            models = discover_models(endpoint)
            print(json.dumps(models, indent=2))
        except Exception as exc:
            print(f"discovery failed for {endpoint}: {exc}", file=sys.stderr)
            sys.exit(1)
        return
    if args.workers_cmd == "test":
        from .workers import worker_from_row
        row = store.get_worker(args.id)
        if row is None:
            print(f"no such worker: {args.id}", file=sys.stderr)
            sys.exit(1)
        try:
            worker = worker_from_row(row)
        except ValueError as exc:
            print(f"worker {args.id} cannot be instantiated: {exc}", file=sys.stderr)
            sys.exit(1)
        result = worker.test()
        store.record_worker_test(args.id, result)
        print(json.dumps(result, indent=2))
        if not result["ok"]:
            sys.exit(1)
        return
    if args.workers_cmd == "enable":
        try:
            store.set_worker_enabled(args.id, not args.disabled)
        except KeyError:
            print(f"no such worker: {args.id}", file=sys.stderr)
            sys.exit(1)
        print(f"worker {args.id} {'enabled' if not args.disabled else 'disabled'}")
        return
    raise SystemExit(f"unknown workers command: {args.workers_cmd}")


def cmd_demo(args):
    from .demo import run_demo
    run_demo(args)


def build_parser():
    p = argparse.ArgumentParser(prog="sippy", description=__doc__)
    p.add_argument("--state-dir", default=None,
                   help=f"state directory (default: {default_state_dir()})")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("submit", help="submit a job")
    sp.add_argument("goal")
    sp.add_argument("--input", action="append", default=[])
    sp.add_argument("--check", default=None, help="natural-language acceptance check")
    sp.add_argument("--check-cmd", default=None, help="shell check; exit 0 passes")
    sp.add_argument("--worker", default=None,
                    help="pin this run to a specific worker id (explicit escape "
                         " hatch when a hard cash cap excludes unknown-cost workers)")
    sp.add_argument("--cloud-budget", type=float, default=0.0)
    sp.add_argument("--max-calls", type=int, default=8)
    sp.add_argument("--deadline", default=None, help="e.g. 10m, 90s, 1h")
    sp.add_argument("--plan", default=None, help="JSON task-tree plan file")
    sp.add_argument("--wait", action="store_true", help="run to completion inline")
    sp.add_argument("--timeout", type=float, default=3600)
    sp.set_defaults(func=cmd_submit)

    stp = sub.add_parser("status", help="show runs or run detail")
    stp.add_argument("run_id", nargs="?")
    stp.set_defaults(func=cmd_status)

    ap = sub.add_parser("artifacts", help="list a run's artifacts")
    ap.add_argument("run_id")
    ap.set_defaults(func=cmd_artifacts)

    gp = sub.add_parser("guide", help="leave guidance for a run's owner")
    gp.add_argument("run_id")
    gp.add_argument("--note", required=True)
    gp.add_argument("--task", default=None)
    gp.set_defaults(func=cmd_guide)

    hp = sub.add_parser("halt", help="halt a run and its descendants")
    hp.add_argument("run_id")
    hp.set_defaults(func=cmd_halt)

    svp = sub.add_parser("serve", help="run the board + controller")
    svp.add_argument("--host", default="127.0.0.1")
    svp.add_argument("--port", type=int, default=8377)
    svp.set_defaults(func=cmd_serve)

    wp = sub.add_parser("workers", help="manage the worker registry")
    wp.add_argument("workers_cmd",
                    choices=["list", "add", "discover", "test", "enable"])
    wp.add_argument("--id", default=None)
    wp.add_argument("--kind", default="openai",
                    choices=["openai", "cli", "scripted"])
    wp.add_argument("--name", default=None)
    wp.add_argument("--endpoint", default=None)
    wp.add_argument("--model", default=None)
    wp.add_argument("--cmd-template", default=None)
    wp.add_argument("--tier", type=int, default=3)
    wp.add_argument("--cost", type=float, default=None,
                    help="estimated cash cost per call; omit for unknown")
    wp.add_argument("--capabilities", default=None)
    wp.add_argument("--disabled", action="store_true")
    wp.set_defaults(func=cmd_workers)

    dp = sub.add_parser("demo", help="run a bundled end-to-end demo")
    dp.add_argument("scenario", choices=["merge-csv"])
    dp.add_argument("--workers", default="scripted",
                    help="scripted | lmstudio | ollama | auto")
    dp.add_argument("--wait", action="store_true", default=True)
    dp.set_defaults(func=cmd_demo)

    return p


def main(argv=None):
    from . import demo  # noqa: F401  registers built-in scripted responders
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()