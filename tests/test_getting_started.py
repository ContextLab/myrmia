"""Run the printed setup and first prompt for each supported chat destination."""

import io
import os
import re
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from myrmia import Client, LM_STUDIO, OLLAMA, cloud, servers, ssh
from myrmia.workers import openai_compat
from tests.test_models import reply

DOCS = Path(__file__).resolve().parents[1] / "docs"
DEPLOYMENT = "https://example.endpoints.huggingface.cloud"


def run_example(name, *answers, heading=None):
    path = DOCS / (name + ".md")
    heading = (
        heading
        or {"install": "Try the same check in Python", "workers": "Register from Python"}[name]
    )
    section = re.split(r"^#{2,3} " + re.escape(heading) + r"$", path.read_text(), flags=re.M)[1]
    section = re.split(r"^#{2,3} ", section, maxsplit=1, flags=re.M)[0]
    (source,) = re.findall(r"```python\n(.*?)```", section, re.S)
    with patch("builtins.input", side_effect=answers), redirect_stdout(io.StringIO()) as output:
        exec(compile(source, str(path), "exec"), {})
    return output.getvalue()


class GettingStarted(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        state = stack.enter_context(tempfile.TemporaryDirectory())
        env = {p.env: "test-credential" for p in cloud.PROVIDERS.values()}
        stack.enter_context(patch.dict(os.environ, MYRMIA_STATE=state, **env))
        stack.enter_context(patch.object(cloud, "MAC", False))
        # Keep provider-specific request building, authentication and parsing intact.
        for module in (openai_compat, cloud, servers):
            stack.enter_context(
                patch.object(module, "_get_json", return_value={"data": [{"id": "chat"}]})
            )
        self.post = stack.enter_context(patch.object(openai_compat, "_post_json"))
        self.tunnel = stack.enter_context(patch.object(servers, "ssh_json"))

    def verify_prompt(self, worker, remote):
        output = run_example("install", worker, "y" if remote else "")
        self.assertEqual(output, "BA\n")
        with Client() as client:
            latest = client.runs()[-1]
            self.assertEqual(latest["calls_made"], 2)
            self.assertEqual(latest["status"], "completed")
            self.assertEqual(latest["max_calls"], 2)
            self.assertEqual(client.run(latest["id"]).snapshot()["tasks"][0]["worker_id"], worker)

    def test_local_and_hosted_examples(self):
        routes = {"ollama": OLLAMA, "lmstudio": LM_STUDIO, "hf-endpoint": DEPLOYMENT + "/v1"}
        routes.update({key: p.endpoint for key, p in cloud.PROVIDERS.items()})
        for route, endpoint in routes.items():
            with self.subTest(route=route):
                remote = route not in ("lmstudio", "ollama")
                inputs = [route, "chat", "y"]
                if route == "hf-endpoint":
                    inputs.insert(1, DEPLOYMENT)
                outputs = ("OK", "BA", "PASS correct")
                if route == "anthropic":
                    self.post.side_effect = [
                        {"stop_reason": "end_turn", "content": [{"type": "text", "text": s}]}
                        for s in outputs
                    ]
                else:
                    self.post.side_effect = [reply(s) for s in outputs]
                output = run_example("workers", *inputs)
                self.assertIn("Passed", output)
                worker = output.split("Worker ID: ")[1].splitlines()[0]
                self.verify_prompt(worker, remote)
                suffix = "/messages" if route == "anthropic" else "/chat/completions"
                for call in self.post.call_args_list[-3:]:
                    self.assertEqual(call.args[0], endpoint + suffix)
                    self.assertEqual("test-credential" in str(call.kwargs), remote)
                self.assertNotIn("test-credential", output)

    def test_set_a_priority(self):
        with Client() as client:
            worker = client.add_worker("local", tier=3)
        output = run_example("workers", worker, heading="Set a priority")
        self.assertIn(worker, output)
        with Client() as client:
            self.assertEqual(client.workers()[0]["tier"], 1)

    def test_password_login_uses_served_model_port(self):
        # Connect reports a different port for setup than the existing model service.
        inventory = {"port": 21434, "services": {"1234": ["chat"]}}
        self.tunnel.side_effect = [reply("OK"), reply("BA"), reply("PASS correct")]
        with (
            patch.object(ssh, "matching_aliases", return_value=[]),
            patch.object(servers, "_remote", side_effect=[servers.LoginRequired(), inventory]),
            patch("getpass.getpass", return_value="fake-password"),
            patch.object(ssh, "password_login") as login,
            patch.object(ssh, "close_sessions") as disconnect,
        ):
            output = run_example("workers", "ssh", "user@host.example", "0", "y")
            login.assert_called_once_with("user@host.example", "fake-password")
            disconnect.assert_called_once()
        self.assertIn("Passed", output)
        self.assertNotIn("fake-password", output)
        self.assertEqual(self.tunnel.call_args.args[0], "ssh://user@host.example:1234/v1")

    def test_refusing_remote_prompts_makes_no_generation_calls(self):
        output = run_example("workers", "openai", "chat", "n")
        worker = output.split("Worker ID: ")[1].splitlines()[0]
        with self.assertRaisesRegex(SystemExit, "Cancelled"):
            run_example("install", worker, "n")
        self.post.assert_not_called()
        self.tunnel.assert_not_called()
        with Client() as client:
            self.assertEqual(client.runs(), [])
