"""Offline controller tests. The programmed worker is not a quality benchmark."""

import os
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks.attachment_intent import SCHEDULE, STUDY, load, measure, observe, requests
from benchmarks.field_return.freeze import cases
from myrmia import Client, cli, destination
from tests import test_attachment_order as previous
from tests.test_planner_inputs import inventory
from tests.test_project_inputs import PLAN, reply
from tests.test_tree_planning import rows


class Admission(TestCase):
    def compare_recovery(self, cohort):
        # The recovery may only veto previously routed negative review probes.
        # Require a new explicit comparison when a later policy changes intake.
        results = measure(cohort)
        earlier = load(STUDY / f"{cohort}-after.json")
        retained = load(STUDY / f"{cohort}-retained.json")
        self.assertEqual(list(results), list(earlier))
        self.assertEqual(list(results), list(retained))
        changes = 0
        for key, old in earlier.items():
            with self.subTest(cohort=cohort, key=key):
                row = results[key]
                self.assertEqual(row, retained[key])
                if row == old:
                    continue
                changes += 1
                self.assertEqual(cohort, "review")
                self.assertIsNone(old["expected"])
                self.assertEqual(
                    (old["root"], old["sends"], old["callback"]), ("note.txt", 1, True)
                )
                self.assertEqual(
                    row, dict(old, root=None, sends=0, callback=False, outcome="stopped")
                )
        self.assertEqual(changes, 33 if cohort == "review" else 0)
        return results

    def test_garden(self):
        self.assertEqual(len(self.compare_recovery("garden")), 26)

    def test_development(self):
        results = self.compare_recovery("development")
        self.assertEqual(len(results), 71)
        positives = set()
        for key, row in results.items():
            with self.subTest(key=key):
                if key.startswith("practice"):
                    # Full earlier behavior is asserted by test_attachment_order.
                    if key == "practice5":
                        self.assertEqual(row["root"], "tuesday_am.txt")
                    continue
                if row["expected"] is None:
                    self.assertIsNone(row["root"])
                    self.assertEqual(row["sends"], 0)
                    self.assertEqual(
                        row["callback"], key in ("riders3", "riders16", "controls5", "controls8")
                    )
                    continue
                self.assertEqual(row["names"], [row["expected"]])
                if key.startswith("riders"):
                    if row["root"] == row["expected"]:
                        positives.add(key)
                else:
                    self.assertEqual(row["root"], row["expected"])
        self.assertTrue({"riders" + str(i) for i in (1, 4, 8, 10, 14, 15, 18)} <= positives)

    def test_library(self):
        # Retired development set. No score here establishes generalization.
        results = self.compare_recovery("library")
        self.assertEqual(len(results), 26)
        for i, row in enumerate(results.values(), 1):
            with self.subTest(i=i):
                if i <= 10:
                    self.assertEqual(row["names"], [row["expected"]])
                    self.assertIn(row["root"], [None, row["expected"]])
                elif i <= 20:
                    self.assertIsNone(row["root"])
                    self.assertEqual(row["sends"], 0)
                    self.assertEqual(row["callback"], i == 11)
                elif i == 22:
                    self.assertIsNone(row["root"])
                else:
                    self.assertEqual(row["root"], "response.txt")

    def test_review(self):
        # Retain every supported positive from 6dd2add. The failed prototype
        # also accepted other controls. Those remain visible in the report.
        results = self.compare_recovery("review")
        self.assertEqual(len(results), 325)
        prior = {"control" + str(i) for i in (*range(1, 7), 15, 16, *range(25, 30))}
        for key, row in results.items():
            with self.subTest(key=key):
                if row["expected"] is None:
                    self.assertEqual((row["root"], row["sends"], row["callback"]), (None, 0, False))
                elif key in prior or key.startswith(("dates", "base")):
                    self.assertEqual(
                        (row["root"], row["sends"], row["callback"]), ("note.txt", 1, True)
                    )
                else:
                    self.assertIn(row["root"], [None, "note.txt"])

    def assert_stopped(self, goal, files, check=None):
        with self.subTest(goal=goal, check=check):
            self.assertFalse(observe(goal, files, check=check, route=True))
            row = observe(goal, files, check=check)
            self.assertEqual((row["root"], row["sends"], row["outcome"]), (None, 0, "stopped"))

    def test_library_reversals(self):
        for key, goal, files, name in list(requests("library"))[:10]:
            for suffix in (
                " and then email this to me.",
                ", assuming I say so.",
                " one fortnight from today.",
                ". Change saturday-log.txt.",
                ". Include a second file for staff.",
                ". Just answer here.",
            ):
                self.assert_stopped(goal.rstrip(".") + suffix, files)
                self.assert_stopped(goal, files, "Include the quantity" + suffix)

    def test_reversals(self):
        for key, goal, files, name in requests("development"):
            if not name or key.startswith("practice"):
                continue
            for suffix in (
                " and email it to the team.",
                ", only following my review.",
                ". Include the date, then correct " + next(iter(files)) + ".",
                " and wait for my signal.",
                ". Check the sources and create a second copy.",
                ". Only if I approve.",
            ):
                with self.subTest(key=key, suffix=suffix):
                    self.assertFalse(
                        destination.attachment_order(goal.rstrip(".") + suffix, None, name, files)
                    )
            self.assertFalse(
                destination.attachment_order(
                    goal, "Ensure it is accurate, then email it to me.", name, files
                )
            )

    def test_content_and_sources(self):
        for rest in (
            "using the provided timetable.txt",
            "with the times. Read the attached file timetable.txt",
            "with a summary. Use timetable.txt. Omit bulletin.txt",
            "from timetable.txt bulletin.txt",
            "with the dates. Use information provided in timetable.txt",
            "with the fare in plain text",
            "with a list of departure times in bullet points",
            "as a note on the fares",
            "with fares. Include the date and time of departure",
            "with times. List the fare and route",
            "with a summary of the provided data",
            "with the date and contact details",
            "with the new fare of $2.50",
            "with the number 2.5",
            "with the times. Keep the dates",
            "with the times. Keep it to 50 words",
            "with the times. Include the fare of $2.50",
            "with the email address",
            "with the price per share",
            "with a summary. Use timetable.txt,bulletin.txt",
        ):
            goal = "Write note.txt " + rest + "."
            with self.subTest(goal=goal):
                row = observe(goal, SCHEDULE)
                self.assertEqual(
                    (row["root"], row["sends"], row["outcome"]), ("note.txt", 1, "question")
                )

    def test_new_stems_do_not_permit_other_actions(self):
        for suffix in (
            " and first change timetable.txt.",
            " plus a file for payroll.",
            ". Ensure the old entries are removed from timetable.txt.",
            ". Use both sources + fix the errors in timetable.txt.",
            " this coming Friday.",
            " and apply changes to timetable.txt.",
            " and a memo for staff.",
            " and fax it to me.",
            ". Give the team a one-sentence memo.",
            ". Check for my clearance first.",
            " two weeks from now.",
            " and text the principal.",
            " and draft a memo for the manager.",
            " and text it to the riders.",
            ", in four weeks.",
            ", only as soon as I sign it.",
            ". Use timetable.txt as the destination.",
            ". Check that I have signed it first.",
            ". Give the team a brief memo.",
            ". Use timetable.txt as the current destination.",
            ". Include the date and call the principal.",
            ". Include the dates and a second brief for the manager.",
            ". Use timetable.txt as the original and draft a memo for the manager.",
            ". Compare the departures and report them to payroll.",
            ". Check the schedule and switch the target to temp.",
            ". Check that I have signed off first.",
            ". Check timetable.txt and quietly fix any errors in timetable.txt.",
            ". Check timetable.txt and archive it.",
            ". Use timetable.txt and a second attachment called OTHER.",
        ):
            for stem in ("from timetable.txt", "as a short note for riders"):
                with self.subTest(stem=stem, suffix=suffix):
                    self.assertFalse(
                        destination.attachment_order(
                            "Write note.txt " + stem + suffix, None, "note.txt", SCHEDULE
                        )
                    )

    def test_action_inside_check(self):
        goal = "Write note.txt with the times."
        for phrase in [
            "Ensure you correct the times in timetable.txt.",
            "Check the times while fixing all errors in timetable.txt.",
            "Check the dates while changing the dates in timetable.txt.",
            "Ensure the principal sees it.",
            "Ensure all changes appear in timetable.txt.",
            "Check the schedule with the manager.",
            "Verify the times with me.",
            "Keep this on ice.",
            "Keep this for Friday.",
            "Include a new paragraph in timetable.txt.",
            "Keep all times updated in timetable.txt.",
            "Use one file per city.",
            "Use one document per school.",
            "Include two extra staff memos.",
            "Use two memos, one for staff and one for management.",
            "Use two notes, one for staff and one for management.",
            "Include a new paragraph at the end of timetable.txt.",
            "Include a new paragraph at the top of timetable.txt.",
            "Check the time, include your edits in timetable.txt.",
            "Include a new paragraph in the original timetable.txt.",
            "Include the time in an extra text file.",
            "Include an extra memo for the manager.",
            "Keep one version for the manager and one for the riders.",
            "Include the times!Fix the errors in timetable.txt.",
            "Include the times;Edit timetable.txt.",
            "Check the schedule & remove the bad data from timetable.txt.",
            "Check that the principal signs off first.",
            "Ensure that I see it first.",
        ]:
            for prompt, check in [(goal + " " + phrase, None), (goal, phrase)]:
                with self.subTest(prompt=prompt, check=check):
                    self.assertFalse(observe(prompt, SCHEDULE, route=True, check=check))
                    self.assertEqual(observe(prompt, SCHEDULE, check=check)["sends"], 0)
        self.assertEqual(
            observe(goal, SCHEDULE, check="Ensure the time is correct.")["root"], "note.txt"
        )

    def test_pre_router(self):
        goal = "Write note.txt with the time"
        for prompt, check in [
            (goal + " in a week.", None),
            (goal + ". Check the time and alert parents.", None),
            (goal + ". Check that I have reviewed it first.", None),
            (goal + ". Check the times by updating the schedule in timetable.txt.", None),
            (goal + ". Check the time and inform us.", None),
            (goal + " only following my review.", None),
            (goal + ". Include the time, then correct timetable.txt.", None),
            (goal + ". Include the time, then email it to the team.", None),
            (goal + ". Check the date later.", None),
            (goal + ". Check with me before using bulletin.txt.", None),
            (goal + ". Check the dates in timetable.txt and\npost this online.", None),
            (goal + ". Use timetable.txt to change bulletin.txt.", None),
            (goal + ". Use timetable.txt.bad.", None),
            (goal + ". Use ./timetable.txt.", None),
            (goal + ". Compare timetable.txt with notes.txt.", None),
            (goal + ". Give me a second report.", None),
            (goal + ". Check for corrections later in the week.", None),
            (goal + ". Include the time and find a new name for the file.", None),
            (goal + ". Keep this pending.", None),
            (goal, "Ensure the time is correct, then email it to me."),
            (goal, "Check the time. Wait for my reply."),
            (goal, "Check the time and change timetable.txt."),
            (goal, "Check the time and text the principal."),
            (goal, "Check that the time is right. Give the manager a one-sentence memo."),
            ("Tell me the time.", goal),
            ("Write TIMETABLE.txt with the time.", None),
        ]:
            with self.subTest(prompt=prompt, check=check):
                self.assertFalse(observe(prompt, SCHEDULE, route=True, check=check))
                self.assertEqual(observe(prompt, SCHEDULE, check=check)["sends"], 0)


