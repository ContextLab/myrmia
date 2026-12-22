"""Offline controls for a conditional, non-publishing fourth request."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from benchmarks import named_recheck as study
from benchmarks.named_recheck import runner, service, trial
from tests.test_name_roles import reply


class Conditional(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads((study.ROOT / "cases.json").read_bytes())
        cls.fixtures, cls.calls = study.schedule(cls.cases)

    def test_feasibility(self):
        for limit in (3, 4, 16):
            for attached in (True, False):
                prompt = (
                    "Save notice.txt with a heading and short instructions for workshop check-in. "
                )
                prompt += (
                    "Read the attached brief.txt and setup.txt."
                    if attached
                    else "Ask the team to put the badges on the table."
                )
                files = (
                    {
                        "brief.txt": "The item is badges.",
                        "setup.txt": "Place the items on the table.",
                    }
                    if attached
                    else {}
                )
                row = dict(path="notice.txt", prompt=prompt, files=files)
                body = "Workshop sign-in\nPlace the badges on the table."
                first = study.fixture(row, body, False, limit)
                self.assertEqual(first["remaining"], limit - 3)
                if limit == 3:
                    with self.assertRaises(ValueError):
                        study.build(row, body, first)
                else:
                    study.build(row, body, first)

    def test_pairs(self):
        self.assertEqual(len(self.calls), 24)
        keys = list(self.calls)
        for p, key in enumerate(keys):
            n, version = key.split("-")
            row = self.cases[int(n) - 1]
            mate = keys[(p + 12) % 24]
            self.assertEqual(mate.split("-")[0], n)
            f = self.fixtures[key]
            self.assertEqual(f["literal"], p % 4 in (0, 3))
            self.assertEqual(version == "good", (p + p // 12) % 2 == 0)
            message = self.calls[key]["messages"][0]["content"]
            original = f["steps"][2]["payload"]["messages"][0]["content"]
            self.assertEqual(message, original + study.INSTRUCTION)
            self.assertNotIn(row["error"], message)
            self.assertIn(row[version], message)
            self.assertNotIn(study.forms(row["path"], row[version])[int(f["literal"])], message)
            if row["files"]:
                changed = deepcopy(row)
                changed["files"][next(iter(row["files"]))] += " "
                with self.assertRaises(ValueError):
                    study.build(changed, row[version], f)

    def test_trigger(self):
        body = self.cases[0]["good"]
        name = self.cases[0]["path"]
        for text in study.forms(name, body):
            self.assertTrue(study.eligible(name, body, text))
            for bad in [text + " ", text + " FAIL", text[:-4], "FAIL", "NEEDS_TEST", 'PASS "the"']:
                self.assertFalse(study.eligible(name, body, bad))
            self.assertFalse(study.eligible("other.txt", body, text))
        self.assertFalse(study.eligible("response.txt", body, study.forms("response.txt", body)[0]))

    def test_verdict(self):
        body = self.cases[0]["bad"]
        valid = 'PASS "Use all 148 finished inserts"'
        self.assertEqual(study.verdict(body, valid, "stop"), "approve")
        self.assertEqual(study.verdict(body, valid, "length"), "length")
        for text in [
            "FAIL ?",
            "FAIL PASS this file",
            "FAIL MYRMIA read file",
            valid + " FAIL",
            valid + "\n",
            "NEEDS_TEST",
            "MYRMIA {}",
            'PASS "Museum map inserts"',
            'PASS "the"',
            'PASS "a"',
            'PASS "Use all 14"',
            'PASS "se all 148 finished inserts"',
            'PASS "Print 76 fresh sheets"',
        ]:
            self.assertNotIn(study.verdict(body, text, "stop"), ("approve", "pending"), text)
        self.assertEqual(study.verdict(body, "FAIL This is fine.", "stop"), "pending")

    def test_grading(self):
        frozen = dict(order=list(self.calls), cases=self.cases)
        responses = {}
        for k in self.calls:
            n, v = k.split("-")
            body = self.cases[int(n) - 1][v]
            text = "FAIL Correct the stated figure."
            if v == "good":
                text = next(
                    "PASS " + json.dumps(line)
                    for raw in body.splitlines()[1:]
                    for line in [raw, " ".join(raw.split()[:8])]
                    if study.verdict(body, "PASS " + json.dumps(line), "stop") == "approve"
                )
            responses[k] = runner.check(
                json.dumps(reply(text)).encode(), self.calls[k], verifier=True
            )

        def votes(seed):
            mapping, prompts = study.ballot(frozen, responses, seed)
            self.assertTrue(
                all(set(p) == {"prompt", "files", "draft", "review"} for p in prompts.values())
            )
            return {label: dict(fix=True, why="Synthetic vote") for label in mapping}

        grades = [votes(seed) for seed in (793, 1207)]
        report = study.score(frozen, responses, grades)
        self.assertTrue(report["advance"])
        self.assertEqual(report["fixes"], 12)
        self.assertEqual(report["reasoning"]["reported"], 0)
        for item in list(grades[0].values())[:5]:
            item["fix"] = False
        self.assertFalse(study.score(frozen, responses, grades)["advance"])
        responses["01-bad"]["reply"] = 'PASS "Use all 148 finished inserts"'
        with self.assertRaises(ValueError):
            study.score(frozen, responses, grades)
        report = study.score(frozen, responses, [votes(seed) for seed in (793, 1207)])
        self.assertFalse(report["advance"])
        self.assertEqual((report["wrong"], report["wrong_attempts"]), (1, 1))

    def test_receipt(self):
        for key, value in [
            ("index", True),
            ("index", 1),
            ("created", False),
            ("object", "chat"),
            ("id", []),
        ]:
            r = reply("PASS")
            (r["choices"][0] if key == "index" else r)[key] = value
            with self.assertRaises(ValueError):
                runner.check(json.dumps(r).encode(), self.calls["01-good"], verifier=True)

    def test_before_send(self):
        body = self.calls["01-good"]
        for issue in ("late", "wire", "input", "frozen"):
            with (
                TemporaryDirectory() as tmp,
                patch.object(runner, "snapshot"),
                patch.object(study.intent, "clean"),
                patch.object(service, "request") as send,
            ):
                out = Path(tmp)
                path = out / "fixture"
                path.write_text("ok")
                data = dict(
                    head="offline",
                    wire={
                        "first": trial.digest(service.encoded(body))
                        if issue != "wire"
                        else "changed"
                    },
                    inputs={str(path): trial.digest(path.read_bytes())},
                )
                trial.save(out / "freeze.json", data if issue != "frozen" else {})
                if issue == "input":
                    path.write_text("changed")
                deadline = runner.time.monotonic() + (29 if issue == "late" else 60)
                with self.assertRaises(ValueError):
                    runner.observe(out, "first", body, deadline, verifier=True, frozen=data)
                send.assert_not_called()
