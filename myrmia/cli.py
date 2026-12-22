"""Myrmia command line: submit, status, artifacts, guide, halt, serve, workers, demo."""

import argparse
import json
import os
import sys

from . import cloud, store as st
from .controller import Controller, parse_duration
from .store import Store
from .workers import discover_models


def default_state_dir():
    return os.environ.get("MYRMIA_STATE") or os.path.expanduser("~/.myrmia")


def cmd_openjev(args):
    from .openjev import openjev_status

    install = args.action == "install"
    state = openjev_status(install=install)
    if install and state != "ready":
        raise ValueError("OpenJev setup: " + state)
    print(state)


def open_store(args):
    state_dir = getattr(args, "state_dir", None) or default_state_dir()
    return Store(state_dir)


def cmd_chat(args):
    from .api import Client
    from .chat import server

    with (
        Client(args.state_dir) as client,
        server(
            client,
            port=args.port,
            worker=args.worker,
            allow_cloud=args.allow_cloud,
            max_calls=args.max_calls,
            deadline=args.deadline,
            plan=not args.no_plan,
        ) as http,
    ):
        print(f"Myrmia chat at http://127.0.0.1:{http.server_port}/v1", flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass


def cmd_find(args):
    from .exact import find_exact, extract_value

    if args.value:
        print(extract_value(args.input, args.query, until=args.until))
    else:
        for match in find_exact(args.input, args.query):
            print(json.dumps(match, ensure_ascii=False))


def cmd_trace(args):
    from . import submission

    store = open_store(args)
    try:
        if args.key:
            item = submission.load(store, args.key)
            if not item:
                raise ValueError("Unknown submission")
            result = item.trace()
        else:
            result = submission.listing(store)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    finally:
        store.close()


def cmd_wait(args):
    from .api import Client

    with Client(args.state_dir) as client:
        run = client.run(args.run_id).wait(only=True)
        print(run.status)
        if run.status != "completed":
            print(run.snapshot()["run"]["error"] or run.status, file=sys.stderr)
            if client._store.has_submission(run.id):
                for q in run.submission_trace()["pending"]:
                    kind = q.get("decision_kind", "clarification")
                    print(q["id"], kind, "version", q["version"], q["task"], file=sys.stderr)
                    print("Task scope", q["scope"], file=sys.stderr)
                    print("Model question", q["question"], file=sys.stderr)
            raise SystemExit(1)


def cmd_resume(args):
    from .api import Client

    if args.preview:
        import sqlite3
        from contextlib import closing
        from . import board, continuation

        try:
            with closing(
                Store(os.path.expanduser(args.state_dir or default_state_dir()), read_only=True)
            ) as store:
                limits = board.limits(dict(max_calls=args.additional_calls, deadline=args.deadline))
                result = continuation.preview(store, args.run_id, None, *limits)
        except (sqlite3.Error, KeyError) as exc:
            raise ValueError(
                "Cannot preview this profile. Check the state directory and database version."
            ) from exc
        result["cleanup_notice"] = "The controller checks for unfinished cleanup at confirmation."
        print(json.dumps(result, indent=2))
        return

    with Client(args.state_dir) as client:
        run = client.run(args.run_id)
        run.resume(
            args.note,
            max_calls=args.additional_calls,
            deadline=args.deadline,
            allow_cloud=args.allow_cloud,
        )
        print(run.status)


def cmd_respond(args):
    from .api import Client

    with Client(args.state_dir) as client:
        if args.run_id.startswith("sub-"):
            if args.deny:
                run = client.respond_delivery(args.run_id, args.question, deny=args.reply)
            elif args.decision == "delivery":
                run = client.respond_delivery(args.run_id, args.question, json.loads(args.reply))
            else:
                raise ValueError("Use --delivery with a JSON array or --deny with a reason")
            print(run.id if run else f"Stopped {args.run_id}")
            return
        if args.decision == "delivery":
            raise ValueError("Use a submission ID for delivery decisions")
        print(
            client.run(args.run_id)
            .respond(args.question, args.reply, deny=args.deny, decision=args.decision)
            .status
        )


def cmd_ask(args):
    from .api import Client
    from .prompt import complete

    options = dict(
        worker=args.worker,
        input_paths=args.input,
        files=None,
        documents=None,
        project=args.project,
        project_tokenizer=args.project_tokenizer,
        sole_model=args.sole_model,
        format=args.format,
        check=args.check,
        max_calls=args.max_calls,
        deadline=args.deadline,
        allow_cloud=args.allow_cloud,
        plan=not args.no_plan,
    )
    with Client(args.state_dir) as client:
        if args.queue:
            options["queue_only"] = True
        if args.confirm_delivery:
            options["confirm_delivery"] = True
        result = complete(client, args.prompt, **options)
        print(result.id if args.queue else result)


def cmd_submit(args):
    from .controller import create_run_tree, poll_until_settled

    store = open_store(args)
    worker = store.get_worker(args.worker) if args.worker else None
    if args.allow_cloud:
        if args.plan or not worker or not worker["provider"] or not worker["enabled"]:
            raise ValueError("Use --allow-cloud with one enabled cloud --worker and no plan")
        args.cloud_budget = None
    elif worker and worker["provider"]:
        raise ValueError("Cloud billing requires --allow-cloud without a dollar cap")
    plan = None
    if args.plan:
        from .runs import validate_plan

        with open(args.plan) as f:
            plan = json.load(f)
        validate_plan(plan)
    if not args.worker and args.check and not args.check_cmd and not args.plan:
        from .controller import default_worker

        worker = default_worker(store.list_workers(enabled_only=True), args.cloud_budget)
    if (
        worker
        and worker["kind"] == "openai"
        and args.check
        and not args.check_cmd
        and not args.plan
    ):
        from . import board
        from types import SimpleNamespace

        # The board may already own the scheduler. Enqueue without starting
        # another controller, as for the legacy CLI plan path below.
        intake = SimpleNamespace(
            store=store,
            cli_budget=args.cloud_budget,
            submit=lambda goal, **kw: create_run_tree(store, goal, **kw),
        )
        run_id = board.observed_submit(
            intake,
            dict(
                worker=worker["id"],
                goal=args.goal,
                check=args.check,
                files=[],
                max_calls=args.max_calls,
                deadline=args.deadline,
                allow_cloud=args.allow_cloud,
            ),
            input_paths=args.input,
        )["run_id"]
    else:
        if not args.check_cmd and not args.plan:
            from . import allocation

            if allocation.grouped(allocation.destinations(args.goal, args.check)):
                raise ValueError("Use an ordinary chat worker for a file set")
        run_id = create_run_tree(
            store,
            args.goal,
            check_spec=args.check,
            check_cmd=args.check_cmd,
            cloud_budget=args.cloud_budget,
            max_calls=args.max_calls,
            deadline_s=parse_duration(args.deadline),
            inputs=args.input,
            plan=plan,
            worker_id=args.worker,
        )
    print(run_id)
    if args.wait:
        # Drive the run ourselves if no controller is running; otherwise a
        # running `myrmia serve` process drives it and we just poll.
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
            print(
                json.dumps(
                    {"run_id": run_id, "status": run["status"], "error": run["error"]}, indent=2
                )
            )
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
        if run["cloud_budget"] is None:
            run["budget_charged"] = run["budget_reserved"] = None
        print(json.dumps(run, indent=2))
        for task in store.list_tasks(run_id=args.run_id):
            print(
                f"  task {task['id']}: {task['status']}"
                + (f"  error={task['error']}" if task["error"] else "")
            )
        for att in store.list_attempts(run_id=args.run_id):
            if run["cloud_budget"] is None:
                att["est_cost"] = att["actual_cost"] = None
            print(
                f"  attempt {att['id']} [{att['kind']}] {att['status']}"
                f" est={att['est_cost']} actual={att['actual_cost']}"
            )
    else:
        for run in store.list_runs():
            spend = (
                "provider billed (unknown)"
                if run["cloud_budget"] is None
                else f"{run['budget_charged']}/{run['cloud_budget']}"
            )
            print(
                f"{run['id']}  {run['status']:<10} charged={spend}  calls={run['calls_made']}/{run['max_calls'] if run['max_calls'] is not None else 'unlimited'}"
                f"  {run['goal'][:60]}"
            )


def cmd_results(args):
    from . import results

    store = open_store(args)
    try:
        manifest = results.read(store, args.key)
        if args.candidates:
            manifest = manifest["candidates"]
        else:
            del manifest["candidates"]
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
    finally:
        store.close()


def cmd_artifacts(args):
    store = open_store(args)
    run_dir = os.path.join(store.state_dir, "runs", args.run_id)
    if not store.get_run(args.run_id) or not os.path.isdir(run_dir):
        print(f"no such run: {args.run_id}", file=sys.stderr)
        sys.exit(1)
    for root, dirs, files in os.walk(run_dir):
        for name in sorted(files):
            path = os.path.join(root, name)
            rel = os.path.relpath(path, run_dir)
            if rel.startswith("artifacts" + os.sep):
                from .board import artifact_path

                try:
                    artifact_path(store.state_dir, args.run_id, rel, store=store)
                except (ValueError, OSError, RuntimeError):
                    continue
            size = os.path.getsize(path)
            print(f"{rel}  ({size} bytes)")


def cmd_guide(args):
    store = open_store(args)
    run = store.get_run(args.run_id)
    if run is None:
        print(f"no such run: {args.run_id}", file=sys.stderr)
        sys.exit(1)
    from .submission import guide

    try:
        gid = guide(store, args.run_id, args.note, args.task)
    finally:
        store.close()
    print(
        f"guidance #{gid} recorded; the owner will acknowledge it on the next"
        " attempt and recheck affected work"
    )


def cmd_halt(args):
    from .controller import halt_run

    store = open_store(args)
    try:
        halt_run(store, args.run_id, args.task)
        print(
            f"halt requested for {args.run_id}; in-flight calls will be"
            " accounted for and never merged"
        )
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


def cmd_keys(args):
    if args.keys_cmd == "list":
        for item in cloud.catalog():
            print(
                item["id"], ", ".join(item["available"]) or "no key", item["env"], item["service"]
            )
        return
    if not args.provider:
        raise ValueError("Choose --provider")
    import getpass

    if not sys.stdin.isatty():
        raise ValueError("Run keys set in a terminal")
    cloud.save_key(args.provider, getpass.getpass("API key: "), args.replace)
    print("Saved to Keychain")


def cmd_workers(args):
    store = open_store(args)
    if args.workers_cmd == "list":
        for w in store.list_workers():
            cost = w["est_cost_per_call"]
            cost_s = "unknown" if cost is None else f"${cost}"
            print(
                f"{w['id']:<24} {w['kind']:<8} tier={w['tier']}"
                f" enabled={bool(w['enabled'])} cost/call={cost_s}"
                f" model={w['model'] or ''} endpoint={w['endpoint'] or ''}"
            )
        return
    if args.workers_cmd == "add":
        if args.provider:
            if args.endpoint or args.cost is not None or args.kind != "openai":
                raise ValueError("Provider endpoints are fixed and costs are unknown")
            cloud.register(
                store, args.id, args.provider, args.source, args.model, args.tier, not args.disabled
            )
            print(f"worker {args.id} registered")
            return
        caps = args.capabilities.split(",") if args.capabilities else []
        store.upsert_worker(
            args.id,
            args.kind,
            args.name or args.id,
            endpoint=args.endpoint,
            model=args.model,
            cmd_template=args.cmd_template,
            tier=args.tier,
            enabled=not args.disabled,
            capabilities=caps,
            est_cost_per_call=args.cost,
        )
        print(f"worker {args.id} registered")
        return
    if args.workers_cmd == "discover":
        if args.provider:
            print(json.dumps(cloud.discover(args.provider, args.source), indent=2))
            return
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
        if row["provider"] and not args.allow_cloud:
            raise ValueError("Use --allow-cloud to authorize a potentially billable test")
        try:
            worker = worker_from_row(row)
        except ValueError as exc:
            print(f"worker {args.id} cannot be instantiated: {exc}", file=sys.stderr)
            sys.exit(1)
        if os.name == "posix" and not row["provider"] and row["kind"] == "openai":
            from .admission import Capacity
            from functools import partial

            result = worker.test(slot=partial(Capacity().lease, worker.endpoint))
        else:
            result = worker.test()
        if row["provider"]:
            result["cost_usd"] = None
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
    p = argparse.ArgumentParser(prog="myrmia", description=__doc__)
    p.add_argument(
        "--state-dir", default=None, help=f"state directory (default: {default_state_dir()})"
    )
    sub = p.add_subparsers(dest="command", required=True)

    jev = sub.add_parser("openjev", help="check or prepare the local decision model")
    jev.add_argument("action", choices=("status", "install"), default="status", nargs="?")
    jev.set_defaults(func=cmd_openjev)
    find = sub.add_parser("find", help="scan whole files for a literal without a model")
    find.add_argument("query")
    find.add_argument("input", nargs="+")
    find.add_argument("--value", action="store_true", help="extract text following a unique marker")
    find.add_argument(
        "--until", default="\n", help="required closing delimiter for --value (default newline)"
    )
    find.set_defaults(func=cmd_find)
    trace = sub.add_parser("trace", help="list local submissions or print a private trace")
    trace.add_argument("key", nargs="?")
    trace.set_defaults(func=cmd_trace)
    ask = sub.add_parser("ask", help="print the reviewed answer to one prompt")
    ask.add_argument("prompt")
    chat = sub.add_parser("chat-server", help="serve non-streaming chat completions locally")
    chat.add_argument("--port", type=int, default=8378)
    for command in (ask, chat):
        command.add_argument("--worker")
        command.add_argument("--max-calls", type=int, default=16)
        command.add_argument("--deadline", default="10m")
        command.add_argument("--no-plan", action="store_true")
        command.add_argument("--allow-cloud", action="store_true")
    chat.set_defaults(func=cmd_chat)
    ask.add_argument(
        "--project-tokenizer",
        choices=["llama.cpp"],
        help="Measure text project exchanges on a local llama-server with --sole-model",
    )
    ask.add_argument("--project", help="Archive a directory for bounded project reading")
    ask.add_argument(
        "--sole-model",
        action="store_true",
        help="Require the selected worker and matching response model IDs",
    )
    ask.add_argument("--input", action="append", default=[])
    ask.add_argument("--format", choices=["auto", "text", "html"], default="auto")
    ask.add_argument("--check")
    ask.add_argument(
        "--queue", action="store_true", help="Plan and print the Run ID before execution"
    )
    ask.add_argument(
        "--confirm-delivery",
        action="store_true",
        help="Pause queued local sole-model intake for one delivery choice",
    )
    ask.set_defaults(func=cmd_ask)
    wait = sub.add_parser("wait", help="Drive a queued run under its existing limits")
    wait.add_argument("run_id")
    wait.set_defaults(func=cmd_wait)
    resume = sub.add_parser(
        "resume", help="Explicitly grant additional calls with a fresh deadline"
    )
    resume.add_argument("run_id")
    calls = resume.add_mutually_exclusive_group(required=True)
    calls.add_argument(
        "--additional-calls",
        type=int,
        help="Calls available from now, replacing any unused allowance",
    )
    calls.add_argument("--unlimited", action="store_true", help="Remove the call ceiling")
    expiry = resume.add_mutually_exclusive_group(required=True)
    expiry.add_argument("--deadline")
    expiry.add_argument("--untimed", action="store_true", help="Remove the deadline")
    resume.add_argument(
        "--preview",
        action="store_true",
        help="Show proposed limits without continuing or granting permission",
    )
    resume.add_argument("--note", default="")
    resume.add_argument("--allow-cloud", action="store_true")
    resume.set_defaults(func=cmd_resume)
    reply = sub.add_parser("respond", help="Answer a pending question without renewing limits")
    reply.add_argument("run_id")
    reply.add_argument("question")
    reply.add_argument("reply")
    disposition = reply.add_mutually_exclusive_group()
    disposition.add_argument("--deny", action="store_true", help="Decline and stop")
    disposition.add_argument(
        "--approve",
        dest="decision",
        action="store_const",
        const="approve",
        help="Consent to the proposed step. REPLY is a local audit reason.",
    )
    disposition.add_argument(
        "--revise",
        dest="decision",
        action="store_const",
        const="revise",
        help="Apply REPLY as revised instructions for this assignment.",
    )
    disposition.add_argument(
        "--delivery",
        dest="decision",
        action="store_const",
        const="delivery",
        help="Choose paths as a JSON array for a pending submission",
    )
    reply.set_defaults(func=cmd_respond)

    sp = sub.add_parser("submit", help="submit a job")
    sp.add_argument("goal")
    sp.add_argument("--input", action="append", default=[])
    sp.add_argument("--check", default=None, help="natural-language acceptance check")
    sp.add_argument("--check-cmd", default=None, help="shell check; exit 0 passes")
    sp.add_argument("--worker", default=None, help="pin to an eligible worker ID")
    budget = sp.add_mutually_exclusive_group()
    budget.add_argument("--cloud-budget", type=float, default=0.0)
    budget.add_argument(
        "--allow-cloud",
        action="store_true",
        help="share inputs with the selected provider and authorize billing without a dollar cap",
    )
    limits = sp.add_mutually_exclusive_group()
    limits.add_argument("--max-calls", type=int, default=8)
    limits.add_argument("--unlimited-calls", dest="max_calls", action="store_const", const=None)
    sp.add_argument("--deadline", default=None, help="e.g. 10m, 90s, 1h")
    sp.add_argument("--plan", default=None, help="JSON task-tree plan file")
    sp.add_argument("--wait", action="store_true", help="run to completion inline")
    sp.add_argument(
        "--timeout", type=float, default=None, help="Optional limit in seconds when waiting"
    )
    sp.set_defaults(func=cmd_submit)

    stp = sub.add_parser("status", help="show runs or run detail")
    stp.add_argument("run_id", nargs="?")
    stp.set_defaults(func=cmd_status)

    rp = sub.add_parser("results", help="show recorded targets and the current root publication")
    rp.add_argument("key", help="submission or linked run ID")
    rp.add_argument("--candidates", action="store_true", help="list saved root versions separately")
    rp.set_defaults(func=cmd_results)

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
    hp.add_argument("--task")
    hp.set_defaults(func=cmd_halt)

    svp = sub.add_parser("serve", help="run the board + controller")
    svp.add_argument("--host", default="127.0.0.1")
    svp.add_argument("--port", type=int, default=8377)
    svp.set_defaults(func=cmd_serve)

    wp = sub.add_parser("workers", help="manage the worker registry")
    wp.add_argument("workers_cmd", choices=["list", "add", "discover", "test", "enable"])
    kp = sub.add_parser("keys", help="list credential sources or save to macOS Keychain")
    kp.add_argument("keys_cmd", choices=["list", "set"])
    kp.add_argument("--provider", choices=cloud.PROVIDERS)
    kp.add_argument("--replace", action="store_true")
    kp.set_defaults(func=cmd_keys)
    wp.add_argument("--provider", choices=cloud.PROVIDERS)
    wp.add_argument("--source", choices=cloud.SOURCES, default="existing")
    wp.add_argument(
        "--allow-cloud", action="store_true", help="authorize a potentially billable test"
    )
    wp.add_argument("--id", default=None)
    wp.add_argument("--kind", default="openai", choices=["openai", "cli", "scripted"])
    wp.add_argument("--name", default=None)
    wp.add_argument("--endpoint", default=None)
    wp.add_argument("--model", default=None)
    wp.add_argument("--cmd-template", default=None)
    wp.add_argument("--tier", type=int, default=3)
    wp.add_argument(
        "--cost", type=float, default=None, help="estimated cash cost per call; omit for unknown"
    )
    wp.add_argument("--capabilities", default=None)
    wp.add_argument("--disabled", action="store_true")
    wp.set_defaults(func=cmd_workers)

    dp = sub.add_parser("demo", help="run a bundled end-to-end demo")
    dp.add_argument("scenario", nargs="?", default="feedback", choices=["feedback", "merge-csv"])
    dp.add_argument("--max-calls", type=int)
    dp.add_argument(
        "--workers",
        default="scripted",
        choices=["scripted", "lmstudio", "ollama", "auto"],
        help="scripted | lmstudio | ollama | auto",
    )
    dp.add_argument("--wait", action="store_true", default=True)
    dp.set_defaults(func=cmd_demo)

    return p


def main(argv=None):
    from . import demo  # noqa: F401  registers built-in scripted responders

    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        if sid := getattr(exc, "submission_id", None):
            raise SystemExit(f"{exc}\nSubmission {sid}") from exc
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
