"""Run the offline observer controls, including inherited references. No study access."""

import os
import sys
import unittest

from .task_matrix import ROOT, rows


def protect_studies(event, args):
    """Tripwire for accidental use of the full archive and legacy answer key."""
    if event != "open" or not args or not isinstance(args[0], (str, bytes)):
        return
    name = os.fsdecode(args[0])
    if os.path.basename(name) in ("oz.zip", "oz_events.py") or "oz_events." in name:
        path = os.path.realpath(name)
        if path == str(ROOT / "examples/oz/oz.zip") or path.startswith(
            str(ROOT / "benchmarks") + "/"
        ):
            raise PermissionError("No Oz study access in offline controls")


def main():
    if not os.environ.get("MYRMIA_TEST_LEAN"):
        sys.exit("Set MYRMIA_TEST_LEAN=1 with the pinned local toolchain for the proof controls")
    if "benchmarks.oz_events" in sys.modules:
        sys.exit("Unexpected study key in process")
    sys.addaudithook(protect_studies)
    modules = {row.oracle for row in rows()} | {
        "test_task_assessment",
        "test_prose_review",
        "test_task_gates",
        "test_task_observer",
        "test_task_projections",
        "test_oz_evidence",
    }
    suite = unittest.TestSuite()
    for module in sorted(modules):
        group = unittest.defaultTestLoader.loadTestsFromName("tests." + module)
        if not group.countTestCases():
            sys.exit("Empty reference control: " + module)
        suite.addTests(group)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or result.skipped or result.expectedFailures:
        sys.exit("Incomplete offline controls")


if __name__ == "__main__":
    main()
