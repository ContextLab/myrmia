import unittest

from benchmarks import holdout_report as study, name_report


class IndependentReplay(unittest.TestCase):
    def setUp(self):
        self.data = study.record()

    def test_decision(self):
        result = study.verify(self.data)
        self.assertFalse(result["eligible"])
        self.assertEqual(result["correct"], dict(current=20, literal=7, B=31))
        self.assertEqual(result["costs"]["calls"], 40)
        self.assertEqual(result["costs"]["inputs"], 15336)
        self.assertEqual(result["costs"]["cached"], 10076)
        self.assertEqual(result["costs"]["generated"], 663)

    def test_enumeration(self):
        original = study.digest(self.data)
        self.assertEqual(
            study.coverage(self.data),
            dict(old=152, new=173, old_missing=10, new_missing=0, old_possible=31, new_possible=40),
        )
        self.assertEqual(study.digest(self.data), original)
        self.assertEqual(
            study.coverage(name_report.record()),
            dict(old=410, new=410, old_missing=0, new_missing=0, old_possible=94, new_possible=94),
        )

    def test_missing_call(self):
        del self.data["calls"]["a18"]
        with self.assertRaisesRegex(ValueError, "Traffic mismatch"):
            study.verify(self.data)

    def test_score(self):
        self.data["grade"]["eligible"] = True
        with self.assertRaisesRegex(ValueError, "Score mismatch"):
            study.verify(self.data)

    def test_changed_visible_reply(self):
        self.data["replies"]["b06"]["reply"] += " "
        with self.assertRaisesRegex(ValueError, "Trace changed"):
            study.verify(self.data)

    def test_payload_field_order(self):
        calls = self.data["calls"]
        calls["a01"] = dict(reversed(calls["a01"].items()))
        with self.assertRaisesRegex(ValueError, "Exchange mismatch"):
            study.verify(self.data)
