"""Check public, recorded service windows without the private source texts."""

from contextlib import redirect_stdout
from io import StringIO
import json
from unittest import TestCase

from benchmarks import reader_deadlines as replay


class ReaderDeadlines(TestCase):
    def setUp(self):
        self.data = json.loads((replay.HERE / "timings.json").read_bytes())

    def test_replay(self):
        with redirect_stdout(StringIO()):
            replay.validate(self.data)
        stopped = self.data[replay.INTERRUPTED]["decisions"][-1]
        self.assertAlmostEqual(replay.windows(stopped, 0.5)[0], 11.56930656)

    def test_censored(self):
        stopped = self.data[replay.INTERRUPTED]["decisions"][-1]
        for turn in self.data[replay.INTERRUPTED]["decisions"]:
            turn["duration"] = 600
        self.data[replay.INTERRUPTED]["reads"].append(700)
        with redirect_stdout(StringIO()):
            replay.validate(self.data)
            stopped["turn"] = "answer"
            with self.assertRaises(ValueError):
                replay.validate(self.data)

    def test_reject_wrong_old_budget(self):
        self.data[replay.INTERRUPTED]["decisions"][-1]["assigned"] += 0.001
        with self.assertRaises(AssertionError):
            replay.validate(self.data)

    def test_fixed_work_between_limits(self):
        with self.assertRaisesRegex(ValueError, "Reader timed out"):
            replay.pressure(0.25, 600, fixed=[9, 8, 8, 8, 8])
        self.assertEqual(replay.pressure(0.5, 600, fixed=[9, 8, 8, 8, 8]), 558)
