"""Check the evidence counts independently of the answer marks."""

import unittest
from decision_audit import availability, opportunities, occurrences


class Audit(unittest.TestCase):
    def test_missing_unanimity(self):
        v = [dict(id="2", words="passage")]
        self.assertEqual(availability(v, v), "yes")
        self.assertEqual(availability(v, [dict(id="1", words="passage")]), "uncertain")
        self.assertEqual(availability(v, "absent"), "uncertain")
        self.assertEqual(availability("absent", "absent"), "no")

    def test_count_cumulative_in_each_family(self):
        base = dict(
            method="C",
            case="b1",
            changed=1,
            new_spans=2,
            finished=1,
            missed=1,
            available="yes",
            passed=1,
            agreed=1,
        )
        rows = [
            base,
            dict(base, available="uncertain"),
            dict(base, missed=0),
            dict(base, changed=0),
            dict(base, method="D", new_spans=0),
        ]
        out = opportunities(rows)
        self.assertEqual(
            out["C", "b"], dict(all=4, changed=3, new=3, missed=2, available=1, passed=1, agreed=1)
        )
        self.assertEqual(out["D", "b"], dict(all=1, changed=1))

    def test_count_neighbors_only_when_delivered(self):
        excerpt = dict(ordinal=1, key="src", start=21, end=38)
        quote = dict(ref=excerpt, before="é", after="…")
        log = [
            dict(action="ranges", path="answer", ranges=[excerpt]),
            dict(action="work", prompt="first"),
            dict(action="finding", path="point 1", result=dict(evidence=[quote])),
            dict(action="pack", path="point 1", included=True),
            dict(action="compose", prompt="second"),
            dict(action="delivery", fallback=False),
        ]
        self.assertEqual(occurrences(log), [dict(excerpt, start=19, end=41)])
        log[-1]["fallback"] = True
        self.assertEqual(occurrences(log), [excerpt])


if __name__ == "__main__":
    unittest.main()
