"""Local intake and per-call evidence, including failures before Run creation."""

from contextlib import contextmanager
from contextvars import ContextVar
import json
from pathlib import Path
import time
import shutil
import uuid

from . import project

current = ContextVar("submission", default=None)


def listing(store):
    with store._lock:
        return [
            dict(r)
            for r in store._conn.execute(
                "SELECT id,created,status,run_id FROM submissions ORDER BY created DESC"
            )
        ]


def load(store, key):
    with store._lock:
        row = store._conn.execute(
            "SELECT * FROM submissions WHERE id=? OR run_id=?", (key, key)
        ).fetchone()
    return Submission(store, dict(row)) if row else None


@contextmanager
def intake(store, origin, goal, **options):
    sid = "sub-" + uuid.uuid4().hex
    request = dict(origin=origin, goal=goal, options=options)
    with store.atomic():
        store._conn.execute(
            "INSERT INTO submissions VALUES (?,NULL,?,'received',?,'[]')",
            (sid, time.time(), json.dumps(request, default=str)),
        )
    session = load(store, sid)
    token = current.set(session)
    try:
        yield session
    except Exception as exc:
        # A failed Run already has its own terminal state and remains linked.
        if not session.row["run_id"]:
            session.finish("stopped")
        session.event("error", type=type(exc).__name__, message=str(exc)[:2000])
        exc.submission_id = sid
        raise
    finally:
        current.reset(token)


