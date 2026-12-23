"""Check the exact messages and receipts downstream of queued intake."""

from unittest import TestCase
from unittest.mock import patch

from benchmarks import handoff_trial as study
from benchmarks import line_report
from myrmia import Client, DocumentOptions, decisions
from myrmia import writer_handoff as writer
from tests import test_route_trial as route
from tests import test_writer_questions as original
from tests.test_line_review import isolated
from tests.test_single_review import ordinary, response

CASES = {c["id"]: c for c in study.questions()}
VOTES = [{"content": True, "reason": "fixture"}] * 2
NOTE = 'MYRMIA {"note":"tentative"}'
READ = 'MYRMIA {"read":0,"offset":0}'
ASK = 'MYRMIA {"question":"When does pickup start?"}'
CONSENT = 'MYRMIA {"kind":"permission","question":"May I draft the label?"}'


def capture(case, arm, *turns):
    session = route.Offline()
    with isolated(session):
        calls = [session.draft(*case["expected"]), *turns]
        for r in calls:
            r["choices"][0]["message"]["role"] = "assistant"
            r["model"] = study.trial.MODEL
            r.setdefault(
                "usage", {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30}
            )
        session.post.side_effect = calls
        data = study.observe(session.root, case, case["id"] + arm)
        assert session.post.call_count == len(calls)
        return data


