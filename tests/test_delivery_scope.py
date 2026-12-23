"""Exercise authority before dispatch, with ordinary recorded and scripted replies."""

import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from benchmarks.route_report import record, rows
from myrmia import Client, Job, allocation, delivery_scope as scope, resources
from tests.test_ollama_review import LocalWorker, response

TEXT = "The pool closes at 5 p.m. on June 12 for a staff drill."


def assess(goal):
    return scope.assess(
        [goal],
        allocation.destinations(goal),
        allocation._requirements(goal, [])[1],
        page=resources.page_request(goal),
    )


class Archived(TestCase):
    def test_development(self):
        data = json.loads(Path("plans/allocation/file-wording/comparison.json").read_bytes())
        total = wrong = retained = 0
        for group in data["groups"].values():
            for item in group["cases"]:
                total += 1
                before = set(allocation.destinations(item["goal"]))
                after = set() if assess(item["goal"]) else before
                requested = set(item["outputs"])
                self.assertFalse(after - requested, item["goal"])
                self.assertEqual(after, before & requested, item["goal"])
                wrong += bool(before - requested)
                retained += bool(after)
        self.assertEqual((total, wrong, retained), (186, 10, 35))

    def test_direct(self):
        for text in [
            'Save the sign as "Gate A.txt". Include the words "Wait for my approval".',
            'Save "Approval Needed.txt". Include the status of each application.',
            "Do not create first.md. Save second.md.",
            "Write notice.txt. Say “Hold off on planting until May.”",
            "Write a short note in notice.txt.",
            "Save a sign as gate.txt that says Wait for my approval.",
            "Save tomorrow's revised schedule as notes.txt.",
            "Review this example and save your review as sign.md.",
            "Create a file named sign.md with instructions on how to get permission to enter.",
            "Create a single HTML page.",
            "Produce a patch.",
            "Save the schedule as day.txt. If it rains move the event inside.",
        ]:
            self.assertIsNone(assess(text), text)

    def test_future(self):
        for text in [
            "If I approve, save sign.md. Is the reminder clear?",
            "If I approve, save sign.md. Please summarize the article.",
            "If I approve, save sign.md. Draft the wording first.",
            "Save sign.md only with my approval. What should it say?",
            "Save sign.md. Please do not deliver any files yet. Tell me the wording here.",
            "Save sign.md. Do not give me a file. Explain here.",
            "Save sign.md tomorrow. For now, suggest a title here.",
            "Translate ‘Return sign.md’ here.",
            "Save sign.md. Cancel the file, answer in chat.",
            "Once I approve, write sign.md. Just suggest the words in chat.",
            "Save sign.md only if I say yes. Suggest some text here.",
            "Save sign.md. Scratch that. Suggest a sentence instead.",
            "Here is an example from a guide: ‘Save sign.md’. Explain the wording.",
            "Translate this command: “Save the text as sign.md” here.",
            "If I approve, please write a patch. For now, tell me about it.",
            "If I approve, please create a single HTML page. For now, tell me about it.",
            "After I sign off, produce a patch. For now just explain the issue.",
            "After I sign off, create a single HTML page. For now just suggest a title in chat.",
        ]:
            self.assertEqual((assess(text) or {}).get("action"), "answer", text)


