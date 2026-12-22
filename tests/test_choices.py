"""Offline public caller and disposition checks for the paired trial."""

import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from benchmarks import choices, queued_trial as trial
from myrmia import Client
from tests.test_short_papers import message
from tests.test_decisions import question


class Choices(TestCase):
    def test_order(self):
        tasks = choices.read(Path(__file__).resolve().parents[1] / choices.PLAN / "cases.json")
        order = list(choices.schedule(tasks))
        self.assertEqual(len(order), 20)
        self.assertEqual(sum(arm == "reference" for _, arm in order[::2]), 5)
        for (a, first), (b, second) in zip(order[::2], order[1::2]):
            self.assertEqual(a, b)
            self.assertNotEqual(first, second)

    def test_stop_even_before_dispatch(self):
        for kind, data in (("queue_stop", {"unknown_occupancy": True}), ("transport_error", {})):
            with self.assertRaises(AssertionError):
                choices.check_transport(dict(events=[dict(kind=kind, data=data)]))

    def test_two_segments(self):
        task = dict(
            id="b0",
            prompt="List the two categories. Ask before grouping.",
            action="Group by month.",
            reason="Audit reason.",
            criteria="Hidden checks.",
        )
        plan = dict(
            title="List categories", instructions="Make a list", check="List both", subtasks=[]
        )
        for kind, expired in (("permission", False), (None, False), ("permission", True)):
            calls = [
                message(json.dumps(plan)),
                message(question(kind)),
                message("January and February"),
                message('PASS "January and February"'),
            ]
            with (
                tempfile.TemporaryDirectory() as tmp,
                patch.dict("os.environ", HOME=tmp),
                patch.object(
                    trial,
                    "service",
                    return_value=dict(
                        installed=dict(digest=trial.DIGEST),
                        active=[dict(name=trial.MODEL, digest=trial.DIGEST, context_length=262144)],
                    ),
                ),
                patch.object(Client, "discover", return_value=[trial.MODEL]),
                patch(
                    "myrmia.documents._get_json",
                    return_value=dict(models=[dict(name=trial.MODEL, context_length=262144)]),
                ),
                patch("myrmia.workers.openai_compat._get_json", return_value={}),
                patch("myrmia.workers.openai_compat._post_json", side_effect=calls),
            ):
                folder = Path(tmp)
                first = choices.observe(folder, task, "test")
                self.assertEqual(len(first["calls"]), 2)
                view = choices.packet(task, first["trace"])
                self.assertEqual(view["kind"], kind or "clarification")
                self.assertEqual([r["pending"] for r in view["replies"]], [False, True])
                self.assertTrue(view["replies"][-1]["same_assignment"])
                self.assertNotIn("Hidden checks", str(view))
                self.assertNotIn("Audit reason", str(view))
                self.assertNotIn("Approved only", str(view))
                self.assertIsNone(choices.choice(task, first, "stop"))
                with self.assertRaises(ValueError):
                    choices.choice(task, first, "answer")
                if kind:
                    response = choices.choice(task, first, "approve")
                else:
                    with self.assertRaises(ValueError):
                        choices.choice(task, first, "approve")
                    response = choices.choice(dict(task, id="a0"), first, "answer")
                if expired:
                    offline = dict(installed=dict(digest=trial.DIGEST), active=[])
                    later = first["trace"]["created"] + 650
                    with (
                        patch.object(trial, "service", return_value=offline),
                        patch("time.time", return_value=later),
                    ):
                        final = choices.observe(folder, task, "test", response)
                    self.assertEqual(final["calls"], [])
                    self.assertEqual(final["files"], [])
                    self.assertIsNotNone(final["error"])
                    continue
                final = choices.observe(folder, task, "test", response)
                self.assertEqual(final["files"], ["January and February"], final["trace"]["run"])
                self.assertEqual(len(final["calls"]), 2)
                self.assertNotIn("Audit reason", str(final["calls"]))
