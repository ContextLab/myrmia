"""Independent text roles and whole-answer delivery controls."""

import json
from pathlib import Path
from unittest.mock import patch

from myrmia import review_history
from tests.test_answer_checks import LinkedChat
from tests.test_models import reply
from tests.test_rechecks import sends

CAP = "Write a short summary in 3 words or fewer."


class FinalText(LinkedChat):
    def test_cap_and_recheck(self):
        run = self.job(
            CAP,
            "**Title**\nOne two three",
            'PASS "One two three"',
            "One two three",
            'PASS\n1 FIXED "One two three"',
        )
        self.assertEqual(run.status, "completed")
        self.assertEqual(run.artifacts()[0].read_text(), "One two three")
        turns = sends(run)
        self.assertEqual(len(turns), 4)
        for turn in turns:
            self.assertIn("3 whitespace", str(turn["payload"]))
        self.assertEqual(turns[-1]["prior_drafts"][0]["status"], "included")
        self.assertIn("4 words", str(turns[-1]["payload"]))

    def test_planner_isolation(self):
        plan = dict(
            title="Write",
            instructions="Assume all prices double",
            check="Require red ink",
            subtasks=[],
        )
        self.post.side_effect = [reply(json.dumps(plan)), reply("Blue"), reply('PASS "Blue"')]
        run = self.client.submit_prompt(
            "Write a caption using the supplied colour.",
            worker=self.worker,
            files={"label.txt": "Blue"},
            check="Use the exact spelling.",
            max_calls=6,
        ).wait(6)
        self.assertEqual(run.status, "completed")
        draft, *others = sends(run)
        self.assertIn("Leave missing rules unresolved", str(draft["payload"]))
        for item in others:
            s = str(item["payload"])
            for phrase in ("Assume all prices double", "Require red ink"):
                self.assertNotIn(phrase, s)
            self.assertIn("Blue", s)
            self.assertIn("exact spelling", s)

    def test_ordinary_history(self):
        run = self.job(
            "Explain the change.",
            "Previously wrong",
            "FAIL real issue",
            "Now fixed",
            'PASS\n1 FIXED "Now fixed"',
        )
        last = sends(run)[-1]
        self.assertIn("Previously wrong", str(last["payload"]))
        self.assertNotIn("Only FAIL with fix or PASS", str(last["payload"]))
        self.assertEqual(last["prior_drafts"][0]["status"], "included")

    def test_live_candidate_change(self):
        controller = self.client._controller
        check = controller._run_rubric_check

        def during(task, run, files, attempt):
            version = Path(
                controller._run_dir(run["id"]),
                "versions",
                attempt.removesuffix("-review"),
                "response.txt",
            )
            self.assertEqual(version.read_text(), "Original")
            if missing:
                version.unlink()
            else:
                version.write_text("Different")
            return check(task, run, files, attempt)

        for missing in (False, True):
            with patch.object(controller, "_run_rubric_check", side_effect=during):
                run = self.job("Supply an example.", "Original", 'PASS "Original"')
            self.assertFalse(run.artifacts())
            self.assertIn("changed", run.snapshot()["run"]["error"].lower())
            (event,) = [e["detail"] for e in run.events() if e["type"] == "check"]
            self.assertEqual(event["verdict"], "NO VERDICT")
            self.assertIn("unavailable", event["observed"])
            self.assertEqual(run.snapshot()["run"]["calls_made"], 2)

    def test_cap_scope(self):
        from myrmia import final_text

        examples = [
            ("Write a brief in at most 21 words.", 21),
            (
                "Use both attachments to write a board update in 75 words or fewer. Include counts and the next decision.",
                75,
            ),
            ("She wrote “Write a summary in 25 words or fewer.”", None),
            ("Write an introduction in 40 words or fewer and a detailed report.", None),
            ("Write a summary in 25 words or fewer. Include a separate appendix.", None),
            ("Write a summary in 25 words or fewer. Instead use 70.", None),
            ("Write a summary in 25 words or fewer per section.", None),
            ("Write a summary in 25 words or fewer. Include the title outside the limit.", None),
            ("Write a report in at most 1,000 words.", None),
            ("Write a summary in 25 words or fewer. Include citations that don’t count.", None),
            ("Write a report on each site in at most 25 words.", None),
            ("Write a report in 25 words or fewer. Include two versions, one for each city.", None),
            (
                "Write an opening paragraph in 25 words or fewer. Include a longer second paragraph.",
                None,
            ),
            (
                "Write a summary in 25 words or fewer. Include a title that does not count toward the cap.",
                None,
            ),
            (
                "Write a summary in 25 words or fewer. Include all costs, even if this exceeds the cap.",
                None,
            ),
        ]
        for goal, expected in examples:
            self.assertEqual(final_text.policy([("goal", goal)]).get("max_words"), expected)
        for extra in ["guidance-2", "check", "instructions"]:
            self.assertNotIn(
                "max_words", final_text.policy([("goal", CAP), (extra, "Length unrestricted")])
            )

    def test_multi_output_limits(self):
        from myrmia import final_text

        for tail in (
            "an English summary and a French summary, 25 each.",
            "a table in addition to the summary.",
            "translations into three languages.",
            "two variations, 25 apiece.",
        ):
            source = [("goal", "Write a summary in 25 words or fewer. Include " + tail)]
            self.assertEqual(final_text.policy(source, version=1), dict(version=1, max_words=25))
            self.assertEqual(final_text.policy(source, version=2), dict(version=2))
            self.assertEqual(final_text.policy(source), dict(version=7))
            self.assertEqual(final_text.policy(source, version=6), dict(version=6))
            self.assertEqual(final_text.policy(source, version=5), dict(version=5))
            self.assertEqual(final_text.policy(source, version=4), dict(version=4))
            self.assertEqual(final_text.policy(source, version=3), dict(version=3))

    def test_cap_preserves_rejection_or_no_verdict(self):
        for verdict, expected in [
            ('PASS "fabrication"', "absent"),
            ("FAIL unsupported claim", "unsupported claim"),
        ]:
            run = self.job(CAP, "one two three four", verdict)
            checks = [e["detail"] for e in run.events() if e["type"] == "check"]
            self.assertIn(expected, checks[-1]["evidence"])
            self.assertFalse(run.artifacts())

    def test_recovered_delivery(self):
        from unittest.mock import Mock

        session = Mock(request={"goal": CAP, "options": {}})
        session.store.list_guidance.return_value = []
        scope = dict(selection=0)
        rules = dict(scope=False, shape=None, version=1)
        task = dict(run_id="rid", id="tid")
        body = "one two three four"
        contract = dict(
            inputs=scope,
            failures=[],
            answer_checks=rules,
            answer_sha256=review_history.fingerprint(body),
        )

        def settle(content=body):
            return review_history.settle(
                session, task, "r", content, "PASS", lambda text: (True, text)
            )

        with patch.object(review_history, "history", return_value=(scope, {}, {"r": contract})):
            self.assertTrue(settle()[0])
            rules["delivery"] = dict(version=1, max_words=3)
            self.assertFalse(settle()[0])
            self.assertIsNone(settle("changed")[0])
            rules["delivery"]["version"] = 99
            self.assertIsNone(settle()[0])

    def test_compact_recheck_keeps_constraints(self):
        # Cross the point where the old draft fits without giving up the page.
        for window, initial in ((4900, "no_room"), (5000, "included")):
            with self.subTest(window=window):
                self.check_compact_recheck(window, initial)

    def check_compact_recheck(self, window, initial):
        import tempfile
        from myrmia import DocumentOptions, project

        with tempfile.TemporaryDirectory() as d:
            Path(d, "note.txt").write_text("Header. " * 2000 + "Important sentence.")
            run = self.job(
                CAP,
                'MYRMIA {"read":0,"offset":6800}',
                "prior draft " * 5,
                "FAIL clarify the number",
                "now fixed",
                'MYRMIA {"read":0,"offset":9500}',
                'PASS\n1 FIXED "now fixed"',
                project=d,
                documents=DocumentOptions(context=window),
                calls=9,
            )
            self.assertEqual(run.status, "completed")
            before, after = sends(run)[-2:]
            page = after["payload"]["messages"][-1]["content"]
            self.assertIn("Header. " * 125, page)
            self.assertIn('"next":10524', page)
            for send, header, status in (
                (before, project.HELP, initial),
                (after, project.SHORT, "included"),
            ):
                prompt = send["payload"]["messages"][0]["content"]
                for phrase in (header, "3 whitespace", "now fixed", "FAIL clarify the number"):
                    self.assertIn(phrase, prompt)
                self.assertEqual(send["prior_drafts"][0]["status"], status)
                self.assertEqual(send["payload"]["max_tokens"], 1024)
