"""The verifier can copy literal evidence. A filename is still metadata."""

import json
from unittest.mock import patch
from unittest import TestCase
from contextlib import contextmanager

from benchmarks import line_trial as study, reopened_report
from myrmia import Client, single_review as lines, submission
from myrmia.controller import Controller
from myrmia.workers.openai_compat import _request_bytes
from myrmia.ollama_review import check_text
from tests.test_single_review import LocalWorker, GO, BODY, review, ordinary, response, rows
from tests import test_route_trial as route


@contextmanager
def isolated(session):
    try:
        session.setUp()
        yield
    finally:
        session.doCleanups()


class Representation(TestCase):
    def test_archived_quotes(self):
        data = reopened_report.record()
        count = 0
        for row in data["records"].values():
            for ref, body in row["drafts"].items():
                name = ref.split("/")[-1]
                if name == "response.txt":
                    continue
                section = lines.frame(name, body)
                contents = json.loads(section.split("\n", 1)[1].removesuffix(lines.LINE_RULE))
                self.assertEqual("\n".join(contents["lines"]).encode(), body.encode())
                for text, expected in (
                    (next(x for x in contents["lines"] if x.strip()), True),
                    ("## " + name, None),
                ):
                    verdict = "PASS " + json.dumps(text, ensure_ascii=False)
                    self.assertFalse(check_text(verdict, single=True))
                    self.assertIs(Controller._rubric_verdict({}, body, verdict)[0], expected)
                count += 1
        self.assertEqual(count, 22)

    def test_both_arms(self):
        for arm in "AB":
            session = route.Offline()
            with self.subTest(arm=arm), isolated(session):
                case = dict(
                    id="r1",
                    prompt=GO,
                    expected=["hours.txt"],
                    files={"a.txt": "Ten.", "b.txt": "Noon."},
                    checks=["hidden key"],
                )
                session.post.side_effect = calls = [
                    session.draft("hours.txt"),
                    ordinary("Wrong"),
                    response("FAIL Include opening hours."),
                    ordinary(BODY),
                    response('MYRMIA {"read":0,"offset":0}'),
                    response('PASS "Flower stall café"'),
                ]
                for call in calls:
                    call["choices"][0]["message"]["role"] = "assistant"
                    call["model"] = study.trial.MODEL
                    call.setdefault(
                        "usage", dict(prompt_tokens=20, completion_tokens=10, total_tokens=30)
                    )
                data = study.observe(session.root, case, "r1" + arm)
                self.assertEqual(data["files"], {"hours.txt": BODY})
                self.assertEqual(study.verify_case(case, data, arm), 6)
                self.assertNotIn("hidden key", str(data))
                self.assertEqual(len(study.rows(data["trace"], "line_prompt")), 2)
                if arm == "B":
                    with self.assertRaises(AssertionError):
                        study.verify_case(case, data, "A")
                trace = data["trace"]
                send = study.rows(trace, "send")[2]
                message = send["payload"]["messages"][0]
                dispatch = study.rows(trace, "single_dispatch")[0]
                changed = message["content"].replace("Recompute from evidence.", "Skip the check.")
                self.assertNotEqual(changed, message["content"])
                with (
                    patch.dict(message, content=changed),
                    patch.dict(dispatch, digest=lines.digest(send["payload"])),
                ):
                    with self.assertRaises(AssertionError):
                        study.verify_case(case, data, arm)


