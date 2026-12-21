"""Evidence and exclusions through the linked text client."""

import json
from pathlib import Path
from unittest.mock import patch

from myrmia import DocumentOptions, final_text
from tests.test_answer_checks import LinkedChat
from tests.test_evidence_links import STOCK, GOAL, WHY, links
from tests.test_review_format import formats
from tests.test_whole_answer import checks
from tests.test_support import prompt
from tests.test_rechecks import sends


def recorded(name, number):
    return json.loads(
        (
            Path(__file__).resolve().parents[1] / "plans/allocation" / name / "observations.json"
        ).read_bytes()
    )["cases"][number - 1]


FILES = {
    "a.txt": "Café. Team Arts has booked 4 sessions.",
    "b.txt": "Team Books has booked 8 sessions.",
}
PAIR = 'EXCEPTION ["Team Arts has booked 4 sessions.","Team Books has booked 8 sessions."] ' + WHY
PASS = "PASS " + PAIR + ' "Team"'
LARGE = DocumentOptions(context=32768)


class Reliability(LinkedChat):
    def test_bookings(self):
        for repair in (True, False):
            before = ("old", "FAIL need table") if repair else ()
            raw = PAIR + '\nPASS\n1 FIXED "Team"' if repair else PASS
            run = self.job(GOAL, *before, STOCK, raw, files=FILES, documents=LARGE)
            self.assertEqual(formats(run)[-1]["exception"], "bookings")
            self.assertTrue(run.artifacts(), run.snapshot()["run"])
            self.assertEqual([x["row"] for x in links(run)[0]], [1, 2])
            self.assertEqual(links(run)[0][0]["start"], len("Café. ".encode()))
            self.assertIn("EXCEPTION [", prompt(sends(run)[-1]))
        with patch("myrmia.final_text.CURRENT", 6):
            self.assertFalse(self.job(GOAL, STOCK, PASS, files=FILES, documents=LARGE).artifacts())

    def test_conditional_hint(self):
        for goal, mode in (
            ("If approved, each group runs independently.", "bookings"),
            ("Each group runs independently.", "source"),
        ):
            run = self.job(goal, STOCK, PASS, files=FILES, documents=LARGE)
            self.assertEqual(formats(run)[-1]["exception"], mode)
            self.assertTrue(run.artifacts())
            raw = f'PASS EXCEPTION "group runs independently" {WHY} "Team"'
            self.assertEqual(
                bool(self.job(goal, STOCK, raw, files=FILES, documents=LARGE).artifacts()),
                mode == "source",
            )

    def test_conflicts(self):
        a = "Team Arts has booked 4 sessions."
        other = "Team Arts has booked 8 sessions."
        for text in (
            "Not true that " + a,
            a + " " + a,
            a + " " + other,
            a.replace(".", " unless canceled."),
            a.replace("sessions", "days"),
            a.replace("4", "up to 4"),
        ):
            run = self.job(GOAL, STOCK, PASS, files={**FILES, "a.txt": text}, documents=LARGE)
            self.assertNotEqual(formats(run)[-1]["exception"], "bookings")
            self.assertFalse(run.artifacts())
        bad = a + " " + other
        raw = f'PASS EXCEPTION "{bad}" {WHY} "Team"'
        self.assertFalse(
            self.job(GOAL, STOCK, raw, files={"a.txt": bad}, documents=LARGE).artifacts()
        )
        for wrong in (
            bad.replace("Arts", "Music"),
            "Team Arts has booked 4 sessions if sunny. Team Books has booked 8 sessions.",
            "Team Music has booked 4 sessions and Team Music has booked 8 sessions.",
            "Team Books has booked 4 sessions and Team Arts has booked 8 sessions.",
        ):
            self.assertFalse(
                self.job(
                    GOAL, STOCK, raw.replace(bad, wrong), files={"a.txt": wrong}, documents=LARGE
                ).artifacts()
            )
        same = "Team Arts has booked 4 sessions and Team Books has booked 8 sessions."
        for clause in (
            same,
            "Team Books has booked 8 sessions and Team Arts has booked 4 sessions.",
        ):
            self.assertTrue(
                self.job(
                    GOAL, STOCK, raw.replace(bad, clause), files={"a.txt": clause}, documents=LARGE
                ).artifacts()
            )
        for conflict in (
            same,
            "Team Arts has booked 5 sessions and Team Books has booked 7 sessions.",
        ):
            run = self.job(GOAL, STOCK, PASS, files={**FILES, "c.txt": conflict}, documents=LARGE)
            self.assertNotEqual(formats(run)[-1]["exception"], "bookings")
            self.assertFalse(run.artifacts())
            run = self.job(
                GOAL,
                STOCK,
                raw.replace(bad, same),
                files={"a.txt": same, "c.txt": conflict},
                documents=LARGE,
            )
            self.assertFalse(run.artifacts())
        good = "Each group runs independently."
        self.assertTrue(
            self.job(
                GOAL, STOCK, raw.replace(bad, good), files={"a.txt": good}, documents=LARGE
            ).artifacts()
        )

    def test_multiline(self):
        for name, number in (("whole-new", 1), ("linked-repeat", 3)):
            case = recorded(name, number)
            answer, approval = [c["reply"] for c in case["run"]["calls"][-2:]]
            self.assertEqual(approval, f'PASS "{answer}"')
            run = self.job(
                case["prompt"], answer, approval, files=case["files"] or None, documents=LARGE
            )
            self.assertIsNone(checks(run)[0]["passed"])
            self.assertFalse(run.artifacts())
            text = prompt(sends(run)[1])
            self.assertIn("one line", text)
            self.assertIn("short", text)
            if name == "whole-new":
                self.assertIn("Do not favor", text)
                approved = self.job(
                    case["prompt"], answer, 'PASS "**Delivered total: $98**"', documents=LARGE
                )
                self.assertEqual(approved.artifacts()[0].read_text(), answer)
        run = self.job("Write a note.", "A\nB", 'PASS "A\\nB"')
        self.assertTrue(run.artifacts())

    def test_dismissal(self):
        for label in ("FIXED", "DISMISSED"):
            run = self.job(
                "Return just the number.",
                "**7**",
                "FAIL bold",
                "7",
                "FAIL add labels",
                "7",
                f'PASS\n1 {label} "7"\n2 DISMISSED "7"',
                calls=6,
                documents=LARGE,
            )
            self.assertIn("FIXED required for 1", prompt(sends(run)[-1]))
            self.assertEqual(bool(run.artifacts()), label == "FIXED")
        run = self.job(
            "Return just the number.", "7", "FAIL add labels", "7", 'PASS\n1 DISMISSED "7"'
        )
        self.assertTrue(run.artifacts())

    def test_excluded(self):
        case = recorded("whole-new", 2)
        answer, approval = [c["reply"] for c in case["run"]["calls"][1:]]
        clean = answer.split("\n\n(")[0]
        run = self.job(
            case["prompt"],
            answer,
            approval,
            clean,
            'PASS\n1 FIXED "Dinner"',
            files=case["files"],
            documents=LARGE,
        )
        self.assertEqual([c["passed"] for c in checks(run)], [False, True])
        self.assertEqual(run.artifacts()[0].read_text(), clean)
        self.assertIn("excluded", checks(run)[0]["evidence"])
        for goal, term in (
            ("List updates. Leave out staff logins and receipt printing.", "**Staff** logins"),
            ("List updates. Do not mention fees.", "FEES"),
            ("List updates. Do not mention fees.", "_fees_"),
        ):
            body = f"Open at noon. ({term} omitted.)"
            run = self.job(goal, body, 'PASS "Open"', body, 'PASS\n1 FIXED "Open"')
            self.assertEqual([c["passed"] for c in checks(run)], [False, False])
            self.assertFalse(run.artifacts())

    def test_exclusions_defer(self):
        end = "Leave out fees."
        for goal in (
            "Translate this. " + end,
            "Proofread this sentence. Do not mention fees.",
            "List changed amounts. Leave out fees and deposits that stayed the same.",
            "List changed charges. Leave out fees, taxes, and deposits that stayed the same.",
            "Explain “Leave out fees.”",
            "If short, leave out fees.",
            "Include fees. " + end,
            "List changes. Leave out fees unless needed.",
        ):
            self.assertTrue(self.job(goal, "Fees", 'PASS "Fees"').artifacts(), goal)
        self.assertTrue(
            self.job("Summarize. Leave out keys.", "Monkeys", 'PASS "Monkeys"').artifacts()
        )
        self.assertEqual(
            final_text.policy([("goal", end), ("guidance-1", "Now include fees.")]), {"version": 7}
        )

    def test_unavailable_draft(self):
        from myrmia import review_history

        def absent(session, items, contracts):
            for i, key in enumerate(items, 1):
                yield dict(number=i, attempt=key, status="unavailable")

        with patch.object(review_history, "_earlier", absent):
            run = self.job(
                "Return just the number.", "**7**", "FAIL use a label", "7", 'PASS\n1 DISMISSED "7"'
            )
        self.assertNotIn("FIXED required", prompt(sends(run)[-1]))
        self.assertTrue(run.artifacts())

    def test_charged_format_recovery(self):
        import subprocess
        import sys
        import tempfile
        from myrmia import Client

        script = """
from contextlib import nullcontext
import os,sys
from unittest.mock import patch
from myrmia import Client
from tests.test_models import reply
c=Client(sys.argv[1])
wid=c.add_worker("local",endpoint="http://127.0.0.1:18623/v1")
finish=c._controller._finish_check
def crash(*args,**kwargs):
    if len(c._store.get_receipt(args[2])) == 1:
        os._exit(43)
    return finish(*args,**kwargs)
c._controller._finish_check=crash
replies=[reply(s) for s in ["**7**","FAIL remove bold","7",sys.argv[2]]]
with patch.object(c._store,"transport_slot",return_value=nullcontext()),patch("myrmia.documents._get_json",return_value={}),patch("myrmia.workers.openai_compat._post_json",side_effect=replies):
    c.submit_prompt("Return just the number.",worker=wid,plan=False,max_calls=4).wait(10)
"""
        for label in ("FIXED", "DISMISSED"):
            with tempfile.TemporaryDirectory() as d:
                result = subprocess.run(
                    [sys.executable, "-c", script, d, f'PASS\n1 {label} "7"'], timeout=20
                )
                self.assertEqual(result.returncode, 43)
                with Client(d) as client:
                    run = client.run(client.submissions()[0]["run_id"]).wait(6)
                    self.assertEqual(bool(run.artifacts()), label == "FIXED")
                    self.assertEqual(len(checks(run)), 2)
                    self.assertEqual(sum(e["type"] == "charge" for e in run.events()), 4)
        self.post.assert_not_called()
