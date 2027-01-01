import unittest

from claim_trace import CASES, unseen, eligible, passages, conclusion


def point():
    ref = dict(ordinal=2, key="abc", start=10, end=17, kind="prompt", name="User")
    note = dict(ref=ref, quote="héllo!", before="long", after=" ago")
    return [
        dict(action="ranges", path="answer", ranges=[dict(ref, start=0, end=10)]),
        dict(action="task", slices=[dict(ref, start=13, end=100)]),
        dict(action="finding", path="point 1", status="located", result=dict(evidence=[note])),
        dict(action="pack", path="point 1", included=True),
        dict(action="delivery", fallback=False),
    ]


class Traces(unittest.TestCase):
    def test_exclude_visible_request_and_occurrences(self):
        events = point()
        q = passages(events)["1.1"]
        self.assertEqual(q["new"], [(10, 13)])
        self.assertEqual(q["including_context"], q["new"])
        ref = q["ref"]
        self.assertEqual(unseen(ref, [dict(ref, ordinal=1)]), [(10, 17)])
        self.assertEqual(unseen(ref, [ref]), [])
        events[-2]["included"] = False
        self.assertFalse(passages(events))

    def test_no_fallback_or_shared_success(self):
        scores = dict(
            primary=dict(
                cases={
                    "h2": dict(
                        failed_both={"part1": "BAR", "part2": "BR", "part3": "AR", "part4": "BA"},
                        passes={"part1": "UG", "part2": "GA", "part3": "GB", "part4": "GR"},
                    )
                }
            )
        )
        answers = dict.fromkeys("BARG", "finished")
        events = {m: point() for m in "GR"}
        self.assertEqual(eligible("h2", scores, answers, events), [1])
        self.assertEqual(eligible("h2", scores, dict(answers, A=None), events), [])
        # R splits the grade. A non-pass is insufficient for unanimous failure.
        case = scores["primary"]["cases"]["h2"]
        case["failed_both"]["part1"] = "BA"
        self.assertFalse(eligible("h2", scores, answers, events))
        case["failed_both"]["part1"] = "BAR"
        events["R"][-1]["fallback"] = True
        self.assertFalse(eligible("h2", scores, answers, events))

    def test_agree_on_same_part_and_quote_in_distinct_families(self):
        scores = dict(primary=dict(numerical=True))
        audits = {c: dict(eligible=[1], losses=[], quotes={"G": passages(point())}) for c in CASES}
        reviews = {c + "-" + i: dict(parts=[dict(new=[], harm=[])]) for c in CASES for i in "12"}
        for key in ("h1-1", "h1-2", "h2-1", "h2-2", "p2-1"):
            reviews[key]["parts"][0]["new"] = ["1.1"]
        self.assertFalse(conclusion(scores, audits, reviews)["pursue_confirmation"])
        reviews["p2-2"]["parts"][0]["new"] = ["1.1"]
        self.assertTrue(conclusion(scores, audits, reviews)["pursue_confirmation"])
        audits["c2"].update(eligible=[], losses=[1])
        for i in "12":
            reviews["c2-" + i]["parts"][0]["harm"] = ["1.1"]
        self.assertEqual(conclusion(scores, audits, reviews)["losses"], {"c2.1": ["1.1"]})
        scores["primary"]["numerical"] = False
        self.assertFalse(conclusion(scores, audits, reviews)["pursue_confirmation"])


if __name__ == "__main__":
    unittest.main()
