"""Test referral decisions without using inference or the dataset."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmarks import cascade, scale
from myrmia import ConfidenceGate


class Cascade(unittest.TestCase):
    def setUp(self):
        # Isolate this legacy unit test from the production study launcher.
        from tests.study_fixtures import archived_functions, CASCADE

        archived_functions(self, CASCADE)

    def test_scores_use_label_token_and_printed_number(self):
        tokens = ["2", " N", "\n", "1", " P"]
        items = [dict(token=t, logprob=0 if t == " P" else -1) for t in tokens]
        self.assertEqual(scale.label_scores("".join(tokens), items, 2), [1.0, 0.36787944117144233])
        self.assertEqual(scale.label_scores("1 N", items, 2), [None, None])
        items[0]["token"] = "1"
        self.assertEqual(scale.label_scores("1 N\n1 P", items, 2), [None, None])

    def test_unknown_and_low_scores(self):
        row = dict(
            small=dict(text="1 P\n2 N", scores=[0.9, 0.7] + [None] * 22),
            split=[dict(text="1 P\n2 N"), dict(text=""), dict(text="")],
        )
        result = cascade.routes(ConfidenceGate(0.8), row)
        self.assertEqual(result["confidence"], list(range(1, 24)))
        self.assertEqual(result["disagreement"], list(range(2, 24)))
        self.assertEqual(cascade.matched(row), list(range(2, 24)))

    def test_replay_rejects_drift(self):
        folder = Path(__file__).resolve().parents[1] / "docs/assets"
        rows = list(map(json.loads, (folder / "router-small.jsonl").read_text().splitlines()))
        training = [dict.fromkeys(r["ids"], ("", "P")) for r in rows[:24]]
        test = [dict.fromkeys(r["ids"], ("", "P")) for r in rows[24:]]
        self.assertEqual(len(test), 24)
        self.assertEqual(len(set(k for b in training + test for k in b)), 1152)
        with (
            patch.object(cascade, "samples", return_value=(training, test)),
            patch.object(cascade, "fit", return_value=ConfidenceGate(0.9718618399962854)),
            patch("builtins.print"),
        ):
            result = cascade.replay(None, folder)
            self.assertEqual(len(result["confidence"]), 24)
            large = cascade.read_rows(folder, "large", test)
            for row in large:
                row["large"]["text"] = ""
            with patch.object(
                cascade,
                "read_rows",
                side_effect=[rows, large, cascade.read_rows(folder, "matched", test)],
            ):
                self.assertEqual(cascade.replay(None, folder)["confidence"], result["confidence"])
            large[0]["confidence"]["indices"] = []
            with patch.object(
                cascade,
                "read_rows",
                side_effect=[rows, large, cascade.read_rows(folder, "matched", test)],
            ):
                with self.assertRaisesRegex(ValueError, "referrals"):
                    cascade.replay(None, folder)
