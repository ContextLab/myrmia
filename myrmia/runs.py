"""Run creation and user controls shared by board and CLI processes."""

import os
import shutil
import time
import tempfile
from pathlib import Path

from . import artifacts, documents
from . import store as st


def parse_duration(s):
    """Parse '10m', '90s', '1h', or plain seconds into seconds."""
    if s is None:
        return None
    s = str(s).strip().lower()
    if not s:
        return None
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    total = 0.0
    num = ""
    for ch in s:
        if ch.isdigit() or ch == ".":
            num += ch
        elif ch in units:
            total += float(num or 0) * units[ch]
            num = ""
        else:
            raise ValueError(f"cannot parse duration: {s!r}")
    if num:
        total += float(num)  # trailing bare number = seconds
    if total <= 0:
        raise ValueError("Deadline must be positive")
    return total


def copy_inputs(inputs, workspace):
    """Copy input files into a task workspace."""
    if not inputs:
        return
    os.makedirs(workspace, exist_ok=True)
    for path in inputs:
        src = os.path.abspath(path)
        if not os.path.isfile(src):
            raise FileNotFoundError(f"input not found: {path}")
        dst = os.path.join(workspace, os.path.basename(src))
        if os.path.abspath(dst) != src:
            shutil.copyfile(src, dst)


def validate_plan(plan):
    """Check external plans before they reach the scheduler."""
    if not isinstance(plan, dict) or not isinstance(plan.get("tasks", []), list):
        raise ValueError("Supply a task plan object with a tasks list")
    specs = list(plan.get("tasks", []))
    if "root" in plan:
        specs.append(plan["root"])
    if not specs:
        raise ValueError("Supply a nonempty plan")
    names = set()
    for spec in specs:
        _validate_node(spec)
        name = spec.get("id") or spec.get("title")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Every planned task needs an id or title")
        artifacts.component(name)
        children = spec.get("children", [])
        if not isinstance(children, list) or not all(isinstance(c, str) for c in children):
            raise ValueError("Supply a list of child IDs")
        identifiers = {name.casefold()}
        if spec.get("repair") is not None:
            repair = spec["repair"]
            if (
                not isinstance(repair, dict)
                or not repair.get("title")
                or set(repair) - {"title", "goal", "worker", "expected", "check", "check_cmd"}
            ):
                raise ValueError("Supply a repair title, goal and optional worker and check")
            _validate_node(repair)
            identifiers.add(name.casefold() + "-repair")
        if identifiers & names:
            raise ValueError("Duplicate task ID or reserved repair ID")
        names.update(identifiers)


def _validate_node(spec):
    if not isinstance(spec, dict) or not spec.get("goal"):
        raise ValueError("Each task requires a goal")
    if {
        "document",
        "digest",
        "originals",
        "window",
        "source_notes",
        "reply_name",
        "paged",
    } & spec.keys():
        raise ValueError("Document dependencies are generated internally")
    for key in ("goal", "title", "worker", "check", "check_cmd"):
        value = spec.get(key)
        if key in spec and (not isinstance(value, str) or not value.strip()):
            raise ValueError(f"Supply nonempty text for {key}")
    paths = spec.get("inputs", [])
    if not isinstance(paths, (list, tuple)) or not all(
        isinstance(path, (str, os.PathLike)) for path in paths
    ):
        raise ValueError("Supply a list of input paths")
    expected = spec.get("expected")
    if expected is None:
        return
    if (
        not isinstance(expected, dict)
        or not isinstance(expected.get("content"), str)
        or not isinstance(expected.get("name"), str)
    ):
        raise ValueError("Supply name and content for the exact check")
    name = artifacts.component(expected["name"])
    if name.startswith((".", "child-")) or any(
        Path(path).name.casefold() == name.casefold() for path in paths
    ):
        raise ValueError("Choose a distinct, non-reserved output name")


def create_planned_tree(store, run_id, plan, run_dir):
    """Create a task tree from a plan dict.

    plan = {"root": {id?, title, goal, check_cmd?, worker?, children?},
            "tasks": [{id?, title, goal, check_cmd?, worker?, inputs?, tier?}]}
    """
    tasks_spec = {t.get("id") or t["title"]: t for t in plan.get("tasks", [])}
    if len(tasks_spec) != len(plan.get("tasks", [])):
        raise ValueError("Duplicate task ID")
    created = {}

    def make(spec, parent_id):
        tid = artifacts.component(spec.get("id") or spec["title"])
        ws = os.path.join(run_dir, "tasks", tid)
        os.makedirs(ws, exist_ok=True)
        copy_inputs(spec.get("inputs"), ws)
        task_id = store.create_task(
            run_id,
            spec.get("title", tid),
            spec["goal"],
            parent_id=parent_id,
            check_spec=spec.get("check"),
            check_cmd=spec.get("check_cmd"),
            worker_id=spec.get("worker"),
            tier=spec.get("tier"),
            task_id=f"{run_id}:{tid}",
            workspace=ws,
            repair_spec=spec.get("repair"),
            expected=spec.get("expected"),
            document=spec.get("document"),
            paged=spec.get("paged"),
            source_notes=spec.get("source_notes"),
            window=spec.get("window"),
            reply_name=spec.get("reply_name"),
            digest=f"{run_id}:{spec['digest']}" if spec.get("digest") else None,
        )
        artifacts.save_inputs(store, run_id, task_id, spec.get("originals", spec.get("inputs")))
        if spec.get("paged") and not parent_id:
            from . import pages

            pages.ingest(store, run_id, Path(run_dir, "inputs", task_id), spec["originals"])
        created[tid] = task_id
        return task_id

    root_spec = plan.get("root")
    if root_spec:

        def visit(spec, parent):
            name = spec.get("id") or spec["title"]
            if name in created:
                raise ValueError(f"Repeated child task: {name}")
            tid = make(spec, parent)
            for cid in spec.get("children", []):
                if cid not in tasks_spec:
                    raise ValueError(f"Unknown child task: {cid}")
                visit(tasks_spec[cid], tid)

        visit(root_spec, None)
        if set(tasks_spec) - created.keys():
            raise ValueError("Plan contains unreachable tasks")
    else:
        for spec in plan.get("tasks", []):
            parent = spec.get("parent")
            parent_tid = created[parent] if parent else None
            make(spec, parent_tid)


