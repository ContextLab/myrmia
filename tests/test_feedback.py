"""Exercise real splits, reuse, local dispatch and independent answer keys."""

import json
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client, LM_STUDIO
from myrmia.feedback import EXPECTED, FEEDBACK
from tests.test_models import reply


class FeedbackStudy(unittest.TestCase):
    def test_coverage_overlap_and_shared_evidence(self):
        with tempfile.TemporaryDirectory() as folder, Client(folder) as client:
            with self.assertRaisesRegex(ValueError, "at least 14 calls"):
                client.feedback(max_calls=13)
            self.assertFalse(client.runs())
            run = client.feedback(max_calls=14).wait(30)
            state = run.snapshot()
            self.assertEqual(run.status, "completed")
            self.assertEqual(state["run"]["calls_made"], 14)
            documents = [json.loads(t["document"]) for t in state["tasks"] if t["document"]]
            self.assertEqual(sorted(d["level"] for d in documents), [0] * 6 + [1] * 3 + [2, 3])
            keys = [t["digest"] for t in state["tasks"] if t["digest"]]
            self.assertEqual(len(keys), 2)
            self.assertEqual(keys[0], keys[1])
            digest = run.artifacts(keys[0])[0].read_text().splitlines()
            self.assertEqual(len(digest), 12)
            self.assertEqual(digest.count("R2 | 8 | Typing the exact title gives zero results."), 1)
            self.assertEqual(
                sum(
                    "R2 | 8 | Typing the exact title gives zero results."
                    in run.artifacts(t["id"])[0].read_text()
                    for t in state["tasks"]
                    if t["document"] and not json.loads(t["document"])["level"]
                ),
                2,
            )
            self.assertEqual(run.artifacts()[0].read_text(), EXPECTED)
            self.assertEqual(run.artifacts()[0].name, "priorities.txt")

    def test_local_worker_gets_two_classification_tasks_and_no_raw_reports(self):
        def answer(url, payload, **kwargs):
            prompt = payload["messages"][-1]["content"]
            self.assertIn("R2 | 8 | Typing the exact title gives zero results.", prompt)
            self.assertNotIn("Counting method", prompt)
            self.assertNotIn("R1=sync", prompt)
            if "six app reviews" in prompt:
                return reply("R1=sync, R2=search, R3=export, R4=sync, R5=search, R6=export")
            self.assertIn("six support tickets", prompt)
            return reply("T1=search, T2=sync, T3=export, T4=search, T5=export, T6=sync")

        with (
            tempfile.TemporaryDirectory() as folder,
            Client(folder) as client,
            patch("myrmia.workers.openai_compat._post_json", side_effect=answer) as post,
        ):
            with self.assertRaisesRegex(ValueError, "local model"):
                client.feedback(worker="missing")
            local = client.add_worker("chat", endpoint=LM_STUDIO)
            run = client.feedback(worker=local).wait(30)
            self.assertEqual(run.status, "completed")
            self.assertEqual(post.call_count, 2)
            self.assertEqual(run.artifacts()[0].read_text(), EXPECTED)

    def test_changed_record_prevents_publication(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            Client(folder) as client,
            patch.dict(FEEDBACK, {"R1": (19, FEEDBACK["R1"][1])}),
        ):
            run = client.feedback().wait(30)
            self.assertEqual(run.status, "failed")
            self.assertFalse(run.artifacts())
            self.assertTrue(
                any(
                    "61 of 121" in e["detail"]["observed"]
                    for e in run.events()
                    if e["type"] == "check" and not e["detail"]["passed"]
                )
            )

    def test_changed_complaint_fails_the_classification_check_before_ranking(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            Client(folder) as client,
            patch.dict(FEEDBACK, {"R1": (18, "The downloaded PDF is blank.")}),
        ):
            run = client.feedback(max_calls=14).wait(30)
            self.assertEqual(run.status, "failed")
            self.assertFalse(run.artifacts())
            self.assertTrue(
                any(
                    "R1=export" in e["detail"]["observed"]
                    for e in run.events()
                    if e["type"] == "check" and not e["detail"]["passed"]
                )
            )
            self.assertFalse(
                any(a["task_id"].endswith(":rank") for a in run.snapshot()["attempts"])
            )
