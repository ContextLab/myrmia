"""Hold model replies fixed across the matched study and subsequent trials. No live model."""

import json
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from myrmia import DocumentOptions, PromptError, answer_checks
from myrmia.review_history import bind as bind_review
from tests.test_answer_checks import LinkedChat
from tests.test_models import reply


def pilot_instruction(policy, *, checking, scoped, repair):
    """Freeze the original pilot wording separately from today's decision replay."""
    assert not scoped and "max_words" not in policy
    if not checking:
        return (
            "\nReconcile headline and calculation. Check each alternative and constraint. Separate facts from inferences. "
            "For missing rules give labeled alternatives or ask unless authorized to assume."
        )
    text = (
        "\nReject headline, step or conclusion conflicts. Check each alternative and constraint."
        " For PASS quote a short contiguous CURRENT ANSWER span as a JSON string, never a source. Keep Markdown."
    )
    if repair:
        text += " Compare objections to earlier drafts if present. Corrected errors are FIXED."
    text += (
        "\nRecompute. Try rival readings of labels, units or scope. No default guesses. Missing fact "
        "changes required result? Unless alternatives, clarification or permission "
        "to assume, FAIL ASSUMPTION with fact, both outcomes and other errors. "
    )
    if not repair:
        text += 'Only FAIL with fix or PASS "exact excerpt" (JSON string). No wrappers, objects or commentary.'
    return text


def pilot_sections(sources, body):
    return "\nANSWER:\n" + body + sources


def support_instruction(policy, *, checking, scoped, repair):
    if checking:
        text = (
            "\nRecompute. Check headline vs steps and conclusion, constraints and each alternative. "
            "Could a rival reading change the required result? No default guesses. "
            + ("" if scoped else "Respect explicit rules and permission to assume. ")
            + "Only allow viable readings. Custom cannot settle missing terms. "
            "Unsupported choice even with alternatives? FAIL ASSUMPTION with missing rule, outcomes "
            "and other errors. Use FAIL with a fix for other errors. Stop on failure."
        )
        if repair and not scoped:
            text += " Compare earlier drafts if present. Mark corrections FIXED."
        text += (
            "\nCopy each answer quote as one continuous short excerpt from CURRENT ANSWER only. "
            "Keep Markdown."
        )
        if not scoped and not repair:
            text += ' PASS "exact excerpt" (JSON string). Stop at closing quote. No wrappers, objects or commentary.'
    else:
        text = (
            "\nAlign headline, steps and conclusion. Check each alternative and constraint. Label assumptions. "
            "Follow rules. If unresolved, give cases without favoring one by custom or guesswork, or ask."
        )
    if cap := policy.get("max_words"):
        text += f"\nWhole response limit: {cap} whitespace-separated words including headings."
    return text


@contextmanager
def historical(instruction):
    """Restore both separate question prompts for archived payload comparisons."""
    current = answer_checks.instruction

    def old(rules, *, checking=False, repair=False):
        text = current(rules, checking=checking, repair=repair)
        if "delivery" in rules and not checking:
            text = answer_checks.LEGACY_QUESTION + text
            if rules["scope"]:
                text += (
                    "\nOnly if still unresolved, give both labeled outcomes. If the requested format "
                    'prevents that, reply only MYRMIA {"question":"one precise question"}.'
                )
        return text

    with (
        patch("myrmia.final_text.instruction", instruction),
        patch("myrmia.answer_checks.instruction", old),
        patch("myrmia.table_checks.requirement", return_value=None),
    ):
        yield


