"""Scoped verdict compatibility and unchanged public-reply replays."""

import json
from pathlib import Path
from unittest.mock import patch

from myrmia import DocumentOptions, PromptError, answer_checks, review_history
from tests.test_answer_checks import BASIS, CLEAR, NUMBER, QUESTION, LinkedChat, v3_contract
from tests.test_models import reply


def spacing(run):
    return [e["data"] for e in run.submission_trace()["events"] if e["kind"] == "review_spacing"]


class Verdicts(LinkedChat):
    def test_public_replay(self):
        """Run the same eight reply sequences through the strict and new readers."""
        path = (
            Path(__file__).resolve().parents[1]
            / "plans/allocation/recheck-results/observations.json"
        )
        records = json.loads(path.read_text(encoding="utf-8"))["records"]
        self.assertEqual(len(records), 8)
        model = records[0]["calls"][0]["model"]
        self.worker = self.client.add_worker(model, endpoint="http://127.0.0.1:18623/v1")
        controls = {}
        for version in (3, 4):
            delivered = calls = questions = 0
            for row in records:
                case = row["id"][:2]
                with self.subTest(version=version, arm=row["arm"], case=case):
                    self.post.reset_mock()
                    seq = [c["public_reply"] for c in row["calls"]]
                    self.post.side_effect = [dict(reply(t), model=model) for t in seq]
                    args = dict(
                        row["arguments"],
                        worker=self.worker,
                        documents=DocumentOptions(context=32768),
                    )
                    contract = answer_checks.contract
                    if version == 3:
                        contract = v3_contract(contract)
                    expected = row.get("returned")
                    lost = "Missing approval verdict" in row["message"]
                    if lost and version == 4:
                        expected = seq[-2]
                    with patch.object(answer_checks, "contract", contract):
                        if expected is None:
                            with self.assertRaises(PromptError) as exc:
                                self.client.ask(**args)
                            run = self.client.run(exc.exception.run_id)
                            self.assertFalse(run.artifacts())
                            if case == "03":
                                questions += 1
                                self.assertIn(
                                    row["message"].partition(" — ")[2], str(exc.exception)
                                )
                            else:
                                self.assertIn("blank", str(exc.exception))
                        else:
                            result = self.client.ask(**args)
                            delivered += 1
                            self.assertEqual(result, expected)
                            self.assertEqual(result, seq[-2])
                            if case == "04":
                                self.assertEqual(result, "332")
                            else:
                                self.assertIn(
                                    "9 more crates" if case == "01" else "$104",
                                    result.splitlines()[0],
                                )
                            run = self.client.run(self.client.submissions()[0]["run_id"])
                            (artifact,) = run.artifacts()
                            self.assertEqual(artifact.read_bytes(), result.encode())
                    self.assertEqual(self.post.call_count, len(seq))
                    calls += self.post.call_count
                    submission = run.submission_trace()
                    trace = submission["events"]
                    key = (row["arm"], row["id"])
                    sends = [e["data"]["payload"] for e in trace if e["kind"] == "send"]
                    requests = [(c["messages"], c["model"], c["max_tokens"]) for c in sends]
                    if version == 3:
                        controls[key] = requests
                    else:
                        self.assertEqual(requests, controls[key])
                    self.assertEqual(len(self.client.usage(submission["id"])["calls"]), len(seq))
                    self.assertEqual(sum(e["kind"] == "planning_call" for e in trace), 1)
                    charges = [
                        e["detail"]["attempt"] for e in run.events() if e["type"] == "charge"
                    ]
                    self.assertEqual(len(charges), len(seq) - 1)
                    self.assertEqual(len(set(charges)), len(charges))
                    self.assertEqual(run.snapshot()["run"]["calls_made"], len(charges))
                    for event in run.events():
                        if event["type"] == "review_contract":
                            self.assertEqual(event["detail"]["answer_checks"]["version"], version)
                    self.assertEqual(
                        [e["data"]["content"] for e in trace if e["kind"] == "receive"], seq
                    )
                    self.assertEqual(
                        [e["data"]["role"]["kind"] for e in trace if e["kind"] == "send"],
                        [c["role"] for c in row["calls"]],
                    )
                    self.assertEqual(len(spacing(run)), int(lost and version == 4))
                    checks = [e["detail"] for e in run.events() if e["type"] == "check"]
                    for call, check in zip(
                        (c for c in row["calls"] if c["role"] == "verify"), checks, strict=True
                    ):
                        self.assertEqual(
                            self.client._store.get_receipt(check["attempt"] + "-review"),
                            call["public_reply"],
                        )
                    if expected is not None:
                        self.assertTrue(checks[-1]["passed"])
                        self.assertEqual(checks[-1]["evidence"], seq[-1])
                    if lost and version == 4:
                        self.assertEqual(
                            spacing(run),
                            [
                                dict(
                                    version=4,
                                    review=checks[-1]["attempt"] + "-review",
                                    blank_lines=seq[-1].count("\n\n"),
                                    passed=True,
                                )
                            ],
                        )
            self.assertEqual((delivered, questions, calls), (3 if version == 3 else 6, 2, 30))

    def test_separators(self):
        for prefix, goal, body, excerpt in [
            (BASIS.rstrip(), CLEAR, "32", "32"),
            (
                'CASES "32 if shared" "36 if separate"',
                QUESTION,
                "32 if shared or 36 if separate",
                "36 if separate",
            ),
        ]:
            for history, records in [
                ([], [prefix, f'PASS "{excerpt}"']),
                (
                    ["34", "FAIL wrong", "35", "FAIL recalculate"],
                    [prefix, "PASS", f'1 FIXED "{excerpt}"', f'2 FIXED "{excerpt}"'],
                ),
            ]:
                for sep in ("\n", "\n \t\n\n", "\r\n\t\r\n"):
                    raw = sep.join(records)
                    run = self.job(goal, *history, body, raw)
                    self.assertEqual(run.status, "completed", run.snapshot()["run"])
                    self.assertEqual(self.post.call_count, len(history) + 2)
                    self.assertEqual(bool(spacing(run)), sep != "\n")
                    check = [e["detail"] for e in run.events() if e["type"] == "check"][-1]
                    self.assertEqual(check["evidence"], raw)
                    self.assertEqual(
                        self.client._store.get_receipt(check["attempt"] + "-review"), raw
                    )

    def test_invalid_records_do_not_gain_authority(self):
        for prefix, suffix in [
            (BASIS, 'PASS "3"'),
            (BASIS, 'PASS "**"'),
            (BASIS, 'PASS\n"32"'),
            (BASIS, 'PASS "32"\nFAIL conflict'),
            (BASIS, 'PASS "32"\nPASS "32"'),
            (BASIS, 'PASS "32"\nextra'),
            ('BASIS "invented rule" "This applies to everyone"\n', 'PASS "32"'),
            ('CASES "32 shared" "32 separate"\n', 'PASS "32"'),
            (BASIS, 'PASS "3\n2"'),
            (BASIS, 'PASS "32"\n1 FIXED "32"'),
        ]:
            for gap in ("", "\n\t\n"):
                text = prefix + gap + suffix.replace("\n", "\n" + gap)
                run = self.job(CLEAR, "32", text, calls=5)
                self.assertFalse(run.artifacts(), text)
                self.assertEqual(self.post.call_count, 2)
        for bad in ("\v", "\r ", "\u2028", "\u00a0", "\x1c"):
            run = self.job(CLEAR, "32", BASIS + bad + '\nPASS "32"')
            self.assertFalse(run.artifacts(), repr(bad))
        raw = BASIS + '\nPASS "**32**"'
        run = self.job(CLEAR + " " + NUMBER, "**32**", raw)
        self.assertFalse(run.artifacts())
        self.assertIs(spacing(run)[0]["passed"], False)

    def test_dispositions_and_escaped_strings(self):
        for disposition, ok in [
            ('1 FIXED "32"', True),
            ('1 DISMISSED "32"', True),
            ('1 FIXED "36"', False),
            ('1 FIXED "3"', False),
            ('1 FIXED "32" extra', False),
            ('1 FIXED "32"\n\n2 FIXED "32"', False),
            ('2 FIXED "32"', False),
            ("", False),
        ]:
            run = self.job(
                CLEAR, "36", "FAIL wrong", "32", BASIS + "\nPASS\n\n" + disposition, calls=6
            )
            self.assertEqual(bool(run.artifacts()), ok)
            self.assertEqual(self.post.call_count, 4)
        body = 'Total "32"\n\nconfirmed'
        run = self.job(CLEAR, body, BASIS + "\nPASS " + json.dumps(body))
        self.assertEqual(run.status, "completed")

    def test_conflicts_are_not_repairs(self):
        for other in ("FAIL right", "fail: change", "PASS", '1 FIXED "32"', '2 dismissed "32"'):
            run = self.job(
                CLEAR, "36", "FAIL wrong\n\n" + other, "32", BASIS + 'PASS\n1 FIXED "32"'
            )
            self.assertFalse(run.artifacts(), other)
            self.assertEqual(self.post.call_count, 2)
        feedback = (
            "FAIL ASSUMPTION clarify units\n\n1 fixed charge is missing. Show both cases if needed."
        )
        run = self.job(CLEAR, "36", feedback, "32", BASIS + '\nPASS\n1 FIXED "32"')
        self.assertTrue(run.artifacts())
        self.assertIn(feedback, self.post.call_args.args[1]["messages"][0]["content"])

    def test_binding_and_unknown_version(self):
        scope = dict(selection=0)
        for version in (4, 5):
            contract = dict(
                inputs=scope,
                failures=[],
                answer_checks=dict(scope=True, shape=None, version=version),
                answer_sha256=review_history.fingerprint("32 before"),
            )
            with patch.object(review_history, "history", return_value=(scope, {}, {"r": contract})):
                passed, why = review_history.settle(
                    None, {}, "r", "32 changed", BASIS + '\nPASS "32"', lambda _: (True, "pass")
                )
                self.assertIsNone(passed)
                self.assertIn("changed" if version == 4 else "Unknown", why)
