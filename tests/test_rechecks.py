"""Exercise the real linked review path with recorded public messages."""

import json
from unittest.mock import patch

from myrmia import DocumentOptions, review_history
from tests.test_answer_checks import BASIS, CLEAR, QUESTION, LinkedChat


def sends(run):
    return [e["data"] for e in run.submission_trace()["events"] if e["kind"] == "send"]


class Rechecks(LinkedChat):
    def test_pairing(self):
        for draft, label in (("36", "FIXED"), ("32", "DISMISSED")):
            run = self.job(
                CLEAR, draft, "FAIL: total should be 32", "32", BASIS + f'PASS\n1 {label} "32"'
            )
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            first, verify, repair, recheck = sends(run)
            self.assertTrue(all("prior_drafts" not in e for e in (first, verify, repair)))
            self.assertEqual(
                recheck["prior_drafts"],
                [dict(number=1, attempt=first["role"]["attempt"], status="included")],
            )
            content = recheck["payload"]["messages"][0]["content"]
            self.assertIn(json.dumps({"review": 1, "draft": draft}), content)
            self.assertIn("FAIL: total should be 32", content)

    def test_multiple_reviews(self):
        run = self.job(
            CLEAR,
            "first\r\n36",
            "FAIL total",
            "second 34",
            "FAIL recalculate",
            "32",
            BASIS + 'PASS\n1 FIXED "32"\n2 FIXED "32"',
        )
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        turns = sends(run)
        info = turns[-1]["prior_drafts"]
        self.assertEqual(
            [d["attempt"] for d in info], [turns[0]["role"]["attempt"], turns[2]["role"]["attempt"]]
        )
        for n, d in enumerate(["first\n36", "second 34"], 1):
            self.assertIn(
                json.dumps({"review": n, "draft": d}),
                turns[-1]["payload"]["messages"][0]["content"],
            )

    def test_prior_text_never_supplies_authority_or_current_proof(self):
        for goal, quote in ((QUESTION, "32"), (CLEAR, "36")):
            run = self.job(
                goal,
                "36 once for the entire order",
                "FAIL redo",
                "32",
                BASIS + f'PASS\n1 FIXED "{quote}"',
            )
            self.assertEqual(sends(run)[-1]["prior_drafts"][0]["status"], "included")
            self.assertFalse(run.artifacts())

    def test_approval_excerpts(self):
        for text, quote, ok in (
            ("**32**", "**", False),
            ("173", "7", False),
            ("32.4", "32", False),
            ("32", "32", True),
            ("1e3", "1", False),
            ("3.2e1", "3.2e1", True),
            ("32 then 132", "32", True),
        ):
            for repair in (False, True):
                verdict = BASIS + ("PASS\n1 FIXED " if repair else "PASS ") + json.dumps(quote)
                earlier = ("36", "FAIL total") if repair else ()
                run = self.job(CLEAR, *earlier, text, verdict)
                self.assertEqual(bool(run.artifacts()), ok, (text, quote, repair))
        for left, right, ok in [("3.2e1", "3.6e1", False), ("shared 3.2e1", "each 3.6e1", True)]:
            run = self.job(
                QUESTION, left + ", " + right, f'CASES "{left}" "{right}"\nPASS "{left}"'
            )
            self.assertEqual(bool(run.artifacts()), ok)

    def test_recovered_binding(self):
        scope = dict(selection=1)
        contract = dict(
            inputs=scope, failures=[], answer_checks=dict(scope=True, shape=None, version=3)
        )
        for digest in (None, review_history.fingerprint("32 before")):
            contract["answer_sha256"] = digest
            with patch.object(review_history, "history", return_value=(scope, {}, {"r": contract})):
                result = review_history.settle(
                    None, {}, "r", "32 changed", BASIS + 'PASS "32"', lambda _: (True, "pass")
                )
                self.assertIsNone(result[0])
                self.assertIn("changed", result[1])

    def test_page_has_priority_over_old_draft(self):
        import tempfile
        from pathlib import Path

        self.worker = self.client.add_worker(
            "/local/library/Qwen4-35B-A3B-Q4_K_M.gguf", endpoint="http://127.0.0.1:18623/v1"
        )
        old = "36" + "X" * 680
        with tempfile.TemporaryDirectory() as d:
            Path(d, "note.txt").write_text("Header. " * 2000 + "End of note.")
            run = self.job(
                CLEAR,
                'MYRMIA {"read":0,"offset":5000}',
                old,
                "FAIL total",
                "32",
                'MYRMIA {"read":0,"offset":15000}',
                BASIS + 'PASS\n1 FIXED "32"',
                project=d,
                documents=DocumentOptions(context=9600),
                calls=8,
            )
            self.assertEqual(run.status, "completed", run.snapshot()["run"])
            before, after = sends(run)[-2:]
            for event, state in [(before, "included"), (after, "no_room")]:
                self.assertEqual(event["prior_drafts"][0]["status"], state)
                self.assertEqual(event["generation"]["combined_limit"], 2056)
                messages = str(event["payload"]["messages"])
                self.assertIn("FAIL total", messages)
                self.assertEqual(old in messages, state == "included")
            self.assertIn("End of note.", str(after["payload"]["messages"]))
            self.assertEqual(run.snapshot()["run"]["calls_made"], 6)

    def test_unverified_receipts(self):
        from unittest.mock import Mock

        session = Mock()
        session.store.get_receipt.side_effect = [None, "unrelated"]
        contracts = {
            "a-review": {},
            "b-review": {"answer_sha256": "x"},
            "c-review": {"answer_sha256": review_history.fingerprint("other")},
        }
        entries = list(review_history._earlier(session, ["a", "b", "c"], contracts))
        self.assertEqual([e["status"] for e in entries], ["unbound", "unavailable", "mismatch"])
        self.assertNotIn("unrelated", str(entries))

    def test_v2_receipt_still_uses_historical_rules(self):
        from myrmia import answer_checks
        from unittest.mock import Mock

        s = Mock(request={"goal": CLEAR})
        s.current_source_events.return_value = []
        rules = dict(scope=True, shape=None, version=2)
        with patch.object(answer_checks, "sources", return_value=[("goal", CLEAR)]):
            passed, _ = answer_checks.judge(
                rules,
                s,
                {},
                "slot",
                "173",
                BASIS + 'PASS "7"',
                lambda _: (True, "ok"),
                repair=False,
            )
            self.assertTrue(passed)

    def test_revised_inputs_leave_old_draft_out(self):
        from tests.test_models import reply

        run = self.job(CLEAR, "OLD 36", "FAIL wrong total")
        self.post.side_effect = [reply("32"), reply(BASIS + 'PASS "32"')]
        run.resume("Recalculate with the same quantities.", max_calls=2).wait(6)
        self.assertEqual(run.status, "completed", run.snapshot()["run"])
        last = sends(run)[-1]
        self.assertNotIn("prior_drafts", last)
        self.assertNotIn("OLD 36", str(last["payload"]))

    def test_numeric_json_boundaries(self):
        goal = "At 100 units per pallet, calculate the totals for 1 and 2 pallets respectively. Return only a JSON array."
        support = 'BASIS "100 units per pallet" "Each pallet holds one hundred units"\n'
        for body, quote, ok in [
            ("[100,200]", "200", True),
            ('[{"items":[100,200]}]', "200", True),
            ('["100,200"]', "200", False),
            ("[100,200]", "20", False),
        ]:
            for repair in [False, True]:
                history = ("[100,201]", "FAIL total") if repair else ()
                verdict = support + ("PASS\n1 FIXED " if repair else "PASS ") + json.dumps(quote)
                run = self.job(goal, *history, body, verdict)
                self.assertEqual(bool(run.artifacts()), ok, (body, quote, repair))

    def test_spacing_diagnostic(self):
        from myrmia.answer_checks import _verdict_problem

        rules = dict(version=3)
        for evidence in (BASIS.rstrip(), 'CASES "east 32" "west 64"'):
            for approval in ('PASS "32"', 'PASS\n1 FIXED "32"\n2 DISMISSED "32"'):
                lines = [evidence, *approval.splitlines()]
                for gap in range(1, len(lines)):
                    text = "\n".join(lines[:gap] + [" \t"] + lines[gap:])
                    self.assertIn("blank", _verdict_problem(text, rules, CLEAR))
                self.assertIsNone(_verdict_problem("\n" + "\n".join(lines) + "\n  ", rules, CLEAR))
        self.assertIsNone(_verdict_problem("FAIL check units\n\nthen add", rules, CLEAR))
        self.assertIn(
            "Missing approval verdict",
            _verdict_problem(BASIS + '\nPASS "32"', dict(version=2), CLEAR),
        )

    def test_recorded_recheck_spacing(self):
        """Offline controls change only blank lines in the last public reply."""
        from pathlib import Path

        from myrmia import answer_checks
        from tests.test_models import reply
        from tests.test_answer_checks import v3_contract

        old = patch.object(answer_checks, "contract", v3_contract(answer_checks.contract))
        old.start()
        self.addCleanup(old.stop)
        path = (
            Path(__file__).resolve().parents[1]
            / "plans/allocation/recheck-results/observations.json"
        )
        records = json.loads(path.read_text(encoding="utf-8"))["records"]
        cases = [r for r in records if "Missing approval verdict" in r["message"]]
        self.assertEqual(len(cases), 3)
        for case in cases:
            original = [c["public_reply"] for c in case["calls"]]
            control = original[:-1] + [original[-1].replace("\n\n", "\n")]
            for replies, passed in ((original, False), (control, True)):
                with self.subTest(arm=case["arm"], case=case["id"], control=passed):
                    self.post.reset_mock()
                    self.post.side_effect = [reply(t) for t in replies]
                    run = self.client.submit_prompt(
                        case["prompt"], worker=self.worker, documents=DocumentOptions(context=32768)
                    ).wait(6)
                    self.assertEqual(
                        run.status, "completed" if passed else "failed", run.snapshot()["run"]
                    )
                    self.assertEqual(bool(run.artifacts()), passed)
                    self.assertEqual(self.post.call_count, len(replies))
                    if not passed:
                        self.assertIn("blank", run.snapshot()["run"]["error"])
                    checks = [e for e in sends(run) if e["role"]["kind"] == "verify"]
                    self.assertEqual(len(checks), 2)
                    for e in checks:
                        self.assertIn("no blank lines", str(e["payload"]["messages"]))
