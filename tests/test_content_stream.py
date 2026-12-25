"""Treat a streamed prompt as one genuine user turn with an unchanged original."""

from io import BytesIO, StringIO
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from myrmia import ContentNavigator, ContentReader, ContentTree
from myrmia.content_navigator import _sections
from myrmia.documents import sections
from tests.test_content_reader import output


class ShortReads:
    """No seek, length, or rewind. A single UTF-8 character can span four reads."""

    def __init__(self, data, size=1, failure=False):
        self.data = BytesIO(data)
        self.size = size
        self.failure = failure
        self.largest = 0

    def read(self, n):
        assert n > 0
        self.largest = max(self.largest, n)
        part = self.data.read(min(n, self.size))
        if not part and self.failure:
            raise OSError("stream interrupted")
        return part


def worker(tree, events, count=None, reply=None):
    def callback(prompt, *_):
        return output("[]" if "JSON" in prompt else "Finished.")

    reader = ContentReader(
        tree, reply or callback, profile="test", window=4096, record=events.append
    )
    return ContentNavigator(reader, count)


class StreamTests(unittest.TestCase):
    def test_boundaries_identical_across_pages_and_lookahead(self):
        rand = Random(19)
        text = "x" * 20 + " y" * 5 + "\n\n" + "".join(rand.choices("abc \n\r🌏ü你", k=930))
        for prompt in ("", text, "x" * 1201, "😀" * 682):
            for width in (16, 32, 79, 300):
                for page in (4, 7, 32, 65, 310, 6000):
                    with (
                        self.subTest(width=width, page=page),
                        ContentTree(":memory:", page_bytes=page) as tree,
                    ):
                        key = tree.append("prompt", "User", prompt)
                        self.assertEqual(
                            list(_sections(tree.chunks(key), width, 55)),
                            list(sections(prompt, width, 55)),
                        )
                        self.assertEqual(tree.read(key), prompt.encode())
                        tree.append("prompt", "User", ShortReads(prompt.encode()))
                        self.assertEqual(tree.source(tree.root, 1).key, key)

    def test_rollback_for_rejected_messages(self):
        events = []
        with ContentTree(":memory:", page_bytes=8) as tree:
            before = tree.append("file", "existing", "old")
            nav = worker(tree, events)
            for value, error in [
                (ShortReads(b""), ValueError),
                (ShortReads((" \r\n\u2003" * 300).encode()), ValueError),
                (ShortReads(b"word " * 56 + b"\xf0\x9f"), UnicodeDecodeError),
                (ShortReads(b"word " * 56, failure=True), OSError),
                (StringIO("text"), TypeError),
                ("file.txt", TypeError),
            ]:
                with self.subTest(error=error), self.assertRaises(error):
                    nav.turn_stream(value)
                self.assertEqual(tree.root, before)
                self.assertEqual(tree.read(before), b"old")
                self.assertFalse(events)
            with self.assertRaises(ValueError):
                nav.turn(" \n" * 160)
            self.assertEqual(tree.root, before)
            tree.append("prompt", "Stored blank", "")
            self.assertEqual(tree.node(tree.root).count, 2)

    def test_equal_calls_and_restart_from_current_position(self):
        request = "  Schedule the trip.\n\n" + "héllo🌐\r\n" * 650 + "\n\nKeep the dates.  "
        results = []
        for stream in (False, True):
            events = []
            with TemporaryDirectory() as tmp:
                path = Path(tmp) / "store.db"
                with ContentTree(path, page_bytes=91) as tree:
                    tree.append("file", "notes", "instructions")
                    nav = worker(tree, events)
                    if stream:
                        source = ShortReads(b"skip" + request.encode())
                        for _ in range(4):
                            source.read(1)
                        nav.turn_stream(source)
                        self.assertLessEqual(source.largest, tree.page_bytes)
                        self.assertFalse(source.data.closed)
                    else:
                        nav.turn(request)
                with ContentTree(path) as tree:
                    self.assertEqual(tree.node(tree.root).count, 3)
                    self.assertEqual(tree.read(tree.source(tree.root, 1).key).decode(), request)
                    worker(tree, events).turn_stream(BytesIO(b"Which dates?"))
                    self.assertEqual(tree.node(tree.root).count, 5)
                results.append(events)
        for i, events in enumerate(results):
            streamed = [e["kind"] for e in events if e.pop("streamed", False)]
            self.assertEqual(streamed, ["prompt"] * (i + 1))
        self.assertEqual(results[0], results[1])

    def test_oversize_not_counted_whole_and_smaller_compressible_messages_direct(self):
        def count(s):
            sizes.append(len(s.encode()))
            return max(1, len(s.encode()) // 64)

        class Probe(ContentNavigator):
            def contribute(self, job, snapshot=None):
                # A later reader can pack multiple windows' worth of bytes in
                # a single call. Record the maximum during preparation alone.
                self.largest_preview = max(sizes)
                return super().contribute(job, snapshot)

        for n in (32768, 32769, 131072):
            with ContentTree(":memory:") as tree:
                events = []
                sizes = []
                nav = Probe(worker(tree, events).reader, count)
                nav.turn_stream(ShortReads(b"a" * n, 1024))
                self.assertLessEqual(nav.largest_preview, 32768 + 1024 if n <= 32768 else 8192)
                for e in events:
                    if "prompt" in e:
                        self.assertLessEqual(count(e["prompt"]) + 256 + e["limit"], 4096)
                self.assertEqual(any(e["action"] == "extract" for e in events), n > 32768)
                if n == 32768:
                    calls = [e for e in events if "prompt" in e]
                    self.assertEqual(len(calls), 1)
                    self.assertIn("a" * n, calls[0]["prompt"])

    def test_model_failure_keeps_original_prompt(self):
        def fail(*args):
            raise RuntimeError("no model")

        with ContentTree(":memory:") as tree:
            with self.assertRaisesRegex(RuntimeError, "no model"):
                worker(tree, [], reply=fail).turn_stream(BytesIO(b"read this"))
            self.assertEqual(tree.read(tree.root), b"read this")
            self.assertEqual(tree.node(tree.root).count, 1)