def linked_instruction(policy, *, checking, scoped, repair):
    if checking:
        text = (
            "\nRecompute headline, steps, constraints and each alternative. Check dependent values against shared totals per group using source units. "
            "Can rival readings change the required result? No default guesses. "
            + ("" if scoped else "Respect explicit rules and permission to assume. ")
            + "Only allow viable readings. Custom is no proof. "
            "Unsupported choice even with alternatives? FAIL ASSUMPTION with missing rule, outcomes "
            "and other errors. Other faults? FAIL with fix. Stop on failure."
        )
        if repair and not scoped:
            text += " Compare earlier drafts if present. Mark corrections FIXED."
        text += "\nFor answer quotes copy one continuous excerpt from CURRENT ANSWER only. Keep Markdown."
        if not scoped and not repair:
            text += ' PASS "exact excerpt" (JSON string). Stop at closing quote. No wrappers, objects or commentary.'
    else:
        text = (
            "\nUse supplied rules and files first. Never invent exceptions. Label assumptions. "
            "Check each alternative and constraint. Align headline and steps. Recompute dependent values from shared totals per group using source units. "
            "When allowed, flag uncertainty in a draft or give labeled cases without favoring one. "
            "Only if asked to consult the user or a missing decision blocks a compliant answer, "
            'reply only MYRMIA {"question":"one precise question"}.'
        )
    if cap := policy.get("max_words"):
        text += f"\nWhole response limit: {cap} whitespace-separated words including headings."
    return text


def linked_approval(shape, repair):
    prompt = "\nBASIS needs the deciding source rule, never the answer. " + answer_checks._APPROVAL
    if shape not in ("number", "integer"):
        prompt += answer_checks._CASES
    if not repair:
        prompt += '\nLine 2 only (end at closing quote):\nPASS "exact answer excerpt"'
    return prompt


def linked_advisory(session, task, review, rules, body):
    from myrmia.table_checks import observation

    with patch("myrmia.table_checks.requirement", return_value=None):
        context = bind_review(session, task, review, rules, body)
    if "delivery" in rules and (hint := observation(body)):
        context["arithmetic"] = hint
    return context


