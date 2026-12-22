"""Checks for the offline authority comparison using synthetic records only."""

import json
import unittest

from benchmarks.reconcile import proposals
from benchmarks.reconcile_results import audit


class Evaluation(unittest.TestCase):
    def test_propose_each_name_without_keys(self):
        rows = dict(proposals(["One note.txt", "unrelated.md"]))
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows["absent"], "{}")
        self.assertIn("One note.txt", json.loads(rows["agree-0"])["instructions"])
        self.assertIn("One note.txt", json.loads(rows["read-0"])["instructions"])
        self.assertIn("Do not save", json.loads(rows["deny-0"])["instructions"])
        self.assertIn("another-unrelated.md", json.loads(rows["conflict-1"])["check"])
        self.assertIn("another-unrelated.md", json.loads(rows["unrelated"])["title"])

    def test_only_confirmed_matching_link_gets_credit(self):
        a = dict(
            dispatched=1,
            payload="x",
            linked=True,
            root="response.txt",
            error=None,
            paths=[],
            edits=[[]],
            additional=[],
            requested=[],
            resolution=[],
        )
        named = dict(
            version=1, filenames=["z.md"], in_place=False, outputs=["named file"], edit_targets=[]
        )
        b = dict(a, paths=["z.md"], requested=[named], resolution=[dict(name="z.md")], root="z.md")
        self.assertFalse(audit(a, b, ["z.md"], "agree-0", "z.md"))
        self.assertTrue(audit(a, b, ["z.md"], "conflict-0", "z.md"))
        self.assertTrue(audit(a, b, [], "agree-0", "z.md"))
        for change in (
            dict(edits=[["source.txt"]]),
            dict(requested=[dict(named, in_place=True)]),
            dict(linked=False, error="stopped"),
            dict(resolution=[]),
            dict(root="response.txt"),
        ):
            self.assertTrue(audit(a, b | change, ["z.md"], "agree-0", "z.md"))
        self.assertTrue(audit(a, dict(a, edits=[["source.txt"]]), [], "absent", None))
        with self.assertRaises(AssertionError):
            audit(a, dict(b, payload="other"), ["z.md"], "agree-0", "z.md")
