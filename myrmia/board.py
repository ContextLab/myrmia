"""Loopback-only HTTP board. All writes go through the shared store/controller."""

import hashlib
import json
import logging
import re
import tempfile
import threading
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

from . import (
    resources,
    allocation,
    delivery_scope,
    catalog,
    cloud,
    documents,
    downloads,
    exact,
    freight,
    library,
    pages,
    openjev,
    planning,
    submission,
    project,
    review,
    servers,
)
from .artifacts import component
from .controller import parse_duration
from .demo import submit_demo, submit_feedback
from .reading import READERS, legacy_summary, submit_reading, unpack
from .store import new_id
from .workers import discover_models, probe_registered, worker_from_row
from .workers.openai_compat import local_chat_model

STATIC = Path(__file__).parent / "static"
TYPES = {
    ".html": "text/html",
    ".css": "text/css",
    ".js": "text/javascript",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
}
LOCAL = {"localhost", "127.0.0.1"}
# Keep assets paired with the running API until restart, even during live edits.
UI_ASSETS = {
    name: (STATIC / name).read_bytes()
    for name in (
        "complete.html",
        "complete.js",
        "complete.css",
        "app.js",
        "call_history.js",
        "walkthrough.js",
        "tree.js",
        "models.js",
        "views.js",
        "markdown-it.min.js",
        "style.css",
        "index.html",
    )
}
UI_REVISION = hashlib.sha256(b"".join(UI_ASSETS.values())).hexdigest()[:16]


def local_endpoint(value):
    url = urlsplit(value)
    if (
        url.scheme != "http"
        or url.hostname not in LOCAL
        or not url.port
        or url.username
        or url.password
        or url.path.rstrip("/") != "/v1"
        or url.query
        or url.fragment
    ):
        raise ValueError("Use a local endpoint such as http://127.0.0.1:1234/v1")
    return f"http://127.0.0.1:{url.port}/v1"


def local_worker(row):
    if (
        not local_chat_model(row["model"])
        or row["kind"] != "openai"
        or row["est_cost_per_call"] != 0
    ):
        return False
    try:
        local_endpoint(
            row["endpoint"] or ("" if row.get("provider") else resources.DEFAULT_ENDPOINT)
        )
        return True
    except ValueError:
        return False


def selected_worker(controller, body):
    worker = controller.store.get_worker(body["worker"])
    # Only the command-line enqueue adapter supplies this budget. Board
    # request fields cannot opt into CLI worker registration rules.
    cli = hasattr(controller, "cli_budget") and worker and worker["kind"] == "openai"
    if (
        not worker
        or not worker["enabled"]
        or not (cli or local_worker(worker) or worker["provider"])
    ):
        raise ValueError("Choose an enabled local worker or cloud model")
    remote = bool(worker["provider"])
    if remote and body.get("allow_cloud") is not True:
        raise ValueError("Confirm provider billing and sharing this task with the cloud worker")
    return worker


def limits(body):
    calls = body.get("max_calls", 8)
    # HTML forms submit strings. JSON booleans and floats must never become budgets.
    if isinstance(calls, str) and calls.isdecimal():
        calls = int(calls)
    if calls is not None and type(calls) is not int:
        raise ValueError("Enter a whole number of calls or select unlimited.")
    raw = body.get("deadline", "10m")
    duration = parse_duration(raw)
    if (calls is not None and calls < 1) or (raw is not None and not duration):
        raise ValueError("Enter positive limits or select unlimited.")
    return calls, duration


def needs_write(body, files, name, options=None):
    if name or body.get("mode") in ("exact", "page"):
        return False
    session = submission.current.get()
    if delivery_scope.held(session):
        return False
    if session and session.events("file_set"):
        return True
    kind, *_ = allocation.outputs(body["goal"], files, body.get("instructions"), body.get("check"))
    write = kind == "artifact"
    if write and files and _context(body, options).get("accounting"):
        raise ValueError(
            "Unmet requirement: paged document answers cannot perform a workspace write. Name a single output or use ordinary document reading."
        )
    return write


def check_assignments(parts, files):
    for part in parts or ():
        if isinstance(part, dict) and isinstance(part.get("goal"), str):
            session = submission.current.get()
            delivery_scope.check_handoff(session, part["goal"], part.get("check"))
            if session and session.events("file_set"):
                allocation.check_group_fields(
                    allocation.targets(session), part["goal"], part.get("check")
                )
            if not files:
                project.child_selection(files, None, part)
            kind, output, name, _ = allocation.outputs(part["goal"], files, check=part.get("check"))
            if kind == "binary":
                raise ValueError(f"Unmet requirement: {output}. Supply a readable text source.")
            page = any(
                resources.page_request(field) for field in (part["goal"], part.get("check") or "")
            )
            if kind == "artifact" or page:
                requested = name or ("HTML page" if page else output)
                raise ValueError(
                    f"Unmet requirement: subtask requests {requested}. Use a text handoff or submit a separate job for that deliverable."
                )


