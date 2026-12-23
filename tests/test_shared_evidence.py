"""Follow one shared document through automatic or explicit assignments."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from myrmia import board, documents, passage_links
from myrmia.prompt import SPLIT_INSTRUCTIONS
from tests import test_tree_planning as tree
from tests.helpers import Scenario

OLD = "Use the independent analyses as notes. Return the answer in the user's requested format."
PART = dict(goal="Check labels", check="All labels")
PLAN = json.dumps(dict(json.loads(tree.DRAFT), subtasks=[PART]))
PASS = 'PASS "Blue" "15"'


def messages(trace):
    return [s["payload"]["messages"][-1]["content"] for s in tree.rows(trace, "send")]


class SharedEvidence(TestCase):
    def submit(self, script, **kw):
        return tree.TreePlanning().submit([PLAN, *script], enabled=False, execute=True, **kw)

    def test_parent_checks_copies_and_different_notes(self):
        for shared in (False, True):
            for child in ("Blue 15", "Blue 15 confirmed"):
                trace = self.submit(
                    ["Blue 15"] * 9 + [child, PASS, "Blue 15", PASS],
                    n=19,
                    shared_pool=shared,
                )
                self.assertEqual(trace["outcome"], "completed")
                sends = messages(trace)
                self.assertEqual(len(sends), 14)
                self.assertEqual(
                    tree.rows(trace, "assignment")[0]["fields"]["instructions"], SPLIT_INSTRUCTIONS
                )
                self.assertNotIn(OLD, str(sends))
                for m in sends[1:10]:
                    self.assertIn("Background goal for the owner only: " + tree.QUESTION, m)
                    self.assertNotIn("Review criteria: " + tree.QUESTION, m)
                for m in sends[:12]:
                    self.assertNotIn(SPLIT_INSTRUCTIONS, m)
                for m in sends[10:14]:
                    self.assertIn("__doc-000009-0.txt\nBlue 15", m)
                for m in sends[12:]:
                    self.assertIn(tree.QUESTION + "\n\n" + SPLIT_INSTRUCTIONS, m)
                    self.assertIn("__part-1-0.txt\n" + child, m)
                    self.assertIn("BX-40 is Blue with 15 units.", m)

    def test_empty_selection(self):
        files = {"manual.txt": "Independent analyses return requested notes in format.\n" * 155}
        for verdict in ("PASS", 'PASS "Blue"', PASS):
            trace = self.submit(
                ["Blue 15", "Blue 15", PASS, "Blue 15", verdict],
                goal="Which depot receives concert lights and cables?",
                files=files,
            )
            self.assertEqual(trace["outcome"], "completed" if verdict == PASS else "failed")
            self.assertEqual(len(messages(trace)), 6)
            for m in messages(trace)[-2:]:
                self.assertIn(documents.NO_EXCERPTS, m)
                self.assertNotIn("Original excerpts take precedence", m)
                self.assertNotIn("Independent analyses return", m)
            self.assertFalse(passage_links._eligible(dict(source_notes=documents.NO_EXCERPTS)))

    def test_no_document_and_no_split(self):
        trace = self.submit(
            ["Blue 15", PASS, "Blue 15", "PASS"],
            files={},
            goal="Compare Blue and Red. Give both labels.",
        )
        self.assertEqual(trace["outcome"], "completed")
        for m in messages(trace)[-2:]:
            self.assertIn(SPLIT_INSTRUCTIONS, m)
            self.assertNotIn(documents.NO_EXCERPTS, m)
        for plan in (PLAN, tree.DRAFT):
            trace = tree.TreePlanning().submit(
                [tree.LIST, plan] + ["Blue 15"] * 10 + [PASS], n=16, execute=True
            )
            self.assertEqual(trace["outcome"], "completed")
            self.assertEqual(bool(tree.rows(trace, "discarded_plan")), plan == PLAN)
            self.assertNotIn(SPLIT_INSTRUCTIONS, str(messages(trace)))
            self.assertNotIn(documents.NO_EXCERPTS, str(messages(trace)))

    def test_rank_only_by_user_request_and_distinct_check(self):
        question = "Which depot receives the concert lights?"
        check = "Give the collection date."
        with TemporaryDirectory() as folder, patch("myrmia.documents.context", return_value=262144):
            path = Path(folder, "manual.txt")
            path.write_text(
                "".join(
                    f"Independent analyses return requested notes in format {i:03}. Child notes may share repeated claims.\n\n"
                    for i in range(125)
                )
                + "The concert lights go to Redfern."
            )
            prior = documents.excerpts([path], question + " " + OLD + " " + question, 3200)
            self.assertIn("Redfern", prior)
            self.assertGreater(len(prior), 3100)
            path.write_text(path.read_text() + "\n\nThe collection date is Monday.")
            plan, _ = documents.attach(
                None,
                [path],
                dict(id="w"),
                question + "\n\n" + SPLIT_INSTRUCTIONS,
                check,
                folder,
                "Lights",
                16,
                reader_goal=question,
            )
            notes = plan["root"]["source_notes"]
            self.assertIn("Redfern", notes)
            self.assertIn("Monday", notes)
            self.assertNotIn("Independent analyses", notes)
            for task in plan["tasks"]:
                self.assertIn("Review criteria: " + check, task["goal"])
                self.assertNotIn(SPLIT_INSTRUCTIONS, task["goal"])

    def test_literal_request_and_paged_question(self):
        question = "Define LOOKUP in the supplied manual. " + SPLIT_INSTRUCTIONS
        goal = question + "\n\n" + SPLIT_INSTRUCTIONS
        with TemporaryDirectory() as folder, patch("myrmia.documents.context", return_value=4096):
            path = Path(folder, "guide.txt")
            path.write_text("Check the manual.\n" * 630)
            worker = dict(id="w", kind="scripted", model="test", provider=None)
            tree_info = documents.build([path], worker, goal, question, None, reader_goal=question)
            for node in tree_info["tasks"]:
                self.assertIn("Review criteria: " + question, node["goal"])
            options = documents.DocumentOptions(context=4096, evidence_fraction=0.6)
            baseline = documents.build([path], worker, goal, question, None, options=options)
            self.assertTrue(baseline["tasks"])
            self.assertIn(goal, baseline["tasks"][0]["goal"])
            self.assertEqual(
                baseline,
                documents.build(
                    [path], worker, goal, question, None, options=options, reader_goal=question
                ),
            )

    def test_sizing_and_explicit_instructions(self):
        self.assertEqual(len(OLD.encode()), len(SPLIT_INSTRUCTIONS.encode()))
        goal = "Read the green labels."
        at_limit = (
            4096
            - 1536
            - len((goal + "\n\n" + SPLIT_INSTRUCTIONS + goal).encode())
            - len("sample.md")
            - 16
        )
        for automatic in (False, True):
            for extra, count in ((0, 0), (1, 1), (26, 2)):
                with Scenario() as sc, patch("myrmia.documents.context", return_value=4096):
                    text = "a" * (at_limit + extra)
                    body = dict(
                        worker="w-script",
                        goal=goal,
                        check=goal,
                        instructions=SPLIT_INSTRUCTIONS,
                        subtasks=[PART],
                        files=[dict(name="sample.md", content=text)],
                    )
                    options = dict(
                        scripted=True, automatic_parts=automatic, reply_name="response.txt"
                    )
                    preview = board.submit(sc.controller, body, preview=True, **options)
                    self.assertEqual(preview["sections"], count)
                    rid = board.submit(
                        sc.controller, dict(body, max_calls=preview["minimum"]), **options
                    )["run_id"]
                    tasks = sc.store.list_tasks(run_id=rid)
                    self.assertEqual(preview["minimum"], len(tasks) + 2)
                    leaves = []
                    for task in tasks:
                        if task.get("document"):
                            self.assertEqual(SPLIT_INSTRUCTIONS in task["goal"], not automatic)
                            meta = documents.summary_task(task)
                            if not meta["level"]:
                                leaves.append((meta["start"], meta["end"]))
                    self.assertEqual(len(leaves), preview["sections"])
                    if count == 1:
                        self.assertEqual(leaves, [(0, len(text))])
                    if count == 2:
                        (a, b), (c, d) = sorted(leaves)
                        self.assertEqual((a, b, d), (0, at_limit + 25, len(text)))
                        self.assertLessEqual(c, b)
