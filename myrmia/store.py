"""SQLite-backed state store: runs, task tree, attempts, budget ledger, events, guidance, workers.

All budget mutations happen inside `BEGIN IMMEDIATE` transactions guarded by a
per-store lock, so sibling tasks drawing from one run budget cannot overspend.
"""

import json
import re
import math
import os
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from decimal import Decimal

from . import pages, resources

SCHEMA = """
CREATE TABLE IF NOT EXISTS transport_turns (
    call TEXT PRIMARY KEY,
    attempt TEXT NOT NULL,
    ordinal INTEGER NOT NULL,
    price REAL NOT NULL,
    state TEXT NOT NULL,
    UNIQUE (attempt, ordinal)
);
CREATE TABLE IF NOT EXISTS phase_samples (
    id INTEGER PRIMARY KEY, profile TEXT, bytes INTEGER, prompt REAL,
    tokens INTEGER, generation REAL, overhead REAL, timeout REAL
);
CREATE INDEX IF NOT EXISTS recent_phase ON phase_samples(profile,id);
CREATE TABLE IF NOT EXISTS service_samples (
    id INTEGER PRIMARY KEY, profile TEXT, role TEXT, seconds REAL, complete INTEGER
);
CREATE INDEX IF NOT EXISTS recent_service ON service_samples(profile,id);
CREATE TABLE IF NOT EXISTS time_checkpoints (
    run_id TEXT PRIMARY KEY, expiry REAL, at REAL, residual REAL
);
CREATE TABLE IF NOT EXISTS submissions (
    id TEXT PRIMARY KEY, run_id TEXT UNIQUE, created REAL, status TEXT, request TEXT, files TEXT
);
CREATE TABLE IF NOT EXISTS submission_events (
    id INTEGER PRIMARY KEY, submission TEXT REFERENCES submissions(id), ts REAL, kind TEXT, data TEXT
);
CREATE INDEX IF NOT EXISTS submission_history ON submission_events(submission,id);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    goal TEXT NOT NULL,
    check_spec TEXT,
    check_cmd TEXT,
    cloud_budget REAL,
    max_calls INTEGER DEFAULT 8,
    deadline REAL,
    status TEXT NOT NULL DEFAULT 'running',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    budget_reserved REAL NOT NULL DEFAULT 0,
    budget_charged REAL NOT NULL DEFAULT 0,
    calls_reserved INTEGER NOT NULL DEFAULT 0,
    calls_made INTEGER NOT NULL DEFAULT 0,
    root_task_id TEXT,
    error TEXT
);
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id),
    parent_id TEXT REFERENCES tasks(id),
    title TEXT NOT NULL,
    goal TEXT NOT NULL,
    check_spec TEXT,
    check_cmd TEXT,
    worker_id TEXT,
    tier INTEGER,
    status TEXT NOT NULL DEFAULT 'ready',
    attempts_made INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    workspace TEXT,
    error TEXT
);
CREATE TABLE IF NOT EXISTS attempts (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id),
    task_id TEXT NOT NULL REFERENCES tasks(id),
    worker_id TEXT,
    kind TEXT NOT NULL DEFAULT 'solve',
    status TEXT NOT NULL DEFAULT 'reserved',
    est_cost REAL NOT NULL DEFAULT 0,
    actual_cost REAL,
    created_at REAL NOT NULL,
    started_at REAL,
    finished_at REAL,
    error TEXT
);
CREATE TABLE IF NOT EXISTS receipts (
    attempt_id TEXT PRIMARY KEY REFERENCES attempts(id),
    task_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    content TEXT,
    received_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    task_id TEXT,
    type TEXT NOT NULL,
    detail TEXT,
    ts REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS summary_reads (
    consumer TEXT NOT NULL REFERENCES tasks(id),
    producer TEXT NOT NULL REFERENCES tasks(id),
    version TEXT NOT NULL REFERENCES attempts(id),
    PRIMARY KEY (consumer, producer)
);
CREATE TABLE IF NOT EXISTS guidance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    task_id TEXT,
    note TEXT NOT NULL,
    revision INTEGER NOT NULL,
    acked_at REAL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS workers (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    endpoint TEXT,
    model TEXT,
    cmd_template TEXT,
    tier INTEGER NOT NULL DEFAULT 3,
    enabled INTEGER NOT NULL DEFAULT 1,
    capabilities TEXT NOT NULL DEFAULT '[]',
    est_cost_per_call REAL,
    last_test TEXT,
    last_tested_at REAL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tasks_run ON tasks(run_id);
CREATE INDEX IF NOT EXISTS idx_tasks_parent ON tasks(parent_id);
CREATE INDEX IF NOT EXISTS idx_attempts_run ON attempts(run_id);
CREATE INDEX IF NOT EXISTS idx_attempts_task ON attempts(task_id);
CREATE INDEX IF NOT EXISTS idx_events_run ON events(run_id);
CREATE INDEX IF NOT EXISTS idx_events_task ON events(task_id,id);
"""

RUN_NEEDS_TEST = "needs_test"
RUN_ACTIVE = "running"
RUN_COMPLETED = "completed"
RUN_FAILED = "failed"
RUN_HALTED = "halted"

TASK_NEEDS_TEST = "needs_test"
TASK_READY = "ready"
TASK_RUNNING = "running"
TASK_REPAIR = "repair"
TASK_WAITING = "waiting"
TASK_CHECKING = "checking"
TASK_DONE = "done"
TASK_BLOCKED = "blocked"
TASK_HALTED = "halted"
TASK_FAILED = "failed"
TERMINAL_TASK = {TASK_DONE, TASK_BLOCKED, TASK_HALTED, TASK_FAILED}

ATTEMPT_RESERVED = "reserved"
ATTEMPT_DISPATCHED = "dispatched"
ATTEMPT_CHARGED = "charged"
ATTEMPT_FAILED = "failed"
ATTEMPT_CANCELLED = "cancelled"
ATTEMPT_LATE = "late"


def _add_cost(balance, delta):
    """Add decimal dollar amounts without accumulating binary rounding errors."""
    return float(Decimal(str(balance)) + Decimal(str(delta)))


def _exceeds_budget(run, cost):
    if run["cloud_budget"] is None:
        return False
    total = sum(
        Decimal(str(amount)) for amount in (run["budget_charged"], run["budget_reserved"], cost)
    )
    return total > Decimal(str(run["cloud_budget"]))


def exceeds_calls(run, count=1):
    return run["max_calls"] is not None and run["calls_reserved"] + count > run["max_calls"]


def affected_tasks(tasks, targets, reads=()):
    """Follow both direct parent edges and shared document digest consumers."""
    consumers = {}
    for producer, consumer in reads:
        consumers.setdefault(producer, []).append(consumer)
    for task in tasks.values():
        if task.get("digest"):
            consumers.setdefault(task["digest"], []).append(task["id"])
    pending = list(targets)
    affected = set()
    while pending:
        tid = pending.pop()
        if tid in affected:
            continue
        affected.add(tid)
        parent = tasks[tid]["parent_id"]
        if parent:
            pending.append(parent)
        pending.extend(consumers.get(tid, ()))
    return affected