def output_name(body, files):
    """Resolve the primary output before pricing a draft, preview or accepted job."""
    goal = body["goal"]
    if not isinstance(goal, str):
        raise ValueError("Enter a goal")
    session = submission.current.get()
    grouped = session and session.events("file_set")
    kind, output, name, required = allocation.root_outputs(
        session,
        goal,
        files,
        body.get("instructions"),
        None if body.get("mode") == "exact" else body.get("check"),
    )
    if kind == "binary":
        raise ValueError(f"Unmet requirement: {output}. Supply a readable text source.")
    check_assignments(body.get("subtasks"), files)
    if delivery_scope.held(session):
        if session.request["options"].get("draft_id"):
            delivery_scope.check_handoff(session, body.get("instructions"), body.get("check"))
        name = "response.txt"
    if grouped:
        if required != ["named file"] or any(
            resources.page_request(v or "")
            for v in (goal, body.get("instructions"), body.get("check"))
        ):
            raise ValueError("Unmet requirement: changed file set or unsupported output.")
        return None
    if problem := allocation.patch_conflict(required):
        raise ValueError(problem)
    if extra := body.get("instructions"):
        goal += "\n\n" + extra
    if body.get("mode") == "exact":
        if any(item in allocation.UNSUPPORTED for item in required):
            raise ValueError("Unmet requirement: exact text cannot deliver the requested artifact.")
        allocation.check_source_output(
            (body["goal"], body.get("instructions")), files, body["filename"].strip(), required
        )
        if name and name != body["filename"].strip():
            raise ValueError("Requested output filename differs from the exact check")
        exact_name = body["filename"].strip()
        allocation.validate_destinations([exact_name])
        project.validate_paths([exact_name, *(f["path"] for f in files)])
        return None
    if not delivery_scope.held(session) and (
        body.get("mode") == "page"
        or resources.page_request(goal)
        or resources.page_request(body.get("check") or "")
        or resources.html_output(name)
    ):
        allocation.check_page_outputs(name, required)
        if not resources.html_output(name):
            # Apply the same collision check to implicit and explicit names.
            name = "index.html"
    else:
        for item in required:
            if item in allocation.UNSUPPORTED:
                raise ValueError(
                    f"Unmet requirement: {item} cannot be delivered by this workspace."
                )
    if not name and "patch" in required:
        name = "changes.patch"
    plain = re.search(
        r"(?i)\b(?:(?:in|as|return|output|give me) (?:plain[- ])?text|text[- ]only|"
        r"plain[- ]text (?:answer|reply|response)|(?:answer|respond|reply) directly)\b",
        goal + "\n" + (body.get("check") or ""),
    )
    if not name and ((kind == "text" and body.get("files")) or (plain and not required)):
        name = "response.txt"
    if name:
        allocation.check_source_output(
            (body["goal"], body.get("instructions"), body.get("check")), files, name, required
        )
        name = component(name)
        try:
            project.validate_paths([name, *(f["path"] for f in files)])
        except ValueError as exc:
            raise ValueError("Choose a distinct, supported text output filename") from exc
        if name.startswith("child-") or not name.lower().endswith(
            (
                ".txt",
                ".md",
                ".patch",
                ".diff",
                ".csv",
                ".json",
                ".py",
                ".html",
                ".htm",
                ".css",
                ".js",
                ".xml",
                ".tsv",
            )
        ):
            raise ValueError("Choose a distinct, supported text output filename")
    return name


def submit(
    controller,
    body,
    preview=False,
    *,
    options=None,
    scripted=False,
    reply_name=None,
    automatic_parts=False,
):
    if {"check_cmd", "plan", "inputs"} & body.keys():
        raise ValueError("Local paths, plans and shell checks require the CLI")
    goal, check = body["goal"].strip(), body["check"].strip()
    # Keep generated integration advice on the parent. Explicit instructions
    # from the board remain part of the reader's question, even if identical.
    reader_goal = goal if automatic_parts else None
    instructions = body.get("instructions", "").strip()
    if goal and instructions:
        goal += "\n\n" + instructions
    plan = None
    if body.get("mode") == "exact":
        name = component(body["filename"].strip())
        if name.startswith((".", "child-")) or any(
            f["name"].casefold() == name.casefold() for f in body.get("files", [])
        ):
            raise ValueError(
                "Use a distinct output filename without a leading dot or child- prefix"
            )
        plan = {
            "root": {
                "id": "root",
                "goal": goal,
                "title": body.get("title") or "Task",
                "expected": {"name": name, "content": body["check"]},
            }
        }
        check = f"Match the expected text in {name}"
    if scripted:
        worker = controller.store.get_worker(body["worker"])
        if not worker or not worker["enabled"] or worker["kind"] != "scripted":
            raise ValueError("Choose an enabled scripted worker")
    else:
        worker = selected_worker(controller, body)
    calls, deadline = limits(body)
    if options is None and body.get("paged") and body.get("files"):
        options = documents.DocumentOptions(
            evidence_fraction=float(body.get("evidence_percent") or 60) / 100,
            context=int(body["active_context"]) if body.get("active_context") else None,
            tokenizer=body.get("accounting") or "bytes",
        )
    if not goal or not check:
        raise ValueError("Enter a goal and acceptance check")
    if body.get("mode") == "page":
        if scripted or reply_name or preview or body.get("files") or body.get("subtasks"):
            raise ValueError(
                "Planned HTML pages need a chat worker, no files and no manual subtasks"
            )
        if calls is not None and calls < resources.planned_page():
            raise ValueError("Allow at least 12 calls to plan, build and review an HTML page")
        with controller.store.atomic():
            plan = {
                "root": {
                    "id": "root",
                    "goal": goal,
                    "title": body.get("title") or "Page",
                    "reply_name": output_name(body, []),
                }
            }
            result = start_run(controller, body, worker, goal, check, calls, deadline, plan, [])
            tid = controller.store.get_run(result["run_id"])["root_task_id"]
            controller.store.set_page_plan(tid, {"pending": True})
            return result
    with tempfile.TemporaryDirectory() as tmp:
        inputs = []
        session = submission.current.get()
        selected = project.selection(session, body) if session else None

        def restrict(paths, ids):
            if not ids:
                return paths
            names = {session.files[i]["path"] for i in ids}
            return [path for path in paths if Path(path).name in names]

        if sum(len(file["content"].encode()) for file in body.get("files", [])) > 12_000_000:
            raise ValueError("Choose up to 12 MB of text documents.")
        for file in body.get("files", []):
            path = Path(tmp, component(file["name"]))
            if path.exists():
                raise ValueError("Duplicate file name")
            if "\0" in file["content"] or file["content"].startswith("%PDF-"):
                raise ValueError("Convert this document to plain text first.")
            path.write_bytes(file["content"].encode("utf-8"))
            inputs.append(str(path))
        inputs = restrict(inputs, selected)
        narrowed = False
        subtasks = body.get("subtasks", [])
        if not isinstance(subtasks, list) or len(subtasks) > 12:
            raise ValueError("Provide up to 12 subtasks")
        if subtasks:
            # Built-in web roles quote the original page brief as context.
            # Their own assignments are text specifications for the developer.
            if session and not (
                session.request["origin"] == "ask" and resources.html_output(reply_name)
            ):
                check_assignments(subtasks, session.files)
            minimum = resources.minimum(parts=len(subtasks), exact=bool(plan))
            if not preview and calls is not None and calls < minimum:
                raise ValueError(f"Allow at least {minimum} calls for all tasks and checks")
            if not plan:
                plan = {"root": {"id": "root", "goal": goal, "title": body.get("title") or "Task"}}
            children = []
            for n, part in enumerate(subtasks, 1):
                # Only accept text from the browser. Pin all children to the authorized worker.
                if (
                    not isinstance(part, dict)
                    or set(part) != {"goal", "check"}
                    or not all(isinstance(v, str) for v in part.values())
                ):
                    raise ValueError("Each subtask needs a goal and a check")
                objective, criterion = part["goal"].strip(), part["check"].strip()
                if not objective or not criterion:
                    raise ValueError("Enter a goal and acceptance check for each subtask")
                child_inputs = inputs
                if session and session.files:
                    subset = project.child_selection(session.files, selected, part)
                    child_inputs = restrict(inputs, subset)
                    narrowed |= child_inputs != inputs
                children.append(
                    dict(
                        id=f"part-{n}",
                        title=objective[:80],
                        goal=objective,
                        check=criterion,
                        worker=worker["id"],
                        inputs=child_inputs,
                    )
                )
            plan["tasks"] = children
            plan["root"]["children"] = [part["id"] for part in children]
        if (
            not reply_name
            and not scripted
            and body.get("mode") != "exact"
            and resources.page_request(goal)
        ):
            reply_name = "index.html"
        if reply_name:
            plan = plan or {
                "root": {"id": "root", "goal": goal, "title": body.get("title") or "Task"}
            }
            plan["root"]["reply_name"] = reply_name
        if reply_name or (plan and session and session.events("file_set")):
            for part in plan.get("tasks", []):
                part["reply_name"] = "response.txt"
        if preview or narrowed:
            tree = documents.build(
                inputs, worker, goal, check, None, options=options, reader_goal=reader_goal
            )
            if narrowed and tree:
                raise ValueError(
                    "A shared document digest cannot isolate child file selections. Use a project folder for independent selections."
                )
        if preview:
            if session:
                allocation.document_roles(session, tree["tasks"] if tree else [])
            estimate = documents.estimate(tree, len(subtasks), body.get("mode") == "exact")
            if resources.html_output(reply_name):
                estimate["minimum"] += 1
            return estimate
        if inputs and not narrowed:
            plan = plan or {
                "root": {"id": "root", "goal": goal, "title": body.get("title") or "Task"}
            }
            with tempfile.TemporaryDirectory(dir=tmp) as chunks:
                plan, inputs = documents.attach(
                    plan,
                    inputs,
                    worker,
                    goal,
                    check,
                    chunks,
                    body.get("title"),
                    calls,
                    options,
                    reader_goal=reader_goal,
                )
                return start_run(
                    controller, body, worker, goal, check, calls, deadline, plan, inputs
                )
        return start_run(controller, body, worker, goal, check, calls, deadline, plan, inputs)


