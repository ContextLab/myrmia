"""The same grades count once in each of two comparisons."""

import unittest
import decision_scores as scores


class Decision(unittest.TestCase):
    def setUp(self):
        self.counts = dict.fromkeys(scores.CASES, 2)
        self.rows = {
            (t, m): dict(
                case=t,
                method=m,
                valid="11",
                parts="FF FF",
                overall="FF",
                extra="00",
                bytes="10",
                over="0",
                fallback="0",
            )
            for t in scores.CASES
            for m in scores.METHODS
        }
        self.answers = dict.fromkeys(scores.METHODS, "answer")
        self.events = {
            m: [dict(action="collect" if m in "DT" else "delivery", fallback=False)] for m in "DTCR"
        }
        for t in scores.CASES:
            self.rows[t, "D"].update(parts="PP PP", overall="PP")

    def test_names_and_distinct_controls(self):
        self.rows["b1", "T"].update(parts="PP FP", overall="FF")
        self.rows["b1", "D"]["over"] = "1"
        both = scores.report(self.rows.values(), self.counts)
        d = both["D"]
        self.assertEqual(d["primary"]["rates"]["D"]["parts"], 1)
        self.assertEqual(d["stress"]["rates"]["D"]["parts"], 11 / 12)
        self.assertAlmostEqual(d["primary"]["rates"]["T"]["parts"], 1 / 24)
        self.assertEqual(both["C"]["primary"]["rates"]["R"]["parts"], 0)
        self.assertNotIn("R", d["intervals"])
        self.assertTrue(d["primary"]["numerical"])
        self.assertFalse(both["C"]["primary"]["numerical"])
        self.assertEqual(scores.eligible(both, "b1", self.answers, self.events, "D"), [])
        self.assertEqual(scores.eligible(both, "c1", self.answers, self.events, "D"), [1, 2])
        self.events["T"][0]["fallback"] = True
        self.assertEqual(scores.eligible(both, "c1", self.answers, self.events, "D"), [])

    def test_withheld_is_distinct_from_failure(self):
        scoreset = dict.fromkeys("DC", dict(invalid=["b1"], comparison=None))
        votes = {t + "-" + i: {} for t in scores.CASES for i in "12"}
        self.assertEqual(
            scores.conclusion(scoreset, {}, votes), dict(withheld=["b1"], advance=None)
        )

    def test_invalid_fallback(self):
        self.rows["h2", "D"]["fallback"] = "1"
        with self.assertRaises(ValueError):
            scores.report(self.rows.values(), self.counts)

    def test_agreement_requires_the_same_words(self):
        reviews = {}
        audit = {}
        for t in scores.CASES:
            audit[t] = dict(D=dict(new=[1], harm=[]), quotes={"D": {"1": {"new": [[1, 8]]}}})
            for suffix in "12":
                words = "here" if t == "p1" or suffix == "1" else "else"
                reviews[t + "-" + suffix] = dict(
                    parts=[dict(D=dict(new=[dict(id="1", words=words)], harm=[]))]
                )
        scoreset = dict(D=dict(primary=dict(numerical=True)))
        scoreset["C"] = {"primary": {"numerical": False}}
        for item in audit.values():
            item["C"] = {"new": [], "harm": []}
        result = scores.conclusion(scoreset, audit, reviews)
        self.assertIsNone(result["advance"])
        self.assertEqual(result["D"]["families"], ["p"])
        reviews["h2-2"] = reviews["h2-1"]
        self.assertEqual(scores.conclusion(scoreset, audit, reviews)["advance"], "D")

    def test_direct_excludes_visible_bytes_and_recovered_task(self):
        ref = dict(ordinal=3, key="k", start=1, end=12)
        ordinary = [
            dict(action="ranges", path="answer", ranges=[dict(ref, start=3, end=7)]),
            dict(action="task", slices=[dict(ref, start=10)]),
        ]
        logs = dict(
            C=ordinary,
            R=ordinary,
            T=[],
            D=[
                dict(action="collect", direct=[ref], fallback=None),
                dict(action="ranges", path="collected", ranges=[ref]),
            ],
        )
        self.assertEqual(scores.evidence(logs)["D"]["1"]["new"], [(1, 3), (7, 10)])
        logs["D"][1]["ranges"] = []
        with self.assertRaises(ValueError):
            scores.evidence(logs)


if __name__ == "__main__":
    unittest.main()
