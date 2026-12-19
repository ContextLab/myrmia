"""Provider and output checks without a real account, network or Keychain."""

import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from myrmia import cloud
from myrmia.board import add_downloads, change, submit
from myrmia.controller import Controller
from myrmia.store import Store
from myrmia.workers import worker_from_row


def reply(text="", finish="stop", tools=None):
    return {
        "choices": [{"message": {"content": text, "tool_calls": tools}, "finish_reason": finish}]
    }


class ModelActions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(tmp.name)
        self.addCleanup(self.store.close)
        self.controller = Controller(self.store)
        self.addCleanup(self.controller.close)
        self.secret = "dummy-private-key"
        for override in (
            patch.dict(os.environ, {"OPENAI_API_KEY": self.secret, "MYRMIA_OPENJEV": "off"}),
            patch.object(cloud, "MAC", False),
        ):
            override.start()
            self.addCleanup(override.stop)
        post = patch("myrmia.workers.openai_compat._post_json")
        self.post = post.start()
        self.addCleanup(post.stop)
        self.source = {"provider": "openai", "source": "env"}

    def remote(self):
        return change(
            self.controller, "/api/workers", dict(self.source, model="mock-chat", tier=3)
        )["id"]

    def local(self):
        return change(
            self.controller,
            "/api/workers",
            dict(model="qwen/qwen4-35b-a3b", endpoint="http://127.0.0.1:1234/v1", tier=1),
        )["id"]

    def drive(self, rid):
        return self.controller.run_until_complete(rid, poll_interval=0.005, timeout=4)

    def test_discovery_and_registration_keep_secrets_out_of_state(self):
        catalog = change(self.controller, "/api/providers", {})
        self.assertNotIn(self.secret, json.dumps(catalog))
        with patch.object(
            cloud, "_get_json", return_value={"data": [{"id": "example"}]}
        ) as request:
            self.assertEqual(
                change(
                    self.controller, "/api/discover", dict(self.source, endpoint="http://invalid")
                )["models"],
                ["example"],
            )
            request.assert_called_once_with(
                "https://api.openai.com/v1/models",
                headers={"Authorization": "Bearer " + self.secret},
                timeout=15,
            )
        row = self.store.get_worker(self.remote())
        with self.assertRaisesRegex(ValueError, "do not match"):
            worker_from_row(dict(row, endpoint="https://example.org"))
        with self.assertRaises(ValueError):
            cloud.credential("openai", "arbitrary-service")
        with self.assertRaisesRegex(ValueError, "already registered"):
            self.remote()
        self.assertNotIn(self.secret, json.dumps(self.store.snapshot()))

    def test_cloud_requires_explicit_consent_and_pin(self):
        wid = self.remote()
        for body, path in (
            (dict(worker=wid, goal="job", check="good"), "/api/submit"),
            ({"id": wid}, "/api/test"),
        ):
            with self.assertRaisesRegex(ValueError, "Confirm"):
                change(self.controller, path, dict(body, allow_cloud="false"))
        for worker, cap in ((wid, 0), (wid, 2), (None, None)):
            run = self.drive(self.controller.submit("job", worker_id=worker, cloud_budget=cap))
            self.assertEqual(run["status"], "failed")
        self.post.assert_not_called()

    def test_page_planning_preserves_authorization_and_limits(self):
        body = dict(
            mode="page", goal="Convert km", check="Click Go", max_calls=12, worker=self.local()
        )
        for changes in (
            dict(max_calls=11),
            dict(files=[dict(name="a", content="x")]),
            dict(subtasks=[dict(goal="X", check="X")]),
            dict(worker=self.remote()),
        ):
            with self.assertRaises(ValueError):
                submit(self.controller, dict(body, **changes))
        rid = submit(self.controller, body)["run_id"]
        root = self.store.get_task(self.store.get_run(rid)["root_task_id"])
        self.assertEqual(json.loads(root["page_plan"]), {"pending": True})
        self.assertEqual(root["reply_name"], "index.html")
        self.assertEqual(root["worker_id"], body["worker"])
        self.post.assert_not_called()

    def test_board_subtasks_have_separate_checks_and_feed_owner(self):
        def answer(url, payload, **kwargs):
            prompt = payload["messages"][0]["content"]
            if prompt.startswith("You are"):
                return reply(
                    'PASS "result"'
                    if "combined" not in prompt.split("OUTPUT:")[-1]
                    else 'PASS "combined"'
                )
            if "Combine results" in prompt:
                self.assertIn("alpha-result", prompt)
                self.assertIn("beta-result", prompt)
                return reply("combined")
            return reply("alpha-result" if "Alpha" in prompt else "beta-result")

        self.post.side_effect = answer
        parts = [dict(goal=name, check="Contains a result") for name in ("Alpha", "Beta")]
        body = dict(
            goal="Combine results",
            worker=self.local(),
            check="combined",
            filename="answer.txt",
            mode="exact",
            subtasks=parts,
            max_calls=5,
        )
        with self.assertRaises(ValueError):
            submit(self.controller, dict(body, max_calls=4))
        with self.assertRaises(ValueError):
            submit(
                self.controller,
                dict(body, subtasks=[dict(parts[0], worker="other", check_cmd="unsafe")]),
            )
        rid = submit(self.controller, body)["run_id"]
        run = self.drive(rid)
        self.assertEqual((run["status"], run["calls_made"]), ("completed", 5))
        tasks = self.store.project_snapshot()["tasks"]
        self.assertEqual(len(tasks), 3)
        for t in tasks:
            self.assertEqual(t["worker_id"], body["worker"])
            self.assertEqual(t["status"], "done")
            self.assertTrue(t["files"][0].startswith("artifacts/"))
            self.assertNotIn("workspace", t)

    def test_no_empty_missing_or_external_downloads(self):
        folder = Path(self.store.state_dir, "runs", "example", "versions")
        folder.mkdir(parents=True)
        (folder / "empty.txt").touch()
        (folder / "demo.html").write_text("<html></html>")
        state = {
            "tasks": [
                {
                    "run_id": "example",
                    "id": "root",
                    "files": [
                        "versions/empty.txt",
                        "versions/missing.txt",
                        "../../myrmia.db",
                        "versions/demo.html",
                    ],
                }
            ]
        }
        add_downloads(self.store.state_dir, state)
        self.assertEqual(state["tasks"][0]["files"], ["versions/demo.html"])

    def test_cloud_test_and_run(self):
        wid = self.remote()
        self.post.side_effect = [reply("OK"), reply("Example"), reply('PASS "Example"')]
        test = change(self.controller, "/api/test", dict(id=wid, allow_cloud=True))
        self.assertTrue(test["ok"])
        self.assertIsNone(test["cost_usd"])
        rid = submit(
            self.controller,
            dict(worker=wid, goal="job", check="good", allow_cloud=True, max_calls=2),
        )["run_id"]
        run = self.drive(rid)
        self.assertEqual(
            (run["status"], run["calls_made"], run["cloud_budget"]), ("completed", 2, None)
        )
        for call in self.post.call_args_list:
            self.assertEqual(call.args[0], "https://api.openai.com/v1/chat/completions")
            self.assertEqual(call.kwargs["headers"]["Authorization"], "Bearer " + self.secret)
            self.assertIn("max_completion_tokens", call.args[1])
        self.assertNotIn(self.secret, json.dumps(self.store.snapshot(rid)))

    def test_no_provider_body_or_key_leak_on_http_failure(self):
        wid = self.remote()
        self.post.side_effect = HTTPError(
            "https://example.org", 401, self.secret, {}, io.BytesIO(self.secret.encode())
        )
        run = self.drive(self.controller.submit("job", worker_id=wid, cloud_budget=None))
        self.assertIn("401", run["error"])
        self.assertEqual(self.post.call_count, 1)
        self.assertNotIn(self.secret, json.dumps(self.store.snapshot(run["id"])))

    def test_empty_and_truncated_generations_do_not_consume_reviews(self):
        wid = self.local()
        for response, why in (
            (reply(" "), "no text"),
            (reply("partial", "length"), "token limit"),
            (reply(None, "length"), "token limit"),
        ):
            self.post.return_value = response
            run = self.drive(self.controller.submit("job", check_spec="quality", worker_id=wid))
            self.assertIn(why, run["error"])
            self.assertEqual((run["calls_made"], run["calls_reserved"]), (1, 1))
            self.assertEqual(self.post.call_args.args[1]["reasoning_effort"], "none")
            self.assertFalse(any(e["type"] == "check" for e in self.store.list_events(run["id"])))
        self.assertEqual(self.post.call_count, 3)

    def test_review_tool_files_even_without_assistant_text(self):
        wid = self.local()
        for text in ("", "working"):
            tool = {
                "id": "write",
                "type": "function",
                "function": {
                    "name": "write_file",
                    "arguments": json.dumps({"path": "file.txt", "content": text}),
                },
            }
            self.post.side_effect = [reply(None, "tool_calls", [tool]), reply(None), reply("PASS")]
            run = self.drive(self.controller.submit("job", check_spec="quality", worker_id=wid))
            if text:
                self.assertEqual(run["status"], "completed")
                self.assertIn(
                    "## file.txt\nworking", self.post.call_args.args[1]["messages"][-1]["content"]
                )
            else:
                self.assertIn("empty files", run["error"])
                self.assertEqual(run["calls_made"], 2)

    @patch("myrmia.browser.check", return_value=(None, "Browser unavailable"))
    def test_interaction_requires_evidence_for_the_saved_version(self, review):
        wid = self.local()
        page = "<html><button>Try</button></html>"
        for passed in (False, True):
            self.post.return_value = reply("```html\n" + page + "\n```")
            rid = self.controller.submit(
                "A single html page", check_spec="Interact with the demo", worker_id=wid
            )
            run = self.drive(rid)
            self.assertEqual((run["status"], run["calls_made"]), ("needs_test", 1))
            self.assertNotIn("tools", self.post.call_args.args[1])
            root = Path(self.store.state_dir, "runs", rid)
            file = next(root.glob("versions/*/index.html"))
            self.assertEqual(file.read_text(), page)
            result = dict(run_id=rid, attempt=file.parent.name, note="Clicked Try", passed=passed)
            with self.assertRaises(ValueError):
                change(self.controller, "/api/result", dict(result, attempt="old"))
            change(self.controller, "/api/result", dict(result, passed=None))
            self.assertEqual(self.store.get_run(rid)["status"], "needs_test")
            self.assertEqual(self.store.list_events(rid)[-1]["type"], "test_observation")
            file.write_text("modified")
            with self.assertRaises(ValueError):
                change(self.controller, "/api/result", result)
            file.write_text(page)
            change(self.controller, "/api/result", result)
            self.assertEqual(self.store.get_run(rid)["status"], "completed" if passed else "failed")
            self.assertEqual(
                self.store.get_task(run["root_task_id"])["status"], "done" if passed else "blocked"
            )
            self.assertEqual(bool(list(root.glob("artifacts/*/index.html"))), passed)
            with self.assertRaises(ValueError):
                change(self.controller, "/api/result", result)

    def test_planning_is_one_goal_only_call_and_never_submits(self):
        wid = self.remote()
        args = dict(worker=wid, goal="Summarize these notes", files=[{"content": "PRIVATE"}])
        with self.assertRaisesRegex(ValueError, "Confirm"):
            change(self.controller, "/api/draft", args)
        plan = dict(
            title="Notes",
            instructions="Produce a summary",
            check="Names both sources",
            minutes=1200,
            max_calls=1,
            worker="other",
            allow_cloud=True,
            mode="exact",
            check_cmd="unsafe",
            subtasks=[dict(goal="Digest", check="Facts", worker="other")],
        )
        self.post.return_value = reply("```json\n" + json.dumps(plan) + "\n```")
        fields = change(self.controller, "/api/draft", dict(args, allow_cloud=True))
        self.post.assert_called_once()
        payload = self.post.call_args.args[1]
        self.assertNotIn("tools", payload)
        self.assertNotIn("PRIVATE", json.dumps(payload))
        self.assertEqual(payload["messages"][-1]["content"], args["goal"])
        self.assertEqual(
            fields,
            dict(
                title="Notes",
                instructions="Produce a summary",
                check="Names both sources",
                subtasks=[dict(goal="Digest", check="Facts")],
                deadline="60m",
                max_calls=4,
            ),
        )
        self.assertEqual(self.store.snapshot()["runs"], [])

    def test_bad_plan_is_recoverable_without_retry(self):
        wid = self.local()
        args = dict(worker=wid, goal="A report")
        for bad in ("not json", "{}", '{"title":"Job","subtasks":[{}]}'):
            self.post.return_value = reply(bad)
            with self.assertRaises(ValueError):
                change(self.controller, "/api/draft", args)
        self.store.set_worker_enabled(wid, False)
        with self.assertRaises(ValueError):
            change(self.controller, "/api/draft", args)
        self.assertEqual(self.post.call_count, 3)
        self.assertEqual(self.store.snapshot()["runs"], [])

    @patch("myrmia.browser.check", return_value=(None, "Browser unavailable"))
    def test_downloads_require_disk_evidence_before_publishing(self, review):
        self.post.return_value = reply("""<html><a download="example.csv">Save</a>
        <script>link.download='example.csv';a.setAttribute("download","preview.png")</script></html>""")
        rid = submit(
            self.controller,
            dict(
                goal="Create an export demo",
                worker=self.local(),
                instructions="Write a single self-contained HTML file",
                check="Looks good",
            ),
        )["run_id"]
        run = self.drive(rid)
        self.assertEqual((run["status"], run["calls_made"]), ("needs_test", 1))
        snapshot = self.store.snapshot(rid)
        add_downloads(self.store.state_dir, snapshot)
        self.assertEqual(snapshot["tasks"][0]["exports"], ["example.csv", "preview.png"])
        attempt = json.loads(
            next(e["detail"] for e in snapshot["events"] if e["type"] == "test_requested")
        )["attempt"]
        body = dict(run_id=rid, attempt=attempt, note="Tried Save", passed=True)
        good = dict(expected="example.csv", name="example.csv", size=40, reopened=True)
        bad = dict(good, name="3832121e-898c-46f2-b518-f09efe7938ca")
        hidden = dict(expected="preview.png", unavailable="Unused helper, no control in this build")
        for exports in (
            [],
            [good],
            [bad, hidden],
            [dict(good, size=0), hidden],
            [dict(good, reopened=False), hidden],
            [good, good],
        ):
            with self.assertRaises(ValueError):
                change(self.controller, "/api/result", dict(body, exports=exports))
        change(self.controller, "/api/result", dict(body, passed=None, exports=[bad]))
        self.assertIn(bad["name"], self.store.list_events(rid)[-1]["detail"])
        self.assertEqual(self.store.get_run(rid)["status"], "needs_test")
        change(self.controller, "/api/result", dict(body, exports=[good, hidden]))
        self.assertEqual(self.store.get_run(rid)["status"], "completed")
        check = Path(self.store.state_dir, "runs", rid, "checks", attempt + ".txt").read_text()
        self.assertIn("saved example.csv", check)
        self.assertIn(hidden["unavailable"], check)
        self.post.assert_called_once()

    def test_native_anthropic_messages_and_tools(self):
        with patch.dict(os.environ, ANTHROPIC_API_KEY=self.secret):
            wid = change(
                self.controller,
                "/api/workers",
                dict(provider="anthropic", source="env", model="test-model", tier=2),
            )["id"]
            self.post.side_effect = [
                dict(
                    content=[
                        dict(
                            type="tool_use",
                            name="write_file",
                            id="write",
                            input=dict(path="done.txt", content="Result"),
                        )
                    ],
                    stop_reason="tool_use",
                ),
                dict(content=[dict(type="text", text="Saved")], stop_reason="end_turn"),
                dict(content=[dict(type="text", text='PASS "Result"')], stop_reason="end_turn"),
            ]
            rid = submit(
                self.controller,
                dict(worker=wid, goal="Save a file", check="Result", allow_cloud=True),
            )["run_id"]
            self.assertEqual(self.drive(rid)["status"], "completed")
            first, second, last = self.post.call_args_list
            self.assertEqual(first.args[0], "https://api.anthropic.com/v1/messages")
            self.assertEqual(first.kwargs["headers"]["x-api-key"], self.secret)
            self.assertIn("input_schema", first.args[1]["tools"][0])
            self.assertEqual(second.args[1]["messages"][-1]["content"][0]["tool_use_id"], "write")
            self.assertIn("Result", last.args[1]["messages"][-1]["content"])
            self.assertNotIn(self.secret, json.dumps(self.store.snapshot(rid)))

    def test_hosted_and_dedicated_huggingface(self):
        with patch.dict(os.environ, HF_TOKEN=self.secret):
            for provider, dest in (
                ("huggingface", "https://router.huggingface.co/v1"),
                ("hf-endpoint", "https://abc.us-east-1.aws.endpoints.huggingface.cloud/v1"),
            ):
                args = dict(
                    provider=provider, source="env", model="text-model", tier=2, endpoint=dest
                )
                wid = change(self.controller, "/api/workers", args)["id"]
                self.post.return_value = reply("OK")
                self.assertTrue(
                    change(self.controller, "/api/test", dict(id=wid, allow_cloud=True))["ok"]
                )
                self.assertEqual(self.post.call_args.args[0], dest + "/chat/completions")
                self.assertEqual(
                    self.post.call_args.kwargs["headers"]["Authorization"], "Bearer " + self.secret
                )
            for bad in (
                "http://a.endpoints.huggingface.cloud",
                "https://a.endpoints.huggingface.cloud.example.org",
                "https://x@a.endpoints.huggingface.cloud",
            ):
                with self.assertRaises(ValueError):
                    change(self.controller, "/api/workers", dict(args, endpoint=bad))

    def test_ssh_requires_consent_and_uses_tunnel(self):
        args = dict(provider="ssh", endpoint="user@compute:11434", tier=2, model="example")
        for bad in ("-oProxyCommand=oops:234", "host:0", "host:200000", "user@host:1234?query"):
            with self.assertRaises(ValueError):
                change(self.controller, "/api/workers", dict(args, endpoint=bad))
        wid = change(self.controller, "/api/workers", args)["id"]
        with patch(
            "myrmia.servers.ssh_json", side_effect=[dict(data=[dict(id="example")]), reply("OK")]
        ) as call:
            with self.assertRaises(ValueError):
                change(self.controller, "/api/test", dict(id=wid))
            self.assertEqual(change(self.controller, "/api/discover", args)["models"], ["example"])
            self.assertTrue(
                change(self.controller, "/api/test", dict(id=wid, allow_cloud=True))["ok"]
            )
            self.assertEqual(
                call.call_args.args[:2], ("ssh://user@compute:11434/v1", "chat/completions")
            )
            self.post.assert_not_called()

    def test_qwen_ollama_test_disables_thinking(self):
        args = dict(provider="ssh", endpoint="gpu:21434", tier=3, model="qwen3:8b")
        wid = change(self.controller, "/api/workers", args)["id"]
        with patch("myrmia.servers.ssh_json", return_value=reply("OK")) as chat:
            self.assertTrue(
                change(self.controller, "/api/test", dict(id=wid, allow_cloud=True))["ok"]
            )
            payload = chat.call_args.args[2]
            self.assertEqual((payload["temperature"], payload["reasoning_effort"]), (0, "none"))

    def test_live_catalog_and_install_recheck(self):
        args = dict(endpoint="http://127.0.0.1:11434/v1", service="11434", query="example")
        machine = dict(system="Linux", arch="x86_64", ram=10**10, disk=10**11, gpus=[])
        with (
            patch("myrmia.catalog.hardware", return_value=machine),
            patch("myrmia.board.discover_models", return_value=["example:4b", "remote:cloud"]),
            patch("myrmia.catalog._get_json", return_value={"data": [{"id": "example:4b"}]}),
            patch(
                "myrmia.registry.search",
                return_value=(
                    [("example:2b", 10**9), ("example:4b", 3 * 10**9), ("example:32b", 20 * 10**9)],
                    0,
                ),
            ) as search,
            patch("myrmia.registry.verify", side_effect=[20 * 10**9, 10**9, 10**9]),
            patch("myrmia.catalog._post_json", return_value={"status": "success"}) as pull,
        ):
            self.assertEqual(
                change(self.controller, "/api/discover", args), {"models": ["example:4b"]}
            )
            search.assert_not_called()
            listing = change(self.controller, "/api/model-search", args)
            search.assert_called_once_with(False, "example")
            self.assertEqual([m["name"] for m in listing["available"]], ["example:2b"])
            for bad in (dict(model="example:2b"), dict(model="example:32b", confirm=True, size=1)):
                with self.assertRaises(ValueError):
                    change(self.controller, "/api/install", dict(args, **bad))
            pull.assert_not_called()
            change(self.controller, "/api/install", dict(args, model="example:2b", confirm=True))
            self.assertEqual(pull.call_args.args[0], "http://127.0.0.1:11434/api/pull")
            change(
                self.controller,
                "/api/install",
                dict(
                    service="1234",
                    endpoint="http://localhost:1234/v1",
                    model="owner/chat-GGUF:Q5_K_M",
                    confirm=True,
                ),
            )
            self.assertEqual(
                pull.call_args.args[1],
                dict(model="https://huggingface.co/owner/chat-GGUF", quantization="Q5_K_M"),
            )

    def test_ssh_uses_remote_capacity_and_rechecks_before_setup(self):
        args = dict(endpoint="lab_gpu:21434", service="ssh", query="example")
        machine = dict(
            system="Linux",
            arch="x86_64",
            runtime="absent",
            ram=16 * 1024**3,
            disk=500 * 1024**3,
            gpus=[dict(free=47 * 1024**3)] * 8,
            installed=[],
            reused=True,
        )
        with (
            patch("myrmia.servers.ssh_json", side_effect=[reply("OK /think"), reply("OK")]) as chat,
            patch("myrmia.servers.host_info", return_value=machine) as probe,
            patch("myrmia.catalog.hardware") as local,
            patch("myrmia.registry.search", return_value=([("example:405b", 243 * 10**9)], 0)),
            patch("myrmia.registry.verify", return_value=243 * 10**9),
        ):
            listing = change(self.controller, "/api/model-search", args)
            self.assertEqual(listing["available"][0]["fit"], "6 GPUs")
            probe.assert_called_once_with("ssh://lab_gpu:21434/v1")
            args.update(model="example:405b")
            with self.assertRaisesRegex(ValueError, "Confirm"):
                change(self.controller, "/api/install", args)
            args["confirm"] = True
            machine["disk"] = 100 * 1024**3
            with self.assertRaisesRegex(ValueError, "disk"):
                change(self.controller, "/api/install", args)
            self.assertEqual(probe.call_count, 2)
            machine["disk"] = 500 * 1024**3
            with self.assertRaisesRegex(ValueError, "Expected OK"):
                change(self.controller, "/api/install", args)
            result = change(self.controller, "/api/install", args)
            self.assertTrue(result["tested"])
            self.assertEqual(chat.call_args.args[1], "chat/completions")
            probe.assert_called_with("ssh://lab_gpu:21434/v1", "example:405b")
            local.assert_not_called()

    def test_agent_recheck_accounts_without_regenerating(self):
        self.post.return_value = reply("<html><button>Save</button></html>")
        with patch("myrmia.browser.check", return_value=(None, "Missing evidence")):
            run = self.drive(
                self.controller.submit(
                    "Single HTML page", worker_id=self.local(), check_spec="Save", max_calls=3
                )
            )
        rid = run["id"]
        self.assertEqual(run["calls_reserved"], run["calls_made"])
        attempt = self.store.list_attempts(run_id=rid)[0]["id"]

        def check(source, rubric, ask, report, stopped):
            ask("Reviewer", "Plan")
            report("Click", "Saved")
            ask("Reviewer", "Evaluate")
            return True, "Observed Save"

        with patch("myrmia.browser.check", side_effect=check):
            self.controller.test_candidate(rid, attempt)
            with self.assertRaises(ValueError):
                self.controller.test_candidate(rid, attempt)
            final = self.drive(rid)
        self.assertEqual((final["status"], final["calls_made"]), ("completed", 3))
        self.assertEqual(self.post.call_count, 3)
        self.assertEqual(
            len(list(Path(self.store.state_dir, "runs", rid, "versions").iterdir())), 1
        )
