"""Exercise the unmodified public client plus the actual live observer, offline."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from benchmarks.long_papers import followup, format_trial, study
from tests.test_live_planning import simulate

BAD = '{"read":0,"offset":0}'
BODY = '{"answer":"15","evidence":["E1"]}'
PASS = 'PASS "15" "E1"'


def exercise(case, arm, answers, **kw):
    packet, data = simulate(case, arm, root_answers=answers, plan=study.FORMAT_TRIAL, **kw)
    observed = format_trial.verify(data, packet.prompt)
    followup.prepare(data, packet)
    return observed, data


class FormatTrial(TestCase):
    def case(self, answers, arm="A", **kw):
        with TemporaryDirectory() as tmp:
            result, data = exercise(Path(tmp), arm, answers, **kw)
        self.assertEqual(result["remaining"] + data["calls"], 16)
        return result["writers"], data

    def test_isolation(self):
        study_plan = study.protocol(["--format-trial"])
        self.assertEqual(study_plan.offset, 18)
        self.assertEqual(study_plan.orders, study.ALLOCATION.orders)
        self.assertTrue(study_plan.allocation)
        for old in (study.ORIGINAL, study.FOLLOWUP, study.ALLOCATION):
            self.assertNotEqual(study_plan.series, old.series)
        with self.assertRaises(SystemExit):
            study.protocol(["--allocation", "--format-trial"])

    def test_exhausted(self):
        a, data = self.case([BAD], cap=True)
        [rejected] = a
        self.assertFalse(rejected["pair_fits"])
        self.assertIsNone(data["returned"])
        self.assertEqual(rejected["after_release"], 1)
        b, data = self.case([BAD, BODY, PASS], arm="P", cap=True)
        self.assertTrue(b[0]["pair_fits"] and b[0]["corrected_and_returned"])
        self.assertEqual(data["returned"], BODY)
        self.assertTrue(b[0]["failed_draft"] and b[0]["feedback"])
        self.assertTrue(b[1]["repair"] and b[1]["published"])
        self.assertEqual(b[0]["reviews"], [])

    def test_chain(self):
        writers, data = self.case([BAD, BAD, BODY, PASS])
        self.assertEqual([s.get("local_failure") for s in data["steps"][-4:]], [None, 8, 9, None])
        self.assertIn("Local JSON check rejected", str(data["steps"][7]["changes"]["Records"]))
        self.assertEqual([w["corrected"] for w in writers if w["local"]], [False, True])
        self.assertTrue(writers[1]["corrected_and_returned"])
        writers, _ = self.case([BODY, "FAIL Wrong count.", BAD, BODY, PASS])
        self.assertFalse(writers[0]["local"])
        self.assertIn("review feedback", writers[1]["retained"])
        self.assertTrue(writers[1]["corrected_and_returned"])
        writers, _ = self.case([BAD, BAD, BAD])
        self.assertTrue(writers[-1]["pair_fits"])
        self.assertFalse(writers[-1]["within_repair_limit"])
        self.assertFalse(any(w["published"] for w in writers))

    def test_review_retry(self):
        writers, data = self.case([BAD, BODY, 'PASS "15" "zz"', PASS])
        self.assertEqual(writers[-1]["reviews"], [10, 11])
        self.assertEqual([s["review_of"] for s in data["steps"][-2:]], [9, 9])
        self.assertTrue(writers[0]["corrected_and_returned"])

    def test_no_verdict(self):
        writers, data = self.case([BAD, BODY, "no verdict"])
        self.assertTrue(writers[0]["corrected"])
        self.assertFalse(writers[0]["corrected_and_returned"])
        self.assertEqual(writers[-1]["verdict"], "NO VERDICT")
        self.assertIsNone(data["returned"])

    def test_ordinary(self):
        writers, data = self.case([BODY, PASS], question="Count all the units.")
        self.assertFalse(writers[0]["checked_route"])
        self.assertEqual(data["returned"], BODY)
        self.assertTrue(writers[0]["published"])

    def test_writer_read(self):
        writers, data = self.case(['MYRMIA {"list":0}', BAD, BODY, PASS])
        self.assertEqual(len(writers[0]["calls"]), 2)
        self.assertIn("workspace result", writers[0]["retained"])
        self.assertEqual(data["answer"], BODY)

    def test_require_evidence(self):
        _, data = self.case([BAD, BODY, PASS])
        trace = data["trace"]
        goal = trace["request"]["goal"]
        [repair] = [
            e["data"]
            for e in trace["events"]
            if e["kind"] == "send" and e["data"]["role"]["kind"] == "repair"
        ]
        message = repair["payload"]["messages"][0]
        original = message["content"]
        for key in (goal, "Local format feedback (", "Local JSON check failed."):
            message["content"] = original.replace(key, "unrelated")
            self.assertFalse(
                format_trial.verify(data, goal)["writers"][0]["corrected_and_returned"]
            )
        message["content"] = original
        root = trace["run"]["root_task_id"]
        event = next(
            e
            for e in trace["run_events"]
            if e["task_id"] == root
            and e["type"] == "reserve"
            and json.loads(e["detail"])["kind"] == "verify"
        )
        reservation = json.loads(event["detail"])
        reservation["balance"]["held"] = 0
        event["detail"] = json.dumps(reservation)
        with self.assertRaises(AssertionError):
            format_trial.verify(data, goal)

    def test_bytes_and_link(self):
        text = BODY.replace(",", ",\r\n")
        writers, data = self.case([BAD, text, PASS])
        self.assertEqual(data["returned"], text)
        self.assertTrue(writers[0]["corrected_and_returned"])
        t = data["trace"]
        event = next(
            e for e in t["run_events"] if e["type"] == "check" and "local_format" in e["detail"]
        )
        event["detail"] = json.dumps({**json.loads(event["detail"]), "draft_call": "elsewhere"})
        with self.assertRaises(AssertionError):
            format_trial.verify(data, t["request"]["goal"])


if __name__ == "__main__":
    import myrmia

    assert Path(myrmia.__file__).resolve().parents[1] == Path.cwd().parent / "packages" / "A"
    arm = os.environ["PAPER_ARM"]
    if arm == "D":
        simulate(Path.cwd(), arm, plan=study.FORMAT_TRIAL)
    else:
        result, _ = exercise(Path.cwd(), arm, [BAD, BODY, PASS], cap=True)
        assert result["writers"][0].get("corrected_and_returned", False) == (arm == "P")
    print(arm, "isolated transport rehearsal passed")
