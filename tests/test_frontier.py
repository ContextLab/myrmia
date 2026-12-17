"""Regression tests for the paired decision, held-out replay and offline estimates."""

import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from benchmarks import compute, confirm, evidence_gate, flash, frontier, prefilter
from benchmarks.estimate import Scenario
from myrmia import ConfidenceGate, DelegationPolicy

ASSETS = Path(__file__).resolve().parents[1] / "docs/assets"


def row(dataset="arc", small="A", score=0.9, second="D", large="B"):
    return dict(
        dataset=dataset,
        options=4,
        gold=0,
        small=dict(text=small, score=score, tokens_in=13, tokens_out=1),
        rotated=dict(text=second, score=0.9, tokens_in=15, tokens_out=1),
        large=dict(text=large, score=1.0, tokens_in=17, tokens_out=1),
    )


class Delegation(unittest.TestCase):
    def setUp(self):
        # Isolate this legacy unit test from the production study launcher.
        from tests.study_fixtures import archived_functions, FRONTIER

        archived_functions(self, FRONTIER)

    def test_only_losses_count_and_ties_are_indivisible(self):
        cases = [(0.9, True, False), (0.8, False, True), (0.8, False, True), (0.5, True, True)]
        policy = DelegationPolicy.fit(cases, max_loss=0.25)
        self.assertEqual(policy.gate.cutoff, 0.9)
        self.assertEqual(DelegationPolicy.fit(cases, max_loss=0.5).gate.cutoff, 0.5)
        self.assertIsNone(DelegationPolicy.fit([(0.5, False, True)]).gate.cutoff)
        with self.assertRaises(ValueError):
            DelegationPolicy.fit([])
        with self.assertRaises(ValueError):
            DelegationPolicy.fit(cases, max_loss=-1)

    def test_lazy_fallback(self):
        policy = DelegationPolicy(ConfidenceGate(0.7))
        worker = Mock(return_value="B")
        self.assertEqual(policy.resolve("A", 0.7, worker), "A")
        worker.assert_not_called()
        for value, score in [(" ", 1), ("A", None), ("A", float("nan")), ("A", 0.6)]:
            self.assertEqual(policy.resolve(value, score, worker), "B")
        self.assertEqual(worker.call_count, 4)

    def test_no_gold_or_big_model_leakage(self):
        rows = [row("arc"), row("book"), row("cs")]
        policy = frontier.calibrate(rows, "arc", "single", 0)
        score = frontier.confidence(rows[0], "double")
        rows[0]["gold"] = 1
        rows[0]["large"]["text"] = "A"
        self.assertEqual(frontier.confidence(rows[0], "double"), score)
        self.assertEqual(policy, frontier.calibrate(rows, "arc", "single", 0))
        self.assertEqual(score, 0.9)

    def test_reorder_and_conditional_tokens(self):
        prompt, order = frontier.prompt("?", ["first", "second", "third", "fourth"], True)
        self.assertIn("D. first", prompt)
        self.assertEqual(order, [1, 2, 3, 0])
        rows = [row(), row(score=0.3), row(second="C"), row(small="I")]
        out = frontier.result(rows, "double", ConfidenceGate(0.8))
        self.assertEqual(out["small"], [6, 82, 6])
        self.assertEqual(out["large"], [3, 51, 3])
        self.assertEqual(out["correct"], 1)
        self.assertEqual(out["wins"], 1)
        self.assertEqual(out["losses"], 0)
        self.assertEqual(out["random_correct"], 0.75)
        self.assertIsNone(frontier.confidence(row(second="A"), "double"))
        self.assertIsNone(frontier.confidence(row(small="E"), "single"))

    def test_early_exit_does_not_inspect_unrequested_calls(self):
        item = row(score=0.05)
        for key in ("gold", "large", "rotated"):
            del item[key]
        self.assertEqual(frontier.select(item, "double", ConfidenceGate(0.6)), ("small", "large"))
        item["small"]["score"] = 0.8
        self.assertEqual(frontier.select(item, "single", ConfidenceGate(0.6)), ("small",))

    def test_token_integrity(self):
        record = dict(row()["small"], model=frontier.ARMS["small"], arm="small", finish="length")
        frontier.validate(record, "small")
        for key, val in (
            ("model", "other"),
            ("score", 1.5),
            ("score", float("nan")),
            ("tokens_in", -1),
            ("tokens_out", 0),
        ):
            with self.assertRaises(ValueError):
                frontier.validate({**record, key: val}, "small")

    def test_offline_budget_uses_shared_baselines(self):
        plan = Scenario(768, 200, 128)
        self.assertAlmostEqual(plan.all_models(), 12.5411328, places=4)
        costs = plan.estimate("sonnet-5.5", "opus-5.5", referrals=0)
        self.assertAlmostEqual(costs["deployment"], costs["baseline"])
        self.assertAlmostEqual(costs["benchmark"], 2 * costs["baseline"])
        with self.assertRaises(ValueError):
            Scenario(100, 100001, 1)
        with self.assertRaises(ValueError):
            plan.estimate("haiku-5.5", "opus-5.5", referrals=2)

    def test_span_heuristic_is_conservative(self):
        context = dict(title=["a", "b"], sentences=[["An early example."], ["A word."]])
        item = dict(answer="early", sources=[["a", 0], ["b", 0]])
        self.assertTrue(evidence_gate.span_match(item, context))
        for answer in ("ear", "yes", "", "no"):
            self.assertFalse(evidence_gate.span_match(dict(item, answer=answer), context))
        for sources in ([["a", 0]], [["a", 0], ["b", 2]]):
            self.assertFalse(evidence_gate.span_match(dict(item, sources=sources), context))

    def test_no_pooling_across_review_batches(self):
        groups = [{"x": ("a", "N")}, {"y": ("b", "P")}]
        requests = [dict(ids=list(batch), indices=[0]) for batch in groups]
        self.assertEqual(
            list(prefilter.pending(groups, requests)), [(["x"], ["a"]), (["y"], ["b"])]
        )

    def test_rebuild_chart_from_download(self):
        rows = list(map(json.loads, (ASSETS / "frontier.jsonl").read_text().splitlines()))
        with patch("urllib.request.urlopen", side_effect=AssertionError("network")):
            self.assertEqual(
                frontier.report(rows), json.loads((ASSETS / "frontier.json").read_text())
            )
        with self.assertRaises(ValueError):
            frontier.report(rows[:-1])
        with self.assertRaises(ValueError):
            frontier.report([rows[1], *rows[1:]])

    def test_compute_replay(self):
        rows = compute.read(ASSETS / "frontier.jsonl")
        calls = compute.read(ASSETS / "compute.jsonl")
        with patch("urllib.request.urlopen", side_effect=AssertionError("network")):
            data = compute.report(rows, calls)
        self.assertEqual(
            compute.chart(rows, calls), json.loads((ASSETS / "timing.json").read_text())
        )
        self.assertEqual(data["quiz"]["large"]["calls"], 96)
        self.assertEqual(data["quiz"]["single 2.0%"]["calls"], 153)
        self.assertEqual(data["reviews"]["confidence"]["calls"], 48)
        self.assertAlmostEqual(data["quiz"]["large"]["wall"], 79.182331168)
        self.assertAlmostEqual(data["quiz"]["double 1.0%"]["wall"], 60.932062873)
        for invalid in [
            calls[1:],
            calls + calls[:1],
            [dict(calls[0], wall=-1), *calls[1:]],
            [dict(calls[0], model="other"), *calls[1:]],
        ]:
            with self.assertRaises(ValueError):
                compute.index(rows, invalid)

    def test_retimed_call_lengths_match_originals(self):
        rows = compute.read(ASSETS / "frontier.jsonl")
        timings = compute.index(rows, compute.read(ASSETS / "compute.jsonl"))
        originals = {
            (r["dataset"], r["id"], arm): r[arm]
            for r in rows[:: compute.STRIDE]
            for arm in frontier.ARMS
        }
        small = compute.read(ASSETS / "router-small.jsonl")[-24:]
        large = compute.read(ASSETS / "router-large.jsonl")
        classifier = compute.read(ASSETS / "prefilter.jsonl")
        for i, (first, fallback, specialist) in enumerate(
            zip(small, large, classifier, strict=True)
        ):
            originals["reviews", i, "small"] = first["small"]
            originals["reviews", i, "large"] = fallback["large"]
            originals["reviews", i, "confidence"] = fallback["confidence"]["call"]
            originals["reviews", i, "classifier"] = specialist
        self.assertEqual(timings.keys(), originals.keys())
        for key, record in originals.items():
            self.assertEqual(timings[key]["prompt_eval_count"], record["tokens_in"], key)
            self.assertEqual(timings[key]["eval_count"], record["tokens_out"], key)

    def test_flash_stops_after_first_accepted_choice(self):
        gates = {"small": ConfidenceGate(0.8), "flash": ConfidenceGate(0.9)}
        item = row()
        self.assertEqual(flash.select(item, gates), ("small",))
        item["small"]["score"] = None
        item["flash"] = dict(text="A", score=0.92)
        self.assertEqual(flash.select(item, gates), ("small", "flash"))
        item["flash"]["score"] = 0.7
        self.assertEqual(flash.select(item, gates), ("small", "flash", "large"))
        self.assertEqual(flash.select(item, {"flash": gates["flash"]}), ("flash", "large"))

    def test_flash_records(self):
        rows = compute.read(ASSETS / "frontier.jsonl")
        calls = compute.read(ASSETS / "flash.jsonl")
        with patch("urllib.request.urlopen", side_effect=AssertionError("network")):
            comparisons = list(flash.report(rows, calls, compute.read(ASSETS / "compute.jsonl")))
        self.assertEqual(comparisons[0]["referrals"], 0)
        one = next(c for c in comparisons if not c["llama_first"] and c["loss"] == 0.01)
        self.assertEqual((one["correct"], one["referrals"], one["tokens"]), (714, 133, 86228))
        self.assertEqual((one["timed_n"], one["timed_calls"]["large"]), (96, 14))
        self.assertAlmostEqual(one["seconds"], 44.467)
        paired = list(flash.pair(rows, calls))
        for dataset, cutoff in confirm.CUTOFF.items():
            self.assertEqual(flash.fit(paired, dataset, 0.01, False)["flash"].cutoff, cutoff)
        self.assertGreater(comparisons[1]["referrals"], comparisons[-1]["referrals"])
        for bad in [
            dict(calls[0], id="bad"),
            dict(calls[0], probabilities={"A": 1}),
            dict(calls[0], wall=-1),
            dict(calls[0], tokens_in=float("nan")),
        ]:
            with self.assertRaises(ValueError):
                list(flash.pair(rows[:1], [bad]))

    def test_fresh_confirmation(self):
        rows = compute.read(ASSETS / "confirm.jsonl")
        previous = compute.read(ASSETS / "frontier.jsonl")
        result = confirm.report(rows, previous)
        self.assertEqual(result["correct"], dict(flash=85, large=86, routed=86))
        self.assertEqual((result["referrals"], result["saving"]), (19, 39.3))
        self.assertEqual(
            result["correct"]["routed"] - result["correct"]["large"],
            result["wins"] - result["losses"],
        )
        for invalid in [
            rows[:-1],
            [rows[1], *rows[1:]],
            [dict(rows[0], id=previous[0]["id"]), *rows[1:]],
        ]:
            with self.assertRaises(ValueError):
                confirm.report(invalid, previous)


