"""No inference or external data for the history sizing control."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from benchmarks.spending import project_fit as fit


class ProjectFit(unittest.TestCase):
    def test_serialized_history(self):
        with TemporaryDirectory() as tmp:
            archive = Path(tmp) / "archive"
            out = Path(tmp) / "new"
            out.mkdir()
            fit.sim.run(archive, legacy=True)
            paths = list(fit.inputs(archive, out, True))
            self.assertEqual(list(fit.inputs(archive, out, False)), paths)
            self.assertEqual(len(paths), 40)
            end = [row for row in paths if row[1] == "writer-5"]
            self.assertEqual(len(end), 6)
            for name, _, call, cumulative in end:
                self.assertEqual(len(cumulative), 11 if name.startswith("client") else 12)
                self.assertIn("Bay correction July 19.", str(cumulative))
                self.assertEqual(call["messages"][-2:], cumulative[-2:])
            guard = archive / "direct-full-guard.json"
            original = guard.read_text()
            guard.write_text(json.dumps(dict(json.loads(original), tools=[{"dummy": 1}])))
            with self.assertRaisesRegex(ValueError, "Guarded operations"):
                list(fit.inputs(archive, out, False))
            shortened = json.loads(original)
            for field in ("sent", "requests"):
                shortened[field].pop()
            guard.write_text(json.dumps(shortened))
            with self.assertRaisesRegex(ValueError, "Incomplete guard"):
                list(fit.inputs(archive, out, False))
            guard.write_text(original)
            path = out / "direct-full-spaced.json"
            data = json.loads(path.read_text())
            for payload in (data["requests"][4]["proposed"], data["sent"][4]):
                payload["messages"][0]["content"] += " changed"
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "Unmatched history"):
                list(fit.inputs(archive, out, False))
            data["sent"][4]["messages"][-1]["content"] += " altered"
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "Payload changed"):
                list(fit.inputs(archive, out, False))

    def test_template_boundary(self):
        def count(tokens):
            def rpc(path, data):
                if path == "/apply-template":
                    return dict(prompt="Rendered input")
                self.assertEqual(path, "/tokenize")
                self.assertEqual(
                    data, dict(content="Rendered input", add_special=False, parse_special=True)
                )
                return dict(tokens=tokens)

            return fit.measure(rpc, [dict(role="user", content="input")])

        with self.assertRaisesRegex(ValueError, "lost message"):
            fit.measure(lambda *args: dict(prompt="other"), [dict(content="correction")])
        self.assertTrue(count([0] * 3327)["fits"])
        self.assertFalse(count([0] * 3328)["fits"])
        for tokens in ([], [True], [-1], "word"):
            with self.assertRaisesRegex(ValueError, "Invalid token"):
                count(tokens)
