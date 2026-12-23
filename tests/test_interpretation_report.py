"""Offline failure replay and synthetic rejection checks. No private data needed."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks import name_trial
from benchmarks.interpretation import report, stopped
from benchmarks.interpretation.run import trial

SENTINEL = "UNPUBLISHABLE_SYNTHETIC_TEXT"


def envelope(text, tokens=805):
    return json.dumps(
        {
            "model": trial.MODEL,
            "choices": [
                {"finish_reason": "stop", "message": {"content": text, "role": "assistant"}}
            ],
            "usage": {
                "prompt_tokens": 201,
                "completion_tokens": tokens,
                "total_tokens": 201 + tokens,
            },
        }
    ).encode()


class Interrupted(TestCase):
    def test_replay(self):
        data = report.study()
        page = report.PAGE.read_text()
        self.assertEqual(page, report.render(data))
        self.assertEqual(
            json.loads(page.split('id="records">', 1)[1].split("</script>", 1)[0]), data
        )
        summary = report.summarize(data)
        self.assertEqual(report.read(report.ROOT / "summary.json"), summary)
        self.assertEqual((summary["sent"], len(summary["unsent"])), (32, 20))
        self.assertEqual(summary["tokens"]["total_tokens"], 18800)
        self.assertNotIn("reply", data["record"]["replies"]["16A"])
        self.assertNotIn(SENTINEL, page)

    def test_no_text(self):
        raw = envelope(SENTINEL + "</think>done")
        body = report.study()["record"]["freeze"]["calls"]["16A"]
        result = stopped.receipt(raw, body, True)
        self.assertNotIn(SENTINEL, json.dumps(result))
        self.assertNotIn("reply", result)
        with self.assertRaises(AssertionError):
            stopped.receipt(envelope(SENTINEL + "</think>done", tokens=803), body, True)
        with self.assertRaises(AssertionError):
            stopped.receipt(raw, body, False)
        with self.assertRaises(AssertionError):
            stopped.receipt(envelope("done"), body, True)
        with self.assertRaisesRegex(ValueError, "Unexpected reasoning"):
            stopped.receipt(envelope(r"\u003c/think>"), body, False)

    def test_inventory(self):
        # Make a wholly synthetic on-disk inventory, then change one part at a time.
        record = report.study()["record"]
        freeze = record["freeze"]
        stop = record["stop"]
        with TemporaryDirectory() as root:
            folder = Path(root) / "attempt"
            folder.mkdir()
            for name in (
                "attempt",
                "before.json",
                "freeze.json",
                "load-request.json",
                "load.json",
                "preload-resources.json",
                "ready.json",
                "stop.json",
            ):
                (folder / name).touch()
            for name in record["replies"]:
                for suffix in (
                    ".request",
                    ".raw",
                    "-duration.json",
                    "-intent.json",
                    "-resources.json",
                    "-status.json",
                ):
                    (folder / (name + suffix)).touch()
                if name != "16A":
                    for suffix in (".json", "-reading.json"):
                        (folder / (name + suffix)).touch()
            index = folder.parent / "observed-files.json"
            trial.save(index, trial.files(folder))
            with patch.object(stopped, "INVENTORY", trial.digest(index.read_bytes())):
                stopped.verify_inventory(folder, freeze, stop)
                for target in ("01A.raw", "16A.request", "16A-status.json", "17A.request"):
                    f = folder / target
                    existed = f.exists()
                    f.write_text("changed")
                    with self.assertRaises(AssertionError):
                        stopped.verify_inventory(folder, freeze, stop)
                    if existed:
                        f.write_text("")
                    else:
                        f.unlink()
                with self.assertRaises(AssertionError):
                    stopped.verify_inventory(folder, freeze, dict(stop, error="TimeoutError"))
                with self.assertRaises(AssertionError):
                    stopped.verify_inventory(
                        folder, dict(freeze, order=list(reversed(freeze["order"]))), stop
                    )
                with self.assertRaisesRegex(ValueError, "Stopped or unfinished"):
                    name_trial.verified(folder)
