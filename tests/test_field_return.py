"""Observation checks without running the first-use cases."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks.field_return import freeze, run
from benchmarks.queued_trial import digest


class FirstRead(TestCase):
    def test_order_and_expansion(self):
        assignments = freeze.cases()
        self.assertEqual(len(assignments), len(freeze.ROUTES))
        self.assertTrue(all(set(case) == {"prompt", "inputs"} for case in assignments))
        self.assertEqual(assignments[1:3], assignments[3:5])
        self.assertFalse(assignments[-1]["inputs"])
        text = next(iter(assignments[2]["inputs"].values()))
        self.assertEqual(text.count("Intake slip "), 960)
        self.assertEqual(len(text.encode()), 88901)

    def test_changed_files(self):
        with TemporaryDirectory() as folder:
            base = Path(folder)
            expected = {"prompt": digest(b"Question"), "inputs": {"row": digest(b"data")}}
            (base / "prompt").write_text("Question")
            (base / "inputs").mkdir()
            (base / "inputs/row").write_bytes(b"data")
            (base / "source.json").write_text(json.dumps(expected))
            freeze.check(base, expected)
            for key in ("inputs/second", "minutes.txt", "inputs/row", "prompt"):
                with self.subTest(key=key):
                    p = base / key
                    old = p.read_bytes() if p.exists() else None
                    p.write_bytes(b"extra")
                    with self.assertRaises(AssertionError):
                        freeze.check(base, expected)
                    if old is None:
                        p.unlink()
                    else:
                        p.write_bytes(old)

    def test_post_error_keeps_capture(self):
        with TemporaryDirectory() as folder:
            base = Path(folder)
            for key in ("captures", "home", "state"):
                (base / key).mkdir()
            (base / "prompt").write_text("Write test.txt.")
            worker = {"endpoint": run.t.ENDPOINT, "model": run.t.MODEL, "reasoning": "auto"}
            with (
                patch.object(run, "execute", return_value=json.dumps(worker)),
                patch.object(run, "meta", side_effect=[None, RuntimeError("missing service")]),
                patch.object(run, "check"),
                patch.object(run, "capture") as capture,
                self.assertRaisesRegex(RuntimeError, "missing service"),
            ):
                run.start(base, {}, "inline", False)
            capture.assert_called_once_with(base, {}, "inline")
            self.assertTrue((base / "closed").is_dir())

    def test_specific_intake_failure(self):
        message = "No such file: minutes.txt"
        self.assertFalse(run.missing(None, message)["durable"])
        trace = {
            "run": None,
            "run_id": None,
            "events": [
                {"kind": "error", "data": {"type": "FileNotFoundError", "message": message}}
            ],
            "result_manifest": {"publication": None},
            "balance": {"dispatched": 0},
            "status": "stopped",
        }
        self.assertTrue(all(run.missing(trace, message).values()))
        self.assertFalse(all(run.missing(trace, "").values()))
        for changed in (
            {"run_id": "other"},
            {"balance": {"dispatched": 1}},
            {"result_manifest": {"publication": {"current": True}}},
            {"events": []},
        ):
            self.assertFalse(all(run.missing(trace | changed, message).values()))