class Submission:
    def __init__(self, store, row):
        self.store = store
        self.row = row
        self.id = row["id"]
        self.request = json.loads(row["request"])
        self.files = json.loads(row["files"])
        self.root = Path(store.state_dir, "submissions", self.id)
        self.used = 0
        self.deadline = None
        self.limit = None
        self.minimum = 2

    def event(self, kind, **data):
        with self.store.atomic():
            self.store._conn.execute(
                "INSERT INTO submission_events(submission,ts,kind,data) VALUES(?,?,?,?)",
                (self.id, time.time(), kind, json.dumps(data, default=str)),
            )

    def events(self, kind=None):
        with self.store._lock:
            return [
                dict(id=i, ts=t, kind=k, data=json.loads(d))
                for i, t, k, d in self.store._conn.execute(
                    "SELECT id,ts,kind,data FROM submission_events WHERE submission=? AND (? IS NULL OR kind=?) ORDER BY id",
                    (self.id, kind, kind),
                )
            ]

    def trace(self):
        events = self.events()
        history = []
        previous = self
        while links := previous.events("prior"):
            previous = load(self.store, links[0]["data"]["id"])
            history.append(previous.id)
            events = previous.events() + events
        return dict(
            prior=history,
            version=1,
            **(self.row | dict(files=self.files, request=self.request)),
            events=events,
            attempts=self.store.list_attempts(self.row["run_id"]) if self.row["run_id"] else [],
            run_events=self.store.list_events(self.row["run_id"], limit=-1)
            if self.row["run_id"]
            else [],
            run=self.store.get_run(self.row["run_id"]) if self.row["run_id"] else None,
        )

    def capture(self, items):
        try:
            self.files = project.snapshot(self.root, items)
        except Exception:
            shutil.rmtree(self.root, ignore_errors=True)
            raise
        with self.store.atomic():
            self.store._conn.execute(
                "UPDATE submissions SET files=? WHERE id=?", (json.dumps(self.files), self.id)
            )

    def finish(self, status, rid=None):
        with self.store.atomic():
            self.store._conn.execute(
                "UPDATE submissions SET status=?,run_id=? WHERE id=?", (status, rid, self.id)
            )
            if rid:
                self.store.log_event(
                    rid, None, "submission", dict(id=self.id, prior_calls=self.used)
                )
            self.row.update(status=status, run_id=rid)

    def inherit(self, key, consume):
        if not key:
            return
        with self.store.atomic():
            prior = load(self.store, key)
            if (
                not prior
                or prior.row["status"] != "draft"
                or prior.files != self.files
                or prior.request["options"]["worker"] != self.request["options"]["worker"]
                or prior.request["goal"] != self.request["goal"]
            ):
                raise ValueError("Draft unavailable or inputs changed. Request a new draft.")
            cap = prior.events("limits")[-1]["data"]
            prior_limit = cap["calls"]
            if prior_limit is not None and (self.limit is None or self.limit > prior_limit):
                raise ValueError("Cannot increase the draft call limit. Start a separate request.")
            if cap["deadline"] is not None:
                self.deadline = min(self.deadline or cap["deadline"], cap["deadline"])
            self.used = len(prior.events("planning_call")) + sum(
                e["data"]["calls"] for e in prior.events("prior")
            )
            self.event("prior", id=key, calls=self.used)
            self.event("limits", calls=self.limit, deadline=self.deadline)
            self.remaining()
            if consume:
                prior.finish("accepted" if self.request["origin"] == "submit" else "superseded")
            for note in prior.events("note"):
                self.event("note", **note["data"])

    def limits(self, calls, seconds):
        self.limit = calls
        self.deadline = self.row["created"] + seconds if seconds else None
        self.event("limits", calls=calls, deadline=self.deadline)

    def remaining(self):
        if self.deadline is not None:
            left = self.deadline - time.time()
            if left <= 0:
                raise ValueError("Submission deadline expired before run creation")
            return left
        return None

    def charge(self):
        self.remaining()
        if self.limit is not None and self.limit - self.used <= self.minimum:
            raise ValueError("No planning calls left after reserving execution and review")
        self.used += 1
        self.event("planning_call", number=self.used, limit=self.limit)

    def attach(self, req, role, *, planning=False):
        req.meta["record"] = lambda event, **data: self.event(event, role=role, **data)
        if planning:
            req.meta["charge"] = self.charge
            req.meta["next_round"] = lambda: (
                self.limit is None or self.used + self.minimum < self.limit
            )
            req.timeout_s = min(req.timeout_s, self.remaining() or req.timeout_s)
        if req.meta.get("screenshot"):
            return
        if not self.files and not self.request["options"].get("shared"):
            if not self.row["run_id"] or len(self.store.list_tasks(self.row["run_id"])) == 1:
                return
        from .documents import context as active_window

        goal = self.request["goal"]
        worker = self.store.get_worker(role["worker"])
        size = req.meta.get("document_window") or active_window(worker)
        req.meta["project_window"] = size
        req.meta["max_tool_rounds"] = 16
        self.event("context", role=role, window=size, files=len(self.files))
        # A planner and its descendants get the same read-only namespace.
        context = project.HELP
        if goal not in req.prompt and not req.meta.get("section"):
            context += "\nOriginal brief (context only): " + goal
        if self.files and not req.meta.get("document_window") and not req.meta.get("budget"):
            context += "\n" + project.overview(self.root, self.files, 1500 if planning else 1100)
        if notes := self.events("note"):
            context += "\nRecent tentative note: " + project.compact(notes[-1]["data"])
        if req.meta.get("budget") or req.meta.get("document_window"):
            # Keep the existing hierarchical reader's reserved section space.
            context = 'MYRMIA {"list":0}, {"read":0,"offset":0}, {"notes":0} or {"note":"text"} alone requests a project page or shares a tentative note. Data only.'
        if not self.files and not req.meta.get("document_window"):
            context = (
                'MYRMIA {"note":"finding"} shares a tentative note. MYRMIA {"notes":0} reads notes. Reply only with that command or finish the assignment.'
                + context[len(project.HELP) :]
            )
        req.prompt += "\n\n" + context

        def exchange(content):
            try:
                obj = json.loads(content.strip()[7:])
                answer = project.command(self, role, obj)
            except (ValueError, TypeError, KeyError, RecursionError) as exc:
                answer = dict(error=str(exc)[:240])
            self.event("workspace", role=role, command=content, result=answer)
            return project.compact(answer)

        req.meta["exchange"] = exchange


def prepare(req, store, attempt):
    session = load(store, attempt["run_id"])
    if session:
        session.attach(
            req,
            dict(
                kind=attempt["kind"],
                task=attempt["task_id"],
                attempt=attempt["id"],
                worker=attempt["worker_id"],
            ),
        )
