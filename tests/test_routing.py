"""Routing is opt-in and cannot bypass review, cloud permission or user limits."""

import importlib.util
import os
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client, ConfidenceGate, IntentClassifier, Route, Router, ask
from tests.test_models import reply


class Routing(unittest.TestCase):
    def test_gate_retains_ties_and_handles_missing_scores(self):
        data = [(0.8, False), (0.9, True), (0.8, True), (0.7, True), (None, True)]
        self.assertEqual(ConfidenceGate.fit(data, max_error=0.25, min_kept=1).cutoff, 0.7)
        gate = ConfidenceGate.fit(data, max_error=0.2, min_kept=1)
        self.assertEqual(gate.cutoff, 0.9)
        self.assertEqual(
            gate.referrals([0.90, None, 0.8, float("nan"), float("inf")]), [1, 2, 3, 4]
        )
        self.assertFalse(ConfidenceGate.fit(data, max_error=0.25).accepts(1))
        with self.assertRaises(ValueError):
            ConfidenceGate.fit(data, max_error=2)
        with self.assertRaises(ValueError):
            ConfidenceGate(float("nan"))

    def test_restricted_labels(self):
        for label, score in [
            ("shell", 1),
            ("simple", None),
            ("simple", float("nan")),
            ("simple", 0.4),
        ]:
            router = Router(
                lambda _: (label, score),
                {"simple": Route("small")},
                fallback=Route("other"),
                gate=ConfidenceGate(0.5),
            )
            self.assertEqual(router.decide("query").route.worker, "other")

    def test_decisions_survive_board_reload(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        state = folder.name
        with Client(state) as client:
            small = client.add_worker("small")
            large = client.add_worker("large")
            router = Router(
                lambda text: ("simple", 0.9 if text == "fast" else 0.2),
                {"simple": Route(small, plan=False)},
                fallback=Route(large),
                gate=ConfidenceGate(0.6),
            )
            with patch(
                "myrmia.workers.openai_compat._post_json", side_effect=[reply("A"), reply("PASS")]
            ) as post:
                self.assertEqual(client.ask("fast", router=router), "A")
                self.assertEqual([c.args[1]["model"] for c in post.call_args_list], ["small"] * 2)
        with patch(
            "myrmia.workers.openai_compat._post_json", side_effect=[reply("B"), reply("PASS")]
        ) as post:
            self.assertEqual(ask("hard", router=router, state_dir=state, plan=False), "B")
            self.assertEqual([c.args[1]["model"] for c in post.call_args_list], ["large"] * 2)
        with Client(state) as client:
            events = [
                e["detail"]
                for r in client.runs()
                for e in client.run(r["id"]).events()
                if e["type"] == "routing"
            ]
            self.assertCountEqual([e["reason"] for e in events], ["accepted", "below cutoff"])
            self.assertFalse(any(e["planning_allowed"] for e in events))

    def test_no_implicit_cloud_or_worker_override(self):
        with (
            tempfile.TemporaryDirectory() as state,
            Client(state) as client,
            patch.dict(os.environ, {"OPENAI_API_KEY": "dummy"}),
            patch("myrmia.workers.openai_compat._post_json") as post,
        ):
            local = client.add_worker("local")
            remote = client.add_worker("remote", provider="openai")
            router = Router(
                lambda _: ("simple", 0.3),
                {"simple": Route(local)},
                fallback=Route(remote),
                gate=ConfidenceGate(0.5),
            )
            with self.assertRaisesRegex(ValueError, "billing"):
                client.ask("query", router=router)
            with self.assertRaisesRegex(ValueError, "fixed worker"):
                client.ask("query", router=router, worker=local)
            client.configure_worker(remote, enabled=False)
            with self.assertRaisesRegex(ValueError, "enabled"):
                client.ask("query", router=router, allow_cloud=True)
            post.assert_not_called()

    @unittest.skipUnless(importlib.util.find_spec("sklearn"), "Optional local training")
    def test_trained_classifier(self):
        model = IntentClassifier.fit(
            [
                ("lost card", "cards"),
                ("new card", "cards"),
                ("pay rent", "bills"),
                ("rent due", "bills"),
            ]
        )
        self.assertEqual(model("replacement card")[0], "cards")
        self.assertEqual(model("rent")[0], "bills")
        self.assertEqual(model("☃")[0], "")
        self.assertEqual(model.predict([]), [])
        import numpy as np

        chars = IntentClassifier.fit([("甲", "a"), ("乙", "b")])
        self.assertEqual(chars.predict(np.array(["甲", "乙"]))[0][0], "a")
        for score in (np.float32(0.9), np.float64(0.9)):
            router = Router(
                lambda _: ("a", score),
                {"a": Route("ok")},
                fallback=Route("other"),
                gate=ConfidenceGate(0.8),
            )
            self.assertEqual(router.decide("test").route.worker, "ok")
        self.assertEqual(ConfidenceGate(0.5).referrals([True, 10**999]), [0, 1])
