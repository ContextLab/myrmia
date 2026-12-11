"""SQLite-backed state store: runs, task tree, attempts, budget ledger, events, guidance, workers.

All budget mutations happen inside `BEGIN IMMEDIATE` transactions guarded by a
per-store lock, so sibling tasks drawing from one run budget cannot overspend.
"""
import json
import os
import sqlite3
import threading
import time
import uuid

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    goal TEXT NOT NULL,
    check_spec TEXT,
    check_cmd TEXT,
    cloud_budget REAL,
    max_calls INTEGER NOT NULL DEFAULT 8,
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
"""

RUN_ACTIVE = "running"
RUN_COMPLETED = "completed"
RUN_FAILED = "failed"
RUN_HALTED = "halted"

TASK_READY = "ready"
TASK_RUNNING = "running"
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


def new_id(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


class Store:
    def __init__(self, state_dir):
        self.state_dir = os.path.abspath(state_dir)
        os.makedirs(self.state_dir, exist_ok=True)
        self.db_path = os.path.join(self.state_dir, "sippy.db")
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, timeout=30, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=30000")
        # Foreign keys off while the schema migration rebuilds tables; a
        # no-op inside a transaction, so it must run before any BEGIN.
        self._conn.execute("PRAGMA foreign_keys=OFF")
        self._subscribers = []
        self._sub_lock = threading.Lock()
        with self._lock:
            migrated = self._migrate_runs_cloud_budget_nullable()
            self._conn.executescript(SCHEMA)
            self._ensure_column("workers", "est_cost_per_call", "REAL")
            self._conn.commit()
        if migrated:
            self.log_event(None, None, "schema_migrated",
                           {"table": "runs", "change": "cloud_budget nullable"})
        self._conn.execute("PRAGMA foreign_keys=ON")

    def _migrate_runs_cloud_budget_nullable(self):
        """Older state dirs created runs.cloud_budget as NOT NULL; an unlimited
        cloud budget needs NULL. Rebuild the runs table once, preserving rows.
        """
        cols = self._conn.execute("PRAGMA table_info(runs)").fetchall()
        if not cols:
            return False
        notnull = {row[1]: row[3] for row in cols}
        if not notnull.get("cloud_budget"):
            return False
        defs = []
        for row in cols:
            _cid, name, ctype, nn, dflt, pk = row
            if name == "cloud_budget":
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
                f"INSERT INTO runs_migration ({col_list}) SELECT {col_list} FROM runs")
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
    def create_run(self, goal, check_spec=None, check_cmd=None, cloud_budget=0.0,
                   max_calls=8, deadline_s=None, run_id=None):
        """cloud_budget: finite cap (hard) or None for unlimited. A finite cap
        also rules out workers whose maximum charge is unknown."""
        rid = run_id or new_id("run")
        now = time.time()
        deadline = now + deadline_s if deadline_s else None
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO runs (id, goal, check_spec, check_cmd, cloud_budget,"
                " max_calls, deadline, status, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (rid, goal, check_spec, check_cmd,
                 float(cloud_budget) if cloud_budget is not None else None,
                 int(max_calls), deadline, RUN_ACTIVE, now, now),
            )
        self.log_event(rid, None, "run_created", {"goal": goal,
                                                   "cloud_budget": cloud_budget,
                                                   "max_calls": max_calls})
        return rid

    def get_run(self, run_id):
        with self._lock:
            row = self._conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        return dict(row) if row else None

    def list_runs(self):
        with self._lock:
            rows = self._conn.execute("SELECT * FROM runs ORDER BY created_at").fetchall()
        return [dict(r) for r in rows]

    def set_run_status(self, run_id, status, error=None):
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE runs SET status=?, error=?, updated_at=? WHERE id=?",
                (status, error, time.time(), run_id))
        self.log_event(run_id, None, "run_status", {"status": status, "error": error})

    # -- tasks -----------------------------------------------------------------
    def create_task(self, run_id, title, goal, parent_id=None, check_spec=None,
                    check_cmd=None, worker_id=None, tier=None, task_id=None,
                    workspace=None):
        tid = task_id or new_id("task")
        now = time.time()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO tasks (id, run_id, parent_id, title, goal, check_spec,"
                " check_cmd, worker_id, tier, status, created_at, updated_at, workspace)"
                " VALUES (?,?,?,?,?,?,?,?,?,'ready',?,?,?)",
                (tid, run_id, parent_id, title, goal, check_spec, check_cmd,
                 worker_id, tier, now, now, workspace))
            if parent_id is None:
                self._conn.execute("UPDATE runs SET root_task_id=? WHERE id=?", (tid, run_id))
        self.log_event(run_id, tid, "task_created", {"title": title, "parent": parent_id})
        return tid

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
            cond.append("parent_id IS ?" if parent_id is None else "parent_id=?")
            args.append(parent_id)
        if cond:
            q += " WHERE " + " AND ".join(cond)
        q += " ORDER BY created_at, id"
        with self._lock:
            rows = self._conn.execute(q, args).fetchall()
        return [dict(r) for r in rows]

    def set_task_status(self, task_id, status, error=None):
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE tasks SET status=?, error=?, updated_at=? WHERE id=?",
                (status, error, time.time(), task_id))
        task = self.get_task(task_id)
        if task:
            self.log_event(task["run_id"], task_id, "task_status",
                          {"status": status, "error": error})

    def claim_task(self, task_id, from_status, to_status):
        """Atomically transition a task's status; True if this caller won.

        Used to ensure exactly one dispatcher acts on a ready task even when
        the tick loop and worker-thread callbacks run concurrently.
        """
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE tasks SET status=?, updated_at=? WHERE id=? AND status=?",
                (to_status, time.time(), task_id, from_status))
            won = cur.rowcount == 1
        if won:
            self.log_event(None, task_id, "task_claimed",
                          {"from": from_status, "to": to_status})
        return won

    # -- budget ledger ---------------------------------------------------------
    def reserve(self, run_id, task_id, attempt_id, worker_id, kind, est_cost,
                needs_call=True):
        """Atomically reserve est_cost cash + one call slot for an attempt.

        Returns True if the reservation succeeded, False if the run budget,
        call limit, or halt state forbids it. All mutations happen in one
        IMMEDIATE transaction so concurrent siblings cannot overspend.
        """
        est_cost = float(est_cost or 0)
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                run = self._conn.execute(
                    "SELECT status, cloud_budget, max_calls, budget_reserved,"
                    " budget_charged, calls_reserved, calls_made"
                    " FROM runs WHERE id=?", (run_id,)).fetchone()
                if run is None or run["status"] != RUN_ACTIVE:
                    self._conn.execute("ROLLBACK")
                    return False
                if needs_call and run["calls_reserved"] + 1 > run["max_calls"]:
                    self._conn.execute("ROLLBACK")
                    self.log_event(run_id, task_id, "budget_rejected",
                                   {"attempt": attempt_id, "reason": "max_calls"})
                    return False
                if (run["cloud_budget"] is not None and
                        run["budget_charged"] + run["budget_reserved"] + est_cost
                        > run["cloud_budget"]):
                    self._conn.execute("ROLLBACK")
                    self.log_event(run_id, task_id, "budget_rejected",
                                   {"attempt": attempt_id, "reason": "cloud_budget",
                                    "est_cost": est_cost})
                    return False
                now = time.time()
                self._conn.execute(
                    "INSERT INTO attempts (id, run_id, task_id, worker_id, kind,"
                    " status, est_cost, created_at) VALUES (?,?,?,?,?, 'reserved', ?, ?)",
                    (attempt_id, run_id, task_id, worker_id, kind, est_cost, now))
                self._conn.execute(
                    "UPDATE runs SET budget_reserved = budget_reserved + ?,"
                    " calls_reserved = calls_reserved + ?, updated_at=?"
                    " WHERE id=?", (est_cost, 1 if needs_call else 0, now, run_id))
                self._conn.execute(
                    "UPDATE tasks SET attempts_made = attempts_made + 1, updated_at=?"
                    " WHERE id=?", (now, task_id))
                self._conn.execute("COMMIT")
            except Exception:
                try:
                    self._conn.execute("ROLLBACK")
                except Exception:
                    pass
                raise
        self.log_event(run_id, task_id, "reserve",
                       {"attempt": attempt_id, "est_cost": est_cost, "kind": kind})
        return True

    def mark_dispatched(self, attempt_id):
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute(
                    "SELECT status FROM attempts WHERE id=?", (attempt_id,)).fetchone()
                if row is None or row["status"] != ATTEMPT_RESERVED:
                    self._conn.execute("ROLLBACK")
                    return False
                self._conn.execute(
                    "UPDATE attempts SET status='dispatched', started_at=? WHERE id=?",
                    (time.time(), attempt_id))
                att = self._conn.execute(
                    "SELECT run_id, task_id FROM attempts WHERE id=?", (attempt_id,)).fetchone()
                self._conn.execute(
                    "UPDATE runs SET calls_made = calls_made + 1, updated_at=?"
                    " WHERE id=?", (time.time(), att["run_id"]))
                self._conn.execute("COMMIT")
            except Exception:
                try:
                    self._conn.execute("ROLLBACK")
                except Exception:
                    pass
                raise
        att = self.get_attempt(attempt_id)
        if att:
            self.log_event(att["run_id"], att["task_id"], "dispatch",
                          {"attempt": attempt_id})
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
        actual_cost = float(actual_cost or 0)
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                att = self._conn.execute(
                    "SELECT status, run_id, task_id, est_cost, actual_cost"
                    " FROM attempts WHERE id=?",
                    (attempt_id,)).fetchone()
                if att is None or not self._is_chargeable(att):
                    self._conn.execute("ROLLBACK")
                    return False
                status = att["status"] if att["status"] == ATTEMPT_LATE \
                    else ATTEMPT_CHARGED
                self._conn.execute(
                    "UPDATE attempts SET status=?, actual_cost=?, finished_at=?"
                    " WHERE id=?", (status, actual_cost, time.time(), attempt_id))
                self._conn.execute(
                    "UPDATE runs SET budget_reserved = MAX(0, budget_reserved - ?),"
                    " budget_charged = budget_charged + ?, updated_at=?"
                    " WHERE id=?", (att["est_cost"], actual_cost, time.time(), att["run_id"]))
                self._conn.execute("COMMIT")
            except Exception:
                try:
                    self._conn.execute("ROLLBACK")
                except Exception:
                    pass
                raise
        self.log_event(att["run_id"], att["task_id"], "charge",
                       {"attempt": attempt_id, "actual_cost": actual_cost})
        return True

    def release(self, attempt_id):
        """Release a reservation that never dispatched (cancelled/halted/budget)."""
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                att = self._conn.execute(
                    "SELECT status, run_id, task_id, est_cost FROM attempts WHERE id=?",
                    (attempt_id,)).fetchone()
                if att is None or att["status"] != ATTEMPT_RESERVED:
                    self._conn.execute("ROLLBACK")
                    return False
                self._conn.execute(
                    "UPDATE attempts SET status='cancelled', finished_at=? WHERE id=?",
                    (time.time(), attempt_id))
                self._conn.execute(
                    "UPDATE runs SET budget_reserved = MAX(0, budget_reserved - ?),"
                    " calls_reserved = MAX(0, calls_reserved - 1), updated_at=?"
                    " WHERE id=?", (att["est_cost"], time.time(), att["run_id"]))
                self._conn.execute("COMMIT")
            except Exception:
                try:
                    self._conn.execute("ROLLBACK")
                except Exception:
                    pass
                raise
        self.log_event(att["run_id"], att["task_id"], "release",
                       {"attempt": attempt_id})
        return True

    def mark_attempt_failed(self, attempt_id, error):
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                att = self._conn.execute(
                    "SELECT status, run_id, task_id, est_cost FROM attempts WHERE id=?",
                    (attempt_id,)).fetchone()
                if att is None or att["status"] not in (ATTEMPT_RESERVED, ATTEMPT_DISPATCHED):
                    self._conn.execute("ROLLBACK")
                    return False
                self._conn.execute(
                    "UPDATE attempts SET status='failed', error=?, finished_at=? WHERE id=?",
                    (error, time.time(), attempt_id))
                if att["status"] == ATTEMPT_DISPATCHED:
                    # A dispatched call that failed may still have incurred cost,
                    # but without a receipt we cannot verify it. Release the
                    # reservation and record the uncertainty in the event log.
                    self._conn.execute(
                        "UPDATE runs SET budget_reserved = MAX(0, budget_reserved - ?),"
                        " updated_at=?"
                        " WHERE id=?", (att["est_cost"], time.time(), att["run_id"]))
                self._conn.execute("COMMIT")
            except Exception:
                try:
                    self._conn.execute("ROLLBACK")
                except Exception:
                    pass
                raise
        self.log_event(att["run_id"], att["task_id"], "attempt_failed",
                       {"attempt": attempt_id, "error": error})
        return True

    def mark_late(self, attempt_id):
        """Record that a dispatched attempt returned after the run was halted.

        The spend is real and is charged; the result is kept as a receipt but
        must never be merged into the run.
        """
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                att = self._conn.execute(
                    "SELECT status, run_id, task_id FROM attempts WHERE id=?",
                    (attempt_id,)).fetchone()
                if att is None or att["status"] != ATTEMPT_DISPATCHED:
                    self._conn.execute("ROLLBACK")
                    return False
                self._conn.execute(
                    "UPDATE attempts SET status='late', finished_at=? WHERE id=?",
                    (time.time(), attempt_id))
                self._conn.execute("COMMIT")
            except Exception:
                try:
                    self._conn.execute("ROLLBACK")
                except Exception:
                    pass
                raise
        self.log_event(att["run_id"], att["task_id"], "late_return",
                       {"attempt": attempt_id})
        return True

    # -- attempts / receipts ----------------------------------------------------
    def create_attempt(self, attempt_id, run_id, task_id, worker_id, kind, est_cost):
        raise NotImplementedError("use reserve()")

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
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO receipts (attempt_id, task_id, run_id, content,"
                " received_at) VALUES (?,?,?,?,?)",
                (attempt_id, task_id, run_id, content, time.time()))
        self.log_event(run_id, task_id, "receipt", {"attempt": attempt_id})

    def get_receipt(self, attempt_id):
        with self._lock:
            row = self._conn.execute(
                "SELECT content FROM receipts WHERE attempt_id=?", (attempt_id,)).fetchone()
        return row["content"] if row else None

    # -- events / guidance ------------------------------------------------------------
    def log_event(self, run_id, task_id, type_, detail):
        ev = {"run_id": run_id, "task_id": task_id, "type": type_,
              "detail": detail if isinstance(detail, str) else json.dumps(detail, default=str),
              "ts": time.time()}
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO events (run_id, task_id, type, detail, ts)"
                " VALUES (?,?,?,?,?)",
                (run_id, task_id, type_, ev["detail"], ev["ts"]))
            ev["id"] = cur.lastrowid
        self._publish(ev)
        return ev

    def list_events(self, run_id=None, since_id=0, limit=500):
        q = "SELECT * FROM events"
        cond, args = [], []
        if run_id is not None:
            cond.append("run_id=?")
            args.append(run_id)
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
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT COALESCE(MAX(revision), 0) + 1 AS next FROM guidance WHERE run_id=?",
                (run_id,)).fetchone()
            cur = self._conn.execute(
                "INSERT INTO guidance (run_id, task_id, note, revision, created_at)"
                " VALUES (?,?,?,?,?)",
                (run_id, task_id, note, row["next"], time.time()))
            gid = cur.lastrowid
        self.log_event(run_id, task_id, "guidance", {"id": gid, "revision": row["next"],
                                                     "note": note})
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
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE guidance SET acked_at=? WHERE id=?", (time.time(), guidance_id))

    # -- workers ----------------------------------------------------------------------------
    def upsert_worker(self, wid, kind, name, endpoint=None, model=None,
                      cmd_template=None, tier=3, enabled=True, capabilities=None,
                      est_cost_per_call=None):
        now = time.time()
        caps = json.dumps(capabilities or [])
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO workers (id, kind, name, endpoint, model, cmd_template,"
                " tier, enabled, capabilities, est_cost_per_call, created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(id) DO UPDATE SET kind=excluded.kind, name=excluded.name,"
                " endpoint=excluded.endpoint, model=excluded.model,"
                " cmd_template=excluded.cmd_template, tier=excluded.tier,"
                " enabled=excluded.enabled, capabilities=excluded.capabilities,"
                " est_cost_per_call=excluded.est_cost_per_call",
                (wid, kind, name, endpoint, model, cmd_template, tier,
                 1 if enabled else 0, caps, est_cost_per_call, now))
        self.log_event(None, None, "worker_upserted", {"id": wid, "kind": kind, "name": name})
        return wid

    def set_worker_enabled(self, wid, enabled):
        """Flip only the enabled flag; other fields (kind, endpoint, model,
        tier, cost) are preserved. Raises KeyError for an unknown worker."""
        with self._lock, self._conn:
            cur = self._conn.execute("UPDATE workers SET enabled=? WHERE id=?",
                                     (1 if enabled else 0, wid))
            if cur.rowcount == 0:
                raise KeyError(f"no such worker: {wid}")
        self.log_event(None, None, "worker_enabled", {"id": wid,
                                                      "enabled": bool(enabled)})
        return wid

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
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE workers SET last_test=?, last_tested_at=? WHERE id=?",
                (json.dumps(result, default=str), tested_at or time.time(), wid))
        self.log_event(None, None, "worker_tested", {"id": wid, "result": result})

    # -- snapshot for the board ------------------------------------------------------------------
    def snapshot(self):
        return {
            "runs": self.list_runs(),
            "tasks": self.list_tasks(),
            "attempts": self.list_attempts(),
            "events": self.list_events(limit=200),
            "guidance": sum((self.list_guidance(r["id"]) for r in self.list_runs()), []),
            "workers": self.list_workers(),
        }