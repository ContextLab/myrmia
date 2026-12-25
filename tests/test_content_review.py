import unittest
from myrmia import ContentTree, ContentReader
from myrmia.content_review import ContentReview, assignments
from tests.test_content_reader import output


class ReviewTests(unittest.TestCase):
    prompt = "Answer separately.\n1. Who left?\n2. What changed?"
    initial = "**1.** The guide.\n**2.** The route."

    def test_safe_parts(self):
        jobs = assignments(self.prompt, self.initial)
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[1][2], "The route.")
        self.assertEqual(jobs[0][0], jobs[1][0])
        self.assertEqual(assignments(self.prompt, "2. late\n1. now"), [])
        self.assertEqual(assignments(self.prompt, "1. early\n2. too\n2. twice"), [])
        self.assertEqual(
            assignments(
                self.prompt.replace("changed", "follows from the previous answer"), self.initial
            ),
            [],
        )
        self.assertEqual(assignments("Write a single table. " + self.prompt, self.initial), [])

    def exercise(self, fail):
        events = []

        def worker(prompt, limit, window):
            if "Tentative draft" in prompt:
                if "item 1." in prompt:
                    self.assertNotIn("What changed?", prompt)
                    return output("The assistant.")
                if fail:
                    raise OSError("interrupted")
                self.assertNotIn("Who left?", prompt)
                return output("The venue.")
            if "Reading checklist" in prompt:
                return output(self.initial)
            return output("[]")

        with ContentTree(":memory:") as tree:
            tree.append("file", "record", "The assistant left. A venue changed.\n" * 650)
            reader = ContentReader(
                tree, worker, window=16384, profile="offline", record=events.append
            )
            reply = ContentReview(reader).turn(self.prompt)
            self.assertEqual(tree.node(tree.root).count, 3)
            self.assertEqual(tree.read(tree.source(tree.root, 2).key).decode(), reply)
            self.assertEqual(events[-3]["action"], "keep_draft" if fail else "join_items")
            return reply

    def test_checked_join(self):
        self.assertEqual(self.exercise(False), "1. The assistant.\n\n2. The venue.")

    def test_incomplete_preserves_entire_original(self):
        self.assertEqual(self.exercise(True), self.initial)
