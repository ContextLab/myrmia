"""Independent controls for scoped decisions over grounded, finite meanings."""

import unittest
from dataclasses import replace
from itertools import combinations, permutations

from myrmia.adjudication import Atom, Field
from myrmia.scope import Assertion, Question, Reading, decide, replay


def event(name, value="eleven minutes", positive=True):
    return Atom(Field(name, "duration", "trial", "morning", "original", positive=positive), value)


def claim(*atoms, voice=(), possible=False, key="source"):
    return Assertion(tuple(atoms), (key,), voice=voice, possible=possible)


def powerset(items):
    return [c for n in range(len(items) + 1) for c in combinations(items, n)]


def branch(names):
    # The closed experiment states both who succeeded and who did not.
    return claim(
        *(event(k, positive=k in names) for k in "ABC"),
        possible=True,
        key="table:" + "".join(names),
    )


class Scope(unittest.TestCase):
    def test_joint_support_exhaustive(self):
        worlds = [branch(ws) for ws in powerset("ABC")]
        queries = [
            Question(tuple(event(s, "660 seconds") for s in group), intent="suggested")
            for group in ("AB", "AC", "BC", "ABC")
        ]
        pairwise = joint = 0
        for mask in range(1, 256):
            table = tuple(w for i, w in enumerate(worlds) if mask & (1 << i))
            answers = [decide(q, [Reading(table)]).supported for q in queries]
            # Bit 7 is the only assignment that can support all three.
            self.assertEqual(answers[3], bool(mask & 128))
            for i, bit in enumerate((16, 32, 64)):
                self.assertEqual(answers[i], bool(mask & (128 | bit)))
            pairwise += all(answers[:3])
            joint += answers[3]
        self.assertEqual((pairwise, joint, pairwise - joint), (144, 128, 16))

    def test_interpretations_are_universal_with_nonvacuous_guards(self):
        # A final is distinct from a heat even when it takes the same time.
        def in_race(atom, race):
            return replace(atom, field=replace(atom.field, scope=race))

        readings = [
            Reading(
                (claim(in_race(event(who), race), possible=True, key=race),),
                conditions=(("she", who), ("race", race)),
            )
            for who in ("Mira", "Lena")
            for race in ("heat", "final")
        ]
        q = Question((in_race(event("Mira", "660 s"), "final"),), intent="suggested")
        for guard, ok in [
            ((), False),
            ((("she", "Mira"),), False),
            ((("she", "Nara"),), False),
            ((("race", "final"), ("she", "Mira")), True),
        ]:
            query = replace(q, guard=guard)
            self.assertIs(decide(query, readings).supported, ok)
        self.assertFalse(decide(q, []).supported)
        self.assertFalse(decide(q, [readings[1], Reading(())]).supported)
        self.assertTrue(decide(q, [readings[1]]).supported)

    def test_attribution_and_commitment_are_separate(self):
        for speaker in ((), ("Mira",), ("Mira", "Lena")):
            for possible in (True, False):
                readings = [Reading((claim(event("A"), voice=speaker, possible=possible),))]
                for voice in ((), ("Mira",), ("Mira", "Lena"), ("Lena", "Mira")):
                    for intent in ("actual", "suggested"):
                        with self.subTest(
                            speaker=speaker, voice=voice, possible=possible, intent=intent
                        ):
                            q = Question((event("A", "660 s"),), intent=intent, voice=voice)
                            self.assertEqual(
                                decide(q, readings).supported,
                                voice == speaker and possible == (intent == "suggested"),
                            )

    def test_independent_correction_retracts_only_affected_conclusion(self):
        a, b = branch("A"), branch("B")
        fact = claim(event("A", "660 s"), key="timing")
        independent = claim(event("D"), key="other")
        for order in permutations((a, b, fact, independent)):
            row = Reading(order)
            without = replace(row, assertions=tuple(x for x in order if x != fact))
            for name, intent, before, after in (
                ("B", "suggested", True, True),
                ("B", "open", False, True),
                ("A", "actual", True, False),
                ("D", "actual", True, True),
            ):
                q = Question((event(name),), intent=intent)
                result = decide(q, [row])
                self.assertEqual(result.supported, before)
                self.assertEqual(decide(q, [without]).supported, after)
                self.assertEqual(replay(result, q, [row]), result)
                with self.assertRaises(ValueError):
                    replay(result, q, [without])

    def test_conflicts_limits_and_witness_integrity(self):
        q = Question((event("A"),))
        fact = claim(event("A"))
        row = Reading((fact,))
        checked = decide(q, [row])
        self.assertTrue(checked.supported)
        for other in (claim(event("A", positive=False)), claim(event("A", "12 minutes"))):
            r = Reading((fact, other), exclusive=(event("A").field,))
            self.assertFalse(decide(q, [r]).supported)
        self.assertFalse(decide(q, [row, row], budget=1).supported)
        self.assertFalse(decide(q, [row, Reading((claim(event("B")),))]).supported)
        with self.assertRaises(ValueError):
            replay(checked, replace(q, intent="suggested"), [row])
        with self.assertRaises(ValueError):
            replay(checked, q, [Reading((replace(fact, sources=("forged",)),))])
        with self.assertRaises(ValueError):
            replay(checked, q, [Reading((replace(fact, terms=(event("A", "660 s"),)),))])
        for terms in ((), (event("A"), event("A", positive=False))):
            with self.assertRaises(ValueError):
                claim(*terms)
