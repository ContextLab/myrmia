"""Offline public checks for the closed QASPER format trial."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks.long_papers import format_analysis as analysis
from benchmarks.long_papers import format_reader as reader
from benchmarks.long_papers import grade


class Published(TestCase):
    def test_scores_and_calls(self):
        scores = reader.load(reader.PUBLIC / "results.json")
        proof = reader.load(reader.PUBLIC / "proof.json")
        self.assertEqual(
            reader.trial.digest((reader.PUBLIC / "results.json").read_bytes()),
            proof["grades/results.json"],
        )
        report = reader.load(reader.PUBLIC / "analysis.json")
        rows = scores["rows"]
        self.assertTrue(scores["complete"])
        self.assertEqual(scores["summary"], grade.metrics(rows, automatic=False, arms="APD"))
        records = report["assignments"]
        self.assertEqual(report["paired"], analysis.compare(records))
        calls = 0
        for i, row in enumerate(rows):
            for arm in "APD":
                key = f"{i}-{arm}"
                score, data = row[arm], records[key]
                self.assertEqual(proof[f"series/{key}/capture.json"], score["digest"])
                self.assertFalse(data["strict"])
                self.assertEqual(score["returned"], data["outcome"] != "absent")
                calls += score["calls"]
                if arm == "D":
                    self.assertEqual(score["calls"], 1)
                    continue
                self.assertEqual(len(data["calls"]), score["calls"])
                self.assertEqual(data["remaining"] + score["calls"], 16)
                self.assertEqual(data["audited_clean"], score["process"]["clean"])
                for field in ("input", "cached", "generated"):
                    self.assertEqual(sum(v[field] for v in data["tokens"].values()), score[field])
                self.assertEqual(
                    data["remaining"],
                    data["spare"]
                    - len(data["extra_calls"])
                    + len(data["releases"])
                    + data["unfilled"],
                )
        self.assertEqual(calls, 149)
        self.assertEqual([report["local"][a]["corrections"] for a in "AP"], [1, 0])
        self.assertEqual([records[f"5-{a}"]["pairs"] for a in "AP"], [1, 0])
        self.assertEqual(len(report["answers"]), 4)
        self.assertEqual(set(report["adjudications"]), {"2-D"})
        self.assertEqual(len(report["review_turns"]), 10)
        for turn in report["review_turns"].values():
            self.assertEqual(len(turn["votes"]), 3)
            self.assertEqual(turn["majority"], analysis.majority(turn["votes"]))
        with self.assertRaises(AssertionError):
            analysis.compare(dict(list(records.items())[:-1]))

    def test_partial_coverage(self):
        cases = {"0-D": {"arm": "D", "status": "quarantined"}}
        result = analysis.analyze(cases, {}, {}, {})
        self.assertFalse(result["assignments"])
        self.assertNotIn("paired", result)
        self.assertNotIn("local", result)

    def test_blind_packet_order_and_votes(self):
        with TemporaryDirectory() as tmp, patch.object(analysis, "ROOT", Path(tmp)):
            grades = Path(tmp) / "grades"
            grades.mkdir()
            (grades / "guides.json").write_text(json.dumps(reader.guides()))
            (grades / "key-0.json").write_text('["B","A"]')
            folder = Path(tmp) / "reader-0"
            folder.mkdir()
            inputs = {"A": "first", "B": "second"}
            blind = folder / "blind.json"
            blind.write_text('["second","first"]')
            votes = folder / "votes.json"
            item = {"supported": True, "missing_visual": False, "reason": "cited", "index": 0}
            other = dict(item, index=1, supported=False)
            votes.write_text(json.dumps([other, item]))
            result = analysis.readings("reader", inputs, 1)
            self.assertTrue(result["B"][0]["supported"])
            self.assertFalse(result["A"][0]["supported"])
            blind.write_text('["first","second"]')
            with self.assertRaises(AssertionError):
                analysis.readings("reader", inputs, 1)
            blind.write_text('["second","first"]')
            for bad in ([item], [item, item], [item, dict(other, supported="false")]):
                votes.write_text(json.dumps(bad))
                with self.assertRaises((AssertionError, ValueError)):
                    analysis.readings("reader", inputs, 1)
