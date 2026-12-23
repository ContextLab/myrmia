"""Exercise document planning through public Client requests with recorded sends."""

from contextlib import nullcontext
import json
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client, documents
from tests.test_models import reply


QUESTION = "Use the final figures from the attached files. Can you give a short table with the label and count for BX-40?"
FILES = {
    "inventory.txt": "BX-40 Blue 15 units.\n" * 620,
    "labels.txt": "The item is Blue.\n" * 720,
    "details.txt": "Allow deliveries.\n" * 450,
    "updates.txt": "BX-40 is Blue with 15 units.",
}
LIST = 'MYRMIA {"list":0}'
NOTE = 'MYRMIA {"note":"Keep the updated count."}'
DRAFT = (
    '{"title":"Stock report","instructions":"Check updates.","check":"Verify totals","subtasks":[]}'
)


def distinct_reads(n):
    return ['MYRMIA {"read":0,"offset":%d}' % i for i in range(n)]


def rows(trace, kind):
    return [e["data"] for e in trace["events"] if e["kind"] == kind]


class TreePlanning(unittest.TestCase):
    def submit(self, answers, *, enabled=True, n=16, goal=QUESTION, execute=False, **options):
        with tempfile.TemporaryDirectory() as d, Client(d) as client:
            w = client.add_worker("mock", endpoint="http://127.0.0.1:18999/v1")
            with (
                patch.object(client._store, "transport_slot", return_value=nullcontext()),
                patch(
                    "myrmia.documents._get_json",
                    return_value=dict(
                        model_alias="mock", default_generation_settings=dict(n_ctx=262144)
                    ),
                ),
                patch(
                    "myrmia.workers.openai_compat._post_json",
                    side_effect=[dict(reply(x), model="mock") for x in answers],
                ),
            ):
                run = client.submit_prompt(
                    goal,
                    worker=w,
                    files=options.pop("files", FILES),
                    sole_model=True,
                    max_calls=n,
                    protect_tree_recheck=enabled,
                    **options,
                )
                if execute:
                    run.wait(10)
                t = run.submission_trace()
                b = t["balance"]
                self.assertFalse(b["discrepancies"])
                self.assertEqual(b["dispatched"], len(rows(t, "send")))
                self.assertEqual(b["held"], 0)
                if execute:
                    t["outcome"] = run.status
                return t

    def test_boundaries_and_no_last_note(self):
        for n in range(11, 19):
            cap = max(0, n - 13)
            with self.subTest(n=n):
                t = self.submit(distinct_reads(cap - 1) + [NOTE], n=n)
                self.assertEqual(rows(t, "preview")[0]["estimate"]["minimum"], 11)
                self.assertEqual(len(rows(t, "send")), cap)
                self.assertEqual(len(rows(t, "workspace")), max(0, cap - 1))
                self.assertFalse(rows(t, "note"))
                (decision,) = rows(t, "tree_planning")
                self.assertEqual(decision["active"], n >= 13)
                if n >= 13:
                    (handoff,) = rows(t, "tree_handoff")
                    self.assertEqual(handoff["spare"], 2)
                    self.assertEqual(decision["draft_limit"], cap)
                if cap:
                    sends = rows(t, "send")
                    self.assertEqual(rows(t, "planning_stop")[0]["call"], sends[-1]["call"])
                    last = sends[-1]["payload"]["messages"]
                    self.assertIn("Finish now" if cap > 1 else "No further planning", str(last))
                    self.assertIn(QUESTION, str(last))

    def test_preserves_early_plan_and_notes(self):
        for enabled in (False, True):
            t = self.submit([NOTE, DRAFT], enabled=enabled)
            self.assertEqual(len(rows(t, "workspace")), 1)
            self.assertEqual(rows(t, "assignment")[0]["fields"]["title"], "Stock report")
            self.assertEqual(len(rows(t, "tree_planning")), int(enabled))
            self.assertEqual(rows(t, "assignment")[0]["fields"]["max_calls"], 14)
            if enabled:
                self.assertEqual(rows(t, "tree_handoff")[0]["spare"], 3)

    def test_repair_and_check(self):
        t = self.submit(
            [LIST] * 3
            + ["Blue 15"] * 9
            + ["Blue 16", "FAIL Correct the count to 15.", "Blue 15", 'PASS "Blue" "15"'],
            execute=True,
        )
        self.assertEqual(t["outcome"], "completed", str(rows(t, "receive")[-1])[:380])
        self.assertEqual(
            [e["role"]["kind"] for e in rows(t, "send")][-4:],
            ["integrate", "verify", "repair", "verify"],
        )
        self.assertEqual(t["balance"]["uncommitted"], 0)

    def test_existing_behavior_without_switch(self):
        t = self.submit(distinct_reads(5), enabled=False)
        self.assertFalse(rows(t, "tree_planning"))
        self.assertEqual(len(rows(t, "send")), 5)
        self.assertEqual(len(rows(t, "workspace")), 4)
        self.assertEqual(rows(t, "planning_stop")[0]["call"], rows(t, "send")[-1]["call"])
        self.assertEqual(rows(t, "assignment")[0]["fields"]["max_calls"], 11)

    def test_failed_listings_preserve_extra_slots(self):
        for enabled, n in [(False, 16), (True, 18)]:
            trace = self.submit([LIST] * 5, n=n, enabled=enabled)
            self.assertEqual(len(rows(trace, "send")), 3)
            self.assertEqual(len(rows(trace, "workspace")), 3)
            self.assertEqual(rows(trace, "assignment")[0]["fields"]["max_calls"], n - 3)
            self.assertIn("two failed", rows(trace, "discarded_plan")[0]["reason"])

    def test_reader_repair_spends_one_of_the_spare_calls(self):
        t = self.submit(
            [LIST] * 3
            + ["x" * 1300]
            + ["Blue 15"] * 9
            + ["Blue 16", "FAIL Correct the count to 15."],
            execute=True,
        )
        self.assertEqual(t["outcome"], "failed")
        self.assertEqual(rows(t, "tree_handoff")[0]["spare"], 2)
        self.assertEqual(t["balance"]["uncommitted"], 1)
        self.assertEqual(rows(t, "send")[-1]["role"]["kind"], "verify")

    def test_actual_work_may_exceed_preview(self):
        attach = documents.attach

        def more_sections(*args, **kwargs):
            return attach(*args[:-1], documents.DocumentOptions(section_bytes=7500), **kwargs)

        with patch.object(documents, "attach", side_effect=more_sections):
            t = self.submit([LIST] * 3)
        (end,) = rows(t, "tree_handoff")
        self.assertEqual(end["required"], 13)
        self.assertEqual(end["spare"], 0)
        self.assertEqual(end["shortfall"], 2)

    def test_admission_and_unsent_rollback(self):
        from myrmia import submission

        with (
            tempfile.TemporaryDirectory() as d,
            Client(d) as c,
            submission.intake(c._store, "ask", QUESTION) as s,
        ):
            s.limits(14, 60)
            s.minimum = 11
            s.planning_margin = 2
            with self.assertRaisesRegex(ValueError, "No planning calls"):
                with s.admission():
                    s.charge()
                    s.charge()
            self.assertEqual(s.used, 0)
            self.assertFalse(s.events("planning_call"))
            s.charge()
            role = {"kind": "draft"}
            s.event("send", call="a", role=role)
            self.assertFalse(s.can_plan())
            s.unspent("a", role)
            s.unspent("a", role)
            self.assertEqual(s.used, 0)
            self.assertTrue(s.can_plan())
            self.assertTrue(s.last_planning_turn())

    def test_optional_split(self):
        plan = json.loads(DRAFT)
        plan["subtasks"] = [dict(goal="Check labels", check="All labels")]
        for n, allowed in [(16, False), (17, True)]:
            t = self.submit([LIST, json.dumps(plan)], n=n)
            self.assertEqual(bool(rows(t, "assignment")[0]["fields"]["subtasks"]), allowed)
            self.assertEqual(rows(t, "tree_handoff")[0]["required"], 13 if allowed else 11)
            self.assertEqual(bool(rows(t, "discarded_plan")), not allowed)

    def test_rejected_preview_restores_schedule(self):
        from myrmia import allocation

        plan = json.loads(DRAFT)
        plan["subtasks"] = [dict(goal="Check labels", check="All labels")]
        original = allocation.document_roles
        previews = []

        def preview(session, nodes):
            original(session, nodes)
            if len(previews) == 1:
                session.document_roles = ["unexpected"]
                session.document_dependencies = None
            previews.append((session.document_roles, session.document_dependencies))

        decide = allocation.decide

        def recorded(session, worker, **kw):
            self.assertEqual((session.document_roles, session.document_dependencies), previews[0])
            return decide(session, worker, **kw)

        with (
            patch.object(allocation, "document_roles", side_effect=preview),
            patch.object(allocation, "decide", side_effect=recorded),
        ):
            t = self.submit([LIST, json.dumps(plan)])
        self.assertEqual(len(previews), 3)
        self.assertEqual(rows(t, "tree_handoff")[0]["spare"], 3)

    def test_malformed_draft_and_filename(self):
        files = dict(FILES)
        files["final_updates.txt"] = files.pop("updates.txt")
        t = self.submit(
            ["unexpected"], files=files, goal=QUESTION + " Use final_updates.txt.", n=14
        )
        self.assertTrue(rows(t, "tree_planning")[0]["active"])
        self.assertIsNone(rows(t, "draft")[0]["fields"])
        self.assertEqual(
            rows(t, "assignment")[0]["fields"]["check"], QUESTION + " Use final_updates.txt."
        )
        self.assertEqual(rows(t, "tree_handoff")[0]["spare"], 2)

    def test_explicit_workflow_is_not_optional(self):
        for instruction in (
            "Use subagents to check the files.",
            "Use read_file to inspect each record.",
            "Use a calculator to verify the count.",
            "Use SQL to calculate totals.",
            "Have two specialists check the results separately.",
            "Split this task into two parts before answering.",
        ):
            for kw in (dict(check=instruction), dict(goal=instruction + " " + QUESTION)):
                with self.subTest(kw=kw):
                    t = self.submit([DRAFT], n=13, **kw)
                    self.assertFalse(rows(t, "tree_planning")[0]["active"])
                    self.assertEqual(len(rows(t, "send")), 1)

    def test_exclusions(self):
        for kwargs in [
            dict(goal="Use two independent workers. " + QUESTION),
            dict(check="Show a plan first"),
            dict(plan=False),
            dict(deadline=None),
            dict(n=None),
            dict(files={"one.txt": "Blue"}),
            dict(files={}),
        ]:
            with self.subTest(kwargs=kwargs):
                t = self.submit([DRAFT], **kwargs)
                self.assertFalse(rows(t, "tree_planning")[0]["active"])
                self.assertFalse(rows(t, "tree_handoff"))
        with self.assertRaisesRegex(ValueError, "boolean protect_tree_recheck"):
            self.submit([], enabled=1)
