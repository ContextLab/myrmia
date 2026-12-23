"""Synthetic observations only. Never load any actual papers or evaluator."""

import json
from unittest.mock import patch
import unittest

from benchmarks import short_observe as obs
from benchmarks import short_papers as study
from tests.test_models import reply


def message(text):
    data = reply(text)
    data["choices"][0]["message"]["role"] = "assistant"
    return dict(
        data,
        model=obs.trial.MODEL,
        usage=dict(prompt_tokens=42, completion_tokens=23, total_tokens=65),
    )


class Ordinary(unittest.TestCase):
    def capture(self, flag=None, index=1):
        plan = dict(
            title="Report", instructions="Check the total.", check="Verify amounts.", subtasks=[]
        )
        answer = json.dumps(dict(answer="five", evidence=["E1"]))
        metadata = dict(models=[dict(name=obs.trial.MODEL, context_length=262144)])
        replies = [
            message(json.dumps(plan)),
            message(answer),
            message("PASS " + json.dumps(answer)),
        ]
        if flag:
            replies[index]["choices"][0]["message"][flag] = True
        with (
            patch.object(obs.Client, "discover", return_value=[obs.trial.MODEL]),
            patch("myrmia.documents._get_json", return_value=metadata),
            patch("myrmia.workers.openai_compat._get_json", return_value=metadata),
            patch(
                "myrmia.workers.openai_compat._post_json",
                side_effect=replies,
            ) as send,
        ):
            out = obs.ordinary(obs.SMOKE)
        self.assertEqual(out["calls"], send.call_count)
        if flag == "refusal" and index == 1:
            self.assertEqual(out["error"], "PromptError")
            self.assertIn("provider refused", out["trace"]["run"]["error"])
            self.assertIsNone(out["returned"])
            self.assertEqual(out["delivered"], [])
            self.assertEqual(out["calls"], 2)
            self.assertEqual(out["generated"], 46)
        else:
            self.assertEqual(out["returned"], answer)
            self.assertEqual(out["delivered"], [answer])
            self.assertEqual(out["generated"], 69)
        self.assertIsNone(out["reasoning"])

        return out

    def test_prompt(self):
        out = self.capture()
        self.assertEqual(out["answer"], out["returned"])

    def test_flagged_completion(self):
        for key in ("error", "refusal", "truncated", "function_call"):
            self.assertIsNone(self.capture(key)["answer"])
        recovered = self.capture("truncated", index=0)
        self.assertEqual(recovered["answer"], recovered["returned"])

    def test_screen(self):
        for marker in ("<think>", r"\u003cthink>", "</analysis>"):
            with self.assertRaises(ValueError):
                obs.screen({"events": [{"content": marker}]})

    def test_pair(self):
        self.assertEqual(study.paired([1, 1]), dict(difference=1, interval=[1, 1]))

    def test_direct(self):
        text = '{"answer":"five","evidence":["E1"]}'
        response = message(text)
        response["choices"][0]["message"].update(role="assistant")
        with patch.object(obs.compat, "_post_json", return_value=response) as post:
            out = obs.direct(obs.SMOKE)
            self.assertEqual(out["answer"], text)
            self.assertEqual(out["payload"]["messages"], [dict(role="user", content=obs.SMOKE)])
            self.assertEqual(out["payload"]["max_tokens"], 4096)
            self.assertEqual(post.call_count, 1)
            response["choices"][0].update(finish_reason="length")
            self.assertIsNone(obs.direct(obs.SMOKE)["answer"])
            self.assertEqual(post.call_count, 2)
            response["choices"][0]["message"].update(content="<think>")
            with self.assertRaises(ValueError):
                obs.direct(obs.SMOKE)

    def test_stop(self):
        for value in ([{"type": "reasoning", "text": "sentinel"}], "<think>sentinel</think>"):
            with patch.object(obs.compat, "_post_json", return_value=message(value)) as send:
                wire = obs.Wire()
                for i in range(2):
                    with self.assertRaises(ValueError):
                        obs.direct(obs.SMOKE, wire)
                self.assertEqual(send.call_count, 1)
                self.assertNotIn("sentinel", str(wire.calls))

    def test_first_invalid_client_reply(self):
        for kind in ("structured", "inline", "separate", "count"):
            response = message("content")
            msg = response["choices"][0]["message"]
            if kind == "structured":
                msg.update(content=[{"type": "reasoning", "text": "sentinel"}])
            elif kind == "inline":
                msg.update(content="<think>sentinel")
            elif kind == "separate":
                msg.update(reasoning="sentinel")
            else:
                response["usage"].update(reasoning_tokens=7)
            metadata = dict(models=[dict(name=obs.trial.MODEL, context_length=262144)])
            with (
                self.subTest(kind=kind),
                patch.object(obs.Client, "discover", return_value=[obs.trial.MODEL]),
                patch("myrmia.documents._get_json", return_value=metadata),
                patch("myrmia.workers.openai_compat._get_json", return_value=metadata),
                patch.object(obs.compat, "_post_json", return_value=response) as send,
            ):
                wire = obs.Wire()
                with self.assertRaises(AssertionError):
                    obs.ordinary(obs.SMOKE, wire)
                self.assertEqual(send.call_count, 1)
                self.assertNotIn("sentinel", str(wire.calls))

    def test_planning_without_run(self):
        data = message("")
        data["choices"][0]["finish_reason"] = "content_filter"
        metadata = dict(models=[dict(name=obs.trial.MODEL, context_length=262144)])
        with (
            patch.object(obs.Client, "discover", return_value=[obs.trial.MODEL]),
            patch("myrmia.documents._get_json", return_value=metadata),
            patch("myrmia.workers.openai_compat._get_json", return_value=metadata),
            patch.object(obs.compat, "_post_json", return_value=data) as send,
        ):
            out = obs.ordinary(obs.SMOKE)
        self.assertEqual(out["calls"], send.call_count)
        self.assertIsNone(out["answer"])
        self.assertIsNone(out["trace"]["run"])
        self.assertEqual(out["calls"], 1)

    def test_wire_usage_and_flags(self):
        for updates in [
            dict(prompt_tokens=-3, total_tokens=20),
            dict(prompt_tokens_details={"cached_tokens": 500}),
            dict(completion_tokens=True, total_tokens=43),
        ]:
            data = message("Answer")
            data["usage"].update(updates)
            with (
                self.subTest(updates=updates),
                patch.object(obs.compat, "_post_json", return_value=data),
                self.assertRaises(AssertionError),
            ):
                obs.direct(obs.SMOKE)
        data = message("Answer")
        data.update(truncated=True)
        with patch.object(obs.compat, "_post_json", return_value=data):
            output = obs.direct(obs.SMOKE)
            self.assertIsNone(output["answer"])
            self.assertEqual(output["flags"], [["truncated"]])

    def test_denominators(self):
        def row(ok):
            score = dict(answer=int(ok), evidence=int(ok), missing=int(not ok))
            return dict(
                delivered=ok,
                malformed=False,
                status="captured" if ok else "unattempted",
                text=score,
                full=score,
                **(
                    dict(
                        calls=2,
                        input=30,
                        generated=20,
                        cached=0,
                        reasoning=None,
                        seconds=3.0,
                        usd=0,
                    )
                    if ok
                    else {}
                ),
            )

        data = [
            dict(client=row(True), direct=row(False)),
            dict(client=row(False), direct=row(False)),
        ]
        result = study.summary(data)
        client = result["arms"]["client"]
        self.assertEqual(client["all_assigned"]["answer"], 0.5)
        self.assertEqual(client["attempted"]["answer"], 1)
        self.assertEqual(client["usage"]["calls"], 2)
        self.assertIsNone(client["usage"]["reasoning"])
        self.assertIsNone(result["arms"]["direct"]["usage"]["calls"])
        self.assertEqual(result["client_minus_direct"]["text_evidence"]["difference"], 0.5)

    def test_failed_postflight(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path

        with (
            TemporaryDirectory() as name,
            patch.object(obs, "ready", side_effect=[{}, ValueError()]),
            patch.object(obs.compat, "_post_json", return_value=message("Test")),
        ):
            folder = Path(name) / "direct"
            with self.assertRaises(ValueError):
                obs.sample(folder, study.DIRECT, obs.SMOKE)
            self.assertFalse((folder / "capture.json").exists())
            self.assertEqual(json.loads((folder / "pending.json").read_bytes())["reply"], "Test")
            self.assertEqual(
                json.loads((folder / "stop.json").read_bytes())["known"],
                [dict(input=42, generated=23)],
            )
