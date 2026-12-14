"""Loopback-only HTTP board. All writes go through the shared store/controller."""

import hashlib
import json
import logging
import tempfile
import threading
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

from . import catalog, cloud, documents, downloads, openjev, planning, review, servers
from .artifacts import component
from .controller import parse_duration
from .demo import submit_demo, submit_feedback
from .reading import submit_reading
from .store import new_id
from .workers import discover_models, worker_from_row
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
    for name in ("app.js", "models.js", "views.js", "style.css", "index.html")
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
        local_endpoint(row["endpoint"] or "")
        return True
    except ValueError:
        return False


def selected_worker(controller, body):
    worker = controller.store.get_worker(body["worker"])
    if not worker or not worker["enabled"] or not (local_worker(worker) or worker["provider"]):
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


def submit(controller, body, preview=False, *, options=None, scripted=False, reply_name=None):
    if {"check_cmd", "plan", "inputs"} & body.keys():
        raise ValueError("Local paths, plans and shell checks require the CLI")
    goal, check = body["goal"].strip(), body["check"].strip()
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
    if not goal or not check:
        raise ValueError("Enter a goal and acceptance check")
    if body.get("mode") == "page":
        if scripted or reply_name or preview or body.get("files") or body.get("subtasks"):
            raise ValueError(
                "Planned HTML pages need a chat worker, no files and no manual subtasks"
            )
        if calls is not None and calls < 12:
            raise ValueError("Allow at least 12 calls to plan, build and review an HTML page")
        with controller.store.atomic():
            plan = {
                "root": {
                    "id": "root",
                    "goal": goal,
                    "title": body.get("title") or "Page",
                    "reply_name": "index.html",
                }
            }
            result = start_run(controller, body, worker, goal, check, calls, deadline, plan, [])
            tid = controller.store.get_run(result["run_id"])["root_task_id"]
            controller.store.set_page_plan(tid, {"pending": True})
            return result
    with tempfile.TemporaryDirectory() as tmp:
        inputs = []
        if sum(len(file["content"].encode()) for file in body.get("files", [])) > 12_000_000:
            raise ValueError("Choose up to 12 MB of text documents.")
        for file in body.get("files", []):
            path = Path(tmp, component(file["name"]))
            if path.exists():
                raise ValueError("Duplicate file name")
            if "\0" in file["content"] or file["content"].startswith("%PDF-"):
                raise ValueError("Convert this document to plain text first.")
            path.write_text(file["content"], encoding="utf-8")
            inputs.append(str(path))
        subtasks = body.get("subtasks", [])
        if not isinstance(subtasks, list) or len(subtasks) > 12:
            raise ValueError("Provide up to 12 subtasks")
        if subtasks:
            minimum = 2 * len(subtasks) + (1 if plan else 2)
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
                children.append(
                    dict(
                        id=f"part-{n}",
                        title=objective[:80],
                        goal=objective,
                        check=criterion,
                        worker=worker["id"],
                        inputs=inputs,
                    )
                )
            plan["tasks"] = children
            plan["root"]["children"] = [part["id"] for part in children]
        if reply_name:
            plan = plan or {"root": {"id": "root", "goal": goal, "title": body["title"]}}
            plan["root"]["reply_name"] = reply_name
            for part in plan.get("tasks", []):
                part["reply_name"] = "response.txt"
        if preview:
            tree = documents.build(inputs, worker, goal, check, None, options=options)
            return documents.estimate(tree, len(subtasks), body.get("mode") == "exact")
        if inputs:
            plan = plan or {
                "root": {"id": "root", "goal": goal, "title": body.get("title") or "Task"}
            }
            with tempfile.TemporaryDirectory(dir=tmp) as chunks:
                plan, inputs = documents.attach(
                    plan, inputs, worker, goal, check, chunks, body.get("title"), calls, options
                )
                return start_run(
                    controller, body, worker, goal, check, calls, deadline, plan, inputs
                )
        return start_run(controller, body, worker, goal, check, calls, deadline, plan, inputs)


