"""Chronological controls for the observational generation scenarios."""

import unittest

from myrmia import phases


def predict(counts, allowance=5, limit=500):
    samples = [(300, 1.0, n, n / 10, 0.1) for n in counts]
    return phases.forecast(samples, 300, limit, allowance)


class LengthTests(unittest.TestCase):
    def test_short_and_long_following_outlier(self):
        history = [10, 12, 14, 16, 18, 20, 22, 24, 200]
        for actual in (11, 300):
            expected = predict(history)
            risk = expected["length"]
            self.assertEqual(risk["fit_tokens"], 29)
            self.assertEqual(risk["past_over"], 1)
            self.assertEqual(risk["tail_tokens"], 24)
            self.assertAlmostEqual(risk["tail_s"], 4.375)
            self.assertFalse(risk["tail_exceeds"])
            self.assertAlmostEqual(risk["cap_s"], 63.875)
            self.assertTrue(risk["cap_exceeds"])
            self.assertEqual(actual > risk["tail_tokens"], actual == 300)
            self.assertEqual(1.1 + actual / 10 > 5, actual == 300)
            if actual == 11:
                history.append(actual)

    def test_support_and_boundaries(self):
        self.assertIsNone(predict([1, 2]))
        self.assertNotIn("tail_tokens", predict([1, 2, 3])["length"])
        counts = [10, 20, 30, 40]
        risk = predict(counts, 1)["length"]
        self.assertTrue(risk["base_exceeds"])
        self.assertEqual(risk["fit_tokens"], 0)
        self.assertTrue(risk["tail_exceeds"])
        self.assertEqual(risk["tail_tokens"], 40)
        risk = predict(counts, 1.375)["length"]
        self.assertFalse(risk["base_exceeds"])
        self.assertEqual(risk["fit_tokens"], 0)
        risk = predict(counts, 2.625, 10)["length"]
        self.assertEqual(risk["fit_tokens"], 10)
        self.assertEqual(risk["tail_tokens"], 10)
        self.assertFalse(risk["cap_exceeds"])
        self.assertFalse(risk["tail_exceeds"])
        self.assertEqual(predict(counts, 500)["length"]["fit_tokens"], 500)

    def test_slow_rate_and_prompt_are_independent(self):
        samples = [(300, 1, 20, 2, 0), (150, 1, 10, 2, 0), (300, 1, 10, 1, 1)]
        result = phases.forecast(samples, 300, 25, 6.25)
        risk = result["length"]
        self.assertEqual(risk["fit_tokens"], 10)
        self.assertEqual(risk["past_over"], 1)
        self.assertEqual(risk["cap_s"], 10)
        self.assertEqual(result["conservative_s"], 8.75)
