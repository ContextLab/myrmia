"""Post-run location checks cannot splice gaps or resolve repeated words by guessing."""

import unittest

from claim_locations import matches


class Locations(unittest.TestCase):
    def test_utf8_entry_and_local_position_are_separate(self):
        shown = [(dict(ordinal=3, start=33), "📚texte".encode())]
        self.assertEqual(list(matches(shown, "texte")), [(1, 3, 37, 42)])
        self.assertEqual(list(matches(shown, "Texte")), [])

    def test_all_overlaps_and_occurrences(self):
        parts = [(dict(ordinal=2, start=7), b"ooo"), (dict(ordinal=4, start=8), b"oo")]
        self.assertEqual(list(matches(parts, "oo")), [(1, 2, 7, 9), (1, 2, 8, 10), (2, 4, 8, 10)])
        self.assertFalse(list(matches(parts, "oooo")))
        self.assertFalse(list(matches(parts, "")))


if __name__ == "__main__":
    unittest.main()
