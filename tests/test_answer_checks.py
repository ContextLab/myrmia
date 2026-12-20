"""Whole-answer and source checks on the public linked chat path."""

import json
import tempfile
import unittest
from contextlib import nullcontext
from unittest.mock import patch

from myrmia import Client, DocumentOptions
from tests.test_models import reply

QUESTION = "For 3 groups at 10 each, add 2 extras. How many?"
CLEAR = QUESTION + " Add the extras once for the entire order."
BASIS = 'BASIS "once for the entire order" "The extras apply to all groups together"\n'
NUMBER = "Return just the number."


def v3_contract(original):
    def pinned(*args):
        rules = original(*args)
        return dict(rules, version=3) if rules.get("scope") else rules

    return pinned


class LinkedChat(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.client = Client(tmp.name)
        self.addCleanup(self.client.close)
        self.worker = self.client.add_worker("local", endpoint="http://127.0.0.1:18623/v1")
        for p in (
            patch.object(self.client._store, "transport_slot", return_value=nullcontext()),
            patch("myrmia.documents._get_json", return_value={}),
            patch("myrmia.workers.openai_compat._post_json"),
        ):
            self.post = p.start()
            self.addCleanup(p.stop)

    def job(self, goal, *answers, calls=None, **kwargs):
        self.post.reset_mock()
        self.post.side_effect = [reply(text) for text in answers]
        return self.client.submit_prompt(
            goal, worker=self.worker, plan=False, max_calls=calls or len(answers), **kwargs
        ).wait(6)


class AnswerChecks(LinkedChat):
    def test_substring_cannot_pass(self):
        for goal, body, verdict in (
            ("Add 5 and 7. Give just the number.", "**12**", 'PASS "12"'),
            ("Return only a JSON object.", '{"x":1} more', 'PASS "1"'),
            ("Reply in one line.", "A\nB", 'PASS "A"'),
        ):
            with self.subTest(goal=goal):
                run = self.job(goal, body, verdict)
                self.assertEqual(run.status, "failed")
                self.assertFalse(run.artifacts())
                self.assertEqual(run.snapshot()["run"]["calls_made"], 2)

    def test_repaired_shape(self):
        for candidate, expected in [("**12**", "failed"), ("12", "completed")]:
            run = self.job(
                "Add 5 and 7. " + NUMBER,
                "**12**",
                'PASS "12"',
                candidate,
                'PASS\n1 FIXED "12"',
            )
            self.assertEqual(run.status, expected, run.snapshot()["run"])
            self.assertEqual(self.post.call_count, 4)
            for call in self.post.call_args_list[-2:]:
                self.assertIn("whole answer", str(call))

    def test_scope(self):
        for verdict in ('PASS "32"', 'BASIS "10 each"\nPASS "32"', BASIS + 'PASS "32"'):
            run = self.job(QUESTION, "32", verdict)
            self.assertEqual(run.status, "failed")
        run = self.job(CLEAR, "32", BASIS + 'PASS "32"')
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertIn("BASIS", str(self.post.call_args))
        self.assertIn("scope", str(self.post.call_args_list[0]))

    def test_alternatives(self):
        body = "32 if shared or 36 if separate"
        for second, expected in [
            ("36 if separate", "completed"),
            ("32 if shared", "failed"),
            ("32", "failed"),
        ]:
            verdict = f'CASES "32 if shared" "{second}"\nPASS "32 if shared"'
            run = self.job(QUESTION, body, verdict)
            self.assertEqual(run.status, expected, run.snapshot()["run"])

    def test_question(self):
        run = self.job(
            QUESTION + " " + NUMBER, 'MYRMIA {"question":"How are extras allocated?"}', calls=3
        )
        before = run.submission_trace()
        self.post.side_effect = [reply("32"), reply(BASIS + 'PASS "32"')]
        run.respond(before["pending"][0]["id"], "Apply once for the entire order.").wait(6)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(run.snapshot()["run"]["calls_made"], 3)

    def test_attachment(self):
        run = self.job(
            QUESTION,
            "32",
            BASIS + 'PASS "32"',
            files={"note.txt": "Add extras once for the entire order."},
        )
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertIn("once for the entire order", str(self.post.call_args))

    def test_scoped_recheck(self):
        run = self.job(
            CLEAR, "36", "FAIL ASSUMPTION extras are shared", "32", BASIS + 'PASS\n1 FIXED "32"'
        )
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertIn("BASIS", str(self.post.call_args))

    def test_whole_formats(self):
        from myrmia.answer_checks import conforms

        for shape, valid, invalid in [
            ("number", " -4.2e+5\n", ["**12**", "1\n2", "5 kg", "NaN", "1."]),
            ("integer", "+12", ["2.1", "3e2", "1/3"]),
            ("line", "Line 1\n", ["a\rb", "x\u2028y"]),
            (
                "object",
                '{"x":"a\\"b"}',
                ['{"x":1,"\\u0078":2}', '{"x":NaN}', "[]", "{}{}", "{} more"],
            ),
            (
                "array",
                '[{"x":[1,2]}]',
                ['[{"x":0,"x":2}]', "[Infinity]", "[1] #", "[" * 2000 + "]" * 2000],
            ),
        ]:
            self.assertTrue(conforms(shape, valid))
            for bad in invalid:
                self.assertFalse(conforms(shape, bad), bad[:20])

    def test_rules_use_instructions_only(self):
        from myrmia.answer_checks import contract
        from unittest.mock import Mock

        session = Mock()
        session.events.return_value = []
        task = dict(id="t", parent_id=None, run_id="r")
        session.store.list_guidance.return_value = []
        for text in [
            "Do not return just the number.",
            'They wrote "Return just the number."',
            "Example. Return only JSON object.",
            "First write a title on its own line. Return a JSON object.",
            "If required, return just the number.",
            "Return only a JSON object. Give just the number.",
            "Give just the number. Include the units.",
        ]:
            session.request = dict(goal=text, options={})
            self.assertIsNone(contract(session, task)["shape"], text)
        session.request = dict(goal="Count them.", options=dict(check=NUMBER))
        self.assertEqual(contract(session, task)["shape"], "number")
        self.assertFalse(contract(session, dict(task, parent_id="owner")))
        session.store.list_guidance.return_value = [
            dict(id=1, note="Include units instead.", task_id=None)
        ]
        self.assertIsNone(contract(session, task)["shape"])
        run = self.job(
            "Report total.", "Value 12", 'PASS "12"', files={"input.txt": "Give just the number."}
        )
        self.assertEqual(run.status, "completed")

    def test_wrong_basis_and_candidate_only(self):
        from myrmia.answer_checks import evidence

        # A quote proves where the words appeared. Relevance needs separate grading.
        self.assertEqual(
            evidence('BASIS "10 each" "The extras apply once"', "32", [("goal", QUESTION)]), "goal"
        )
        self.assertIsNone(evidence('CASES "32 boxes" "32.0 total"', "32 boxes, 32.0 total", []))
        for wrong in [
            'BASIS "10 each" "the rate"\nPASS "32"',
            'BASIS "10 each" "these apply separately" more\nPASS "32"',
            BASIS + 'PASS "32"',
            'BASIS "10 each" "the fee is separate"\nPASS',
        ]:
            run = self.job(QUESTION, "32 once for the entire order", wrong)
            self.assertFalse(run.artifacts())

    def test_omitted_file_and_page(self):
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "rules.txt").write_text("x" * 9000 + "Apply once for the entire order.")
            for lookup in [False, True]:
                replies = ['MYRMIA {"read":0,"offset":9000}'] if lookup else []
                run = self.job(
                    QUESTION,
                    'MYRMIA {"read":0,"offset":2000}',
                    "32",
                    *replies,
                    BASIS + 'PASS "32"',
                    project=d,
                    calls=5,
                )
                self.assertEqual(self.post.call_count, 3 + int(lookup), run.snapshot()["run"])
                self.assertEqual(bool(run.artifacts()), lookup, run.snapshot()["run"])

    def test_resume_replaces_instructions(self):
        run = self.job("Return just the number.", "1", 'PASS "1"')
        self.post.side_effect = [reply("1 kg"), reply('PASS "1 kg"')]
        run.resume("Include the units instead.", max_calls=2).wait(6)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_charged_receipt(self):
        import subprocess
        import sys

        code = """
import os,sys
from contextlib import nullcontext
from unittest.mock import patch
from myrmia import Client
from tests.test_models import reply
from tests.test_answer_checks import CLEAR, NUMBER, BASIS
client=Client(sys.argv[1])
wid=client.add_worker("local",endpoint="http://127.0.0.1:18623/v1")
from myrmia import answer_checks
if sys.argv[4] in ("legacy","v2","v3"):
    original=answer_checks.contract
    def old_contract(*args):
        rules=original(*args)
        rules.pop("delivery",None)
        if sys.argv[4]!="legacy":
            return dict(rules,version=int(sys.argv[4][1:]))
        rules.pop("base_rate",None)
        return dict(rules,version=1)
    answer_checks.contract=old_contract
finish=client._controller._finish_check
def interrupt(*args,**kwargs):
    if client._store.get_attempt(args[2])["kind"]=="repair":
        os._exit(43)
    return finish(*args,**kwargs)
client._controller._finish_check=interrupt
with patch.object(client._store,"transport_slot",return_value=nullcontext()),patch("myrmia.documents._get_json",return_value={}),patch("myrmia.workers.openai_compat._post_json",side_effect=[reply("36"),reply("FAIL total"),reply(sys.argv[2]),reply(sys.argv[3])]):
    goal=CLEAR if sys.argv[4] in ("standard","v2","v3") else "Pay $10 per person. Add $2 to the whole order for 3 people. How much in total?"
    client.submit_prompt(goal+" "+NUMBER,worker=wid,plan=False,max_calls=4).wait(6)
"""
        approval = 'PASS\n1 FIXED "32"'
        spaced = BASIS + '\nPASS\n\n1 FIXED "32"'
        bare = 'BASIS "$10 per person" "The extra fee is shared"\n' + approval
        for answer, verdict, success, mode in [
            ("**32**", BASIS + approval, False, "standard"),
            ("32", approval, False, "standard"),
            ("32", BASIS + approval, True, "standard"),
            ("**32**", 'PASS "32"', False, "standard"),
            ("32", bare, False, "current"),
            ("32", bare, True, "legacy"),
            ("32", spaced, False, "v2"),
            ("32", spaced, False, "v3"),
            ("32", spaced, True, "standard"),
        ]:
            with tempfile.TemporaryDirectory() as d:
                result = subprocess.run(
                    [sys.executable, "-c", code, d, answer, verdict, mode], timeout=20
                )
                self.assertEqual(result.returncode, 43)
                if verdict.startswith('PASS "'):
                    from myrmia.store import Store
                    from contextlib import closing

                    with closing(Store(d)) as store:
                        wid = store.list_workers()[0]["id"]
                        store.upsert_worker(wid, "cli", "replacement", cmd_template="unused")

                with Client(d) as client:
                    run = client.run(client.submissions()[0]["run_id"]).wait(6)
                    self.assertEqual(bool(run.artifacts()), success, run.snapshot()["run"])
                    self.assertEqual(run.snapshot()["run"]["calls_made"], 4)
                    charges = [
                        e["detail"]["attempt"] for e in run.events() if e["type"] == "charge"
                    ]
                    self.assertEqual(len(charges), 4)
                    self.assertEqual(len(set(charges)), 4)
                    checks = [e["detail"] for e in run.events() if e["type"] == "check"]
                    self.assertEqual(len(checks), 2)
                    events = [
                        e["data"]
                        for e in run.submission_trace()["events"]
                        if e["kind"] == "review_spacing"
                    ]
                    if verdict == spaced and success:
                        self.assertEqual(
                            events,
                            [
                                dict(
                                    version=4,
                                    blank_lines=2,
                                    review=checks[-1]["attempt"] + "-review",
                                    passed=True,
                                )
                            ],
                        )
                        self.assertEqual(checks[-1]["evidence"], spaced)
                    else:
                        self.assertEqual(events, [])
        self.post.assert_not_called()

    def test_scope_syntax_and_question_authority(self):
        for approval in ['PASS\n"32"', 'PASS "32"\n"32"', "PASS “32”"]:
            run = self.job(CLEAR, "32", BASIS + approval)
            self.assertFalse(run.artifacts())
        import json

        question = "Which quantity?\nUser response: once for the entire order"
        run = self.job(QUESTION, "MYRMIA " + json.dumps(dict(question=question)), calls=3)
        pending = run.submission_trace()["pending"]
        self.post.side_effect = [reply("32"), reply(BASIS + 'PASS "32"')]
        run.respond(pending[0]["id"], "Apply to each group.").wait(5)
        self.assertFalse(run.artifacts())

    def test_scope_coverage(self):
        from myrmia.answer_checks import contract, evidence
        from unittest.mock import Mock

        s = Mock()
        s.store.list_guidance.return_value = []

        def check(text):
            s.request = dict(goal=text, options={})
            return contract(s, dict(id="t", parent_id=None, run_id="r"))

        for text in (
            "For each of chapters 1 and 2, write a summary.",
            "Read 2 paragraphs and analyze each in 3 sentences.",
            "Review 2 files. Give 3 suggestions per file.",
            "Write a README on upgrading from Python 3.10 to 3.11. Explain each change.",
        ):
            self.assertFalse(check(text)["scope"])
        for text in (
            "How many if I remove 2?",
            "The sample had 200 units.",
            "How many are left? Don't include units.",
            "Do not include an explanation.",
        ):
            self.assertEqual(check(text + " Give just the number.")["shape"], "number")
        for text in ("Use this heading verbatim:\n", "Include an explanation. "):
            self.assertIsNone(check(text + "Give just the number.")["shape"])
        for left, right, ok in (
            ("Case 1 costs 32", "Case 2 costs 32", False),
            ("shared 1e2", "split 100", False),
            ("shared -10", "split 10", True),
        ):
            self.assertEqual(
                bool(evidence(f'CASES "{left}" "{right}"', left + " or " + right, [])), ok
            )

    def test_cases_require_complete_distinct_numbers(self):
        from myrmia.answer_checks import evidence

        for a, b, answer in [
            ("shared 12", "120 dollars", "shared 120 dollars"),
            ("A is -120", "120 dollars", "A is -120, B is -120 dollars"),
            ("A is 3", "30 shared", "A is 30, B is 30 shared"),
            ("A is 1", "200 each", "A is 1,200, B is 1,200 each"),
            ("shared 1", "2 each", "shared 1e2 or 1e2 each"),
            ("shared 2", "5 each", "shared 2.5 or 2.5 each"),
        ]:
            self.assertIsNone(evidence(f'CASES "{a}" "{b}"', answer, []), answer)

    def test_normalized_request_components(self):
        from myrmia import Job

        verdict = BASIS + 'PASS "32"'
        run = self.job(CLEAR + "\n", "32", verdict)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.post.side_effect = [reply("32"), reply(verdict)]
        run = self.client.submit(
            Job(
                QUESTION,
                self.worker,
                "Confirm total.",
                instructions=" Add extras once for the entire order. Answer directly. ",
                max_calls=2,
            )
        ).wait(6)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_quantity_clarification_keeps_format(self):
        for suffix in ("", " Answer with just the number.", " Do not use Markdown."):
            run = self.job(
                QUESTION + " " + NUMBER, 'MYRMIA {"question":"How are extras allocated?"}', calls=3
            )
            self.post.side_effect = [reply("**32**"), reply(BASIS + 'PASS "32"')]
            run.respond(
                run.submission_trace()["pending"][0]["id"],
                "Add the two units once for the entire order." + suffix,
            ).wait(6)
            self.assertEqual(run.status, "failed")
            self.assertIn("whole answer", str(self.post.call_args))

    def test_supplemental_plain_text(self):
        from myrmia import DocumentOptions
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "rules.txt").write_text(
                "z" * 2100 + "Apply once for the entire order." + "x" * 8000
            )
            run = self.job(
                QUESTION + " See rules.txt.",
                'MYRMIA {"read":0,"offset":5000}',
                "32",
                BASIS + 'PASS "32"',
                project=d,
                calls=6,
                documents=DocumentOptions(context=32768),
            )
            self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_prior_literal_verdicts(self):
        # Replay the original public replies from literal-results without inference.
        library = "The library received 83 donated books. We set aside 11 for repair and shelved the rest equally on 6 empty shelves. How many books went on each shelf? Give just the number."
        discount = "Our workshop fee is $40 per person. A family of three has a $5 discount listed on the booking. How much should I enter as the group total?"
        single = "**$115**\n\n- 3 people × $40/person = $120\n- $120 − $5 discount = **$115**"
        for prompt, answer, approval in [
            (library, "**12**", 'PASS "12"'),
            (discount, single, 'PASS "$115"'),
        ]:
            run = self.job(prompt, answer, approval)
            self.assertEqual(run.status, "failed")
            self.assertFalse(run.artifacts())
            self.assertEqual(self.post.call_count, 2)
        # A bare rate cannot establish the discount scope.
        irrelevant = 'BASIS "$40 per person" "The discount applies once to the group"\n'
        run = self.job(discount, single, irrelevant + 'PASS "$115"')
        self.assertFalse(run.artifacts())
        self.assertIn("rate", run.snapshot()["run"]["error"].lower())

    def test_scoped_planner_context(self):
        plan = dict(
            title="Estimate", instructions="Tentative hint ABC", check="Suggestion XYZ", subtasks=[]
        )
        self.post.side_effect = [
            reply(json.dumps(plan)),
            reply("36"),
            reply("FAIL: count extras only once"),
            reply("32"),
            reply(BASIS + 'PASS\n1 FIXED "32"'),
        ]
        run = self.client.submit_prompt(
            CLEAR + " " + NUMBER,
            worker=self.worker,
            max_calls=8,
            documents=DocumentOptions(context=32768),
        ).wait(6)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        self.assertEqual(self.post.call_count, 5)
        for i, call in enumerate(self.post.call_args_list[1:]):
            body = str(call.args[1]["messages"])
            self.assertIn(CLEAR, body)
            for part in ("Tentative hint ABC", "Suggestion XYZ"):
                self.assertNotIn(part, body)
            if i % 2:
                self.assertNotIn("CASES", body)
                self.assertIn("BASIS", body)
            if i >= 2:
                self.assertIn("count extras only once", body)
        events = [
            e["data"] for e in run.submission_trace()["events"] if e["kind"] == "owner_context"
        ]
        self.assertEqual([e["included"] for e in events], [False, False, False, False])
        self.assertEqual([e["reason"] for e in events], ["independent_text", "scoped_review"] * 2)

    def test_mixed_reviews_stop_without_repair(self):
        for objection in (
            "FAIL",
            "FAIL: ",
            "FAILURE",
            "FAIL ASSUMPTION",
            'FAIL wrong\nPASS "32"',
            'FAIL wrong PASS "32"',
            "FAIL PASS",
            "FAIL wrong\npass",
            'FAIL wrong\nPass: "32"',
            "FAIL wrong\n" + BASIS,
            BASIS + "FAIL reason",
            BASIS + 'CASES "one 1" "two 2"',
        ):
            with self.subTest(reply=objection):
                run = self.job(CLEAR, "32", objection, "32", BASIS + 'PASS "32"')
                self.assertEqual(self.post.call_count, 2)
                self.assertFalse(run.artifacts())
                self.assertIn("verdict", run.snapshot()["run"]["error"].lower())
        for rejection in [
            "FAIL wrong.\nFix the total.",
            "FAIL: change the number",
            "FAIL ASSUMPTION extras need support",
            'FAIL ASSUMPTION Show both cases "32 if shared" and "36 if per group".',
        ]:
            run = self.job(CLEAR, "36", rejection, "32", BASIS + 'PASS\n1 FIXED "32"')
            self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_rate_scope(self):
        goal = "Share the credit once per group and pay £40.50 per person. We have a £5 credit for 3 people. How much in total?"
        for quote, ok in [
            ("£40.50 per person", False),
            ("per person", False),
            ("credit once per group", True),
        ]:
            run = self.job(
                goal, "116.50", f'BASIS "{quote}" "Apply the credit once"\nPASS "116.50"'
            )
            self.assertEqual(bool(run.artifacts()), ok, run.snapshot()["run"])
        run = self.job(
            "Pay £40.50 per person. We have a £5 credit for 3 people. How much in total?",
            "116.50",
            'BASIS "one credit per group" "Apply the credit once"\nPASS "116.50"',
            files={"rule.txt": "Use one credit per group."},
        )
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        run = self.job(
            "Pay £40.50 per person. We have 3 people. How much in total?",
            "121.50",
            'BASIS "£40.50 per person" "The fee repeats per guest"\nPASS "121.50"',
        )
        self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_repeated_rate_and_clarification(self):
        goal = "Pay $40 per person, including tax. A family of three has a $5 discount through 12/31. How much is the group total?"
        bare = 'BASIS "$40 per person," "The discount is shared"\nPASS "115"'
        run = self.job(goal, "115", bare, files={"rates.txt": "$40 per person, including tax."})
        self.assertFalse(run.artifacts())
        run = self.job(goal, 'MYRMIA {"question":"Is the discount shared?"}', calls=3)
        self.post.side_effect = [
            reply("115"),
            reply('BASIS "one discount per group" "The discount is shared"\nPASS "115"'),
        ]
        run.respond(
            run.submission_trace()["pending"][0]["id"], "Apply one discount per group."
        ).wait(6)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])

    def test_rate_suffix_and_date(self):
        from myrmia.answer_checks import contract
        from unittest.mock import Mock

        s = Mock()
        s.store.list_guidance.return_value = []
        for suffix, guard in [
            ("/person", False),
            (" / person", False),
            (" each", False),
            (" for tickets booked by 12/31", True),
        ]:
            s.request = dict(
                goal=f"Rentals cost $40 per person. Add $5{suffix}. How much in total?", options={}
            )
            rules = contract(s, dict(id="t", parent_id=None, run_id="r"))
            self.assertEqual("base_rate" in rules, guard)

    def test_recorded_scoped_approvals(self):
        """Replay public model outputs, then substitute only a conforming last verdict."""
        from pathlib import Path

        path = (
            Path(__file__).resolve().parents[1]
            / "plans/allocation/independent-results/observations.json"
        )
        rows = json.loads(path.read_text(encoding="utf-8"))["records"]
        for number, valid in [
            (
                "03",
                'BASIS "all 5 tins in the shed are empty and usable" "Subtract five available tins from twelve required"\nPASS\n1 FIXED "7 more tins"',
            ),
            (
                "04",
                'BASIS "Finished mugs (individual pieces): 23" "The March batch has 23 mugs and 34 tiles, each paid at the stated piece rate"\nPASS "297"',
            ),
        ]:
            (row,) = [
                r
                for r in rows
                if r["arm"] == "candidate-strict" and r["id"].startswith(number + "-")
            ]
            replies = [c["public_reply"] for c in row["calls"]]
            for replace in [False, True]:
                with self.subTest(case=number, replace=replace):
                    self.post.reset_mock()
                    texts = replies[:-1] + [valid] if replace else replies
                    self.post.side_effect = [reply(t) for t in texts]
                    run = self.client.submit_prompt(
                        row["prompt"],
                        worker=self.worker,
                        files=row["arguments"].get("files", {}),
                        documents=DocumentOptions(context=32768),
                        max_calls=16,
                    ).wait(6)
                    self.assertEqual(self.post.call_count, len(texts), run.snapshot()["run"])
                    self.assertEqual(
                        run.status, "completed" if replace else "failed", run.snapshot()["run"]
                    )
                    messages = self.post.call_args.args[1]["messages"]
                    check = "\n".join(m["content"] for m in messages)
                    self.assertIn("two space-separated JSON strings", check)
                    self.assertIn("one continuous", check)
                    self.assertNotIn("Tentative planner suggestions", check)
                    if number == "03":
                        self.assertIn("earlier drafts", check)
                        self.assertIn("closing quote", check)
                        self.assertIn(replies[2], check)
                    else:
                        self.assertIn(row["arguments"]["files"]["export.txt"], check)
                        self.assertNotIn("CASES", check)
