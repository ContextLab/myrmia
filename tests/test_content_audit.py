"""Exercise trial replay against separate offline inputs."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from examples.content.audit import audit
from examples.content.trials import record
from tests.test_content_manager import part
from tests.test_content_reader import output


class AuditTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.case = dict(
            id="gaps",
            title="offline",
            sources=[("file", "file", "two words " * 3100)],
            request="Do this.",
        )

        class Fake:
            def __init__(self, model, timeout):
                self.model = model

            def structured(self, prompt, limit, window, schema):
                return self(prompt, limit, window, json.dumps([part(1), part(2)]))

            def __call__(self, prompt, limit, window, text="A contribution"):
                r = output(text)
                r.update(
                    model=self.model,
                    request=dict(
                        model=self.model,
                        think=False,
                        truncate=False,
                        messages=[dict(role="user", content=prompt)],
                        options=dict(num_ctx=window, num_predict=limit, temperature=0, seed=7),
                    ),
                )
                return r

        with redirect_stdout(io.StringIO()), patch("examples.content.trials.LocalChat", Fake):
            for mode in ("single", "team"):
                self.assertTrue(record(self.path, self.case, mode, "offline"))
        self.log = self.path / "team-gaps.jsonl"

    def change(self, action, key, value):
        events = list(map(json.loads, self.log.read_text().splitlines()))
        next(e for e in events if e["action"] == action)[key] = value
        self.log.write_text("".join(json.dumps(e) + "\n" for e in events))

    def test_pair(self):
        self.assertEqual(audit(self.path, "single-gaps", self.case)["calls"], 1)
        report = audit(self.path, "team-gaps", self.case)
        self.assertEqual(report["read_bytes"], 31000)
        self.assertEqual(report["jobs"], 2)

    def test_broken_trace_detected(self):
        self.change("inspect", "prompt", "other prompt")
        with self.assertRaisesRegex(ValueError, "Wrong input"):
            audit(self.path, "team-gaps", self.case)

    def test_missing_first_ranges_detected(self):
        self.change("ranges", "ranges", [])
        with self.assertRaisesRegex(ValueError, "Gap in reading"):
            audit(self.path, "team-gaps", self.case)

    def test_substitution_detected(self):
        self.change("result", "text", "different answer")
        with self.assertRaisesRegex(ValueError, "Final reply altered"):
            audit(self.path, "team-gaps", self.case)
