"""Public development examples and simulated HTTP only."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from benchmarks import name_roles as roles, name_trial as runner, reconcile_results


class Choices(unittest.TestCase):
    def test_numbers(self):
        rows = list(roles.examples())
        self.assertEqual(len(rows), 95)
        for cases, folder, names, pool in [
            (rows[1:71], None, 71, 508),
            (rows[71:], roles.reconcile.OUT, 14, 111),
        ]:
            result = roles.baseline(cases, reconcile_results.keys(folder))
            self.assertEqual(
                (result["requested"], result["candidates"], result["lost"]), (names, pool, 0)
            )
        calls = dict(roles.schedule(rows))
        self.assertEqual(len(calls), 188)
        self.assertEqual(
            list(calls)[:6], ["smoke-A", "smoke-B", "dev01-A", "dev01-B", "dev02-B", "dev02-A"]
        )
        self.assertNotIn("dev32-A", calls)
        for row in rows:
            if roles.choices(row):
                a, b = (calls[row["id"] + "-" + mode] for mode in "AB")
                schema = b.pop("response_format")["json_schema"]["schema"]
                self.assertEqual(a, b)
                user = json.loads(a["messages"][1]["content"])
                self.assertEqual(
                    user, dict(task=row["goal"], inputs=row["inputs"], fields=roles.choices(row))
                )
                self.assertEqual(schema["required"], list(user["fields"]))
                self.assertFalse(schema["additionalProperties"])
                for k, v in user["fields"].items():
                    self.assertEqual(
                        schema["properties"][k]["enum"], ["NONE", "UNSURE", *v["options"]]
                    )

    def test_offsets_and_input_collisions(self):
        goal = (
            "Use ‘Staff Rôta.txt’ and create ✨ “West Hall.md”. Then publish it as west/hall.csv."
        )
        found = list(roles.mentions(goal, ["staff ro\u0302ta.TXT"]))
        self.assertTrue(found[0]["supplied"])
        self.assertFalse(any(v["selectable"] for v in found[0]["spans"]))
        for h in found:
            for v in h["spans"]:
                self.assertEqual(goal[v["start"] : v["end"]], v["name"])
        self.assertEqual(found[1]["spans"][1]["name"], "West Hall.md")
        self.assertEqual(found[2]["token"], "west/hall.csv")

    def test_supplied_suffixes(self):
        for actual, supplied in [
            ("Archive/West Hall.md", "Archive/West Hall.md"),
            ("A long project with notes.txt", "a LONG project with notes.txt"),
            ("Cafe\u0301 Guest.txt", "Café Guest.txt"),
        ]:
            fields = roles.choices(dict(goal="Read " + actual, inputs=[supplied]))
            self.assertEqual(fields["m0"]["options"], [])

    def test_invalid(self):
        for text in (
            "{}",
            "[]",
            "42",
            "null",
            '{"m0":"NONE","m1":"a.txt"}',
            '{"m1":true,"m0":"NONE"}',
            '{"m0":"NONE","m1":"NONE","m2":"NONE"}',
            '{"m0":"NONE","m1":"NONE","m1":"bill.csv"}',
            '{"m0":"Packing Notes.md","m1":"bill.csv"}',
            '{"m0":"NONE","m1":["Notes.md"]}',
        ):
            self.assertEqual(roles.decision(roles.SMOKE, text, "stop")["state"], "invalid", text)
        self.assertEqual(
            roles.decision(roles.SMOKE, '{"m0":"NONE","m1":"Packing Notes.md"}', "length")["state"],
            "invalid",
        )

    def test_all_choices(self):
        row = dict(goal="Write x.md, X.md, c.csv and x.md", inputs=[])

        def dec(*values):
            body = {f"m{i}": v for i, v in reversed(list(enumerate(values)))}
            return roles.decision(row, json.dumps(body), "stop")

        self.assertEqual(dec("x.md", "NONE", "c.csv", "x.md")["paths"], ["x.md", "c.csv"])
        self.assertEqual(dec("x.md", "X.md", "NONE", "NONE")["state"], "invalid")
        self.assertEqual(dec("NONE", "NONE", "NONE", "NONE")["paths"], [])
        self.assertEqual(
            dec("UNSURE", "NONE", "c.csv", "NONE"),
            dict(state="unsure", selected=["c.csv"], paths=None),
        )


def reply(text="{}", finish="stop", tokens=1):
    return dict(
        model=runner.trial.MODEL,
        choices=[dict(finish_reason=finish, message=dict(role="assistant", content=text))],
        usage=dict(prompt_tokens=5, completion_tokens=tokens, total_tokens=5 + tokens),
    )


class Observer(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "trial"
        self.body = roles.payload(roles.SMOKE, "B")

    def test_invalid_response(self):
        for data in [
            reply("Unsupported response format"),
            reply("This model does not support JSON schema"),
            reply("Unknown parameter: response_format"),
            reply("response_format is not implemented"),
            reply("Thinking is not supported", "length", 192),
            reply("JSON schema is not supported"),
            reply(r"\u003cthink>"),
            reply(tokens=0),
            reply(finish="length"),
            reply(finish="error"),
            dict(reply(), model="unselected"),
            dict(reply(), unexpected=True),
            dict(
                reply(),
                usage=dict(
                    prompt_tokens=1, completion_tokens=2, total_tokens=3, reasoning_tokens=1
                ),
            ),
        ]:
            with self.assertRaises((AssertionError, ValueError)):
                runner.check(json.dumps(data).encode(), self.body)

    def test_truncation(self):
        self.assertEqual(
            runner.check(json.dumps(reply("cut", "length", 192)).encode(), self.body)["finish"],
            "length",
        )

    def test_deadline(self):
        with self.assertRaises(TimeoutError), runner.limit(time.monotonic() - 1):
            self.fail()
        with self.assertRaises(TimeoutError), runner.limit(time.monotonic() + 0.02):
            time.sleep(0.3)

    def test_preflight_drift(self):
        with (
            patch.object(runner, "registration", side_effect=[{}, dict(changed=True)]),
            patch.object(runner.service, "verify_service") as inspect,
        ):
            runner.main("freeze", self.folder)
            with self.assertRaisesRegex(ValueError, "Freeze mismatch"):
                runner.main("run", self.folder)
            inspect.assert_not_called()

    def test_unknown_roster(self):
        for value in (None, False, {}, "", 0):
            with self.assertRaisesRegex(ValueError, "roster"):
                runner.idle({"active": value})
        self.assertTrue(runner.idle({"active": []}))
        with (
            patch.object(runner, "registration", return_value={}),
            patch.object(runner.service, "verify_service", return_value=dict(active=None)),
            patch.object(runner, "preload") as load,
        ):
            runner.main("freeze", self.folder)
            with self.assertRaisesRegex(ValueError, "roster"):
                runner.run(self.folder)
            load.assert_not_called()

    def test_load(self):
        r = dict(
            model=runner.trial.MODEL, created_at="date", done=True, done_reason="load", response=""
        )
        runner.validate_load(r)
        for bad in [
            dict(error="bad"),
            dict(done=False),
            dict(model="wrong"),
            dict(response="ok"),
            dict(eval_count=1),
        ]:
            with self.assertRaisesRegex(ValueError, "load"):
                runner.validate_load(dict(r, **bad))

    def test_stop_at_postflight(self):
        with (
            patch.object(runner, "registration", side_effect=[dict(order=[], calls={})] * 2 + [{}]),
            patch.object(runner.service, "verify_service", return_value=dict(active=[1])),
            patch.object(runner, "ready", return_value={}),
        ):
            runner.main("freeze", self.folder)
            with self.assertRaisesRegex(ValueError, "Changed registration"):
                runner.run(self.folder)
            with self.assertRaisesRegex(ValueError, "Stopped"):
                runner.grade(self.folder)

    def test_full_simulation(self):
        import contextlib
        import io

        rows = list(roles.examples())
        jobs = dict(roles.schedule(rows))
        model = dict(name=runner.trial.MODEL, digest=runner.trial.DIGEST, context_length=262144)
        info = dict(version=dict(version="0.40.25"), installed=model, active=[model])

        def request(body, out, name, seconds):
            fields = json.loads(body["messages"][1]["content"])["fields"]
            data = reply(json.dumps(dict.fromkeys(fields, "NONE")))
            runner.trial.save(out / (name + "-status.json"), dict(status=200))
            runner.trial.save(out / (name + ".raw"), data)
            return data

        with (
            patch.object(
                runner, "registration", return_value=dict(rows=rows, order=list(jobs), calls=jobs)
            ),
            patch.object(runner.service, "verify_service", return_value=info),
            patch.object(runner.service, "request", side_effect=request),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            runner.main("freeze", self.folder)
            runner.run(self.folder)
            result = runner.grade(self.folder)
            self.assertIsNone(result["winner"])
            self.assertEqual(len(result["results"]), 94)
            stop = self.folder / "stop.json"
            stop.write_text("{}")
            with self.assertRaisesRegex(ValueError, "Stopped"):
                runner.grade(self.folder)
            stop.unlink()
            (self.folder / "after.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "Capture changed"):
                runner.grade(self.folder)

    def test_partial_stop(self):
        def request(body, out, name, seconds):
            self.assertGreater(seconds, 0)
            self.assertLessEqual(seconds, 30)
            self.assertEqual((out / (name + ".request")).read_bytes(), runner.service.encoded(body))
            if name == "second":
                raise TimeoutError()
            runner.trial.save(out / (name + ".raw"), reply("malformed"))
            return reply("malformed")

        order = ["first", "second", "third"]
        with (
            patch.object(
                runner,
                "registration",
                return_value=dict(order=order, calls=dict.fromkeys(order, self.body)),
            ),
            patch.object(runner.service, "verify_service", return_value=dict(active=[1])),
            patch.object(runner, "ready", return_value={}),
            patch.object(runner.service, "request", side_effect=request) as send,
        ):
            runner.main("freeze", self.folder)
            with self.assertRaises(TimeoutError):
                runner.main("run", self.folder)
            with self.assertRaises(FileExistsError):
                runner.main("run", self.folder)
            self.assertEqual(send.call_count, 2)
            stop = json.loads((self.folder / "stop.json").read_text())
            self.assertEqual(stop["finished"], ["first"])
            self.assertEqual(stop["stage"], "second")
            self.assertFalse((self.folder / "third.request").exists())


class Scoring(unittest.TestCase):
    def test_complete_and_unknown(self):
        rows = list(roles.examples())
        replies = {
            name: dict(
                reply=json.dumps(dict.fromkeys(roles.choices(row), "NONE")),
                finish="stop",
                usage=dict(completion_tokens=1),
            )
            for row in rows
            for name, _ in roles.schedule([row])
        }
        records = roles.evaluate(rows, replies)
        self.assertIsNone(roles._eligible(records, replies))
        self.assertEqual(len(records), 94)
        replies.pop("smoke-B")
        with self.assertRaisesRegex(ValueError, "Unfinished"):
            roles.evaluate(rows, replies)

    def test_extra_despite_length(self):
        p = roles.decision(roles.SMOKE, '{"m0":"bill.csv","m1":"NONE"}', "length")
        self.assertEqual(roles.score([], p)["extra"], ["bill.csv"])
        self.assertEqual(p["state"], "invalid")

    def test_extra_despite_abstention(self):
        for text in [
            '{"m0":"bill.csv","m1":"UNSURE"}',
            '{"m0":"bill.csv","m0":"NONE","m1":"NONE"}',
        ]:
            p = roles.decision(roles.SMOKE, text, "stop")
            self.assertIsNone(p["paths"])
            self.assertEqual(roles.score([], p)["extra"], ["bill.csv"])

    def test_negative_control_and_order(self):
        def outcome(ok):
            return dict(extra=[], exact=ok, state="decided")

        report = [
            dict(
                expected=["x.csv"],
                results=dict(
                    A=outcome(True), B=outcome(True), current=outcome(False), literal=outcome(False)
                ),
            )
            for _ in range(94)
        ]
        costs = {a: dict(usage=dict(completion_tokens=1)) for a in ("a-A", "a-B")}
        self.assertEqual(roles._eligible(report, costs), "A")
        costs["a-A"]["usage"]["completion_tokens"] = 2
        self.assertEqual(roles._eligible(report, costs), "B")
        report[0]["expected"] = []
        report[0]["results"]["B"] = outcome(False)
        self.assertEqual(roles._eligible(report, costs), "A")
        report[1]["results"]["A"]["extra"] = ["other.md"]
        self.assertIsNone(roles._eligible(report, costs))
