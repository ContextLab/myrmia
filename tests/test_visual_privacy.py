"""Exercise local-only image review with mocked model requests and real rendered pages."""

import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from tests.browser_runtime import fixture_browser_args
from myrmia import LM_STUDIO, OLLAMA, WorkerRequest, browser, visual
from myrmia.workers.openai_compat import OpenAICompatWorker
from tests.test_models import reply


class ScreenPrivacy(unittest.TestCase):
    @patch("myrmia.visual._get_json")
    def test_vision_requires_explicit_matching_metadata(self, get):
        worker = dict(model="local-model", endpoint=LM_STUDIO)
        for destination in ({"endpoint": OLLAMA}, {"provider": "ssh"}, {"provider": "openai"}):
            self.assertFalse(visual.supports_images({**worker, **destination}))
        get.assert_not_called()
        model = {"key": "local-model", "capabilities": {"vision": True}}
        get.return_value = {"models": [model]}
        self.assertTrue(visual.supports_images(worker))
        get.assert_called_once_with("http://127.0.0.1:1234/api/v1/models", timeout=2)
        self.assertFalse(visual.supports_images(dict(worker, model="unknown")))
        model["capabilities"]["vision"] = "false"
        self.assertFalse(visual.supports_images(worker))
        get.side_effect = OSError("offline")
        self.assertFalse(visual.supports_images(worker))

    @patch("myrmia.workers.openai_compat._post_json")
    def test_request_rechecks_destination(self, post):
        request = WorkerRequest(prompt="review", meta={"screenshot": "fixture-image"})
        for endpoint, provider in (
            (LM_STUDIO, "openai"),
            (OLLAMA, None),
            ("http://127.0.0.1:12345/v1", None),
            ("https://example.invalid/v1", None),
        ):
            worker = OpenAICompatWorker("test", endpoint=endpoint, provider=provider)
            self.assertFalse(worker.run(request).ok)
        post.assert_not_called()
        post.return_value = reply("ok")
        local = OpenAICompatWorker("test", endpoint=LM_STUDIO)
        self.assertTrue(local.run(request).ok)
        content = post.call_args.args[1]["messages"][-1]["content"]
        self.assertEqual(content[1]["image_url"]["url"], "data:image/png;base64,fixture-image")

    @patch("myrmia.workers.openai_compat._post_json")
    def test_no_image_material_in_review_receipts_or_errors(self, post):
        secret = "sensitive-viewport" * 10
        reflected = "data:image/png;base64," + secret
        post.side_effect = [
            HTTPError(LM_STUDIO, 400, "bad", {}, io.BytesIO(reflected.encode())),
            OSError(reflected),
            reply(reflected),
            reply(secret),
            reply(tools=[{"arguments": reflected}]),
        ]
        worker = OpenAICompatWorker("test", endpoint=LM_STUDIO)
        request = WorkerRequest(prompt="inspect", meta={"screenshot": secret})
        for _ in range(5):
            result = worker.run(request)
            self.assertFalse(result.ok)
            self.assertNotIn("sensitive-viewport", repr(result))
            self.assertNotIn("data:image", repr(result))


class RenderedEvidence(unittest.TestCase):
    def test_unpopulated_or_deliberately_linear_plots(self):
        blank = {"tiles": 0, "foreground": 0, "minorSpread": 0}
        for brief in (
            "Upload a CSV to populate a 3D scatterplot.",
            "Start with an empty point cloud.",
            "Show a blank point cloud until data arrives.",
            "A waveform editor, initially disabled until import.",
            "An oscilloscope that displays silence before playback.",
        ):
            self.assertEqual(visual.finding(brief, blank, {}), "", brief)
        self.assertTrue(visual.finding("Display a waveform before playback.", blank, {}))
        narrow = {"tiles": 15, "foreground": 2000, "minorSpread": 0.004}
        self.assertFalse(visual.finding("Draw a collinear point cloud.", narrow, {}))
        self.assertTrue(visual.finding("Draw a 3D point cloud.", narrow, {}))

    def test_legend_defect_is_not_evidence_of_missing_points(self):
        stats = {"tiles": 22, "foreground": 4000, "minorSpread": 0.21}
        brief = "Show a 3D point cloud."
        for defect in ("The legend is missing.", "Missing chart legend."):
            self.assertFalse(visual.finding(brief, stats, {"defect": defect}))
        self.assertTrue(visual.finding(brief, stats, {"defect": "The plot is empty."}))

    @fixture_browser_args(isolate_helpers=True)
    def test_delayed_plot_is_remeasured_before_review(self):
        source = b"""<canvas width="480" height="320"></canvas><button>OK</button>
        <script>setTimeout(()=>{
          const ctx=document.querySelector('canvas').getContext('2d');
          for(let x=5;x<480;x+=8) for(let y=5;y<320;y+=8) ctx.fillRect(x,y,4,4)
        },450)</script>"""
        brief = "Show a 3D point cloud with an OK button."
        calls = []

        def ask(system, prompt, *, screenshot=None):
            calls.append((prompt, screenshot))
            if system.startswith(browser.PLAN):
                return json.dumps({"actions": [["click", "button"]]})
            return json.dumps({"verdict": "PASS", "evidence": "Confirmed OK button."})

        passed, note = browser.check(
            source, brief, ask, lambda *_: None, lambda: False, visual_brief=brief, vision=True
        )
        if "Browser unavailable" in note or "Executable doesn't exist" in note:
            self.skipTest("Optional Chromium unavailable")
        self.assertTrue(passed, note)
        (plan, image), (judge, second) = calls
        self.assertGreater(json.loads(plan)["initial"]["plot"]["tiles"], 100)
        self.assertTrue(image.startswith("iVBOR"))
        self.assertIsNone(second)
        self.assertNotIn(image, judge)