class PaidComparison(unittest.TestCase):
    def setUp(self):
        # Isolate this legacy unit test from the production study launcher.
        from tests.study_fixtures import archived_functions, FRONTIER

        archived_functions(self, FRONTIER)

    def test_replay_paid_credits_and_unseen_answers(self):
        from benchmarks import pilot

        report = pilot.chart(ASSETS)
        repeat = pilot.summarize(compute.read(ASSETS / "repeat.jsonl"))
        self.assertEqual([r["correct"] for r in repeat.values()], [87, 89, 90])
        self.assertEqual(repeat["mixed"]["calls"], 40)
        self.assertAlmostEqual(repeat["mixed"]["usd"], 0.0092891)
        quiz = sum(
            pilot.summarize(compute.read(ASSETS / (name + ".jsonl")))["paid"]["usd"]
            for name in ("pilot", "repeat")
        )
        self.assertAlmostEqual(quiz + sum(r["usd"] for r in report["books"]), 0.4267229)
        self.assertEqual([b["correct"] for b in report["books"]], [10, 13, 16, 16, 16])
        self.assertEqual(sum(r["server"] for r in report["pilot"]), 82)

    def test_reject_corrupt_usage_and_mismatched_calls(self):
        from benchmarks import pilot

        row = compute.read(ASSETS / "repeat.jsonl")[0]
        for change in (
            dict(id="wrong"),
            dict(tokens_out=-1),
            dict(seconds=float("nan")),
            dict(finish="length"),
        ):
            with self.assertRaises(ValueError):
                list(pilot.pair([row], [dict(row["kimi"], **change)]))
        books = compute.read(ASSETS / "haystack.jsonl")
        books[-1]["tokens_in"] = -1
        with self.assertRaises(ValueError):
            list(pilot.book_scores(books))