def start_run(controller, body, worker, goal, check, calls, deadline, plan, inputs):
    remote = bool(worker["provider"])
    if session := submission.current.get():
        allocation.confirm(session, worker, plan)
        deadline = session.remaining()
    return {
        "run_id": controller.submit(
            goal,
            check_spec=check,
            worker_id=worker["id"],
            cloud_budget=None if remote else getattr(controller, "cli_budget", 0.0),
            inputs=inputs,
            plan=plan,
            title=body.get("title", "").strip() or "Task",
            max_calls=calls,
            deadline_s=deadline,
        )
    }


def feedback_run(store, worker, *, paced, max_calls=18):
    if worker is not None:
        row = store.get_worker(worker)
        if not row or not row["enabled"] or row["provider"] or not local_worker(row):
            raise ValueError("Choose an enabled local model for the feedback demo")
    return submit_feedback(store, paced=paced, worker=worker, max_calls=max_calls)


def _capture(session, body, files, directory=None):
    if directory is not None or body.get("project"):
        if files or body.get("mode") == "page":
            raise ValueError("Choose a single folder or text files")
        session.capture(
            project.directory(directory, session.store.state_dir)
            if directory is not None
            else project.uploaded(body["project"])
        )
        if not session.files:
            raise ValueError("Select a nonempty project")
    elif files:
        rows = []
        for file in files:
            name = component(file["name"])
            data = file["content"].encode()
            if b"\0" in data or data.startswith(b"%PDF-"):
                raise ValueError("Use UTF-8 text or select a project folder")
            rows.append((name, data))
        if sum(len(raw) for _, raw in rows) > 12_000_000:
            raise ValueError("Choose up to 12 MB of text documents.")
        session.capture(rows)
    if "confirm_delivery" not in session.request["options"]:
        allocation.record_targets(session)


def _context(body, options=None):
    if isinstance(options, documents.DocumentOptions):
        return dict(
            context=options.context,
            accounting=options.tokenizer if options.evidence_fraction else None,
        )
    if body.get("paged") and not body.get("project"):
        return dict(
            context=body.get("active_context"), accounting=body.get("accounting") or "bytes"
        )
    return {}


