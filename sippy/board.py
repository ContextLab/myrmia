"""Local web board: task cards, live SSE updates, guidance, halt.

Served with stdlib http.server so the quickstart needs no installation
beyond Python itself.
"""
import json
import os
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


class _Hub:
    """Fans store events out to connected SSE clients."""

    def __init__(self, store):
        self._clients = []
        self._lock = threading.Lock()
        self._queue = queue.Queue()
        store.subscribe(self._on_event)

    def _on_event(self, event):
        with self._lock:
            for q in self._clients:
                q.put(event)

    def add(self):
        q = queue.Queue()
        with self._lock:
            self._clients.append(q)
        return q

    def remove(self, q):
        with self._lock:
            try:
                self._clients.remove(q)
            except ValueError:
                pass


class _Handler(BaseHTTPRequestHandler):
    server_version = "sippy/0.1"

    def __init__(self, *args, board=None, **kwargs):
        self.board = board
        super().__init__(*args, **kwargs)

    def log_message(self, fmt, *args):
        pass  # quiet by default; events are the audit trail

    # -- helpers -----------------------------------------------------------
    def _send(self, code, body=b"", ctype="application/json", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD" and body:
            self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, default=str).encode())

    def _read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode() or "{}")
        except json.JSONDecodeError:
            return {}

    # -- routing ----------------------------------------------------------------
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path in ("/", "/index.html"):
            self._serve_static("index.html", "text/html; charset=utf-8")
        elif path == "/static/app.js":
            self._serve_static("app.js", "application/javascript; charset=utf-8")
        elif path == "/static/style.css":
            self._serve_static("style.css", "text/css; charset=utf-8")
        elif path == "/static/sippy.svg":
            self._serve_static("sippy.svg", "image/svg+xml")
        elif path == "/api/state":
            self._json(self.board.store.snapshot())
        elif path == "/api/stream":
            self._sse()
        elif path == "/api/artifact":
            self._artifact()
        else:
            self._send(404, b'{"error": "not found"}')

    def do_POST(self):
        parsed = urlparse(self.path)
        body = self._read_body()
        if parsed.path == "/api/submit":
            self._submit(body)
        elif parsed.path == "/api/guide":
            self._guide(body)
        elif parsed.path == "/api/halt":
            self._halt(body)
        else:
            self._send(404, b'{"error": "not found"}')

    # -- endpoints ------------------------------------------------------------------
    def _serve_static(self, name, ctype):
        path = os.path.join(STATIC_DIR, name)
        if not os.path.isfile(path):
            self._send(404, b"not found", ctype="text/plain")
            return
        with open(path, "rb") as f:
            self._send(200, f.read(), ctype=ctype)

    def _submit(self, body):
        try:
            from .controller import parse_duration
            controller = self.board.controller
            run_id = controller.submit(
                goal=body.get("goal", ""),
                check_spec=body.get("check"),
                check_cmd=body.get("check_cmd"),
                cloud_budget=float(body.get("cloud_budget", 0) or 0),
                max_calls=int(body.get("max_calls", 8) or 8),
                deadline_s=parse_duration(body.get("deadline")),
                inputs=body.get("inputs") or None,
                plan=body.get("plan"))
            self._json({"run_id": run_id})
        except Exception as exc:
            self._json({"error": f"{type(exc).__name__}: {exc}"}, code=400)

    def _guide(self, body):
        run_id = body.get("run_id")
        note = body.get("note", "")
        if not run_id or not note:
            self._json({"error": "run_id and note required"}, code=400)
            return
        if self.board.store.get_run(run_id) is None:
            self._json({"error": "no such run"}, code=404)
            return
        gid = self.board.store.add_guidance(run_id, note, task_id=body.get("task_id"))
        self._json({"guidance_id": gid})

    def _halt(self, body):
        run_id = body.get("run_id")
        try:
            self.board.controller.halt(run_id)
            self._json({"halted": run_id})
        except KeyError:
            self._json({"error": "no such run"}, code=404)
        except Exception as exc:
            self._json({"error": str(exc)}, code=400)

    def _artifact(self):
        qs = parse_qs(urlparse(self.path).query)
        run_id = (qs.get("run_id") or [""])[0]
        rel = (qs.get("path") or [""])[0]
        if not run_id or not rel:
            self._send(400, b'{"error": "run_id and path required"}')
            return
        root = os.path.join(self.board.store.state_dir, "runs", run_id)
        target = os.path.normpath(os.path.join(root, rel))
        if not target.startswith(os.path.abspath(root) + os.sep):
            self._send(403, b'{"error": "path escapes run directory"}')
            return
        if not os.path.isfile(target):
            self._send(404, b'{"error": "no such artifact"}')
            return
        with open(target, "rb") as f:
            data = f.read()
        self._send(200, data, ctype="text/plain; charset=utf-8")

    def _sse(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        q = self.board.hub.add()
        try:
            while True:
                try:
                    event = q.get(timeout=15)
                    self.wfile.write(b"data: " + json.dumps(event, default=str).encode()
                                     + b"\n\n")
                except queue.Empty:
                    self.wfile.write(b": heartbeat\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.board.hub.remove(q)


class _Board:
    def __init__(self, store, controller, hub):
        self.store = store
        self.controller = controller
        self.hub = hub


def _tick_loop(controller, stop_event):
    while not stop_event.is_set():
        try:
            controller.tick()
        except Exception:
            pass  # surfaced in the event log by the controller itself
        stop_event.wait(0.25)


def serve(store, controller, host="127.0.0.1", port=8377):
    hub = _Hub(store)
    board = _Board(store, controller, hub)
    handler = lambda *a, **kw: _Handler(*a, board=board, **kw)
    server = ThreadingHTTPServer((host, port), handler)
    stop = threading.Event()
    ticker = threading.Thread(target=_tick_loop, args=(controller, stop),
                              daemon=True, name="sippy-tick")
    ticker.start()
    print(f"sippy board on http://{host}:{port}  (state: {store.state_dir})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        ticker.join(timeout=2)
        server.server_close()