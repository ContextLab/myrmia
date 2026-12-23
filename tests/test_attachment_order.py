"""Exercise ordinary queued documents through the public CLI and Client."""

import json
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

from myrmia import Client, DocumentOptions, Job, cli
from myrmia.routing import Router
from tests import test_project_inputs as inputs
from tests import test_single_review as review
from tests.test_tree_planning import rows

ASK = 'MYRMIA {"question":"When does pickup start?"}'
GOAL = "Write result.txt with the color from paint.txt."
SHORT = {"paint.txt": "blue\ndetail. "}
LONG = {"paint.txt": "blue\n" + "detail. " * 15000}
CORRECTION = "amber-728"
FINAL = "Write result.txt with the final color. Use only paint.txt and notice.txt."
FILES = {
    "paint.txt": LONG["paint.txt"] + "\nCorrection: amber-728.",
    "notice.txt": "Use the last correction.",
    "bad.txt": "invalid pink-313",
}
SPLIT = json.dumps(
    dict(
        json.loads(inputs.PLAN),
        subtasks=[
            {"goal": "Use only paint.txt. Find the correction.", "check": "Check the paint."}
        ],
    )
)


def send(url, payload, **kw):
    text = str(payload["messages"])
    value = CORRECTION if CORRECTION in text else "blue"
    if "acceptance checker" in text.lower():
        return inputs.reply(f'PASS "{value}"')
    if "subtasks" in text:
        return inputs.reply(SPLIT if "notice.txt" in text else inputs.PLAN)
    return inputs.reply(value)


