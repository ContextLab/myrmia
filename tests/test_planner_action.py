"""Offline contract checks for the planner format feasibility study."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from benchmarks.planner_action import codec, run, audit, probes
from myrmia import project


def reply(action):
    return dict(reply=json.dumps(dict(action=action)), finish="stop")


def plan(case):
    return dict(
        title="Plan",
        instructions="Follow the brief",
        check="Compare with original",
        subtasks=[],
        new_files=[dict(path=n, quote=case["goal"]) for n in case["expected"]],
    )


class Action(TestCase):
    def test_access(self):
        probes.exercise()
        with TemporaryDirectory() as folder:
            s = probes.Project(Path(folder) / "p")
            for cmd in (dict(read=1), dict(outline=1), dict(read=5)):
                with self.assertRaises(ValueError):
                    s.send(cmd, {0})
            s.send(dict(note="Restricted"), {1})
            self.assertFalse(s.send(dict(notes=0), {0})["notes"])
            self.assertTrue(s.send(dict(notes=0), {1})["notes"])
            parent = s.send(dict(outline=1))["ranges"][0]
            ranges = s.send(dict(outline=1, start=parent[0], end=parent[1]))["ranges"]
            self.assertGreater(len(ranges), 1)
            self.assertEqual(ranges[-1][1], parent[1])
            raw = project.read(s.root, s.files[1])
            pos = 0
            result = b""
            while pos is not None:
                page = s.send(dict(read=1, offset=pos))
                result += page["text"].encode()
                pos = page["next"]
            self.assertEqual(result, raw)
            s.files = [dict(id=i, path=f"file-{i}.txt", size=99, text=True) for i in range(100)]
            pos = 0
            ids = []
            while pos is not None:
                page = s.send(dict(list=pos, prefix="file-"))
                ids.extend(r[0] for r in page["files"])
                pos = page["next"]
            self.assertEqual(ids, list(range(100)))

    def test_rejections(self):
        case = run.questions()[0]

        def good(r, **opts):
            return codec.evaluate(r, codec.schema(True, **opts), case)["accepted"]

        for _, _, op in probes.PROBES[1:]:
            self.assertTrue(
                codec.evaluate(reply(op), codec.schema(True), dict(goal="", files=probes.FIXTURE))[
                    "accepted"
                ]
            )
            self.assertFalse(good(reply(op), final=True))
        self.assertFalse(good(reply(dict(notes=0)), notes=False))
        for invalid in [
            dict(read=99, offset=0),
            dict(outline=0, start=0, end=1000),
            dict(list=4, prefix=""),
        ]:
            self.assertFalse(
                codec.evaluate(reply(invalid), codec.schema(True), run.questions()[1])["accepted"]
            )
        self.assertFalse(
            codec.evaluate(reply({"read": 0, "offset": 0}), codec.schema(False), case)["shape"]
        )
        self.assertTrue(good(reply(plan(case)), final=True))
        for action in [
            dict(note=" ", notes=1),
            dict(note=""),
            dict(note="é" * 385),
            dict(notes=True),
            dict(notes=-1),
            dict(outline=2, start=9, end=2),
            dict(read=0, offset=0, find=""),
            dict(read=1, offset=1.0),
            dict(read=1, cells=True),
            dict(list=1, prefix="", extra=1),
            dict(plan(case), max_calls=88),
            dict(plan(case), title=""),
            dict(plan(case), subtasks=False),
            dict(plan(case), new_files=plan(case)["new_files"] * 2),
            dict(plan(case), new_files=[dict(path="bad.txt", quote="bad.txt")]),
        ]:
            self.assertFalse(good(reply(action)), action)
        for text in [
            "",
            "null",
            '{"action":{"note":"a","note":"b"}}',
            '{"action":{"note":"a"},"action":{"note":"a"}}',
            '{"action":{"notes":NaN}}',
            '{"action":{"notes":1e500}}',
            '{"action":{"notes":1}} extra',
            '{"action":{"notes":1}}{}',
            '{"action":{"note":"\\ud800"}}',
        ]:
            self.assertFalse(good(dict(reply=text, finish="stop")))
        self.assertFalse(good(dict(reply(dict(notes=0)), finish="length")))

    @classmethod
    def setUpClass(cls):
        cls.rows = run.capture()
        cls.calls = run.schedule(cls.rows)

    def test_prompt(self):
        for row in self.rows:
            case = row["case"]
            a, b = (self.calls[case["id"] + arm] for arm in "PS")
            self.assertEqual(a["messages"], b["messages"])
            sys, user = [x["content"] for x in a["messages"]]
            self.assertTrue(user.startswith(case["goal"]))
            self.assertIn(codec.WRAP, sys)
            self.assertNotIn("MYRMIA", sys + user)
            self.assertNotIn("top-level", sys + user)
            self.assertEqual(
                b["response_format"]["json_schema"]["schema"], codec.schema(bool(case["files"]))
            )
            self.assertNotIn("expected", case)
            if case["files"]:
                self.assertEqual(
                    user.split(codec.GUIDE)[1],
                    row["first"]["messages"][1]["content"].split(project.HELP)[1],
                )
            else:
                self.assertEqual(user, case["goal"])
        self.assertEqual(len(self.calls), 22)
        self.assertEqual(
            self.calls["formatS"]["response_format"], self.calls["c2S"]["response_format"]
        )

    def test_grading(self):
        answers = {c["id"]: plan(c) for c in run.questions()}
        answers.update({n: op for n, _, op in probes.PROBES})
        answers["format"] = dict(notes=1)
        record = dict(
            freeze=dict(calls=self.calls, order=list(self.calls)),
            replies={n: reply(answers[n[:-1]]) for n in self.calls},
        )
        record["replies"]["formatP"]["reply"] = "ORCHARD"
        order = audit.candidates(audit.scores(record))
        self.assertEqual(len(order), 8)
        packets = audit.packets(audit.scores(record), order)
        votes = {
            p: [{k: dict(ok=True, reason="") for k in v} for _ in range(2)]
            for p, v in packets.items()
        }
        self.assertTrue(audit.grade(record, order, votes)["eligible"])
        for name in ["formatP", "formatS", "findS", "c1S"]:
            bad = deepcopy(record)
            bad["replies"][name] = reply(dict(note="Other"))
            if name == "formatS":
                bad["replies"][name]["reply"] = "ORCHARD"
            new = audit.candidates(audit.scores(bad))
            subset = {
                p: [{k: r[k] for k in v} for r in votes[p]]
                for p, v in audit.packets(audit.scores(bad), new).items()
            }
            self.assertFalse(audit.grade(bad, new, subset)["eligible"])
        votes["plans"][1]["p01"] = dict(ok=False, reason="Lost instruction")
        self.assertFalse(audit.grade(record, order, votes)["eligible"])
        votes["plans"][1].pop("p01")
        with self.assertRaises(AssertionError):
            audit.grade(record, order, votes)

    def test_recover_for_review_only(self):
        case = run.questions()[0]
        draft = plan(case)
        for text in [
            json.dumps(draft),
            '{"note":"a"}' + json.dumps(draft),
            json.dumps({"action": dict(draft, new_files=[{"path": "x", "quote": "\ud800"}])}),
            json.dumps(dict(draft, title=None, subtasks=[dict(goal="g", check="c", new_files=[])])),
        ]:
            result = codec.evaluate(dict(finish="stop", reply=text), codec.schema(False), case)
            self.assertFalse(result["accepted"])
            self.assertEqual(result["plan"]["instructions"], draft["instructions"])
            self.assertNotIn("new_files", json.dumps(result["plan"]))
            json.dumps(result, ensure_ascii=False).encode()
        self.assertEqual(codec.review_only(json.dumps(draft) * 2), (None, None))

    def test_malformed_proposal(self):
        beginning = '{"action":{"instructions":"Make the file","check":"Inspect file","subtasks":[{"goal":"fetch","check":"verify"}],"new_files":'
        for broken in (beginning + "[", beginning + '[{"path":"x","path":"y"}]}}'):
            fields, evidence = codec.review_only(broken)
            self.assertEqual(fields["check"], "Inspect file")
            self.assertEqual(evidence["invalid_raw"], broken)
        self.assertEqual(
            codec.review_only('{"action":{"subtasks":[{"goal":"a","check":"b"}],'), (None, None)
        )
        _, evidence = codec.review_only(
            '{"action":{"instructions":"make","check":"inspect"},"new_files":["x"]}'
        )
        self.assertEqual(evidence["outside"], ["x"])

    def test_invalid_proposal_first(self):
        for field in ('"new_files":[{"path":"a","path":"b"}]', '"new_files":[],"new_files":[]'):
            text = '{"action":{' + field + ',"instructions":"Make","check":"Verify","subtasks":[]}}'
            fields, evidence = codec.review_only(text)
            self.assertEqual(fields["check"], "Verify")
            self.assertEqual(evidence["invalid_raw"], text)
            self.assertFalse(
                codec.evaluate(
                    dict(reply=text, finish="stop"), codec.schema(False), run.questions()[0]
                )["accepted"]
            )

    def test_extra_wrappers(self):
        case = run.questions()[0]
        obj = plan(case)
        names = obj.pop("new_files")
        for value in [
            dict(action=dict(plan=obj, new_files=names)),
            dict(action="plan", **obj, new_files=names),
        ]:
            item = codec.evaluate(
                dict(reply=json.dumps(value), finish="stop"), codec.schema(False), case
            )
            self.assertFalse(item["accepted"])
            self.assertEqual(item["plan"], obj)
            self.assertIn("pickup.txt", json.dumps(item["raw_proposals"]))

    def test_rehearsal(self):
        from contextlib import nullcontext, redirect_stdout
        from io import StringIO
        from unittest.mock import patch

        status = dict(
            version={"version": "0.40.25"},
            installed={"digest": run.trial.DIGEST},
            active=[dict(name=run.trial.MODEL, digest=run.trial.DIGEST, context_length=262144)],
        )
        snapshot = dict(status, disk=25 * 2**30, memory=50, connected=0, unresolved=False)

        def post(body, folder, name, timeout):
            msg = dict(role="assistant", content="fixture")
            raw = dict(
                model=run.trial.MODEL,
                choices=[dict(finish_reason="stop", message=msg)],
                usage=dict(prompt_tokens=8, completion_tokens=2, total_tokens=10),
            )
            run.trial.save(folder / (name + "-status.json"), dict(status=200))
            run.trial.save(folder / (name + ".raw"), raw)
            return raw

        with (
            TemporaryDirectory() as d,
            patch.object(run, "BASE", Path(d) / "study"),
            patch.object(run, "OUT", Path(d) / "study" / "attempt"),
            patch.object(run.initial, "revision", return_value=dict(head="fixture")),
            patch.object(run.initial.intent, "clean"),
            patch.object(run.trial, "service", return_value=status),
            patch.object(run.initial.gate, "resources", return_value=snapshot),
            patch.object(run.service, "request", side_effect=post) as sends,
            patch.object(run.initial.admission, "Capacity") as capacity,
            patch("pwd.getpwuid", return_value=type("User", (), dict(pw_dir=str(Path.home())))),
            patch.object(run, "capture", return_value=self.rows),
            patch("os.umask"),
            redirect_stdout(StringIO()),
        ):
            capacity.return_value.lease.return_value = nullcontext()
            run.main("freeze")
            run.main("run")
            run.main("export")
            self.assertEqual(run.reconcile(), run.read(run.BASE / "verified.json"))
            self.assertEqual(22, capacity.return_value.lease.call_count)
            with self.assertRaises(FileExistsError):
                run.main("run")
            self.assertEqual(22, sends.call_count)
            (run.OUT / "c2S.request").write_bytes(b"broken")
            with self.assertRaises((ValueError, RuntimeError, AssertionError)):
                run.reconcile()
