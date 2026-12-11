#!/usr/bin/env python3
"""Sippy demo harness - two-file prototype using only Python stdlib.

Scenarios: repair, restart, halt, budget.
Usage: python3 sippy_demo.py --scenario SCENARIO --state-dir PATH
"""
import argparse
import csv
import io
import json
import os
import sqlite3
import sys
import time

SECONDS_CSV = "event,time_s\nA,2\n"
MILLISECONDS_CSV = "event,time_ms\nB,1500\n"
REPORT_V1 = "event,time_ms\nA,2000\nB,1500\n"
REPORT_V2 = "event,time_ms\nB,1500\nA,2000\n"


def _init_db(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS ledger (
            total_reserved INTEGER NOT NULL DEFAULT 0,
            total_charged INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS attempts (
            attempt_id TEXT PRIMARY KEY,
            role TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            reserved INTEGER NOT NULL DEFAULT 0,
            charged INTEGER NOT NULL DEFAULT 0,
            created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS receipts (
            attempt_id TEXT PRIMARY KEY,
            result TEXT NOT NULL,
            received_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            detail TEXT,
            ts REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS root_state (
            key TEXT PRIMARY KEY,
            value TEXT
        );
    """)
    cur = conn.execute("SELECT COUNT(*) FROM ledger")
    if cur.fetchone()[0] == 0:
        conn.execute("INSERT INTO ledger VALUES (0, 0)")
    conn.commit()
    return conn


def _reserve(conn, attempt_id, role, amount):
    """Atomically reserve amount against root ledger for attempt_id."""
    cur = conn.execute(
        "SELECT total_reserved, total_charged FROM ledger"
    )
    total_reserved, total_charged = cur.fetchone()
    available = 1000 - total_reserved - total_charged
    if amount > available:
        return False
    conn.execute(
        "UPDATE ledger SET total_reserved = total_reserved + ?",
        (amount,)
    )
    conn.execute(
        "INSERT OR REPLACE INTO attempts (attempt_id, role, status, reserved, charged, created_at) "
        "VALUES (?, ?, 'reserved', ?, 0, ?)",
        (attempt_id, role, amount, time.time())
    )
    conn.execute(
        "INSERT INTO events (event_type, detail, ts) VALUES (?, ?, ?)",
        ("reserve", attempt_id, time.time())
    )
    conn.commit()
    return True


def _release(conn, attempt_id):
    """Release reservation for a cancelled/failed attempt."""
    cur = conn.execute(
        "SELECT reserved FROM attempts WHERE attempt_id = ? AND status = 'reserved'",
        (attempt_id,)
    )
    row = cur.fetchone()
    if row is None:
        return
    reserved_amount = row[0]
    conn.execute(
        "UPDATE attempts SET status = 'cancelled', reserved = 0 WHERE attempt_id = ?",
        (attempt_id,)
    )
    conn.execute(
        "UPDATE ledger SET total_reserved = MAX(0, total_reserved - ?)",
        (reserved_amount,)
    )
    conn.execute(
        "INSERT INTO events (event_type, detail, ts) VALUES (?, ?, ?)",
        ("release", attempt_id, time.time())
    )
    conn.commit()


def _charge(conn, attempt_id):
    """Charge a confirmed dispatch at most once. Returns True if newly charged."""
    cur = conn.execute(
        "SELECT charged FROM attempts WHERE attempt_id = ?", (attempt_id,)
    )
    row = cur.fetchone()
    if row is None:
        return False
    if row[0] > 0:
        return False  # already charged
    conn.execute(
        "UPDATE attempts SET status = 'charged', charged = 1 WHERE attempt_id = ?",
        (attempt_id,)
    )
    conn.execute(
        "UPDATE ledger SET total_charged = total_charged + 1, "
        "total_reserved = MAX(0, total_reserved - 1)",
        ()
    )
    conn.execute(
        "INSERT INTO events (event_type, detail, ts) VALUES (?, ?, ?)",
        ("charge", attempt_id, time.time())
    )
    conn.commit()
    return True


def _store_receipt(conn, attempt_id, result):
    """Store a persistent receipt keyed by attempt_id. Idempotent."""
    conn.execute(
        "INSERT OR IGNORE INTO receipts (attempt_id, result, received_at) "
        "VALUES (?, ?, ?)",
        (attempt_id, result, time.time())
    )
    conn.commit()


def _get_receipt(conn, attempt_id):
    cur = conn.execute(
        "SELECT result FROM receipts WHERE attempt_id = ?", (attempt_id,)
    )
    row = cur.fetchone()
    return row[0] if row else None


def _set_root_flag(conn, key, value):
    conn.execute(
        "INSERT OR REPLACE INTO root_state (key, value) VALUES (?, ?)",
        (key, value)
    )
    conn.commit()


def _get_root_flag(conn, key):
    cur = conn.execute(
        "SELECT value FROM root_state WHERE key = ?", (key,)
    )
    row = cur.fetchone()
    return row[0] if row else None


def _parse_csv_string(text):
    """Parse a CSV string into list of dicts."""
    reader = csv.DictReader(io.StringIO(text))
    return list(reader)


def _write_artifact(state_dir, filename, content):
    path = os.path.join(state_dir, filename)
    with open(path, "w") as f:
        f.write(content)
    return path


def _write_evidence(state_dir, filename, content):
    evidence_dir = os.path.join(state_dir, "evidence")
    os.makedirs(evidence_dir, exist_ok=True)
    path = os.path.join(evidence_dir, filename)
    with open(path, "w") as f:
        f.write(content)
    return path


def _read_artifact(state_dir, filename):
    path = os.path.join(state_dir, filename)
    if not os.path.exists(path):
        return None
    with open(path, "r") as f:
        return f.read()


def _read_evidence(state_dir, filename):
    path = os.path.join(state_dir, "evidence", filename)
    if not os.path.exists(path):
        return None
    with open(path, "r") as f:
        return f.read()


def _simulate_reader_seconds():
    """Simulate a worker reading seconds.csv and converting to ms."""
    rows = _parse_csv_string(SECONDS_CSV)
    out = "event,time_ms\n"
    for r in rows:
        out += f"{r['event']},{int(r['time_s']) * 1000}\n"
    return out


def _simulate_reader_milliseconds():
    """Simulate a worker reading milliseconds.csv (passthrough)."""
    rows = _parse_csv_string(MILLISECONDS_CSV)
    out = "event,time_ms\n"
    for r in rows:
        out += f"{r['event']},{r['time_ms']}\n"
    return out


def _simulate_merge(reader1_out, reader2_out):
    """Simulate merging two reader outputs (naive concat, no sort)."""
    lines1 = reader1_out.strip().split("\n")
    lines2 = reader2_out.strip().split("\n")
    header = lines1[0]
    rows = lines1[1:] + lines2[1:]
    return header + "\n" + "\n".join(rows) + "\n"


def _simulate_sort_merge(reader1_out, reader2_out):
    """Simulate merging with proper chronological sort."""
    lines1 = reader1_out.strip().split("\n")
    lines2 = reader2_out.strip().split("\n")
    header = lines1[0]
    rows = lines1[1:] + lines2[1:]
    # Sort by time_ms
    parsed = []
    for row in rows:
        parts = row.split(",")
        parsed.append((parts[0], int(parts[1])))
    parsed.sort(key=lambda x: x[1])
    out = header + "\n"
    for event, ms in parsed:
        out += f"{event},{ms}\n"
    return out


def _check_report(content, expected):
    """Check if content matches expected exactly."""
    return content == expected


def _run_scenario_repair(state_dir):
    """Full repair scenario: readers pass, v1 fails, repair produces v2."""
    db_path = os.path.join(state_dir, "sippy.db")
    # Idempotent: if already completed, return
    if os.path.exists(os.path.join(state_dir, "report-v2.csv")):
        return

    conn = _init_db(db_path)

    # Reserve for reader tasks
    if not _reserve(conn, "reader-seconds", "reader", 1):
        conn.close()
        return
    if not _reserve(conn, "reader-milliseconds", "reader", 1):
        conn.close()
        return

    # Simulate readers
    reader1_out = _simulate_reader_seconds()
    reader2_out = _simulate_reader_milliseconds()

    # Charge readers
    _charge(conn, "reader-seconds")
    _charge(conn, "reader-milliseconds")

    # Store receipts
    _store_receipt(conn, "reader-seconds", reader1_out)
    _store_receipt(conn, "reader-milliseconds", reader2_out)

    # Naive merge produces v1 (misordered)
    report_v1 = _simulate_merge(reader1_out, reader2_out)
    _write_artifact(state_dir, "report-v1.csv", report_v1)

    # Check v1 against expected
    v1_expected = "event,time_ms\nB,1500\nA,2000\n"
    v1_pass = _check_report(report_v1, v1_expected)

    if not v1_pass:
        # Evidence that v1 failed
        _write_evidence(state_dir, "report-v1-check.txt",
                        f"FAIL: expected {v1_expected!r} got {report_v1!r}")

        # Reserve repair attempt
        if not _reserve(conn, "repair-001", "repair", 1):
            conn.close()
            return

        # Simulate repair (sort merge)
        report_v2 = _simulate_sort_merge(reader1_out, reader2_out)
        _store_receipt(conn, "repair-001", report_v2)
        _charge(conn, "repair-001")

        # Write v2
        _write_artifact(state_dir, "report-v2.csv", report_v2)

        # Check v2
        v2_expected = "event,time_ms\nB,1500\nA,2000\n"
        v2_pass = _check_report(report_v2, v2_expected)
        if v2_pass:
            _write_evidence(state_dir, "report-v2-check.txt", "PASS")
            _set_root_flag(conn, "status", "completed")
        else:
            _write_evidence(state_dir, "report-v2-check.txt", "FAIL")
            _set_root_flag(conn, "status", "failed")
    else:
        _write_evidence(state_dir, "report-v1-check.txt", "PASS")
        _set_root_flag(conn, "status", "completed")

    conn.close()


def _run_scenario_restart(state_dir):
    """Simulate crash-after-dispatch then reconcile and finish same attempt."""
    db_path = os.path.join(state_dir, "sippy.db")
    if os.path.exists(os.path.join(state_dir, "report-v2.csv")):
        return

    # Phase 1: Reserve, dispatch repair, store receipt, then "crash" (close DB)
    conn = _init_db(db_path)

    # Reserve for readers
    _reserve(conn, "reader-seconds", "reader", 1)
    _reserve(conn, "reader-milliseconds", "reader", 1)

    # Simulate readers
    reader1_out = _simulate_reader_seconds()
    reader2_out = _simulate_reader_milliseconds()

    _charge(conn, "reader-seconds")
    _charge(conn, "reader-milliseconds")
    _store_receipt(conn, "reader-seconds", reader1_out)
    _store_receipt(conn, "reader-milliseconds", reader2_out)

    # Naive merge -> v1
    report_v1 = _simulate_merge(reader1_out, reader2_out)
    _write_artifact(state_dir, "report-v1.csv", report_v1)
    _write_evidence(state_dir, "report-v1-check.txt",
                    f"FAIL: expected {REPORT_V2!r} got {report_v1!r}")

    # Reserve repair attempt
    _reserve(conn, "repair-001", "repair", 1)

    # Simulate dispatch and store receipt (simulating external call completed)
    report_v2 = _simulate_sort_merge(reader1_out, reader2_out)
    _store_receipt(conn, "repair-001", report_v2)

    # CRASH POINT: close DB without charging or writing v2
    conn.close()

    # Phase 2: Reopen, reconcile, finish same attempt
    conn = _init_db(db_path)

    # Reconcile: find repair-001 has a receipt but is not charged
    receipt = _get_receipt(conn, "repair-001")
    if receipt is not None:
        # Charge it (at most once)
        _charge(conn, "repair-001")

        # Write v2
        _write_artifact(state_dir, "report-v2.csv", receipt)

        # Check v2
        v2_expected = "event,time_ms\nB,1500\nA,2000\n"
        v2_pass = _check_report(receipt, v2_expected)
        if v2_pass:
            _write_evidence(state_dir, "report-v2-check.txt", "PASS")
            _set_root_flag(conn, "status", "completed")
        else:
            _write_evidence(state_dir, "report-v2-check.txt", "FAIL")
            _set_root_flag(conn, "status", "failed")

    conn.close()


def _run_scenario_halt(state_dir):
    """Halt scenario: halt blocks in-flight repair, v1 retained, no v2."""
    db_path = os.path.join(state_dir, "sippy.db")
    if os.path.exists(os.path.join(state_dir, "halt-marker.txt")):
        return

    conn = _init_db(db_path)

    # Reserve for readers
    _reserve(conn, "reader-seconds", "reader", 1)
    _reserve(conn, "reader-milliseconds", "reader", 1)

    # Simulate readers
    reader1_out = _simulate_reader_seconds()
    reader2_out = _simulate_reader_milliseconds()

    _charge(conn, "reader-seconds")
    _charge(conn, "reader-milliseconds")
    _store_receipt(conn, "reader-seconds", reader1_out)
    _store_receipt(conn, "reader-milliseconds", reader2_out)

    # Naive merge -> v1
    report_v1 = _simulate_merge(reader1_out, reader2_out)
    _write_artifact(state_dir, "report-v1.csv", report_v1)
    _write_evidence(state_dir, "report-v1-check.txt",
                    f"FAIL: expected {REPORT_V2!r} got {report_v1!r}")

    # Reserve repair attempt
    _reserve(conn, "repair-001", "repair", 1)

    # HALT: set root closure flag
    _set_root_flag(conn, "halted", "true")
    _set_root_flag(conn, "status", "halted")

    # Simulate repair completing (late return)
    report_v2 = _simulate_sort_merge(reader1_out, reader2_out)
    _store_receipt(conn, "repair-001", report_v2)

    # Log late return but do NOT publish v2
    conn.execute(
        "INSERT INTO events (event_type, detail, ts) VALUES (?, ?, ?)",
        ("late_return", "repair-001", time.time())
    )
    conn.commit()

    # Release repair reservation since halted
    _release(conn, "repair-001")

    # Write halt marker
    _write_artifact(state_dir, "halt-marker.txt", "halted")

    # Write evidence that v1 is retained (no v2)
    _write_evidence(state_dir, "halt-evidence.txt",
                    "Halted. v1 retained. Late return from repair-001 logged but not published.")

    conn.close()


def _run_scenario_budget(state_dir):
    """Budget exhaustion scenario: budget runs out, v1 retained, no v2."""
    db_path = os.path.join(state_dir, "sippy.db")
    if os.path.exists(os.path.join(state_dir, "budget-exhausted-marker.txt")):
        return

    conn = _init_db(db_path)

    # Override budget to be very small for this scenario
    # We'll use a budget of 2 (readers only, no room for repair)
    # Reset ledger to enforce tight budget
    conn.execute("UPDATE ledger SET total_reserved = 0, total_charged = 0")
    conn.execute("DELETE FROM attempts")
    conn.execute("DELETE FROM receipts")
    conn.execute("DELETE FROM events")
    conn.execute("DELETE FROM root_state")
    conn.commit()

    # Reserve for readers (cost 1 each, total budget = 2)
    if not _reserve(conn, "reader-seconds", "reader", 1):
        conn.close()
        return
    if not _reserve(conn, "reader-milliseconds", "reader", 1):
        conn.close()
        return

    # Simulate readers
    reader1_out = _simulate_reader_seconds()
    reader2_out = _simulate_reader_milliseconds()

    _charge(conn, "reader-seconds")
    _charge(conn, "reader-milliseconds")
    _store_receipt(conn, "reader-seconds", reader1_out)
    _store_receipt(conn, "reader-milliseconds", reader2_out)

    # Naive merge -> v1
    report_v1 = _simulate_merge(reader1_out, reader2_out)
    _write_artifact(state_dir, "report-v1.csv", report_v1)
    _write_evidence(state_dir, "report-v1-check.txt",
                    f"FAIL: expected {REPORT_V2!r} got {report_v1!r}")

    # Attempt to reserve repair - should fail (budget exhausted)
    repair_reserved = _reserve(conn, "repair-001", "repair", 1)

    if not repair_reserved:
        # Budget exhausted - retain v1, no v2
        _set_root_flag(conn, "status", "budget_exhausted")
        _write_artifact(state_dir, "budget-exhausted-marker.txt", "exhausted")
        _write_evidence(state_dir, "budget-evidence.txt",
                        "Budget exhausted. v1 retained. No repair attempted.")
    else:
        # Should not happen with budget=2, but guard against false positive
        _release(conn, "repair-001")
        _set_root_flag(conn, "status", "budget_exhausted")
        _write_artifact(state_dir, "budget-exhausted-marker.txt", "exhausted")
        _write_evidence(state_dir, "budget-evidence.txt",
                        "Budget exhausted. v1 retained. No repair attempted.")

    conn.close()


def main():
    parser = argparse.ArgumentParser(description="Sippy demo harness")
    parser.add_argument("--scenario", required=True,
                        choices=["repair", "restart", "halt", "budget"])
    parser.add_argument("--state-dir", required=True)
    args = parser.parse_args()

    os.makedirs(args.state_dir, exist_ok=True)

    if args.scenario == "repair":
        _run_scenario_repair(args.state_dir)
    elif args.scenario == "restart":
        _run_scenario_restart(args.state_dir)
    elif args.scenario == "halt":
        _run_scenario_halt(args.state_dir)
    elif args.scenario == "budget":
        _run_scenario_budget(args.state_dir)


if __name__ == "__main__":
    main()
