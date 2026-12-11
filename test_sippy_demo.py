#!/usr/bin/env python3
"""Tests for sippy_demo.py acceptance checks."""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

SIPPY_DEMO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sippy_demo.py")


def run_scenario(scenario, state_dir):
    """Run sippy_demo.py as a subprocess."""
    result = subprocess.run(
        [sys.executable, SIPPY_DEMO, "--scenario", scenario, "--state-dir", state_dir],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Scenario '{scenario}' exited {result.returncode}:\n{result.stderr}"
        )
    return result


def read_file(path):
    if not os.path.exists(path):
        return None
    with open(path, "r") as f:
        return f.read()


class TestRepairScenario(unittest.TestCase):
    def setUp(self):
        self.state_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.state_dir, ignore_errors=True)

    def test_repair_produces_v1_and_v2(self):
        run_scenario("repair", self.state_dir)
        v1 = read_file(os.path.join(self.state_dir, "report-v1.csv"))
        v2 = read_file(os.path.join(self.state_dir, "report-v2.csv"))
        self.assertIsNotNone(v1)
        self.assertIsNotNone(v2)
        # v1 is misordered
        self.assertEqual(v1, "event,time_ms\nA,2000\nB,1500\n")
        # v2 is correct
        self.assertEqual(v2, "event,time_ms\nB,1500\nA,2000\n")

    def test_repair_evidence(self):
        run_scenario("repair", self.state_dir)
        ev1 = read_file(os.path.join(self.state_dir, "evidence", "report-v1-check.txt"))
        ev2 = read_file(os.path.join(self.state_dir, "evidence", "report-v2-check.txt"))
        self.assertIsNotNone(ev1)
        self.assertIn("FAIL", ev1)
        self.assertIsNotNone(ev2)
        self.assertEqual(ev2.strip(), "PASS")

    def test_repair_idempotent(self):
        run_scenario("repair", self.state_dir)
        v2_first = read_file(os.path.join(self.state_dir, "report-v2.csv"))
        # Run again
        run_scenario("repair", self.state_dir)
        v2_second = read_file(os.path.join(self.state_dir, "report-v2.csv"))
        self.assertEqual(v2_first, v2_second)

    def test_repair_charges(self):
        run_scenario("repair", self.state_dir)
        db_path = os.path.join(self.state_dir, "sippy.db")
        conn = sqlite3.connect(db_path)
        cur = conn.execute("SELECT total_charged FROM ledger")
        total_charged = cur.fetchone()[0]
        conn.close()
        # 2 readers + 1 repair = 3 charges
        self.assertEqual(total_charged, 3)


class TestRestartScenario(unittest.TestCase):
    def setUp(self):
        self.state_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.state_dir, ignore_errors=True)

    def test_restart_produces_v2(self):
        run_scenario("restart", self.state_dir)
        v1 = read_file(os.path.join(self.state_dir, "report-v1.csv"))
        v2 = read_file(os.path.join(self.state_dir, "report-v2.csv"))
        self.assertIsNotNone(v1)
        self.assertIsNotNone(v2)
        self.assertEqual(v1, "event,time_ms\nA,2000\nB,1500\n")
        self.assertEqual(v2, "event,time_ms\nB,1500\nA,2000\n")

    def test_restart_evidence(self):
        run_scenario("restart", self.state_dir)
        ev2 = read_file(os.path.join(self.state_dir, "evidence", "report-v2-check.txt"))
        self.assertIsNotNone(ev2)
        self.assertEqual(ev2.strip(), "PASS")

    def test_restart_idempotent(self):
        run_scenario("restart", self.state_dir)
        v2_first = read_file(os.path.join(self.state_dir, "report-v2.csv"))
        run_scenario("restart", self.state_dir)
        v2_second = read_file(os.path.join(self.state_dir, "report-v2.csv"))
        self.assertEqual(v2_first, v2_second)

    def test_restart_same_charges_as_repair(self):
        """Restart must have same total charges and dispatch count as repair."""
        repair_dir = tempfile.mkdtemp()
        restart_dir = tempfile.mkdtemp()
        try:
            run_scenario("repair", repair_dir)
            run_scenario("restart", restart_dir)

            repair_db = os.path.join(repair_dir, "sippy.db")
            restart_db = os.path.join(restart_dir, "sippy.db")

            repair_conn = sqlite3.connect(repair_db)
            restart_conn = sqlite3.connect(restart_db)

            repair_charged = repair_conn.execute(
                "SELECT total_charged FROM ledger"
            ).fetchone()[0]
            restart_charged = restart_conn.execute(
                "SELECT total_charged FROM ledger"
            ).fetchone()[0]

            repair_dispatches = repair_conn.execute(
                "SELECT COUNT(*) FROM receipts"
            ).fetchone()[0]
            restart_dispatches = restart_conn.execute(
                "SELECT COUNT(*) FROM receipts"
            ).fetchone()[0]

            repair_conn.close()
            restart_conn.close()

            self.assertEqual(repair_charged, restart_charged)
            self.assertEqual(repair_dispatches, restart_dispatches)
        finally:
            shutil.rmtree(repair_dir, ignore_errors=True)
            shutil.rmtree(restart_dir, ignore_errors=True)

    def test_restart_no_double_charge(self):
        """Running restart twice must not double-charge."""
        run_scenario("restart", self.state_dir)
        db_path = os.path.join(self.state_dir, "sippy.db")
        conn = sqlite3.connect(db_path)
        charged_first = conn.execute(
            "SELECT total_charged FROM ledger"
        ).fetchone()[0]
        conn.close()

        run_scenario("restart", self.state_dir)
        conn = sqlite3.connect(db_path)
        charged_second = conn.execute(
            "SELECT total_charged FROM ledger"
        ).fetchone()[0]
        conn.close()

        self.assertEqual(charged_first, charged_second)