def new_id(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


class Store:
    def __init__(self, state_dir, *, read_only=False):
        self.state_dir = os.path.abspath(state_dir)
        self.db_path = os.path.join(self.state_dir, "myrmia.db")
        self._lock = threading.RLock()
        if read_only:
            from pathlib import Path

            self._conn = sqlite3.connect(Path(self.db_path).as_uri() + "?mode=ro", uri=True)
            self._conn.row_factory = sqlite3.Row
            return
        os.makedirs(self.state_dir, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, timeout=30, check_same_thread=False)
        self._conn.create_function("add_cost", 2, _add_cost)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=30000")
        # Foreign keys off while the schema migration rebuilds tables; a
        # no-op inside a transaction, so it must run before any BEGIN.
        self._conn.execute("PRAGMA foreign_keys=OFF")
        self._pending = None
        self._subscribers = []
        self._lookup_offers = {}
        self._read_claims = {}
        self._lookup_prior = {}
        self.service_slots = 1
        self.executor_slots = 1
        self._countdowns = {}
        self.active_sends = {}
        self._sub_lock = threading.Lock()
        with self._lock:
            migrated = self._migrate_nullable_limits()
            self._conn.executescript(SCHEMA)
            self._conn.executescript(pages.SCHEMA)
            self._ensure_column("runs", "unpriced", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column("attempts", "turn", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column("attempts", "turn_price", "REAL NOT NULL DEFAULT 0")
            self._ensure_column("attempts", "unpriced", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column("attempts", "needs_call", "INTEGER NOT NULL DEFAULT 1")
            # Before this schema an old client could settle directly without
            # recording a dispatch. Preserve the possible spend first, even
            # when legacy no-call holds cannot be distinguished. Mark inferred
            # turns in the same transaction so a later open cannot spend twice.
            self._conn.execute("BEGIN IMMEDIATE")
            # A legacy cancellation could subtract a non-call reservation.
            # Dispatched calls remain spent even when that lost a hold.
            self._conn.execute(
                "UPDATE runs SET calls_reserved=calls_made WHERE calls_reserved<calls_made"
            )
            self._conn.execute("""
                WITH charges AS (
                    SELECT run_id, COUNT(*) settled FROM attempts
                    WHERE status='charged' AND started_at IS NULL AND needs_call=1 AND turn=0
                    GROUP BY run_id
                )
                UPDATE runs SET
                    calls_made = calls_made + (SELECT settled FROM charges WHERE run_id=runs.id),
                    calls_reserved = MAX(calls_reserved, calls_made +
                        (SELECT settled FROM charges WHERE run_id=runs.id))
                WHERE id IN (SELECT run_id FROM charges)
                """)
            self._conn.execute("""
                UPDATE attempts SET turn=1
                WHERE status='charged' AND started_at IS NULL AND needs_call=1 AND turn=0
                """)
            # Old schemas kept only the aggregate. Never infer which of
            # several outstanding reservations owned a missing hold.
            self._conn.execute("""
                UPDATE attempts SET needs_call=(
                    SELECT CASE WHEN calls_reserved=calls_made THEN 0 ELSE -1 END
                    FROM runs WHERE runs.id=attempts.run_id
                ) WHERE status='reserved' AND needs_call!=0 AND run_id IN (
                    SELECT runs.id FROM runs JOIN attempts a ON runs.id=a.run_id
                    WHERE a.status='reserved' AND a.needs_call!=0 GROUP BY runs.id
                    HAVING COUNT(*) > calls_reserved-calls_made
                )""")
            self._ensure_column("time_checkpoints", "monotonic", "REAL")
            self._ensure_column("tasks", "paged", "TEXT")
            self._ensure_column("workers", "est_cost_per_call", "REAL")
            self._ensure_column("workers", "provider", "TEXT")
            self._ensure_column("workers", "reasoning", "TEXT NOT NULL DEFAULT 'auto'")
            self._ensure_column("workers", "credential_source", "TEXT")
            self._ensure_column("workers", "ollama", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column("tasks", "repair_spec", "TEXT")
            self._ensure_column("runs", "title", "TEXT")
            self._ensure_column("tasks", "expected", "TEXT")
            self._ensure_column("tasks", "document", "TEXT")
            self._ensure_column("tasks", "digest", "TEXT")
            self._ensure_column("tasks", "inputs_changed", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column("tasks", "source_notes", "TEXT")
            self._ensure_column("tasks", "context_window", "INTEGER")
            self._ensure_column("tasks", "reply_name", "TEXT")
            self._ensure_column("tasks", "page_plan", "TEXT")
            self._conn.commit()
        if migrated:
            self.log_event(
                None, None, "schema_migrated", {"table": "runs", "change": "nullable run limits"}
            )
        self._conn.execute("PRAGMA foreign_keys=ON")

    def _migrate_nullable_limits(self):
        """A null limit is unlimited. Preserve existing budgets and task references."""
        cols = self._conn.execute("PRAGMA table_info(runs)").fetchall()
        if not cols:
            return False
        notnull = {row[1]: row[3] for row in cols}
        if not any(notnull.get(k) for k in ("cloud_budget", "max_calls")):
            return False
        defs = []
        for row in cols:
            _cid, name, ctype, nn, dflt, pk = row
            if name in ("cloud_budget", "max_calls"):
                nn = 0
            part = f'"{name}" {ctype or "BLOB"}'
            if pk:
                part += " PRIMARY KEY"
            elif nn:
                part += " NOT NULL"
            if dflt is not None:
                part += f" DEFAULT ({dflt})"
            defs.append(part)
        names = [row[1] for row in cols]
        col_list = ", ".join(f'"{n}"' for n in names)
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            self._conn.execute(f"CREATE TABLE runs_migration ({', '.join(defs)})")
            self._conn.execute(
                f"INSERT INTO runs_migration ({col_list}) SELECT {col_list} FROM runs"
            )
            self._conn.execute("DROP TABLE runs")
            self._conn.execute("ALTER TABLE runs_migration RENAME TO runs")
            self._conn.execute("COMMIT")
        except Exception:
            try:
                self._conn.execute("ROLLBACK")
            except Exception:
                pass
            raise
        return True

    def _ensure_column(self, table, column, decl):
        cols = {row[1] for row in self._conn.execute(f"PRAGMA table_info({table})")}
        if column not in cols:
            self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")

    @contextmanager
    def atomic(self):
        """Group state transitions and publish their events only after commit."""
        with self._lock:
            if self._pending is not None:
                yield
                return
            # Lookup offers are in-memory admission state under the same lock.
            # Restore them even when SQLite fails during the outer commit.
            snapshots = (
                self._lookup_offers.copy(),
                self._read_claims.copy(),
                self._lookup_prior.copy(),
            )
            # Natural deadline observations still apply when unrelated work fails.
            # Restore only timers explicitly replaced by a rolled-back extension.
            self._renewed_clocks = {}
            try:
                with self._conn:
                    self._conn.execute("BEGIN IMMEDIATE")
                    pending = self._pending = []
                    yield
            except BaseException:
                self._lookup_offers, self._read_claims, self._lookup_prior = snapshots
                for key, prior in self._renewed_clocks.items():
                    if prior is None:
                        self._countdowns.pop(key, None)
                    else:
                        self._countdowns[key] = prior
                raise
            finally:
                self._pending = None
                self._renewed_clocks.clear()
        for event in pending:
            self._publish(event)

    def close(self):
        with self._lock:
            self._conn.close()

    # -- event bus -------------------------------------------------------
    def subscribe(self, callback):
        """Register callback(event_dict), invoked after each committed event."""
        with self._sub_lock:
            self._subscribers.append(callback)

    def unsubscribe(self, callback):
        with self._sub_lock:
            try:
                self._subscribers.remove(callback)
            except ValueError:
                pass

    def _publish(self, event):
        with self._sub_lock:
            subs = list(self._subscribers)
        for cb in subs:
            try:
                cb(event)
            except Exception:
                pass  # a dead subscriber must not break the ledger

    # -- runs ----------------------------------------------------------------
    def create_run(
        self,
        goal,
        check_spec=None,
        check_cmd=None,
        cloud_budget=0.0,
        max_calls=8,
        deadline_s=None,
        run_id=None,
        title=None,
    ):
        """cloud_budget: finite cap (hard) or None for unlimited. A finite cap
        also rules out workers whose maximum charge is unknown."""
        if cloud_budget is not None and (not math.isfinite(cloud_budget) or cloud_budget < 0):
            raise ValueError("Invalid cloud budget")
        if (max_calls is not None and (type(max_calls) is not int or max_calls < 1)) or (
            deadline_s is not None and (deadline_s <= 0 or not math.isfinite(deadline_s))
        ):
            raise ValueError("Use a positive call limit and deadline")
        rid = run_id or new_id("run")
        now = time.time()
        deadline = now + deadline_s if deadline_s else None
        with self.atomic():
            self._conn.execute(
                "INSERT INTO runs (id, title, goal, check_spec, check_cmd, cloud_budget,"
                " max_calls, deadline, status, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    rid,
                    title,
                    goal,
                    check_spec,
                    check_cmd,
                    float(cloud_budget) if cloud_budget is not None else None,
                    int(max_calls) if max_calls is not None else None,
                    deadline,
                    RUN_ACTIVE,
                    now,
                    now,
                ),
            )
        self.log_event(
            rid,
            None,
            "run_created",
            {"goal": goal, "cloud_budget": cloud_budget, "max_calls": max_calls},
        )
        return rid

    def get_run(self, run_id):
        with self._lock:
            row = self._conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        return dict(row) if row else None

    def list_runs(self, active_only=False):
        with self._lock:
            query = "SELECT * FROM runs"
            if active_only:
                query += " WHERE status='running'"
            rows = self._conn.execute(query + " ORDER BY created_at").fetchall()
        return [dict(r) for r in rows]

    def renew_limits(self, run_id, calls, duration, *, boundary=None):
        from .continuation import project

        with self.atomic():
            now = time.time()
            run = self.get_run(run_id)
            limits = project(run, calls, duration, now)
            deadline = limits["deadline"]
            self._conn.execute(
                "UPDATE runs SET max_calls=?, deadline=?, updated_at=? WHERE id=?",
                (limits["max_calls"], deadline, now, run_id),
            )
            # An explicit renewal is a new clock even if the wall expiry repeats.
            self._conn.execute("DELETE FROM time_checkpoints WHERE run_id=?", (run_id,))
            for key in {(run_id, run["deadline"]), (run_id, deadline)}:
                self._renewed_clocks.setdefault(key, self._countdowns.pop(key, None))
            if deadline is not None:
                self._countdowns[(run_id, deadline)] = time.monotonic() + duration
                self.remaining_time(run_id, checkpoint=True)
            self.log_event(run_id, None, "limits_updated", dict(**limits, boundary=boundary))

    def attempts_since_continue(self, task_id, kind=None, *, failed_only=False):
        with self._lock:
            return self._conn.execute(
                """
                SELECT COUNT(*) FROM attempts WHERE task_id=? AND (? IS NULL OR kind=?)
                AND status NOT IN ('reserved','cancelled')
                AND (? = 0 OR (status='failed' AND started_at IS NOT NULL))
                AND id IN (
                    SELECT json_extract(detail,'$.attempt') FROM events
                    WHERE task_id=? AND type='reserve'
                    AND id>COALESCE((SELECT MAX(id) FROM events WHERE task_id=? AND type='continued'),0)
                )
                """,
                (task_id, kind, kind, failed_only, task_id, task_id),
            ).fetchone()[0]

    def set_run_status(self, run_id, status, error=None):
        with self.atomic():
            self._conn.execute(
                "UPDATE runs SET status=?, error=?, updated_at=? WHERE id=?",
                (status, error, time.time(), run_id),
            )
        self.log_event(run_id, None, "run_status", {"status": status, "error": error})

    # -- tasks -----------------------------------------------------------------
    def create_task(
        self,
        run_id,
        title,
        goal,
        parent_id=None,
        check_spec=None,
        check_cmd=None,
        worker_id=None,
        tier=None,
        task_id=None,
        workspace=None,
        repair_spec=None,
        expected=None,
        document=None,
        paged=None,
        digest=None,
        source_notes=None,
        window=None,
        reply_name=None,
    ):
        tid = task_id or new_id("task")
        now = time.time()
        with self.atomic():
            self._conn.execute(
                "INSERT INTO tasks (id, run_id, parent_id, title, goal, check_spec,"
                " check_cmd, worker_id, tier, status, created_at, updated_at, workspace, repair_spec, expected)"
                " VALUES (?,?,?,?,?,?,?,?,?,'ready',?,?,?,?,?)",
                (
                    tid,
                    run_id,
                    parent_id,
                    title,
                    goal,
                    check_spec,
                    check_cmd,
                    worker_id,
                    tier,
                    now,
                    now,
                    workspace,
                    json.dumps(repair_spec) if repair_spec else None,
                    json.dumps(expected) if expected else None,
                ),
            )
            if reply_name:
                self._conn.execute("UPDATE tasks SET reply_name=? WHERE id=?", (reply_name, tid))
            if paged:
                self._conn.execute("UPDATE tasks SET paged=? WHERE id=?", (json.dumps(paged), tid))
            if window:
                self._conn.execute(
                    "UPDATE tasks SET source_notes=?,context_window=? WHERE id=?",
                    (source_notes, window, tid),
                )
            if document or digest:
                self._conn.execute(
                    "UPDATE tasks SET document=?, digest=? WHERE id=?",
                    (json.dumps(document) if document else None, digest, tid),
                )
            if parent_id is None:
                self._conn.execute("UPDATE runs SET root_task_id=? WHERE id=?", (tid, run_id))
        self.log_event(run_id, tid, "task_created", {"title": title, "parent": parent_id})
        return tid

    def set_page_plan(self, task_id, plan):
        with self.atomic():
            self._conn.execute(
                "UPDATE tasks SET page_plan=? WHERE id=?", (json.dumps(plan), task_id)
            )

    def get_task(self, task_id):
        with self._lock:
            row = self._conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        return dict(row) if row else None

    def list_tasks(self, run_id=None, parent_id=None):
        q = "SELECT * FROM tasks"
        cond, args = [], []
        if run_id is not None:
            cond.append("run_id=?")
            args.append(run_id)
        if parent_id is not None:
            cond.append("parent_id=?")
            args.append(parent_id)
        if cond:
            q += " WHERE " + " AND ".join(cond)
        q += " ORDER BY created_at, id"
        with self._lock:
            rows = self._conn.execute(q, args).fetchall()
        return [dict(r) for r in rows]

    def stopped_document(self, rid, attempt=None):
        """Bar queued sends and continuations once a required document node fails."""
        with self._lock:
            if attempt in self.active_sends:
                # Already-sent work settles normally and keeps its charge.
                return None
            row = self._conn.execute(
                "SELECT id FROM tasks WHERE run_id=? AND document IS NOT NULL "
                "AND status IN ('blocked','failed','halted') ORDER BY id LIMIT 1",
                (rid,),
            ).fetchone()
            return row["id"] if row else None

    def runnable_tasks(self, rid):
        """Skip settled tasks and already-waiting parents until their inputs settle."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT t.* FROM tasks t WHERE t.run_id=? AND
                (t.status IN ('ready','repair') OR
                 (t.status='waiting' AND NOT EXISTS (
                    SELECT 1 FROM tasks c WHERE (c.parent_id=t.id OR c.id=t.digest)
                    AND c.status IN ('ready','repair','running','checking','waiting')
                 ))) ORDER BY t.created_at, t.id""",
                (rid,),
            ).fetchall()
            return [dict(r) for r in rows]

    def pending_tasks(self, rid):
        with self._lock:
            return (
                self._conn.execute(
                    "SELECT 1 FROM tasks WHERE run_id=? AND status IN "
                    "('ready','repair','running','checking','waiting','needs_test') LIMIT 1",
                    (rid,),
                ).fetchone()
                is not None
            )

    def remaining_time(self, rid, *, checkpoint=False):
        """A backwards clock jump cannot extend a running or recovered submission."""
        with self._lock:
            row = self._conn.execute("SELECT deadline FROM runs WHERE id=?", (rid,)).fetchone()
            if row is None or row[0] is None:
                return None
            expiry = row[0]
            now, mono = time.time(), time.monotonic()
            key = (rid, expiry)
            left = expiry - now
            if key not in self._countdowns:
                saved = self._conn.execute(
                    "SELECT at,residual,monotonic FROM time_checkpoints WHERE run_id=? AND expiry=?",
                    key,
                ).fetchone()
                if saved:
                    left = min(left, saved[1]) if now >= saved[0] else 0
                    if saved[2] is not None:
                        left = min(left, saved[1] - (mono - saved[2])) if mono >= saved[2] else 0
            else:
                left = min(left, self._countdowns[key] - mono)
            self._countdowns[key] = mono + left
            if checkpoint:
                with self.atomic():
                    self._conn.execute(
                        "INSERT OR REPLACE INTO time_checkpoints VALUES(?,?,?,?,?)",
                        (*key, now, left, mono),
                    )
            return left

    def write_pending(self, rid, *, reopen=False):
        """Only a successful workspace write in this root attempt covers the held turn."""
        with self._lock:
            return bool(
                self._conn.execute(
                    """
                SELECT 1 FROM runs r JOIN tasks t ON t.id=r.root_task_id
                JOIN submissions s ON s.run_id=r.id WHERE r.id=? AND (? OR t.status IN ('ready','repair','waiting','running'))
                AND EXISTS(SELECT 1 FROM submission_events WHERE submission=s.id AND kind='write_required')
                AND (? OR NOT EXISTS(SELECT 1 FROM submission_events e JOIN attempts a
                    ON a.id=json_extract(e.data,'$.role.attempt') WHERE e.submission=s.id
                    AND e.kind='tool_result' AND a.task_id=t.id AND a.status='dispatched'
                    AND json_extract(e.data,'$.tool')='write_file'
                    AND json_extract(e.data,'$.write_complete')=1
                    AND json_extract(e.data,'$.write.sha256') IS NOT NULL))
            """,
                    (rid, reopen, reopen),
                ).fetchone()
            )

    def reads_due(self, rid):
        """A general lookup may be delegated. Scoped lookups belong to their readers."""
        with self._lock:
            rows = self._conn.execute(
                """
              SELECT e.kind,e.data FROM submission_events AS e JOIN submissions AS s ON s.id=e.submission
              WHERE s.run_id=? AND e.kind IN ('discovery','assigned_reads','source_read','source_supplied','revised_reads') ORDER BY e.id
            """,
                (rid,),
            ).fetchall()
        due = {}
        if not rows:
            return due
        root = self.get_run(rid)["root_task_id"]

        def owner(key):
            if key == "root":
                return None
            if key.startswith("root/"):
                return root + key[4:]
            return f"{rid}:{key}"

        for kind, raw in rows:
            data = json.loads(raw)
            if kind == "assigned_reads":
                due = {
                    owner(key): (files if isinstance(files, dict) else dict(files=files))
                    for key, files in data["tasks"].items()
                }
            elif kind == "revised_reads":
                due = {(None if key == "*" else key): item for key, item in data["tasks"].items()}
            elif kind == "discovery":
                if not any(
                    set(item.get("files") or ()) & set(data.get("files", ()))
                    for item in due.values()
                ):
                    due[None] = dict(files=data.get("files"))
            elif kind == "source_supplied":
                due.pop(None, None)
            else:
                key = data.get("assigned")
                item = due.get(key, {})
                if item.get("offsets"):
                    item["offsets"] = [
                        n for n in item["offsets"] if not data["start"] <= n < data["end"]
                    ]
                    if item["offsets"]:
                        continue
                due.pop(key, None)
        return due

    def discovery_pending(self, rid):
        return bool(self.reads_due(rid))

    def unclaimed_reads(self, rid):
        """Charged continuations hold their read until a reply or interruption."""
        with self._lock:
            return set(self.reads_due(rid)) - {
                key for owner, key in self._read_claims.values() if owner == rid
            }

    def unfinished(self, rid, *, reopen=(), document_services=None, write_roles=None):
        """Rebuild the live dependency graph, including reserved reviews and browser judgments."""
        with self._lock:
            rows = self._conn.execute(
                """SELECT t.id,t.parent_id,t.digest,t.status,t.inputs_changed,t.check_spec,t.expected,t.check_cmd,t.reply_name,
                   t.document,t.document IS NOT NULL AS reader,t.page_plan,a.id AS attempt,a.kind
                   FROM tasks t LEFT JOIN attempts a ON t.id=a.task_id
                   AND a.status IN ('reserved','dispatched')
                   WHERE t.run_id=? AND t.status IN ('ready','repair','waiting','running','checking')
                   ORDER BY t.id, a.kind='verify'""",
                (rid,),
            ).fetchall()
            # A sibling can request a lookup between a producer's charge and
            # its transition to checking. Count its delivered work only once.
            delivered = set()
            for row in rows:
                if not row["reader"] or row["status"] != TASK_RUNNING or row["attempt"]:
                    continue
                producer = self.current_producer(row["id"])
                if (
                    producer
                    and producer["status"] == ATTEMPT_CHARGED
                    and producer["kind"] in ("solve", "integrate", "repair")
                    and self._conn.execute(
                        "SELECT 1 FROM receipts WHERE attempt_id=?", (producer["id"],)
                    ).fetchone()
                ):
                    delivered.add(row["id"])
        reopen = set(reopen) | {row["id"] for row in rows if row["inputs_changed"]}
        groups = {}
        children = {}
        for row in rows:
            groups.setdefault(row["id"], []).append(row)
            children.setdefault(row["parent_id"], set()).add(row["id"])
            if row["digest"]:
                children.setdefault(row["id"], set()).add(row["digest"])
        routes = {}
        with self._lock:
            due = self.unclaimed_reads(rid)
        for tid, rows in groups.items():
            row = rows[0]
            page = resources.html_output(row["reply_name"])
            active = [(r["attempt"], r["kind"]) for r in rows if r["attempt"]]
            reviewed = row["check_spec"] and not row["expected"] and not row["check_cmd"]
            ops = []
            if tid in reopen:
                active = []
            if row["page_plan"] and json.loads(row["page_plan"]).get("pending"):
                ops.append(active[0] if active else (tid + "/plan", "plan"))
                active = []
            if active:
                for aid, kind in active:
                    ops.append(
                        (
                            aid,
                            "read"
                            if row["reader"] and kind != "verify"
                            else "solve"
                            if kind == "integrate"
                            else kind,
                        )
                    )
            elif tid in reopen or row["status"] != "checking" or ops:
                if (tid not in delivered or tid in reopen or ops) and not (
                    row["page_plan"] and json.loads(row["page_plan"]).get("relink")
                ):
                    ops.append((tid + "/produce", "read" if row["reader"] else "solve"))
                if reviewed:
                    ops.append((tid + "/check", "verify"))
            if page and (
                tid in reopen
                or row["status"] != "checking"
                or any(a.endswith("-review") for a, k in active)
            ):
                ops.append((tid + "/browser", "verify"))
            if not row["parent_id"] and ops:
                pending = self.write_pending(rid, reopen=tid in reopen)
                if pending:
                    if write_roles:
                        ops[0] = (ops[0][0], write_roles[0])
                    ops.insert(1, (tid + "/write", write_roles[1] if write_roles else "solve"))
                elif (
                    write_roles
                    and ops[0][1] in ("solve", "repair")
                    and self.write_pending(rid, reopen=True)
                ):
                    # A successful write consumes the extra turn. Only the
                    # acknowledgement and any required review remain.
                    ops[0] = (ops[0][0], write_roles[1])
            if ops:
                for key in sorted(due, key=str):
                    if (key and key.partition("/")[0] == tid) or (
                        not row["parent_id"] and key is None
                    ):
                        ops.insert(1, ((key or tid) + "/discovery", "read"))
            if document_services is not None and row["document"]:
                service = resources.document_service(json.loads(row["document"]))
                for key, op in ops:
                    if op == "read" and not key.endswith("/discovery"):
                        document_services[key] = service
            routes[tid] = ops
        graph = {}
        for tid, ops in routes.items():
            deps = tuple(routes[c][-1][0] for c in sorted(children.get(tid, ())) if routes.get(c))
            for key, role in ops:
                graph[key] = (role, deps)
                deps = (key,)
        return graph

    def available_calls(self, run):
        """Linked jobs pin every branch to the same worker and price."""
        calls = None if run["max_calls"] is None else run["max_calls"] - run["calls_reserved"]
        if run["cloud_budget"] is not None and self.has_submission(run["id"]):
            owner = self.get_task(run["root_task_id"])
            worker = self.get_worker(owner["worker_id"]) if owner else None
            if worker:
                cash = resources.cash_calls(
                    run["cloud_budget"],
                    worker["est_cost_per_call"],
                    run["budget_charged"],
                    run["budget_reserved"],
                )
                if cash is not None:
                    return cash if calls is None else min(calls, cash)
        return calls

    def can_fund(self, rid, count):
        available = self.available_calls(self.get_run(rid))
        return available is None or available >= count

    def unfunded_calls(self, rid, *, reopen=()):
        """An invalidation frees its unsent holds, never a dispatched call."""
        graph = self.unfinished(rid, reopen=reopen)
        return self.remaining_calls(rid, graph)

    def remaining_calls(self, rid, graph):
        """Apply holds to a single snapshot without rebuilding its task graph."""
        funded = sum(
            att["needs_call"] == 1
            and (
                att["status"] == ATTEMPT_RESERVED
                or (att["status"] == ATTEMPT_DISPATCHED and att["id"] in graph)
            )
            for att in self.list_attempts(run_id=rid)
        )
        return max(0, len(graph) - funded)

    def require_reopen_budget(self, rid, *, reopen=()):
        """Check a proposed revision inside its transaction, before invalidating prior work."""
        if self.has_submission(rid):
            required = self.unfunded_calls(rid, reopen=reopen)
            if not self.can_fund(rid, required):
                raise ValueError(
                    f"Reopening this work needs {required} calls. Check the remaining budget before continuing."
                )

    def mandatory_roles(self, rid, current):
        return [op for key, (op, _) in self.unfinished(rid).items() if key != current]

    def mandatory_calls(self, rid, current):
        return 1 + len(self.mandatory_roles(rid, current))

    def offer_lookups(self, attempt, rid, limit):
        # One process holds the controller lock. Offers are transient, never charges.
        with self._lock:
            held = sum(n for run_id, n in self._lookup_offers.values() if run_id == rid)
            available = self.document_spare_calls(rid)
            count = min(limit, max(0, available - held)) if available is not None else limit
            self._lookup_offers[attempt] = (rid, count)
            return count

    def release_lookups(self, attempt):
        with self._lock:
            self._lookup_offers.pop(attempt, None)
            self._read_claims.pop(attempt, None)
            self._lookup_prior.pop(attempt, None)

    def document_spare_calls(self, rid, task=None):
        """Do not offer optional lookups at the expense of unstarted tree nodes."""
        with self._lock:
            run = self.get_run(rid)
            available = self.available_calls(run)
            if available is None:
                return None
            if self.has_submission(rid):
                # next_round assigns the remaining reads individually. Everything
                # else in the graph, including a pending page writer, stays held.
                reads = self.unclaimed_reads(rid)
                if task is not None:
                    # An assigned read for a sibling cannot fund this turn.
                    reads = {key for key in reads if key is None or key.partition("/")[0] == task}
                remaining = self.unfunded_calls(rid) - len(reads)
                return max(0, available - max(0, remaining))
            remaining = (
                self._conn.execute(
                    "SELECT SUM(CASE WHEN page_plan IS NOT NULL AND json_extract(page_plan,'$.relink') IS NOT NULL THEN 1 "
                    "WHEN check_spec IS NOT NULL AND expected IS NULL "
                    "AND check_cmd IS NULL THEN 2 ELSE 1 END) FROM tasks WHERE run_id=? "
                    "AND (status IN ('ready','repair','waiting') OR (status='running' AND "
                    "NOT EXISTS (SELECT 1 FROM attempts WHERE task_id=tasks.id AND "
                    "attempts.status IN ('reserved','dispatched','charged') AND "
                    "(attempts.status IN ('reserved','dispatched') OR attempts.id IN ("
                    "SELECT json_extract(e.detail,'$.attempt') FROM events e WHERE e.task_id=tasks.id "
                    "AND e.type='reserve' AND e.id>COALESCE((SELECT MAX(id) FROM events "
                    "WHERE task_id=tasks.id AND type='task_status'),0))))))",
                    (rid,),
                ).fetchone()[0]
                or 0
            )
            return max(0, available - remaining)

    def document_nodes(self, rid):
        with self._lock:
            return self._conn.execute(
                "SELECT id, parent_id, document, status FROM tasks WHERE run_id=? "
                "AND document IS NOT NULL ORDER BY id",
                (rid,),
            ).fetchall()

    def published_summary(self, tid):
        """Read the receipt of the published version, never a mutable workspace."""
        with self._lock:
            row = self._conn.execute(
                "SELECT detail FROM events WHERE task_id=? AND type='artifact_published' "
                "ORDER BY id DESC LIMIT 1",
                (tid,),
            ).fetchone()
            if not row:
                return None, None
            version = json.loads(row[0])["attempt"]
            return version, self.get_receipt(version)

    def link_summary(self, consumer, producer, version):
        with self.atomic():
            self._conn.execute(
                "INSERT OR REPLACE INTO summary_reads VALUES(?,?,?)",
                (consumer["task_id"], producer, version),
            )

    def affected(self, tasks, targets):
        """Include optional cross-branch reads without creating scheduling cycles."""
        with self._lock:
            if not tasks:
                return set()
            rid = next(iter(tasks.values()))["run_id"]
            reads = self._conn.execute(
                "SELECT producer,consumer FROM summary_reads "
                "JOIN tasks ON tasks.id=consumer WHERE tasks.run_id=?",
                (rid,),
            ).fetchall()
            return affected_tasks(tasks, targets, reads)

    def set_task_status(self, task_id, status, error=None, *, reopen=False):
        with self.atomic():
            if not reopen and self.get_task(task_id)["status"] == TASK_HALTED:
                return
            if status != TASK_DONE:
                pages.withdraw(self._conn, task_id)
            if status == TASK_RUNNING:
                self._conn.execute("DELETE FROM summary_reads WHERE consumer=?", (task_id,))
                self._conn.execute("UPDATE tasks SET inputs_changed=0 WHERE id=?", (task_id,))
            self._conn.execute(
                "UPDATE tasks SET status=?, error=?, updated_at=? WHERE id=?",
                (status, error, time.time(), task_id),
            )
        task = self.get_task(task_id)
        if task:
            self.log_event(
                task["run_id"], task_id, "task_status", {"status": status, "error": error}
            )

    def claim_task(self, task_id, from_status, to_status):
        """Atomically transition a task's status; True if this caller won.

        Used to ensure exactly one dispatcher acts on a ready task even when
        the tick loop and worker-thread callbacks run concurrently.
        """
        with self.atomic():
            cur = self._conn.execute(
                "UPDATE tasks SET status=?, updated_at=? WHERE id=? AND status=?",
                (to_status, time.time(), task_id, from_status),
            )
            won = cur.rowcount == 1
            if won:
                self.log_event(
                    self.get_task(task_id)["run_id"],
                    task_id,
                    "task_claimed",
                    {"from": from_status, "to": to_status},
                )
        return won

    # -- budget ledger ---------------------------------------------------------
    def reserve(self, run_id, task_id, attempt_id, worker_id, kind, est_cost, needs_call=True):
        """Atomically reserve est_cost cash + one call slot for an attempt.

        Returns True if the reservation succeeded, False if the run budget,
        call limit, or halt state forbids it. All mutations happen in one
        IMMEDIATE transaction so concurrent siblings cannot overspend.
        """
        if type(needs_call) is not bool:
            raise ValueError("Expected a boolean call requirement")
        unpriced = est_cost is None
        est_cost = 0.0 if unpriced else float(est_cost)
        if not math.isfinite(est_cost) or est_cost < 0:
            raise ValueError("Invalid cost")
        with self.atomic():
            run = self._conn.execute(
                "SELECT status, deadline, cloud_budget, max_calls, budget_reserved,"
                " budget_charged, calls_reserved, calls_made"
                " FROM runs WHERE id=?",
                (run_id,),
            ).fetchone()
            task = self.get_task(task_id)
            if (
                not run
                or run["status"] != RUN_ACTIVE
                or not task
                or task["run_id"] != run_id
                or task["status"] in TERMINAL_TASK
                or (run["deadline"] and self.remaining_time(run_id) <= 0)
            ):
                return False
            if needs_call and exceeds_calls(run):
                self.log_event(
                    run_id,
                    task_id,
                    "budget_rejected",
                    {"attempt": attempt_id, "reason": "max_calls"},
                )
                return False
            if (unpriced and run["cloud_budget"] is not None) or _exceeds_budget(run, est_cost):
                self.log_event(
                    run_id,
                    task_id,
                    "budget_rejected",
                    {"attempt": attempt_id, "reason": "cloud_budget", "est_cost": est_cost},
                )
                return False
            now = time.time()
            self._conn.execute(
                "INSERT INTO attempts (id, run_id, task_id, worker_id, kind,"
                " status, est_cost, created_at, needs_call, unpriced) VALUES (?,?,?,?,?, 'reserved', ?, ?, ?, ?)",
                (attempt_id, run_id, task_id, worker_id, kind, est_cost, now, needs_call, unpriced),
            )
            self._conn.execute(
                "UPDATE runs SET budget_reserved = add_cost(budget_reserved, ?),"
                " calls_reserved = calls_reserved + ?, unpriced=unpriced+?, updated_at=?"
                " WHERE id=?",
                (est_cost, 1 if needs_call else 0, unpriced, now, run_id),
            )
            self._conn.execute(
                "UPDATE tasks SET attempts_made = attempts_made + 1, updated_at=? WHERE id=?",
                (now, task_id),
            )
            self.log_event(
                run_id,
                task_id,
                "reserve",
                {
                    "attempt": attempt_id,
                    "est_cost": est_cost,
                    "kind": kind,
                    "needs_call": needs_call,
                    "unpriced": unpriced,
                },
            )
        return True

    def next_round(self, attempt_id, cost, *, lookup=False, discovery=None, review=None):
        """Account for another HTTP completion in the same tool loop."""
        with self.atomic():
            attempt = self.get_attempt(attempt_id)
            run = self.get_run(attempt["run_id"])
            if cost is None and attempt["unpriced"] and run["cloud_budget"] is None:
                cost = 0.0
            if cost is None or not math.isfinite(cost) or cost < 0:
                raise ValueError("Invalid continuation cost")
            task = self.get_task(attempt["task_id"])
            if (
                attempt["status"] != ATTEMPT_DISPATCHED
                or run["status"] != RUN_ACTIVE
                or (
                    task["status"] != TASK_RUNNING
                    and not (task["status"] == TASK_CHECKING and attempt["kind"] == "verify")
                )
                or (run["deadline"] and self.remaining_time(run["id"]) <= 0)
            ):
                return False
            if review is not None and (
                attempt["kind"] != "verify"
                or attempt["turn"] != 1
                or not self.can_fund(run["id"], self.unfunded_calls(run["id"]) + 1)
            ):
                return False
            # A tool fallback is optional even if it isn't a document lookup.
            claim = None
            if self.has_submission(run["id"]):
                spare = self.document_spare_calls(run["id"])
                unclaimed = self.unclaimed_reads(run["id"])
                if discovery and discovery["assigned"] in unclaimed:
                    claim = (run["id"], discovery["assigned"])
                if spare is not None and (spare == 0 or (not claim and spare <= len(unclaimed))):
                    return False
            if exceeds_calls(run) or _exceeds_budget(run, cost):
                return False
            previous = (
                attempt["turn"] + 1,
                self._lookup_offers.get(attempt_id),
                self._read_claims.get(attempt_id),
            )
            if lookup:
                rid, offered = self._lookup_offers.get(attempt_id, (None, 0))
                if not offered or self.document_spare_calls(rid) == 0:
                    return False
                self._lookup_offers[attempt_id] = (rid, offered - 1)
            self._conn.execute(
                "UPDATE attempts SET turn=turn+1, turn_price=?, est_cost=add_cost(est_cost, ?) WHERE id=?",
                (cost, cost, attempt_id),
            )
            self._conn.execute(
                "UPDATE runs SET calls_reserved=calls_reserved+1, calls_made=calls_made+1,"
                " budget_reserved=add_cost(budget_reserved, ?) WHERE id=?",
                (cost, run["id"]),
            )
            if lookup or claim:
                self._lookup_prior[attempt_id] = previous
            if claim:
                self._read_claims[attempt_id] = claim
            self.log_event(
                run["id"],
                task["id"],
                "review_round" if review else "tool_round",
                dict(review or {}, attempt=attempt_id, cost=cost),
            )
            return True

    def has_submission(self, run_id):
        with self._lock:
            return (
                self._conn.execute("SELECT 1 FROM submissions WHERE run_id=?", (run_id,)).fetchone()
                is not None
            )

    def transport_turns(self, rid):
        with self._lock:
            return [
                dict(row)
                for row in self._conn.execute(
                    "SELECT t.* FROM transport_turns t JOIN attempts a ON a.id=t.attempt "
                    "WHERE a.run_id=? ORDER BY t.rowid",
                    (rid,),
                )
            ]

    def bind_turn(self, attempt_id, call):
        """Link the authorized transport intent to its one physical call."""
        with self.atomic():
            att = self.get_attempt(attempt_id)
            if not call or att["status"] != ATTEMPT_DISPATCHED:
                raise ValueError("No live dispatch")
            ordinal = att["turn"]
            self._conn.execute(
                "INSERT INTO transport_turns VALUES(?,?,?,?,'pending')",
                (call, attempt_id, ordinal, att["turn_price"]),
            )
            return ordinal

    def close_turn(self, attempt_id, call):
        """Even a lost reply rules out giving this send back."""
        with self.atomic():
            self._conn.execute(
                "UPDATE transport_turns SET state='spent' "
                "WHERE attempt=? AND call=? AND state='pending'",
                (attempt_id, call),
            )

    def cancel_unsent(self, attempt_id, cost, first, *, call):
        """Reconcile only the current, provably unsent HTTP turn once."""
        with self.atomic():
            att = self.get_attempt(attempt_id)
            if (
                not att
                or att["status"] not in (ATTEMPT_DISPATCHED, ATTEMPT_LATE)
                or att["actual_cost"] is not None
                or first != (att["turn"] == 1)
            ):
                return False
            rid = att["run_id"]
            if cost is None and att["unpriced"]:
                cost = 0.0
            if cost != att["turn_price"]:
                return False
            cancelled = self._conn.execute(
                "UPDATE transport_turns SET state='cancelled' "
                "WHERE attempt=? AND call=? AND ordinal=? AND state='pending'",
                (attempt_id, call, att["turn"]),
            )
            if not cancelled.rowcount:
                return False
            prior = self._lookup_prior.pop(attempt_id, None)
            if prior and prior[0] == att["turn"]:
                for mapping, value in zip((self._lookup_offers, self._read_claims), prior[1:]):
                    if value is None:
                        mapping.pop(attempt_id, None)
                    else:
                        mapping[attempt_id] = value
            cost = att["turn_price"]
            self._conn.execute("UPDATE runs SET calls_made=calls_made-1 WHERE id=?", (rid,))
            if first:
                self._conn.execute(
                    "UPDATE attempts SET status='reserved',started_at=NULL WHERE id=?",
                    (attempt_id,),
                )
                self.release(attempt_id)
            else:
                self._conn.execute(
                    "UPDATE attempts SET est_cost=MAX(0,add_cost(est_cost,-?)) WHERE id=?",
                    (cost, attempt_id),
                )
                self._conn.execute(
                    "UPDATE runs SET calls_reserved=calls_reserved-1,budget_reserved=MAX(0,add_cost(budget_reserved,-?)) WHERE id=?",
                    (cost, rid),
                )
            self.log_event(
                rid,
                att["task_id"],
                "dispatch_cancelled",
                dict(attempt=attempt_id, first=first, call=call),
            )
            return True

    def mark_dispatched(self, attempt_id):
        with self.atomic():
            row = self._conn.execute(
                "SELECT a.status,a.run_id,r.deadline FROM attempts a JOIN tasks t ON t.id=a.task_id "
                "JOIN runs r ON r.id=a.run_id WHERE a.id=? AND r.status='running' AND a.needs_call=1 "
                "AND r.calls_made<r.calls_reserved AND (r.max_calls IS NULL OR r.calls_made<r.max_calls) "
                "AND t.status!='halted' AND (r.deadline IS NULL OR r.deadline>?)",
                (attempt_id, time.time()),
            ).fetchone()
            if (
                row is None
                or row["status"] != ATTEMPT_RESERVED
                or (row["deadline"] and self.remaining_time(row["run_id"], checkpoint=True) <= 0)
            ):
                return False
            self._conn.execute(
                "UPDATE attempts SET status='dispatched', turn=1, turn_price=est_cost, started_at=? WHERE id=?",
                (time.time(), attempt_id),
            )
            att = self._conn.execute(
                "SELECT run_id, task_id FROM attempts WHERE id=?", (attempt_id,)
            ).fetchone()
            self._conn.execute(
                "UPDATE runs SET calls_made = calls_made + 1, updated_at=? WHERE id=?",
                (time.time(), att["run_id"]),
            )
            att = self.get_attempt(attempt_id)
            if att:
                self.log_event(att["run_id"], att["task_id"], "dispatch", {"attempt": attempt_id})
        return True

    @staticmethod
    def _is_chargeable(att):
        if att["status"] in (ATTEMPT_RESERVED, ATTEMPT_DISPATCHED):
            return True
        # Late attempts charge exactly once: the first charge sets actual_cost,
        # a replay then sees it non-NULL and is rejected.
        return att["status"] == ATTEMPT_LATE and att["actual_cost"] is None

    def charge(self, attempt_id, actual_cost):
        """Charge-once: move an attempt's reservation into actual spend.

        Returns True if this call performed the charge. A second call for the
        same attempt is a no-op (idempotent replay). A late attempt is charged
        once — its spend is real — but keeps its 'late' status so the result
        is never merged into the run.
        """
        with self.atomic():
            att = self._conn.execute(
                "SELECT status, run_id, task_id, est_cost, actual_cost, needs_call FROM attempts WHERE id=?",
                (attempt_id,),
            ).fetchone()
            if att is None or not self._is_chargeable(att):
                return False
            inferred = actual_cost is None
            actual_cost = att["est_cost"] if inferred else float(actual_cost)
            if not math.isfinite(actual_cost) or actual_cost < 0:
                raise ValueError("Invalid charge")
            # A low-level settlement can arrive without a dispatch callback.
            # Consume the hold exactly once, never leave a phantom reservation.
            if att["status"] == ATTEMPT_RESERVED and att["needs_call"]:
                if att["needs_call"] < 0:
                    raise ValueError("Release ambiguous legacy reservations before dispatch")
                self._conn.execute(
                    "UPDATE runs SET calls_made=calls_made+1 WHERE id=?", (att["run_id"],)
                )
                self.log_event(
                    att["run_id"],
                    att["task_id"],
                    "dispatch",
                    dict(attempt=attempt_id, inferred=True),
                )
            status = att["status"] if att["status"] == ATTEMPT_LATE else ATTEMPT_CHARGED
            self._conn.execute(
                "UPDATE attempts SET status=?, actual_cost=?, finished_at=?, "
                "turn=CASE WHEN needs_call=1 THEN MAX(turn,1) ELSE turn END WHERE id=?",
                (status, actual_cost, time.time(), attempt_id),
            )
            self._conn.execute(
                "UPDATE runs SET budget_reserved = MAX(0, add_cost(budget_reserved, -?)),"
                " budget_charged = add_cost(budget_charged, ?), updated_at=?"
                " WHERE id=?",
                (att["est_cost"], actual_cost, time.time(), att["run_id"]),
            )
            self.log_event(
                att["run_id"],
                att["task_id"],
                "charge",
                {"attempt": attempt_id, "actual_cost": actual_cost, "assumed_maximum": inferred},
            )
        return True

    def release(self, attempt_id):
        """Release a reservation that never dispatched (cancelled/halted/budget)."""
        with self.atomic():
            att = self._conn.execute(
                "SELECT status, run_id, task_id, est_cost, needs_call, unpriced FROM attempts WHERE id=?",
                (attempt_id,),
            ).fetchone()
            if att is None or att["status"] != ATTEMPT_RESERVED:
                return False
            self._conn.execute(
                "UPDATE attempts SET status='cancelled', finished_at=? WHERE id=?",
                (time.time(), attempt_id),
            )
            release = att["needs_call"]
            if release < 0:
                # Release only excess holds after removing this legacy row.
                run = self.get_run(att["run_id"])
                remaining = self._conn.execute(
                    "SELECT COUNT(*) FROM attempts WHERE run_id=? AND status='reserved' AND needs_call!=0",
                    (att["run_id"],),
                ).fetchone()[0]
                release = int(run["calls_reserved"] - run["calls_made"] > remaining)
            self._conn.execute(
                "UPDATE runs SET budget_reserved = MAX(0, add_cost(budget_reserved, -?)),"
                " calls_reserved = MAX(calls_made,calls_reserved - ?), unpriced=unpriced-?, updated_at=?"
                " WHERE id=?",
                (att["est_cost"], release, att["unpriced"], time.time(), att["run_id"]),
            )
            self.log_event(att["run_id"], att["task_id"], "release", {"attempt": attempt_id})
        return True

    def mark_attempt_failed(self, attempt_id, error):
        with self.atomic():
            att = self._conn.execute(
                "SELECT status, run_id, task_id, est_cost FROM attempts WHERE id=?", (attempt_id,)
            ).fetchone()
            if att is None or att["status"] not in (ATTEMPT_RESERVED, ATTEMPT_DISPATCHED):
                return False
            if att["status"] == ATTEMPT_RESERVED:
                self.release(attempt_id)
            else:
                # A failed dispatch may still be billed. Keep the full reservation
                # (including additional tool rounds) spent before authorizing retries.
                self.charge(attempt_id, att["est_cost"])
            self._conn.execute(
                "UPDATE attempts SET status='failed', error=?, finished_at=? WHERE id=?",
                (error, time.time(), attempt_id),
            )
        self.log_event(
            att["run_id"], att["task_id"], "attempt_failed", {"attempt": attempt_id, "error": error}
        )
        return True

    def mark_late(self, attempt_id):
        """Record that a dispatched attempt returned after the run was halted.

        The spend is real and is charged; the result is kept as a receipt but
        must never be merged into the run.
        """
        with self.atomic():
            att = self._conn.execute(
                "SELECT status, run_id, task_id FROM attempts WHERE id=?", (attempt_id,)
            ).fetchone()
            if att is None or att["status"] != ATTEMPT_DISPATCHED:
                return False
            self._conn.execute(
                "UPDATE attempts SET status='late', finished_at=? WHERE id=?",
                (time.time(), attempt_id),
            )
        self.log_event(att["run_id"], att["task_id"], "late_return", {"attempt": attempt_id})
        return True

    # -- attempts / receipts ----------------------------------------------------
    def pending_repair(self, tid):
        """Recover the instruction claimed by a running task before any send."""
        with self._lock:
            rows = self._conn.execute(
                """SELECT detail FROM events WHERE task_id=? AND type='task_status'
                   ORDER BY id DESC LIMIT 2""",
                (tid,),
            ).fetchall()
        if len(rows) == 2:
            current, previous = (json.loads(r[0]) for r in rows)
            if current["status"] == TASK_RUNNING and previous["status"] == TASK_REPAIR:
                return previous.get("error") or ""
        return None

    def current_producer(self, tid):
        """The latest producer reserved since this task entered its current execution."""
        with self._lock:
            row = self._conn.execute(
                """SELECT a.* FROM events e JOIN attempts a
                   ON a.id=json_extract(e.detail,'$.attempt') AND a.task_id=e.task_id
                   WHERE e.task_id=? AND e.type='reserve' AND a.kind!='verify'
                   AND e.id>COALESCE((SELECT MAX(id) FROM events WHERE task_id=? AND type='task_status'),0)
                   ORDER BY e.id DESC LIMIT 1""",
                (tid, tid),
            ).fetchone()
            return dict(row) if row else None

    def get_attempt(self, attempt_id):
        with self._lock:
            row = self._conn.execute("SELECT * FROM attempts WHERE id=?", (attempt_id,)).fetchone()
        return dict(row) if row else None

    def list_attempts(self, run_id=None, task_id=None):
        q = "SELECT * FROM attempts"
        cond, args = [], []
        if run_id is not None:
            cond.append("run_id=?")
            args.append(run_id)
        if task_id is not None:
            cond.append("task_id=?")
            args.append(task_id)
        if cond:
            q += " WHERE " + " AND ".join(cond)
        q += " ORDER BY created_at, id"
        with self._lock:
            rows = self._conn.execute(q, args).fetchall()
        return [dict(r) for r in rows]

    def store_receipt(self, attempt_id, task_id, run_id, content):
        with self.atomic():
            self._conn.execute(
                "INSERT OR IGNORE INTO receipts (attempt_id, task_id, run_id, content,"
                " received_at) VALUES (?,?,?,?,?)",
                (attempt_id, task_id, run_id, content, time.time()),
            )
        self.log_event(run_id, task_id, "receipt", {"attempt": attempt_id})

    def get_receipt(self, attempt_id):
        with self._lock:
            row = self._conn.execute(
                "SELECT content FROM receipts WHERE attempt_id=?", (attempt_id,)
            ).fetchone()
        return row["content"] if row else None

    # -- events / guidance ------------------------------------------------------------
    def log_event(self, run_id, task_id, type_, detail):
        ev = {
            "run_id": run_id,
            "task_id": task_id,
            "type": type_,
            "detail": detail if isinstance(detail, str) else json.dumps(detail, default=str),
            "ts": time.time(),
        }
        with self.atomic():
            if type_ in {
                "reserve",
                "dispatch",
                "tool_round",
                "review_round",
                "release",
                "charge",
                "dispatch_cancelled",
                "limits_updated",
                "budget_rejected",
            } and isinstance(detail, dict):
                from .balances import balance

                ev["detail"] = json.dumps(dict(detail, balance=balance(self.get_run(run_id))))
            cur = self._conn.execute(
                "INSERT INTO events (run_id, task_id, type, detail, ts) VALUES (?,?,?,?,?)",
                (run_id, task_id, type_, ev["detail"], ev["ts"]),
            )
            ev["id"] = cur.lastrowid
            self._pending.append(ev)
        return ev

    def list_events(self, run_id=None, since_id=0, limit=500):
        q = "SELECT * FROM events"
        cond, args = [], []
        if run_id is not None:
            # Older dispatchers recorded claims against a task alone.
            cond.append(
                "(run_id=? OR (run_id IS NULL AND type='task_claimed' AND task_id IN (SELECT id FROM tasks WHERE run_id=?)))"
            )
            args.extend((run_id, run_id))
        if since_id:
            cond.append("id>?")
            args.append(since_id)
        if cond:
            q += " WHERE " + " AND ".join(cond)
        q += " ORDER BY id LIMIT ?"
        args.append(limit)
        with self._lock:
            rows = self._conn.execute(q, args).fetchall()
        return [dict(r) for r in rows]

    def add_guidance(self, run_id, note, task_id=None):
        with self.atomic():
            run = self.get_run(run_id)
            if not run or run["status"] in (RUN_HALTED, RUN_FAILED, RUN_NEEDS_TEST):
                raise ValueError("Run is closed")
            if not note.strip():
                raise ValueError("Enter a guidance note")
            if task_id:
                task = self.get_task(task_id)
                if (
                    not task
                    or task["run_id"] != run_id
                    or task["status"] in (TASK_HALTED, TASK_BLOCKED)
                ):
                    raise ValueError("Task unavailable")
            if run["status"] == RUN_COMPLETED:
                if run["cloud_budget"] is None:
                    raise ValueError("Use Continue to authorize additional remote calls")
                if exceeds_calls(run) or (run["deadline"] and self.remaining_time(run["id"]) <= 0):
                    raise ValueError("No budget or time remaining. Start a new run.")
                self.set_run_status(run_id, RUN_ACTIVE)
            tasks = {t["id"]: t for t in self.list_tasks(run_id=run_id)}
            original = task_id or run["root_task_id"]
            recipients = {original} if original else set()
            # Parent guidance is part of every active child prompt. Those
            # in-flight replies are superseded by the same revision.
            if original == run["root_task_id"] and self.has_submission(run_id):
                recipients.update(
                    tid for tid, t in tasks.items() if t["status"] in (TASK_RUNNING, TASK_CHECKING)
                )
            affected = self.affected(tasks, recipients)
            for target in affected:
                status = tasks[target]["status"]
                if status == TASK_DONE:
                    self.set_task_status(target, TASK_READY)
                elif status in (TASK_RUNNING, TASK_CHECKING):
                    # The dependency may finish its revision before this attempt returns.
                    # Leave the attempt in flight but prevent stale publication.
                    self._conn.execute("UPDATE tasks SET inputs_changed=1 WHERE id=?", (target,))
            self.require_reopen_budget(run_id, reopen=affected)
            row = self._conn.execute(
                "SELECT COALESCE(MAX(revision), 0) + 1 AS next FROM guidance WHERE run_id=?",
                (run_id,),
            ).fetchone()
            cur = self._conn.execute(
                "INSERT INTO guidance (run_id, task_id, note, revision, created_at)"
                " VALUES (?,?,?,?,?)",
                (run_id, task_id, note, row["next"], time.time()),
            )
            gid = cur.lastrowid
        self.log_event(
            run_id, task_id, "guidance", {"id": gid, "revision": row["next"], "note": note}
        )
        return gid

    def list_guidance(self, run_id, unacked_only=False):
        q = "SELECT * FROM guidance WHERE run_id=?"
        if unacked_only:
            q += " AND acked_at IS NULL"
        q += " ORDER BY id"
        with self._lock:
            rows = self._conn.execute(q, (run_id,)).fetchall()
        return [dict(r) for r in rows]

    def ack_guidance(self, guidance_id):
        with self.atomic():
            self._conn.execute(
                "UPDATE guidance SET acked_at=? WHERE id=?", (time.time(), guidance_id)
            )

    # -- workers ----------------------------------------------------------------------------
    def upsert_worker(
        self,
        wid,
        kind,
        name,
        endpoint=None,
        model=None,
        cmd_template=None,
        tier=3,
        enabled=True,
        capabilities=None,
        est_cost_per_call=None,
        provider=None,
        credential_source=None,
        ollama=False,
    ):
        if type(ollama) is not bool:
            raise ValueError("ollama must be boolean")
        if ollama:
            from . import local_ollama

            local_ollama.validate(
                dict(
                    ollama=True,
                    kind=kind,
                    endpoint=endpoint,
                    model=model,
                    provider=provider,
                    credential_source=credential_source,
                    est_cost_per_call=est_cost_per_call,
                )
            )
        now = time.time()
        caps = json.dumps(capabilities or [])
        with self.atomic():
            old = self.get_worker(wid)
            if (
                old
                and (old["ollama"] or ollama)
                and (old["ollama"], old["endpoint"], old["model"]) != (ollama, endpoint, model)
                and self._conn.execute(
                    "SELECT 1 FROM attempts WHERE worker_id=? AND status IN ('reserved','dispatched')"
                    " UNION ALL SELECT 1 FROM tasks t JOIN runs r ON r.id=t.run_id"
                    " WHERE t.worker_id=? AND r.status IN ('running','needs_test')"
                    " AND t.status NOT IN ('done','failed','halted','blocked') LIMIT 1",
                    (wid, wid),
                ).fetchone()
            ):
                raise ValueError(
                    "Cannot replace a dedicated service while tasks are queued or calls are reserved or running"
                )
            if (
                old
                and old["provider"]
                and (provider, model, endpoint, credential_source)
                != (old["provider"], old["model"], old["endpoint"], old["credential_source"])
            ):
                raise ValueError("Register a new worker ID when changing a cloud destination")
            if (
                not wid
                or not name
                or (
                    est_cost_per_call is not None
                    and (not math.isfinite(est_cost_per_call) or est_cost_per_call < 0)
                )
            ):
                raise ValueError("Enter a worker ID, name and valid cost")
            self._conn.execute(
                "INSERT INTO workers (id, kind, name, endpoint, model, cmd_template,"
                " tier, enabled, capabilities, est_cost_per_call, created_at,provider,credential_source,ollama)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(id) DO UPDATE SET kind=excluded.kind, name=excluded.name,"
                " reasoning=CASE WHEN ollama IS excluded.ollama AND endpoint IS excluded.endpoint AND model IS excluded.model AND kind IS excluded.kind THEN reasoning ELSE 'auto' END,"
                " last_test=CASE WHEN ollama IS excluded.ollama AND endpoint IS excluded.endpoint AND model IS excluded.model THEN last_test END,"
                " last_tested_at=CASE WHEN ollama IS excluded.ollama AND endpoint IS excluded.endpoint AND model IS excluded.model THEN last_tested_at END,"
                " endpoint=excluded.endpoint, model=excluded.model, ollama=excluded.ollama,"
                " cmd_template=excluded.cmd_template, tier=excluded.tier,"
                " enabled=excluded.enabled, capabilities=excluded.capabilities,"
                " est_cost_per_call=excluded.est_cost_per_call",
                (
                    wid,
                    kind,
                    name,
                    endpoint,
                    model,
                    cmd_template,
                    tier,
                    1 if enabled else 0,
                    caps,
                    est_cost_per_call,
                    now,
                    provider,
                    credential_source,
                    int(ollama),
                ),
            )
        self.log_event(None, None, "worker_upserted", {"id": wid, "kind": kind, "name": name})
        return wid

    def set_reasoning(self, wid, level):
        from .resources import endpoint
        from .workers.openai_compat import local_qwen_gguf, REASONING
        from . import ollama_review

        with self.atomic():
            worker = self.get_worker(wid)
            ollama = worker and ollama_review.eligible(worker)
            if ollama and level not in ("auto", "none", "medium", ollama_review.FILES):
                raise ValueError(
                    "Use auto, none, medium or medium-files for local Ollama file review"
                )
            if worker and worker.get("ollama") and level != "auto":
                raise ValueError("Explicit Ollama workers require automatic reasoning")
            if (
                not ollama
                and not (worker and worker.get("ollama"))
                and (
                    not worker
                    or worker["kind"] != "openai"
                    or not local_qwen_gguf(endpoint(worker), worker["model"], worker["provider"])
                )
            ):
                raise ValueError(
                    "Reasoning levels require a local Qwen4 GGUF worker or the supported zero-cost Ollama file reviewer without credentials"
                )
            if isinstance(level, str) and re.fullmatch(r"[0-9]{1,10}", level):
                level = int(level)
            if type(level) is int and 0 <= level <= 2**31 - 1:
                # The worker identity already includes the exact model and endpoint.
                level = str(level) if level else "none"
            elif not isinstance(level, str) or (
                level != "auto"
                and level not in REASONING
                and not (ollama and level == ollama_review.FILES)
            ):
                raise ValueError(
                    "Choose auto, none, low, medium, high or a nonnegative 32-bit token limit"
                )
            self._conn.execute("UPDATE workers SET reasoning=? WHERE id=?", (level, wid))
            self.log_event(None, None, "worker_reasoning", dict(id=wid, reasoning=level))

    def set_worker_enabled(self, wid, enabled):
        """Flip only the enabled flag; other fields (kind, endpoint, model,
        tier, cost) are preserved. Raises KeyError for an unknown worker."""
        with self.atomic():
            cur = self._conn.execute(
                "UPDATE workers SET enabled=? WHERE id=?", (1 if enabled else 0, wid)
            )
            if cur.rowcount == 0:
                raise KeyError(f"no such worker: {wid}")
        self.log_event(None, None, "worker_enabled", {"id": wid, "enabled": bool(enabled)})
        return wid

    def set_worker_tier(self, wid, tier):
        with self.atomic():
            if not 1 <= tier <= 99 or not self.get_worker(wid):
                raise ValueError("Unknown worker or invalid tier")
            self._conn.execute("UPDATE workers SET tier=? WHERE id=?", (tier, wid))
            self.log_event(None, None, "worker_tier", {"id": wid, "tier": tier})

    def get_worker(self, wid):
        with self._lock:
            row = self._conn.execute("SELECT * FROM workers WHERE id=?", (wid,)).fetchone()
        return dict(row) if row else None

    def list_workers(self, enabled_only=False):
        q = "SELECT * FROM workers"
        if enabled_only:
            q += " WHERE enabled=1"
        q += " ORDER BY tier, name"
        with self._lock:
            rows = self._conn.execute(q).fetchall()
        return [dict(r) for r in rows]

    def record_worker_test(self, wid, result, tested_at=None):
        with self.atomic():
            self._conn.execute(
                "UPDATE workers SET last_test=?, last_tested_at=? WHERE id=?",
                (json.dumps(result, default=str), tested_at or time.time(), wid),
            )
        self.log_event(None, None, "worker_tested", {"id": wid, "result": result})

    # -- snapshot for the board ------------------------------------------------------------------
    def latest_event_id(self):
        with self._lock:
            return self._conn.execute("SELECT COALESCE(MAX(id), 0) FROM events").fetchone()[0]

    def project_snapshot(self):
        """Board summaries across runs, without workspaces, file contents or event histories."""
        with self._lock:
            rows = self._conn.execute("""
                SELECT t.id, t.title, t.run_id, t.parent_id, t.status, t.error, t.document, t.digest,
                       CASE WHEN t.paged IS NOT NULL THEN json_object(
                           'final',json_extract(t.paged,'$.final'),
                           'spans',json_extract(t.paged,'$.spans')) END AS paged,
                       t.updated_at, t.worker_id, a.worker_id AS last_worker,
                       a.kind AS last_kind, a.status AS last_status, a.started_at,
                       (SELECT detail FROM events WHERE task_id=t.id
                        AND type IN ('check','artifact_published','test_requested')
                        ORDER BY id DESC LIMIT 1) AS output,
                       (SELECT COUNT(*) FROM attempts WHERE task_id=t.id AND started_at IS NOT NULL)
                           AS attempts_made
                FROM tasks t
                LEFT JOIN attempts a ON a.id=(
                    SELECT id FROM attempts WHERE task_id=t.id AND started_at IS NOT NULL
                    ORDER BY started_at DESC LIMIT 1
                )
                ORDER BY t.updated_at DESC, t.id
            """).fetchall()
            tasks = [dict(row) for row in rows]
            for task in tasks:
                output = task.pop("output")
                task["files"] = json.loads(output).get("files", []) if output else []
            return {
                "runs": self.list_runs(),
                "workers": self.list_workers(),
                "tasks": tasks,
            }

    def snapshot(self, run_id=None):
        """Keep history selectable while loading details for just one run."""
        with self._lock:
            runs = self.list_runs()
            if not run_id and runs:
                run_id = runs[-1]["id"]
            return {
                "runs": runs,
                "tasks": self.list_tasks(run_id=run_id),
                "attempts": self.list_attempts(run_id=run_id),
                "events": self.list_events(run_id=run_id, limit=-1),
                "guidance": self.list_guidance(run_id),
                "workers": self.list_workers(),
            }