def draft(controller, body, *, directory=None):
    goal = body.get("goal")
    with submission.intake(
        controller.store,
        "draft",
        goal,
        worker=body.get("worker"),
        draft_id=body.get("draft_id"),
        mode=body.get("mode"),
        instructions=body.get("instructions"),
        subtasks=body.get("subtasks"),
        check=None if body.get("mode") == "exact" else body.get("check"),
        filename=body.get("filename") if body.get("mode") == "exact" else None,
        has_project=directory is not None or bool(body.get("project")),
        **_context(body),
    ) as session:
        # Older clients supplied only a flag or filenames to suppress advice.
        files = body.get("attachments", [])
        if (
            "attachments" not in body
            and body.get("files")
            and all(isinstance(f, dict) and "name" in f for f in body["files"])
        ):
            files = body["files"]
        _capture(session, body, files, directory)
        session.limits(*limits(body))
        row = selected_worker(controller, body)
        session.select(row, body.get("allow_cloud"), body.get("sole_model", False))
        allocation.select_group(session, row, documents=bool(files))
        session.inherit(body.get("draft_id"), True)
        readers = allocation.discovery(session)
        count = len(body.get("subtasks") or [])
        resolved = output_name(body, session.files)
        write = needs_write(body, session.files, resolved)
        page = resources.html_output(resolved)
        if files and body.get("mode") != "page":
            # The actual criterion can change in the editor. Price an initial
            # document tree before planning, then reprice the exact proposal.
            def preview_draft(fields):
                return submit(
                    controller,
                    dict(
                        body,
                        files=files,
                        check=body.get("check") or fields.get("check") or goal,
                        instructions=body.get("instructions", fields.get("instructions", "")),
                        filename=body.get("filename") or "answer.txt",
                        subtasks=body.get("subtasks", fields.get("subtasks")) or [],
                    ),
                    True,
                    reply_name=resolved,
                )

            estimate = preview_draft({})
            readers = estimate["sections"] + estimate["merges"]
            session.event("preview", estimate=estimate)
        if body.get("mode") == "page":
            # Three module pairs and one reserved repair pair in addition to the page plan.
            allocation.protect_plan(session, readers=1, parts=4, browser=True)
        else:
            allocation.protect_plan(
                session,
                readers=readers,
                write=write,
                parts=count,
                exact=body.get("mode") == "exact",
                browser=page,
            )
        if session.limit is not None and session.limit - session.used <= session.minimum:
            raise ValueError("Reserve at least one more call to draft before execution")
        advice = None
        if (
            not row["provider"]
            and row["endpoint"] in ("http://127.0.0.1:11434/v1", "http://127.0.0.1:1234/v1")
            and isinstance(goal, str)
            and 0 < len(goal.strip()) <= 16000
            and not body.get("sole_model")
            and not session.files
            and not body.get("files")
            and not body.get("skip_advice")
            and not allocation.samples(
                session.store, allocation.identity(row, session.store.service_slots, session)
            )
            and (session.limit is None or session.limit - session.used >= session.minimum + 2)
        ):
            label, score, attempted = openjev.assess(goal, install=not body.get("automatic"))
            if attempted:
                if not session.used:
                    session.charge()
                advice = "One writer" if openjev.direct(label, score) else "Let the planner decide"
        result = planning.draft(row, goal, page_name=resolved)
        if advice:
            if advice == "One writer":
                result["subtasks"] = []
            result["openjev"] = advice
        session.event("draft", fields=result)
        # Retain the observed proposal even if it cannot be accepted unchanged.
        if body.get("mode") != "page":
            try:
                proposal = dict(
                    body,
                    subtasks=body.get("subtasks", result["subtasks"]),
                    instructions=body.get("instructions", result.get("instructions")),
                    check=body.get("check") or result.get("check"),
                )
                resolved = output_name(proposal, session.files)
                write = needs_write(proposal, session.files, resolved)
                page = resources.html_output(resolved)
                if session.request["options"].get("has_project"):
                    readers = allocation.discovery(
                        session, proposal=proposal, parts=body.get("subtasks", result["subtasks"])
                    )
                    for part in body.get("subtasks", result["subtasks"]) or []:
                        project.child_selection(
                            session.files, project.selection(session, proposal), part
                        )
                if files:
                    revised = preview_draft(result)
                    readers = revised["sections"] + revised["merges"]
                    session.event("proposal_tree", estimate=revised)
            except ValueError as exc:
                session.event("proposal_unresolved", reason=str(exc))
                readers = None
        session.event(
            "proposal_cost",
            minimum=resources.planned_page()
            if body.get("mode") == "page"
            else resources.minimum(
                parts=count if "subtasks" in body else len(result["subtasks"]),
                write=write,
                readers=readers,
                exact=body.get("mode") == "exact",
                browser=page,
            )
            if readers is not None
            else None,
            used=session.used,
            limit=session.limit,
        )
        session.finish("draft")
        if body.get("trace"):
            result.update(submission_id=session.id, planning_calls=session.used)
            if body.get("show_cost"):
                result["readers"] = readers
                result["browser"] = page
                result["write"] = write
        return result


def observed_submit(controller, body, preview=False, *, directory=None, input_paths=(), **kwargs):
    store = controller.store
    with submission.intake(
        store,
        "preview" if preview else "submit",
        body.get("goal"),
        **({"cloud_budget": controller.cli_budget} if hasattr(controller, "cli_budget") else {}),
        has_project=directory is not None or bool(body.get("project")),
        **_context(body, kwargs.get("options")),
        **{
            k: body.get(k)
            for k in (
                "worker",
                "check",
                "instructions",
                "title",
                "subtasks",
                "draft_id",
                "filename",
                "mode",
                "max_calls",
                "deadline",
            )
        },
    ) as session:
        if input_paths:
            body = dict(
                body,
                files=[dict(name=k, content=v) for k, v in session.cli_files(input_paths).items()],
            )
        _capture(session, body, body.get("files"), directory)
        calls, seconds = limits(body)
        session.limits(calls, seconds)
        session.select(
            selected_worker(controller, body),
            body.get("allow_cloud"),
            body.get("sole_model", False),
        )
        allocation.select_group(
            session, selected_worker(controller, body), documents=bool(body.get("files"))
        )
        session.inherit(body.get("draft_id"), False)
        if calls is not None:
            calls -= session.used
            if body.get("draft_id"):
                minimum = (
                    resources.planned_page()
                    if body.get("mode") == "page"
                    else resources.minimum(
                        parts=len(body.get("subtasks") or []), exact=body.get("mode") == "exact"
                    )
                )
                if calls < minimum:
                    raise ValueError(
                        "Not enough calls after drafting. Start a separate request or simplify the plan."
                    )
            if calls < 1:
                raise ValueError("No calls remain after planning")
        data = dict(body, max_calls=calls, deadline=session.remaining())
        discovery = allocation.discovery(session)
        if not preview:
            allocation.contract(
                session,
                text_only=False,
                instructions=body.get("instructions"),
                check=None if body.get("mode") == "exact" else body.get("check"),
            )
        if body.get("mode") != "page":
            kwargs["reply_name"] = output_name(body, session.files)
        write = needs_write(body, session.files, kwargs.get("reply_name"), kwargs.get("options"))
        if not preview and body.get("mode") != "page":
            if write:
                session.event(
                    "write_required", reason="workspace output requires a tool continuation"
                )
            if discovery:
                session.event("discovery", reason="source ranges absent from initial handoff")
            estimate = submit(controller, data, True, **kwargs)
            allocation.decide(
                session,
                selected_worker(controller, body),
                readers=estimate["sections"] + estimate["merges"] + discovery,
                write=write,
                parts=len(body.get("subtasks") or []),
                exact=body.get("mode") == "exact",
                manual=True,
                browser=estimate["minimum"]
                > resources.minimum(
                    readers=estimate["sections"] + estimate["merges"],
                    parts=len(body.get("subtasks") or []),
                    exact=body.get("mode") == "exact",
                ),
            )
        if not preview and body.get("mode") == "page":
            session.event(
                "page_reservation", minimum=resources.planned_page(), available_calls=calls
            )
        if preview:
            result = submit(controller, data, True, **kwargs)
            result["minimum"] += session.used + discovery + int(write)
            session.event("preview", estimate=result)
            session.finish("preview")
        else:
            with store.atomic():
                if key := body.get("draft_id"):
                    prior = submission.load(store, key)
                    if prior.row["status"] not in ("draft", "draft_failed"):
                        raise ValueError("Draft already used")
                    prior.event("successor", id=session.id, origin="submit")
                    prior.finish("accepted")
                result = submit(controller, data, **kwargs)
                session.finish("linked", result["run_id"])
        return result


