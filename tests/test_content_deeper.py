"""Offline checks for the experimental recursive reader and its separate notebook."""

from dataclasses import replace
from io import BytesIO
import json
import unittest

from myrmia import ContentReader, ContentTree
from myrmia.content_access import Range
from myrmia.content_deeper import ContentDeeper, _observations, _split
from myrmia.content_findings import ContentFindings
from myrmia.content_navigator import ContentNavigator, _matches
from tests.test_content_reader import output

ROW = dict(quote="October letter", relation="The letter was sent", strength="direct")
FULL = json.dumps([ROW] * 6)


class DeeperTests(unittest.TestCase):
    def setUp(self):
        self.tree = ContentTree(":memory:", page_bytes=145)
        self.notes = ContentTree(":memory:", page_bytes=230)
        self.addCleanup(self.tree.close)
        self.addCleanup(self.notes.close)
        self.log = []
        self.observer = ContentFindings(self.tree, self.notes, record=self.log.append)
        self.answers = []
        self.reader = ContentReader(
            self.tree, self.reply, profile="test", window=4096, record=self.observer
        )
        self.worker = ContentDeeper(self.reader)

    def reply(self, prompt, limit, window):
        self.assertLessEqual(len(prompt.encode()) + 256 + 512, window)
        if "End of material. Find" in prompt:
            if self.answers:
                first = self.answers.pop(0)
                if isinstance(first, Exception):
                    raise first
                return first
            return output(json.dumps([ROW]))
        if prompt.startswith("User goal"):
            return output("Finished")
        return output("[]")

    def history(self):
        self.tree.append("file", "notes", "October letter " + "café. " * 170)
        self.tree.append("binary", "blob", b"\x80" * 80)
        self.tree.append("file", "notes", "")
        self.tree.append("file", "notes", "a b. " * 320 + "October letter")

    def events(self, action):
        return [r for r in self.log if r["action"] == action]

    def test_recursive_sources_and_corrections(self):
        self.history()
        self.answers = [output(FULL)] * 80
        self.assertEqual(self.worker.turn("Did I send it?"), "Finished")
        reads = self.events("reading")
        self.assertTrue(reads[0]["split"])
        self.assertTrue(any(r["path"].count(".") >= 2 for r in reads))
        self.assertTrue(all(r["split"] or r["leaf"] == "small" for r in reads))
        self.assertEqual(len(reads) * 6, len(self.events("anchor")))
        req = self.tree.snapshot(5)
        saved = self.notes.root
        cases = list(self.observer.for_request(saved, req))
        self.assertEqual(len(cases), len(reads) * 6)
        self.assertEqual(cases[0][-1], ("October letter",))
        self.assertEqual(self.tree.node(self.tree.root).count, 6)
        for row in self.events("lineage")[0]["rows"]:
            path, index = row["clue"]
            self.assertIn(".", path)
            self.assertEqual(index, 6)
        self.worker.turn("Correction, the letter was never sent.")
        self.assertEqual(self.tree.node(self.tree.root).count, 8)
        self.assertEqual(list(self.observer.for_request(saved, req)), cases)
        self.assertFalse(list(self.observer.for_request(saved, self.tree.snapshot(7))))

    def test_short_direct_unchanged(self):
        self.tree.append("tool", "notes", "one entry")
        self.worker.turn("check")
        self.assertFalse(self.events("gather"))
        self.assertIsNone(self.notes.root)
        self.assertEqual(len(self.events("work")), 1)

    def test_no_trigger_same_prompts(self):
        self.history()
        self.worker.turn("What happened?")
        plain = ContentTree(":memory:", page_bytes=145)
        self.addCleanup(plain.close)
        for node in self.tree.sources(self.tree.snapshot(4)):
            plain.append(node.kind, node.name, self.tree.read(node.key))
        log = []
        baseline = ContentNavigator(
            ContentReader(plain, self.reply, profile="test", window=4096, record=log.append)
        )
        baseline.turn("What happened?")
        self.assertEqual(self.events("anchor"), [e for e in log if e["action"] == "anchor"])
        self.assertEqual(
            [r["prompt"] for r in log if "reply" in r],
            [r["prompt"] for r in self.log if "reply" in r],
        )
        self.assertTrue(all(not r["split"] for r in self.events("reading")))

    def test_streamed_request_with_utf8_overlap(self):
        self.answers = [output(FULL)] * 200
        msg = "Check.\n\n" + ("October letter 🌿 " * 340) + "\n\nReply."
        self.worker.turn_stream(BytesIO(msg.encode()))
        self.assertEqual(self.tree.read(self.tree.snapshot(1)), msg.encode())
        self.assertTrue(self.events("task"))
        children = [
            e for e in self.events("ranges") if e["path"].startswith("read ") and "." in e["path"]
        ]
        self.assertTrue(children)
        self.assertTrue(all(e["key"] == self.tree.snapshot(1) for e in children))
        for r in self.events("gather"):
            self.assertIn(self.events("task")[0]["text"], r["prompt"])
        f, words = self.observer.open(self.notes.root, 1)
        self.assertTrue(f.suppressed)
        self.assertGreater(len(words), 4)
        self.assertTrue(all(t == "October letter" for t in words))

    def test_retry_does_not_create_a_false_split(self):
        self.history()
        self.answers = [output(FULL, "length", inputs=2540), output(json.dumps([ROW]))]
        self.worker.turn("What happened?")
        g = self.events("gather")
        self.assertEqual(g[0]["prompt"], g[1]["prompt"])
        self.assertEqual(g[1]["limit"], 1024)
        self.assertEqual(self.events("reading")[0]["reason"], "complete")
        self.assertFalse(any(r["split"] for r in self.events("reading")))

    def test_incomplete_and_broken_parent_keep_only_accepted_rows(self):
        self.history()
        self.answers = [output(FULL, "length", inputs=2540)] * 2 + [
            output(json.dumps([None, ROW])),
            output("not json"),
            output("[]"),
        ]
        self.worker.turn("What happened?")
        events = self.events("reading")
        self.assertEqual(
            [r["reason"] for r in events[:4]], ["incomplete", "invalid", "invalid", "empty"]
        )
        self.assertTrue(events[0]["split"] and events[1]["split"])
        f, _ = self.observer.open(self.notes.root, 1)
        self.assertEqual(f.path, events[1]["path"])

    def test_transport_error_is_not_an_excuse_to_split(self):
        self.history()
        self.answers = [ConnectionError("not connected")]
        with self.assertRaises(ConnectionError):
            self.worker.turn("Read")
        self.assertFalse(self.events("reading"))
        self.assertEqual(self.tree.node(self.tree.root).count, 5)

    def test_bad_rows_flags_and_ordinary_first_twelve_filter(self):
        for rows, n in [
            ([None] + [ROW] * 12, 11),
            ([dict(ROW, strength="weak")], 1),
            ([ROW] * 7, 7),
            ([dict(ROW, quote=9)], 0),
            ([dict(ROW, other=1)], 1),
        ]:
            accepted, reason = _observations(json.dumps(rows))
            self.assertEqual(reason, "invalid")
            self.assertEqual(len(accepted), n)
        self.assertEqual(_observations(FULL)[1], "full")
        duplicate = '[{"strength":"related",' + json.dumps(ROW)[1:] + "]"
        self.assertEqual(_observations(duplicate), ([ROW], "invalid"))

    def test_unsplittable_long_word(self):
        self.tree.append("file", "a", "x" * 1700)
        self.tree.append("file", "b", "z" * 1700)
        self.answers = [output(FULL)] * 2
        self.worker.turn("What happened?")
        self.assertTrue(all(r["leaf"] == "indivisible" for r in self.events("reading")))

    def test_small_oversize_block_records_gap_instead_of_repeated_subdivision(self):
        tree = self.tree
        key = tree.append("file", "entry", "x " * 32)
        tree.append("prompt", "User", "Read.")
        self.observer(
            dict(
                action="append",
                root=tree.root,
                key=tree.source(tree.root, 1).key,
                before=key,
                kind="prompt",
            )
        )
        group = [(Range(1, key, 0, 64, "file", "entry"), "x " * 32)]
        self.worker.count = lambda text: (
            len(text.encode()) + (3000 if text.startswith("Frame") else 0)
        )
        self.assertEqual(list(self.worker._read_group(key, "read 1", group, "Frame", "")), [])
        (event,) = self.events("reading")
        self.assertEqual((event["reason"], event["leaf"]), ("oversize", "small"))
        self.assertFalse(self.events("gather"))

    def test_many_clues_still_reach_an_answer(self):
        # First comparison round takes several batches. Subsequent calls see
        # only surviving clues. Even a slow reduction must finish.
        import re

        self.tree.append("file", "x", "".join(f"note {i:04d} sent. " for i in range(400)))

        def complete(prompt, *args):
            if "End of material. Find" in prompt:
                quotes = re.findall(r"note \d{4} sent", prompt)[:6]
                return output(json.dumps([dict(ROW, quote=q) for q in quotes]))
            if "Compare these fallible" in prompt:
                clues = re.findall(r"Clue (\d+) ", prompt)
                return output(
                    json.dumps([dict(clue=int(k), reason="evidence", search="") for k in clues[:3]])
                )
            return self.reply(prompt, *args)

        self.reader.complete = complete
        self.assertEqual(self.worker.turn("Which notes?"), "Finished")
        self.assertGreater(len(self.events("lineage")[0]["rows"]), 30)
        self.assertGreater(len(self.events("connect")), 1)
        self.assertTrue(any(r["path"].startswith("compare 2.") for r in self.events("connect")))
        self.assertTrue(all(r["path"].startswith("compare ") for r in self.events("connect")))

    def test_safe_overlap_preserves_every_byte_and_word(self):
        text = "🌲" * 100 + " The offer is ineligible for use from now on. " + "é" * 170
        key = self.tree.append("file", "a", text)
        ref = Range(1, key, 0, len(text.encode()), "file", "a")
        halves = _split([(ref, text)])
        for part in halves:
            for piece, body in part:
                self.assertEqual(body.encode(), self.tree.read(key, piece.start, piece.end))
                self.assertLess(piece.end - piece.start, ref.end)
            self.assertFalse(list(_matches(part, "eligible for use")))
        gap = halves[0][-1][0].end - halves[1][0][0].start
        self.assertTrue(0 <= gap <= 128)
        a = replace(ref, end=400)
        b = replace(ref, start=320)
        group = [(a, self.tree.read(key, 0, 400).decode()), (b, self.tree.read(key, 320).decode())]
        self.assertEqual(_split(group), (group[:1], group[1:]))
