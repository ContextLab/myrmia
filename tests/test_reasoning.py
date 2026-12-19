import json
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client
from myrmia.usage import summarize
from myrmia.workers.openai_compat import _generation
from tests.test_models import reply


class Reasoning(unittest.TestCase):
    def test_fit(self):
        payload = {}
        for room, thinking in ((8192, 2048), (1400, 368), (1025, 0), (800, 0)):
            target = _generation(payload, "max_tokens", 1024, room, "high", "verify")
            self.assertEqual(target["response_target"], min(1024, room))
            self.assertEqual(payload.get("thinking_budget_tokens", 0), thinking)
            self.assertEqual(payload["reasoning_effort"], "high" if thinking else "none")
            self.assertLessEqual(payload["max_tokens"], room)

    def test_power_and_local_usage(self):
        model = "/path/Qwen4-35B-A3B-Q4_K_M.gguf"
        endpoint = "http://127.0.0.1:18712/v1"
        props = dict(model_alias=model, default_generation_settings=dict(n_ctx=32768))

        def response(content):
            msg = reply(content)
            msg.update(model=model, usage=dict(prompt_tokens=11, completion_tokens=9))
            msg["choices"][0]["message"]["reasoning_content"] = "PRIVATE SENTINEL"
            return msg

        with tempfile.TemporaryDirectory() as tmp:
            with Client(tmp) as client:
                worker = client.add_worker(model, endpoint=endpoint, reasoning="high")
                with self.assertRaises(ValueError):
                    client.configure_worker(worker, reasoning="maximum")
                with self.assertRaises(ValueError):
                    client.add_worker("other", reasoning="medium")
            with (
                Client(tmp) as client,
                patch("myrmia.documents._get_json", return_value=props),
                patch(
                    "myrmia.workers.openai_compat._post_json",
                    side_effect=[
                        response("14"),
                        response("PASS"),
                        response("14"),
                        response("PASS"),
                    ],
                ) as post,
            ):
                for level in ("high", "none"):
                    self.assertEqual(
                        client.ask("What is seven plus seven?", worker=worker, plan=False), "14"
                    )
                    key = client.submissions()[0]["id"]
                    self.assertNotIn("PRIVATE SENTINEL", json.dumps(client.trace(key)))
                    report = client.usage(key)
                    self.assertEqual(
                        [r["generation"]["response_target"] for r in report["calls"]], [4096, 1024]
                    )
                    self.assertEqual(report["calls"][0]["generation"]["setting"], level)
                    self.assertEqual(report["generated_tokens"], 18)
                    self.assertEqual(report["estimated_usd"], 0)
                    self.assertIsNone(report["reasoning_tokens"])
                    self.assertIsNone(report["visible_estimate"])
                    self.assertEqual(report["service_samples"], 2)
                    with (
                        patch("myrmia.usage._get_json", return_value=props),
                        patch(
                            "myrmia.usage._post_json", return_value=dict(tokens=[11, 12])
                        ) as count,
                    ):
                        summary = client.usage(key, retokenize=True)
                        self.assertEqual(summary["visible_estimate"], 4)
                        self.assertEqual(summary["remainder_estimate"], 14)
                        self.assertEqual(
                            [c.args[1]["content"] for c in count.call_args_list], ["14", "PASS"]
                        )
                    client.configure_worker(worker, reasoning="none")
                self.assertEqual(
                    [c.args[1]["max_tokens"] for c in post.call_args_list], [6152, 3080, 4096, 1024]
                )

    def test_billing(self):
        def event(kind, id, **data):
            return dict(kind=kind, submission="s", data=dict(call=id, **data))

        def send(id, provider):
            return event("send", id, provider=provider, role=dict(model="M", kind="draft"))

        rates = {
            ("openai", "M"): dict(input=3, cached=1, output=10, reasoning=8),
            ("anthropic", "M"): dict(input=2, cached=1, cache_write=4, output=5),
        }
        events = [
            send(1, "openai"),
            event(
                "receive",
                1,
                identity="match",
                usage=dict(
                    prompt_tokens=100,
                    prompt_tokens_details=dict(cached_tokens=20),
                    completion_tokens=60,
                    completion_tokens_details=dict(reasoning_tokens=45),
                ),
            ),
            send(2, "anthropic"),
            event(
                "receive",
                2,
                identity="match",
                usage=dict(
                    input_tokens=10,
                    cache_read_input_tokens=4,
                    cache_creation_input_tokens=6,
                    output_tokens=15,
                ),
            ),
            send(3, "openai"),
            event("not_sent", 3),
        ]
        report = summarize(events, rates=rates)
        self.assertEqual(report["estimated_usd"], (260 + 360 + 150 + 20 + 4 + 24 + 75) / 1e6)
        self.assertEqual(report["calls"][0]["other_generated_tokens"], 15)
        self.assertEqual(report["input_tokens"], 120)
        self.assertEqual(report["generated_tokens"], 75)
        self.assertIsNone(report["reasoning_tokens"])
        self.assertIsNone(summarize(events)["estimated_usd"])
        timeout = summarize(events + [send(4, "openai")], rates=rates)
        self.assertIsNone(timeout["estimated_usd"])
        self.assertEqual(timeout["unpriced_calls"], 1)
        self.assertEqual(timeout["priced_subtotal_usd"], report["estimated_usd"])

    def test_legacy_classifier_and_unpriced_mismatch(self):
        events = []
        for key, n in (("draft", 1), ("run", 2)):
            events.extend(
                [
                    dict(
                        kind="send",
                        submission=key,
                        data=dict(
                            role=dict(kind="classifier"), call="classifier", payload=dict(model="J")
                        ),
                    ),
                    dict(kind="receive", submission=key, data=dict(call="classifier", tokens=n)),
                    dict(kind="service", submission=key, data=dict(call="classifier", elapsed_s=1)),
                ]
            )
        events.append(dict(kind="not_sent", submission="draft", data=dict(call="classifier")))
        report = summarize(events)
        self.assertEqual(report["service_samples"], 1)
        self.assertEqual(report["generated_tokens"], 2)
        self.assertEqual(report["calls"][0]["model"], "J")
        self.assertIsNone(report["input_tokens"])
        events[3]["data"].update(role=dict(kind="solve", model="M"), provider="openai")
        events[4]["data"].update(
            usage=dict(prompt_tokens=3, completion_tokens=2), identity="missing"
        )
        self.assertIsNone(
            summarize(events, rates={("openai", "M"): dict(input=1, output=2)})["estimated_usd"]
        )

    def test_reject_unparsed_private_content(self):
        model = "/path/Qwen4-35B-A3B-Q4_K_M.gguf"
        with (
            tempfile.TemporaryDirectory() as tmp,
            Client(tmp) as client,
            patch(
                "myrmia.workers.openai_compat._post_json",
                return_value=reply("<think>PRIVATE_SENTINEL</think>42"),
            ),
        ):
            worker = client.add_worker(
                model, endpoint="http://127.0.0.1:18712/v1", reasoning="high"
            )
            run = client.submit_prompt(
                "Return six times seven", worker=worker, plan=False, max_calls=2
            ).wait(5)
            self.assertEqual(run.status, "failed")
            self.assertNotIn("PRIVATE_SENTINEL", json.dumps(run.submission_trace()))

    def test_private_tokens_do_not_consume_next_turn(self):
        from myrmia.workers import WorkerRequest, OpenAICompatWorker

        worker = OpenAICompatWorker(
            "local", endpoint="http://127.0.0.1:18712/v1", model="Qwen4-35B.gguf"
        )
        tool = dict(
            id="write",
            type="function",
            function=dict(
                name="write_file", arguments=json.dumps(dict(path="main.py", content="print(42)"))
            ),
        )
        first = reply(None, "tool_calls", [tool])
        first["choices"][0]["message"]["reasoning_content"] = " example" * 1500
        with (
            tempfile.TemporaryDirectory() as workspace,
            patch(
                "myrmia.workers.openai_compat._post_json", side_effect=[first, reply("done")]
            ) as post,
        ):
            result = worker.run(
                WorkerRequest(
                    "Write main.py",
                    workspace=workspace,
                    max_output_tokens=4096,
                    meta=dict(
                        use_tools=True,
                        submission_role="solve",
                        reasoning="high",
                        project_window=12288,
                    ),
                )
            )
            self.assertTrue(result.ok, result.error)
            self.assertEqual(post.call_count, 2)
            next_turn = post.call_args.args[1]
            self.assertNotIn("reasoning_content", json.dumps(next_turn))
            self.assertEqual(next_turn["max_tokens"], 6152)

    def test_custom_remote_worker_is_never_assumed_free(self):
        events = [
            dict(
                submission="s",
                kind="selected",
                data=dict(endpoint="https://example.org/v1", model="M", est_cost_per_call=0.2),
            ),
            dict(
                submission="s",
                kind="send",
                data=dict(call="1", role=dict(kind="solve", model="M"), provider="local"),
            ),
            dict(
                submission="s",
                kind="receive",
                data=dict(
                    call="1", identity="match", usage=dict(prompt_tokens=50, completion_tokens=10)
                ),
            ),
        ]
        self.assertIsNone(summarize(events)["estimated_usd"])
        self.assertEqual(
            summarize(events, rates={("custom", "M"): dict(input=2, output=5)})["estimated_usd"],
            0.00015,
        )

        events[0]["data"].update(endpoint=None, est_cost_per_call=0)
        local = summarize(events, rates={("custom", "M"): dict(input=2, output=5)})
        self.assertEqual(local["estimated_usd"], 0)
        self.assertEqual(local["calls"][0]["provider"], "local")

    def test_implicit_endpoint_uses_same_generation_settings(self):
        from myrmia.resources import DEFAULT_ENDPOINT

        model = "Qwen4-35B.gguf"
        with tempfile.TemporaryDirectory() as tmp, Client(tmp) as client:
            client._store.upsert_worker(
                "implicit", "openai", "implicit", model=model, est_cost_per_call=0
            )
            client.configure_worker("implicit", reasoning="low")
            from myrmia.documents import active_window

            with patch(
                "myrmia.documents._get_json",
                return_value=dict(
                    models=[
                        dict(key=model, loaded_instances=[dict(config=dict(context_length=32768))])
                    ]
                ),
            ):
                self.assertEqual(active_window(client._store.get_worker("implicit")), 32768)
                with patch(
                    "myrmia.workers.openai_compat._post_json",
                    side_effect=[reply("14"), reply("PASS")],
                ) as send:
                    self.assertEqual(
                        client.ask("Return twice seven.", worker="implicit", plan=False), "14"
                    )
                    self.assertEqual(send.call_args_list[0].args[1]["thinking_budget_tokens"], 256)
            self.assertEqual(client._store.get_worker("implicit")["reasoning"], "low")
            events = [
                dict(
                    submission="s",
                    kind="selected",
                    data=dict(endpoint=None, model=model, est_cost_per_call=0),
                ),
                dict(
                    submission="s",
                    kind="send",
                    data=dict(call="1", role=dict(kind="solve", model=model), provider="local"),
                ),
                dict(
                    submission="s",
                    kind="receive",
                    data=dict(
                        call="1",
                        identity="match",
                        usage=dict(prompt_tokens=50, completion_tokens=10),
                        content="text",
                    ),
                ),
            ]
            with (
                patch("myrmia.usage._get_json", return_value=dict(model_alias=model)),
                patch("myrmia.usage._post_json", return_value=dict(tokens=[1])) as post,
            ):
                self.assertEqual(summarize(events, retokenize=True)["visible_estimate"], 1)
                self.assertEqual(post.call_args.args[0], DEFAULT_ENDPOINT[:-3] + "/tokenize")
                events[-1]["data"]["content"] = "<think>PRIVATE_SENTINEL</think>42"
                self.assertIsNone(summarize(events, retokenize=True)["visible_estimate"])
                self.assertEqual(post.call_count, 1)

    def test_optional_cache_write_count(self):
        details = dict(cached_tokens=10, cache_write_tokens=20)
        events = [
            dict(
                kind="send",
                submission="s",
                data=dict(role=dict(kind="draft", model="M"), provider="custom", call="1"),
            ),
            dict(
                kind="receive",
                submission="s",
                data=dict(
                    call="1",
                    identity="match",
                    usage=dict(
                        prompt_tokens=100, completion_tokens=5, prompt_tokens_details=details
                    ),
                ),
            ),
        ]
        rates = {("custom", "M"): dict(input=1, output=2, cache_write=3)}
        self.assertEqual(summarize(events, rates=rates)["estimated_usd"], 0.00015)
        details["cache_write_tokens"] = 99
        self.assertIsNone(summarize(events, rates=rates)["estimated_usd"])
        del details["cache_write_tokens"]
        self.assertIsNone(summarize(events, rates=rates)["estimated_usd"])