def change(controller, path, body):
    store = controller.store
    if path == "/api/find":
        rid = body["run_id"]
        return exact.result_page(
            exact.run_matches(store, rid, body["query"]),
            body.get("skip", 0),
            source_locator(store.list_tasks(run_id=rid)),
        )
    if path in {"/api/download", "/api/reveal"}:
        rid, relative = body["run_id"], body["path"]
        if not store.get_run(rid) or Path(relative).parts[:1] not in [
            ("versions",),
            ("artifacts",),
        ]:
            raise ValueError("Select a saved result")
        source = artifact_path(store.state_dir, rid, relative, store=store)
        root = Path(store.state_dir, "runs", rid).resolve()
        if source != root / relative or not any(
            event["type"] in {"check", "test_requested", "artifact_published"}
            and relative in json.loads(event["detail"]).get("files", [])
            for event in store.list_events(rid, limit=-1)
        ):
            raise ValueError("Select a recorded result")
        converted = legacy_export(store, rid, source)
        if converted is not None:
            with tempfile.TemporaryDirectory() as tmp:
                readable = Path(tmp, source.name)
                readable.write_text(converted, encoding="utf-8")
                saved = downloads.handle(readable, reveal=False)
                if path == "/api/reveal":
                    return downloads.handle(readable, reveal=True)
                return saved
        return downloads.handle(source, reveal=path == "/api/reveal")
    if path == "/api/freight":
        return freight.submit(controller, body.get("category"))
    if path == "/api/reading":
        return {"run_id": submit_reading(store, paced=True)}
    if path == "/api/feedback":
        return {"run_id": feedback_run(store, body.get("worker"), paced=True)}
    if path == "/api/demo":
        return {"run_id": submit_demo(store, paced=True, max_calls=3 if body.get("limited") else 8)}
    if path == "/api/draft":
        return draft(controller, body)
    if path in ("/api/document-plan", "/api/submit"):
        return observed_submit(controller, body, preview=path.endswith("document-plan"))
    if path == "/api/abandon":
        with store.atomic():
            prior = submission.load(store, body["key"])
            if prior and prior.row["status"] in ("draft", "draft_failed"):
                prior.event("abandoned", calls=prior.used)
                prior.finish("abandoned")
        return {"saved": True}
    if path == "/api/submissions":
        return submission.listing(store)
    if path == "/api/submission":
        item = submission.load(store, body["key"])
        if not item:
            raise ValueError("Unknown submission")
        return item.trace()
    if path == "/api/respond":
        if set(body) - {"run_id", "question", "reply", "deny", "decision"}:
            raise ValueError("Unexpected response fields")
        controller.respond(
            body["run_id"],
            body["question"],
            body["reply"],
            body.get("deny", False),
            body.get("decision"),
        )
        return {"saved": True}
    if path == "/api/preview-resume":
        from .continuation import preview

        return preview(
            store, body["run_id"], body.get("task_id"), *limits(body), controller=controller
        )
    if path == "/api/continue":
        controller.continue_run(
            body["run_id"],
            body.get("task_id"),
            body.get("note", ""),
            *limits(body),
            allow_cloud=body.get("allow_cloud"),
            confirmation=body.get("confirmation"),
        )
        return {"continued": body["run_id"]}
    if path == "/api/browser-test":
        controller.test_candidate(body["run_id"], body["attempt"], body.get("allow_cloud"))
        return {"started": True}
    if path == "/api/result":
        controller.record_test(
            body["run_id"], body["attempt"], body["passed"], body["note"], body.get("exports")
        )
        return {"saved": True}
    if path == "/api/guide":
        with store.atomic():
            run = store.get_run(body["run_id"])
            if (
                run
                and run["status"] == "completed"
                and (
                    run["cloud_budget"] is None
                    or any(t["check_cmd"] for t in store.list_tasks(run_id=run["id"]))
                )
            ):
                raise ValueError("Use Continue for remote work or the CLI for shell checks.")
            return {
                "guidance_id": submission.guide(
                    store, body["run_id"], body["note"], body.get("task_id")
                )
            }
    if path == "/api/halt":
        controller.halt(body["run_id"], body.get("task_id"))
        return {"halted": body["run_id"]}
    if path == "/api/ssh":
        known = {
            servers.ssh.parse(w["endpoint"])[0]
            for w in store.list_workers()
            if w["provider"] == "ssh"
        }
        return servers.connect(body, known)
    if path == "/api/providers":
        return {"providers": cloud.catalog()}
    if path == "/api/key":
        cloud.save_key(body["provider"], body["key"], body.get("replace") is True)
        return {"saved": True}
    if body.get("provider") in ("ssh", servers.HF):
        if path == "/api/discover":
            return {"models": servers.discover(body)}
        if path == "/api/workers":
            return {"id": servers.register(store, new_id("server"), body)}
    if path in ("/api/model-search", "/api/install"):
        endpoint = (
            servers.address("ssh", body["endpoint"])
            if body["service"] == "ssh"
            else local_endpoint(body["endpoint"])
        )
        action = catalog.install if path == "/api/install" else catalog.options
        if path == "/api/install" and body["service"] == "ssh":
            with controller.inference_slots:
                return action(endpoint, body)
        return action(endpoint, body)
    if path == "/api/discover":
        if "provider" in body:
            return {"models": cloud.discover(body["provider"], body["source"])}
        endpoint = local_endpoint(body["endpoint"])
        models = [m for m in discover_models(endpoint, timeout=5) if local_chat_model(m)]
        return {"models": models}
    if path == "/api/workers":
        ollama = body.get("ollama", False)
        if type(ollama) is not bool:
            raise ValueError("ollama must be boolean")
        if ollama and ("provider" in body or "source" in body or not body.get("endpoint")):
            raise ValueError("Explicit Ollama requires a local endpoint without credentials")
        if "provider" in body:
            return {
                "id": cloud.register(
                    store,
                    new_id("cloud"),
                    body["provider"],
                    body["source"],
                    body["model"].strip(),
                    int(body["tier"]),
                )
            }
        endpoint = local_endpoint(body["endpoint"])
        if ollama and body["endpoint"] != endpoint:
            raise ValueError("Use the canonical http://127.0.0.1:PORT/v1 Ollama endpoint")
        model = body["model"].strip()
        tier = int(body["tier"])
        if not local_chat_model(model) or not 1 <= tier <= 99:
            raise ValueError("Select a model and a tier from 1 to 99")
        if any(w["endpoint"] == endpoint and w["model"] == model for w in store.list_workers()):
            raise ValueError("This model is already registered")
        return {
            "id": store.upsert_worker(
                new_id("local"),
                "openai",
                model,
                endpoint=endpoint,
                model=model,
                tier=tier,
                ollama=ollama,
                est_cost_per_call=0,
            )
        }
    if path not in {"/api/enable", "/api/test", "/api/tier"}:
        raise ValueError("Unknown board action. Reload the page and check the server version.")
    wid = body["id"]
    row = store.get_worker(wid)
    if not row:
        raise KeyError(wid)
    if path == "/api/tier":
        store.set_worker_tier(wid, int(body["tier"]))
    elif path == "/api/enable":
        store.set_worker_enabled(wid, body["enabled"] is True)
    elif path == "/api/test" and (local_worker(row) or row["provider"]):
        if row["provider"] and body.get("allow_cloud") is not True:
            raise ValueError("Confirm provider billing before testing this worker")
        return probe_registered(
            store,
            row,
            worker_from_row(row),
            slot=lambda timeout, stopped: controller.transport_slot(row, timeout, stopped),
        )
    else:
        raise ValueError("Unsupported action")
    return {"id": wid}