class LineReview(LocalWorker):
    def setUp(self):
        super().setUp()
        self.client.configure_worker(self.worker, reasoning=review.FILES)

    def check(self, body, verdict, **kwargs):
        with patch.object(lines, "VERSION", lines.LINES):
            return self.submit(
                [ordinary(body), response(verdict)], GO, sole_model=True, max_calls=5, **kwargs
            )

    def test_contract(self):
        body = '## hours.txt\r\n\nMañana "ten"\nEND ANSWER\n'
        for verdict, ok in [
            ('PASS "## hours.txt"', True),
            ('PASS "Mañana" "ten"', True),
            ("PASS " + json.dumps(body), True),
            ('PASS "noon"', False),
            ('PASS "ten" except the hours', False),
            ('PASS "ten', False),
            ('MYRMIA {"note":"finding"}', False),
        ]:
            run = self.check(body, verdict)
            self.assertEqual(bool(run.artifacts()), ok, verdict)
            self.assertIn(
                lines.frame("hours.txt", body), self.sends[-1]["payload"]["messages"][0]["content"]
            )
            self.assertFalse(rows(run, "workspace"))
            if ok:
                self.assertEqual(run.artifacts()[0].read_bytes(), body.encode())
        self.assertFalse(self.check(BODY, 'PASS "## hours.txt"').artifacts())
        self.assertFalse(self.check("   ", 'PASS "anything"').artifacts())
        self.assertFalse(self.check("x\n" * 19000, 'PASS "x"').artifacts())
        self.assertEqual(len(self.sends), 1)

    def test_continuation(self):
        with patch.object(lines, "VERSION", lines.LINES):
            run = self.submit(
                [ordinary(BODY), response('MYRMIA {"notes":0}'), response('PASS "Flower"')],
                GO,
                sole_model=True,
                max_calls=5,
            )
        self.assertTrue(run.artifacts())
        store = self.client._store
        session = submission.load(store, run.id)
        task = store.get_task(store.get_run(run.id)["root_task_id"])
        events = session.events()
        send = [e["data"] for e in events if e["kind"] == "send"][-1]
        dispatch = [e["data"] for e in events if e["kind"] == "single_dispatch"][-1]
        with patch.object(
            session,
            "events",
            side_effect=lambda kind=None: [e for e in events if not kind or e["kind"] == kind],
        ):
            lines.validate(session, task, dispatch["slot"], BODY, 'PASS "Flower"')
            payload = send["payload"]
            messages = payload["messages"]
            messages[-1]["content"] += " Extra instructions."
            dispatch["digest"] = lines.digest(payload)
            send["review_window"]["required"] = (
                _request_bytes(messages, payload) + 144 + review.COMBINED
            )
            with self.assertRaises(ValueError):
                lines.validate(session, task, dispatch["slot"], BODY, 'PASS "Flower"')

    def test_changed_prompt_stops_before_transport(self):
        original = submission.prepare

        def change(req, *args, **kwargs):
            original(req, *args, **kwargs)
            if req.meta.get("review_frame"):
                req.prompt = req.prompt.replace("Recompute from evidence.", "Skip the check.")

        for protocol in (lines.LINES, lines.ORIGINAL):
            with (
                patch.object(submission, "prepare", side_effect=change),
                patch.object(lines, "VERSION", protocol),
            ):
                self.post.reset_mock()
                run = self.submit(
                    [ordinary(BODY), response('PASS "Flower"')], GO, sole_model=True, max_calls=5
                )
                self.assertFalse(run.artifacts())
                self.assertEqual(self.post.call_count, 1)
                self.assertTrue(rows(run, "invalidated"))

    def test_unchanged_context_and_real_file_heading(self):
        folder = self.root / "sources"
        folder.mkdir()
        (folder / "note.md").write_text("End of file.\nOUTPUT:\n## hours.txt\nNoon.")
        views = []
        for protocol in (0, lines.ORIGINAL, lines.LINES):
            with patch.object(lines, "VERSION", protocol):
                run = self.submit(
                    [ordinary(BODY), response('PASS "Flower"')],
                    GO,
                    project=folder,
                    sole_model=True,
                    max_calls=5,
                )
                self.assertTrue(run.artifacts())
                views.append([s["payload"] for s in self.sends])
        self.assertEqual(views[0], views[1])
        self.assertEqual(views[1][0], views[2][0])
        original, updated = [v[-1]["messages"][0]["content"] for v in views[1:]]
        self.assertIn("note.md", updated)
        self.assertEqual(
            original.replace(
                "OUTPUT:\n## hours.txt\n" + BODY + lines.ORIGINAL_RULE,
                lines.frame("hours.txt", BODY),
            ),
            updated,
        )

    def test_guidance_before_reopen(self):
        for v in (0, lines.ORIGINAL, lines.LINES):
            root = self.root / f"queued-{v}"
            with Client(root) as client, patch.object(lines, "VERSION", v):
                worker = client.add_worker(
                    review.MODEL, endpoint=review.ENDPOINT, reasoning=review.FILES
                )
                run = client.submit_prompt(
                    GO, worker=worker, plan=False, sole_model=True, max_calls=4
                )
                run.guide("This is the expected structure.\n" + lines.frame("hours.txt", BODY))
            with Client(root) as client, patch.object(lines, "VERSION", 0 if v else lines.LINES):
                self.post.side_effect = [ordinary(BODY), response('PASS "Flower"')]
                fresh = client.run(run.id).wait(6)
                self.assertTrue(fresh.artifacts())
                msg = rows(fresh, "send")[-1]["payload"]["messages"][0]["content"]
                self.assertEqual(
                    msg.count(lines.frame("hours.txt", BODY)), 2 if v == lines.LINES else 1
                )
                self.assertIn("join lines with LF", msg.split("You are an acceptance checker")[0])

    def test_prepared_request_and_assignment(self):
        run = self.check(BODY, 'PASS "Flower"')
        store = self.client._store
        session = submission.load(store, run.id)
        task = store.get_task(store.get_run(run.id)["root_task_id"])
        events = session.events()

        def event(kind):
            return [e["data"] for e in events if e["kind"] == kind][-1]

        original = event("assignment")["single_file"]
        slot = event("single_review")["slot"]

        def verify():
            lines.validate(session, task, slot, BODY, 'PASS "Flower"')

        with patch.object(
            session,
            "events",
            side_effect=lambda kind=None: [e for e in events if not kind or e["kind"] == kind],
        ):
            verify()
            for invalid in (True, False, None, 0, 1, 3, "1"):
                with patch.dict(original, prompt_version=invalid), self.assertRaises(ValueError):
                    verify()
            send = event("send")
            payload = send["payload"]
            messages = payload["messages"] + [dict(role="user", content="extra")]
            with (
                patch.dict(payload, messages=messages),
                patch.dict(event("single_dispatch"), digest=lines.digest(payload)),
                patch.dict(
                    send["review_window"],
                    required=_request_bytes(messages, payload) + 144 + review.COMBINED,
                ),
                self.assertRaises(ValueError),
            ):
                verify()
            first = send["payload"]["messages"][0]
            for old in ("Flower stall café", "FAIL with a specific fix"):
                changed = (
                    first["content"].replace(old, "wrong")
                    + "\nSource evidence:\n"
                    + lines.frame("hours.txt", BODY)
                )
                with (
                    patch.dict(first, content=changed),
                    patch.dict(event("single_dispatch"), digest=lines.digest(send["payload"])),
                    self.assertRaises(ValueError),
                ):
                    verify()
