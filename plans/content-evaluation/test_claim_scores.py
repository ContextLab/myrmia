"""Transport-free examples for the locked six-answer comparison."""

import unittest

import claim_scores as scores


class TestScores(unittest.TestCase):
    def setUp(self):
        self.counts = {t: 2 if t.startswith("p") else 4 for t in scores.CASES}
        self.rows = {
            (t, m): dict(
                case=t,
                method=m,
                valid="11",
                parts=" ".join(["FF"] * n),
                overall="FF",
                extra="00",
                bytes="10",
                over="0",
                fallback="0",
            )
            for t, n in self.counts.items()
            for m in scores.METHODS
        }
        for t in scores.CASES:
            self.passes(t, "G")

    def passes(self, tag, methods):
        for m in methods:
            self.rows[tag, m].update(parts=" ".join(["PP"] * self.counts[tag]), overall="PP")

    def primary(self):
        parsed, bad = scores.parse(self.rows.values(), self.counts)
        self.assertFalse(bad)
        return scores.summary(parsed, False)[0]

    def test_paired_rates_and_intervals(self):
        for t in scores.CASES:
            self.passes(t, "AU")
            self.rows[t, "U"].update(overall="PT")
        self.rows["p1", "G"]["over"] = "1"
        self.rows["b1", "R"]["bytes"] = "0"
        self.rows["c1", "B"]["extra"] = "01"
        r = scores.report(self.rows.values(), self.counts)
        self.assertEqual(r["missing"], ["b1-R"])
        self.assertEqual(r["split_extra"], ["c1-B"])
        self.assertTrue(r["primary"]["numerical"])
        self.assertEqual(
            r["primary"]["rates"]["whole"], dict(complete=0, substance=0.5, parts=0.5, extra=0)
        )
        self.assertEqual(r["intervals"]["whole"]["parts"], [0.5, 0.5])
        self.assertEqual(r["intervals"]["longer"]["complete"], [1, 1])
        self.assertEqual(r["stress"]["rates"]["G"]["parts"], 11 / 12)
        for t in scores.CASES:
            self.rows[t, "A"]["bytes"] = "11"
        self.assertFalse(self.primary()["numerical"])

    def test_loss_on_a_protected_requirement(self):
        self.passes("h1", "BUV")
        self.rows["h1", "G"].update(parts="PP PP PP PF", overall="PF")
        r = self.primary()
        self.assertFalse(r["numerical"])
        self.assertEqual(r["protected_losses"], ["h1.part4", "h1.complete", "h1.substance"])
        self.assertAlmostEqual(r["rates"]["G"]["parts"], 1 - 1 / 48)

    def test_unsupported_claim_with_all_parts_right(self):
        self.rows["c3", "G"].update(extra="10", overall="FP")
        r = self.primary()
        self.assertFalse(r["numerical"])
        self.assertEqual(r["rates"]["G"]["extra"], 1 / 12)
        self.assertEqual(r["rates"]["G"]["parts"], 1)

    def test_whole_loss_even_when_first_draft_failed(self):
        self.passes("p3", "UV")
        self.rows["p3", "G"].update(parts="PP FF", overall="FF")
        r = self.primary()
        self.assertEqual(r["whole_losses"], ["p3.part2", "p3.complete", "p3.substance"])
        self.assertEqual(r["protected_losses"], [])
        case = r["cases"]["p3"]
        self.assertEqual(case["longer"], "B")
        self.assertEqual(case["difference"]["whole"]["parts"], -0.5)
        self.assertEqual(case["difference"]["longer"]["parts"], 0.5)
        self.assertEqual(case["passes"]["part2"], "UV")
        self.assertEqual(set(case["failed_both"]["part2"]), set("BAGR"))

    def test_invalid_task_withheld(self):
        for m in scores.METHODS:
            self.rows["p1", m].update(valid="01", parts="AF AF", overall="AF")
        self.assertEqual(
            scores.report(self.rows.values(), self.counts), dict(invalid=["p1"], comparison=None)
        )

    def test_malformed_rows(self):
        rows = list(self.rows.values())
        for bad in [rows[1:], rows + rows[:1]]:
            with self.assertRaises(ValueError):
                scores.parse(bad, self.counts)
        for field, value in dict(
            overall="AA",
            extra="01",
            parts="PP PF",
            bytes="0",
            method="GA",
            fallback="1",
            over="yes",
        ).items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                bad = self.rows.copy()
                bad["p1", "G"] = dict(bad["p1", "G"], **{field: value})
                scores.parse(bad.values(), self.counts)


if __name__ == "__main__":
    unittest.main()
