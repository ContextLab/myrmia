"""No model or recordings required."""

from dataclasses import replace
import unittest

from handoff import TooLarge, expand, framing, remarks, views
from myrmia import ContentTree
from myrmia.content_access import Range
from myrmia.content_findings import Finding
from myrmia.content_work import Job


class HandoffTests(unittest.TestCase):
    def setUp(self):
        tree = ContentTree(":memory:", page_bytes=23)
        self.tree = tree
        self.addCleanup(tree.close)
        self.job = Job("What happened?")
        text = "☀" * 300 + "at noon" + "🦉" * 300
        for _ in range(2):
            snapshot = tree.append("file", "story", text)
        request = tree.append("prompt", "User", self.job.goal)
        ref = Range(1, tree.source(snapshot, 0).key, 900, 907, "file", "story")
        self.ref = ref
        both = (ref, replace(ref, ordinal=2))
        self.f = Finding(
            request, snapshot, "read 1", both, "at noon", 'first\n"second"', "related", both, False
        )
        self.count = lambda text: len(text.encode())

    def test_alternatives_notes_and_control(self):
        more = replace(self.f, relation="another", strength="direct", matches=(self.ref,))
        missing = replace(self.f, relation="not here", matches=())
        findings = [self.f, more, missing]
        result = views(self.tree, self.job, findings, self.count)
        plain, annotated, extra = [result[k] for k in "INX"]
        self.assertEqual(plain.ranges, annotated.ranges)
        self.assertEqual([r.ordinal for r in plain.ranges], [1, 2])
        self.assertGreaterEqual(extra.radius, plain.radius)
        self.assertLessEqual(extra.tokens, annotated.tokens)
        self.assertLessEqual(annotated.tokens, 2816)
        self.assertIn('1@900 or 2@900 "first\\n\\"second\\""', annotated.prompt)
        self.assertNotIn("another", plain.prompt)
        self.assertNotIn("not here", annotated.prompt)
        self.assertEqual(annotated.prompt.replace(remarks(findings), ""), plain.prompt)
        for r, x in zip(plain.ranges, extra.ranges, strict=True):
            self.assertTrue(x.start <= r.start < 900 < 907 < r.end <= x.end)
            self.assertIn(r.label() + self.tree.read(r.key, r.start, r.end).decode(), plain.prompt)
        viable = []
        for radius in range(plain.radius, 2817, 16):
            a, b = framing(self.job)
            msg = a
            for ref in self.f.matches:
                r = expand(self.tree, ref, radius)
                msg += r.label() + self.tree.read(r.key, r.start, r.end).decode()
            cost = self.count(msg + b)
            if cost <= annotated.tokens:
                viable.append((cost, radius))
        self.assertEqual(max(viable), (extra.tokens, extra.radius))

    def test_omit_incomplete_utf8_and_keep_anchors(self):
        for radius, lo, hi in [
            (0, 900, 907),
            (2, 900, 907),
            (3, 897, 907),
            (4, 897, 911),
            (6, 894, 911),
        ]:
            self.assertEqual(
                expand(self.tree, self.ref, radius), replace(self.ref, start=lo, end=hi)
            )

    def test_no_silent_dropping(self):
        for f in [replace(self.f, relation="A" * 3000), replace(self.f, matches=())]:
            with self.assertRaises(TooLarge):
                views(self.tree, self.job, [f], self.count)
        with self.assertRaises(ValueError):
            views(self.tree, self.job, [self.f, replace(self.f, request="other")], self.count)


if __name__ == "__main__":
    unittest.main()
