"""Independent regression controls for the additional gallery probes."""

import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.gallery.perception import _geometry, measure


class ProjectionTests(unittest.TestCase):
    def test_rotation_and_translation_do_not_hide_a_collapsed_projection(self):
        def probe(points):
            return _geometry(
                500,
                500,
                len(points),
                sum(x for x, _ in points),
                sum(y for _, y in points),
                sum(x * x for x, _ in points),
                sum(y * y for _, y in points),
                sum(x * y for x, y in points),
            )

        self.assertFalse(probe([])["passed"])
        for direction in (-1, 1):
            points = [(200 + i, 150 + direction * i + j) for i in range(120) for j in range(5)]
            self.assertFalse(probe(points)["passed"])
        self.assertTrue(
            probe([(x, y) for x in range(50, 450, 4) for y in range(50, 450, 4)])["passed"]
        )


@unittest.skipUnless(importlib.util.find_spec("playwright"), "Install the browser extra")
class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright

        manager = sync_playwright()
        driver = manager.start()
        cls.addClassCleanup(manager.__exit__, None, None, None)
        path = os.getenv("CHROMIUM") or driver.chromium.executable_path
        if not Path(path).is_file():
            raise unittest.SkipTest("Install Playwright Chromium or set CHROMIUM")
        from tests.browser_runtime import IsolatedPages, single_process

        cls.browser = (
            IsolatedPages(driver, chromium_sandbox=True)
            if single_process()
            else driver.chromium.launch(executable_path=path, chromium_sandbox=True)
        )
        cls.addClassCleanup(cls.browser.close)

    def test_screen_difference_ignores_fixed_background(self):
        page = b"""
        <input type=range id=mag min=2.5 max=7.5 step=0.1 value=2.5>
        <canvas width=360 height=250></canvas>
        <script>
        const g=document.querySelector("canvas").getContext("2d");
        function render(){
          g.fillStyle="#123";g.fillRect(0,0,360,250);
          g.fillStyle="white";
          for(let x=0;x<360;x+=20) g.fillRect(x,0,2,250);
          if (mag.value==2.5) for(let j=40;j<220;j++) g.fillRect(j,j,4,4);
        }
        mag.oninput=render;
        render();
        </script>
        """
        with TemporaryDirectory() as folder:
            output = Path(folder)
            result = measure(self.browser, "atlas", page, output, "line")
            self.assertFalse(result["passed"])
            self.assertLess(result["axis_ratio"], 0.05)
            self.assertTrue((output / "line-full.png").is_file())
            self.assertTrue((output / "line-empty.png").is_file())

    def test_stereo_signal_stops_only_when_disconnected(self):
        # Opposite-polarity channels would disappear in a mono downmix.
        page = b"""
        <button id="play">Play</button><button id="stop">Stop</button>
        <script>
        let ctx, mix;
        document.getElementById("play").onclick=()=>{
          ctx=new AudioContext();
          const synth=ctx.createOscillator(), inverse=ctx.createGain();
          inverse.gain.value=-1;
          mix=ctx.createChannelMerger(2);
          synth.connect(mix,0,0);
          synth.connect(inverse).connect(mix,0,1);
          mix.connect(ctx.destination);
          synth.start();
        };
        document.getElementById("stop").onclick=()=>{
          document.getElementById("stop").textContent="Stopped";
          DISCONNECT
        };
        </script>
        """
        for stop, expected in [(b"mix.disconnect(ctx.destination)", True), (b"", False)]:
            with self.subTest(disconnect=expected):
                result = measure(
                    self.browser, "sound", page.replace(b"DISCONNECT", stop), None, "sound"
                )
                self.assertGreater(result["play_peak"], 0.5)
                self.assertEqual(result["passed"], expected)
                self.assertEqual(all(peak == 0 for peak in result["stop_peaks"]), expected)
