"""Local regression checks. No inference, installation, or held-out panel access."""

from pathlib import Path
import os
import unittest
from unittest.mock import patch

from benchmarks.hard_cases import cases
from benchmarks.hard_reader import inputs, score
from benchmarks.hard_math import GOALS
from myrmia import evidence, inquiry, mathematics as math, scratch


class HardChecks(unittest.TestCase):
    def test_bridge_no_instruction_leak(self):
        texts = ["The artisan's songs won the prize.", "The use of songs at the fair was common."]
        q = "Use this evidence.\nQuestion: Who wrote these songs?"
        self.assertEqual(evidence.topic(q), "Who wrote these songs?")
        self.assertEqual(evidence.bridge(q, [0, 1], [0], texts.__getitem__, named_links=True), [0])
        self.assertEqual(evidence.bridge(q, [0, 1], [0], texts.__getitem__), [0, 1])

    def test_named_paths_are_unique(self):
        records = {
            0: "Anna Morgan wrote White Stone.",
            1: "White Stone featured Leo Walker.",
            2: "Leo Walker lived in Oslo.",
        }

        def connected(used):
            inquiry.dependencies(
                "Did Anna Morgan write a film with an actor who lived abroad?", records, used
            )
            return used

        self.assertEqual(connected({0, 2}), {0, 1, 2})
        records[3] = "White Stone is a short film by Leo Walker."
        self.assertEqual(connected({2}), {2})
        self.assertNotIn("alex robbins", inquiry.names("Alex\nRobbins"))

    def test_extra_mention_is_not_a_required_bridge(self):
        case = next(iter(cases()))
        lines = case["support"] + [[5, 0]]
        passages = {i: case["documents"][a].splitlines()[b] for i, (a, b) in enumerate(lines)}
        chosen = {0, 1, 2}
        inquiry.dependencies(case["question"], passages, chosen)
        self.assertEqual(chosen, {0, 1, 2})
        chosen = {0, 2}
        inquiry.dependencies(case["question"], passages, chosen)
        self.assertEqual(chosen, {0, 1, 2})  # the cited anchor takes priority

    def test_whole_material_requires_different_values(self):
        from myrmia.relations import proposals

        for verb, sign in [
            ("is made of", 1),
            ("is not composed of", -1),
            ("does not consist of", -1),
        ]:
            text = f"The entire rope {verb} River Blue cotton."
            self.assertIn(
                ("The entire rope", "composition", "River Blue cotton", sign, ""),
                list(proposals(text, composition=True)),
            )
        self.assertTrue(
            inquiry.exclusive_values("the whole rope", "River Blue cotton", "Creek Red cotton")
        )
        self.assertFalse(
            inquiry.exclusive_values(
                "the entire rope",
                "River Blue cotton, Creek Red cotton and wool",
                "Creek Red cotton, River Blue cotton and wool",
            )
        )
        self.assertFalse(
            inquiry.exclusive_values(
                "the whole rope", "wool from Blue Farm", "wool, confirmed by Sarah Long"
            )
        )

    def test_local_claim_and_plan(self):
        cfg = {"revision": 18, "format": "answer", "context": 1024}
        self.assertNotEqual(
            evidence.action_for("judge", cfg), evidence.action_for("judge", cfg, local=True)
        )
        self.assertNotIn("wrong guess", evidence.draft(cfg, "wrong guess"))
        q = {"role": "plan", "grammar": scratch.LINK_PLAN[1]}
        for reply in ["NONE", "Look up Prize -> winner -> author", "ASK birth date"]:
            scratch.validate(q, reply)
        for reply in ["Look up winner", "Answer is Eva", "Look up winner -> " + "x" * 33]:
            with self.assertRaises(ValueError):
                scratch.validate(q, reply)
        evidence.validate_reply({"role": "answer", "sources": [1]}, "12:30 | A")
        q = {"role": "plan", "grammar": scratch.ROUTED_PLAN[1]}
        for reply in ("ASK What year?", "Look up contest -> date", "FIND 1992", "NONE"):
            scratch.validate(q, reply)
        for reply in ("ASK → festival → property", "ASK festival -> winner?", "ASK data"):
            with self.assertRaises(ValueError):
                scratch.validate(q, reply)

    def test_negative_controls(self):
        from benchmarks.hard_reader import lines

        for span in (dict(file=0, start=0, end=1.5), dict(file=False, start=0, end=True)):
            with self.assertRaises(ValueError):
                lines([("0.txt", "X\n\nY")], [span])
        with patch.object(Path, "open", side_effect=AssertionError):
            data = list(inputs(["weave"]))
        self.assertEqual(len(data), len(list(cases())))
        for name, files, _, case in data:
            self.assertFalse(
                score(case, files, dict(status="paused", answer=None, spans=[], diagnostic=None))[
                    "passed"
                ]
            )
            if name == "weave_missing":
                end = len(files[0][1].split("\n\n")[0].encode())
                record = dict(
                    status="unresolved", answer=None, spans=[], diagnostic={"code": "insufficient"}
                )
                self.assertTrue(score(case, files, record)["passed"])
                record["spans"] = [dict(file=0, start=0, end=end)]
                self.assertFalse(score(case, files, record)["passed"])
            if name == "weave_disputed":
                spans = []
                for i, j in case["support"]:
                    chunks = files[i][1].split("\n\n")
                    start = sum(len(t.encode()) + 2 for t in chunks[:j])
                    spans.append(dict(file=i, start=start, end=start + len(chunks[j].encode())))
                disputed = dict(
                    status="unresolved", answer=None, spans=spans, diagnostic={"code": "disputed"}
                )
                self.assertTrue(score(case, files, disputed)["passed"])
                with self.assertRaises(ValueError):
                    score(case, files, dict(disputed, spans=[dict(file=0, start=0, end=0)]))
                self.assertFalse(
                    score(
                        case,
                        files,
                        dict(
                            status="unresolved",
                            answer=None,
                            spans=[],
                            diagnostic={"code": "disputed"},
                        ),
                    )["passed"]
                )

    def test_lean_grammar(self):
        math.validate_composition(GOALS["tri"], "induction n <;> simp_all [tri] <;> omega")
        for bad in ("induction z", "exact h0", "simp [tri, tri, tri, tri, tri]"):
            with self.assertRaises(ValueError):
                math.validate_composition(GOALS["tri"], bad)
        for bad in (
            "sorry",
            "admit",
            "exact False.elim",
            "native_decide",
            "omega\naxiom bug : False",
            "simp [bad]",
        ):
            with self.assertRaises(ValueError):
                math.tactic(bad)
        for bad in (
            "n = n := by sorry",
            "n = n\n#eval 2",
            "x ≤ x --",
            "tri a = oddSum a;",
            "n < n ∨ True",
        ):
            with self.assertRaises(ValueError):
                math.Goal(bad).declaration()
        self.assertTrue(math.grammar(math.strategies(math.Goal("b ≤ c", ("a ≤ tri n",)))))
        self.assertEqual(math.natural("n + 1000000 ≤ m"), {"m", "n"})

    def test_detached_turn_bounds(self):
        from benchmarks.check_math import Replay
        from myrmia.delivery import digest, canonical

        prompt = dict(slot=0, seq=1, text="q", grammar="g", limit=4)
        for changes in (
            dict(generated=0),
            dict(generated=5),
            dict(slot=2),
            dict(tokens=[]),
            dict(prefill=True),
            dict(slot=0),
        ):
            reader = Replay.__new__(Replay)
            reader.backend = "fixture"
            reader.pos = 0
            proof = dict(backend=reader.backend, epoch="1", slot=0, generated=2, tokens=[1])
            proof.update(changes)
            proof.update(
                request=digest(canonical(prompt)),
                output=digest(b"omega"),
                prefill=changes.get("prefill", len(proof["tokens"])),
            )
            proof["observed"] = proof["submitted"] = digest(canonical(proof["tokens"]))
            request = dict(prompt, slot=False) if changes == {"slot": 0} else prompt
            reader.turns = [dict(request=request, receipt=proof, reply="omega")]
            with self.assertRaises(ValueError):
                reader.generate("q", "g", 4)

    def test_backtracking(self):
        class Fake(math.Writer):
            def __init__(self):
                self.kernel = self

            def generate(self, text, grammar, limit):
                import json

                return json.loads(grammar[9:].split(" | ")[0])

            def verify(self, goal, script):
                return script == "apply Nat.le_trans h1\n  exact h2", ""

        code, history = Fake().transitivity(math.Goal("a ≤ d", ("a ≤ b", "a ≤ c", "c ≤ d")))
        self.assertEqual(len(history), 3)
        self.assertIn("apply Nat.le_trans h1", code)
        self.assertNotIn("apply Nat.le_trans h0", code)

    @unittest.skipUnless(os.getenv("MYRMIA_TEST_LEAN"), "Opt in to local Lean only")
    def test_kernel_rejects_changed_claim(self):
        kernel = math.Kernel(install=False)
        self.assertTrue(kernel.verify(GOALS["linear"], "omega")[0])
        bad = math.Goal("2 * a + 4 ≤ c", GOALS["linear"].premises)
        self.assertFalse(kernel.verify(bad, "omega")[0])
        self.assertFalse(kernel.verify(GOALS["false"], "rfl")[0])