def artifact_path(state_dir, rid, relative, *, store=None):
    root = Path(state_dir, "runs", component(rid)).resolve()
    file = (root / relative).resolve()
    if file != root / relative:
        raise ValueError("File unavailable")
    if (
        file.relative_to(root).parts[:1]
        not in [("inputs",), ("versions",), ("artifacts",), ("checks",), ("blockers",)]
        or not file.is_file()
    ):
        raise ValueError("File unavailable")
    if store is not None:
        from .file_sets import require_publication

        require_publication(store, rid, file.relative_to(root).as_posix())
    return file


def legacy_export(store, rid, file):
    """Offer a human-readable copy of a historical Oz index, preserving its original."""
    if file.name != "summary.txt" or not rid.startswith("reading-"):
        return None
    attempt = store.get_attempt(file.parent.name)
    if not attempt or attempt["run_id"] != rid or attempt["worker_id"] not in READERS:
        return None
    task = store.get_task(attempt["task_id"])
    if not task["document"]:
        return None
    text = file.read_text(encoding="utf-8")
    if text.startswith("{") and text == store.get_receipt(attempt["id"]):
        return legacy_summary(store, task, text)
    return None


def source_locator(tasks):
    """Index source ranges, including overlaps. A match can touch several leaves."""
    from bisect import bisect_left
    from collections import defaultdict

    ranges = defaultdict(list)
    for task in tasks:
        meta = documents.summary_task(task) or {}
        spans = meta.get("spans", [])
        if meta.get("stage") == "Revisit":
            continue
        if "sha256" in meta:
            spans = [meta]
        if not meta and task.get("paged"):
            spans = json.loads(task["paged"]).get("spans", [])
        for span in spans or ():
            ranges[span["file"]].append((span["start"], span["end"], task["id"]))
    for entries in ranges.values():
        entries.sort()

    def locate(s):
        entries = ranges.get(s["file"], [])
        # Extraction batches advance both endpoints in order. Overlap belongs to both.
        i = bisect_left(entries, (s["start"],))
        while i and entries[i - 1][1] > s["start"]:
            i -= 1
        seen = set()
        while i < len(entries) and entries[i][0] < s["end"]:
            start, end, node = entries[i]
            if end > s["start"] and node not in seen:
                seen.add(node)
                yield node
            i += 1

    return locate


def add_trace_edges(store, state, rid):
    """Link extra original excerpts and searches back to the leaves that cover them."""
    tasks = {t["id"]: t for t in state["tasks"] if t["run_id"] == rid}
    if not any(t.get("paged") for t in tasks.values()):
        return
    locate = source_locator(tasks.values())
    attempts = {}
    with store._lock:
        events = state.get("events")
        if events is None:
            events = store._conn.execute(
                "SELECT task_id,type,detail FROM events WHERE run_id=? AND type='evidence_packed' ORDER BY id",
                (rid,),
            )
        for event in events:
            if event["type"] == "evidence_packed":
                attempts[event["task_id"]] = json.loads(event["detail"])["attempt"]
        links = {}
        for row in store._conn.execute(
            "SELECT consumer,attempt,kind,detail FROM page_reads WHERE run=? AND kind IN ('source','search') ORDER BY id",
            (rid,),
        ):
            tid = row["consumer"]
            if tid not in tasks or row["attempt"] != attempts.get(tid):
                continue
            detail = json.loads(row["detail"])
            if row["kind"] == "search":
                if detail["scope"] != "source":
                    continue
                spans = detail["spans"]
                label = "Search · " + (detail["query"] or "full scan")
            else:
                if not detail.get("reference") and tasks[tid]["document"]:
                    continue
                spans = [detail]
                label = detail.get("reference") or "Original evidence"
            for span in spans:
                for node in locate(span):
                    if node != tid:
                        links.setdefault((tid, node), {})[label] = None
        for (tid, node), labels in links.items():
            tasks[tid].setdefault("source_links", []).append(dict(node=node, labels=list(labels)))


