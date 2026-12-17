"""Non-inference qualification of the fixed native delivery fixtures."""

import unittest
from benchmarks.delivery_check import plan, audit, verify_one
from benchmarks.check_contract import DELIVERY_CASES as CASES


class DeliveryTests(unittest.TestCase):
    def test_plans(self):
        for name, limits in CASES.items():
            with self.subTest(case=name):
                fixture = plan(name)
                self.assertLessEqual(len(fixture["steps"]), limits.calls)
                self.assertGreaterEqual(len(fixture["files"]), 4)
                self.assertEqual(fixture["files"][0], fixture["files"][2])
                self.assertEqual(fixture["files"][1], "")
                self.assertIn("🙂", fixture["files"][0])
                with self.assertRaises(ValueError):
                    audit(name, [], b"x", "backend", "epoch")
        with self.assertRaises(ValueError):
            plan("study")

    def test_reject_serialized_slots_and_batch_substitution(self):
        from benchmarks.delivery_check import check_batches
        from myrmia.delivery import canonical, digest

        rows = [dict(request=dict(slot=i % 2), proof=dict(tokens=[i] * 300)) for i in range(4)]
        batch = [
            [i % 2, start, n, digest(canonical([i] * n))]
            for start, n in ((0, 256), (256, 44))
            for i in (0, 3)
        ]
        rows[0]["batches"] = batch
        check_batches(rows)
        batch[1], batch[2] = batch[2], batch[1]
        with self.assertRaisesRegex(ValueError, "Serialized"):
            check_batches(rows)
        batch[1], batch[2] = batch[2], batch[1]
        batch[2][-1] = batch[3][-1]
        with self.assertRaisesRegex(ValueError, "wrong batch"):
            check_batches(rows)

    def test_changed_epoch_even_with_valid_mac(self):
        from myrmia import ledger
        from myrmia.delivery import digest, canonical

        key = b"fixture"
        req = dict(slot=0, limit=2)
        proof = dict(
            slot=0,
            epoch="e",
            backend="b",
            request=digest(canonical(req)),
            output=digest(b"X"),
            observed=digest(canonical([1])),
            submitted=digest(canonical([1])),
            tokens=[1],
            prefill=1,
            generated=1,
        )
        proof["mac"] = ledger.tag(key, proof)
        verify_one(req, proof, "X", key, "b", "e", [1])
        with self.assertRaisesRegex(ValueError, "epoch"):
            verify_one(req, proof, "X", key, "b", "other", [1])