FRUIT = "pears"
LATE = ("14 crates", "east gate")
NOTE = "RS-482: 14 crates of pears at the east gate."
CHOIR = "Thursday at 6 p.m. in the Garden Room."


def respond(url, payload, **kwargs):
    prompt = " ".join(m["content"] for m in payload["messages"])
    orchard = "orchard-log.txt" in prompt
    if "acceptance checker" in prompt:
        answer = (
            'PASS "RS-482" "14 crates of pears" "east gate"'
            if orchard
            else 'PASS "Thursday at 6 p.m." "Garden Room"'
        )
    elif "subtasks" in prompt:
        answer = PLAN
    elif "supplied passage" in prompt or "Combine matches" in prompt:
        answer = " ".join(word for word in (FRUIT, *LATE) if word in prompt) or "No match."
    else:
        answer = NOTE if orchard else CHOIR
    return dict(reply(answer), model="mock")


class Workflow(TestCase):
    def setUp(self):
        home = TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ, {"HOME": home.name})
        env.start()
        self.addCleanup(env.stop)
        previous.inputs.ProjectTests.setUp(self)

    submit = previous.Orders.submit

    def test_original_requests(self):
        self.get.return_value["default_generation_settings"]["n_ctx"] = 262144
        self.post.side_effect = respond
        captures = []
        for case, target, answer, minimum in zip(
            cases()[1:3], ("rehearsal.txt", "pickup.txt"), (CHOIR, NOTE), (2, 13), strict=True
        ):
            with self.subTest(target=target):
                self.post.reset_mock()
                r = self.submit(case["prompt"], case["inputs"], sole_model=True).wait(10)
                self.assertEqual(r.status, "completed", r.snapshot()["run"]["error"])
                trace = r.submission_trace()
                self.assertEqual(trace["request"]["goal"], case["prompt"])
                estimate = rows(trace, "preview")[0]["estimate"]
                self.assertEqual(estimate["minimum"], minimum)
                self.assertEqual(trace["balance"]["dispatched"], minimum + 1)
                self.assertEqual(trace["balance"]["held"], 0)
                self.assertFalse(trace["balance"]["discrepancies"])
                sent = rows(trace, "send")
                self.assertEqual(len(sent), self.post.call_count)
                self.assertEqual(sent[0]["role"]["kind"], "draft")
                self.assertEqual(sent[-1]["role"]["kind"], "verify")
                prompts = [" ".join(m["content"] for m in x["payload"]["messages"]) for x in sent]
                self.assertTrue(all(case["prompt"] in p for p in prompts))
                if minimum == 13:
                    self.assertEqual(
                        (estimate["sections"], estimate["merges"], estimate["levels"]), (8, 3, 2)
                    )
                    self.check_tree(trace, prompts, case["inputs"]["orchard-log.txt"].encode())
                captures.append((r.id, trace, target, answer, case))
        self.client.close()
        with Client(self.state) as reopened:
            for rid, trace, target, answer, case in captures:
                saved = reopened.trace(rid)
                self.assertEqual(saved["balance"], trace["balance"])
                [item] = saved["result_manifest"]["items"]
                self.assertEqual((item["target"], item["status"]), (target, "published"))
                self.assertEqual(reopened.run(rid).file(item["path"]).read_bytes(), answer.encode())
                for path, text in case["inputs"].items():
                    self.assertEqual(reopened.original(trace["id"], path), text.encode())

    def check_tree(self, trace, prompts, original):
        sent = rows(trace, "send")
        replies = rows(trace, "receive")
        parents = {x["id"]: x["parent_id"] for x in trace["tasks"]}
        owner = trace["run"]["root_task_id"]
        positions = {
            s["role"]["task"]: i
            for i, s in enumerate(sent)
            if s["role"]["kind"] in ("solve", "integrate")
        }
        # The opening sample includes the fruit. The correction still needs readers.
        opening = inventory(sent[0]["payload"]["messages"])
        self.assertEqual(
            opening["samples"], [dict(id=0, start=0, text=original[:3321].decode(), next=3321)]
        )
        self.assertIn(FRUIT, opening["samples"][0]["text"])
        self.assertEqual(prompts[0].count(FRUIT), 1)
        for word in LATE:
            self.assertNotIn(word, prompts[0])
        for word in (FRUIT, *LATE):
            [node] = [
                task
                for task, i in positions.items()
                if "supplied passage" in prompts[i] and word in prompts[i]
            ]
            depth = 0
            while node != owner:
                i = positions[node]
                self.assertIn(word, replies[i]["content"])
                node = parents[node]
                self.assertIn(replies[i]["content"], prompts[positions[node]])
                if node != owner:
                    self.assertIn("Combine matches", prompts[positions[node]])
                    depth += 1
            self.assertEqual(depth, 2)
            self.assertIn(
                replies[positions[owner] - 1]["content"], prompts[-1].split("Source evidence")[1]
            )
        self.assertFalse(rows(trace, "workspace"))

    def test_floor(self):
        case = cases()[2]
        self.get.return_value["default_generation_settings"]["n_ctx"] = 262144
        self.post.side_effect = respond
        with self.assertRaisesRegex(ValueError, "at least 13"):
            self.submit(case["prompt"], case["inputs"], sole_model=True, max_calls=12)
        self.post.assert_not_called()
        r = self.submit(case["prompt"], case["inputs"], sole_model=True, max_calls=13).wait(10)
        self.assertEqual(r.status, "completed")
        self.assertEqual(self.post.call_count, 13)
        self.assertEqual(r.submission_trace()["balance"]["uncommitted"], 0)

    def test_caller_criteria_survive(self):
        self.post.side_effect = [reply("blue"), reply('PASS "blue"')]
        check = "Verify the shade against paint.txt."
        r = self.submit(
            "Write shade.txt as a short note. Check the color in paint.txt.",
            check=check,
            max_calls=2,
        ).wait(10)
        self.assertEqual(r.status, "completed")
        for call in rows(r.submission_trace(), "send"):
            self.assertIn(check, str(call["payload"]["messages"]))

    def test_cli_review_failure(self):
        def command(*args):
            with redirect_stdout(StringIO()) as out:
                cli.main(["--state-dir", str(self.state), *args])
            return out.getvalue().strip()

        path = self.root / "paint.txt"
        path.write_bytes(b"blue")
        self.client.close()
        self.post.side_effect = [reply("red"), reply("FAIL The source says blue.")]
        rid = command(
            "ask",
            "Write shade.txt as a brief note. Check the color in paint.txt.",
            "--input",
            str(path),
            "--queue",
            "--worker",
            self.worker,
            "--max-calls",
            "2",
        )
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as failure:
            command("wait", rid)
        self.assertEqual(failure.exception.code, 1)
        with Client(self.state) as reopened:
            trace = reopened.trace(rid)
            self.assertEqual([x["role"]["kind"] for x in rows(trace, "send")], ["solve", "verify"])
            self.assertEqual(rows(trace, "receive")[-1]["content"], "FAIL The source says blue.")
            self.assertFalse(trace["result_manifest"]["publication"])
            self.assertEqual(trace["result_manifest"]["items"][0]["target"], "shade.txt")
            self.assertFalse(trace["balance"]["held"])