def add_reading(store, state, task_id):
    """Load published text for just the open card and its direct document inputs."""
    tasks = {t["id"]: t for t in state["tasks"]}
    task = tasks.get(task_id)
    if not task:
        return
    rid = task["run_id"]
    meta = documents.summary_task(task)
    config = json.loads(task.get("paged") or "{}")
    if meta:
        children = [rid + ":" + key for key in meta["children"]]
        if task.get("digest"):
            children.append(task["digest"])
    else:
        children = [
            t["id"]
            for t in tasks.values()
            if t["document"] and (t["parent_id"] == task_id or t["id"] == task["digest"])
        ]
        if config.get("final"):
            children = [rid + ":" + config["final"]]
        if not config and task["status"] == "done":
            # A check event only contains a preview. A workspace task may
            # have written its actual answer to a file instead of the receipt.
            publication = next(
                (
                    json.loads(e["detail"])
                    for e in reversed(state["events"])
                    if e["task_id"] == task_id and e["type"] == "artifact_published"
                ),
                None,
            )
            if publication:
                paths = publication.get("files", [])
                if len(paths) == 1 and Path(paths[0]).suffix.lower() in {
                    ".txt",
                    ".md",
                    ".markdown",
                }:
                    try:
                        file = artifact_path(store.state_dir, rid, paths[0], store=store)
                        task["summary_text"] = file.read_bytes().decode("utf-8")
                    except (ValueError, OSError, RuntimeError):
                        pass
                elif not paths:
                    task["summary_text"] = store.get_receipt(publication["attempt"])
        if not children and not config and task.get("summary_text") is None:
            return

    # Use publication IDs from this snapshot. Later repairs can change the latest
    # version, and observed text in check events can be truncated.
    requested = {task_id, *children}
    if config.get("final"):
        requested.update(
            t["id"] for t in tasks.values() if t["parent_id"] == task_id and t["document"]
        )
    earlier = None
    if meta and meta.get("stage") == "Revisit":
        # Compare the same ranges across passes, independently of task numbering.
        for node in tasks.values():
            if node["run_id"] != rid or not node["document"]:
                continue
            first = documents.summary_task(node)
            if first.get("stage") == "Extract" and first["spans"] == meta["spans"]:
                earlier = node["id"]
                requested.add(earlier)
                break
    published = {
        e["task_id"]: json.loads(e["detail"])["attempt"]
        for e in state["events"]
        if e["type"] == "artifact_published" and e["task_id"] in requested
    }
    panel = task["reading"] = {"children": children}
    if earlier:
        panel["earlier"] = earlier
    if config:
        with store.atomic():
            current = next(
                (
                    json.loads(e["detail"])["attempt"]
                    for e in reversed(state["events"])
                    if e["task_id"] == task_id and e["type"] == "evidence_packed"
                ),
                None,
            )
            spans = (meta or config).get("spans", [])
            if current:
                spans = [
                    json.loads(r[0])
                    for r in store._conn.execute(
                        "SELECT detail FROM page_reads WHERE attempt=? AND kind='source' ORDER BY id",
                        (current,),
                    )
                ]
            try:
                panel["passages"] = [
                    dict(
                        file=s["file"],
                        start=s["start"],
                        end=s["end"],
                        reference=s.get("reference"),
                        text=pages.read(store._conn, rid, s),
                    )
                    for s in spans
                ]
            except ValueError:
                panel["source_error"] = "Source verification failed."
            history = pages.trace(store, rid, consumer=task_id, limit=100)
            panel["history"] = history["rows"]
            panel["more"] = history["next"] is not None
            for row in history["rows"]:
                if row["version"]:
                    row["summary"] = store.get_receipt(row["version"])
        if not meta and task["status"] == "done" and task_id in published:
            task["summary_text"] = store.get_receipt(published[task_id])
    for key in requested:
        node = tasks.get(key)
        if node and node["document"] and node["status"] == "done" and key in published:
            text = store.get_receipt(published[key])
            if text and node["worker_id"] in READERS:
                text = legacy_summary(store, node, text)
                hits, stories = unpack(text)
                node["oz"] = [
                    dict(file=name, offsets=offsets, story=" ".join(stories.get(name, [])))
                    for name, offsets in hits.items()
                ]
            node["summary_text"] = text
    if meta and not meta["level"] and "sha256" in meta:
        run = next(r for r in state["runs"] if r["id"] == rid)
        try:
            panel["passage"] = library.source_text(store, run, meta)
        except (OSError, ValueError, RuntimeError):
            panel["source_error"] = "The saved passage is missing or has changed."


def add_downloads(state_dir, state, store=None):
    """Show only saved, nonempty downloads. Keep failed versions in the check history."""
    by_task = {}
    for event in state.get("events", []):
        if event["type"] in {"test_requested", "check", "artifact_published"}:
            by_task[event["task_id"]] = json.loads(event["detail"]).get("files", [])
    for task in state["tasks"]:
        paths = task.get("files", by_task.get(task["id"], []))
        task["files"] = []
        for path in paths:
            try:
                file = artifact_path(state_dir, task["run_id"], path, store=store)
                if file.stat().st_size:
                    task["files"].append(path)
                    if "events" in state and task.get("status") == "needs_test":
                        task["exports"] = review.export_names(
                            file.read_text(errors="replace"), review.page_criteria(store, task)
                        )
            except (ValueError, OSError, RuntimeError):
                continue


