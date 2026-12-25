import unittest
from myrmia import ContentTree, ContentReader
from myrmia.content_window import ContentWindow
from myrmia.content_work import ContentWorker
from tests.test_content_reader import output


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.tree = ContentTree(":memory:", page_bytes=80)
        self.addCleanup(self.tree.close)
        self.reader = ContentReader(
            self.tree,
            lambda *_: output("done"),
            profile="local",
            window=5000,
            record=self.events.append,
        )

    def test_compact_request_same_exact_prompt(self):
        other = ContentTree(":memory:")
        self.addCleanup(other.close)
        for t in (self.tree, other):
            t.append("file", "note", "a short message")
        ContentWindow(self.reader).turn("Write a reply")
        self.reader.tree = other
        ContentWorker(self.reader).turn("Write a reply")
        calls = [e for e in self.events if e["action"] == "work"]
        self.assertEqual(calls[0]["prompt"], calls[1]["prompt"])

    def test_originals_across_pages_labeled_and_chronological(self):
        self.tree.append("prompt", "User", "Teal status is unknown")
        self.tree.append("file", "file", "unrelated " * 2000)
        self.tree.append("tool", "Log", "Teal status is closed")
        ContentWindow(self.reader).turn("What is the teal status?")
        msg = next(e["prompt"] for e in self.events if e["action"] == "work")
        self.assertLess(msg.index("unknown"), msg.index("closed"))
        self.assertLessEqual(len(msg.encode()) + 2656, 5000)
        ranges = next(e["ranges"] for e in self.events if e["action"] == "ranges")
        for r in ranges:
            self.assertIn(self.tree.read(r["key"], r["start"], r["end"]).decode(), msg)

    def test_token_fit_does_not_trigger_extraction_based_on_bytes(self):
        self.tree.append("prompt", "User", "Remember the deadline.")
        long = "π" * 5500
        ContentWindow(self.reader, count=lambda s: len(s) // 3).turn(long)
        self.assertFalse(any(e["action"] == "extract" for e in self.events))
        self.assertIn(long, next(e["prompt"] for e in self.events if e["action"] == "work"))

    def test_long_request_reopens_both_boundaries(self):
        self.reader.window = 16384
        request = "Opening request " + "🙂" * 6000 + " ending requirement"
        ContentWindow(self.reader).turn(request)
        calls = [e for e in self.events if e["action"] == "work"]
        self.assertEqual(len(calls), 1)
        self.assertIn("Opening request", calls[0]["prompt"])
        self.assertIn("ending requirement", calls[0]["prompt"])
        self.assertEqual(self.tree.read(self.tree.snapshot(1)).decode(), request)
        self.assertIn("extract", [e["action"] for e in self.events])

    def test_reported_overflow_fails_without_publishing(self):
        self.reader.complete = lambda *_: output("wrong", inputs=4900)
        with self.assertRaisesRegex(ValueError, "Over-budget"):
            ContentWindow(self.reader).turn("Question")
        self.assertEqual(self.tree.node(self.tree.root).count, 1)
