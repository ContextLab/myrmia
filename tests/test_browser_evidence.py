"""Browser observations must be independent of a model's confident verdict."""

import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
import wave

from myrmia import browser, review
from tests.browser_runtime import fixture_browser_args


def wav(frames):
    data = io.BytesIO()
    with wave.open(data, "wb") as out:
        out.setparams((2, 2, 44100, 0, "NONE", ""))
        out.writeframes(frames)
    return data.getvalue()


class Evidence(unittest.TestCase):
    def setUp(self):
        browser_options = fixture_browser_args()
        browser_options.__enter__()
        self.addCleanup(browser_options.__exit__, None, None, None)

    def test_wav_and_csv(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root, "tone.wav")
            data = wav(b"\x00\x00\x00\x80" * 44100)
            path.write_bytes(data)
            info = browser._file(path)
            self.assertTrue(info["valid"])
            self.assertEqual(info["peak"], 1)
            self.assertEqual(info["channels"], 2)
            self.assertEqual(info["seconds"], 1)
            for broken in (b"not a wav", wav(b""), data[:-4]):
                path.write_bytes(broken)
                self.assertFalse(browser._file(path)["valid"])
            path = path.with_suffix(".csv")
            path.write_text('a,b\n1,"two\nlines"\n2,3\n')
            self.assertEqual(browser._file(path)["dataRows"], 2)
            path.write_text("a,b\n")
            self.assertEqual(browser._file(path)["dataRows"], 0)
        self.assertEqual(review.required_exports("Export audio as tone.wav."), ["tone.wav"])

    def run_review(self, html, rubric, actions):
        records = []

        def ask(system, prompt):
            if "browser QA agent" in system:
                return json.dumps({"actions": actions})
            records.append(json.loads(prompt.splitlines()[-1]))
            return json.dumps(dict(verdict="PASS", evidence="Steps verified."))

        passed, note = browser.check(html.encode(), rubric, ask, lambda *_: None, lambda: False)
        if not records and ("Browser unavailable" in note or "Executable doesn't exist" in note):
            self.skipTest("Optional Chromium unavailable")
        self.assertEqual(len(records), 1, note)
        return passed, note, records[0]

    def test_named_page_keeps_full_criteria(self):
        rubric = "Build a single HTML page. Save as demo.html. " + "Help text. " * 340 + "Click Go."
        received = []

        def ask(system, prompt):
            received.append(json.loads(prompt.splitlines()[0]))
            if "browser QA agent" in system:
                return '{"actions":[["click","#go"]]}'
            return '{"verdict":"PASS","evidence":"Clicked Go."}'

        passed, note = browser.check(
            b'<button id="go">Go</button>', rubric, ask, lambda *_: None, lambda: False
        )
        if not received and ("Browser unavailable" in note or "Executable doesn't exist" in note):
            self.skipTest("Optional Chromium unavailable")
        self.assertTrue(passed, note)
        self.assertEqual([r["criteria"] for r in received], [rubric, rubric])
        self.assertEqual([r["expected_exports"] for r in received], [[], []])
        self.assertEqual(review.required_exports(rubric + " Download budget.csv."), ["budget.csv"])
        self.assertEqual(review.required_exports("Click to save copy.html."), ["copy.html"])

    def test_single_toggle_undo_independent_of_bulk_controls(self):
        page = (
            '<button aria-label="step 1" aria-pressed="false" onclick="this.setAttribute(\'aria-pressed\',\'true\')">Pad</button>'
            * 8
            + "<button>Undo</button>"
        )

        def ask(system, prompt):
            if "browser QA agent" in system:
                return '{"actions":[["click","text=Undo"]]}'
            return '{"verdict":"PASS","evidence":"Undo works."}'

        passed, note = browser.check(
            page.encode(),
            "Grid of toggle pads with Undo",
            ask,
            lambda *_: None,
            lambda: False,
            visual_brief="Sequencer",
        )
        if "Browser unavailable" in note or "Executable doesn't exist" in note:
            self.skipTest("Optional Chromium unavailable")
        self.assertIs(passed, False, note)
        self.assertIn("edited pad", note)

    def test_conflicting_verdict_does_not_trigger_rewrite(self):
        for conclusion in ("No observed defect found.", "PASS.", "No defect."):

            def ask(system, prompt):
                if "browser QA agent" in system:
                    return '{"actions":[["click","button"]]}'
                return json.dumps(dict(verdict="FAIL", evidence="Button works. " + conclusion))

            passed, note = browser.check(
                b"<button>Run</button>", "Click Run", ask, lambda *_: None, lambda: False
            )
            if "Browser unavailable" in note or "Executable doesn't exist" in note:
                self.skipTest("Optional Chromium unavailable")
            self.assertIsNone(passed, note)
            self.assertIn("Conflicting review", note)

    def test_real_oscillator_and_two_versions_with_same_filename(self):
        def link(samples):
            data = base64.b64encode(wav(samples)).decode()
            return f'<a download="mix.wav" href="data:audio/wav;base64,{data}">Save</a>'

        source = (
            """<button onclick="start()">Play</button><button onclick="osc.stop()">Stop</button>
        <script>let osc;function start(){let c=new AudioContext();osc=c.createOscillator();
        const gain=c.createGain(); gain.gain.value=.01; osc.connect(gain);gain.connect(c.destination);
        osc.start()}</script>"""
            + link(b"\x00\x02\x00\x02" * 512)
            + link(bytes(2048))
        )
        passed, note, state = self.run_review(
            source,
            "Play and stop audio. Export mix.wav.",
            [
                ["click", "text=Play"],
                ["wait", 300],
                ["click", "text=Stop"],
                ["wait", 300],
                ["click", "a:first-of-type"],
                ["click", "a:last-of-type"],
            ],
        )
        self.assertTrue(passed, note)
        self.assertGreater(state["trace"][1]["webAudio"]["peak"], 0)
        self.assertEqual(state["trace"][3]["webAudio"]["peak"], 0)
        self.assertEqual(
            [(f["step"], f["silent"]) for f in state["downloads"]], [(5, False), (6, True)]
        )

    def test_explicit_id_and_history(self):
        self.assertEqual(
            browser._required_ids("Slider #time and count #total. Color #ffe."), ["#time", "#total"]
        )
        trace = [dict(step=i, text="repeat" * 50) for i in range(48)]
        history, omitted = browser._review_history(trace, [])
        self.assertFalse(omitted)
        self.assertEqual(len(json.loads(history)["trace"]), 48)
        for step in trace:
            step["element"] = "large" * 100
        history, omitted = browser._review_history(trace, [])
        self.assertTrue(omitted)
        self.assertLessEqual(len(history), 16000)
        self.assertEqual(json.loads(history)["trace"][-1]["step"], 47)

    def test_follow_up_on_missing_evidence_in_same_page(self):
        calls = []

        def ask(system, prompt):
            calls.append(system)
            if len(calls) == 1:
                return '{"actions":[["click","button"]]}'
            if len(calls) == 2:
                return '{"verdict":"INCOMPLETE","evidence":"Inspect button after click"}'
            if len(calls) == 3:
                return '{"actions":[["inspect","button"]]}'
            self.assertEqual(
                json.loads(prompt.splitlines()[-1])["trace"][-1]["element"]["text"], "Done"
            )
            return '{"verdict":"PASS","evidence":"Clicked and observed Done"}'

        passed, note = browser.check(
            b"""<button onclick="this.textContent='Done'">Run</button>""",
            "Click Run",
            ask,
            lambda *_: None,
            lambda: False,
        )
        if not calls and ("Browser unavailable" in note or "Executable doesn't exist" in note):
            self.skipTest("Optional Chromium unavailable")
        self.assertTrue(passed, note)
        self.assertEqual(len(calls), 4)

    def test_hover_updates_observation(self):
        html = """<button id="point" onmouseenter="this.textContent='Event 10'">Data</button>"""
        passed, note, state = self.run_review(html, "Hover over the point", [["hover", "#point"]])
        self.assertTrue(passed, note)
        self.assertIn("Event 10", state["trace"][0]["text"])

    def test_fake_audio_does_not_pass(self):
        source = """<button onclick="this.textContent='Playing';let c=new AudioContext();
            c.createGain().connect(c.destination)">Play</button>"""
        passed, note, _ = self.run_review(source, "Play audio", [["click", "button"]])
        self.assertIsNone(passed)
        self.assertIn("not measured", note)

    def test_visual_playback_needs_no_audio(self):
        self.assertIsNone(browser._audio_gap("Play/Pause. Reset stops timeline playback.", [], []))

    def test_partial_plan_checks_dynamic_toggle_and_allows_release(self):
        html = """<button id="play" aria-label="Play" onclick="toggle(this)">▶ Play</button>
        <button>Stop recording</button><script>
        let osc; function toggle(b){
          if(osc){setTimeout(()=>osc.stop(),420); b.textContent='Play';return}
          const c=new AudioContext(); osc=c.createOscillator();osc.connect(c.destination);
          osc.start(); b.textContent='■ Stop'
        }</script>"""
        passed, note, state = self.run_review(html, "Play and stop music", [["click", "#play"]])
        self.assertTrue(passed, note)
        self.assertEqual(len(state["trace"]), 2)
        self.assertTrue(state["trace"][1]["afterStop"])
        self.assertEqual(state["trace"][1]["tailPeak"], 0)

    def test_unrelated_pause_is_not_audio_evidence(self):
        html = """<button onclick="let c=new AudioContext(),o=c.createOscillator();
          o.connect(c.destination);o.start()">Play</button><button>Pause slideshow</button>"""
        passed, note, state = self.run_review(
            html,
            "Play and pause audio",
            [["click", "text=Play"], ["click", "text=Pause slideshow"]],
        )
        self.assertIsNone(passed, note)
        self.assertEqual(len(state["trace"]), 2)
        self.assertNotIn("afterStop", state["trace"][1])

    def test_stop_does_not_silence_source(self):
        html = b"""<button onclick="let c=new AudioContext(),o=c.createOscillator();o.connect(c.destination);o.start()">Play</button>
        <button>Stop</button>"""
        passed, note = browser.check(
            html,
            "Play audio, then Stop",
            lambda *_: '{"actions":[["click","text=Play"],["click","text=Stop"]]}',
            lambda *_: None,
            lambda: False,
        )
        if "Browser unavailable" in note or "Executable doesn't exist" in note:
            self.skipTest("Optional Chromium unavailable")
        self.assertIs(passed, False, note)
        self.assertIn("remained active", note)

    def test_no_wav_or_stop_evidence(self):
        self.assertTrue(browser._audio_gap("Export WAV", [], []))
        trace = [dict(webAudio=dict(peak=0.5)), dict(webAudio=dict(peak=0))]
        self.assertTrue(browser._audio_gap("Play and stop audio", trace, []))
