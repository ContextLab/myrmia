"""Run the public prompt surfaces and checks without contacting a provider."""

import json
import tempfile
import unittest
from threading import Thread
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from myrmia import Client, Job, PromptError, ask
from myrmia.chat import server
from tests.test_models import reply

PLAN = dict(
    title="Answer", instructions="Create an irrelevant web page", check="Display HTML", subtasks=[]
)


class PromptTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        with Client(self.folder) as client:
            self.local = client.add_worker("local")
        post = patch("myrmia.workers.openai_compat._post_json")
        self.post = post.start()
        self.addCleanup(post.stop)

    def test_default_and_first_run(self):
        self.post.side_effect = [reply(json.dumps(PLAN)), reply("BA"), reply("PASS correct")]
        with (
            tempfile.TemporaryDirectory() as state,
            patch(
                "myrmia.board.discover_models", return_value=["text-embed", "hosted:cloud", "chat"]
            ),
        ):
            self.assertEqual(ask("Return only initials", state_dir=state, max_calls=3), "BA")
            with Client(state) as c:
                self.assertEqual([w["model"] for w in c.workers()], ["chat"])
                self.assertEqual(c.runs()[0]["max_calls"], 2)
        for call in self.post.call_args_list:
            payload = call.args[1]
            self.assertNotIn("tools", payload)
            self.assertNotIn("irrelevant web page", str(payload))

    def test_invalid_optional_split_still_requires_review(self):
        self.post.side_effect = [reply("not JSON"), reply("BA"), reply("PASS")]
        with Client(self.folder) as client:
            self.assertEqual(client.ask("Return initials", max_calls=3), "BA")
            self.assertEqual(self.post.call_count, 3)
            self.assertEqual(client.runs()[0]["max_calls"], 2)

    def test_files_and_delegation(self):
        def respond(url, payload, **kwargs):
            message = payload["messages"][-1]["content"]
            if len(payload["messages"]) == 2:
                return reply(json.dumps(dict(PLAN, subtasks=[dict(goal="Get name", check="Name")])))
            if "acceptance checker" in message:
                self.assertIn("## bird.txt\nGentoo", message)
                return reply("PASS")
            if "Get name" in message:
                self.assertIn("Gentoo", message)
                return reply("Selected Gentoo")
            self.assertIn("Selected Gentoo", message)
            return reply("Gentoo")

        self.post.side_effect = respond
        with Client(self.folder) as c:
            self.assertEqual(c.ask("Who?", files={"bird.txt": "Gentoo"}), "Gentoo")
            self.assertEqual(self.post.call_count, 5)
            self.assertEqual(len(c.run(c.runs()[0]["id"]).snapshot()["tasks"]), 2)

    def test_no_silent_remote_or_unreviewed_answers(self):
        with Client(self.folder, repair_limit=0) as client:
            client.configure_worker(self.local, enabled=False)
            with patch("myrmia.board.discover_models", return_value=["local"]):
                with self.assertRaises(ValueError):
                    client.ask("x")
            with self.assertRaises(ValueError):
                client.ask("x", worker=self.local)
            client.configure_worker(self.local, enabled=True)
            with self.assertRaises(ValueError):
                client.ask("x", files={"response.txt": "secret"})
            with self.assertRaises(ValueError):
                client.ask("x", max_calls=1)
            self.post.assert_not_called()
            self.post.side_effect = [reply("wrong"), reply("FAIL incorrect")]
            with self.assertRaises(PromptError) as err:
                client.ask("x", plan=False)
            self.assertEqual(client.run(err.exception.run_id).artifacts(), [])

    def test_page_must_pass_browser(self):
        self.post.return_value = reply("<html>hi</html>")
        with (
            Client(self.folder) as c,
            patch("myrmia.browser.check", return_value=(None, "missing")),
        ):
            with self.assertRaisesRegex(PromptError, "missing"):
                c.ask("Create a single HTML page", plan=False)
        with Client(self.folder) as c, patch("myrmia.browser.check", return_value=(True, "done")):
            self.assertEqual(c.ask("Create a page", format="html", plan=False), "<html>hi</html>")

    def test_page_integrates_two_checked_handoffs_within_seven_calls(self):
        brief = "Create a single HTML page for tracking the tides."
        page = "<html><h1>Tides</h1><button>High</button></html>"
        behaviors = "rise(t) updates height. At noon show high tide."
        design = "Use .tide {color: #04a} on white with a narrow gauge."
        prompts = []

        def generate(url, payload, **kwargs):
            text = payload["messages"][-1]["content"]
            prompts.append(text)
            if "acceptance checker" in text:
                return reply("PASS")
            if "Specify the behavior" in text:
                return reply(behaviors)
            if "Design the interface" in text:
                return reply(design)
            if "Previous" in text:
                self.fail("Unexpected repair")
            return reply("My suggestion:\n```html\n" + page + "\n```\nMore details here.")

        def check(source, rubric, ask, report, stopped):
            self.assertEqual(source, page.encode())
            self.assertEqual(rubric, brief)
            ask("QA", "Plan")
            ask("QA", "Judge")
            return True, "Observed change"

        self.post.side_effect = generate
        with Client(self.folder) as client, patch("myrmia.browser.check", side_effect=check):
            self.assertEqual(client.ask(brief, max_calls=7), page)
            self.assertEqual(client.runs()[0]["calls_made"], 7)
        self.assertEqual(len(prompts), 7)
        for text in prompts[:5]:
            self.assertIn(brief, text)
        self.assertIn(behaviors, prompts[4])
        self.assertIn(design, prompts[4])

    @patch("myrmia.documents.context", new=lambda worker: 32768)
    def test_html_repair_keeps_large_source_and_preserves_intact_version(self):
        original = (
            "<html><style>body{color:navy}</style><h1>Tides</h1>"
            + "<!--"
            + "x" * 9000
            + "-->"
            + "<button>High</button><script>showTide()</script></html>"
        )
        broken = "<html><button>High</button></html>"
        fixed = original.replace("showTide()", "showTide(12)")
        self.post.side_effect = [reply(original), reply(broken), reply(fixed)]
        with (
            Client(self.folder) as client,
            patch(
                "myrmia.browser.check", side_effect=[(False, "Wrong hour"), (True, "OK")]
            ) as check,
        ):
            with self.assertRaisesRegex(PromptError, "removed") as error:
                client.ask("Create a single HTML page", plan=False)
            run = client.run(error.exception.run_id)
            self.assertEqual(check.call_count, 1)
            self.assertEqual(run.artifacts(), [])
            repair_prompt = self.post.call_args.args[1]["messages"][0]["content"]
            self.assertIn(original, repair_prompt)
            self.assertIn("Wrong hour", repair_prompt)
            run.resume("Use noon").wait(5)
            self.assertEqual(run.status, "completed")
            self.assertEqual(run.artifacts()[0].read_text(), fixed)
            continued = self.post.call_args.args[1]["messages"][0]["content"]
            self.assertIn(original, continued)
            self.assertNotIn(broken, continued)
            checks = [e["detail"] for e in run.events() if e["type"] == "check"]
            self.assertEqual(
                [run.file(event["files"][0]).read_text() for event in checks],
                [original, broken, fixed],
            )

    def test_html_agent_can_patch_one_value_without_regenerating_a_page(self):
        page = "<html><h1>Water</h1><script>const level=123;</script></html>"
        edits = json.dumps([dict(before="level=123", after="level=42")])
        self.post.side_effect = [reply(page), reply(edits)]
        with (
            Client(self.folder) as client,
            patch("myrmia.browser.check", side_effect=[(False, "Wrong level"), (True, "OK")]),
        ):
            result = client.ask("Create a single HTML page", plan=False)
            self.assertEqual(result, page.replace("123", "42"))

    def test_html_repair_stops_before_a_blind_rewrite(self):
        self.post.return_value = reply("<html>" + "x" * 100_000 + "</html>")
        with (
            Client(self.folder) as client,
            patch("myrmia.browser.check", return_value=(False, "Fix")),
        ):
            with self.assertRaisesRegex(PromptError, "repair limit"):
                client.ask("Create a single HTML page", plan=False)
            self.assertEqual(self.post.call_count, 1)

    @patch("myrmia.documents.context", new=lambda worker: 32768)
    def test_stopped_browser_keeps_the_page_for_a_deliberate_redesign(self):
        original = "<html><style>h1{color:navy}</style><h1>Tides</h1>" + "A" * 9000 + "</html>"
        redesigned = "<html><button>Show chart</button></html>"
        self.post.side_effect = [reply(original), reply(redesigned)]
        with (
            Client(self.folder) as client,
            patch("myrmia.browser.check", side_effect=[TimeoutError("time"), (True, "OK")]),
        ):
            with self.assertRaisesRegex(PromptError, "time") as error:
                client.ask("Create a single HTML page", plan=False)
            run = client.run(error.exception.run_id)
            run.resume("Remove branding and use native browser styling").wait(5)
            self.assertEqual(run.status, "completed")
            self.assertEqual(run.artifacts()[0].read_text(), redesigned)
            self.assertIn(original, self.post.call_args.args[1]["messages"][0]["content"])

    def test_prompt_does_not_advance_other_runs(self):
        self.post.side_effect = [reply("sky"), reply("PASS")]
        with Client(self.folder) as client:
            # A timed predecessor is protected separately in test_cold_queue.
            queued = client.submit(Job("other", self.local, "ok", deadline=None))
            self.assertEqual(client.ask("color", max_calls=2), "sky")
            self.assertEqual(queued.snapshot()["run"]["calls_made"], 0)
            queued.halt()

    def test_budget_and_files_before_inference(self):
        with Client(self.folder) as client:
            for kw in [
                dict(files={"bad": "%PDF-"}),
                dict(files={"../out": "x"}),
                dict(format="html", max_calls=2),
            ]:
                with self.assertRaises(ValueError):
                    client.ask("x", **kw)
            with self.assertRaises(ValueError):
                server(client, port=11434)
            self.post.assert_not_called()
            parts = [dict(goal="x", check="y")] * 2
            self.post.side_effect = [
                reply(json.dumps(dict(PLAN, subtasks=parts))),
                reply("ok"),
                reply("PASS"),
            ]
            self.assertEqual(client.ask("Say ok", max_calls=3), "ok")

    def test_chat_contract(self):
        self.post.side_effect = [reply("sky"), reply("PASS")]
        with Client(self.folder) as client, server(client, port=0, plan=False) as http:
            t = Thread(target=http.serve_forever)
            t.start()
            try:
                url = f"http://127.0.0.1:{http.server_port}/v1/"
                with urlopen(url + "models") as resp:
                    self.assertEqual(json.load(resp)["data"][0]["id"], "myrmia")

                def send(headers=None, **extra):
                    body = dict(model="myrmia", messages=[dict(role="user", content="sky")])
                    body.update(extra)
                    request = Request(
                        url + "chat/completions",
                        data=json.dumps(body).encode(),
                        headers={"Content-Type": "application/json", **(headers or {})},
                    )
                    with urlopen(request, timeout=5) as resp:
                        return json.load(resp)

                for invalid in [
                    dict(stream=True),
                    dict(allow_cloud=True),
                    dict(messages=[]),
                    dict(headers={"Origin": "https://other.invalid"}),
                ]:
                    with self.assertRaises(HTTPError) as caught:
                        send(**invalid)
                    caught.exception.close()
                self.post.assert_not_called()
                self.assertEqual(send()["choices"][0]["message"]["content"], "sky")
            finally:
                http.shutdown()
                t.join()
