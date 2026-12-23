"""Check speaker boundaries on actual linked child prompts and scripted responses."""

from copy import deepcopy
import json
from unittest import TestCase
from unittest.mock import patch
from myrmia import Client, child_role as role
from myrmia.workers.openai_compat import _request_bytes
from benchmarks.child_role import capture, run as study
from tests.test_ollama_review import LocalWorker


class Isolation(TestCase):
    def test_unchanged_context(self):
        request = dict(messages=[dict(role="user", content="Draft. " + ("é" * 415))])
        copy = deepcopy(request)
        full = [dict(role="system", content=role.WRITE), *request["messages"]]
        limit = _request_bytes(full, request) + 144 + 4096
        for w in (limit - 1, limit):
            req, info = role.fit(request, role.WRITE, w, 4096)
            self.assertEqual(info["included"], w == limit)
            self.assertEqual(req["messages"], full if w == limit else copy["messages"])
            self.assertEqual(request, copy)
        self.assertFalse(role.fit(req, role.WRITE, limit * 2, 4096)[1]["included"])

    def test_evidence(self):
        capture.historical()
        cases = capture.cases()
        calls, _ = capture.fixture(cases[0], "A", "good")
        candidate, _ = capture.fixture(cases[0], "B", "good")
        for name, b in calls.items():
            other = candidate[name[:-1] + "B"]
            self.assertEqual(other["messages"][1:], b["messages"])
            self.assertEqual(
                other["messages"][0]["content"], role.WRITE if "solve" in name else role.REVIEW
            )
        self.assertEqual(role.VERSION, 0)

    def test_form(self):
        for command in [
            'MYRMIA {"question":"May I?","kind":"text"}',
            '```MYRMIA {"notes":0}```',
            'Answer. MYRMIA {"question":"Can I?"}',
            '{"note":"a"}',
        ]:
            self.assertNotEqual(study.category(command), "text")
        self.assertTrue(
            study.assesses(
                "notices1bad", dict(reply="FAIL: Use four.", finish="stop"), {}, [False, ""]
            )
        )

    def test_gates(self):
        tasks = study.tasks()
        order = [k + arm for k in tasks for arm in "AB"]
        parsed = {}
        replies = {}
        for k in order:
            sample = tasks[k[:-1]]["candidate"]
            value = "Text"
            if sample:
                ok = k[:-1].endswith("good")
                parsed[k] = [ok, ""]
                value = "PASS " + json.dumps(sample) if ok else "FAIL wrong time"
            replies[k] = dict(reply=value, finish="stop")
        data = dict(replies=replies)
        votes = [
            {k: dict(ok=True, reason="") for k in study.packets(data, order)} for _ in range(2)
        ]

        def passes():
            return study.score(data, parsed, order, votes)["advance"]

        self.assertFalse(passes())
        with patch.dict(votes[1]["r01"], ok=False, reason="Wrong time"):
            self.assertFalse(passes())
        replies["notices1solveA"]["reply"] = 'MYRMIA {"notes":0}'
        self.assertTrue(passes())
        for key, value in (
            ("briefs2goodB", "PASS"),
            ("notices1goodB", 'PASS "unquoted"'),
            ("notices2badB", "PASS"),
            ("briefs1solveB", "MYRMIA {}"),
        ):
            with patch.dict(replies[key], reply=value):
                self.assertFalse(passes())
        votes[1]["r02"] = dict(ok=False, reason="Wrong time")
        self.assertFalse(passes())