def create_run_tree(
    store,
    goal,
    check_spec=None,
    check_cmd=None,
    cloud_budget=0.0,
    max_calls=8,
    deadline_s=None,
    inputs=None,
    plan=None,
    run_id=None,
    worker_id=None,
    title=None,
):
    """Only expose a run to the scheduler once its entire tree is ready."""
    rid = artifacts.component(run_id or st.new_id("run"))
    # Explicit CLI plans and command checks own their input and workspace semantics.
    worker = (
        store.get_worker(worker_id) if inputs and worker_id and not plan and not check_cmd else None
    )
    if worker and worker["kind"] == "openai" and (not worker["provider"] or cloud_budget is None):
        with tempfile.TemporaryDirectory() as chunks:
            try:
                plan, inputs = documents.attach(
                    None, inputs, worker, goal, check_spec, chunks, title, max_calls
                )
            except UnicodeDecodeError:
                # Preserve existing handling of binary CLI inputs.
                plan = None
            if plan:
                return create_run_tree(
                    store,
                    goal,
                    check_spec=check_spec,
                    cloud_budget=cloud_budget,
                    max_calls=max_calls,
                    deadline_s=deadline_s,
                    plan=plan,
                    worker_id=worker_id,
                    title=title,
                    run_id=rid,
                )
    with store.atomic():
        store.create_run(
            goal,
            check_spec=check_spec,
            check_cmd=check_cmd,
            cloud_budget=cloud_budget,
            max_calls=max_calls,
            deadline_s=deadline_s,
            run_id=rid,
            title=title,
        )
        run_dir = Path(store.state_dir, "runs", rid)
        run_dir.mkdir(parents=True)
        try:
            if plan:
                if plan.get("root"):
                    root = {
                        "check": check_spec,
                        "check_cmd": check_cmd,
                        "worker": worker_id,
                        "inputs": inputs,
                        **plan["root"],
                    }
                    plan = {**plan, "root": root}
                create_planned_tree(store, rid, plan, str(run_dir))
                if not store.get_run(rid)["root_task_id"]:
                    raise ValueError("Plan must have a root")
            else:
                ws = str(run_dir / "tasks" / "root")
                os.makedirs(ws)
                copy_inputs(inputs, ws)
                tid = store.create_task(
                    rid,
                    title or "Root task",
                    goal,
                    check_spec=check_spec,
                    check_cmd=check_cmd,
                    worker_id=worker_id,
                    workspace=ws,
                )
                artifacts.save_inputs(store, rid, tid, inputs)
        except Exception:
            shutil.rmtree(run_dir)
            raise
    return rid


def halt_run(store, run_id, task_id=None):
    """Close the selected branch atomically, including across CLI processes."""
    with store.atomic():
        run = store.get_run(run_id)
        if not run:
            raise KeyError(run_id)
        if run["status"] != st.RUN_ACTIVE:
            raise ValueError("Run is already closed")
        tasks = {t["id"]: t for t in store.list_tasks(run_id=run_id)}
        if task_id and task_id not in tasks:
            raise KeyError(task_id)
        if not task_id or task_id == run["root_task_id"]:
            store.set_run_status(run_id, st.RUN_HALTED, "Halted by user")
            branch = set(tasks)
        else:
            if tasks[task_id]["status"] in st.TERMINAL_TASK:
                raise ValueError("Task is already closed")
            branch = {task_id}
            for task in tasks.values():
                if task["parent_id"] in branch:
                    branch.add(task["id"])
        for tid in branch:
            if tasks[tid]["status"] not in st.TERMINAL_TASK:
                store.set_task_status(tid, st.TASK_HALTED, "Halted by user")
        store.log_event(run_id, task_id, "halt", {"run_id": run_id})


def poll_until_settled(store, run_id, timeout=3600, poll_interval=0.05):
    """Wait (without driving) until a run leaves the active state."""
    started = time.time()
    while True:
        run = store.get_run(run_id)
        if run is None:
            raise KeyError(f"no such run: {run_id}")
        if run["status"] != st.RUN_ACTIVE:
            return run
        if timeout and time.time() - started > timeout:
            return store.get_run(run_id)
        time.sleep(poll_interval)
