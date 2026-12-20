"""Hold model replies fixed across the matched study and pilot. No live model."""

import json
from pathlib import Path
from unittest.mock import patch

from myrmia import DocumentOptions, PromptError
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

    def test_frozen_pilot_payloads(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "plans/allocation/verification-pilot/observations.json"
        )
        cases = json.loads(path.read_bytes())["cases"]
        model = cases[0]["run"]["setup"]["model"]
        worker = self.client.add_worker(model, endpoint="http://127.0.0.1:18623/v1")
        for case in cases:
            with self.subTest(case=case["id"]):
                with (
                    patch("myrmia.final_text.instruction", pilot_instruction),
                    patch("myrmia.final_text.sections", pilot_sections),
                ):
                    self.replay(case, None, worker, model, frozen=True)
                self.replay(case, None, worker, model)

    def test_support_payloads_and_decisions(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "plans/allocation/support-results/observations.json"
        )
        cases = json.loads(path.read_bytes())["cases"]
        model = cases[0]["run"]["setup"]["model"]
        worker = self.client.add_worker(model, endpoint="http://127.0.0.1:18623/v1")
        for case in cases:
            with self.subTest(case=case["id"]):
                self.replay(case, None, worker, model, frozen=True)

    def replay(self, case, arm, worker, model, *, frozen=False):
        row = case["run"] if arm is None else case["runs"][arm]
        calls = row["calls"]
        self.post.reset_mock()
        self.post.side_effect = [
            dict(reply(c["reply"], finish=c["finish"]), model=model) for c in calls
        ]
        # End at the recorded approval. No model response exists for a new repair.
        cap = case["id"] == 19
        try:
            result = self.client.ask(
                case["prompt"],
                files=case["files"] or None,
                worker=worker,
                sole_model=True,
                documents=DocumentOptions(context=32768),
                max_calls=3 if cap else 16,
            )
        except PromptError as exc:
            if row["grade"] == "Question":
                marker = "Decision required: "
                self.assertIn(marker, str(exc))
                self.assertEqual(
                    str(exc).split(marker)[-1], row["first"]["message"].split(marker)[-1]
                )
            result = None
        run = self.client.run(self.client.submissions()[0]["run_id"])
        events = run.submission_trace()["events"]
        turns = [e["data"] for e in events if e["kind"] == "send"]
        self.assertEqual([t["role"]["kind"] for t in turns], [c["role"] for c in calls])
        self.assertEqual(self.post.call_count, len(calls))
        self.assertEqual(
            [e["data"]["content"] for e in events if e["kind"] == "receive"],
            [c["reply"] for c in calls],
        )
        checks = [e["detail"] for e in run.events() if e["type"] == "check"]
        if cap:
            self.assertIn("75 whitespace", checks[-1]["evidence"])
            self.assertIs(checks[-1]["passed"], False)
        else:
            self.assertEqual(
                [c["verdict"] for c in checks],
                [e["data"]["verdict"] for e in row["events"] if e["kind"] == "run / check"],
            )
        self.assertEqual(result, None if cap else row["first"].get("text"))
        if result is None:
            self.assertFalse(run.artifacts())
        else:
            self.assertEqual(run.artifacts()[0].read_text(), result)
        if frozen:
            self.assertEqual([t["payload"] for t in turns], [c["payload"] for c in calls])
        elif arm is not None and case["id"] in (3, 5, 18):
            self.assertEqual(turns[-1]["prior_drafts"][0]["status"], "included")
            self.assertIn("DISMISSED", calls[-1]["reply"])