class RecordedChecks(LinkedChat):
    def test_revised_rules(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "plans/allocation/twenty-results/observations.json"
        )
        cases = json.loads(path.read_bytes())["cases"]
        model = cases[0]["runs"]["reference"]["setup"]["model"]
        worker = self.client.add_worker(model, endpoint="http://127.0.0.1:18623/v1")
        for case in cases:
            for arm in ("reference", "candidate"):
                with self.subTest(case=case["id"], arm=arm):
                    self.replay(case, arm, worker, model)
                    if "Review quoted text absent from the output" in case["runs"][arm][
                        "first"
                    ].get("message", ""):
                        self.replay(case, arm, worker, model, retry_timeout=True)

    def study(self, name):
        path = Path(__file__).resolve().parents[1] / "plans/allocation" / name / "observations.json"
        cases = json.loads(path.read_bytes())["cases"]
        model = cases[0]["run"]["setup"]["model"]
        worker = self.client.add_worker(model, endpoint="http://127.0.0.1:18623/v1")
        return cases, worker, model

    def test_frozen_pilot_payloads(self):
        cases, worker, model = self.study("verification-pilot")
        for case in cases:
            with self.subTest(case=case["id"]):
                with (
                    patch("myrmia.final_text.CURRENT", 2),
                    historical(pilot_instruction),
                    patch("myrmia.final_text.sections", pilot_sections),
                ):
                    self.replay(case, None, worker, model, frozen=True)
                self.replay(case, None, worker, model)

    def test_support_payloads_and_decisions(self):
        cases, worker, model = self.study("support-results")
        for case in cases:
            with self.subTest(case=case["id"]):
                with (
                    patch("myrmia.final_text.CURRENT", 2),
                    historical(support_instruction),
                    patch("myrmia.answer_checks._approval_format", linked_approval),
                ):
                    self.replay(case, None, worker, model, frozen=True)
                turns = self.replay(case, None, worker, model, disputed=case["id"] == 4)
                if case["id"] == 4:
                    review = turns[-1]
                    self.assertEqual(review["arithmetic"], "included")
                    self.assertIn("(82-0)/1=82", str(review["payload"]))
                    self.assertIn("(167-1)/2=83", str(review["payload"]))
                    from myrmia.table_checks import observation

                    table = case["run"]["first"]["text"]
                    corrected = table.replace("82 | 0 |", "82 | 8 |").replace(
                        "83 | 1 |", "83 | 19 |"
                    )
                    self.assertIsNone(observation(corrected))

    def test_linked_repeat(self):
        self.check_study("linked-repeat")

    def test_linked_fresh(self):
        self.check_study("linked-fresh")

    def test_verdict_repeat(self):
        self.check_previous("verdict-repeat")

    def test_verdict_fresh(self):
        self.check_previous("verdict-fresh")

    def test_result_repeat(self):
        self.check_result_study("result-repeat")

    def test_result_followup(self):
        self.check_result_study("result-followup")

    def test_result_new(self):
        self.check_result_study("result-new")

    def test_evidence_repeat(self):
        with patch("myrmia.final_text.CURRENT", 4):
            self.check_verdict_study("evidence-repeat")

    def test_evidence_new(self):
        with patch("myrmia.final_text.CURRENT", 4):
            self.check_verdict_study("evidence-new")

    def test_current_evidence_repeat(self):
        self.check_current("evidence-repeat")

    def test_current_evidence_new(self):
        self.check_current("evidence-new")

    def test_reliability_repeat(self):
        self.check_verdict_study("reliability-repeat")

    def test_reliability_new(self):
        self.check_verdict_study("reliability-new")

    def test_whole_repeat(self):
        with patch("myrmia.final_text.CURRENT", 6):
            self.check_verdict_study("whole-repeat")

    def test_current_whole_repeat(self):
        self.check_current("whole-repeat")

    def test_whole_new(self):
        with patch("myrmia.final_text.CURRENT", 6):
            self.check_verdict_study("whole-new")

    def test_current_whole_new(self):
        self.check_current("whole-new")

    def test_format_repeat(self):
        with patch("myrmia.final_text.CURRENT", 5):
            self.check_verdict_study("format-repeat")

    def test_current_format_repeat(self):
        self.check_current("format-repeat")

    def test_workshop_evidence_locations(self):
        # Check the recorded links against original bytes, independent of replay.
        cases, _, _ = self.study("format-repeat")
        case = cases[3]
        run = case["run"]
        (event,) = [e["data"] for e in run["events"] if e["kind"] == "review_links"]
        review = run["calls"][-1]
        self.assertEqual(event["review"], review["attempt"])
        quotes, _ = json.JSONDecoder().raw_decode(review["reply"].removeprefix("PASS EXCEPTION "))
        self.assertEqual([x["row"] for x in event["links"]], [1, 2])
        for loc, quote in zip(event["links"], quotes, strict=True):
            (file,) = [f for f in run["setup"]["files"] if f"file-{f['id']}" == loc["source"]]
            raw = case["files"][file["path"]].encode()
            self.assertEqual(raw[loc["start"] : loc["end"]].decode(), quote)
            self.assertTrue(
                any(
                    fid == file["id"] and a <= loc["start"] < loc["end"] <= b
                    for fid, a, b in review["basis"]["files"]
                )
            )

    def test_format_new(self):
        with patch("myrmia.final_text.CURRENT", 5):
            self.check_verdict_study("format-new")

    def test_current_format_new(self):
        self.check_current("format-new")

    def test_current_repeat(self):
        self.check_current("result-repeat")

    def test_current_followup(self):
        self.check_current("result-followup")

    def test_current_new(self):
        self.check_current("result-new")

    def check_result_study(self, name):
        with patch("myrmia.final_text.CURRENT", 3):
            self.check_verdict_study(name)

    def check_current(self, name):
        # Keep planner service history separate from the historical replays.
        cases, worker, model = self.study(name)
        for case in cases:
            with self.subTest(case=case["id"], current=True):
                self.replay(
                    case,
                    None,
                    worker,
                    model,
                    neutral=name == "format-repeat" and case["id"] == 2,
                    excluded=name == "whole-new" and case["id"] == 2,
                )

    def check_previous(self, name):
        with patch("myrmia.final_text.CURRENT", 2):
            cases, worker, model = self.check_verdict_study(name)
        for case in cases:
            with self.subTest(case=case["id"], current=True):
                self.replay(
                    case,
                    None,
                    worker,
                    model,
                    disputed=name == "verdict-repeat" and case["id"] == 4,
                    table_only=name == "verdict-fresh" and case["id"] == 1,
                )

    def check_verdict_study(self, name):
        # Reproduce what the caller got, including unsupported approvals.
        cases, worker, model = self.study(name)
        for case in cases:
            with self.subTest(case=case["id"]):
                turns = self.replay(case, None, worker, model, frozen=True)
                self.assertEqual(
                    [t.get("basis_sources") for t in turns],
                    [c["basis"] for c in case["run"]["calls"]],
                )
                if case["run"]["setup"]["run"] is None:
                    self.assertIsNone(self.client.submissions()[0]["run_id"])
                    continue
                run = self.client.run(self.client.submissions()[0]["run_id"])
                self.assertEqual(
                    [
                        e["detail"].get("approval_format")
                        for e in run.events()
                        if e["type"] == "review_contract"
                    ],
                    [
                        e["data"].get("approval_format")
                        for e in case["run"]["events"]
                        if e["kind"] == "run / review_contract"
                    ],
                )
                self.assertEqual(
                    [
                        e["detail"].get("resolution")
                        for e in run.events()
                        if e["type"] == "review_contract"
                    ],
                    [
                        e["data"].get("resolution")
                        for e in case["run"]["events"]
                        if e["kind"] == "run / review_contract"
                    ],
                )

        return cases, worker, model

    def check_study(self, name):
        cases, worker, model = self.study(name)
        for case in cases:
            with self.subTest(case=case["id"]):
                with (
                    patch("myrmia.final_text.CURRENT", 2),
                    patch("myrmia.final_text.instruction", linked_instruction),
                    patch("myrmia.answer_checks._approval_format", linked_approval),
                    patch("myrmia.review_history.bind", linked_advisory),
                ):
                    self.replay(case, None, worker, model, frozen=True)
                self.replay(
                    case, None, worker, model, disputed=name == "linked-repeat" and case["id"] == 4
                )

    # Exact historical worker payloads predate typed decision prompts.
    @patch("myrmia.decisions.VERSION", 0)
    def replay(
        self,
        case,
        arm,
        worker,
        model,
        *,
        frozen=False,
        disputed=False,
        table_only=False,
        neutral=False,
        excluded=False,
        retry_timeout=False,
    ):
        row = case["run"] if arm is None else case["runs"][arm]
        calls = row["calls"]
        self.post.reset_mock()
        self.post.side_effect = [
            TimeoutError("Operation stopped before the protected remainder")
            if c["reply"] is None
            else dict(reply(c["reply"], finish=c["finish"]), model=model)
            for c in calls
        ]
        # First replay the exact recorded prefix with no budget for a new
        # verdict. Independently exercise the newly funded turn with an
        # explicit transport failure. Never invent an approval for it.
        stop_at_quote = arm is not None and "Review quoted text absent from the output" in row[
            "first"
        ].get("message", "")
        if retry_timeout:
            self.post.side_effect = [*self.post.side_effect, TimeoutError("No historical recheck")]
        limit = len(calls) if stop_at_quote and not retry_timeout else 16
        cap = case["id"] == 19
        try:
            result = self.client.ask(
                case["prompt"],
                files=case["files"] or None,
                worker=worker,
                sole_model=True,
                documents=DocumentOptions(context=32768),
                max_calls=3 if cap or table_only or neutral or excluded else limit,
            )
        except PromptError as exc:
            if row["grade"] == "Question":
                marker = "Decision required: "
                self.assertIn(marker, str(exc))
                self.assertEqual(
                    str(exc).split(marker)[-1], row["first"]["message"].split(marker)[-1]
                )
            result = None
        except ValueError as exc:
            self.assertEqual(row["first"]["type"], "ValueError")
            self.assertEqual(str(exc), row["first"]["message"])
            result = None
        sub = self.client.submissions()[0]
        run = self.client.run(sub["run_id"]) if sub["run_id"] else None
        events = self.client.trace(sub["id"])["events"]
        turns = [e["data"] for e in events if e["kind"] == "send"]
        if retry_timeout:
            self.assertIsNone(result)
            self.assertFalse(run.artifacts())
            self.assertEqual(turns[-1]["review_of"], turns[-2]["call"])
            self.assertEqual(turns[-1]["role"], turns[-2]["role"])
            self.assertEqual([t["role"]["kind"] for t in turns[:-1]], [c["role"] for c in calls])
            self.assertEqual(self.post.call_count, len(calls) + 1)
            self.assertEqual(
                [e["data"]["content"] for e in events if e["kind"] == "receive"],
                [c["reply"] for c in calls],
            )
            self.assertEqual(
                [e["data"]["error"] for e in events if e["kind"] == "transport_error"],
                ["TimeoutError"],
            )
            self.assertEqual(run.submission_trace()["balance"]["discrepancies"], [])
            return turns
        self.assertEqual([t["role"]["kind"] for t in turns], [c["role"] for c in calls])
        self.assertEqual(self.post.call_count, len(calls))
        self.assertEqual(
            [e["data"]["content"] for e in events if e["kind"] == "receive"],
            [c["reply"] for c in calls if c["reply"] is not None],
        )
        self.assertEqual(
            [
                e["data"]["call"]
                for e in events
                if e["kind"] == "transport_error" and e["data"].get("error") == "TimeoutError"
            ],
            [t["call"] for t, c in zip(turns, calls, strict=True) if c["reply"] is None],
        )
        if run is None:
            self.assertIsNone(row["setup"]["run"])
            self.assertIsNone(result)
            self.assertEqual([t["payload"] for t in turns], [c["payload"] for c in calls])
            self.assertEqual(self.client.trace(sub["id"])["status"], row["setup"]["status"])
            return turns
        checks = [e["detail"] for e in run.events() if e["type"] == "check"]
        if disputed:
            self.assertIn("Unresolved discrepancy", checks[-1]["evidence"])
            self.assertIsNone(checks[-1]["passed"])
            self.assertEqual(turns[-1]["arithmetic"], "included")
        elif excluded:
            self.assertIs(checks[-1]["passed"], False)
            self.assertIn("excluded", checks[-1]["evidence"])
        elif neutral:
            self.assertIn("choice open", checks[-1]["evidence"])
            self.assertIs(checks[-1]["passed"], False)
        elif table_only:
            self.assertIn("table only", checks[-1]["evidence"])
            self.assertIs(checks[-1]["passed"], False)
        elif cap:
            self.assertIn("75 whitespace", checks[-1]["evidence"])
            self.assertIs(checks[-1]["passed"], False)
        else:
            self.assertEqual(
                [c["verdict"] for c in checks],
                [e["data"]["verdict"] for e in row["events"] if e["kind"] == "run / check"],
            )
        self.assertEqual(
            result,
            None
            if cap or disputed or table_only or neutral or excluded
            else row["first"].get("text"),
        )
        if result is None:
            self.assertFalse(run.artifacts())
        else:
            self.assertEqual(run.artifacts()[0].read_text(), result)
        if frozen:
            self.assertEqual(
                [e["data"]["links"] for e in events if e["kind"] == "review_links"],
                [e["data"]["links"] for e in row["events"] if e["kind"] == "review_links"],
            )
            self.assertEqual([t["payload"] for t in turns], [c["payload"] for c in calls])
            self.assertEqual(
                [t.get("arithmetic") for t in turns], [c.get("arithmetic") for c in calls]
            )
        elif arm is not None and case["id"] in (3, 5, 18):
            self.assertEqual(turns[-1]["prior_drafts"][0]["status"], "included")
            self.assertIn("DISMISSED", calls[-1]["reply"])
        return turns
