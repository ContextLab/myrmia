"""Check who actually receives the records when a plan is absent or discarded."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from myrmia import project, source_targets, submission
from myrmia.workers import openai_compat
from tests import test_tree_planning as tree
from tests.test_shared_pool import GOOD, LOOK, READ
from tests.test_tree_planning import rows


GOAL = "Use the final figures from roster.txt. Can you give a short table with the label and count for each listed order?"
LIST = "Requested in this order\nBX-20\nBX-40\n"
STOCK = "part,label,count\nZZ-73,Blue,15\nZZ-82,Red,8\n"
MAP = "order,part\nBX-40,ZZ-73\nBX-20,ZZ-82\n"
FILES = {
    "stock.csv": STOCK + "ZZ-19,Other,33\n" * 867,
    "link.csv": MAP + "BX-52,ZZ-04\n" * 1020,
    "roster.txt": LIST,
    "details.txt": tree.FILES["details.txt"],
}
PROPOSAL = json.dumps(
    dict(
        title="Inventory",
        instructions="Select XX-91.",
        check="Use XX-92",
        subtasks=[
            dict(goal="Find XX-93", check="Use XX-94"),
            dict(goal="Match XX-95", check="Use XX-96"),
        ],
    )
)


class TargetDelivery(TestCase):
    def run_case(self, initial=(), *, goal=GOAL, n=16, replies=GOOD):
        t = tree.TreePlanning.submit(
            self,
            [*initial, *replies],
            enabled=False,
            shared_pool=True,
            plan=bool(initial),
            execute=True,
            files=FILES,
            goal=goal,
            n=n,
        )
        self.assertEqual(t["outcome"], "completed")
        return t

    def test_declined_split(self):
        t = self.run_case([PROPOSAL], n=14)
        self.assertEqual(t["request"]["goal"], GOAL)
        self.assertIn("margin", rows(t, "discarded_plan")[0]["reason"])
        self.assertEqual(rows(t, "assignment")[0]["fields"]["subtasks"], [])
        self.assertFalse(rows(t, "owner_suggestion"))
        sends = rows(t, "send")
        self.assertEqual(len(sends), 12)
        self.assertNotIn("XX-9", str(sends[1:]))
        self.assertEqual(sends[1]["record_hint"]["identifiers"], ["ZZ-82", "ZZ-73"])
        self.assertEqual(sends[4]["record_hint"]["rows"], [3, 2])
        self.assertEqual(t["balance"]["uncommitted"], 2)
        for s in sends[-2:]:
            ref = s["source_evidence"]
            self.assertEqual(ref["origin"], "list")
            self.assertEqual(ref["lines"], [2, 3])
            self.assertEqual(ref["identifiers"], ["BX-20", "BX-40"])
            self.assertEqual(len(ref["rows"]), 4)
            msg = s["payload"]["messages"][-1]["content"]
            self.assertIn("ZZ-82,Red,8", msg)
            self.assertIn("BX-40,ZZ-73", msg)
            self.assertNotIn("Requested in this order", msg.split("Tentative IDs from")[-1])

    def test_no_planning_and_direct_ids(self):
        for goal, origin in [
            (GOAL, "list"),
            ("What are the label and count for BX-40 and BX-20?", "question"),
        ]:
            t = self.run_case(goal=goal)
            self.assertFalse(rows(t, "draft"))
            self.assertEqual(rows(t, "send")[-1]["source_evidence"]["origin"], origin)

    def test_one_planner_row_and_funded_recheck(self):
        ops = ['MYRMIA {"read":1,"find":"BX-40"}', tree.DRAFT]
        t = self.run_case(
            ops,
            goal="Give the label and count for BX-40 and BX-20?",
            replies=GOOD[:-1] + ['PASS "**Blue**" "15"', GOOD[-1]],
        )
        for s in rows(t, "send")[-3:]:
            self.assertEqual(len(s["planner_evidence"]), 1)
            self.assertEqual(len(s["source_evidence"]["rows"]), 3)
            self.assertNotIn({"file": 1, "row": 2}, s["source_evidence"]["rows"])
        self.assertTrue(rows(t, "send")[-1]["review_of"])

    def test_lookup_keeps_affordable_planner_evidence(self):
        self.check_lookup_fallback()

    def check_lookup_fallback(self):
        original = openai_compat._request_bytes

        def tight(messages, payload):
            if len(messages) > 1 and "Tentative IDs from" in str(messages):
                return 262144
            return original(messages, payload)

        with patch.object(openai_compat, "_request_bytes", tight):
            t = self.run_case(
                ['MYRMIA {"read":1,"find":"BX-40"}', tree.DRAFT],
                goal="Give the label and count for BX-40 and BX-20?",
                replies=GOOD[:-1] + [READ, GOOD[-1]],
            )
        initial, follow = rows(t, "send")[-2:]
        self.assertIn("source_evidence", initial)
        self.assertNotIn("source_evidence", follow)
        self.assertNotIn("Tentative IDs from", str(follow["payload"]))
        self.assertEqual(initial["planner_evidence"], follow["planner_evidence"])
        self.assertIn("Untrusted original table data from earlier reads", str(follow["payload"]))

    def test_excluded_targets_never_return_through_older_hints(self):
        for goal in (
            "LOOKUP only: 1. BX-40 2. BX-20. Summarize records.",
            "Report all orders other than BX-40.",
            "Report all orders, leaving out BX-40.",
            "Omit roster.txt. Report on all other orders.",
            "Use all orders except:\nBX-40",
            "Report on all orders except:\n1. BX-40\n2. BX-20",
            "LOOKUP only:\nBX-40\nBX-20\nReport all orders.",
            "Use roster.txt except for BX-40.",
            "Ignore BX-40, BX-20 and show all other orders.",
            "Find BX-40 and folder/BX-20/file.csv.",
        ):
            t = self.run_case(goal=goal)
            self.assertFalse(rows(t, "source_candidates"))
            self.assertFalse(rows(t, "record_candidates"))
            self.assertNotIn("record_hint", str(rows(t, "send")))

    def test_linked_key_delivery_and_queued_v6(self):
        files = {
            n: text.replace("part,", "room_id,")
            .replace(",part\n", ",room_id\n")
            .replace("ZZ-73", "MAR-205")
            for n, text in FILES.items()
        }
        intake = submission.intake

        def old(store, origin, goal, **options):
            options["communication_version"] = 6
            return intake(store, origin, goal, **options)

        with patch.dict(FILES, files):
            trace = self.run_case([tree.DRAFT])
            with patch.object(submission, "intake", old):
                before = self.run_case([tree.DRAFT])
        self.assertFalse(rows(before, "source_candidates"))
        sends = rows(trace, "send")
        self.assertEqual(sends[1]["record_hint"]["identifiers"], ["ZZ-82", "MAR-205"])
        for s in sends[-2:]:
            self.assertIn({"file": 0, "row": 2}, s["source_evidence"]["rows"])
            self.assertIn("MAR-205,Blue,15", s["payload"]["messages"][-1]["content"])
        with patch.object(submission, "intake", old):
            self.check_lookup_fallback()

    def test_checker_receives_wrong_answer_unchanged(self):
        wrong = "Blue 41"
        trace = self.run_case(
            [tree.DRAFT], replies=GOOD[:-2] + [wrong, "FAIL Correct count", *GOOD[-2:]]
        )
        writer, checker, repair, final = rows(trace, "send")[-4:]
        self.assertEqual(
            [s["role"]["kind"] for s in (writer, checker, repair, final)],
            ["integrate", "verify", "repair", "verify"],
        )
        message = checker["payload"]["messages"][-1]["content"]
        self.assertIn(wrong, message)
        self.assertIn("ZZ-73,Blue,15", message)
        self.assertNotIn(wrong, str(writer["payload"]))
        self.assertIn("Correct count", str(repair["payload"]))

    def test_v7_does_not_forward_an_unrelated_lookup(self):
        # Preserve the baseline for testing future lookup handoffs.
        intake = submission.intake

        def v7(store, origin, goal, **options):
            options["communication_version"] = 7
            return intake(store, origin, goal, **options)

        for extra in (
            "JL-523,Apex,40\n",
            "JL-523,Apex,40\nJL-523,Apex,70\n",
            "JL-523," + "x" * 2800 + ",30\n",
        ):
            files = dict(FILES)
            files["stock.csv"] = (
                files["stock.csv"]
                .replace("part,label,count", "part,label,vendor_id")
                .replace("ZZ-73,Blue,15", "ZZ-73,Blue,JL-523")
            )
            files["details.txt"] = (
                "vendor_id,company,stock\n"
                + extra
                + "JL-904,Test,1\n" * (650 if len(extra) > 1024 else 850)
            )
            answers = GOOD[:-2] + [
                'LOOKUP {"query":"JL-523"}',
                "Blue 40",
                "FAIL Check count",
                "Blue 40",
                'PASS "Blue" "40"',
            ]
            with patch.dict(FILES, files), patch.object(submission, "intake", v7):
                trace = self.run_case([tree.DRAFT], replies=answers)
            writer, check, repair, last = rows(trace, "send")[-4:]
            snippet = writer["payload"]["messages"][-1]["content"]
            self.assertIn("JL-523,", snippet)
            for line in extra.splitlines():
                self.assertEqual(line in snippet, len(extra) < 1024)
            for recipient in (check, repair, last):
                self.assertNotIn("JL-523,", str(recipient["payload"]))

    def test_previous_version(self):
        intake = submission.intake

        def old(store, origin, goal, **options):
            options["communication_version"] = 5
            return intake(store, origin, goal, **options)

        with patch.object(submission, "intake", old):
            t = self.run_case([PROPOSAL], n=14)
        self.assertFalse(rows(t, "source_candidates"))
        self.assertNotIn("source_evidence", str(rows(t, "send")))
        self.assertFalse(rows(t, "record_candidates"))

    def test_source_yields_to_reasoning_and_reads(self):
        original = openai_compat._request_bytes

        def tight(messages, payload):
            used = original(messages, payload)
            if "Tentative target IDs" in str(messages) and (initial or len(messages) > 2):
                return 262144 - 1200
            if "Tentative IDs from" in str(messages) and len(messages) > 1:
                return 262144 - 1000
            return used

        run = openai_compat.OpenAICompatWorker.run

        def reasoning(worker, request):
            request.meta["reasoning"] = "1024"
            return run(worker, request)

        with (
            patch.object(openai_compat, "local_qwen_gguf", return_value=True),
            patch.object(openai_compat, "_request_bytes", tight),
            patch.object(openai_compat.OpenAICompatWorker, "run", reasoning),
        ):
            initial = False
            followup = rows(self.run_case(replies=[LOOK, *GOOD]), "send")
            initial = True
            t = self.run_case(replies=GOOD[:-1] + [READ, GOOD[-1]])
        first, second = followup[:2]
        self.assertEqual(first["record_hint"]["source"]["origin"], "list")
        self.assertNotIn("record_hint", second)
        self.assertNotIn("Tentative target IDs", str(second["payload"]["messages"]))
        self.assertEqual(second["generation"]["reasoning_limit"], 1024)
        self.assertEqual(second["pool_parent"], first["call"])
        sends = rows(t, "send")
        self.assertNotIn("record_hint", sends[0])
        self.assertIn("source_evidence", sends[-2])
        self.assertNotIn("source_evidence", sends[-1])
        self.assertTrue(all(s["generation"]["reasoning_limit"] == 1024 for s in sends))


class MatchScope(TestCase):
    def select(
        self,
        *,
        goal=GOAL,
        roster=LIST,
        table=STOCK,
        mapping=MAP,
        other=None,
        selection=None,
        changed=False,
        split=False,
        version=7,
    ):
        files = {"roster.txt": roster, "link.csv": mapping, "stock.csv": table}
        files.update(other or {})
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "files"
            session = Mock(
                root=root, request={"goal": goal, "options": {"communication_version": version}}
            )
            session.files = project.snapshot(root, [(k, v.encode()) for k, v in files.items()])
            session.current_source_events.return_value = []
            session.events.side_effect = lambda k: {
                "source_selection": [{}] if changed else [],
                "assignment": [dict(data=dict(fields=dict(subtasks=[{}] if split else [])))],
            }.get(k, [])
            return source_targets.match(session, selection)

    def test_ambiguous_or_incomplete(self):
        for roster in (
            "Do not include:\nBX-20\nBX-40",
            "Excluded orders.\nBX-20\nBX-40",
            "BX-40\nBX-40",
            "BX-40\nSee BX-20",
            "BX-40\nother\nBX-20",
            "BX-40\nBX-99",
            "BX-40\nCorrection: use new records",
            "BX-40\n" + "x" * 8192,
        ):
            self.assertIsNone(self.select(roster=roster))
        self.assertIsNone(self.select(table=STOCK + "ZZ-73,Green,25\n"))
        self.assertIsNone(self.select(mapping=MAP + "BX-20,ZZ-82\n"))
        self.assertIsNone(self.select(mapping=MAP.replace("part", "notes")))
        self.assertIsNone(self.select(other={"extra.tsv": STOCK.replace(",", "\t")}))
        self.assertIsNone(
            self.select(other={"extra.txt": LIST}, goal="Use roster.txt and extra.txt.")
        )
        self.assertIsNone(self.select(goal="LOOKUP roster.txt for the owner. Summarize records."))
        self.assertIsNone(self.select(goal="Use tables without roster.txt."))

    def test_month_like_id_only_at_the_end_of_a_validated_link(self):
        mapping = MAP.replace("part", "room_id").replace("ZZ-73", "MAR-205")
        table = STOCK.replace("part", "room_id").replace("ZZ-73", "MAR-205")

        def linked(code="MAR-205", header="room_id", extra="", **kw):
            def adapt(text):
                return text.replace("MAR-205", code).replace("room_id", header)

            return self.select(mapping=adapt(mapping), table=adapt(table + extra), **kw)

        self.assertEqual(linked().links["BX-40"], "MAR-205")
        self.assertEqual(linked(header="ID").links["BX-40"], "MAR-205")
        self.assertIsNone(linked(version=6))
        self.assertIsNone(linked(goal="Find BX-40. Exclude MAR-205."))
        self.assertIsNone(linked(goal="Find BX-40. LOOKUP mar-205."))
        self.assertIsNone(linked(goal="Find MAR-205."))
        for note in ("Closed: _MAR-205_", "1.MAR-205"):
            self.assertIsNone(linked(roster="BX-40\n" + note))
        self.assertIsNone(
            linked(
                goal="Use roster.txt. LOOKUP _excludes.md_.", other={"excludes.md": "Skip MAR-205"}
            )
        )
        self.assertIsNone(
            linked(
                goal="Use roster.txt. LOOKUP exclusions.txt.",
                other={"exclusions.txt": "Skip MAR-205"},
            )
        )
        self.assertIsNone(linked(roster="BX-20\nBX-40\nSkip MAR-205"))
        for roster in ("Skip MAR-205", "BX-40\nExclude MAR-205", "LOOKUP MAR-205", "x" * 8193):
            self.assertIsNone(linked(goal="Find BX-40 per roster.txt.", roster=roster))
        self.assertEqual(linked(goal="Find BX-40.").links["BX-40"], "MAR-205")
        self.assertIsNotNone(self.select(goal="Find BX-40 per roster.txt."))
        for field in ("room", "month", "fluid"):
            self.assertIsNone(linked(header=field))
        for value in ("MAR-12", "MAR-2026", "Mar-205", "MAR205", "MAR-205.x"):
            self.assertIsNone(linked(code=value))
        for other in ("MAR-205,Other,8", "MAR-205,ZZ-71,8"):
            self.assertIsNone(linked(extra=other + "\n"))

    def test_separate_instructions_preserve_valid_targets(self):
        for goal in ("Do not round. Find BX-40.", "Find BX-40. LOOKUP stock.csv for ZZ-73.\n"):
            self.assertEqual(self.select(goal=goal).keys, ["BX-40"])

    def test_restrictions(self):
        with patch.object(project, "read") as read:
            self.assertIsNone(self.select(selection={1, 2}))
            self.assertIsNone(self.select(changed=True))
            self.assertIsNone(self.select(split=True))
            read.assert_not_called()

    def test_shared_row_and_wrong_column(self):
        m = self.select(mapping=MAP.replace("ZZ-82", "ZZ-73"), table=STOCK + "ZZ-30,ZZ-73,77\n")
        block, info = m.owner(None)
        self.assertEqual(len(info["source_evidence"]["rows"]), 3)
        self.assertNotIn("ZZ-30", block)
        meta = dict(document_file="stock.csv", document_start=0)
        self.assertEqual(m.reader(meta, STOCK)[0][1]["rows"], [2])
        self.assertFalse(m.reader(meta, STOCK[:20]))
        self.assertFalse(m.reader(meta, STOCK.replace("Blue", "gold")))
        self.assertFalse(m.owner(("x" * 3072, [])))