class Orders(TestCase):
    setUp = inputs.ProjectTests.setUp

    def submit(self, goal=GOAL, files=SHORT, **kw):
        return self.client.submit_prompt(goal, files=files, worker=self.worker, **kw)

    def test_practice_assignments(self):
        practice = (
            Path(__file__).resolve().parents[1] / "plans/allocation/operator-return/wording.json"
        )
        files = {
            "shifts.txt": "Front desk opens at 09:00. Assign Jo to reception.",
            "changes.txt": "Correction: open at 09:30. Jo now staffs the lab. Eli covers reception.",
        }
        self.post.return_value = inputs.reply(ASK)
        cases = json.loads(practice.read_text())
        self.assertEqual(len(cases), 12)
        for i, case in enumerate(cases, 1):
            with self.subTest(i=i):
                self.post.reset_mock()
                if i in (2, 7, 8, 12):
                    with self.assertRaises(ValueError):
                        self.submit(case["goal"], files, plan=False)
                    self.post.assert_not_called()
                    continue
                r = self.submit(case["goal"], files, plan=False).wait(5)
                t = r.submission_trace()
                self.assertEqual(t["request"]["goal"], case["goal"])
                self.assertEqual(
                    t["tasks"][0]["reply_name"], case["expected"] if i == 5 else "response.txt"
                )
                self.assertFalse(r.artifacts())
                self.assertEqual(self.post.call_count, 1)

    def test_before_routing(self):
        router = Mock(spec=Router)
        for goal, check in [
            ("Tell me the color.", GOAL),
            (GOAL, "Generate a separate memo."),
            (GOAL, "Only on my signal."),
            (GOAL, "Show me a draft first."),
            (GOAL, "Only do this on my signal."),
            (GOAL, "Do this tomorrow."),
            (GOAL, "I've changed my mind."),
            (GOAL[:-1] + ", on condition that I say yes.", None),
            (GOAL[:-1] + " next week.", None),
            ("Write result.txt with the color next month.", None),
            (GOAL[:-1] + " on my signal.", None),
            (GOAL[:-1] + " and provide a separate memo.", None),
            (GOAL, "Remove result.txt."),
            (GOAL[:-1] + " and update paint.txt to red.", None),
            (GOAL, "Change paint.txt to red."),
            (GOAL[:-1] + " when the colors match.", None),
            ("If I asked you to write result.txt with the color, what would you write?", None),
            ("Before you create result.txt, show a draft.", None),
            ("Write ./result.txt with the color.", None),
            ("Write result.txt with the color.", "Wait for my approval."),
            ("Write result.txt with the color from missing.txt.", None),
            ("Write RESULT.txt with the color from paint.txt.", None),
            *[
                (GOAL + " " + suffix, None)
                for suffix in (
                    "Actually, scratch the file.",
                    "Only if I approve.",
                    "Hold off.",
                    "Wait for me.",
                    "Create a copy.",
                    "Instead reply in chat.",
                    "Please edit paint.txt.",
                    "Update paint.txt.",
                    "Change paint.txt to red.",
                    "Fix paint.txt.",
                    "Remove paint.txt.",
                    "Generate a separate memo.",
                    "Only on my signal.",
                    "Forget this.",
                    "Use result.txt as the source.",
                    "Omit result.txt.",
                    "When the colors match.",
                )
            ],
        ]:
            with self.subTest(goal=goal):
                with self.assertRaises(ValueError):
                    self.client.submit_prompt(
                        goal,
                        check=check,
                        router=router,
                        files=SHORT | {"result.txt": "old"} if "RESULT" in goal else SHORT,
                    )
                router.decide.assert_not_called()
        self.post.assert_not_called()

    def test_pair(self):
        self.post.side_effect = send
        for files, minimum in ((SHORT, 2), (LONG, 16)):
            for route, calls in (
                ("job", minimum),
                ("queued", minimum),
                ("queued", 48),
                ("text", 48),
            ):
                with self.subTest(route=route, calls=calls):
                    self.post.reset_mock()
                    if route == "job":
                        r = self.client.submit(
                            Job(GOAL, self.worker, GOAL, files=files, max_calls=calls)
                        )
                    else:
                        r = self.submit(
                            "Give the color from paint.txt." if route == "text" else GOAL,
                            files,
                            max_calls=calls,
                        )
                    self.assertEqual(r.wait(10).status, "completed")
                    self.assertEqual(self.post.call_count, minimum + int(calls > minimum))
                    [file] = r.artifacts()
                    self.assertEqual(file.name, "response.txt" if route == "text" else "result.txt")
                    self.assertEqual(file.read_bytes(), b"blue")
                    if route == "queued":
                        self.assertEqual(
                            rows(r.submission_trace(), "preview")[0]["estimate"]["minimum"], minimum
                        )

    def test_tree(self):
        self.post.side_effect = send
        with self.assertRaisesRegex(ValueError, "at least 18"):
            self.submit(FINAL, FILES, max_calls=17)
        self.post.assert_not_called()
        for calls, opts in [
            (18, {}),
            (24, {}),
            (24, {"documents": DocumentOptions(context=32768, evidence_fraction=0.6)}),
            (20, {"shared_pool": True, "deadline": "5m"}),
        ]:
            with self.subTest(calls=calls, options=opts):
                self.post.reset_mock()
                r = self.submit(FINAL, FILES, max_calls=calls, **opts).wait(10)
                self.assertEqual(r.status, "completed", r.snapshot()["run"]["error"])
                t = r.submission_trace()
                estimate = rows(t, "preview")[0]["estimate"]
                self.assertEqual(estimate["minimum"], 18)
                self.assertEqual(r.artifacts()[0].read_bytes(), CORRECTION.encode())
                self.assertEqual(r.artifacts()[0].name, "result.txt")
                prompts = [str(c.args[1]["messages"]) for c in self.post.call_args_list]
                self.assertNotIn("pink-313", str(prompts))
                self.assertEqual(len(prompts), 18 + int(calls == 24))
                self.assertEqual(t["balance"]["dispatched"], len(prompts))
                self.assertFalse(t["balance"]["held"])
                self.assertFalse(t["balance"]["discrepancies"])
                if calls == 24:
                    self.assertNotIn(CORRECTION, prompts[0])
                    self.assertIn("shared document digest", rows(t, "discarded_plan")[0]["reason"])
                if opts.get("shared_pool"):
                    self.assertTrue(rows(t, "tree_planning")[0]["active"])
                    self.assertEqual(rows(t, "tree_handoff")[0]["spare"], 2)
                if "documents" not in opts:
                    self.assertEqual(
                        (estimate["sections"], estimate["merges"], estimate["levels"]), (12, 4, 3)
                    )
                    self.assertEqual(
                        sum(CORRECTION in p and "supplied passage" in p for p in prompts), 1
                    )
                    self.assertEqual(
                        sum(CORRECTION in p and "Combine matches" in p for p in prompts), 3
                    )
                for p in prompts[-2:]:
                    self.assertIn(CORRECTION, p)
                if "documents" in opts:
                    evidence = prompts[-1].partition("Evidence for verification")[2]
                    self.assertIn("[paint.txt @ byte 120006]", evidence)
                    self.assertIn("Correction: amber-728.", evidence)
                    self.assertEqual((estimate["sections"], estimate["merges"]), (14, 2))
                else:
                    self.assertIn(CORRECTION, prompts[-1].partition("Source evidence")[2])

    def test_excluded_lookup(self):
        for index, marker in enumerate(
            (
                "Plan the user",
                "supplied passage",
                "Combine matches",
                "If a user decision",
                "acceptance checker",
            )
        ):
            with self.subTest(marker=marker):
                attempted = False

                def request(url, payload, marker=marker, **kw):
                    nonlocal attempted
                    if not attempted and marker in str(payload["messages"]):
                        attempted = True
                        return inputs.reply('MYRMIA {"read":2,"offset":0}')
                    return send(url, payload, **kw)

                self.post.reset_mock()
                self.post.side_effect = request
                r = self.submit(FINAL, FILES, max_calls=24, shared_pool=bool(index % 2)).wait(10)
                self.assertTrue(attempted)
                prompts = str([c.args[1]["messages"] for c in self.post.call_args_list])
                self.assertNotIn("pink-313", prompts)
                self.assertIn("File outside the requested source selection", prompts)
                self.assertEqual(r.status, "completed")
                self.assertEqual(self.post.call_count, 20)
                self.assertEqual(r.artifacts()[0].read_bytes(), CORRECTION.encode())
                self.assertFalse(r.submission_trace()["balance"]["discrepancies"])

    def test_source_words_and_null_refusal(self):
        replies = [inputs.reply("blue"), inputs.reply('PASS "blue"')]
        for response in replies:
            response["choices"][0]["message"]["refusal"] = None
        self.post.side_effect = replies
        r = self.submit(
            "Write result.txt with the color. Use only update.txt and my-result.txt.",
            SHORT | {"update.txt": "Keep blue.", "my-result.txt": "blue"},
            plan=False,
            max_calls=2,
        ).wait(5)
        self.assertEqual(r.status, "completed")
        self.assertEqual(r.artifacts()[0].read_bytes(), b"blue")

    def test_refusal_and_missing_evidence(self):
        for turn, level in ((0, 0), (0, 1), (0, 2), (1, 2), (None, None)):
            with self.subTest(turn=turn, level=level):
                self.post.reset_mock()
                replies = [inputs.reply("blue"), inputs.reply('PASS "blue"')]
                if turn is None:
                    replies = [inputs.reply("blue\nblue"), inputs.reply("PASS")]
                else:
                    response = replies[turn]
                    choice = response["choices"][0]
                    (response, choice, choice["message"])[level]["refusal"] = "denied"
                self.post.side_effect = replies
                r = self.submit(plan=False, max_calls=2).wait(5)
                self.assertFalse(r.artifacts())
                self.assertEqual(r.status, "failed")
                t = r.submission_trace()
                self.assertEqual(t["balance"]["dispatched"], 1 if turn == 0 else 2)
                self.assertFalse(t["balance"]["discrepancies"])
                self.assertEqual(t["balance"]["held"], 0)
                if turn is not None:
                    self.assertTrue(rows(t, "receive")[turn]["refused"])
                    self.assertNotIn("denied", str(t))

    def test_cli_restart(self):
        def command(*args):
            with redirect_stdout(StringIO()) as out:
                cli.main(["--state-dir", str(self.state), *args])
            return out.getvalue().strip()

        path = self.root / "paint.txt"
        self.client.close()
        with self.assertRaises((ValueError, SystemExit, FileNotFoundError)):
            command("ask", GOAL, "--input", str(path), "--queue", "--worker", self.worker)
        self.post.assert_not_called()
        path.write_bytes(b"blue\r\n")
        self.post.side_effect = send
        rid = command("ask", GOAL, "--input", str(path), "--queue", "--worker", self.worker)
        path.write_text("red")
        self.assertEqual(command("wait", rid), "completed")
        with Client(self.state) as c:
            t = c.trace(rid)
            [item] = t["result_manifest"]["items"]
            self.assertEqual(item["target"], "result.txt")
            self.assertEqual(c.run(rid).file(item["path"]).read_bytes(), b"blue")
            self.assertEqual(c.original(t["id"], "paint.txt"), b"blue\r\n")
            self.assertIn("blue", str(rows(t, "send")[-2]["payload"]))


class Review(review.LocalWorker):
    def test_checker_and_repair(self):
        self.client.configure_worker(self.worker, reasoning=review.review.FILES)
        for docs in (None, DocumentOptions(context=32768)):
            for correct in (False, True):
                replies = ["red", "FAIL Read paint again."]
                if correct:
                    replies += ["blue", 'PASS "blue"']
                r = self.submit(
                    [review.ordinary(x) for x in replies],
                    GOAL,
                    files=SHORT,
                    sole_model=True,
                    documents=docs,
                )
                self.assertEqual(r.status, "completed" if correct else "failed")
                self.assertEqual(
                    [f.read_bytes() for f in r.artifacts()], [b"blue"] if correct else []
                )
                self.assertFalse(review.rows(r, "single_review"))
                self.assertEqual(self.sends[1]["payload"]["reasoning_effort"], "none")
