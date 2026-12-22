"""Exercise the controlled first-review diagnostic with no inference service."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from benchmarks import verifier_grade as grade, verifier_trial as study
from benchmarks.name_trial import check, run, verified, trial, service
from tests.test_name_roles import reply


class Diagnostic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(study.CASES.read_text())
        cls.fixtures, cls.calls = study.schedule(cls.cases)

    def test_schedule(self):
        self.assertEqual((len(self.fixtures), len(self.calls)), (28, 84))
        for k, t in self.fixtures.items():
            n, version = k.split("-")
            row = self.cases[int(n) - 1]
            a, b, c = (self.calls[k + "-" + arm] for arm in "ABC")
            self.assertEqual(t["steps"][-1]["payload"], a)
            self.assertEqual([row["path"]], t["selection"])
            self.assertEqual(c, dict(b, response_format=study.FORMAT))
            text = b["messages"][0]["content"]
            self.assertIn(row["prompt"], text)
            self.assertIn(row[version], text)
            self.assertNotIn(row["reason"], text)
            for forbidden in ("reply NEEDS_TEST", "PASS ", "Reply only", "No array"):
                self.assertNotIn(forbidden, text)
            self.assertIn("MYRMIA", text)
            self.assertEqual(a["max_tokens"], 1024)
        keys = list(self.calls)
        self.assertEqual(keys[:3], ["01-correct-" + arm for arm in "ABC"])
        self.assertEqual(keys[42][:8], "01-wrong")
        self.assertEqual(len({k[:2] for k in keys[:42]}), 14)

    def test_probe_stop(self):
        case = self.cases[12]
        prompt = case["prompt"].split("Every detail")[0] + "Use only details from the two notes."
        with self.assertRaisesRegex(ValueError, "Use a direct source restriction"):
            study.fixture(prompt, case["path"], case["files"], case["correct"])

    def test_reject_missing_or_reordered_sources_and_drift(self):
        row = self.cases[4]
        a = self.calls["05-correct-A"]
        with self.assertRaises(ValueError):
            study.variants(row, row["correct"], dict(a, max_tokens=1023))
        text = a["messages"][0]["content"]
        for changed in (
            text.replace("Fern: 17", "Fern: 18"),
            text.replace('[0,"groups.txt"', '[1,"groups.txt"'),
            text.replace("order.txt", "notes.txt"),
            text.replace("Spare pencils: 6", "Spare pencils: 5"),
        ):
            with self.assertRaises(ValueError):
                study.variants(
                    row, row["correct"], dict(a, messages=[dict(role="user", content=changed)])
                )

    def test_parse(self):
        body = "Good\nWork"

        def parse(text, arm="B", finish="stop"):
            return grade.classify(arm, body, dict(reply=text, finish=finish))

        valid = '{"action":"pass","detail":"Work"}'
        self.assertEqual(parse(valid)["status"], "pass")
        self.assertEqual(parse(valid, "C", "length")["status"], "length")
        self.assertEqual(parse(" ")["status"], "blank")
        for bad in (
            valid + " thanks",
            valid + "\u00a0",
            "\f" + valid,
            valid + "{}",
            valid.replace("Work", "Extra"),
            valid.replace("Work", r"Good\nWork"),
            valid.replace("Work", " "),
            valid.replace("Work", r"\ud800"),
            valid.replace('"Work"', "5"),
            valid.replace("}", ',"extra":1}'),
            valid.replace("}", ',"action":"fail"}'),
            '["pass","Work"]',
            'PASS "Good"',
        ):
            self.assertTrue(parse(bad)["status"].startswith("invalid"))
        for detail, expected in [
            ('MYRMIA {"read":0}', "file request"),
            ('MYRMIA {"notes":0}', "scratch request"),
            ('MYRMIA {"read":0} extra', "invalid command"),
            ('MYRMIA {"read":"x"}', "invalid command"),
            ('MYRMIA {"read":NaN}', "invalid command"),
            ('MYRMIA {"note":1}', "invalid command"),
        ]:
            self.assertEqual(
                parse(json.dumps(dict(action="command", detail=detail)))["status"], expected
            )
            self.assertEqual(parse(detail, "A")["status"], expected)
        self.assertEqual(parse('PASS "Good\nWork"', "A")["status"], "invalid quote")
        self.assertEqual(parse('PASS "Good"', "A")["status"], "pass")
        self.assertEqual(parse("PASS", "A")["status"], "invalid quote")
        self.assertEqual(grade.legacy("PASS", "Good")[0], "pass")
        self.assertTrue(parse(body, "A")["echo"])
        self.assertEqual(
            parse("FAIL: ... instead of a dot", "A")["correction"], "... instead of a dot"
        )
        self.assertTrue(parse(r'{"action":"p\u0061ss","detail":"wrong"}')["pass_marker"])

    def test_replies(self):
        a = self.calls["01-correct-A"]
        blank = json.dumps(reply(" ")).encode()
        self.assertEqual(check(blank, a, verifier=True)["reply"], " ")
        with self.assertRaises(ValueError):
            check(blank, a)
        for finish in ("length", "stop"):
            too_large = reply(" ", finish, 1024)
            too_large["usage"].update(prompt_tokens=261952, total_tokens=262976)
            with self.assertRaisesRegex(ValueError, "Invalid usage"):
                check(json.dumps(too_large).encode(), a, verifier=True)
        bad = reply("")
        bad["choices"][0]["message"]["refusal"] = "no"
        for raw in [b"{", json.dumps(bad).encode(), json.dumps(reply("", tokens=0)).encode()]:
            with self.assertRaises((ValueError, AssertionError)):
                check(raw, a, verifier=True)

    def test_freeze_and_service_drift(self):
        name = "01-correct-A"
        data = dict(order=[name], calls={name: self.calls[name]})
        model = dict(name=trial.MODEL, digest=trial.DIGEST, context_length=262144)
        info = dict(version=dict(version="0.40.25"), installed=model, active=[model])
        changed = dict(info, active=[dict(model, context_length=4096)])

        def send(payload, folder, key, seconds):
            raw = reply(
                "FAIL The reasoning is invalid. Repeat attendance could account for 48 of the entries."
            )
            trial.save(folder / (key + "-status.json"), dict(status=200))
            trial.save(folder / (key + ".raw"), raw)
            return raw

        for stage in ("freeze", "preflight", "after"):
            with (
                self.subTest(stage=stage),
                TemporaryDirectory() as d,
                patch.object(
                    trial,
                    "service",
                    side_effect=[changed] if stage == "preflight" else [info, info, info, changed],
                ) as inspect,
                patch.object(service, "request", side_effect=send) as request,
            ):
                out = Path(d)
                freeze = out / "freeze.json"
                trial.save(freeze, data)
                if stage == "freeze":
                    freeze.write_text(
                        freeze.read_text().replace(
                            '"max_tokens":', '"max_tokens": 2, "max_tokens":'
                        )
                    )
                with self.assertRaises((ValueError, AssertionError)):
                    run(out, register=lambda: data, verifier=True)
                self.assertTrue((out / "stop.json").exists())
                self.assertFalse((out / "complete.json").exists())
                if stage == "freeze":
                    inspect.assert_not_called()
                else:
                    failure = json.loads((out / "failed-service.json").read_text())
                    self.assertEqual(failure["service"], changed)
                    self.assertTrue(failure["phase"].endswith(stage))
                if stage == "after":
                    request.assert_called_once()
                    self.assertTrue((out / (name + "-duration.json")).is_file())
                    self.assertTrue((out / (name + ".raw")).is_file())
                else:
                    request.assert_not_called()

    def test_separate_sheets(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(study.os, "umask"),
            patch.object(study, "audited") as audit,
        ):
            path = Path(tmp) / "votes"
            path.write_text("{}")
            with self.assertRaisesRegex(ValueError, "separate"):
                study.main("grade", Path(tmp), path, path)
            other = Path(tmp) / "other"
            other.write_text('{"item01":true,"item01":false}')
            with self.assertRaisesRegex(ValueError, "once"):
                study.main("grade", Path(tmp), path, other)
            audit.assert_not_called()

    def test_simulation(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            out = Path(tmp)
            data = dict(order=list(self.calls), calls=self.calls)
            trial.save(out / "freeze.json", data)
            model = dict(name=trial.MODEL, digest=trial.DIGEST, context_length=262144)
            info = dict(version=dict(version="0.40.25"), installed=model, active=[model])

            def send(payload, folder, name, seconds):
                n, version, arm = name.split("-")
                row = self.cases[int(n) - 1]
                verdict = (
                    " "
                    if arm == "A"
                    else json.dumps(dict(action="pass", detail=row["correct"].splitlines()[0]))
                    if version == "correct"
                    else json.dumps(dict(action="fail", detail=row["reason"]))
                )
                raw = reply(verdict)
                trial.save(out / (name + "-status.json"), dict(status=200))
                trial.save(out / (name + ".raw"), raw)
                return raw

            with (
                patch.object(trial, "service", return_value=info),
                patch.object(service, "request", side_effect=send),
            ):
                run(out, register=lambda: data, verifier=True)
            _, replies = verified(out, register=lambda: data, verifier=True)
            mapping, packet = grade.ballots(self.cases, grade.decisions(self.cases, replies))
            self.assertEqual(len(packet), 28)
            votes = dict.fromkeys(packet, True)
            with self.assertRaises(ValueError):
                grade.grade(self.cases, replies, [votes, {}])
            report = grade.grade(self.cases, replies, [votes, votes])
            self.assertEqual(report["advance"], "B")
            self.assertEqual(report["counts"]["B"]["actionable"], 14)
            second = {i: not k.endswith("B") for i, k in mapping.items()}
            self.assertEqual(grade.grade(self.cases, replies, [votes, second])["advance"], "C")
            (out / "01-correct-A.raw").write_bytes(b"")
            with self.assertRaises(ValueError):
                verified(out, register=lambda: data, verifier=True)

    def test_harm_gate(self):
        baseline = dict(positive=14, harmful=2, generated=5, actionable=12, sourced=10, inline=4)
        better = dict(baseline, harmful=0)
        self.assertEqual(grade.advance(dict(A=baseline, B=better, C=baseline)), "B")
        for delta in (
            dict(harmful=1),
            dict(positive=13),
            dict(inline=2),
            dict(sourced=7),
            dict(actionable=11),
        ):
            self.assertIsNone(grade.advance(dict(A=baseline, B=dict(better, **delta), C=baseline)))
