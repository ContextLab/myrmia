import unittest

from myrmia import ContentReader, ContentTree
from myrmia.content_work import ContentWorker, Job
from tests.test_content_reader import output


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.tree = ContentTree(":memory:", page_bytes=1024)
        self.addCleanup(self.tree.close)
        self.events = []
        self.inputs = []

    def worker(self, select="[]", answer="ready", window=4096):
        inputs = self.inputs

        class Calls:
            def __call__(self, prompt, limit, budget):
                inputs.append(prompt)
                return output(answer)

            def select(self, prompt, limit, budget):
                return output(select)

        return ContentWorker(
            ContentReader(
                self.tree, Calls(), profile="test", window=window, record=self.events.append
            )
        )

    def test_self_contained_turn_and_correction(self):
        worker = self.worker(answer="a draft")
        self.assertEqual(worker.turn("Write a poem"), "a draft")
        self.assertNotIn("passage", self.inputs[0])
        self.assertIn("Write a poem", self.inputs[0])
        worker.turn("Make it shorter")
        self.assertIn("Write a poem", self.inputs[1])
        self.assertIn("a draft", self.inputs[1])
        self.assertIn("Make it shorter", self.inputs[1])
        self.assertEqual(
            [s.kind for s in self.tree.sources(self.tree.root)], ["prompt", "response"] * 2
        )

    def test_contribution_preserves_scope_and_original_context(self):
        root = self.tree.append("tool", "Counts", "12 of 21")
        job = Job("Write the paper", "Compute only the rate", "One number", "Check the denominator")
        self.worker().contribute(job, root)
        for x in (
            "Write the paper",
            "Compute only the rate",
            "One number",
            "Check the denominator",
            "12 of 21",
        ):
            self.assertIn(x, self.inputs[0])
        self.assertEqual(self.tree.root, root)

    def test_large_irrelevant_input_does_not_block_self_contained_work(self):
        self.tree.append("file", "X", "Long set of minutes. " * 1100)
        self.assertEqual(self.worker().turn("Write a poem"), "ready")
        self.assertTrue(any(e["action"] == "no_matches" for e in self.events))
        self.assertNotIn("minutes", self.inputs[0])

    def test_large_material_keeps_job_and_reopens_sources(self):
        root = self.tree.append("tool", "results", "measured height 15cm\n\n" + "old\n\n" * 920)
        worker = self.worker()
        replies = iter(["[1]", "[]", "[]", "[]", "[]", "[]", "[]"])
        worker.reader.complete.select = lambda *_: output(next(replies))
        worker.contribute(Job("Write the paper", "Return the measurement"), root)
        self.assertIn("Return the measurement", self.inputs[0])
        self.assertIn("measured height 15cm", self.inputs[0])
        self.assertNotIn("only a JSON array", self.inputs[0])
        self.assertIn("resolve", [e["action"] for e in self.events])

    def test_empty_second_selection_does_not_block_new_request(self):
        self.tree.append("file", "old", "schedule\n\n" * 3000)
        worker = self.worker()
        worker.reader.complete.select = lambda p, *_: output("[]" if "strongest" in p else "[1]")
        self.assertEqual(worker.turn("Write an invitation."), "ready")
        self.assertIn("narrow", [e["action"] for e in self.events])
        self.assertIn("No earlier material was selected", self.inputs[0])

    def test_oversize_turn_recovers_task_from_ends(self):
        worker = self.worker()
        reader = worker.reader

        def reply(prompt, *_):
            if "Opening:" in prompt:
                return output("Write a haiku.")
            if "User goal" in prompt:
                self.assertIn("Write a haiku.", prompt)
                return output("a haiku")
            return output("NONE")

        reply.select = lambda *_: output("[]")
        reader.complete = reply
        request = "notes " * 1200 + "Write a haiku."
        self.assertEqual(worker.turn(request), "a haiku")
        self.assertEqual(self.tree.read(self.tree.snapshot(1)), request.encode())
        self.assertIn("boundaries", [e["action"] for e in self.events])

    def test_optional_lookup_must_leave_room_for_the_current_request(self):
        self.tree.append("file", "X", "ignore " * 2000)
        request = "a" * 2063
        self.assertEqual(self.worker().turn(request), "ready")
        self.assertIn("unresolved", [e["action"] for e in self.events])
        self.assertIn("Prior inputs unavailable", self.inputs[0])
        self.assertIn(request, self.inputs[0])

    def test_optional_lookup_cannot_shrink_or_hide_failures(self):
        self.tree.append("file", "X", "ignore " * 2000)
        worker = self.worker(select="invalid")
        self.assertEqual(worker.turn("Write a poem"), "ready")
        self.assertIn("Prior inputs unavailable", self.inputs[0])
        self.assertTrue(any(e["action"] == "narrow" for e in self.events))

        def broken(*_):
            raise ValueError("Model unavailable")

        worker.reader.complete.select = broken
        with self.assertRaisesRegex(ValueError, "Model unavailable"):
            worker.turn("Try again")