def start_run(controller, body, worker, goal, check, calls, deadline, plan, inputs):
    remote = bool(worker["provider"])
    return {
        "run_id": controller.submit(
            goal,
            check_spec=check,
            worker_id=worker["id"],
            cloud_budget=None if remote else 0.0,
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


def change(controller, path, body):
    store = controller.store
    if path in {"/api/download", "/api/reveal"}:
        rid, relative = body["run_id"], body["path"]
        if not store.get_run(rid) or Path(relative).parts[:1] not in [
            ("versions",),
            ("artifacts",),
        ]:
            raise ValueError("Select a saved result")
        source = artifact_path(store.state_dir, rid, relative)
        root = Path(store.state_dir, "runs", rid).resolve()
        if source != root / relative or not any(
            event["type"] in {"check", "test_requested", "artifact_published"}
            and relative in json.loads(event["detail"]).get("files", [])
            for event in store.list_events(rid, limit=-1)
        ):
            raise ValueError("Select a recorded result")
        return downloads.handle(source, reveal=path == "/api/reveal")
    if path == "/api/reading":
        return {"run_id": submit_reading(store, paced=True)}
    if path == "/api/feedback":
        return {"run_id": feedback_run(store, body.get("worker"), paced=True)}
    if path == "/api/demo":
        return {"run_id": submit_demo(store, paced=True, max_calls=3 if body.get("limited") else 8)}
    if path == "/api/draft":
        row = selected_worker(controller, body)
        goal = body["goal"]
        advice = None
        if (
            not row["provider"]
            and row["endpoint"] in ("http://127.0.0.1:11434/v1", "http://127.0.0.1:1234/v1")
            and isinstance(goal, str)
            and 0 < len(goal.strip()) <= 16000
            and not body.get("files")
            and not body.get("skip_advice")
        ):
            label, score, attempted = openjev.assess(goal, install=not body.get("automatic"))
            if attempted:
                advice = "One writer" if openjev.direct(label, score) else "Let the planner decide"
        result = planning.draft(row, goal)
        if advice:
            if advice == "One writer":
                result["subtasks"] = []
            result["openjev"] = advice
        return result
    if path == "/api/document-plan":
        return submit(controller, body, preview=True)
    if path == "/api/submit":
        return submit(controller, body)
    if path == "/api/continue":
        controller.continue_run(
            body["run_id"],
            body.get("task_id"),
            body.get("note", ""),
            *limits(body),
            allow_cloud=body.get("allow_cloud"),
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
                "guidance_id": store.add_guidance(body["run_id"], body["note"], body.get("task_id"))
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
        return action(endpoint, body)
    if path == "/api/discover":
        if "provider" in body:
            return {"models": cloud.discover(body["provider"], body["source"])}
        endpoint = local_endpoint(body["endpoint"])
        models = [m for m in discover_models(endpoint, timeout=5) if local_chat_model(m)]
        return {"models": models}
    if path == "/api/workers":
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
        result = worker_from_row(row).test()
        if row["provider"]:
            result["cost_usd"] = None
        store.record_worker_test(wid, result)
        return result
    else:
        raise ValueError("Unsupported action")
    return {"id": wid}


def artifact_path(state_dir, rid, relative):
    root = Path(state_dir, "runs", component(rid)).resolve()
    file = (root / relative).resolve()
    if (
        file.relative_to(root).parts[:1]
        not in [("inputs",), ("versions",), ("artifacts",), ("checks",), ("blockers",)]
        or not file.is_file()
    ):
        raise ValueError("File unavailable")
    return file


def add_downloads(state_dir, state):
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
                file = artifact_path(state_dir, task["run_id"], path)
                if file.stat().st_size:
                    task["files"].append(path)
                    if "events" in state and task.get("status") == "needs_test":
                        task["exports"] = review.export_names(
                            file.read_text(errors="replace"), task.get("check_spec")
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
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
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
        self.wfile.write(body)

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
                self.headers.get_content_type() != "application/json"
                or not 0 < length <= 32_000_000
            ):
                raise ValueError("Use a JSON request under 32 MB")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("Expected an object")
            result = change(self.controller, self.path, body)
        except (KeyError, ValueError, OSError, TypeError, AttributeError, OverflowError) as exc:
            self.send({"error": str(exc)}, code=400)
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
        if url.path in {"/api/state", "/api/projects"}:
            state = (
                self.store.project_snapshot()
                if url.path == "/api/projects"
                else self.store.snapshot(rid)
            )
            add_downloads(self.store.state_dir, state)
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
                file = artifact_path(self.store.state_dir, rid, query.get("path", [""])[0])
                if (
                    url.path != "/api/artifact"
                    and unquote(url.path) != f"/api/artifact/{file.name}"
                ):
                    raise ValueError("Filename mismatch")
                if query.get("download") == ["1"]:
                    return self.send(
                        file.read_bytes(), "application/octet-stream", filename=file.name
                    )
                return self.send(file.read_bytes(), "text/plain; charset=utf-8")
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
