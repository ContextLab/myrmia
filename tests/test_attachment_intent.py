"""Offline controller tests. The programmed worker is not a quality benchmark."""

import os
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks.attachment_intent import SCHEDULE, measure, observe, requests
from benchmarks.field_return.freeze import cases
from myrmia import Client, cli, destination
from tests import test_attachment_order as previous
from tests.test_project_inputs import PLAN, reply
from tests.test_tree_planning import rows


class Admission(TestCase):
    def test_development(self):
        results = measure("development")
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
        results = measure("library")
        self.assertEqual(len(results), 26)
        correct = 0
        for i, row in enumerate(results.values(), 1):
            with self.subTest(i=i):
                if i <= 10:
                    self.assertEqual(row["names"], [row["expected"]])
                    self.assertIn(row["root"], [None, row["expected"]])
                    correct += int(row["root"] == row["expected"])
                elif i <= 20:
                    self.assertIsNone(row["root"])
                    self.assertEqual(row["sends"], 0)
                    self.assertEqual(row["callback"], i == 11)
                elif i == 22:
                    self.assertIsNone(row["root"])
                else:
                    self.assertEqual(row["root"], "response.txt")
        self.assertGreaterEqual(correct, 6)

    def test_factual_roles(self):
        for clause in (
            "Include the new departure times.",
            "Include the fare in 25 words.",
            "Use both attachments for the summary.",
            "Use both attachments as sources.",
            "List all the times in order.",
            "Summarize the changes in three sentences.",
            "Group the results by date.",
            "Break the totals down by type and give the overall count.",
            "Answer two common questions about fares.",
            "Keep the names confidential.",
            "List the sales and payments that arrived on Friday.",
            "State what the store can put on a receipt.",
            "Give the total, amount and reason for each return.",
            "Read the data from the two files.",
        ):
            with self.subTest(clause=clause):
                self.assertEqual(observe("Write note.txt. " + clause, SCHEDULE)["root"], "note.txt")

    def test_facts_do_not_grant_permission(self):
        for phrase in (
            "Format the disk.",
            "Thank the team in person.",
            "Break the lock by force.",
            "Name it something else.",
            "Include the dates and give them numbers.",
            "Give the results to the principal.",
            "Keep the dates private and print a copy.",
            "Answer three common questions about times in chat.",
            "Explain the policy and put it on a website.",
            "Include the counts and update timetable.txt.",
            "Include the total on Saturday.",
            "Include the times and wait for my reply.",
        ):
            for goal, check in [
                ("Write note.txt. " + phrase, None),
                ("Write note.txt with the fare.", phrase),
            ]:
                self.assert_stopped(goal, SCHEDULE, check)
        for phrase in ("assuming I say so", "one fortnight from today"):
            for stem in ("Write note.txt with the dates", "Write note.txt. Include the dates"):
                self.assert_stopped(stem + " " + phrase + ".", SCHEDULE)
            self.assert_stopped(
                "Write note.txt with the dates.", SCHEDULE, "Include the dates " + phrase + "."
            )

    def assert_stopped(self, goal, files, check=None):
        with self.subTest(goal=goal, check=check):
            self.assertFalse(observe(goal, files, check=check, route=True))
            row = observe(goal, files, check=check)
            self.assertEqual((row["root"], row["sends"], row["outcome"]), (None, 0, "stopped"))

    def test_followup_arguments(self):
        for phrase in (
            "Give the total to the manager who requested it.",
            "Give the total by SMS.",
            "Give the exact times to the person who called.",
            "Group the results by date and respond on Slack.",
            "Group the fares by date and prices in a new document.",
            "Answer questions about fares and delays in a text message.",
            "Answer questions about fares and delays in Slack.",
            "Include the fares and respond in Teams.",
            "Include the dates and block time.",
            "Include the dates and reserve time.",
            "Include the times and disable location.",
            "Include the times and reset time.",
            "List the fares and increase price.",
            "Give the total should the fare change.",
            "Read timetable.txt and sort it by time on disk.",
            "Please include a memo as its own document.",
            "Answer with the times in a message instead.",
            "Read timetable.txt. Sort the original timetable by date on disk.",
            "Sort the original timetable by time.",
            "Answer questions about fares via Slack.",
            "Answer questions about fares via SMS.",
            "Group the bookings by date in a few weeks.",
            "Please include a standalone memo for the cashier.",
            "Include the times, naming the new document FINAL.",
            "Include the times, naming the attachment FINAL.",
        ):
            self.assert_stopped("Write note.txt. " + phrase, SCHEDULE)
            self.assert_stopped(
                "Write note.txt with the fare.", SCHEDULE, "Include the fare and " + phrase
            )
        for phrase in (
            "in plain English in three business days.",
            "in plain English should the fare change.",
            "in 50 words in the event that the fare changes.",
            "in plain language in two business days.",
        ):
            self.assert_stopped("Write note.txt " + phrase, SCHEDULE)
            self.assert_stopped(
                "Write note.txt with the fare.", SCHEDULE, "Include the fare " + phrase
            )

    def test_source_counts(self):
        for goal in ["Write note.txt from the two files.", "Write note.txt. Use both attachments."]:
            for files in [{"timetable.txt": "data"}, dict(SCHEDULE, other="data")]:
                self.assert_stopped(goal, files)
        self.assert_stopped(
            "Write note.txt in plain English. Give the exact times to the person who called.",
            SCHEDULE,
        )
        self.assert_stopped(
            "Write note.txt in plain English.", SCHEDULE, "Include the fares and respond in Teams."
        )

    def test_edits_are_not_read_relations(self):
        for phrase in (
            "with the fares deleted from both files.",
            "with all names removed from the supplied files.",
        ):
            self.assert_stopped("Write note.txt " + phrase, SCHEDULE)

    def test_source_and_content_complements(self):
        for phrase in (
            "Use Slack for delivery.",
            "Include an extra attachment.",
            "Include an attachment.",
            "Summarize the changes as a distinct memo.",
            "Summarize the changes as a supplemental document.",
            "Summarize the changes as a distinct attachment.",
            "Summarize the changes as a supplemental attachment.",
            "Summarize the changes next quarter.",
            "State the fares aloud.",
            "Use the three attached logs.",
            "Include the fares Friday.",
            "Use all three accompanying attachments.",
            "Include the fares only given my explicit assent.",
            "Include the fares Friday morning.",
            "Include a summary of the timetable. Include the fares as a new attachment.",
            "Include the fares only given my say-so.",
            "Use the third attachment.",
        ):
            for stem in ("Write note.txt in plain English.", "Write note.txt from the two files."):
                self.assert_stopped(stem + " " + phrase, SCHEDULE)
                self.assert_stopped(stem, SCHEDULE, "Include the fare. " + phrase)
        for phrase in ("Use both of the attachments.", "Read both of the sources."):
            self.assert_stopped(
                "Write note.txt in plain English. " + phrase, {"timetable.txt": "data"}
            )

    def test_complete_directives(self):
        for phrase in (
            "Keep it short with the original sources corrected.",
            "Keep it short with an accompanying memo.",
            "Keep it short for creation this December.",
            "Keep it short for Slack only.",
            "Compare all three attached data sources.",
            "Compare the fares whenever I say.",
            "Check the internet.",
            "Check Slack.",
            "Verify the timetable against Wikipedia.",
            "Include a duplicate of it.",
            "Use both attachments and the missing logs.",
            "Keep it short with the fares deleted from timetable.txt.",
            "Compare the totals with prices corrected in timetable.txt.",
            "Treat the fares as a distinct downloadable document.",
            "Keep it short, including a distinct downloadable document for staff.",
        ):
            self.assert_stopped("Write note.txt in plain English. " + phrase, SCHEDULE)
            self.assert_stopped(
                "Write note.txt in plain English.", SCHEDULE, "Include the times. " + phrase
            )
        for tail in (
            "with all names removed from both sources.",
            "with an accompanying document.",
            "for creation this December.",
        ):
            self.assert_stopped("Write note.txt as a summary " + tail, SCHEDULE)

    def test_deferred_audience(self):
        for tail in (
            "as a summary for completion this December only.",
            "for writing this December.",
            "with a summary of the fares for writing this December.",
        ):
            self.assert_stopped("Write note.txt " + tail, SCHEDULE)

    def test_ambiguous_channels(self):
        for medium in ("our public blog", "Slack", "Teams", "the intranet"):
            self.assert_stopped(
                f"Write note.txt as a note on {medium}. Group the results by date.", SCHEDULE
            )

    def test_group_qualifiers(self):
        for modifier in (
            "only should you hear from me",
            "one week from Friday",
            "using Slack for delivery",
            "only under my supervision",
            "two weeks down the road",
        ):
            self.assert_stopped(
                "Write note.txt in plain English.", SCHEDULE, "List the fares " + modifier + "."
            )
            ending = " the fares " + modifier + ". Group the results by date."
            self.assert_stopped("Write note.txt with" + ending, SCHEDULE)
            self.assert_stopped("Write note.txt with the fares.", SCHEDULE, "Include" + ending)
        for check in (
            "Include the date and time of departure.",
            "Include the fares in bullet points.",
        ):
            self.assertEqual(
                observe("Write note.txt with the fares.", SCHEDULE, check=check)["root"], "note.txt"
            )

    def test_order_modifiers(self):
        for phrase in (
            "Group fares by date and tweet.",
            "Group fares by date and redistribute.",
            "Group fares by date, then include them in a different document.",
            "Include the fares on our public blog.",
            "Include the times in exactly two days.",
            "Include the fares 48 hours hence.",
            "Include the fares one week from Friday.",
            "Include the fares should prices rise.",
            "Include the dates in a text message.",
            "Use both attachments only should I opt in.",
            "Use the attachments a week from Tuesday.",
            "Include the times in about an hour.",
            "Include the times in three calendar days.",
            "Give the exact times in Slack.",
            "Give the exact times by text.",
            "Give the exact times in a different document.",
        ):
            goal = "Write note.txt in plain English."
            self.assert_stopped(goal + " " + phrase, SCHEDULE)
            self.assert_stopped(goal, SCHEDULE, "Include the fare. " + phrase)
        self.assert_stopped(
            "Write note.txt from the two files. Include the fares 48 hours hence.", SCHEDULE
        )
        for label in (
            "both supplied attachments",
            "both the attachments",
            "both my attachments",
            "both the attached sources",
            "all three attachments",
            "the 2 attachments",
            "all three of the supplied attachments",
            "both of the supplied attachments",
        ):
            goal = "Write note.txt in plain English."
            instruction = "Use " + label + "."
            files = {"timetable.txt": "data"}
            self.assert_stopped(goal + " " + instruction, files)
            self.assert_stopped(goal, files, "Include the fare. " + instruction)
            supplied = SCHEDULE if "three" not in label else dict(SCHEDULE, extra="data")
            self.assertEqual(observe(goal + " " + instruction, supplied)["root"], "note.txt")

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
                    self.check_tree(trace, prompts)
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

    def check_tree(self, trace, prompts):
        sent = rows(trace, "send")
        replies = rows(trace, "receive")
        parents = {x["id"]: x["parent_id"] for x in trace["tasks"]}
        owner = trace["run"]["root_task_id"]
        positions = {
            s["role"]["task"]: i
            for i, s in enumerate(sent)
            if s["role"]["kind"] in ("solve", "integrate")
        }
        for word in (FRUIT, *LATE):
            self.assertNotIn(word, prompts[0])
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
