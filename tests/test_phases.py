"""Frozen chronological controls and transport boundary for call timing."""

import tempfile
import unittest
from contextlib import nullcontext
from unittest.mock import patch

from myrmia import Client, phases
from tests.test_models import reply


def response(text="June", cached=0, model="local"):
    return dict(
        reply(text),
        model=model,
        timings=dict(
            prompt_ms=10, prompt_n=128 - cached, predicted_ms=30, predicted_n=20, secret="omit"
        ),
        usage=dict(
            prompt_tokens=128,
            completion_tokens=20,
            prompt_tokens_details=dict(cached_tokens=cached),
        ),
    )


class ClockTests(unittest.TestCase):
    def test_holdout(self):
        samples = [(256, 1.0, 20, 2.0, 0.1), (300, 1.2, 30, 3.0, 0.1), (400, 1.6, 40, 4.0, 0.1)]
        self.assertIsNone(phases.forecast(samples[:2], 350, 50, 10))
        prediction = phases.forecast(samples, 350, 50, 10)
        self.assertAlmostEqual(prediction["prompt_s"], 1.4)
        self.assertAlmostEqual(prediction["generation_s"], 3.0)
        self.assertAlmostEqual(prediction["total_s"], 4.5)
        self.assertGreater(prediction["conservative_s"], 4.5)
        self.assertEqual(phases.forecast(samples, 350, 10, 10)["generation_s"], 1.0)

    def test_measurement(self):
        d = response(cached=12)
        actual = phases.measure(d, 0.05)
        self.assertEqual(actual["prompt_tokens"], 116)
        self.assertNotIn("secret", actual)
        for field, value in [
            ("prompt_n", 128),
            ("prompt_n", True),
            ("predicted_n", 19),
            ("prompt_ms", float("inf")),
            ("predicted_ms", -1),
            ("prompt_ms", 10**400),
        ]:
            with self.subTest(field=field):
                self.assertIsNone(
                    phases.measure(dict(d, timings=dict(d["timings"], **{field: value})), 0.05)
                )
        self.assertIsNone(phases.measure(d, 0.001))
        for parent, field in (("timings", "cache_n"), ("usage", "total_tokens")):
            d[parent][field] = 5
            self.assertIsNone(phases.measure(d, 0.05))
            del d[parent][field]
        d["usage"].pop("prompt_tokens_details")
        self.assertIsNone(phases.measure(d, 0.05))

    def test_chronological_sends(self):
        import time

        with tempfile.TemporaryDirectory() as tmp, Client(tmp) as client:
            wid = client.add_worker("local", endpoint="http://127.0.0.1:18623/v1")

            def answer(*args, **kwargs):
                time.sleep(0.043)
                return response('PASS "June"' if "acceptance checker" in str(args) else "June")

            with (
                patch.object(client._store, "transport_slot", return_value=nullcontext()),
                patch("myrmia.documents._get_json", return_value={}),
                patch("myrmia.workers.openai_compat._post_json", side_effect=answer),
            ):
                for i in range(4):
                    run = client.submit_prompt(
                        f"Report month {i}.", worker=wid, plan=False, max_calls=2
                    ).wait(5)
                    self.assertEqual(run.status, "completed", run.snapshot()["run"])
                    events = run.submission_trace()["events"]
                    sends = [e["data"] for e in events if e["kind"] == "send"]
                    self.assertEqual(len(sends), 2)
                    for send in sends:
                        clock = send["phase_forecast"]
                        self.assertEqual(clock["count"], i)
                        self.assertEqual("total_s" in clock, i == 3)
                    for e in events:
                        if e["kind"] == "receive":
                            self.assertEqual(e["data"]["phases"]["generated_tokens"], 20)

    def test_warnings_do_not_control_sends(self):
        import time

        with tempfile.TemporaryDirectory() as tmp, Client(tmp) as client:
            wid = client.add_worker("local", endpoint="http://127.0.0.1:18623/v1")

            def answer(*args, **kwargs):
                time.sleep(0.043)
                # A slow synthetic decode makes the full cap too long even with
                # ample wall time for both mock calls.
                data = response('PASS "June"' if "acceptance checker" in str(args) else "June")
                data["timings"]["predicted_n"] = data["usage"]["completion_tokens"] = 1
                return data

            original = phases.Observer.start
            before = {}

            def capture(observer, send):
                before[send["call"]] = send["timeout_s"]
                original(observer, send)

            def observed():
                run = client.submit_prompt(
                    "Name month 6.", worker=wid, plan=False, max_calls=2, deadline=20
                ).wait(5)
                self.assertEqual(run.status, "completed", run.snapshot()["run"])
                self.assertEqual(run.snapshot()["run"]["budget_charged"], 0)
                events = run.submission_trace()["events"]
                sends = [e["data"] for e in events if e["kind"] == "send"]
                self.assertEqual(len(sends), 2)
                return sends

            with (
                patch.object(phases.Observer, "start", capture),
                patch.object(client._store, "transport_slot", return_value=nullcontext()),
                patch("myrmia.documents._get_json", return_value={}),
                patch("myrmia.workers.openai_compat._post_json", side_effect=answer),
            ):
                for _ in range(4):
                    observed()
                on = observed()
                with patch("myrmia.phases.local", return_value=None):
                    off = observed()
                for a, b in zip(on, off):
                    self.assertTrue(a["phase_forecast"]["length"]["cap_exceeds"])
                    self.assertNotIn("phase_forecast", b)
                    self.assertEqual(a["payload"], b["payload"])
                    self.assertEqual(a["timeout_s"], before[a["call"]])

    def test_timeout_cache_restart_and_identity(self):
        import time

        model = "Qwen4-local.gguf"
        with tempfile.TemporaryDirectory() as d:

            def ask(client, worker, first):
                def dispatch(*args, **kwargs):
                    time.sleep(0.043)
                    if "acceptance checker" in str(args):
                        return response('PASS "June"', model=model)
                    if isinstance(first, Exception):
                        raise first
                    return first

                with (
                    patch.object(client._store, "transport_slot", return_value=nullcontext()),
                    patch("myrmia.documents._get_json", return_value={}),
                    patch("myrmia.workers.openai_compat._post_json", side_effect=dispatch),
                ):
                    run = client.submit_prompt(
                        "Report month 3.", worker=worker, plan=False, max_calls=2, deadline=100
                    ).wait(5)
                events = run.submission_trace()["events"]
                send = next(e["data"] for e in events if e["kind"] == "send")
                window = next(e["data"]["seconds"] for e in events if e["kind"] == "allowance")
                self.assertAlmostEqual(window, send["timeout_s"], delta=0.2)
                return send["phase_forecast"], run.status

            with Client(d) as client:
                worker = client.add_worker(model, endpoint="http://127.0.0.1:18623/v1")
                self.assertEqual(ask(client, worker, TimeoutError("cancelled"))[1], "failed")
                for item in (
                    response(cached=1, model=model),
                    response(model="other"),
                    dict(response(model=model), timings=False),
                ):
                    clock, status = ask(client, worker, item)
                    self.assertEqual(status, "completed")
                    self.assertEqual(clock["count"], 0)
                    self.assertEqual(clock["timeout_count"], 1)
                for i in range(3):
                    self.assertEqual(ask(client, worker, response(model=model))[0]["count"], i)
            with Client(d) as client:
                clock, _ = ask(client, worker, response(model=model))
                self.assertEqual(clock["count"], 3)
                self.assertFalse(clock["enforced"])
                self.assertEqual(clock["length"]["past_over"], 0)
                self.assertNotIn("tail_tokens", clock["length"])
                clock, status = ask(client, worker, response(model=model))
                self.assertEqual(status, "completed")
                self.assertEqual(clock["length"]["tail_tokens"], 20)
                self.assertEqual(clock["timeout_count"], 1)
                self.assertEqual(clock["shortfall_s"], 0)
                client.configure_worker(worker, reasoning=8192)
                self.assertEqual(ask(client, worker, response(model=model))[0]["count"], 0)