class TestHaltScenario(unittest.TestCase):
    def setUp(self):
        self.state_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.state_dir, ignore_errors=True)

    def test_halt_retains_v1_no_v2(self):
        run_scenario("halt", self.state_dir)
        v1 = read_file(os.path.join(self.state_dir, "report-v1.csv"))
        v2 = read_file(os.path.join(self.state_dir, "report-v2.csv"))
        self.assertIsNotNone(v1)
        self.assertEqual(v1, "event,time_ms\nA,2000\nB,1500\n")
        self.assertIsNone(v2)

    def test_halt_logs_late_return(self):
        run_scenario("halt", self.state_dir)
        db_path = os.path.join(self.state_dir, "sippy.db")
        conn = sqlite3.connect(db_path)
        cur = conn.execute(
            "SELECT COUNT(*) FROM events WHERE event_type = 'late_return'"
        )
        count = cur.fetchone()[0]
        conn.close()
        self.assertEqual(count, 1)

    def test_halt_idempotent(self):
        run_scenario("halt", self.state_dir)
        v1_first = read_file(os.path.join(self.state_dir, "report-v1.csv"))
        run_scenario("halt", self.state_dir)
        v1_second = read_file(os.path.join(self.state_dir, "report-v1.csv"))
        self.assertEqual(v1_first, v1_second)
        # No v2 created
        self.assertIsNone(read_file(os.path.join(self.state_dir, "report-v2.csv")))

    def test_halt_blocks_descendants(self):
        """Halt must prevent completion of in-flight repair."""
        run_scenario("halt", self.state_dir)
        # The halt marker exists
        self.assertIsNotNone(
            read_file(os.path.join(self.state_dir, "halt-marker.txt"))
        )
        # Evidence shows halt
        ev = read_file(os.path.join(self.state_dir, "evidence", "halt-evidence.txt"))
        self.assertIsNotNone(ev)
        self.assertIn("Halted", ev)


class TestBudgetScenario(unittest.TestCase):
    def setUp(self):
        self.state_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.state_dir, ignore_errors=True)

    def test_budget_retains_v1_no_v2(self):
        run_scenario("budget", self.state_dir)
        v1 = read_file(os.path.join(self.state_dir, "report-v1.csv"))
        v2 = read_file(os.path.join(self.state_dir, "report-v2.csv"))
        self.assertIsNotNone(v1)
        self.assertEqual(v1, "event,time_ms\nA,2000\nB,1500\n")
        self.assertIsNone(v2)

    def test_budget_evidence(self):
        run_scenario("budget", self.state_dir)
        ev = read_file(os.path.join(self.state_dir, "evidence", "budget-evidence.txt"))
        self.assertIsNotNone(ev, "budget-evidence.txt was not created")
        self.assertIn("Budget exhausted", ev)

    def test_budget_idempotent(self):
        run_scenario("budget", self.state_dir)
        v1_first = read_file(os.path.join(self.state_dir, "report-v1.csv"))
        run_scenario("budget", self.state_dir)
        v1_second = read_file(os.path.join(self.state_dir, "report-v1.csv"))
        self.assertEqual(v1_first, v1_second)
        self.assertIsNone(read_file(os.path.join(self.state_dir, "report-v2.csv")))

    def test_budget_no_repair_charged(self):
        run_scenario("budget", self.state_dir)
        db_path = os.path.join(self.state_dir, "sippy.db")
        conn = sqlite3.connect(db_path)
        charged = conn.execute(
            "SELECT total_charged FROM ledger"
        ).fetchone()[0]
        conn.close()
        # Only 2 readers charged, no repair
        self.assertEqual(charged, 2)


class TestCrossScenarioConsistency(unittest.TestCase):
    def setUp(self):
        self.repair_dir = tempfile.mkdtemp()
        self.restart_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.repair_dir, ignore_errors=True)
        shutil.rmtree(self.restart_dir, ignore_errors=True)

    def test_repair_restart_same_spend(self):
        run_scenario("repair", self.repair_dir)
        run_scenario("restart", self.restart_dir)

        repair_conn = sqlite3.connect(
            os.path.join(self.repair_dir, "sippy.db")
        )
        restart_conn = sqlite3.connect(
            os.path.join(self.restart_dir, "sippy.db")
        )

        repair_charged = repair_conn.execute(
            "SELECT total_charged FROM ledger"
        ).fetchone()[0]
        restart_charged = restart_conn.execute(
            "SELECT total_charged FROM ledger"
        ).fetchone()[0]

        repair_receipts = repair_conn.execute(
            "SELECT COUNT(*) FROM receipts"
        ).fetchone()[0]
        restart_receipts = restart_conn.execute(
            "SELECT COUNT(*) FROM receipts"
        ).fetchone()[0]

        repair_conn.close()
        restart_conn.close()

        self.assertEqual(repair_charged, restart_charged)
        self.assertEqual(repair_receipts, restart_receipts)

    def test_repair_restart_same_v2_content(self):
        run_scenario("repair", self.repair_dir)
        run_scenario("restart", self.restart_dir)

        v2_repair = read_file(os.path.join(self.repair_dir, "report-v2.csv"))
        v2_restart = read_file(os.path.join(self.restart_dir, "report-v2.csv"))
        self.assertEqual(v2_repair, v2_restart)
        self.assertEqual(v2_repair, "event,time_ms\nB,1500\nA,2000\n")


if __name__ == "__main__":
    unittest.main()
