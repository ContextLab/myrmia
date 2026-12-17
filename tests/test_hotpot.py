"""Exercise scoring and the actual reader handoff with an offline chat double."""

import json
from pathlib import Path
import tempfile
import unittest
from myrmia import Client, WorkerResult
from benchmarks.hotpot import audit, predict, rescore, score

ROW = {"answer": "The harbor", "supporting_facts": {"title": ["A", "F"], "sent_id": [0, 1]}}
CONTEXT = {"title": list("ABCDEFGHIJ"), "sentences": [["entry", "detail"]] * 10}


class Hotpot(unittest.TestCase):
    def setUp(self):
        # Isolate this legacy unit test from the production study launcher.
        from tests.study_fixtures import archived_functions, HOTPOT

        archived_functions(self, HOTPOT)

    def test_rescore_checks_predictions_and_ignores_failed_reader(self):
        direct = dict(
            id="q",
            mode="direct",
            model="m",
            scores={"em": 0},
            calls=[dict(role="answer", error="", text="Harbor | A0,F1")],
        )
        split = dict(
            direct,
            mode="readers",
            calls=[
                dict(role="first", error="length", text="A0"),
                dict(role="second", error="", text="F1"),
                *direct["calls"],
            ],
        )
        cases = {"q": dict(ROW, context=CONTEXT)}
        rescore(cases, [direct, split])
        self.assertEqual(direct["scores"]["joint_em"], 1)
        self.assertEqual(split["audit"]["retained"], 1)
        self.assertEqual(split["audit"]["strict_joint_em"], 0)
        for broken in (
            [direct],
            [direct, direct, split],
            [dict(direct, answer="changed"), split],
            [direct, dict(split, calls=split["calls"][1:])],
        ):
            with self.assertRaises(ValueError):
                rescore(cases, broken)

    def test_saved_runs_match_same_questions_and_include_failures(self):
        root = Path(__file__).resolve().parents[1] / "docs/assets"
        samples = []
        for model, errors in (("llama3", 1), ("qwen35", 20)):
            rows = list(map(json.loads, (root / f"hotpot-{model}.jsonl").read_text().splitlines()))
            pair_ids = {r["id"] for r in rows if r["mode"] == "direct"}
            self.assertEqual(len(rows), 128)
            self.assertEqual(len(pair_ids), 64)
            self.assertEqual(pair_ids, {r["id"] for r in rows if r["mode"] == "readers"})
            self.assertEqual(sum(bool(c["error"]) for r in rows for c in r["calls"]), errors)
            samples.append(pair_ids)
        self.assertEqual(*samples)

    def test_scoring(self):
        facts = [["F", 1], ["A", 0]]
        self.assertEqual(score(ROW, "Harbor!", facts)["joint_em"], 1)
        partial = score(ROW, "blue harbor", facts[:1])
        self.assertAlmostEqual(partial["joint_f1"], 0.5)
        self.assertEqual(partial["joint_em"], 0)
        self.assertEqual(score(dict(ROW, answer="yes"), "yes indeed", facts)["f1"], 0)

    def test_guessed_citations_do_not_pass_visibility_audit(self):
        record = dict(
            mode="readers",
            answer="harbor",
            sources=[["A", 0], ["F", 1]],
            calls=[dict(role="first", text="A0,F1"), dict(role="second", text="NONE")],
        )
        report = audit(dict(ROW, context=CONTEXT), record)
        self.assertEqual(report["unseen"], 1)
        self.assertEqual(report["retained"], 1)
        self.assertEqual(report["strict_joint_em"], 0)

    def test_owner_receives_only_selected_ids(self):
        calls = []

        class Model:
            def run(self, request):
                calls.append(request.prompt)
                if "Select up to" in request.prompt:
                    return WorkerResult(True, "A0,F1,Z4")
                return WorkerResult(True, "harbor | A0,F1")

        with tempfile.TemporaryDirectory() as tmp, Client(tmp) as client:
            response = predict(client, Model(), "Where?", CONTEXT, "readers")
        self.assertEqual(len(calls), 3)
        self.assertIn("[F1]", calls[-1])
        self.assertNotIn("[B0]", calls[-1])
        self.assertEqual(score(ROW, response["answer"], response["sources"])["joint_em"], 1)
