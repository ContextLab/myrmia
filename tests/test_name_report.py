import unittest

from benchmarks import name_report as study


class Replay(unittest.TestCase):
    def setUp(self):
        self.data = study.record()

    def test_account(self):
        result = study.verify(self.data)
        self.assertEqual(result["winner"], "B")
        self.assertEqual(result["correct"], dict(A=91, B=92, current=51, literal=62))
        self.assertEqual(sum(s["calls"] for s in result["costs"].values()), 188)

    def test_original_predictions(self):
        self.data["grade"]["results"][0]["results"]["current"]["paths"] = []
        with self.assertRaisesRegex(ValueError, "Changed score"):
            study.verify(self.data)

    def test_reply(self):
        self.data["replies"]["dev14-B"]["reply"] = '{"m0":"brief.md","m1":"talking-points.txt"}'
        with self.assertRaisesRegex(ValueError, "Changed score"):
            study.verify(self.data)

    def test_request(self):
        self.data["calls"]["dev01-A"]["messages"][1]["content"] = "x"
        with self.assertRaisesRegex(ValueError, "Call mismatch"):
            study.verify(self.data)

    def test_cache(self):
        self.data["replies"]["dev14-A"]["usage"]["prompt_tokens_details"]["cached_tokens"] = 100000
        with self.assertRaisesRegex(ValueError, "Invalid usage"):
            study.verify(self.data)

    def test_payload_field_order(self):
        calls = self.data["calls"]
        calls["smoke-A"] = dict(reversed(calls["smoke-A"].items()))
        with self.assertRaisesRegex(ValueError, "Unmatched reply"):
            study.verify(self.data)
