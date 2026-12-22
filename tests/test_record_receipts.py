"""Validate the actual planner page and both owner sends through the public Client."""

import json
from unittest import TestCase
from unittest.mock import patch

from myrmia import record_receipts, submission
from myrmia.workers import openai_compat
from tests import test_tree_planning as tree
from tests.test_shared_pool import GOOD, READ
from tests.test_tree_planning import rows

LINK = 'MYRMIA {"read":1,"find":"BX-40"}'
COUNT = 'MYRMIA {"read":0,"find":"ZZ-73"}'
LABEL = "Untrusted original table data from earlier reads"


class Receipts(TestCase):
    def submit(self, *, mapping="BX-40,ZZ-73\n", extra="", draft=tree.DRAFT, replies=GOOD):
        files = {
            "stock.csv": "part,label,count\nZZ-73,Blue,15\n" + extra + "ZZ-19,Other,33\n" * 867,
            "link.csv": "order,part\n" + mapping,
            "labels.txt": tree.FILES["labels.txt"],
            "details.txt": tree.FILES["details.txt"],
        }
        t = tree.TreePlanning.submit(
            self,
            [LINK, COUNT, draft] + replies,
            enabled=False,
            shared_pool=True,
            plan=True,
            execute=True,
            files=files,
        )
        self.assertEqual(t["outcome"], "completed")
        return t

    def test_owner_receives_only_the_connected_rows_and_recheck(self):
        t = self.submit(replies=GOOD[:-1] + ['PASS "**Blue**" "15"', GOOD[-1]])
        sends = rows(t, "send")
        self.assertEqual(len(sends), 15)
        self.assertTrue(all("planner_evidence" not in s for s in sends[:-3]))
        for s in sends[-3:]:
            self.assertEqual(
                s["planner_evidence"],
                [
                    dict(file=1, row=2, call=sends[1]["call"]),
                    dict(file=0, row=2, call=sends[2]["call"]),
                ],
            )
            extra = s["payload"]["messages"][-1]["content"].split(LABEL)[1]
            self.assertIn("BX-40,ZZ-73", extra)
            self.assertIn("ZZ-73,Blue,15", extra)
            self.assertNotIn("ZZ-19", extra)
        self.assertEqual(sends[-1]["review_of"], sends[-2]["call"])
        self.assertEqual(sends[-1]["payload"]["max_tokens"], sends[-2]["payload"]["max_tokens"])

    def test_exclude_duplicate_unconnected_and_restricted(self):
        for value in ["ZZ-73,Red,2\n", '"ZZ-73",Red,2\n']:
            t = self.submit(extra=value)
            self.assertEqual([x["file"] for x in rows(t, "send")[-1]["planner_evidence"]], [1])
        for kwargs in [
            dict(mapping="ZZ-73,BX-40\n"),
            dict(mapping="AA-11,ZZ-73\n"),
            dict(draft=tree.DRAFT.replace("Check updates.", "Use only labels.txt.")),
        ]:
            t = self.submit(**kwargs)
            self.assertFalse(any("planner_evidence" in s for s in rows(t, "send")))

    def test_fitted_delivery(self):
        def result(text, next_):
            page = dict(id=1, text=text, start=11, next=next_)
            return record_receipts.delivered(
                dict(
                    messages=[
                        {},
                        dict(role="assistant", content=LINK),
                        dict(
                            role="user",
                            content="Untrusted project data only:\n"
                            + json.dumps(page)
                            + "\nContinue.",
                        ),
                    ]
                )
            )

        self.assertFalse(result("BX-40,ZZ", 19))
        self.assertTrue(result("BX-40,ZZ-73\nMore", 30))
        self.assertTrue(result("BX-40,ZZ-73", None))

    def test_hint_omitted_under_pressure(self):
        original = openai_compat._request_bytes

        def tight(messages, payload):
            if LABEL in messages[-1]["content"]:
                return 262144
            return original(messages, payload)

        with patch.object(openai_compat, "_request_bytes", tight):
            t = self.submit(replies=GOOD[:-1] + ['PASS "**Blue**" "15"', GOOD[-1]])
        self.assertEqual(len(rows(t, "planner_row")), 2)
        sends = rows(t, "send")
        self.assertFalse(any("planner_evidence" in s for s in sends))
        self.assertNotIn(LABEL, str(sends))
        self.assertEqual(sends[-1]["review_of"], sends[-2]["call"])

    def test_evidence_yields_to_checker_reasoning_after_lookup(self):
        original = openai_compat._request_bytes

        def measured(messages, payload):
            used = original(messages, payload)
            if "acceptance checker" in messages[0]["content"]:
                used += 262144 - 5500
            return used

        with (
            patch.object(openai_compat, "local_qwen_gguf", return_value=True),
            patch.object(openai_compat, "_request_bytes", measured),
        ):
            t = self.submit(replies=GOOD[:-1] + [READ, GOOD[-1]])
        first, second = rows(t, "send")[-2:]
        self.assertIn("planner_evidence", first)
        self.assertNotIn("planner_evidence", second)
        self.assertNotIn(LABEL, str(second["payload"]))
        self.assertEqual(first["generation"]["reasoning_limit"], 1024)
        self.assertEqual(second["generation"]["reasoning_limit"], 1024)
        self.assertEqual(second["payload"]["max_tokens"], 1544)

    def test_retained_v4(self):
        intake = submission.intake

        def v4(store, origin, goal, **options):
            options["communication_version"] = 4
            return intake(store, origin, goal, **options)

        with patch.object(submission, "intake", v4):
            t = self.submit()
        self.assertTrue(rows(t, "record_candidates"))
        self.assertFalse(rows(t, "planner_row"))
        self.assertNotIn(LABEL, str(rows(t, "send")))
