"""Preflight through the public queued Client. Network replies are scripted."""

from functools import partial
import json
from unittest import TestCase
from unittest.mock import patch

from benchmarks.child_role.capture import cases, draft, scripted
from benchmarks.paired_recovery import record, rows
from myrmia import child_assignment as rule, Client
from tests.test_ollama_review import LocalWorker, writes


GOAL = "Write red.txt and blue.txt. Red should say Stop. Blue should say Wait."
FILES = {"red.txt": "Stop.", "blue.txt": "Wait."}


def part(path):
    return dict(goal=f"Save the notice to {path}.", check=f"The file {path} exists.")


def plan(parts):
    return dict(title="Work", instructions="Untrusted hint", check="No.", subtasks=parts)


def finish(verdict=None):
    return [
        *(dict(r, model=scripted("")["model"]) for r in writes(FILES)),
        scripted(verdict or "PASS " + json.dumps(FILES)),
    ]


class Detection(TestCase):
    def test_archive(self):
        data = record()
        for key in ("MO4", "FO4"):
            [d] = rows(data["rows"][key]["trace"], "draft")
            self.assertEqual(
                [rule.conflict(p) for p in d["fields"]["subtasks"]],
                ["north/Opening Notes.md", "south/Opening Notes.md"],
            )
        self.assertEqual(
            [rule.conflict(p) for p in draft(cases()[0])["subtasks"]],
            ["East/Early Closing.md", "West/Bike Repairs.md"],
        )

    def test_explicit_duty(self):
        for target in ("red.txt", "north/Opening Notes.md"):
            self.assertEqual(
                rule.conflict(dict(part(target), check=f"The file {target} must exist.")), target
            )
        for goal in ("Save no file to red.txt.", "Save red.txt in memory."):
            self.assertIsNone(rule.conflict(dict(part("red.txt"), goal=goal)))

    def test_boundaries(self):
        for goal in (
            "Do not save",
            "Explain how to save",
            "Let the parent save",
            "Mention",
            "Describe",
            "Write instructions and save",
            "If allowed save",
        ):
            self.assertIsNone(rule.conflict(dict(part("red.txt"), goal=goal + " red.txt.")))
        for other in (
            "other.txt",
            "north/red.txt",
            "other red.txt",
            "red.txt.bak",
            "red.txt or green.txt",
        ):
            self.assertIsNone(rule.conflict(dict(part("red.txt"), goal="Save to " + other + ".")))
        for check in (
            "Mention red.txt",
            "Check whether red.txt exists",
            "No red.txt exists",
            "The file red.txt does not exist",
        ):
            self.assertIsNone(rule.conflict(dict(part("red.txt"), check=check)))
        self.assertIsNone(rule.conflict(part("a.m.")))
        self.assertIsNone(
            rule.conflict(
                dict(part("north/Opening Notes.md"), goal="Save to south/Opening Notes.md.")
            )
        )

    def test_ambiguous_path(self):
        for goal in [
            "Save to north/Hand in red.txt.",
            "Save time by referring to red.txt.",
            "Save the references to red.txt for the last sentence.",
            "Save to red.txt or simply return the text.",
            "Draft the line 'now click and save red.txt'.",
            "Draft red.txtx and save north/red.txt.",
            'Draft a sentence saying "click here and save red.txt".',
        ]:
            self.assertIsNone(rule.conflict(dict(part("red.txt"), goal=goal)))
        for check in [
            "The file red.txt exists?",
            "The file red.txt exists in the sample list.",
            "The file red.txt exists or is absent.",
            "The file red.txt exists only if I approve.",
        ]:
            self.assertIsNone(rule.conflict(dict(part("red.txt"), check=check)))

    def test_eligibility(self):
        base = dict(queue_only=True, sole_model=True, format="auto", plan=True)
        self.assertEqual(rule.intake(base, None, ()), {})
        with patch.object(rule, "VERSION", 1):
            self.assertTrue(rule.intake(base, None, ()))
            for setting in (
                dict(files={"a.txt": "Source"}),
                dict(allow_cloud=True),
                dict(check="Check"),
                dict(sole_model=False),
                dict(confirm_delivery=True),
                dict(queue_only=False),
                dict(format="html"),
            ):
                self.assertFalse(rule.intake(base | setting, None, ()))
            self.assertFalse(rule.intake(base, ".", ()))
            self.assertFalse(rule.intake(base, None, ["a.txt"]))


