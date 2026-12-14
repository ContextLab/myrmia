"""Run exactly the files included in the tutorials and compare their displayed stdout."""

import io
import os
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from http.server import HTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from myrmia import Client

ROOT = Path(__file__).resolve().parents[1]


class Tutorials(unittest.TestCase):
    def test_all_tutorials(self):
        text = (ROOT / "docs/tutorials.md").read_text()
        cases = re.findall(
            r"```\{literalinclude\} ../examples/([\w-]+\.py)\n.*?```\n\n```text\n(.*?)```",
            text,
            flags=re.S,
        )
        files = sorted(p.name for p in (ROOT / "examples").glob("*.py"))
        self.assertTrue(cases)
        self.assertEqual(sorted(name for name, _ in cases), files)
        for name, expected in cases:
            with self.subTest(example=name), tempfile.TemporaryDirectory() as tmp:
                env = dict(os.environ, MYRMIA_STATE=tmp, PYTHONOPTIMIZE="")
                if not env.get("MYRMIA_TEST_INSTALLED"):
                    env["PYTHONPATH"] = str(ROOT)
                result = subprocess.run(
                    [sys.executable, "-B", str(ROOT / "examples" / name)],
                    cwd=tmp,
                    env=env,
                    timeout=45,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, expected)

    def test_survey_fallback_uses_two_model_calls_and_one_python_owner(self):
        example = runpy.run_path(str(ROOT / "examples/local_chat.py"))
        with HTTPServer(("127.0.0.1", 0), example["Fixture"]) as server, ExitStack() as cleanup:
            thread = Thread(target=server.serve_forever)
            thread.start()
            cleanup.callback(thread.join)
            cleanup.callback(server.shutdown)
            with tempfile.TemporaryDirectory() as folder, Client(folder) as client:
                worker = client.add_worker(
                    "survey-fixture", endpoint=f"http://127.0.0.1:{server.server_port}/v1"
                )
                with (
                    patch.object(client, "draft", side_effect=ValueError("Unreadable plan")),
                    patch("builtins.input", return_value="y"),
                    redirect_stdout(io.StringIO()) as output,
                ):
                    example["survey"](client, worker, live=True)
                self.assertIn("North=7, South=11, Total=18", output.getvalue())
                (row,) = client.runs()
                attempts = client.run(row["id"]).snapshot()["attempts"]
                self.assertEqual(
                    [a["worker_id"] for a in attempts], [worker, worker, "scripted-report writer"]
                )

    def test_readme(self):
        readme = (ROOT / "README.md").read_text()
        script, expected = re.search(
            r"```python\n(.*?)```\n\n```text\n(.*?)```", readme, re.S
        ).groups()
        result = subprocess.run(
            [sys.executable, "-B", "-c", script],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=45,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, expected)


if __name__ == "__main__":
    unittest.main()