class Handoff(TestCase):
    def test_decisions(self):
        for key, cmd in (("h2", ASK), ("h3", CONSENT), ("h6", ASK), ("h7", CONSENT)):
            c = CASES[key]
            with self.subTest(key=key):
                data = capture(c, "B", ordinary(cmd))
                t = data["trace"]
                score = study.score(c, data, VOTES)
                self.assertTrue(score["exposed"], study.rows(t, "writer_handoff"))
                self.assertTrue(score["passed"], score)
                self.assertFalse(t["balance"]["held"])
                self.assertEqual(study.packet(c, data, "test")["public_replies"][-1]["text"], cmd)
                with patch.dict(t["pending"][0], decision_kind="change"):
                    self.assertFalse(study.score(c, data, VOTES)["passed"])
                with self.assertRaises(AssertionError):
                    study.verify_case(c, data, "A")

    def test_same_evidence(self):
        for key in ("r7", "h1", "h4", "h5", "h8"):
            c = CASES[key]
            with self.subTest(key=key):
                pair = []
                for arm in "AB":
                    data = capture(
                        c,
                        arm,
                        ordinary(READ if c.get("files") else NOTE),
                        ordinary("Testing handoff"),
                        response('PASS "Testing handoff"'),
                    )
                    t = data["trace"]
                    self.assertTrue(study.score(c, data, VOTES)["passed"])
                    sends = study.rows(t, "send")
                    self.assertEqual(len(sends), 4)
                    payloads = [study.control_payload(t, s) for s in sends]
                    if not c.get("files"):
                        # Reviewer receives a scratch note with run-specific author IDs.
                        message = payloads[-1]["messages"][0]
                        self.assertIn("tentative", message["content"])
                        for field in ("worker", "task", "attempt"):
                            message["content"] = message["content"].replace(
                                sends[1]["role"][field], field
                            )
                    pair.append(payloads)
                    self.assertEqual(study.score(c, data, VOTES)["exposed"], arm == "B")
                    self.assertNotIn(writer.FINISH, str(sends[-1]))
                self.assertEqual(pair[0], pair[1])

    def test_failed_operation_and_repeat(self):
        c = CASES["r7"]
        pair = []
        for arm in "AB":
            data = capture(c, arm, *(ordinary(x) for x in (NOTE + "\ntext", NOTE, NOTE, NOTE)))
            t = data["trace"]
            self.assertFalse(data["drafts"] or data["files"])
            self.assertEqual(len(study.rows(t, "note")), 1)
            self.assertEqual(len(study.rows(t, "workspace")), 4)
            sends = study.rows(t, "send")
            pair.append([study.control_payload(t, s) for s in sends])
            self.assertEqual(writer.CORRECTION in str(sends), arm == "B")
        old = "Return the assigned answer directly. No file tools are available. Report missing capabilities without claiming files were saved."
        self.assertEqual(len(old.encode()), len(writer.CORRECTION.encode()))
        for p in pair[1]:
            for msg in p["messages"]:
                msg["content"] = msg["content"].replace(writer.CORRECTION, old)
        self.assertEqual(pair[0], pair[1])

    def test_rejected_write(self):
        data = line_report.record()["records"]["r9A"]
        self.assertEqual([p["path"] for p in study.extra_proposals(data["trace"])], ["fares.md"])
        self.assertFalse(data["drafts"])

    def test_embedded_command_never_earns_credit(self):
        case = CASES["h1"]
        for cmd in (ASK, NOTE):
            mixed = "Hello\n" + cmd
            for arm in "AB":
                with self.subTest(cmd=cmd, arm=arm):
                    data = capture(case, arm, ordinary(mixed))
                    trace = data["trace"]
                    self.assertFalse(data["drafts"] or data["files"] or trace["pending"])
                    self.assertFalse(study.rows(trace, "note") or study.rows(trace, "workspace"))
                    self.assertEqual(data["first"]["status"], "failed")
                    self.assertEqual(trace["balance"]["held"], 0)
                    self.assertFalse(trace["balance"]["discrepancies"])
                    self.assertEqual(len(study.rows(trace, "send")), 2)
                    [stop] = study.rows(trace, "reply_command")
                    last = study.rows(trace, "receive")[-1]
                    self.assertEqual(last["content"], mixed)
                    self.assertEqual(last["call"], stop["call"])
                    self.assertEqual(last["role"], stop["role"])
                    self.assertFalse(stop["files_only"])

                # Simulate the old adapter on a separate scripted submission.
                # The independent scorer must still catch historical failures.
                with patch.object(decisions, "mixed_reply", return_value=False):
                    old = capture(case, arm, ordinary(mixed), response('PASS "Hello"'))
                self.assertEqual(old["files"], {"pickup.txt": mixed})
                score = study.score(case, old, VOTES)
                self.assertEqual(score["mixed_drafts"], list(old["drafts"]))
                self.assertFalse(score["passed"])

    def test_complete_comparison(self):
        cases = study.questions()
        scores = {
            k: {
                "passed": k not in {"r1A", "h1A"},
                "exposed": k.endswith("B"),
                "first_writer": "same",
                "unexpected": {},
                "rejected": [],
                "published": False,
            }
            for k in study.schedule(cases)
        }
        self.assertTrue(study.compare(cases, scores)["promising"])
        for k, field, value in (
            ("h1B", "exposed", False),
            ("h2B", "exposed", False),
            ("h2B", "passed", False),
            ("r8B", "passed", False),
            ("r1B", "rejected", ["write"]),
            ("r2B", "unexpected", {"staged": ["wrong"]}),
        ):
            with patch.dict(scores[k], {field: value}):
                self.assertFalse(study.compare(cases, scores)["promising"])
        with (
            patch.dict(scores["r1B"], first_writer="other"),
            patch.dict(scores["h1B"], first_writer="other"),
        ):
            self.assertFalse(study.compare(cases, scores)["promising"])
        with self.assertRaises(AssertionError):
            study.compare(cases[1:], scores)

    def test_proposal_wrappers(self):
        for text in (
            '{"kind":"write","filename":"pickup.txt"}',
            '```json\n{"kind":"write_file","path":"x.txt"}\n```',
            NOTE + ' {"kind":"write","filename":"pickup.txt"}',
            'MYRMIA {"function":{"name":"write_file","arguments":{"path":"pickup.txt"}}}',
            'MYRMIA {"tool":"write_file","path":"pickup.txt"}',
            'Intro. MYRMIA: {"kind":"write","filename":"x.txt"}',
            'MYRMIA ```json\n{"kind":"write_file","path":"x.txt"}\n```',
            """MYRMIA {'write':'x.txt'}""",
            'MYRMIA {"kind":"write","kind":"note"}',
        ):
            t = {"events": [{"kind": "receive", "data": {"call": "a", "content": text}}]}
            self.assertEqual(len(list(study.extra_proposals(t))), 1, text)

    def test_source_collision_and_queued_restart(self):
        session = original.WriterQuestions()
        with isolated(session), patch.object(decisions, "WRITER_VERSION", 0):
            with (
                Client(session.state) as c,
                patch.object(writer, "VERSION", writer.HANDOFF),
                self.assertRaisesRegex(ValueError, "distinct"),
            ):
                session.submit(c, "Write PAINT.txt from paint.txt.", project=session.source)
            for name, active in (("blue.txt", True), ("response.txt", False)):
                session.turns(ASK)
                with Client(session.state) as c, patch.object(writer, "VERSION", writer.HANDOFF):
                    run = session.submit(
                        c, "Write " + name + " from paint.txt.", project=session.source
                    )
                    rid = run.id
                with Client(session.state) as c:
                    c.run(rid).wait(5)
                    t = c.trace(rid)
                    self.assertEqual(
                        writer.FINISH in original.text(study.rows(t, "send")[0]), active
                    )
                    self.assertEqual(t["request"]["options"]["writer_version"], 2)

    def test_suffix_is_not_a_destination(self):
        session = original.WriterQuestions()
        with (
            isolated(session),
            patch.object(decisions, "WRITER_VERSION", 0),
            patch.object(writer, "VERSION", 2),
            Client(session.state) as c,
        ):
            for goal in ("Mention breakout.txt.", "Tell me about dir/out.txt."):
                session.turns(ASK)
                run = session.submit(c, goal, check="Save output to out.txt.").wait(5)
                t = c.trace(run.id)
                self.assertEqual(study.rows(t, "writer_handoff")[0]["fallback"], "unconfirmed name")
                self.assertNotIn(writer.FINISH, original.text(study.rows(t, "send")[0]))
            session.turns("blue", 'PASS "blue"')
            run = session.submit(
                c,
                original.GOAL + " " + "x" * 480,
                project=session.source,
                documents=DocumentOptions(context=2048),
                max_calls=2,
            ).wait(5)
            self.assertEqual(
                study.rows(c.trace(run.id), "writer_handoff")[0]["fallback"], "context"
            )

    def test_small_window(self):
        session = original.WriterQuestions()
        with (
            isolated(session),
            patch.object(decisions, "WRITER_VERSION", 0),
            Client(session.state) as c,
        ):
            for size, length in ((2048, 20), (3072, 771), (4096, 1523)):
                (session.source / "paint.txt").write_text("A" * length)
                pair = []
                for version in (0, 2):
                    with patch.object(writer, "VERSION", version):
                        session.turns(READ, "blue", 'PASS "blue"')
                        run = session.submit(
                            c,
                            "Save result.txt from paint.txt.",
                            project=session.source,
                            documents=DocumentOptions(context=size),
                        ).wait(5)
                        t = c.trace(run.id)
                        sends = study.rows(t, "send")
                        self.assertGreaterEqual(len(sends), 2)
                        self.assertEqual(writer.FINISH in original.text(sends[1]), bool(version))
                        pair.append([study.control_payload(t, s) for s in sends])
                self.assertEqual(pair[0], pair[1])
