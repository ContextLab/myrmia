"""Offline checks for optional local decisions, installation and planning budgets."""

import io
import os
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client, Job, openjev
from myrmia.hardware import GIB
from tests.test_models import reply


@patch.dict(os.environ, {"MYRMIA_OPENJEV": "auto"})
class OpenJev(unittest.TestCase):
    def setUp(self):
        self.info = dict(system="Linux", disk=20 * GIB, ram=11 * GIB, gpus=[])
        for name in ("_get_json", "_post_json", "hardware", "_install"):
            mock = patch.object(openjev, name)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)
        self.hardware.return_value = self.info
        self._get_json.return_value = {"models": []}
        self._post_json.return_value = {"modelfile": "FROM /models/blobs/sha256-" + openjev.SHA}

    def test_install_once_on_supported_host(self):
        self.assertEqual(openjev.openjev_status(), "available")
        self._install.assert_not_called()
        self.assertEqual(openjev.openjev_status(install=True), "ready")
        self._get_json.return_value = {"models": [{"name": openjev.MODEL}]}
        self.info["disk"] = 0
        self.assertEqual(openjev.openjev_status(install=True), "ready")
        self._install.assert_called_once()
        self._post_json.return_value = {"modelfile": "FROM other-model"}
        self.assertEqual(openjev.assess("hello"), ("", None, False))
        self.assertTrue(
            all(call.args[0].endswith("show") for call in self._post_json.call_args_list)
        )

    def test_unavailable(self):
        for info in (dict(system="Other"), dict(disk=0), dict(ram=0)):
            self.hardware.return_value = dict(self.info, **info)
            self.assertEqual(openjev.assess("x"), ("", None, False))
        self.hardware.return_value = dict(self.info, ram=0, gpus=[dict(free=8 * GIB)])
        self.assertEqual(openjev.openjev_status(), "available")
        self._install.assert_not_called()
        self._install.side_effect = OSError()
        self.assertEqual(openjev.openjev_status(install=True), "unavailable")
        self.assertEqual(openjev.assess("x", install=False), ("", None, False))
        self._install.assert_called_once()
        self._get_json.reset_mock()
        with patch.dict(os.environ, {"MYRMIA_OPENJEV": "off"}):
            self.assertEqual(openjev.openjev_choice("x", {"x": "a", "y": "b"}), ("", None))
        self._get_json.assert_not_called()

    def test_corrupt_download_never_uploaded(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.dict(os.environ, {"HOME": d}),
            patch.object(openjev, "SIZE", 3),
            patch("urllib.request.urlopen", return_value=io.BytesIO(b"bad")),
            patch("http.client.HTTPConnection") as conn,
        ):
            with self.assertRaisesRegex(ValueError, "verification"):
                openjev._blob()
            conn.assert_not_called()

    def test_scoring_and_no_unscored_guess(self):
        sample = dict(
            model=openjev.MODEL,
            done=True,
            prompt_eval_count=42,
            logprobs=[
                dict(top_logprobs=[dict(token="A", logprob=-0.01), dict(token="B", logprob=-4)])
            ],
        )
        with patch.object(openjev, "openjev_status", return_value="ready"):
            self._post_json.return_value = sample
            label, score, used = openjev.assess("Initials")
            self.assertTrue(used and openjev.direct(label, score))
            self._post_json.return_value = dict(sample, logprobs=[])
            self.assertEqual(openjev.assess("x"), ("", None, True))
            self.assertEqual(openjev.assess("x" * 5000), ("", None, False))
            self.assertFalse(openjev.direct("direct", 0.89))
            with self.assertRaises(ValueError):
                openjev.openjev_choice("test", {"x": "one"})

    def test_board_advice_preserves_job_fields(self):
        sample = dict(
            title="Example", check="One", instructions="Count", subtasks=[dict(goal="x", check="y")]
        )
        with (
            tempfile.TemporaryDirectory() as d,
            Client(d) as c,
            patch(
                "myrmia.planning.draft",
                autospec=True,
                side_effect=lambda *args, **kwargs: dict(sample),
            ),
            patch.object(openjev, "assess", return_value=("direct", 0.99, True)) as advice,
        ):
            worker = c.add_worker("test")
            draft = c._change("draft", worker=worker, goal="x", automatic=True)
            advice.assert_called_once_with("x", install=False)
            self.assertEqual(draft["openjev"], "One writer")
            self.assertEqual(Job("x", worker, **c.draft("x", worker)).subtasks, [])
            c._change("draft", worker=worker, goal="x", files=["data"])
            self.assertEqual(advice.call_count, 2)

    def test_one_writer_still_gets_review(self):
        with (
            tempfile.TemporaryDirectory() as d,
            Client(d) as c,
            patch(
                "myrmia.workers.openai_compat._post_json", side_effect=[reply("BA"), reply("PASS")]
            ) as post,
            patch.object(openjev, "assess", return_value=("direct", 0.96, True)) as advice,
        ):
            c.add_worker("local")
            self.assertEqual(c.ask("Return initials", max_calls=4), "BA")
            advice.assert_called_once()
            self.assertEqual(post.call_count, 2)
            self.assertEqual(c.runs()[0]["max_calls"], 3)
            self.assertIn("openjev", [e["type"] for e in c.run(c.runs()[0]["id"]).events()])
