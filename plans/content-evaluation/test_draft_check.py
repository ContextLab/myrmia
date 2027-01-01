import unittest
import json
from dataclasses import replace

from myrmia import ContentTree
from second_reading import originals
from draft_check import verify_reply
from score_draft_check import hit, score


class Locations(unittest.TestCase):
    def setUp(self):
        self.db = ContentTree(":memory:", page_bytes=5)
        self.addCleanup(self.db.close)
        for _ in range(2):
            self.root = self.db.append("file", "a", "é😀abababa\nend.\n …")
        self.sources = list(originals(self.db, self.root))
        self.good = dict(quote="😀ab", change="check", entry=2)

    def run_reply(self, rows, ranges=None, finish="stop"):
        text = rows if isinstance(rows, str) else json.dumps(rows, ensure_ascii=True)
        return verify_reply(
            self.db, self.root, ranges or self.sources, dict(finish=finish, text=text)
        )

    def test_bytes(self):
        result = self.run_reply([self.good, dict(self.good, quote="aba")])
        valid, bad = result["items"]
        self.assertEqual((valid["ordinal"], valid["start"], valid["end"]), (2, 2, 8))
        self.assertEqual(bad["error"], "ambiguous")
        self.assertEqual(self.run_reply([])["status"], "empty")

    def test_gap_and_no_normalization(self):
        r = self.sources[1]
        self.assertEqual(
            self.run_reply([self.good], [replace(r, end=6), replace(r, start=7)])["items"][0][
                "error"
            ],
            "not found",
        )
        for change, reason in [
            (dict(quote=" 😀ab"), "not found"),
            (dict(quote="é😀AB"), "not found"),
            (dict(quote="e\u0301😀"), "not found"),
            (dict(quote="\ud800"), "invalid text"),
            (dict(quote="😀"), "no words or change"),
            (dict(change="\t"), "no words or change"),
            (dict(entry=3), "unknown entry"),
            (dict(entry=True), "shape"),
            (dict(extra=""), "shape"),
        ]:
            bad, valid = self.run_reply([dict(self.good, **change), self.good])["items"]
            self.assertEqual(bad["error"], reason)
            self.assertEqual(valid["quote"], self.good["quote"])

    def test_one_unseen_byte_within_mark(self):
        seen = [(1, 0, 4), (1, 4, 9), (1, 11, 14)]
        mark = 1, 6, 10
        self.assertTrue(hit(mark, [(1, 9, 10)], seen))
        self.assertTrue(hit(mark, [(1, 0, 13)], seen))
        self.assertFalse(hit(mark, [(1, 0, 9), (1, 10, 12), (2, 9, 10)], seen))

    def test_unclosed(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as path:
            with self.assertRaises(FileNotFoundError):
                score(Path(path))

    def test_invalid(self):
        self.assertEqual(self.run_reply([self.good], finish="length")["status"], "cutoff")
        for raw in ['[{"a":1,"a":2}]', "[NaN]", ""]:
            self.assertEqual(self.run_reply(raw)["status"], "invalid JSON")
        for value in [[self.good] * 3, {}]:
            self.assertEqual(self.run_reply(value)["status"], "invalid array")


if __name__ == "__main__":
    unittest.main()