class Queued(LocalWorker):
    def setUp(self):
        with patch("tests.test_ollama_review.Client", partial(Client, max_workers=1)):
            super().setUp()
        self.client.configure_worker(self.worker, reasoning="auto")
        self.parts = [part("blue.txt"), part("red.txt")]
        self.written = [scripted(x) for x in ["Wait.", "PASS", "Stop.", "PASS"]]

    def go(self, replies, *, goal=GOAL, parts=None, limit=16, deadline=None, **options):
        self.post.side_effect = [scripted(json.dumps(plan(parts or self.parts))), *replies]
        with patch.object(rule, "VERSION", 1):
            return self.client.submit_prompt(
                goal,
                worker=self.worker,
                sole_model=True,
                max_calls=limit,
                deadline=deadline,
                **options,
            ).wait(8)

    def test_convert(self):
        r = self.go([*self.written, *finish()])
        t = r.submission_trace()
        self.assertEqual(rows(t, "draft")[0]["fields"]["subtasks"], self.parts)
        [event] = rows(t, "child_preflight")
        self.assertEqual(event["action"], "propose_content")
        self.assertEqual(event["proposed"], [rule.contribution(k) for k in reversed(FILES)])
        self.assertEqual(rows(t, "assignment")[0]["fields"]["subtasks"], event["proposed"])
        self.assertFalse(rows(t, "owner_suggestion"))
        self.assertEqual(r.status, "completed", t["run"].get("error"))
        self.assertEqual(t["balance"]["dispatched"], 8)
        self.assertFalse(t["balance"]["discrepancies"])
        for i, s in enumerate(rows(t, "send")[1:5]):
            self.assertFalse(s["payload"].get("tools"))
            content = s["payload"]["messages"][0]["content"]
            self.assertIn(GOAL, content)
            self.assertIn(event["proposed"][i // 2]["goal"], content)
        self.client.close()
        with Client(self.state) as c:
            self.assertEqual({p.name: p.read_text() for p in c.run(r.id).artifacts()}, FILES)

    def test_unbound(self):
        for goal in (
            "What should these say? Save two signs in red.txt and blue.txt.",
            "Write red.txt. What else?",
            "Make the signs.",
        ):
            with self.assertRaisesRegex(ValueError, "text workers cannot save"):
                self.go([], goal=goal)
            t = self.client.trace(self.client.submissions()[0]["id"])
            self.assertEqual(rows(t, "child_preflight")[0]["action"], "stop")
            self.assertEqual(t["balance"]["dispatched"], 1)
            self.assertFalse(t["run_id"])

    def test_direct(self):
        r = self.go(finish(), limit=4)
        self.assertEqual(r.status, "completed")
        self.assertFalse(rows(r.submission_trace(), "assignment")[0]["fields"].get("subtasks"))
        self.assertEqual(len(r.artifacts()), 2)

    def test_failed_review(self):
        r = self.go([*self.written, *finish("FAIL Wrong colors.")], limit=8)
        self.assertFalse(r.artifacts())
        self.assertEqual(r.submission_trace()["balance"]["dispatched"], 8)

    def test_text(self):
        r = self.go(
            [*self.written, scripted("Wait. Stop."), scripted("PASS")],
            goal="What should each sign say?",
            parts=[dict(goal=x, check="Say it.") for x in ["Wait.", "Stop."]],
        )
        self.assertFalse(rows(r.submission_trace(), "child_preflight"))
        self.assertEqual(r.status, "completed")

    def test_repair_and_notes(self):
        extra = ['MYRMIA {"note":"Check the colors."}', "Proceed.", "FAIL Use Wait."]
        self.written[1] = scripted('PASS\n1 FIXED "Wait."')
        r = self.go([*map(scripted, extra), *self.written, *finish()])
        t = r.submission_trace()
        self.assertTrue(rows(t, "note"))
        [repair] = [s for s in rows(t, "send") if s["role"]["kind"] == "repair"]
        self.assertIn("Use Wait.", str(repair["payload"]))
        self.assertIn(GOAL, repair["payload"]["messages"][0]["content"])
        self.assertEqual(r.status, "completed", t["run"].get("error"))

    def test_consent(self):
        r = self.go(
            [scripted('MYRMIA {"question":"May I draft?", "kind":"permission"}')],
            goal=GOAL + " Ask before drafting.",
        )
        self.assertEqual(r.submission_trace()["pending"][0]["question"], "May I draft?")
        self.assertFalse(r.artifacts())

    def test_source(self):
        r = self.go(
            [*self.written, scripted("Wait. Stop."), scripted("PASS")],
            goal="What should each sign say?",
            parts=[dict(goal=x, check="Say it.") for x in ["Wait.", "Stop."]],
            files={"source.txt": "Sign evidence."},
        )
        t = r.submission_trace()
        self.assertNotIn("child_assignment", t["request"]["options"])
        self.assertIn("Sign evidence.", str(rows(t, "send")[1]["payload"]))

    def test_incomplete_proposal(self):
        parts = [part("red.txt"), part("red.txt")]
        r = self.go(
            [scripted("Stop."), scripted('PASS "Stop."')],
            goal="Write red.txt saying Stop.",
            parts=parts,
        )
        t = r.submission_trace()
        self.assertEqual(rows(t, "child_preflight")[0]["action"], "discard_split")
        self.assertFalse(rows(t, "owner_suggestion"))
        self.assertFalse(rows(t, "assignment")[0]["fields"].get("subtasks"))
        self.assertEqual(r.status, "completed")

    def test_small_window(self):
        large = self.live.return_value
        small = {"models": [dict(large["models"][0], context_length=512)]}

        def window(*args, **kwargs):
            return small if self.post.call_count else large

        self.live.side_effect = window
        with patch("myrmia.documents._get_json", side_effect=window):
            r = self.go([*self.written, *finish()])
        t = r.submission_trace()
        self.assertFalse(r.artifacts())
        self.assertTrue(rows(t, "child_preflight"))
        self.assertEqual(self.post.call_count, 1)
        self.assertFalse(t["balance"]["held"])

    def test_original_scope(self):
        for extra in (
            "Make a web page.",
            "Add extra.pdf.",
            "Read the attached evidence.pdf.",
            "Save a chart.png.",
        ):
            parts = [part("blue.txt"), part("red.txt")]
            parts[0]["goal"] += " " + extra
            r = self.go(finish(), parts=parts)
            t = r.submission_trace()
            [choice] = rows(t, "child_preflight")
            self.assertEqual(choice["action"], "discard_split")
            self.assertTrue(choice["scope_error"])
            self.assertFalse(rows(t, "assignment")[0]["fields"].get("subtasks"))
            self.assertEqual(r.status, "completed")

    def test_partial_conflict_with_known_targets(self):
        for other in (part("blue.txt"), dict(goal="Describe red.", check="Use red.")):
            r = self.go(finish(), parts=[part("blue.txt"), other])
            t = r.submission_trace()
            self.assertEqual(rows(t, "child_preflight")[0]["action"], "discard_split")
            self.assertFalse(rows(t, "assignment")[0]["fields"].get("subtasks"))
            self.assertEqual(r.status, "completed")


class Observation(TestCase):
    def test_wait_failure_is_saved(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from benchmarks import assignment
        from myrmia.api import Run
        from myrmia.ollama_review import MODEL

        ps = {"models": [dict(name=MODEL, context_length=262144)]}
        with (
            TemporaryDirectory() as directory,
            patch("myrmia.documents._get_json", return_value=ps),
            patch("myrmia.workers.openai_compat._get_json", return_value=ps),
            patch(
                "myrmia.workers.openai_compat._post_json",
                return_value=scripted(json.dumps(plan([]))),
            ) as post,
            patch.object(Run, "wait", side_effect=TimeoutError("Interrupted")),
        ):
            root = Path(directory)
            with self.assertRaises(TimeoutError):
                assignment.observe(root, dict(prompt="What color is snow?"))
            self.assertEqual(post.call_count, 1)
            self.assertEqual(assignment.read(root / "first.json")["phase"], "wait")
            self.assertEqual(
                assignment.read(root / "interrupted-trace.json")["balance"]["planning"], 1
            )
            self.assertFalse((root / "verified.json").exists())
