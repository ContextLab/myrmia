"""Check that recording, playback and discussion stay separate."""

import io
import json
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from urllib.request import Request, urlopen

from examples.content.record import Recorder, add
from examples.content.serve import make_server, explain
from myrmia import ContentTree
from tests.test_content_reader import output


def example(folder):
    with redirect_stdout(io.StringIO()), ContentTree(folder / "conversation.db") as tree:
        record = Recorder(folder, "conversation")
        key = add(tree, record, "prompt", "Wednesday", "Which copy is newer?")
        record(dict(action="result", key=key, text="Example only"))
        return key


class PlaybackTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.root = example(self.path)
        self.calls = []

        def fake(prompt, limit, window):
            self.calls.append(prompt)
            return output("Read the original with ContentTree.read.")

        server = make_server(self.path, 0, model=fake)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"

    def fetch(self, url, data=None):
        req = Request(
            self.url + url,
            json.dumps(data).encode() if data else None,
            {"Origin": self.url, "Content-Type": "application/json"},
        )
        with urlopen(req, timeout=6) as stream:
            return json.load(stream)

    def test_tree_original_and_clickable_steps(self):
        self.assertEqual(self.fetch("/runs")[0]["count"], 3)
        events = self.fetch("/events?run=conversation")
        self.assertEqual(events[0]["key"], self.root)
        node = self.fetch("/node?run=conversation&key=" + self.root)
        self.assertEqual(node["children"][0]["text"], "Which copy is newer?")
        self.assertFalse(self.calls)

    def test_questions_and_notes_leave_traces_untouched(self):
        trace = self.path / "conversation.jsonl"
        before = trace.read_bytes()
        message = dict(run="conversation", step=1, location="tree/" + self.root, text="Why?")
        self.fetch("/feedback", dict(message, kind="note"))
        self.assertFalse(self.calls)
        response = self.fetch("/feedback", dict(message, kind="question"))
        self.assertIn("ContentTree.read", response["reply"])
        self.assertEqual(len(self.calls), 1)
        self.assertIn("class ContentTree", self.calls[0])
        self.assertIn("Which copy is newer?", self.calls[0])
        self.assertEqual(self.fetch("/feedback")[0]["location"], message["location"])
        self.assertEqual(trace.read_bytes(), before)

    def test_binary_append_never_decoded_or_shown_to_question_model(self):
        name = "relate-history"
        with redirect_stdout(io.StringIO()), ContentTree(self.path / (name + ".db")) as tree:
            rec = Recorder(self.path, name)
            for raw in (b"sample binary content", b"\xff\xfe"):
                add(tree, rec, "binary", "image", raw)
        for step in (0, 2):
            self.assertEqual(
                self.fetch(f"/original?run={name}&step={step}"), "(binary, contents unavailable)"
            )
            self.fetch(
                "/feedback", dict(run=name, step=step, kind="question", text="What happened?")
            )
            self.assertNotIn("sample binary content", self.calls[-1])
            self.assertIn("(binary, contents unavailable)", self.calls[-1])

    def test_open_across_pages_includes_text_in_separate_question(self):
        name = "relate-history"
        with (
            redirect_stdout(io.StringIO()),
            ContentTree(self.path / (name + ".db"), page_bytes=20) as tree,
        ):
            rec = Recorder(self.path, name)
            phrase = "Taylor moved the destination to the new workshop."
            text = "🌟" + phrase + " END"
            add(tree, rec, "prompt", "User", text)
            key = tree.source(tree.root, 0).key
            rec(dict(action="open", key=key, start=4, end=4 + len(phrase)))
        self.assertEqual(self.fetch("/original?run=" + name + "&step=2"), phrase)
        self.assertFalse(self.calls)
        self.fetch("/feedback", dict(run=name, step=2, kind="question", text="What is visible?"))
        self.assertIn(phrase, self.calls[0])
        self.assertNotIn(phrase + " END", self.calls[0])

    def test_question_about_default_tree_root(self):
        response = self.fetch(
            "/feedback",
            dict(
                run="conversation", step=1, location="tree", text="What can I see?", kind="question"
            ),
        )
        self.assertEqual(response["location"], "tree/" + self.root)
        self.assertIn("Which copy is newer?", self.calls[0])

    def test_question_preserves_all_turns_of_comparison(self):
        reports = Path(__file__).parents[1] / "examples/content"
        for report in ("conversation", "compact", "manual-review", "relationships", "checks"):
            data = json.loads((reports / (report + ".json")).read_text())

            def capture(prompt, limit, window):
                self.assertNotIn("[middle omitted]", prompt)
                self.assertIn(json.dumps(data, ensure_ascii=False), prompt)
                self.assertLessEqual(len(prompt.encode()) + limit, window)
                return output("done")

            explain(dict(questions=data, runs=[]), "What changed?", capture)
