"""A stopped observation must remain visible in the frozen denominator."""

import json
import tempfile
import unittest
from pathlib import Path
from benchmarks.spending.audit import assignments, digest


class Captures(unittest.TestCase):
    def test_setup_and_interrupted_intake(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            freeze = root / "freeze.json"
            freeze.write_text('{"order":[[4,16,"B"]]}')
            p = root / "paired" / "04-16-B"
            p.mkdir(parents=True)
            (p / "start.json").write_text(json.dumps(dict(freeze=digest(freeze))))
            (p / "end.json").write_text("{}")

            def last():
                rows = list(assignments(root))
                self.assertEqual(len(rows), 13)
                return rows[-1]

            self.assertEqual(last()["status"], "incomplete")
            (p / "blocked.json").write_text('{"type":"error"}')
            self.assertEqual(last()["status"], "launch failed")
            (p / "server.log").write_text("load failed")
            self.assertEqual(last()["status"], "setup failed")
            (p / "ask.json").write_text("{}")
            self.assertEqual(last()["status"], "incomplete after intake")
            (p / "first.json").write_text('{"status":"returned"}')
            self.assertEqual(last()["first_hash"], digest(p / "first.json"))
            self.assertEqual(last()["status"], "incomplete capture")
