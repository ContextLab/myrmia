"""Rehearse the single synthetic request with a simulated, fully observed worker."""

import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from benchmarks.long_papers import isolated_trial as smoke
from tests.test_models import reply
from tests.test_tree_planning import DRAFT

ENDPOINT = "http://127.0.0.1:21434/v1"
MODEL = smoke.trial.MODEL
PS = {"models": [dict(name=MODEL, digest=smoke.trial.DIGEST, context_length=262144)]}


def simulated(root):
    source = smoke.packet()
    server = SimpleNamespace(
        endpoint=ENDPOINT, folder=root, client_home=root / "home", owner=lambda: None
    )
    server.client_home.mkdir()

    def post(url, payload, **kwargs):
        prompt = payload["messages"][0]["content"]
        text = (
            DRAFT
            if "subtasks" in prompt
            else ('PASS "37" "R163"' if "ANSWER:" in prompt else "37 large-print books [R163].")
        )
        return dict(
            reply(text),
            model=MODEL,
            usage=dict(prompt_tokens=50, completion_tokens=10, total_tokens=60),
        )

    with (
        patch.object(smoke.documents, "_get_json", return_value=PS),
        patch.object(smoke.adapter, "_get_json", return_value=PS),
        patch.object(smoke.adapter, "_post_json", side_effect=post),
    ):
        data = smoke.collect(server, source)
    wire = json.loads((root / "wire.json").read_bytes())
    return data, wire


class Trial(TestCase):
    def test_attempt_refuses_reuse(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            attempt = root / "attempt"
            attempt.mkdir()
            with (
                patch.object(smoke, "ATTEMPT", attempt),
                patch.object(smoke, "ROOT", root),
                patch.object(smoke.trial, "command", return_value=""),
                patch.object(smoke, "execute") as start,
                self.assertRaisesRegex(ValueError, "already exists"),
            ):
                smoke.run()
            self.assertEqual(list(attempt.iterdir()), [])
            start.assert_not_called()

    def test_replay(self):
        with TemporaryDirectory() as folder:
            data, wire = simulated(Path(folder))
        source = smoke.packet()
        result = smoke.audit(data, wire, ENDPOINT, source)
        self.assertGreater(result["calls"], 5)
        self.assertEqual(result["remaining"] + result["calls"], 16)
        self.assertEqual(result["generated"], result["calls"] * 10)
        with self.assertRaises(ValueError):
            smoke.audit(dict(data, returned=None, error="PromptError"), wire, ENDPOINT, source)
        cancelled = deepcopy(data)
        cancelled["trace"]["events"].append(dict(kind="not_sent", data={"call": "extra"}))
        with self.assertRaisesRegex(ValueError, "Cancelled"):
            smoke.audit(cancelled, wire, ENDPOINT, source)
        fake = deepcopy(data)
        smoke.report.rows(fake["trace"]["events"], "send")[0]["paragraph_labels"] = dict(
            included=True, bytes=1, span=[0, 1]
        )
        with self.assertRaises(ValueError):
            smoke.audit(fake, wire, ENDPOINT, source)
        fake = deepcopy(data)
        changed = deepcopy(wire)
        smoke.report.rows(fake["trace"]["events"], "receive")[0]["usage"]["total_tokens"] = 1
        next(e for e in changed if e["kind"] == "chat")["usage"]["total_tokens"] = 1
        with self.assertRaises(ValueError):
            smoke.audit(fake, changed, ENDPOINT, source)
        for field in ("model", "content", "payload", "url", "tools"):
            changed = deepcopy(wire)
            chat = next(e for e in changed if e["kind"] == "chat")
            chat[field] = "different"
            with self.assertRaises(ValueError):
                smoke.audit(data, changed, ENDPOINT, source)
        with self.assertRaises(ValueError):
            smoke.audit(data, wire[:-1], ENDPOINT, source)
        modified = deepcopy(data)
        modified["trace"]["balance"]["held"] = 1
        with self.assertRaises(ValueError):
            smoke.audit(modified, wire, ENDPOINT, source)
        with self.assertRaises(ValueError):
            smoke.audit(data, wire, smoke.trial.ENDPOINT, source)
