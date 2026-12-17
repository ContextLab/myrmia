"""Synthetic profiles only. No study generator, target calls or fitted model."""

from dataclasses import replace, fields
from hashlib import sha256
import unittest

from benchmarks import task_projections as oracle
from benchmarks.task_assessment import upper
from myrmia import task_ability as ability


def key(s):
    return sha256(str(s).encode()).hexdigest()


def profile(**changes):
    p = ability.Profile(
        *(key(n) for n in range(6)),
        operator="atom",
        language="en",
        difficulty=2,
        depth=1,
        choices=4,
        context=1024,
        reserve=48,
        load=512,
    )
    return replace(p, **changes)


def target(p, name="local"):
    return ability.Demand(key(name), 1, 128, p.identity)


def cohorts(p):
    def trial(n):
        return ability.Trial(p.identity, key(n), "right", ("right",))

    return tuple(trial(n) for n in range(300)), tuple(trial(n) for n in range(300, 600))


def controls(p, wrong=False):
    return tuple(
        ability.Control(key("local"), p.identity, key(("probe", i)), v, "wrong" if wrong else v)
        for i, v in enumerate(("A", "NONE", "ABSTAIN"))
    )


class Ability(unittest.TestCase):
    def test_earned_only_on_disjoint_controls_with_exact_profile(self):
        p = profile()
        a, b = cohorts(p)
        receipt = ability.measure(p, a, b)
        self.assertEqual(receipt.evaluation.answered, 300)
        self.assertAlmostEqual(receipt.upper, upper(0, 300))
        self.assertEqual(ability.assess(target(p), p, controls(p), receipt).upper, receipt.upper)
        self.assertIsNone(ability.assess(target(p), p, controls(p)).upper)
        for f in fields(p):
            x = getattr(p, f.name)
            y = (
                x + 1
                if type(x) is int
                else "join"
                if f.name == "operator"
                else "es"
                if f.name == "language"
                else key("new")
            )
            alt = replace(p, **{f.name: y})
            self.assertIsNone(ability.assess(target(alt), alt, controls(alt), receipt).upper)
            with self.assertRaises(ValueError):
                ability.assess(target(alt), alt, controls(p), receipt)
        for aa, bb in (
            (a[:-1], b),
            (a, b[::-1] + b[:1]),
            (a, a),
            (a, b[:-1] + b[:1]),
            (a, b[:-1] + (replace(b[-1], profile=key(7)),)),
        ):
            with self.assertRaises(ValueError):
                ability.measure(p, aa, bb)

    def test_wrong_veto_and_abstention(self):
        p = profile()
        a, b = cohorts(p)
        good = ability.measure(p, a, b)
        bad = ability.assess(target(p), p, controls(p, True), good)
        self.assertIsNone(bad.upper)
        self.assertFalse(bad.passed)
        for q in (
            controls(p)[:2],
            controls(p)[:1] * 3,
            tuple(replace(x, expected="A") for x in controls(p)),
        ):
            with self.assertRaises(ValueError):
                ability.assess(target(p), p, q, good)
        for raw in [("wrong",), (None,), ("",), ("wrong", "right")]:
            trial = replace(b[0], raw=raw)
            if len(raw) > 1:
                with self.assertRaises(ValueError):
                    ability.measure(p, a, (trial, *b[1:]))
                continue
            bad = ability.measure(p, a, (trial, *b[1:]))
            self.assertEqual(bad.evaluation.errors, 1)
            self.assertIsNone(bad.upper)
            self.assertIsNone(ability.measure(p, (trial, *a[1:]), a[:1] + b[1:]).upper)
        one = replace(b[0], raw=("ABSTAIN",))
        two = replace(b[1], raw=())
        score = ability.measure(p, a, (one, *b[1:]))
        self.assertAlmostEqual(score.upper, upper(0, 299))
        missing = ability.measure(p, a, (one, two, *b[2:]))
        self.assertIsNone(missing.upper)
        self.assertEqual((missing.evaluation.abstained, missing.evaluation.unrouted), (1, 1))
        self.assertNotEqual(good.identity, missing.identity)

    def test_mutated_record_cannot_transfer(self):
        p = profile()
        a, b = cohorts(p)
        bad = replace(b[0], raw=("wrong",))
        receipt = ability.measure(p, a, (bad, *b[1:]))
        for forged in (
            replace(receipt, evaluation=receipt.calibration),
            replace(receipt, profile=key(88)),
            replace(receipt, identity=key(0)),
        ):
            with self.assertRaises(ValueError):
                ability.assess(target(p), p, controls(p), forged)

    def test_cost_and_complexity_are_independent(self):
        for context in (512, 1024, 4096):
            p = profile(context=context, load=context - 56)
            for level in (2, 3):
                for price in (context - 56, context - 55):
                    for known in (True, False):
                        sample = oracle.Fit(level, p.difficulty, price, context, p.reserve, known)
                        oracle.route(sample, ability.split(p, level, price, covered=known))
        for changes in (
            {"context": True},
            {"difficulty": 0},
            {"reserve": 0},
            {"load": 9999},
            {"model": "X"},
            {"operator": " "},
            {"depth": True},
            {"choices": -1},
        ):
            with self.assertRaises(ValueError):
                profile(**changes)

    def test_only_first_prediction_earns_credit(self):
        p = profile()
        approved = ability.assess(target(p), p, controls(p))
        rejected = ability.assess(target(p), p, controls(p, True))
        for vote in ("wrong", None, "ABSTAIN"):
            corrected = ability.resolve(target(p), approved, (vote,), "right")
            self.assertEqual(corrected.value, "right")
            self.assertEqual(corrected.origin, "tool")
            self.assertIsNone(corrected.upper)
            self.assertEqual(corrected.raw, (vote,))
            self.assertEqual(
                ability.resolve(target(p), approved, (vote,), None).origin, "unresolved"
            )
        with self.assertRaises(ValueError):
            ability.resolve(target(p), approved, ("wrong", "right"), "right")
        with self.assertRaises(ValueError):
            ability.resolve(target(p), rejected, ("right",), "right")
        self.assertEqual(ability.resolve(target(p), rejected, (), "right").origin, "tool")
        checked = ability.resolve(target(p), approved, ("right",), "right")
        self.assertEqual(checked.origin, "checked-worker")
        self.assertIsNone(checked.upper)
        self.assertEqual(
            ability.resolve(target(p), approved, ("right",), None).origin, "unresolved"
        )

    def test_cannot_replace_probe_result_or_attach_unearned_bound(self):
        p = profile()
        a, b = cohorts(p)
        good = ability.assess(target(p), p, controls(p), ability.measure(p, a, b))
        bad = ability.assess(target(p), p, controls(p, True))
        for forged in [
            replace(bad, passed=True),
            replace(good, upper=0.00001),
            replace(good, profile=key(42)),
            replace(good, receipt=None),
        ]:
            with self.assertRaises(ValueError):
                ability.resolve(target(p), forged, ("right",), "right")
        credited = ability.resolve(target(p), good, ("right",), "right")
        self.assertEqual(credited.upper, good.upper)
        self.assertIsNone(ability.resolve(target(p), good, ("wrong",), "right").upper)
        self.assertIsNone(ability.resolve(target(p), good, ("right",), None).upper)
        with self.assertRaises(ValueError):
            ability.resolve(target(p, "other"), good, ("right",), "right")
        with self.assertRaises(ValueError):
            ability.assess(
                target(p), p, (replace(controls(p)[0], prompt=key("local")), *controls(p)[1:])
            )

    def test_malformed_json_text_is_wrong(self):
        p = profile()
        a, b = cohorts(p)
        invalid = replace(b[0], raw=("\ud800",))
        self.assertEqual(ability.measure(p, a, (invalid, *b[1:])).evaluation.errors, 1)
        local = controls(p)
        voted = replace(local[0], prediction="\ud800")
        veto = ability.assess(target(p), p, (voted, *local[1:]))
        self.assertFalse(veto.passed)
        self.assertEqual(ability.resolve(target(p), veto, (), "right").origin, "tool")
        good = ability.assess(target(p), p, local)
        bad = ability.resolve(target(p), good, ("\ud800",), "right")
        self.assertEqual(bad.origin, "tool")
        self.assertEqual(bad.raw, (None,))

    def test_load_and_capacity(self):
        p = profile()
        cost = p.load + 1
        oracle.route(
            oracle.Fit(p.difficulty, p.difficulty, cost, p.context, p.reserve, True),
            ability.split(p, p.difficulty, cost, covered=True),
        )
        receipt = ability.measure(p, *cohorts(p))
        tested = ability.Demand(key("local"), p.difficulty, p.load, p.identity)
        actual = replace(tested, prompt=cost)
        self.assertIsNone(ability.assess(actual, p, controls(p), receipt).upper)
        ok = ability.assess(tested, p, controls(p), receipt)
        self.assertIsNotNone(ok.upper)
        with self.assertRaises(ValueError):
            ability.resolve(actual, ok, ("right",), "right")
        for oversized in (
            replace(tested, difficulty=p.difficulty + 1),
            replace(tested, prompt=p.context),
        ):
            with self.assertRaises(ValueError):
                ability.assess(oversized, p, controls(p), receipt)