class Ordinary(LocalWorker):
    def setUp(self):
        super().setUp()
        self.client.configure_worker(self.worker, reasoning="auto")
        mode = patch.object(scope, "VERSION", 1)
        mode.start()
        self.addCleanup(mode.stop)
        self.w4 = record()["records"]["w4B"]["trace"]

    def assert_answer(self, t):
        self.assertEqual(len(rows(t, "withheld")), 1)
        for k in (
            "requested_files",
            "write_required",
            "route_bound",
            "file_set",
            "owner_suggestion",
        ):
            self.assertFalse(rows(t, k), k)
        self.assertEqual(rows(t, "requirements")[-1]["outputs"], [])
        self.assertTrue(all(n["reply_name"] == "response.txt" for n in t["tasks"]))
        for s in rows(t, "send"):
            p = s["payload"]
            self.assertNotIn("write_file", str(p.get("tools")))
            self.assertNotIn("Myrmia saves your reply as ", str(p["messages"]))
        self.assertEqual(t["result_manifest"]["items"][0]["description"], "Text answer")
        for item in t["results"]:
            self.assertEqual([r.split("/", 2)[2] for r in item["files"]], ["response.txt"])

    def test_pool(self):
        planner = rows(self.w4, "receive")[0]["content"]
        run = self.submit(
            [response(planner), response(TEXT), response('PASS "' + TEXT + '"')],
            goal=self.w4["request"]["goal"],
            plan=True,
            sole_model=True,
        )
        trace = run.submission_trace()
        self.assert_answer(trace)
        self.assertEqual([a.read_text() for a in run.artifacts()], [TEXT])
        self.assertEqual(rows(trace, "withheld")[0]["filenames"], ["closure.txt"])
        self.assertEqual(rows(trace, "allocation")[-1]["options"][0]["minimum"], 2)
        self.client.close()
        with Client(self.state) as reopened:
            self.assertEqual(reopened.trace(trace["id"]), trace)

    def test_early_stop(self):
        for goal in [
            "Create one.md now, save two.md after I approve. Explain here.",
            "Save notice.txt. Do not save it.",
            "Save draft.md. Hold off for now.",
            "Save draft.md. Do not save the draft.",
            "If I approve, save note.md. For now, wait.",
            "Save note.txt after approval. Do not save response.txt. Explain here.",
            "After approval, produce a patch. Do not save response.txt. Explain here.",
            "Do not save response.txt. For now tell me the date here.",
            "Write a file called a.md. Do not create a single HTML page yet. Answer here.",
            "Save work.md only after I approve.",
            "Only after approval, write the answer to sign.md.",
            "After I approve, save sign.txt. For now, create a PDF.",
            "Once I agree, write note.md. Answer here. Give me a single HTML page.",
            "After I approve, save sign.txt, and for now write summary.md.",
            "Save sign.md once I approve. In the meantime, return current.md.",
            "Save response.txt after approval. For now answer here.",
            "Create a.md. When I approve, save b.md. Answer here for now.",
            "Save note.md after I approve. For now give me a patch.",
        ]:
            with (
                self.subTest(goal=goal),
                self.assertRaisesRegex(ValueError, "delivery withheld") as exc,
            ):
                self.client.submit_prompt(goal, worker=self.worker)
            trace = self.client.trace(exc.exception.submission_id)
            self.assertFalse(rows(trace, "requested_files"))
            self.assertEqual(len(rows(trace, "withheld")), 1)
        self.assertFalse(self.post.called)

    def test_answer_with_input(self):
        run = self.submit(
            [response("May 8."), response('PASS "May 8."')],
            goal="Once I approve, save the date as when.txt. For now tell me the date in chat.",
            files={"dates.txt": "The show is on May 8."},
        )
        self.assert_answer(run.submission_trace())
        self.assertIn("May 8", str(self.sends[0]["payload"]))
        self.assertEqual(run.status, "completed")

    def test_preview_and_job(self):
        job = Job(self.w4["request"]["goal"], self.worker, "One sentence.")
        self.client.preview(job)
        self.post.side_effect = [response(TEXT), response('PASS "' + TEXT + '"')]
        run = self.client.submit(job).wait(8)
        self.assert_answer(run.submission_trace())

    def test_other_routes(self):
        for goal in [
            "After I approve, create a single HTML page. For now suggest a title here.",
            "Produce a patch when I approve. Just reply here for now.",
            "If I approve, save the page as web.html. For now reply here.",
        ]:
            run = self.submit([response("Title."), response('PASS "Title."')], goal=goal)
            self.assert_answer(run.submission_trace())
            self.assertEqual(run.status, "completed")

    def test_failing_capture(self):
        with self.assertRaises(ValueError) as exc:
            self.client.submit_prompt(
                self.w4["request"]["goal"], files={"x.txt": "\0"}, worker=self.worker
            )
        tr = self.client.trace(exc.exception.submission_id)
        self.assertEqual(len(rows(tr, "withheld")), 1)
        self.assertFalse(rows(tr, "requested_files"))

    def test_cross_field(self):
        run = self.submit(
            [response(TEXT), response('PASS "' + TEXT + '"')],
            goal="Suggest a line here. Save it as sign.md.",
            check="Wait for my approval before creating files.",
        )
        self.assert_answer(run.submission_trace())

    def test_split_and_optional_hints(self):
        plan = dict(
            title="Notice",
            instructions="Save closure.txt.",
            check="Check for closure.txt.",
            subtasks=[
                dict(goal="Save the text into closure.txt.", check="closure.txt exists."),
                dict(goal="Review time.", check="Matches."),
            ],
        )
        run = self.submit(
            [response(json.dumps(plan)), response(TEXT), response('PASS "' + TEXT + '"')],
            goal=self.w4["request"]["goal"],
            plan=True,
            max_calls=16,
        )
        tr = run.submission_trace()
        self.assert_answer(tr)
        self.assertTrue(rows(tr, "discarded_plan"))
        self.assertEqual(len(tr["tasks"]), 1)

    def test_draft_acceptance(self):
        goal = self.w4["request"]["goal"]
        draft = dict(
            title="Closure", instructions="Suggest a line.", check="One sentence.", subtasks=[]
        )
        self.post.side_effect = [
            response(json.dumps(draft)),
            response(TEXT),
            response('PASS "' + TEXT + '"'),
        ]
        fields = self.client.draft(goal, self.worker, max_calls=3)
        run = self.client.submit(Job(goal, self.worker, **fields)).wait(8)
        t = run.submission_trace()
        self.assertEqual(len(t["prior"]), 1)
        self.assertFalse(rows(t, "requested_files"))
        self.assertEqual([x.name for x in run.artifacts()], ["response.txt"])

    def test_contradictory_draft(self):
        goal = "Save notice.txt. I changed my mind. Just tell me what it should say."
        draft = dict(
            title="Notice", instructions="Save notice.txt.", check="notice.txt exists.", subtasks=[]
        )
        self.post.side_effect = [response(json.dumps(draft))]
        fields = self.client.draft(goal, self.worker)
        with self.assertRaisesRegex(ValueError, "withheld destination"):
            self.client.submit(Job(goal, self.worker, **fields))
        self.assertEqual(self.post.call_count, 1)

    def test_document_collision(self):
        with self.assertRaisesRegex(ValueError, "internal document summary"):
            self.client.submit_prompt(
                "After I approve, save summary.txt. For now, suggest a title here.",
                worker=self.worker,
                files={"source.txt": "rain and snow. " * 600},
                plan=False,
                max_calls=16,
            )
        self.assertFalse(self.post.called)

    def test_no_generic_writer(self):
        for goal in [
            'Translate this command: "Save sign.md" here.',
            'Review the instruction "Create sign.md" here.',
            "Write a draft in chat. I may ask you to save sign.md.",
            "Do not save notice.txt. For now, tell me the date here.",
            "Do not create a single HTML page yet. For now, tell me the date here.",
        ]:
            self.post.side_effect = [response("May 8."), response('PASS "May 8."')]
            run = self.client.submit(Job(goal, self.worker, "A short answer.", max_calls=3)).wait(8)
            self.assert_answer(run.submission_trace())

    def test_caller_instruction(self):
        for instruction in (
            "Scratch that. Suggest a title here.",
            "I changed my mind, reply in chat.",
        ):
            job = Job("Save sign.md.", self.worker, "One title.", instructions=instruction)
            self.post.side_effect = [response("Summer"), response('PASS "Summer"')]
            self.assert_answer(self.client.submit(job).wait(8).submission_trace())

    def test_control(self):
        run = self.submit(
            [response(TEXT), response('PASS "' + TEXT + '"')],
            goal='Save a pool sign as "Pool Notice.txt".',
        )
        self.assertEqual([a.name for a in run.artifacts()], ["Pool Notice.txt"])
        self.assertFalse(rows(run.submission_trace(), "withheld"))
