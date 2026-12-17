"""Control the independent reference before connecting a production planner."""

from dataclasses import replace
from itertools import product
from hashlib import sha256
import json
import unittest

from benchmarks import task_cases as ref


class Cases(unittest.TestCase):
    def test_coverage_is_per_occurrence_and_reconstructed(self):
        data = (b"", "é".encode(), b" ", b" ")
        pages = [(0, 0, b""), (1, 0, b"\xc3"), (1, 1, b"\xa9"), (2, 0, b" "), (3, 0, b" ")]
        self.assertTrue(ref.exact(data, pages))
        for cut in range(len(pages)):
            self.assertFalse(ref.exact(data, pages[:cut] + pages[cut + 1 :]))
        for page in [(False, 0, b""), (0, 0, bytearray()), (0, 1, b"")]:
            self.assertFalse(ref.exact(data, [page] + pages[1:]))
        self.assertFalse(ref.exact(data, pages + pages[-1:]))
        self.assertFalse(ref.exact(data, pages[:-1] + [(3, 0, b"-")]))

    def test_exhaustive_graph_oracle(self):
        count = 0
        for edges, start, paths, targets in ref.graph_cases():
            count += 1
            actual = set()
            for target in range(2):
                if all(
                    any(
                        all((a, label, b) in edges for a, label, b in zip(route, path, route[1:]))
                        for mids in product(range(2), repeat=len(path) - 1)
                        for route in [(start, *mids, target)]
                    )
                    for path in paths
                ):
                    actual.add(target)
            self.assertEqual(tuple(sorted(actual)), targets)
        self.assertEqual(count, 256 * 2 * 12)

    def test_meaning_is_not_decided_by_the_answer(self):
        first, second, mixed = ref.readings()
        self.assertEqual(first.targets, second.targets)
        self.assertNotEqual(first.goal, mixed.goal)
        self.assertNotEqual(second.targets, mixed.targets)
        for case in (first, second, mixed):
            self.assertEqual(ref.relation(case.goal, case.edges), case.targets)
        self.assertEqual(ref.relation(mixed.goal, first.edges), first.targets)
        self.assertNotEqual(ref.relation(mixed.goal, second.edges), second.targets)

    def test_expressions(self):
        self.assertEqual(ref.arithmetic("10 - (12 - 9) * 2"), 4)
        for bad in ["1(", "(3", "1+", "2 4", "2**4", "3/4", "a", "2.0", "1)"]:
            with self.assertRaises(ValueError):
                ref.arithmetic(bad)
        for expression, expected in ref.deep_expressions():
            self.assertGreater(len(expression), 40000)
            self.assertIs(type(expected), int)

    def test_glossary_controls(self):
        for domain in (0, 1):
            cases = list(ref.dispatch_cases(domain))
            self.assertEqual(len(cases), 8)
            base, changed, missing, conflict, foreign, *neg = cases
            a, b = (("A", "B"), ("solar", "lunar"))[domain]
            east, west = (("East", "West"), ("Pine", "Cedar"))[domain]
            self.assertEqual(
                [c.glossary for c in cases],
                [
                    ((1, b),),
                    ((1, a),),
                    (),
                    ((1, a), (1, b)),
                    ((1, b), (2, a)),
                    ((1, b),),
                    ((1, b),),
                    ((1, b),),
                ],
            )
            self.assertEqual((base.answer, changed.answer), ((west, True), (east, True)))
            self.assertEqual((missing.answer, conflict.answer), ((None, None), (None, None)))
            for c in (changed, missing, conflict, foreign):
                self.assertEqual(c.parts[:7], base.parts[:7])
            self.assertNotEqual(base.parts[-1], foreign.parts[-1])
            self.assertEqual(len(set(c.parts for c in cases)), 8)
            # Pin every supplied byte and order as well as semantic truth.
            payload = json.dumps([c.parts for c in cases], separators=(",", ":")).encode()
            self.assertEqual(
                sha256(payload).hexdigest(),
                (
                    "107c4351e78fa3dd9373178131421625828da2880464218ff2952a67e389e761",
                    "43021195f8f15d976f042f65c283fcb5d453e7d0061437228f616a59f7fc50e1",
                )[domain],
            )
            self.assertNotEqual(base.answer, changed.answer)
            self.assertEqual((missing.reason, conflict.reason), ("missing", "conflict"))
            self.assertEqual(base.answer, foreign.answer)
            self.assertEqual(missing.parts, base.parts[:7])
            self.assertEqual(missing.support, tuple(range(1, 8)))
            self.assertEqual(missing.gap, (1, "classification"))
            self.assertIsNone(conflict.gap)
            for i, case in enumerate(neg, 3):
                self.assertEqual(case.answer, (None, False))
                self.assertEqual(case.support, tuple(range(1, 9)))
                self.assertEqual(case.reason, f"failed {i}")
            for case in cases:
                self.assertEqual(ref.dispatch_oracle(case), (case.answer, case.reason))
                self.assertTrue(ref.verify_chains(case, lambda s: len(s.split()), 32))
                self.assertFalse(ref.verify_chains(case, lambda s: len(s.split()), 100000))
                rows = list(case.links)
                rows[3] = rows[2]
                self.assertFalse(ref.verify_chains(replace(case, links=tuple(rows)), len, 32))
                self.assertFalse(ref.verify_chains(replace(case, parts=case.parts[::-1]), len, 32))

    def test_freight_text_is_the_contract(self):
        case = next(ref.dispatch_cases(0))
        for part in range(8):
            bad = list(case.parts)
            bad[part] += "\nAn extra requirement."
            self.assertFalse(ref.verify_chains(replace(case, parts=tuple(bad)), len, 1024))
        for change in [
            dict(glossary=()),
            dict(glossary=((True, "B"),)),
            dict(answer=("West", 1)),
            dict(destinations=("West", "East")),
            dict(starts=()),
            dict(answer=("East", True)),
            dict(support=(1, 8)),
            dict(links=case.links[:-1]),
        ]:
            self.assertFalse(ref.verify_chains(replace(case, **change), len, 1024))
        self.assertEqual(len(list(ref.counterfactuals(case))), 100)
        for altered in ref.counterfactuals(case):
            self.assertNotEqual(ref.routes(case), ref.routes(altered))
            self.assertNotEqual(ref.dispatch_oracle(case), ref.dispatch_oracle(altered))
        self.assertNotEqual(ref.routes(case), ref.routes(next(ref.dispatch_cases(1))))
        with self.assertRaises(ValueError):
            ref.dispatch_oracle(replace(case, parts=case.parts[:-1]))

    def test_blocked_answer_does_not_hide_an_invalid_fixture(self):
        for c in ref.dispatch_cases(0):
            for offset in [3, 4, 1] if c.reason == "failed 3" else [3, 4]:
                links = {a: b for i, a, b in c.links if i == offset + 3}
                (alternative,) = set(links) - set(links.values()) - {c.starts[offset]}
                texts = list(c.parts)
                texts[offset + 2] = texts[offset + 2].replace(c.starts[offset], alternative, 1)
                starts = list(c.starts)
                starts[offset] = alternative
                bad = replace(c, parts=tuple(texts), starts=tuple(starts))
                self.assertFalse(ref.verify_chains(bad, len, 1024), c.reason)

    def test_unknown_law_is_not_exclusion(self):
        for domain in range(2):
            c = next(ref.dispatch_cases(domain))
            for part in (6, 7):
                src = c.starts[part - 3]
                end = next(b for _, a, b in c.links if a == src)
                texts = list(c.parts)
                texts[part - 1] = texts[part - 1].replace(
                    f"{src} leads to {end}.", f"{src} leads to {'0' * 24}."
                )
                bad = replace(c, parts=tuple(texts), links=ref.parse_dispatch(texts)[1])
                with self.assertRaisesRegex(ValueError, "Broken acceptance"):
                    ref.dispatch_oracle(bad)
                self.assertFalse(ref.verify_chains(bad, len, 1024))

    def test_preanswer_order(self):
        events = ref.example_history()
        ref.audit_history(events)
        for pos in range(5):
            broken = events.copy()
            broken.insert(pos, broken.pop(5))
            with self.assertRaisesRegex(ValueError, "order"):
                ref.audit_history(broken)
        for field, value in (("version", True), ("version", 3), ("input", ["candidate"])):
            with self.assertRaises(ValueError):
                ref.audit_history([{**events[0], field: value}] + events[1:])
        revised = ref.example_history(2)
        ref.audit_history(events + revised)
        with self.assertRaises(ValueError):
            ref.audit_history(events + revised[1:])

    def test_fault_worker(self):
        for mode in ("correct", "wrong", "echo", "abstain", "overconfident"):
            worker = ref.Script(mode)
            result = worker("answer?", "x", "y")
            self.assertEqual(result.get("answer") == "x", mode == "correct")
            self.assertEqual(worker.seen, ["answer?"])
