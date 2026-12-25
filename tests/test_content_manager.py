"""Mechanics only. No model access or canned results in the live workflow."""

import json
import unittest

from myrmia import ContentTree, ContentReader
from myrmia.content_access import spans, Range
from myrmia.content_manager import ContentManager, jobs
from myrmia.content_work import Job
from tests.test_content_reader import output


def part(n):
    return dict(
        assignment=f"Prepare part {n}",
        deliverable=f"Text {n}",
        check=f"Test {n}",
        search=["reference"],
    )


class ManagerTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.tree = ContentTree(":memory:", page_bytes=251)
        self.addCleanup(self.tree.close)

    def manager(self, n=1, note="NONE"):
        class Calls:
            def structured(self, prompt, limit, window, schema):
                return output(json.dumps([part(i + 1) for i in range(n)]))

            def __call__(self, prompt, limit, window):
                if "Collect direct and indirect" in prompt:
                    return output(note)
                if "independently checked" in prompt:
                    return output("complete")
                if "<draft>" in prompt:
                    return output("revision " + ("2" if "Test 2" in prompt else "1"))
                return output("first try")

        return ContentManager(
            ContentReader(
                self.tree, Calls(), profile="test", window=16384, record=self.events.append
            )
        )

    def test_generated_check_and_no_attachments(self):
        manager = self.manager()
        self.assertEqual(manager.turn("Create a lesson"), "revision 1")
        calls = [x for x in self.events if "reply" in x]
        self.assertEqual([c["action"] for c in calls], ["delegate", "perform", "inspect"])
        for c in calls:
            self.assertIn("Create a lesson", c["prompt"])
        for c in calls[1:]:
            for s in ("Test 1", "Prepare part 1", "Text 1", "The request alone"):
                self.assertIn(s, c["prompt"])
        self.assertIn("first try", calls[-1]["prompt"])
        self.assertEqual(
            [v.kind for v in self.tree.sources(self.tree.root)], ["prompt", "response"]
        )
        manager.turn("Make it shorter")
        self.assertIn("revision 1", self.events[-3]["prompt"])

    def test_independent_jobs_and_assembly(self):
        self.tree.append("file", "note", "original words")
        self.assertEqual(self.manager(2).turn("Two parts"), "complete")
        calls = [e for e in self.events if "reply" in e]
        self.assertIn("revision 1", calls[-1]["prompt"])
        self.assertIn("revision 2", calls[-1]["prompt"])
        self.assertTrue(all("original words" in e["prompt"] for e in calls))
        self.assertNotIn("revision 1", calls[3]["prompt"])
        self.assertEqual(calls[-1]["action"], "assemble")

    def test_standalone_without_history(self):
        self.assertEqual(self.manager(2).contribute(Job("Two parts")), "complete")
        self.assertIsNone(self.tree.root)

    def test_delegated_snapshot_cannot_promote_an_unrelated_prompt(self):
        old = self.tree.append("file", "earlier", "old note")
        self.tree.append("file", "later", "not in old snapshot")
        request = "a" * 11000
        self.tree.append("prompt", "future", request)
        manager = self.manager()
        manager.contribute(Job(request), old)
        self.assertNotIn("not in old snapshot", str(self.events))
        self.assertFalse(any(e["action"] == "request" for e in self.events))
        newest = self.tree.append("prompt", "future", "later user request " * 1000)
        manager.contribute(Job("Different request"), newest)
        plan = [e for e in self.events if e["action"] == "delegate"][-1]
        self.assertNotIn("Original opening", plan["prompt"])

    def test_parent_near_window_recovers_stored_task(self):
        manager = self.manager()
        original = "A" * 14400
        manager.reader.request_text = lambda key, prompt: "Recovered request"
        manager.turn(original)
        plan = next(e for e in self.events if e["action"] == "delegate")
        self.assertIn("Recovered request", plan["prompt"])
        self.assertEqual(original.encode(), self.tree.read(self.tree.snapshot(1)))
        self.assertTrue(any(e["action"] == "gather" for e in self.events))

    def test_long_draft_triggers_rereading(self):
        manager = self.manager()
        adapter = manager.reader.complete

        class LargeDraft(type(adapter)):
            def __call__(self, prompt, *args):
                if "Your part" in prompt and "<draft>" not in prompt:
                    return output("draft " * 1000)
                return super().__call__(prompt, *args)

        manager.reader.complete = LargeDraft()
        self.tree.append("file", "Original", "material " * 1100)
        manager.turn("Review")
        order = [e["action"] for e in self.events]
        self.assertLess(order.index("perform"), order.index("gather"))
        self.assertLess(order.index("gather"), order.index("inspect"))
        review = next(e["prompt"] for e in self.events if e["action"] == "inspect")
        self.assertIn("Material may be missing", review)
        self.assertIn("draft " * 999, review)

    def test_all_source_bytes_with_repeated_names_and_split_unicode(self):
        source = ("🌳\nπ «one» " * 95).encode()
        self.tree.append("binary", "bin", b"\xff")
        for _ in range(2):
            key = self.tree.append("file", "s", source)
        for overlap in (0, 1, 2, 87):
            positions = {2: 0, 3: 0}
            for r, text in spans(self.tree, key, 140, overlap):
                self.assertEqual(text.encode(), source[r.start : r.end])
                self.assertLessEqual(r.start, positions[r.ordinal])
                positions[r.ordinal] = r.end
            self.assertEqual(positions, {2: len(source), 3: len(source)})

    def test_reopen_original_when_notes_omit_it(self):
        content = "unrelated " * 1500 + "reference 33741 " + "other " * 6000
        root = self.tree.append("file", "source", content)
        self.manager(note='An incorrect note "invented"').turn("Find the reference")
        last = 0
        for i, event in enumerate(self.events):
            if event["action"] != "ranges":
                continue
            call = self.events[i + 1]
            self.assertEqual(event["key"], root)
            self.assertLessEqual(len(call["prompt"].encode()) + call["limit"] + 256, 16384)
            for item in event["ranges"]:
                ref = Range(**item)
                original = self.tree.read(ref.key, ref.start, ref.end).decode()
                self.assertIn(ref.label() + original, call["prompt"])
                self.assertNotIn("invented", original)
                if call["action"] == "gather":
                    self.assertLessEqual(ref.start, last)
                    last = ref.end
            if call["action"] in ("perform", "inspect"):
                self.assertIn("reference 33741", call["prompt"])
        self.assertEqual(last, len(content.encode()))

    def test_invalid_plan_cannot_publish_a_reply(self):
        for bad in (
            [],
            [{}],
            [dict(part(1), search=[True])],
            [dict(part(1), check="")],
            [part(1)] * 7,
        ):
            with self.assertRaises(ValueError):
                jobs(json.dumps(bad), "request")
        with self.assertRaises(ValueError):
            self.manager(0).turn("Try")
        self.assertEqual(self.tree.node(self.tree.root).count, 1)
