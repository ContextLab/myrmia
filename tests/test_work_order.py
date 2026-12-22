"""Offline work-order study. No traffic or holdout data."""

from copy import deepcopy
import json
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path

from benchmarks.work_order import run, protocol, capture, audit
from benchmarks import name_trial
from tests.test_single_review import PLAN

CASE = dict(
    id="a01", goal="Use tea.md. Write orders.md for the baker.", files={"tea.md": "Two buns."}
)
ITEM = dict(path="orders.md", quote="Write orders.md for the baker.")


def draft(field=None, **fields):
    data = PLAN | fields
    if field is not None:
        data["new_files"] = field
    return dict(reply=json.dumps(data), finish="stop")


class Study(unittest.TestCase):
    def test_original_sends(self):
        capture.controls()
        direct = capture.capture(
            dict(
                id="x", goal="Read old.csv. Which month comes first?", files={"old.csv": "Jan,Feb"}
            )
        )
        self.assertEqual(direct["state"], "direct")
        group = capture.capture(
            dict(id="a02", goal="Write a.md and b.md showing the same inventory.", files={})
        )
        self.assertEqual(group["intake"], ["a.md", "b.md"])
        self.assertTrue(group["imposed"])
        first = capture.capture(CASE)
        self.assertTrue(first["access"]["ranges"])
        sends = run.schedule([first, direct, group])
        self.assertEqual(list(sends), ["a01A", "a01B", "a02B", "a02A"])
        for name in ("a01", "a02"):
            a, b = sends[name + "A"], deepcopy(sends[name + "B"])
            b["messages"][0]["content"] = b["messages"][0]["content"].removesuffix(protocol.REQUEST)
            self.assertEqual(a, b)

    def test_interpret(self):
        def answer(reply, arm="B", case=CASE):
            return protocol.decision(case, arm, reply)["paths"]

        self.assertEqual(answer(draft([ITEM])), ["orders.md"])
        self.assertEqual(answer(draft([])), [])
        self.assertEqual(answer(draft(instructions="Write orders.md."), "A"), ["orders.md"])
        for val in [
            draft(),
            draft([ITEM, ITEM]),
            draft([dict(path="tea.md", quote="Use tea.md.")]),
            draft([dict(path="bad.md", quote="Write bad.md")]),
            draft([ITEM], note="op"),
            draft([ITEM], subtasks=[dict(goal="x", check="y", tool=True)]),
            draft([ITEM]) | dict(finish="length"),
            dict(reply="", finish="stop"),
        ]:
            self.assertIsNone(answer(val))
        for value in ["../a.md", "sub/a.md", "TEA.md", "other.exe"]:
            self.assertIsNone(
                answer(draft([dict(path=value, quote=value)]), case=CASE | dict(goal=value))
            )
        self.assertIsNone(answer(draft([], title="\ud800")))
        self.assertIsNone(
            answer(
                dict(
                    finish="stop",
                    reply=draft([ITEM])["reply"].replace('"quote":', '"other":1e400,"quote":'),
                )
            )
        )
        prefix = "MYRMIA " + draft()["reply"]
        self.assertEqual(answer(dict(reply=prefix, finish="stop"), "A"), [])
        self.assertIsNone(answer(dict(reply=prefix, finish="stop"), "A", CASE | dict(files={})))
        raw = draft([ITEM])["reply"]
        self.assertEqual(
            answer(dict(reply="```json\n" + raw + "\n```", finish="stop")), ["orders.md"]
        )
        for text in [
            "MYRMIA " + raw,
            'MYRMIA {"note":"hello"}',
            '{"check":"x",' + raw[1:],
            raw + " junk",
            raw.replace('"path":', '"path":"x","path":'),
        ]:
            self.assertIsNone(answer(dict(reply=text, finish="stop")))

    def test_envelope(self):
        body = dict(max_tokens=1800)
        obj = dict(
            model=run.trial.MODEL,
            choices=[dict(finish_reason="stop", message=dict(role="assistant", content=""))],
            usage=dict(prompt_tokens=8, completion_tokens=1, total_tokens=9),
        )
        for content in ("", "invalid", 'MYRMIA {"note":"hello"}'):
            obj["choices"][0]["message"]["content"] = content
            receipt = name_trial.check(json.dumps(obj).encode(), body, verifier=True)
            self.assertIsNone(protocol.decision(CASE, "B", receipt)["paths"])
        obj["choices"][0]["message"]["tool_calls"] = []
        with self.assertRaises(AssertionError):
            name_trial.check(json.dumps(obj).encode(), body, verifier=True)

    def test_admission(self):
        with (
            TemporaryDirectory() as d,
            patch.object(run, "OUT", Path(d)),
            patch("pwd.getpwuid", return_value=type("User", (), dict(pw_dir=str(Path.home())))),
            patch.object(
                run.gate, "resources", return_value={"connected": 1, "unresolved": False}
            ) as check,
            patch.object(run.admission, "Capacity") as slot,
        ):
            with self.assertRaises(AssertionError):
                with run.admit("test"):
                    self.fail()
            check.assert_called_once()
            slot.assert_not_called()

    def test_gates(self):
        rows = []
        replies = {}
        answers = {}
        for author in "ab":
            for n, count in enumerate([0, 0, 0, 1, 1, 2] * 2, 1):
                k = author + str(n)
                answers[k] = ["Café notes.md", "list.txt"][:count]
                goal = "Write " + " and ".join(answers[k]) if count else "Mention input.md."
                rows.append(
                    dict(
                        case=dict(id=k, goal=goal, files={"input.md": "contents"} if n > 6 else {}),
                        state="draft",
                        intake=[],
                        imposed=False,
                    )
                )
                replies[k + "A"] = draft()
                replies[k + "B"] = draft([dict(path=p, quote=goal) for p in answers[k]])
        data = dict(freeze=dict(rows=rows), replies=replies)
        order = [n for n, _, _ in audit.review_rows(data)]
        plans, _ = audit.packets(data, order)
        self.assertTrue(all("new_files" not in x["plan"] for x in plans.values()))
        votes = {
            p: [{i: dict(ok=True, reason="") for i in plans} for _ in range(2)]
            for p in ("plans", "proposals")
        }
        labels = [answers, deepcopy(answers)]

        def result():
            return audit.evaluate(data, answers, labels, order, votes)

        self.assertEqual(result()["selected"], "B")
        labels[1]["a1"] = ["wrong.md"]
        self.assertIsNone(result()["selected"])
        labels[1]["a1"] = []
        votes["plans"][1]["p02"] = dict(ok=False, reason="Omission")
        self.assertIsNone(result()["selected"])
        items = result()["items"]
        for r in items:
            r["imposed"] = True
        self.assertFalse(protocol.gate(items, "B"))
        for r in items:
            r["imposed"] = False
        items[0]["B"]["paths"] = ["made-up.md"]
        self.assertFalse(protocol.gate(items, "B"))

    def test_one_attempt_rehearsal(self):
        from contextlib import contextmanager

        t = run.trial
        status = dict(
            version={"version": "0.40.25"},
            installed={"digest": t.DIGEST},
            active=[dict(name=t.MODEL, digest=t.DIGEST, context_length=262144)],
        )
        row = capture.capture(CASE)
        calls = run.schedule([row])
        record = dict(
            head="fixture",
            inputs={},
            seconds=120,
            calls=calls,
            order=list(calls),
            wire={k: t.digest(run.service.encoded(b)) for k, b in calls.items()},
        )
        active = []

        @contextmanager
        def admit(name):
            self.assertFalse(active)
            active.append(name)
            try:
                yield
            finally:
                active.pop()

        def post(body, folder, name, timeout):
            self.assertEqual(active, [name])
            raw = dict(
                model=t.MODEL,
                choices=[
                    dict(
                        finish_reason="stop",
                        message=dict(
                            role="assistant",
                            content=draft([ITEM] if name.endswith("B") else None)["reply"],
                        ),
                    )
                ],
                usage=dict(prompt_tokens=8, completion_tokens=1, total_tokens=9),
            )
            t.save(folder / (name + "-status.json"), dict(status=200))
            t.save(folder / (name + ".raw"), raw)
            return raw

        with (
            TemporaryDirectory() as folder,
            patch.object(t, "service", return_value=status),
            patch.object(run.service, "request", side_effect=post) as mock,
            patch.object(run.intent, "clean"),
        ):
            out = Path(folder)
            t.save(out / "freeze.json", record)
            args = dict(register=lambda: record, verifier=True)
            name_trial.run(out, seconds=120, admit=admit, **args)
            frozen, answers = name_trial.verified(out, include_elapsed=True, **args)
            self.assertEqual(frozen, record)
            self.assertEqual(protocol.decision(CASE, "B", answers["a01B"])["paths"], ["orders.md"])
            with self.assertRaises(FileExistsError):
                name_trial.run(out, seconds=120, admit=admit, **args)
            self.assertEqual(mock.call_count, 2)
            (out / "a01A.raw").write_text("{}")
            with self.assertRaisesRegex(ValueError, "Capture changed"):
                name_trial.verified(out, **args)

    def test_uncertain_transport_preserves_lease(self):
        from http.client import HTTPException

        for preload, status, remaining in [
            (False, 200, 3),
            (False, 502, 0),
            (False, 504, 0),
            (True, 504, 0),
        ]:
            with (
                TemporaryDirectory() as folder,
                patch.object(run.trial if preload else run.service, "HTTPConnection") as conn,
            ):
                result = conn.return_value.getresponse.return_value
                result.length = remaining
                result.status = status
                result.read1.return_value = b""
                root = Path(folder)
                lease = run.admission.Capacity(directory=root / "leases")
                with (
                    self.assertRaises(HTTPException),
                    lease.lease(run.trial.ENDPOINT, 1, lambda: False),
                ):
                    if preload:
                        run.trial.local("generate", dict(model="test"))
                    else:
                        run.service.request({}, root, "x")
                self.assertTrue(next((root / "leases").glob("*.0")).read_bytes())

    def test_skips_and_failures(self):
        row = capture.capture(CASE)
        again = deepcopy(row)
        again["case"]["id"] = "a03"
        self.assertEqual(
            list(run.schedule([row, dict(state="direct"), again])), ["a01A", "a01B", "a03B", "a03A"]
        )
        stopped = capture.capture(CASE | dict(goal="Write a memo in ../bad.md."))
        self.assertEqual(stopped["state"], "stopped")
        with patch.object(run.admission.Capacity, "lease", side_effect=ValueError("unavailable")):
            with self.assertRaises((ValueError, AssertionError)):
                capture.capture(CASE)