class Child(LocalWorker):
    def setUp(self):
        super().setUp()
        self.client.configure_worker(self.worker, reasoning="auto")
        self.case = capture.cases()[1]
        self.draft = json.dumps(capture.draft(self.case))
        self.answers = [item for p in self.case["parts"] for item in (p["good"], "PASS")] + [
            "Combined text.",
            "PASS",
        ]

    def go(self, extra=(), *, goal=None, **kwargs):
        self.post.side_effect = [capture.scripted(s) for s in (self.draft, *extra, *self.answers)]
        with patch.object(role, "VERSION", 1):
            return self.client.submit_prompt(
                goal or self.case["goal"],
                worker=self.worker,
                sole_model=True,
                max_calls=16,
                **kwargs,
            ).wait(8)

    def check_trace(self, r):
        t = r.submission_trace()
        self.assertFalse(t["balance"]["discrepancies"])
        self.assertEqual(r.status, "completed", t["run"])
        children = []
        for s in capture.rows(t, "send"):
            part = s["role"].get("task", "").split(":")[-1]
            if part.startswith("part-"):
                self.assertTrue(s["child_role"]["included"])
                message = s["payload"]["messages"][0]
                self.assertEqual(
                    message,
                    dict(
                        role="system",
                        content=role.REVIEW if s["role"]["kind"] == "verify" else role.WRITE,
                    ),
                )
                self.assertIn(t["request"]["goal"], s["payload"]["messages"][1]["content"])
                children.append(s)
            else:
                self.assertNotIn("child_role", s)
        self.assertGreaterEqual(len(children), 4)
        self.assertEqual([x.read_text() for x in r.artifacts()], ["Combined text."])
        return children

    def test_command_and_repair(self):
        self.answers[1] = 'PASS\n1 FIXED "at dawn"'
        r = self.go(['MYRMIA {"note":"Remember the time of day."}', "At dusk.", "FAIL Use dawn."])
        children = self.check_trace(r)
        self.assertTrue(capture.rows(r.submission_trace(), "note"))
        self.assertTrue(any("Use dawn." in str(s["payload"]) for s in children))
        self.assertTrue(any(s["role"]["kind"] == "repair" for s in children))

    def test_consent_and_restart(self):
        q = "May I draft the photo caption?"
        r = self.go(
            ["MYRMIA " + json.dumps(dict(kind="permission", question=q))],
            goal=self.case["goal"] + " Ask before drafting the caption.",
        )
        [pending] = r.submission_trace()["pending"]
        self.assertEqual(pending["question"], q)
        self.client.close()
        with Client(self.state) as client:
            r = client.run(r.id)
            self.post.side_effect = [capture.scripted(v) for v in self.answers]
            r.respond(pending["id"], "Yes", decision="approve").wait(8)
            self.check_trace(r)

    def test_split_parent_delivery(self):
        self.answers[-2:] = ["Combined text.", 'PASS "Combined text."']
        r = self.go(
            goal="Write items.txt with these two pieces. " + self.case["goal"].split("chat. ")[1],
            deadline=None,
        )
        self.check_trace(r)
        self.assertEqual([p.name for p in r.artifacts()], ["items.txt"])

    def test_files_and_parent_delivery(self):
        self.answers = [
            "A red fox crosses the frozen pond in Maine at dawn. Bring an apron and two towels to your first pottery class.",
            'PASS "Bring an apron and two towels"',
        ]
        r = self.go(
            goal="Write items.txt with these two pieces. " + self.case["goal"].split("chat. ")[1]
        )
        self.assertEqual(r.status, "completed")
        self.assertTrue(
            all("child_role" not in s for s in capture.rows(r.submission_trace(), "send"))
        )
        self.assertEqual(r.artifacts()[0].read_text(), self.answers[0])
        self.assertEqual([p.name for p in r.artifacts()], ["items.txt"])

    def test_attachments(self):
        r = self.go(files={"source.txt": "Caption source. A fox crossing at dawn in Maine."})
        children = self.check_trace(r)
        self.assertIn("Caption source.", str(children[0]["payload"]))

    def test_missing_source(self):
        question = 'MYRMIA {"question":"Where can I find photo.txt?"}'
        r = self.go([question], goal=self.case["goal"] + " Check photo.txt before writing.")
        [pending] = r.submission_trace()["pending"]
        self.assertEqual(pending["question"], "Where can I find photo.txt?")
        self.assertFalse(r.artifacts())

    def test_unclear_verdict(self):
        r = self.go(
            ["Missing data", "Unclear."],
            goal=self.case["goal"] + " Check the original before making a claim.",
        )
        self.assertNotEqual(r.status, "completed")
        self.assertFalse(r.artifacts())
