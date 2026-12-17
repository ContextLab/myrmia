"""Independent review of final support, the original scan and the field vote."""

from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from benchmarks import prose_check as case
from tests import test_answer_repair
from tests.test_evidence import Model


class FinalReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture, _ = case.inputs("ordinary/radio")
        cls.records = []
        original = Model.reply
        for flagged in (False, True):

            def reply(worker, q):
                if flagged and q["role"] == "challenge" and 16 in q["sources"]:
                    return chr(65 + q["sources"].index(16))
                if q["role"] == "compare":
                    return "NO"
                return original(worker, q)

            test = test_answer_repair.Repair()
            try:
                with patch.object(Model, "reply", reply):
                    reader, rid, view, _ = test.radio("11 minutes")
                with reader.connection(rid) as db:
                    calls = [
                        (json.loads(q), s)
                        for q, s in db.execute(
                            "select request,output from ev_turns where state='accepted' order by id"
                        )
                    ]
                    result = [
                        tuple(row)
                        for row in db.execute(
                            """select r.decision,r.body,d.claim,d.sources,d.state,d.reason from ev_results r join ev_decisions d on d.id=r.decision"""
                        )
                    ]
                    if (
                        view["status"] != "complete"
                        or len(calls) != view["calls"]
                        or result
                        != [
                            (
                                28,
                                "eleven minutes",
                                "eleven minutes",
                                "[14, 2, 29]",
                                "SUPPORTED",
                                "29",
                            )
                        ]
                    ):
                        raise AssertionError(result)
                    cls.records.append((rid, result, calls))
            finally:
                test.doCleanups()

    def test_approved_and_flagged(self):
        for record in self.records:
            self.assertTrue(case.final_scan(self.fixture, *record))

    def test_no_pooling(self):
        rid, result, calls = self.records[0]
        for target in (30, 31, 32, 33):
            bad = deepcopy(calls)
            bad[target][0]["parents"] = [26]
            self.assertFalse(case.final_scan(self.fixture, rid, result, bad))
        self.assertFalse(case.final_scan(self.fixture, rid, result, calls[:-1]))
        self.assertFalse(case.final_scan(self.fixture, "other", result, calls))

    def test_support_publication_and_comparisons(self):
        rid, result, calls = self.records[1]
        for i, value in enumerate((26, "wrong", "wrong", "[2,14,29]", "challenged", "27")):
            row = list(result[0])
            row[i] = value
            self.assertFalse(case.final_scan(self.fixture, rid, [row], calls))
        for i, (q, reply) in enumerate(calls):
            if i < 29:
                continue
            for field, v in [
                ("text", ""),
                ("sources", []),
                ("parents", [True]),
                ("question", "other"),
                ("begin", True),
                ("node", False),
                ("limit", 0),
            ]:
                bad = deepcopy(calls)
                bad[i][0][field] = v
                self.assertFalse(case.final_scan(self.fixture, rid, result, bad), (i, field))
            bad = deepcopy(calls)
            bad[i] = (q, "YES")
            self.assertFalse(case.final_scan(self.fixture, rid, result, bad))
            if q["role"] == "compare":
                bad = deepcopy(calls)
                del bad[i]
                for seq in range(i, len(bad)):
                    bad[seq][0]["seq"] = seq
                self.assertFalse(case.final_scan(self.fixture, rid, result, bad))

    def test_writer_and_proposal(self):
        rid, result, calls = self.records[0]
        for key, val in (
            ("node", False),
            ("question", "an earlier task"),
            ("text", "changed"),
            ("sources", [14, 2, 29]),
            ("role", "derive"),
        ):
            altered = deepcopy(calls)
            altered[28][0][key] = val
            self.assertFalse(case.final_scan(self.fixture, rid, result, altered))
        self.assertFalse(case.final_scan(self.fixture, rid, result + result, calls))
        for out in ("11 minutes | A,B,D", "eleven minutes | A,B", "eleven minutes | A,B,C"):
            altered = deepcopy(calls)
            altered[28] = (altered[28][0], out)
            self.assertFalse(case.final_scan(self.fixture, rid, result, altered))

    def test_all_registered_direct_scans(self):
        from myrmia.delivery import canonical, digest

        infer = Model.infer
        for name in sorted(case.PROSE_CASES):
            with self.subTest(name=name):
                f, expected = case.inputs(name)
                ids = {3 * i + j + 1 for i, j in expected["support"]}
                receipts = []

                def record(worker, slot, q):
                    value, proof = infer(worker, slot, q)
                    receipts.append(digest(canonical([q, proof])))
                    return value, proof

                def reply(q):
                    if q["role"] == "derive":
                        return "NONE"
                    if q["role"] in ("answer", "search"):
                        labels = ",".join(
                            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef"[i]
                            for i, x in enumerate(q["sources"])
                            if x in ids
                        )
                        if q["role"] == "search":
                            return labels or "NONE"
                        return (
                            expected["answer"] + " | " + labels
                            if ids.issubset(q["sources"])
                            else "NONE"
                        )

                helper = test_answer_repair.Repair()
                try:
                    with patch.object(Model, "infer", record):
                        reader, rid, view, _ = helper.run_reader(f, reply)
                    observed = case.observe(reader, rid, view, f, expected, receipts)
                    self.assertTrue(all(observed["checks"].values()), observed["checks"])
                    with reader.connection(rid) as db:
                        cfg = json.loads(db.execute("select config from run").fetchone()[0])
                    self.assertEqual((cfg["scheduler"], cfg["revision"]), (name.split("/")[0], 28))
                    changed = dict(
                        f, scheduler="ordinary" if f["scheduler"] == "linked" else "linked"
                    )
                    bad = case.observe(reader, rid, view, changed, expected, receipts)
                    self.assertFalse(bad["checks"]["replay"])
                finally:
                    helper.doCleanups()

    def test_writer_needs_the_exact_root_turn(self):
        rid, result, calls = self.records[0]
        for parents in ([], [20], [21, 22], [21.0], [True], ["21"]):
            with self.subTest(parents=parents):
                bad = deepcopy(calls)
                bad[28][0]["parents"] = parents
                self.assertFalse(case.final_scan(self.fixture, rid, result, bad))

    def test_numeric_aliases_in_prior_turns(self):
        rid, result, calls = self.records[0]
        for i, (q, _) in enumerate(calls):
            for field in ("parents", "sources"):
                if q[field]:
                    bad = deepcopy(calls)
                    bad[i][0][field][0] = float(q[field][0])
                    self.assertFalse(case.final_scan(self.fixture, rid, result, bad), (i, field))
