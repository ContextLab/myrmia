"""Fabricated cohorts only. Never prepare or run an experiment here."""

from copy import deepcopy
import unittest

from benchmarks import task_gates as g


class Quality(unittest.TestCase):
    def test_study_tripwire(self):
        from benchmarks.task_selftest import ROOT, protect_studies

        for path in (
            "examples/oz/oz.zip",
            "benchmarks/oz_events.py",
            "benchmarks/__pycache__/oz_events.cpython-312.pyc",
        ):
            with self.assertRaises(PermissionError):
                protect_studies("open", (str(ROOT / path),))
        protect_studies("open", (str(ROOT / "benchmarks/oz_evidence.py"),))

    def test_scheduling(self):
        keys = {
            f"{i}-{v}": v for i in range(3) for v in ("base", "namesake", "missing", "conflict")
        }
        before = {k: (False, True) for k in keys}
        after = {**before, "1-missing": (True, True)}
        self.assertTrue(g.offline(keys, before, after))
        self.assertFalse(g.offline(keys, after, before))
        missed = {**before, "1-conflict": (False, False)}
        restored = {**before, "1-conflict": (True, True)}
        self.assertTrue(g.offline(keys, missed, restored))
        with self.assertRaises(ValueError):
            g.offline(keys, missed, missed)
        with self.assertRaises(ValueError):
            g.offline(keys, {**before, "1-conflict": (False, 0)}, restored)
        with self.assertRaises(ValueError):
            g.offline(keys, before, {**after, "1-base": (True, False)})
        control = {
            k: dict(
                diagnosis=v if v in ("missing", "conflict") else None,
                supported=v == "base",
                tokens=200,
                issued=v == "base",
                rivals=True,
                aligned=True,
            )
            for k, v in keys.items()
        }
        candidate = deepcopy(control)
        self.assertEqual(g.scheduling(keys, control, candidate), "ordinary")
        candidate["0-namesake"].update(supported=True, issued=True)
        self.assertEqual(g.scheduling(keys, control, candidate), "linked")
        candidate["0-base"].update(supported=False, issued=False)
        self.assertEqual(g.scheduling(keys, control, candidate), "ordinary")
        for name, change in [
            ("0-conflict", dict(diagnosis=None)),
            ("1-missing", dict(issued=True)),
            ("2-base", dict(rivals=False)),
            ("0-base", dict(aligned=False)),
            ("1-namesake", dict(tokens=None)),
            ("1-namesake", dict(issued=True)),
        ]:
            bad = deepcopy(candidate)
            bad[name].update(change)
            with self.assertRaises(ValueError):
                g.scheduling(keys, control, bad)
        with self.assertRaises(ValueError):
            g.scheduling(keys, control, {})

    def test_predeclared_panel(self):
        dev = {str(i): {mode: 0.25 for mode in g.ARMS} for i in range(16)}
        self.assertEqual(g.size(dev), 128)
        dev["0"]["evidence"] = 1
        self.assertEqual(g.size(dev), 128)
        for i in range(8):
            dev[str(i)]["evidence"] = 1
        self.assertGreater(g.size(dev), 400)
        dev["1"]["prefix"] = True
        with self.assertRaises(ValueError):
            g.size(dev)
        with self.assertRaises(ValueError):
            g.size({})

    def test_citation_and_metric_comparisons_are_conjunctive(self):
        rows = {
            str(i): {m: (0.2, 0) if m != "evidence" else (0.4, 1) for m in g.ARMS}
            for i in range(128)
        }
        audit = {str(i): {m: "supported" for m in g.ARMS} for i in range(64)}

        def grade():
            return g.comparison(
                tuple(map(str, range(128))), tuple(map(str, range(64))), rows, audit
            )

        self.assertTrue(grade()["passed"])
        for r in rows.values():
            r["evidence"] = (0.25, 1)
        self.assertTrue(grade()["passed"])
        rows["1"]["evidence"] = (0.24999999999999997, 1)
        self.assertFalse(grade()["passed"])
        for r in rows.values():
            r["evidence"] = (0.4, 1)
        audit["3"]["evidence"] = "contradicted"
        self.assertFalse(grade()["passed"])
        audit["3"]["evidence"] = "supported"
        for values in rows.values():
            values["prefix"] = (0.3999, 1)
        self.assertFalse(grade()["passed"])
        del rows["0"]["matched"]
        with self.assertRaises(ValueError):
            grade()

    def test_bootstrap_and_em(self):
        rows = {
            str(i): {m: (0.5, 1) if m != "evidence" else (int(i < 73), 1) for m in g.ARMS}
            for i in range(128)
        }
        audit = {str(i): {m: "supported" for m in g.ARMS} for i in range(64)}

        def grade():
            return g.comparison(tuple(rows), tuple(audit), rows, audit)

        report = grade()
        self.assertGreater(report["contrasts"]["matched"]["gain"], 0.05)
        self.assertLess(report["contrasts"]["matched"]["low"], 0)
        self.assertFalse(report["passed"])
        for i, row in enumerate(rows.values()):
            row["evidence"] = (1, int(i > 0))
        self.assertFalse(grade()["passed"])
        rows["0"]["evidence"] = (1, 1)
        for i in audit:
            rows[i]["full"] = (0, 0)
            audit[i]["full"] = "abstained"
        self.assertFalse(grade()["passed"])
        rows["0"]["full"] = (1, 0)
        with self.assertRaises(ValueError):
            grade()

    def test_independent_report_audit(self):
        inventory = {(i, event) for i in range(14) for event in ("conflict", "outcome")}
        claims = {"first", "last"}
        rubric = {k: True for k in inventory | claims | g.RUBRIC}
        votes = {"one": rubric.copy(), "two": rubric.copy()}
        self.assertTrue(g.literary(inventory, claims, votes))
        bad = {(i, key) for i in range(14) for key in ("conflict", "conflict2")}
        ballot = {k: True for k in bad | claims | g.RUBRIC}
        with self.assertRaises(ValueError):
            g.literary(bad, claims, {"one": ballot, "two": ballot.copy()})
        votes["two"]["causality"] = False
        with self.assertRaises(ValueError):
            g.literary(inventory, claims, votes)
        self.assertFalse(g.literary(inventory, claims, votes, ("three", {"causality": False})))
        with self.assertRaises(ValueError):
            g.literary(inventory, claims, votes, ("one", {"causality": True}))
        with self.assertRaises(ValueError):
            g.literary(inventory - {(1, "conflict")}, claims, votes)
        for who in votes:
            votes[who]["causality"] = True
            votes[who]["last"] = False
        self.assertFalse(g.literary(inventory, claims, votes))

    def test_both_report_reviews_follow_the_single_frozen_output(self):
        keys = ("a" * 64, "b" * 64)
        report = "c" * 64
        claims = {"one", "two"}
        inventory = {(i, k) for i in range(14) for k in ("conflict", "outcome")}
        ballot = {k: True for k in claims | inventory | g.RUBRIC}
        reviews = [
            dict(
                key=k,
                output=report,
                claims=claims,
                inventory=inventory,
                votes={"first": ballot.copy(), "second": ballot.copy()},
                resolution=None,
                disputes=set(),
            )
            for k in keys
        ]

        def score(obs):
            return g.report_reviews(keys, report, claims, obs)

        self.assertEqual(score(reviews), dict(exposed=True, independent=True, passed=True))
        for bad in (
            reviews[:1],
            reviews[::-1],
            [reviews[0]] * 2,
            [reviews[0], dict(reviews[1], output="d" * 64)],
            [reviews[0], dict(reviews[1], claims={"one"})],
        ):
            with self.assertRaises(ValueError):
                score(bad)
        for i in range(2):
            bad = deepcopy(reviews)
            for row in bad[i]["votes"].values():
                row["subjects"] = False
            self.assertFalse(score(bad)["passed"])
        with self.assertRaises(ValueError):
            g.report_reviews((keys[0], keys[0]), report, claims, [reviews[0]] * 2)
        with self.assertRaises(ValueError):
            g.literary(inventory, claims, {"first": ballot, "FIRST": ballot})
        with self.assertRaises(ValueError):
            g.literary(inventory, claims, {"René": ballot, "RENÉ": ballot})
        disputed = deepcopy(reviews)
        key = (0, "conflict")
        disputed[1]["disputes"] = {key}
        with self.assertRaises(ValueError):
            score(disputed)
        disputed[1]["resolution"] = ("third", {key: False})
        self.assertFalse(score(disputed)["passed"])
        disputed[1]["resolution"] = ("third", {key: True})
        self.assertTrue(score(disputed)["passed"])
        disputed[0]["votes"]["THIRD"] = disputed[0]["votes"].pop("first")
        with self.assertRaisesRegex(ValueError, "conflicted"):
            score(disputed)
        reviews[0]["votes"]["first"]["subjects"] = False
        with self.assertRaisesRegex(ValueError, "incomplete dispute"):
            score(reviews)
        for criterion, decision in (("subjects", False), ("subjects", True), ("one", True)):
            bad = deepcopy(disputed)
            bad[0] = deepcopy(bad[1])
            bad[0]["key"] = keys[0]
            for ballot in bad[0]["votes"].values():
                ballot[criterion] = decision
            bad[0]["disputes"] = {criterion}
            bad[0]["resolution"] = ("third", {criterion: True})
            with self.assertRaisesRegex(ValueError, "dispute"):
                score(bad)
