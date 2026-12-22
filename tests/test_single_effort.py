"""Offline conditional checks. No live calls or preexisting captures."""

from collections import Counter
import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from benchmarks import single_effort as study
from benchmarks.single_effort import service, runner, trial


def message():
    return dict(
        model=trial.MODEL,
        choices=[
            dict(
                index=0,
                finish_reason="stop",
                message=dict(
                    role="assistant",
                    content='PASS "first complete line"',
                    reasoning="private fixture",
                ),
            )
        ],
        usage=dict(prompt_tokens=20, completion_tokens=10, total_tokens=30),
    )


def validate(raw, effort="medium"):
    return study.validate(
        service.encoded(raw), dict(max_tokens=4096, reasoning_effort=effort), verifier=True
    )


class SingleEffort(unittest.TestCase):
    def test_strict_public_receipt(self):
        reply = validate(message())
        self.assertNotIn("private", json.dumps(reply))
        self.assertTrue(reply["reasoning"]["nonempty"])
        raw = message()
        raw["usage"].update(reasoning_tokens=6)
        self.assertEqual(validate(raw)["reasoning"]["reported"], 6)
        raw["usage"].update(completion_tokens_details=dict(reasoning_tokens=5))
        with self.assertRaises(ValueError):
            validate(raw)
        for change in [
            dict(reasoning=""),
            dict(role="user"),
            dict(refusal="no"),
            dict(content="<think>private"),
            dict(function_call={}),
            dict(reasoning_tokens=2),
            dict(reasoning=True),
        ]:
            raw = message()
            raw["choices"][0]["message"].update(change)
            with self.assertRaises((ValueError, AssertionError)):
                validate(raw)
        with self.assertRaises(AssertionError):
            validate(message(), "none")
        raw = message()
        raw["choices"][0]["message"].pop("reasoning")
        with self.assertRaises(ValueError):
            validate(raw)
        self.assertFalse(validate(raw, "none")["reasoning"]["nonempty"])

    def test_full_reasoning_cap(self):
        raw = message()
        raw["usage"].update(reasoning_tokens=4096, completion_tokens=4096, total_tokens=4116)
        raw["choices"][0]["finish_reason"] = "length"
        with self.assertRaises(ValueError):
            validate(raw)
        raw["choices"][0]["message"]["content"] = ""
        self.assertEqual(validate(raw)["reasoning"]["reported"], 4096)
        raw["choices"][0]["finish_reason"] = "stop"
        with self.assertRaises(ValueError):
            validate(raw)

    def test_conditions_and_gate(self):
        cases = runner.load(study.ROOT / "cases.json")
        _, calls = study.schedule(cases)
        self.assertEqual(len(calls), 96)
        for q in ("good", "bad"):
            seq = [k[-1] for k in calls if q in k]
            for i in range(4):
                self.assertEqual(Counter(seq[i::4]), dict.fromkeys("ABCD", 3))
            self.assertEqual(len({tuple(seq[i : i + 2]) for i in range(47) if i % 4 != 3}), 12)
        self.assertEqual(len({k[:2] for k in list(calls)[:48]}), 12)
        replies = {}
        for k, body in calls.items():
            n, q, arm = k.split("-")
            draft = cases[int(n) - 1][q]
            self.assertEqual(body["max_tokens"], 4096)
            if arm in "BD":
                other = calls[k[:-1] + ("A" if arm == "B" else "C")]
                self.assertEqual(body, dict(other, reasoning_effort="medium"))
            positive = q == "good" and arm != "A"
            replies[k] = dict(
                finish="stop",
                elapsed=1,
                reply="PASS " + json.dumps(draft.splitlines()[1])
                if positive
                else "FAIL incorrect line",
            )

        def grade():
            votes = []
            for seed in study.SEEDS:
                mapping, packet = study.ballot(cases, replies, seed)
                reversed_input = dict(reversed(list(replies.items())))
                self.assertEqual((mapping, packet), study.ballot(cases, reversed_input, seed))
                if votes:
                    self.assertTrue(set(mapping).isdisjoint(votes[0]))
                self.assertTrue(
                    all(set(v) == {"prompt", "files", "draft", "review"} for v in packet.values())
                )
                votes.append({k: dict(useful=True, reason="fixture") for k in mapping})
            return study.score(cases, replies, votes)

        self.assertTrue(study.attempted(dict(reply=' PASS "wrong"')))
        self.assertFalse(study.attempted(dict(reply="passive")))
        self.assertEqual(grade()["advance"], "C")
        for arm in "BCD":
            replies["01-bad-" + arm]["reply"] = "PASS " + json.dumps(
                cases[0]["bad"].splitlines()[1]
            )
        self.assertIsNone(grade()["advance"])

    def test_private_transport_and_replay(self):
        model = dict(name=trial.MODEL, digest=trial.DIGEST, context_length=262144)
        info = dict(version=dict(version="0.40.25"), installed=model, active=[model])
        payload = dict(reasoning_effort="medium", max_tokens=4096)
        keys = [
            f"{i:02}-{q}-{arm}" for i in range(1, 13) for q in ("good", "bad") for arm in "ABCD"
        ]
        freeze = dict(
            order=keys,
            calls=dict.fromkeys(keys, payload),
            head="fixture",
            inputs={},
            seconds=study.BATCH,
            wire=dict.fromkeys(keys, trial.digest(service.encoded(payload))),
        )

        def request(body, out, name, seconds):
            raw = message()
            trial.save(out / (name + "-status.json"), dict(status=200))
            trial.save(out / (name + ".raw"), raw)
            return raw

        settings = dict(register=lambda: freeze, verifier=True, validator=study.validate)
        with (
            TemporaryDirectory() as tmp,
            patch.object(trial, "service", return_value=info),
            patch.object(service, "request", request),
            patch.object(study, "registration", return_value=freeze),
            patch.object(study.intent, "clean") as clean,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            out = Path(tmp)
            trial.save(out / "freeze.json", freeze)
            runner.run(out, **settings)
            self.assertEqual(clean.call_count, 96)
            _, results = study.verified(out)
            for k, reply in results.items():
                elapsed = runner.load(out / (k + "-duration.json"))["elapsed"]
                self.assertEqual(reply, dict(validate(message()), elapsed=elapsed))
            score = study.score(runner.load(study.ROOT / "cases.json"), results, [{}, {}])
            self.assertIsNone(score["advance"])
            with self.assertRaises(AssertionError):
                runner.verified(out, register=lambda: freeze, verifier=True)
            with self.assertRaises(FileExistsError):
                runner.run(out, **settings)
