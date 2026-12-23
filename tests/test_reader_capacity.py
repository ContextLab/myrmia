"""Check the caller boundary without using the original files or a model."""

from unittest import TestCase

from benchmarks.long_papers import reader_capacity as study
from myrmia import diagnostics as reason
from tests.test_tree_planning import DRAFT

MIXED = 'MYRMIA {"notes":1}\n\nSummary'
NOTE = 'MYRMIA {"note":"hello"}'
SOURCE = study.smoke.packet()


class Capacity(TestCase):
    def test_no_offer_is_not_a_spent_offer(self):
        for pooled, message in [(False, reason.READER_NO_OFFER), (True, reason.READER_POOL)]:
            t, error = study.simulate(SOURCE, [NOTE], pooled, limit=9)
            self.assertIn(message, str(error))
            self.assertEqual(error.category, "resource")
            self.assertEqual(error.hint, reason.READER_HINTS[message])
            self.assertTrue(error.task_id.endswith("doc-000001"))
            self.assertEqual(t["balance"]["uncommitted"], 8)
            self.assertFalse(study.rows(t, "note") or study.rows(t, "workspace"))
            if pooled:
                decision = study.rows(t, "pool")[-1]
                self.assertEqual((decision["decision"], decision["optional"]), ("refused", 0))

    def test_stop_at_section_or_merge(self):
        for readers in (0, 6):
            t, error = study.simulate(
                SOURCE, [DRAFT] + ["summary"] * readers + [MIXED, NOTE], False
            )
            self.assertIn(reason.READER_SPENT, str(error))
            self.assertEqual(error.category, "resource")
            self.assertEqual(error.hint, reason.READER_HINTS[reason.READER_SPENT])
            self.assertTrue(error.task_id.endswith(f"doc-{readers + 1:06d}"))
            self.assertEqual(t["balance"]["uncommitted"], 13 - readers)
            self.assertEqual(len(study.rows(t, "workspace")), 1)
            self.assertFalse(study.rows(t, "note"))

    def test_publication_needs_valid_follow_up(self):
        for broken in (True, False):
            t, error = study.simulate(
                SOURCE, [DRAFT, MIXED, NOTE], True, wrong_model=4 if broken else None
            )
            tx = study.rows(t, "send")
            self.assertEqual(tx[3]["pool_parent"], tx[2]["call"])
            self.assertEqual(tx[1]["role"], tx[3]["role"])
            notes = study.rows(t, "note")
            if broken:
                self.assertEqual(error.category, "provider")
                self.assertFalse(notes)
                self.assertEqual(study.rows(t, "pool")[-1]["decision"], "note cancelled")
            else:
                self.assertEqual([n["note"] for n in notes], ["hello"])
                self.assertEqual(error.category, "verification")

    def test_section_size(self):
        for pooled in (False, True):
            for size, counts in [(12000, (6, 1, 10)), (study.LARGE, (1, 0, 4))]:
                s = study.sizing(SOURCE, DRAFT, size, pooled)
                self.assertEqual((s["sections"], s["merges"], s["calls"]), counts)

    def test_legacy(self):
        category, _, hint = reason.explain("No spare project calls", [])
        self.assertEqual(category, "resource")
        self.assertIn("separately", hint)
        self.assertEqual(reason.category("A quoted error: " + reason.READER_SPENT), "unknown")
