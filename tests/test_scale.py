"""The local benchmark can be audited without a model server."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmarks import scale


class Scale(unittest.TestCase):
    def setUp(self):
        # Isolate this legacy unit test from the production study launcher.
        from tests.study_fixtures import archived_functions, SCALE

        archived_functions(self, SCALE)

    def test_source_counts_include_missing_answers(self):
        cases = [
            {"imdb/1": ("good", "P"), "yelp/9": ("bad", "N")},
            {"imdb/7": ("poor", "N"), "yelp/5": ("great", "P")},
        ]
        self.assertEqual(
            scale.scores_by_source(cases, ["PN", "?N"]),
            {"imdb": (1, 2), "yelp": (1, 2)},
        )
        with self.assertRaises(ValueError):
            scale.scores_by_source(cases, ["PN", "N"])

    def test_strict_labels(self):
        self.assertEqual(scale.labels("2 N\n1 P\n2 P\n3 neutral\n5 n\n6 P", 5), "P???N")
        self.assertEqual(scale.labels("1 P.\n2: N\n3 P because...", 3), "???")

    def test_batch_resampling(self):
        self.assertEqual(scale.paired([24] * 4, [18] * 4), (25, 25, 25))
        self.assertEqual(scale.paired([12, 0], [0, 12]), (0, -50, 50))
        with self.assertRaises(ValueError):
            scale.paired([1], [])

    def test_split_preserves_order_and_hides_key(self):
        def fake_call(model, texts):
            return dict(text="\n".join(f"{i} {t}" for i, t in enumerate(texts, 1)))

        texts = list("NNPPNPPPPNNNNNPPPPPPNNNN")
        with (
            tempfile.TemporaryDirectory() as tmp,
            scale.Client(tmp) as client,
            patch.object(scale, "call", side_effect=fake_call) as invoke,
        ):
            result = scale.trial(client, "split", texts)
        self.assertCountEqual(
            [c.args[1] for c in invoke.call_args_list], [texts[i : i + 8] for i in (0, 8, 16)]
        )
        self.assertEqual(
            "".join(scale.labels(c["text"], 8) for c in result["calls"]), "".join(texts)
        )
        self.assertIn("1 Like it!\n2 Poor.", scale.prompt(["Like it!", "Poor."]))

    def test_checked_in_predictions_are_matched(self):
        path = Path(__file__).resolve().parents[1] / "docs/assets/scale.jsonl"
        records = list(map(json.loads, path.read_text().splitlines()))
        cases = [r["ids"] for r in records if r["arm"] == "large"]
        self.assertEqual(len(cases), scale.BATCHES)
        self.assertEqual(len({key for case in cases for key in case}), scale.WIDTH * scale.BATCHES)
        output = scale.replay(cases, records)
        self.assertEqual(set(output), set(scale.ARMS))
        for invalid in (
            records[:-1],
            records + records[:1],
            [{**records[0], "ids": []}, *records[1:]],
        ):
            with self.assertRaises(ValueError):
                scale.replay(cases, invalid)

    def test_archive_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp, "reviews.zip")
            bad.write_bytes(b"stale")
            with self.assertRaisesRegex(ValueError, "UCI"):
                scale.batches(bad)

    def test_redaction_cannot_change_scoring(self):
        cases = [{"a": ("great", "P")}]
        response = {
            "text": "1 [review omitted] P",
            "original_sha256": hashlib.sha256(b"1 great P").hexdigest(),
        }
        rows = [dict(batch=0, calls=[response])]
        with patch("builtins.print"):
            scale.check_omissions(cases, rows)
        response["text"] = "1 [review omitted] N"
        with self.assertRaisesRegex(ValueError, "changed"):
            scale.check_omissions(cases, rows)

    def test_disagreement_escalates_unknown_and_unmatched_labels(self):
        self.assertEqual(scale.disagreements("PNN??P", "PPN?P?"), [1, 3, 4, 5])
        texts = ["slow", "fine", "awesome"]
        with patch.object(scale, "call", return_value={"text": "1 P"}) as call:
            scale.route_reviews(texts, dict(small="NPP", split="NPP"))
            call.assert_not_called()
            result = scale.route_reviews(texts, dict(small="NNP", split="NPP"))
            call.assert_called_once_with(scale.LARGE, ["fine"])
            self.assertEqual(result["indices"], [1])

    def test_held_out_escalation_never_borrows_baseline(self):
        root = Path(__file__).resolve().parents[1] / "docs/assets"
        records = list(map(json.loads, (root / "escalation.jsonl").read_text().splitlines()))
        primary = list(map(json.loads, (root / "scale.jsonl").read_text().splitlines()))
        ids = {key for r in primary for key in r["ids"]}
        cases = [r["ids"] for r in records if r["arm"] == "large"]
        self.assertEqual(len(cases), scale.BATCHES)
        self.assertTrue(ids.isdisjoint(key for batch in cases for key in batch))
        result = scale.replay(cases, records, held_out=True)
        for record in records:
            if record["arm"] == "large":
                record["calls"][0]["text"] = ""
        replay = scale.replay(cases, records, held_out=True)
        self.assertNotEqual(replay["large"], result["large"])
        self.assertEqual(replay["hybrid"], result["hybrid"])
        next(r for r in records if "escalation" in r)["escalation"]["indices"].append(99)
        with self.assertRaisesRegex(ValueError, "disagreements"):
            scale.replay(cases, records, held_out=True)
