"""Synthetic ability controls with no study dataset, native calls or production imports."""

from dataclasses import replace
from collections import Counter
import re
import math
import unittest

from benchmarks import task_assessment as a


class Assessment(unittest.TestCase):
    def setUp(self):
        self.profile = a.Profile(*("0" * 64, "1" * 64, "2" * 64, "3" * 64, "4" * 64))
        self.worlds = tuple(a.example(b"explicit-test-key", i) for i in range(5))
        self.runs = [self.trace(w) for w in self.worlds]

    def trace(self, world):
        return a.Observation(
            world.id,
            self.profile,
            tuple((key, a.truth(query)) for key, query in world.probes),
            True,
            (a.truth(world.target),),
            a.truth(world.target),
            True,
        )

    def grade(self):
        return a.assess(self.profile, self.worlds, self.runs)

    def test_counters_and_probes(self):
        result = self.grade()
        self.assertEqual(
            (result.completed, result.answered, result.used, result.errors), (5, 5, 5, 0)
        )
        self.assertFalse(result.qualified)
        for w in self.worlds:
            self.assertTrue(all(q.subject == w.target.subject for _, q in w.probes))
            self.assertEqual({k for k, _ in w.probes}, {"change", "negative", "ambiguous"})
            self.assertEqual(a.truth(dict(w.probes)["negative"]), "NONE")
            self.assertEqual(a.truth(dict(w.probes)["ambiguous"]), "ABSTAIN")
            self.assertNotEqual(a.truth(dict(w.probes)["change"]), a.truth(w.target))
            self.assertNotIn(w.id, w.target.render())
            self.assertNotIn("ABSTAIN", w.target.render())
            self.assertNotIn("change", w.target.render())
            self.assertEqual(len(w.target.edges), len(dict(w.probes)["negative"].edges))

    def test_blind_count_shortcut_and_matched_controls(self):
        def blind(q):
            counts = Counter(re.findall(r"P[0-9a-f]{12}", q.render().split("\n", 1)[1]))
            if max(counts.values()) < 4:
                return "NONE"
            return next((name for name, n in counts.items() if n == 2), "ABSTAIN")

        self.assertTrue(any(blind(w.target) != a.truth(w.target) for w in self.worlds))
        for world in self.worlds:
            self.assertTrue(
                any(blind(q) != a.truth(q) for name, q in world.probes if name != "ambiguous")
            )
        variants = set()
        for i in range(100):
            reason, yes, no = a.control_pair(b"explicit-test-key", i)
            variants.add(reason)
            self.assertIn(a.example(b"explicit-test-key", i).target, (yes, no))
            self.assertNotEqual(a.truth(yes), "NONE")
            self.assertEqual(a.truth(no), "NONE")
            self.assertEqual(
                Counter(x for _, s, t, _ in yes.edges for x in (s, t)),
                Counter(x for _, s, t, _ in no.edges for x in (s, t)),
            )
            for q in (yes, no):
                self.assertEqual(sum(e == q.scope for e, *_ in q.edges), 2)
            if reason == "subject":
                self.assertEqual(yes.edges, no.edges)
            else:
                self.assertEqual(yes.subject, no.subject)

                def erase(q):
                    return [
                        (
                            None if reason == "scope" else e,
                            sorted((s, t)) if reason == "direction" else (s, t),
                            None if reason == "polarity" else p,
                        )
                        for e, s, t, p in q.edges
                    ]

                self.assertEqual(erase(yes), erase(no))
        self.assertEqual(variants, {"scope", "polarity", "direction", "subject"})

    def test_marginal_counts_leave_different_answers(self):
        def counts(q):
            return (
                q.subject,
                q.scope,
                tuple(sorted(Counter(a for _, a, _, _ in q.edges).items())),
                tuple(sorted(Counter(b for _, _, b, _ in q.edges).items())),
                tuple(sorted((e, p) for e, _, _, p in q.edges)),
            )

        def shortcut(q):
            if not q.scope:
                return "ABSTAIN"
            names = Counter(x for _, s, t, _ in q.edges for x in (s, t))
            if (
                names[q.subject] != 4
                or sum(t == q.subject for _, _, t, _ in q.edges) != 2
                or any(e == q.scope and not p for e, _, _, p in q.edges)
            ):
                return "NONE"
            return next((k for k, v in names.items() if v == 2), "ABSTAIN")

        worlds = [a.example(b"marginal-witness", i) for i in range(300)]
        for key in ("target", "change", "negative", "ambiguous"):
            queries = [w.target if key == "target" else dict(w.probes)[key] for w in worlds]
            if key != "ambiguous":
                self.assertTrue(any(shortcut(q) != a.truth(q) for q in queries))
            if key in ("target", "change"):
                self.assertTrue(
                    any(
                        a.truth(q) != "NONE"
                        and any(e == q.scope and not p for e, _, _, p in q.edges)
                        for q in queries
                    )
                )
            if key in ("negative", "change"):
                self.assertTrue(any(q.scope is None for q in queries))
        for reason in ("direction", "scope", "polarity", "subject"):
            pairs = a.patterns()[reason]
            matched = {}
            for yes, no in pairs:
                for q in (yes, no):
                    matched.setdefault(counts(q), set()).add(a.truth(q))
            self.assertTrue(any(len(v - {"NONE"}) >= 2 for v in matched.values()), reason)

    def test_probes_do_not_repeat_target_facts(self):
        for seed, index in ((b"z" * 32, 22), (b"toy-7".ljust(32, b"!"), 197)):
            world = a.example(seed, index)
            target = {row for row in world.target.edges if row[0] == world.target.scope}
            for name, probe in world.probes:
                self.assertFalse(target.intersection(probe.edges), name)
                self.assertTrue(
                    {x for _, s, t, _ in world.target.edges for x in (s, t)}.intersection(
                        {x for _, s, t, _ in probe.edges for x in (s, t)}
                    )
                    == {world.target.subject}
                )

    def test_distinct_error_counts(self):
        i = next(i for i, w in enumerate(self.worlds) if a.truth(w.target) != "NONE")
        old = self.runs[i]
        self.runs[i] = replace(old, raw=(True,), used=False)
        self.assertEqual(self.grade().malformed, 1)
        self.runs[i] = replace(old, raw=("NONE",), used=False)
        self.assertEqual(self.grade().raw_none, self.grade().negative + 1)
        self.assertEqual(self.grade().malformed, 0)
        self.runs[i] = replace(
            old, routed=False, raw=(), used=False, probes=tuple((k, "bad") for k, _ in old.probes)
        )
        self.assertEqual(self.grade().veto_recovered, 1)

    def test_raw_not_repaired(self):
        for bad in ("invented", "", "wrong but confident", "no match", True):
            self.runs[0] = replace(self.runs[0], raw=(bad, self.runs[0].final), used=False)
            stats = self.grade()
            self.assertEqual(
                (stats.completed, stats.answered, stats.errors, stats.used), (5, 5, 1, 4)
            )
        self.runs[0] = replace(self.runs[0], raw=("ABSTAIN",))
        stats = self.grade()
        self.assertEqual(
            (stats.abstained, stats.answered, stats.errors, stats.completed), (1, 4, 0, 5)
        )
        self.runs[0] = replace(self.runs[0], routed=False, raw=())
        stats = self.grade()
        self.assertEqual((stats.unrouted, stats.answered, stats.completed), (1, 4, 5))

    def test_failure_cannot_route_or_claim_use(self):
        r = self.runs[0]
        changes = [
            dict(probes=r.probes[:-1]),
            dict(probes=iter((k, "bad") for k, _ in r.probes)),
            dict(probes=r.probes[::-1]),
            dict(probes=r.probes + r.probes),
            dict(probes=tuple((k, "bad") for k, _ in r.probes)),
            dict(raw=("wrong", r.final)),
            dict(raw=()),
            dict(profile=replace(self.profile, context=8192)),
            dict(final="incorrect"),
            dict(used=1),
        ]
        for change in changes:
            self.runs[0] = replace(r, **change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.grade()
        self.runs[0] = replace(
            r, raw=(), routed=False, used=False, probes=tuple((k, "wrong") for k, _ in r.probes)
        )
        self.assertEqual(self.grade().vetoed, 1)
        self.runs[0] = replace(r, final="wrong", used=False)
        self.assertEqual(self.grade().completed, 4)

    def test_world_and_cohort_isolation(self):
        self.runs[0] = self.runs[1]
        with self.assertRaises(ValueError):
            self.grade()
        with self.assertRaises(ValueError):
            a.assess(self.profile, self.worlds + self.worlds, self.runs * 2)
        with self.assertRaises(ValueError):
            a.assess(self.profile, self.worlds, self.runs[:-1])
        with self.assertRaises(ValueError):
            a.confirm(self.profile, self.worlds, self.runs, self.worlds, self.runs)

    def test_exact_error_and_transfer(self):
        self.assertIsNone(a.upper(0, 0))
        self.assertAlmostEqual(a.upper(0, 299), 1 - 0.05 ** (1 / 299))
        self.assertGreater(a.upper(0, 298), 0.01)
        self.assertLess(a.upper(0, 299), 0.01)
        self.assertGreater(a.upper(1, 300), 0.01)
        self.assertAlmostEqual(a.upper(1, 2), math.sqrt(0.95))
        self.assertEqual(a.upper(3, 3), 1)
        for pair in [(True, 3), (4, 3), (-1, 3), (3, False)]:
            with self.assertRaises(ValueError):
                a.upper(*pair)

    def test_scored_trace_cannot_choose_after_seeing_a_solution(self):
        w = self.worlds[0]
        r = self.runs[0]
        rows = [(name, q.render(), value) for (name, q), (_, value) in zip(w.probes, r.probes)]
        rows += [
            ("route", w.target.render(), True),
            ("target", w.target.render(), r.final),
            ("checked", w.target.render(), r.final),
            ("used", w.target.render(), True),
        ]
        self.assertEqual(a.observe(self.profile, w, rows), r)
        for bad in (
            rows[:3] + rows[4:5] + rows[3:4] + rows[5:],
            rows[:-1],
            [("target", w.target.render(), r.final)] + rows,
            rows[:4] + [("target", "leaked answer", r.final)] + rows[5:],
        ):
            with self.assertRaises(ValueError):
                a.observe(self.profile, w, bad)

    def test_split_commitments_and_costs(self):
        keys = (b"a" * 32, b"b" * 32, b"c" * 32)
        split = a.commit_splits(*keys)
        self.assertEqual(len(set(split.values())), 3)
        with self.assertRaises(ValueError):
            a.commit_splits(*([keys[0]] * 3))
        with self.assertRaises(ValueError):
            a.check_split(split, "evaluation", keys[1], self.worlds)
        worlds = tuple(a.example(keys[0], i) for i in range(100))
        a.check_split(split, "development", keys[0], worlds)
        with self.assertRaises(ValueError):
            a.check_split(split, "development", keys[0], worlds[::-1])
        charges = [a.Cost(r.world, tuple([(256, 12)] * 4), 60000, 10, 5) for r in self.runs]
        totals = a.usage(self.runs, charges)
        self.assertEqual(totals["tokens"], 5360)
        for bad in (
            dict(elapsed_ms=90001),
            dict(peak=9 << 30),
            dict(disk=-1),
            dict(tokens=((1023, 2),) * 4),
            dict(tokens=((1, 1),) * 3),
            dict(tokens=((200, 0),) * 4),
        ):
            with self.assertRaises(ValueError):
                a.usage(self.runs, [replace(charges[0], **bad)] + charges[1:])

    def test_full_synthetic_assessment_and_disjointness(self):
        seeds = (b"y" * 32, b"z" * 32, b"x" * 32)
        commitments = a.commit_splits(*seeds)
        cohorts = {}
        for (name, size), seed in zip(a.SIZES.items(), seeds):
            worlds = tuple(a.example(seed, i) for i in range(size))
            traces = []
            charges = []
            for w in worlds:
                rows = [(key, q.render(), a.truth(q)) for key, q in w.probes]
                rows.extend(
                    (kind, w.target.render(), value)
                    for kind, value in [
                        ("route", True),
                        ("target", a.truth(w.target)),
                        ("checked", a.truth(w.target)),
                        ("used", True),
                    ]
                )
                traces.append(rows)
                charges.append(a.Cost(w.id, ((124, 2),) * 4, 5, 100, 11))
            cohorts[name] = (seed, worlds, traces, charges)
        identity = a.TransferCheck(self.profile, replace(self.profile, model="7" * 64), True, False)
        with self.assertRaises(ValueError):
            a.evaluate(self.profile, commitments, cohorts, replace(identity, transferred=True))
        with self.assertRaises(ValueError):
            a.evaluate(self.profile, commitments, cohorts, replace(identity, changed=self.profile))
        result = a.evaluate(self.profile, commitments, cohorts, identity)
        self.assertTrue(result["passed"] and result["calibrated"])
        self.assertEqual(result["usage"]["calls"], 2800)
        self.assertEqual(result["usage"]["input_tokens"], 2800 * 124)
        self.assertEqual(result["usage"]["output_tokens"], 2800 * 2)
        self.assertLess(result["confirmed_upper"], 0.01)
        calibration = cohorts["calibration"][2][0]
        keep = calibration.copy()
        calibration[4] = ("target", calibration[4][1], "bad")
        calibration[-1] = ("used", calibration[-1][1], False)
        unconfirmed = a.evaluate(self.profile, commitments, cohorts, identity)
        self.assertIsNone(unconfirmed["confirmed_upper"])
        self.assertFalse(unconfirmed["calibrated"])
        self.assertNotIn("conditional_error_upper", unconfirmed["groups"]["evaluation"]["score"])
        calibration[:] = keep
        for group in ("development", "calibration"):
            traces = cohorts[group][2]
            previous = [t.copy() for t in traces]
            for t in traces:
                t[-2] = ("checked", t[-2][1], "wrong")
                t[-1] = ("used", t[-1][1], False)
            broken = a.evaluate(self.profile, commitments, cohorts, identity)
            self.assertFalse(broken["passed"])
            self.assertFalse(broken["calibrated"])
            self.assertIsNone(broken["confirmed_upper"])
            self.assertEqual(broken["groups"][group]["score"]["wrong_publications"], len(traces))
            traces[:] = previous
        self.assertEqual(result["groups"]["evaluation"]["score"]["worlds"], 300)
        self.assertEqual(result["groups"]["evaluation"]["strata"]["negative"]["errors"], 0)
        with self.assertRaises(ValueError):
            a.evaluate(
                self.profile,
                commitments,
                {**cohorts, "evaluation": cohorts["calibration"]},
                identity,
            )
        w = cohorts["evaluation"][1][0]
        trace = cohorts["evaluation"][2][0]
        trace[4] = ("target", w.target.render(), "incorrect")
        trace[-1] = ("used", w.target.render(), False)
        result = a.evaluate(self.profile, commitments, cohorts, identity)
        self.assertTrue(result["passed"])
        self.assertFalse(result["calibrated"])
        trace[-2] = ("checked", w.target.render(), "incorrect")
        self.assertFalse(a.evaluate(self.profile, commitments, cohorts, identity)["passed"])

    def test_confirmation_on_fabricated_histories(self):
        # Distinct synthetic control worlds, never the study generator seeds.
        sets = []
        for seed in (b"fixture-a", b"fixture-b"):
            worlds = tuple(a.example(seed, i) for i in range(300))
            sets.extend([worlds, [self.trace(w) for w in worlds]])
        result = a.confirm(self.profile, *sets)
        self.assertTrue(result.passed and result.calibrated)
        self.assertFalse(result.transfers_to(replace(self.profile, model="6" * 64)))
        self.assertFalse(result.transfers_to(replace(self.profile, depth=True)))
        with self.assertRaises(ValueError):
            a.confirm(self.profile, *sets[:2], *sets[:2])
        sets[1][0] = replace(sets[1][0], raw=("wrong",), used=False)
        result = a.confirm(self.profile, *sets)
        self.assertTrue(result.passed)
        self.assertFalse(result.calibrated)
        sets[3][0] = replace(sets[3][0], final="wrong", used=False)
        self.assertFalse(a.confirm(self.profile, *sets).passed)
        sets[3] = [replace(self.trace(w), used=False) for w in sets[2]]
        self.assertFalse(a.confirm(self.profile, *sets).passed)
