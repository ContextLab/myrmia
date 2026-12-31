"""A phrase can lead to a second passage without making the claim true."""

from dataclasses import replace
import unittest

from myrmia import ContentTree
from myrmia.content_access import Range
from myrmia.content_connections import connections
from myrmia.content_findings import Finding


class ConnectionTests(unittest.TestCase):
    quote = "Try the striped card first."

    def setUp(self):
        self.tree = ContentTree(":memory:", page_bytes=8, fanout=2)
        self.addCleanup(self.tree.close)

    def finding(self, note, *documents):
        group = []
        for n, text in enumerate([self.quote, *documents], 1):
            snapshot = self.tree.append("file", "a", text)
            source = self.tree.source(snapshot, n - 1)
            group.append(Range(n, source.key, 0, source.size, "file", "a"))
        request = self.tree.append("prompt", "User", "Which one?")
        return Finding(
            request,
            snapshot,
            "read 1",
            tuple(group),
            self.quote,
            note,
            "direct",
            (group[0],),
            False,
        )

    def phrases(self, finding):
        return [
            (
                finding.relation.encode()[c.relation_start : c.relation_end].decode(),
                c.source.ordinal,
                self.tree.read(c.source.key, c.source.start, c.source.end).decode(),
                c.other_entry,
            )
            for c in connections(self.tree, finding)
        ]

    def test_identifier_unicode_and_original_offsets(self):
        f = self.finding(
            "🔍 Straße 2A. Use AB_09.PNG.", "We named it ab_09.png", "STRASSE — 2a opens."
        )
        self.tree.append("response", "Assistant", "Use AB_09.PNG.")
        self.assertEqual(
            self.phrases(f),
            [
                ("Straße 2A", 3, "STRASSE — 2a", True),
                ("2A", 3, "2a", True),
                ("AB_09.PNG", 2, "ab_09.png", True),
            ],
        )
        self.assertEqual(self.phrases(replace(f, matches=())), [])

    def test_repeat_with_distinct_ordinal_is_ambiguous(self):
        f = self.finding("Bring blue ink B4", "blue ink B4", "blue ink B4")
        self.assertEqual(self.phrases(f), [])

    def test_overlapping_matches_and_overlapping_windows(self):
        f = self.finding("blue blue. X3", "blue blue blue", "Use X3 here.")
        self.assertEqual(
            self.phrases(replace(f, group=f.group + (replace(f.group[-1], start=2),))),
            [("X3", 3, "X3", True)],
        )

    def test_same_entry_and_phrase_level_exclusion(self):
        self.quote = "Red card, blue ink. Red ink came later."
        f = self.finding("Red ink came later.", "Red card.")
        r = replace(f.group[0], end=len("Red card, blue ink"))
        f = replace(f, matches=(r,), quote="Red card blue ink")
        self.assertEqual(self.phrases(f)[0], ("Red ink came later", 1, "Red ink came later", False))
        self.assertEqual(self.phrases(replace(f, relation="Blue ink")), [])

    def test_no_join_across_cuts_or_partial_words(self):
        f = self.finding("red fox. X8. A4", "red", "fox", "XX8 later A45")
        group = f.group[:-1] + (replace(f.group[-1], start=1, end=f.group[-1].end - 1),)
        self.assertEqual(self.phrases(replace(f, group=group)), [])

    def test_never_substitute_an_ambiguous_shorter_run(self):
        f = self.finding(
            "blue house number", "blue house number", "blue house number", "blue house"
        )
        self.assertEqual(self.phrases(f), [])

    def test_longest_run_can_disambiguate_repeated_prefix(self):
        f = self.finding("the red house", "the red house", "the red sign")
        self.assertEqual(
            self.phrases(f),
            [("the red house", 2, "the red house", True), ("red house", 2, "red house", True)],
        )
