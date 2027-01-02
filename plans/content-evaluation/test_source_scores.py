"""Published earlier votes plus synthetic new attempts and process reports."""

import csv
import json
from pathlib import Path
import unittest

import claim_scores
import source_scores as scores


class SourceScores(unittest.TestCase):
    def setUp(self):
        self.counts = json.loads(Path(__file__).with_name("claim-counts.json").read_bytes())
        with Path(__file__).with_name("decision-votes.csv").open() as f:
            self.rows = {
                (r["case"], r["method"]): r for r in csv.DictReader(f) if r["method"] in "UVBDC"
            }
        for t in scores.CASES:
            for m, mark in (("S", "PP"), ("M", "FF")):
                self.rows[t, m] = dict(
                    case=t,
                    method=m,
                    valid="11",
                    parts=" ".join([mark] * self.counts[t]),
                    overall=mark,
                    extra="00",
                    bytes="30",
                    over="0",
                    fallback="0",
                )

    def summary(self):
        out, bad = scores.parse(self.rows.values(), self.counts)
        self.assertFalse(bad)
        return scores.summary(out, scores.previous(out), False)

    def test_published_baseline_and_paired_intervals(self):
        result = scores.report(self.rows.values(), self.counts)
        primary = result["primary"]
        self.assertEqual(result["regraded"], {})
        self.assertEqual(result["fallbacks"], ["h2-C"])
        self.assertEqual(result["over"], ["c2-U"])
        self.assertEqual(primary["recovery_candidates"], ["b1.1", "b2.2", "b2.3", "b3.2", "c3.4"])
        self.assertTrue(primary["numerical"])
        self.assertEqual(primary["rates"]["whole"]["parts"], 101 / 144)
        self.assertEqual(primary["rates"]["whole"]["extra"], 15 / 24)
        self.assertEqual(primary["rates"]["C"]["parts"], 103 / 144)
        self.assertEqual(primary["families"]["b"]["D"]["parts"], 1 / 3)
        self.assertEqual(primary["sources"]["history"], primary["families"]["h"])
        self.assertEqual(primary["sources"]["pasted"]["S"]["parts"], 1)
        self.assertEqual(set().union(*scores.SOURCES.values()), set(scores.CASES))
        self.assertEqual(sum(map(len, scores.SOURCES.values())), 12)
        self.assertEqual(result["intervals"]["M"]["parts"], [1, 1])
        # Check the draw order, endpoints and sign against the earlier scorer.
        _, data = self.summary()
        mapped = {t: dict(d, G=d["S"], longer=d["D"], R=d["C"]) for t, d in data.items()}
        original = claim_scores.intervals(mapped)
        for old, new in zip(("B", "longer", "R", "whole"), ("B", "D", "C", "whole"), strict=True):
            self.assertEqual(original[old], result["intervals"][new])

    def test_old_and_current_losses_and_grading_changes(self):
        self.rows["b1", "B"]["parts"] = "PP PP PP"
        self.rows["b1", "S"].update(parts="PF PP PP", overall="PF")
        self.rows["b2", "B"]["parts"] = "PP PF FF"
        self.rows["b3", "V"].update(parts="PP FP", overall="FF")
        self.rows["h2", "U"]["parts"] = "FF FF FF PF"  # reversed reviewer order
        result = scores.report(self.rows.values(), self.counts)
        self.assertEqual(result["regraded"]["b1-B.part1"], ["FF", "PP"])
        self.assertNotIn("h2-U.part4", result["regraded"])
        p = result["primary"]
        self.assertEqual(p["protected_losses"]["previous"]["S"], [])
        self.assertEqual(p["protected_losses"]["current"]["S"], ["b1.part1"])
        self.assertIn("b1.part1", p["whole_losses"]["previous"]["B"])
        self.assertNotIn("b1.part1", p["whole_losses"]["current"]["B"])
        self.assertEqual(p["recovery_candidates"], ["b2.3", "c3.4"])
        self.assertFalse(p["opportunities"]["b2.2"]["reconfirmed"])
        self.assertFalse(p["numerical"])

    def test_regrading_cannot_erase_earlier_shared_success(self):
        self.rows["b1", "B"]["parts"] = "FF PP FF"
        self.rows["b1", "S"].update(parts="PP PP FF", overall="FF")
        primary, _ = self.summary()
        self.assertEqual(primary["protected_losses"]["current"]["S"], [])
        self.assertEqual(primary["protected_losses"]["previous"]["S"], ["b1.part3"])
        self.assertFalse(primary["gates"]["no_protected_losses"])

    def test_overall_losses_and_unsupported_claims(self):
        self.rows["p2", "S"].update(overall="PT")
        self.rows["p3", "S"].update(overall="FP", extra="10")
        self.rows["h1", "S"]["over"] = "1"
        result = scores.report(self.rows.values(), self.counts)
        p = result["primary"]
        self.assertEqual(p["rates"]["S"]["parts"], 1)
        self.assertEqual(p["rates"]["S"]["substance"], 11 / 12)
        self.assertEqual(p["rates"]["S"]["complete"], 10 / 12)
        self.assertEqual(p["rates"]["S"]["extra"], 1 / 12)
        self.assertEqual(result["split_extra"], ["p3-S"])
        self.assertFalse(p["gates"]["extra"])
        self.assertEqual(result["stress"]["rates"]["S"]["parts"], 11 / 12)
        for m in "UVB":
            self.rows["p2", m].update(overall="PP", parts="PP PP", extra="00")
        p, _ = self.summary()
        self.assertIn("p2.complete", p["protected_losses"]["current"]["S"])
        self.assertNotIn("p2.substance", p["protected_losses"]["current"]["S"])

    def test_missing_split_fallback_and_single_entry_are_ineligible(self):
        self.rows["b1", "M"]["bytes"] = "0"
        self.rows["c1", "M"]["parts"] = "FP FF FF FF"
        self.rows["c2", "M"] = dict(self.rows["c2", "D"], method="M", fallback="1")
        self.rows["b3", "S"] = dict(self.rows["b3", "D"], method="S", fallback="1")
        self.rows["c3", "S"].update(parts="FF FF FF FF", overall="FF", bytes="0", fallback="1")
        p, _ = self.summary()
        self.assertEqual(p["two_file_candidates"], ["c1.2", "c1.3", "c1.4"])
        self.assertEqual(p["recovery_candidates"], ["b1.1", "b2.2", "b2.3"])
        self.rows["b1", "B"]["parts"] = "FP PP PP"
        p, _ = self.summary()
        self.assertFalse(p["gates"]["two_recovery_requests"])

    def test_withheld_and_malformed_votes(self):
        for m in scores.METHODS:
            self.rows["p1", m].update(valid="01", overall="AF", parts="AF AF", extra="00")
        result = scores.report(self.rows.values(), self.counts)
        self.assertEqual(result, dict(invalid=["p1"], comparison=None))
        self.assertEqual(scores.conclusion(result, {}, {}), dict(withheld=["p1"], advance=None))
        rows = list(self.rows.values())
        for bad in (rows[1:], rows + rows[:1]):
            with self.assertRaises(ValueError):
                scores.parse(bad, self.counts)
        for method, field, value in (
            ("M", "fallback", "1"),
            ("D", "fallback", "1"),
            ("S", "bytes", "0"),
            ("S", "parts", "PP"),
            ("S", "extra", "11"),
            ("M", "method", "SM"),
        ):
            bad = self.rows.copy()
            bad["p2", method] = dict(bad["p2", method], **{field: value})
            with self.subTest(method=method, field=field), self.assertRaises(ValueError):
                scores.parse(bad.values(), self.counts)

    def test_previous_attempt_metadata_frozen(self):
        self.rows["b1", "B"]["bytes"] = "999"
        with self.assertRaises(ValueError):
            self.summary()

    def test_offsetting_changes_and_ties(self):
        for t in scores.CASES:
            self.rows[t, "M"] = dict(self.rows[t, "S"], method="M")
        self.rows["c1", "M"].update(parts="FF PP PP PP", overall="FF", extra="10")
        self.rows["c1", "S"].update(parts="PP FF PP PP", overall="FF")
        p, _ = self.summary()
        self.assertEqual(
            p["changes"]["S-M"],
            dict(gains=["c1.part1"], losses=["c1.part2"], added_extra=[], removed_extra=["c1"]),
        )
        self.assertTrue(p["gates"]["two_file_gain"])
        self.assertFalse(p["gates"]["higher_parts"])
        self.assertFalse(p["numerical"])