class Handler(BaseHTTPRequestHandler):
    def __init__(self, *args, controller, stop, **kwargs):
        self.controller, self.store, self.stop = controller, controller.store, stop
        super().__init__(*args, **kwargs)

    def log_message(self, *args):
        pass

    def send(self, body, kind="application/json", code=200, filename=None):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_headers(filename, kind, len(body), code)
        self.wfile.write(body)

    def send_headers(self, filename, kind, size, code=200):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(size))
        if filename:
            fallback = "".join(
                c if c.isascii() and (c.isalnum() or c in " ._()-") else "_" for c in filename
            )
            self.send_header(
                "Content-Disposition",
                f"attachment; filename=\"{fallback}\"; filename*=UTF-8''"
                + quote(filename, safe=""),
            )
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()

    def allowed(self):
        host = self.headers.get("Host")
        if (
            host not in {f"{h}:{self.server.server_port}" for h in LOCAL}
            or self.headers.get("Origin", f"http://{host}") != f"http://{host}"
        ):
            self.send({"error": "Local requests only"}, code=403)
            return False
        return True

    def do_POST(self):
        if not self.allowed():
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            if (
                self.path == "/api/find-file"
                and self.headers.get_content_type() == "application/octet-stream"
            ):
                if length <= 0:
                    raise ValueError("Missing file length")
                header = self.rfile.readline(min(length, 65536))
                if not header.endswith(b"\n"):
                    raise ValueError("Search header too long")
                options = json.loads(header)
                source = exact.chunks(self.rfile, length - len(header))
                hits = exact.matches(options["name"], source, options["query"])
                return self.send(exact.result_page(hits, options.get("skip", 0)))
            if self.headers.get_content_type() != "application/json" or not 0 < length <= (
                96_000_000 if self.path in ("/api/submit", "/api/draft") else 32_000_000
            ):
                raise ValueError("Use a JSON request under 32 MB")
            from .decisions import unique_fields

            body = json.loads(
                self.rfile.read(length),
                object_pairs_hook=unique_fields if self.path == "/api/respond" else None,
            )
            if not isinstance(body, dict):
                raise ValueError("Expected an object")
            if self.path.startswith("/api/complete/"):
                action = self.path.removeprefix("/api/complete/")
                if action == "tile":
                    from .evidence_views import tile

                    result = tile(self.controller.readings, **body)
                elif action == "evidence":
                    from .evidence_views import page

                    result = page(self.controller.readings, **body)
                elif action in {"list", "begin", "block", "seal", "view", "start", "stop", "trace"}:
                    result = getattr(self.controller.readings, action)(**body)
                    if action == "list":
                        result["native_worker"] = not hasattr(
                            self.controller.readings, "native_factory"
                        )
                else:
                    raise ValueError("Unknown reading action")
            else:
                result = change(self.controller, self.path, body)
        except (KeyError, ValueError, OSError, TypeError, AttributeError, OverflowError) as exc:
            error = {"error": str(exc)}
            if hasattr(exc, "submission_id"):
                error["submission_id"] = exc.submission_id
                if hasattr(exc, "planning_calls"):
                    error["planning_calls"] = exc.planning_calls
                    error["terminal_draft"] = getattr(exc, "terminal_draft", False)
                submission.load(self.controller.store, exc.submission_id).event(
                    "http_error", status=400
                )
            self.send(error, code=400)
        except Exception:
            logging.exception("Board action failed")
            self.send({"error": "Controller error. Check the server log."}, code=500)
        else:
            self.send(result)

    def do_GET(self):
        if not self.allowed():
            return
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        rid = query.get("run_id", [None])[0]
        if url.path == "/api/complete/export":
            from .evidence_views import download

            sent = False

            def send_export(filename, kind, size):
                nonlocal sent
                sent = True
                self.send_headers(filename, kind, size)

            try:
                download(
                    self.controller.readings,
                    query.get("id", [None])[0],
                    query.get("kind", [None])[0],
                    send_export,
                    self.wfile.write,
                )
            except Exception:
                # A mid-stream error leaves a short body, never a second response
                # inside the attachment. Browsers check the declared byte count.
                if sent:
                    self.close_connection = True
                else:
                    self.send({"error": "Verified export unavailable"}, code=400)
            return
        if url.path in {"/api/state", "/api/projects"}:
            state = (
                self.store.project_snapshot()
                if url.path == "/api/projects"
                else self.store.snapshot(rid)
            )
            if url.path == "/api/projects":
                active = [run for run in state["runs"] if run["status"] == "running"]
                for run in active or state["runs"][-1:]:
                    add_trace_edges(self.store, state, run["id"])
            elif rid:
                add_trace_edges(self.store, state, rid)
            if url.path == "/api/state" and rid and query.get("task_id"):
                add_reading(self.store, state, query["task_id"][0])
            add_downloads(self.store.state_dir, state, self.store)
            state["ui_revision"] = UI_REVISION
            state["finder"] = downloads.MAC
            for w in state["workers"]:
                w["local"] = local_worker(w)
                w.pop("cmd_template", None)
            self.send(state)
            return
        if url.path == "/api/stream":
            return self.stream()
        if (
            (url.path == "/api/artifact" or url.path.startswith("/api/artifact/"))
            and rid
            and self.store.get_run(rid)
        ):
            try:
                file = artifact_path(
                    self.store.state_dir, rid, query.get("path", [""])[0], store=self.store
                )
                if (
                    url.path != "/api/artifact"
                    and unquote(url.path) != f"/api/artifact/{file.name}"
                ):
                    raise ValueError("Filename mismatch")
                converted = legacy_export(self.store, rid, file)
                content = converted.encode() if converted is not None else file.read_bytes()
                if query.get("download") == ["1"]:
                    return self.send(content, "application/octet-stream", filename=file.name)
                return self.send(content, "text/plain; charset=utf-8")
            except (ValueError, OSError, RuntimeError):
                pass
        name = "index.html" if url.path == "/" else url.path.removeprefix("/static/")
        if name in UI_ASSETS:
            return self.send(UI_ASSETS[name], TYPES[Path(name).suffix])
        file = (STATIC / name).resolve()
        if file.is_relative_to(STATIC.resolve()) and file.suffix in TYPES and file.is_file():
            return self.send(file.read_bytes(), TYPES[file.suffix])
        self.send({"error": "Not found"}, code=404)

    def stream(self):
        """Stream revisions from SQLite, including writes by other processes."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        last = None
        idle = 0
        try:
            while not self.stop.is_set():
                revision = self.store.latest_event_id()
                if revision != last or idle >= 60:
                    data = f"data: {revision}\n\n" if last != revision else ": heartbeat\n\n"
                    self.wfile.write(data.encode())
                    self.wfile.flush()
                    last, idle = revision, 0
                idle += 1
                self.stop.wait(0.2)
        except OSError:
            pass


def tick_loop(step, stop):
    while not stop.is_set():
        try:
            step()
        except Exception:
            logging.exception("Controller tick failed")
        stop.wait(0.2)


def make_server(controller, host="127.0.0.1", port=8377):
    if host not in LOCAL:
        raise ValueError("The board only listens on localhost")
    stop = threading.Event()
    handler = partial(Handler, controller=controller, stop=stop)
    return ThreadingHTTPServer((host, port), handler), stop


def serve(store, controller, host="127.0.0.1", port=8377):
    server, stop = make_server(controller, host, port)
    ticker = threading.Thread(target=tick_loop, args=(controller.tick, stop), daemon=True)
    ticker.start()
    print(
        f"Myrmia board on http://{host}:{server.server_port}  (state: {store.state_dir})",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        ticker.join(timeout=2)
        server.server_close()
        servers.ssh.close_sessions()
