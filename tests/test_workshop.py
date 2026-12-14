"""The gallery workshop exercises the real scheduler with offline answers."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from examples.gallery import workshop
from myrmia import WorkerResult

PRINT = """<!doctype html><html><body><canvas width="1600" height="2000"></canvas>
<input type="range" id="twist"><input type="range" id="phase"><input type="range" id="weave">
<script>draw(c, state)</script></body></html>"""
RAIL = """<html><body><select id="from"></select><select id="to"></select>
<span id="minutes"></span><div id="route"></div>
<input type="checkbox" id="Amber"><input type="checkbox" id="Blue">
<input type="checkbox" id="Mint"><input type="checkbox" id="Violet">
<input type="checkbox" id="Coral"><script>fastest(a,b,c)</script></body></html>"""
DRAW = "function draw(canvas, state) {return state.twist;}"


class Workshop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name, "run")

    def test_scoped_prompts(self):
        for name, goal in workshop.BRIEFS.items():
            roles = workshop.assignments(name)
            signature, algorithm, interface = workshop.CONTRACTS[name]
            self.assertIn(goal, roles["interface"])
            self.assertIn(interface, roles["interface"])
            self.assertIn(signature, roles["interface"])
            self.assertIn(algorithm, roles["engine"])
            self.assertIn(signature, roles["engine"])
            self.assertNotIn("Return HTML", roles["engine"])
            self.assertNotIn("single offline HTML", roles["engine"])
        self.assertIn("Port 4 Market", workshop.assignments("rail")["engine"])

    def test_required_handoff(self):
        self.assertEqual(workshop.validate("rail", "interface", RAIL), RAIL)
        for bad in (
            RAIL.replace("Amber", "amber"),
            RAIL.replace("select", "div"),
            RAIL.replace("fastest(a,b,c)", "function fastest(a,b,c){}"),
            RAIL.replace("fastest", "other"),
        ):
            with self.assertRaises(ValueError):
                workshop.validate("rail", "interface", bad)
        for bad in (
            PRINT.replace("1600", "800"),
            PRINT.replace("phase", "twist"),
            PRINT.replace('id="phase"', 'id="sPhase"') + "<!-- id=phase -->",
        ):
            with self.assertRaises(ValueError):
                workshop.validate("print", "interface", bad)
        with self.assertRaises(ValueError):
            workshop.validate("print", "engine", PRINT)

    def test_retries_preserve_original_replies_and_solo_prompt(self):
        def respond(request):
            if request.system:
                return WorkerResult(True, "{}")
            if request.prompt == workshop.BRIEFS["print"]:
                return WorkerResult(True, PRINT)
            retry = "Previous attempt rejected" in request.prompt
            if request.prompt.startswith("Only JavaScript"):
                return WorkerResult(True, DRAW if retry else PRINT)
            return WorkerResult(True, PRINT if retry else PRINT.replace("twist", "sTwist"))

        with patch.object(workshop.OpenAICompatWorker, "run", side_effect=respond) as model:
            workshop.build("print", self.folder, "offline")
        self.assertEqual(model.call_count, 6)
        self.assertIn(
            "id=twist", json.loads((self.folder / "interface2.json").read_text())["prompt"]
        )
        self.assertEqual(json.loads((self.folder / "engine.json").read_text())["text"], PRINT)
        self.assertEqual((self.folder / "solo.html").read_text(), PRINT)
        page = (self.folder / "team.html").read_text()
        self.assertLess(page.index(DRAW), page.index("draw(c, state)"))

    def test_failed_team_still_runs_solo_and_resumes_only_failed_module(self):
        def respond(request):
            if request.system:
                return WorkerResult(True, "{}")
            if request.prompt.startswith("Only JavaScript"):
                return WorkerResult(True, DRAW)
            if request.prompt == workshop.BRIEFS["print"]:
                return WorkerResult(True, PRINT)
            return WorkerResult(False, error="generation stopped")

        with patch.object(workshop.OpenAICompatWorker, "run", side_effect=respond):
            with self.assertRaisesRegex(RuntimeError, "team failed"):
                workshop.build("print", self.folder, "offline")
        self.assertFalse((self.folder / "team.html").exists())
        self.assertEqual((self.folder / "solo.html").read_text(), PRINT)
        with patch.object(
            workshop.OpenAICompatWorker, "run", return_value=WorkerResult(True, PRINT)
        ) as model:
            with self.assertRaises(ValueError):
                workshop.build("rail", self.folder, "offline", resume=True)
            with self.assertRaises(ValueError):
                workshop.build("print", self.folder, "other", resume=True)
            workshop.build("print", self.folder, "offline", resume=True)
            workshop.build("print", self.folder, "offline", resume=True)
            model.assert_called_once()
        self.assertTrue((self.folder / "interface3.json").is_file())
        self.assertIn(DRAW, (self.folder / "team.html").read_text())

    def test_solo_recovery_preserves_partial_receipt_and_team(self):
        self.folder.mkdir()
        (self.folder / "proposal.json").write_text(
            json.dumps(dict(prompt=workshop.BRIEFS["rail"], model="offline"))
        )
        (self.folder / "team.html").write_text(RAIL)
        (self.folder / "solo.json").write_text('{"prompt":')
        with patch.object(
            workshop.OpenAICompatWorker, "run", return_value=WorkerResult(True, RAIL)
        ) as model:
            workshop.build("rail", self.folder, "offline", resume=True)
            model.assert_called_once()
            self.assertEqual(model.call_args.args[0].prompt, workshop.BRIEFS["rail"])
        self.assertEqual((self.folder / "solo.json").read_text(), '{"prompt":')
        self.assertTrue((self.folder / "solo2.json").exists())
        self.assertEqual((self.folder / "team.html").read_text(), RAIL)