class Process(unittest.TestCase):
    def setUp(self):
        self.scores = dict(
            primary=dict(
                numerical=True,
                recovery_candidates=["b1.1", "b2.2", "b2.3"],
                two_file_candidates=["b1.1"],
                cases={t: dict(failed_both=[""] * 3) for t in scores.CASES},
            )
        )
        self.audits, self.votes = {}, {}
        for t in scores.CASES:
            record = dict(
                quote="one two aaa", statement="example", ref=dict(ordinal=2, start=1, end=12)
            )
            self.audits[t] = dict(
                different_groups=True, different_prompts=True, quotes={"S": {"1": record}, "M": {}}
            )
            for reviewer in "12":
                self.votes[t + "-" + reviewer] = dict(
                    parts=[
                        dict(
                            S=dict(
                                sufficient="yes",
                                reader="correct",
                                packed="correct",
                                writer="correct",
                                new_misattribution="no",
                                improved_vs=["B", "M"],
                                used=[dict(id="1", words="one")],
                            ),
                            M=dict(
                                sufficient="yes",
                                reader="wrong",
                                packed="missed",
                                writer="missed",
                                new_misattribution="no",
                                improved_vs=[],
                                used=[],
                            ),
                        )
                        for _ in range(3)
                    ]
                )

    def decide(self):
        return scores.conclusion(self.scores, self.audits, self.votes)

    def test_only_agreed_words_and_improvement_count(self):
        self.assertEqual(self.decide()["advance"], "S")
        mark = self.votes["b1-1"]["parts"][0]["S"]
        mark["used"][0]["words"] = "two"
        split = self.decide()
        self.assertEqual(split["recovery_requests"], ["b2"])
        self.assertEqual(split["splits"]["b1.1-S"], ["used"])
        self.assertIn("b1.1", split["examine"])
        self.assertIsNone(split["advance"])
        mark["used"][0]["words"] = "one"
        mark["improved_vs"] = ["M"]
        self.assertIsNone(self.decide()["advance"])
        mark["improved_vs"] = ["B"]
        self.assertIsNone(self.decide()["advance"])
        for wrong in ("missing", "aa", ""):
            mark["used"][0]["words"] = wrong
            with self.assertRaises(ValueError):
                self.decide()

    def test_reader_vs_later_stages_and_misattribution(self):
        for field in ("different_groups", "different_prompts"):
            self.audits["b1"][field] = False
            self.assertIsNone(self.decide()["advance"])
            self.audits["b1"][field] = True
        mark = self.votes["b1-2"]["parts"][0]
        mark["M"]["reader"] = "correct"
        self.assertIsNone(self.decide()["advance"])
        mark["M"]["reader"] = "missed"
        mark["S"]["packed"] = "uncertain"
        self.assertIn("packed", self.decide()["uncertain"]["b1.1-S"])
        self.assertIsNone(self.decide()["advance"])
        mark["S"]["packed"] = "correct"
        for t in ("b1", "b2"):
            for reviewer in "12":
                self.votes[t + "-" + reviewer]["parts"][1]["S"]["new_misattribution"] = "yes"
        self.votes["c1-1"]["parts"][0]["S"]["new_misattribution"] = "yes"
        self.assertEqual(self.decide()["advance"], "S")
        self.votes["c1-2"]["parts"][1]["S"]["new_misattribution"] = "yes"
        self.assertEqual(self.decide()["vetoes"], {"b1.1": ["c1"]})
        self.assertIsNone(self.decide()["advance"])


if __name__ == "__main__":
    unittest.main()
