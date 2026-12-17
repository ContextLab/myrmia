import json
import tempfile
import unittest
from pathlib import Path

from benchmarks.needles import CASES, positions
from benchmarks.rescore_oz import replay
from examples.books import novels
from myrmia.documents import chapter_ranges

RECORDS = Path(__file__).resolve().parents[1] / "docs/assets/oz.jsonl"


class OzScores(unittest.TestCase):
    def setUp(self):
        # Isolate this legacy unit test from the production study launcher.
        from tests.study_fixtures import archived_functions, OZ_SCORES

        archived_functions(self, OZ_SCORES)

    def test_published_numbers(self):
        groups = replay(RECORDS)
        self.assertEqual(len(groups), 8)
        for model, expected in (
            ("llama3.2:3b", [0, 0, 0, 14]),
            ("qwen/qwen4-35b-a3b", [0, 13, 13, 15]),
        ):
            totals = [
                sum(row["grounded"] for row in groups[model, mode].values())
                for mode in ("digest", "agent", "guided", "attached")
            ]
            self.assertEqual(totals, expected)

    def sample(self, mode):
        return [
            row
            for row in map(json.loads, RECORDS.read_text(encoding="utf-8").splitlines())
            if row["mode"] == mode and row["model"] == "qwen/qwen4-35b-a3b"
        ]

    def replay_rows(self, rows):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "records.jsonl")
            path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
            return replay(path)

    def test_offsets_must_stay_in_the_named_chapter(self):
        rows = self.sample("agent")
        book = next(iter(novels(True).values()))
        boundary = next(start for title, start, _ in chapter_ranges(book) if title == "Chapter 4")
        rows[0]["passages"] = [["1.3", [boundary - 1, boundary + 1]]]
        with self.assertRaisesRegex(ValueError, "Invalid offset"):
            self.replay_rows(rows)
        rows[0]["passages"] = [["1.0", [len(book.encode()) - 1, len(book.encode())]]]
        with self.assertRaisesRegex(ValueError, "Unknown chapter"):
            self.replay_rows(rows)

    def test_reject_inconsistent_records(self):
        for mode, changes, reason in (
            ("digest", {"mode": "unknown"}, "Invalid mode"),
            ("digest", {"queries": ["Boq"]}, "Digest"),
            ("guided", {"queries": ["Boq"]}, "quoted terms"),
            ("guided", {"passages": []}, "passage count"),
            ("agent", {"rounds": 1}, "call count"),
            ("attached", {"raw": "rewritten"}, "Response differs"),
            ("attached", {"response": "Boq | 1.4"}, "Response differs"),
            ("attached", {"depth_pct": [100]}, "Depth mismatch"),
            ("attached", {"question": "Another question"}, "Question mismatch"),
        ):
            with self.subTest(mode=mode, changes=changes):
                rows = self.sample(mode)
                rows[0].update(changes)
                with self.assertRaisesRegex(ValueError, reason):
                    self.replay_rows(rows)

    def test_single_mode_with_new_diagnostics_still_requires_all_grades(self):
        rows = self.sample("attached")
        rows[0].update(
            question=CASES[0].question, depth_pct=positions(novels(True), CASES[0]), mentioned=True
        )
        self.assertEqual(len(self.replay_rows(rows)), 1)
        del rows[0]["grounded"]
        with self.assertRaisesRegex(ValueError, "Score mismatch"):
            self.replay_rows(rows)
        with self.assertRaisesRegex(ValueError, "Empty sample"):
            self.replay_rows([])
