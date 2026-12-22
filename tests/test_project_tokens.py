"""Exercise local project accounting without a model server."""

from pathlib import Path
import json
import tempfile
import time
import unittest
from unittest.mock import patch

from benchmarks.spending import measured_access as check
from benchmarks.spending import scripted_access as sim
from myrmia import Client, DocumentOptions, project_tokens as tokens


class ProjectMeter(unittest.TestCase):
    def setUp(self):
        self.server = check.TestServer([], True)
        self.meter = tokens.Meter(sim.ENDPOINT, str(sim.MODEL), 4096, time.monotonic() + 60)
        self.messages = [dict(role="user", content="café 🙂")]

    def test_suffix(self):
        self.assertEqual(tokens.Size(4096, 3327).limit(4096), 512)
        self.assertEqual(tokens.Size(4096, 3330).limit(80), 80)
        with self.assertRaises(tokens.MeterError):
            tokens.Size(4096, 3328).limit(4096)

        def pair(n):
            return [
                dict(role="assistant", content="read"),
                dict(role="user", content="é" * n),
            ]

        old, last = pair(3200), pair(3100)
        with check.metadata(self.server):
            groups = [old, last]
            messages, room = self.meter.fit(self.messages, groups, 4096)
            self.assertEqual(messages, self.messages + last)
            self.assertEqual(groups, [last])
            self.assertGreater(room, 512)
            too_big = [pair(8000)]
            with self.assertRaises(tokens.MeterError):
                self.meter.fit(self.messages, too_big, 4096)
            self.assertEqual(too_big, [pair(8000)])

    def test_metadata(self):
        for addr in (
            "https://example.org/v1",
            "http://127.0.0.1:2/v1/other",
            "http://127.0.0.1:65536/v1",
        ):
            with self.assertRaises(tokens.MeterError):
                tokens.server(addr)
        original = self.server.rpc
        for path, invalid in [
            ("/props", dict(model_alias="wrong", default_generation_settings=dict(n_ctx=4096))),
            (
                "/props",
                dict(model_alias=str(sim.MODEL), default_generation_settings=dict(n_ctx=4095)),
            ),
            ("/apply-template", dict(prompt="café")),
            ("/apply-template", dict(prompt="café 🙂" + chr(0xD800))),
            ("/tokenize", dict(tokens=[True])),
            ("/tokenize", dict(tokens=[])),
        ]:

            def broken(name, data=None):
                return invalid if name == path else original(name, data)

            with (
                patch.object(self.server, "rpc", broken),
                check.metadata(self.server),
                self.assertRaises(tokens.MeterError),
            ):
                self.meter.measure(self.messages)
        with check.metadata(self.server):
            self.assertGreater(self.meter.measure(self.messages).tokens, 0)
            with self.assertRaises(tokens.MeterError):
                self.meter.measure([dict(role="tool", content="text")])
            self.meter.deadline = time.monotonic() - 1
            with self.assertRaises(tokens.MeterError):
                self.meter.measure(self.messages)

    def test_receipt(self):
        size = tokens.Size(4096, 50)
        msg = dict(role="assistant", content="answer")
        choice = dict(finish_reason="stop", message=msg)
        usage = dict(prompt_tokens=51, completion_tokens=2, total_tokens=53)
        reply = dict(model="one", choices=[choice], usage=usage)
        tokens.validate(reply, "one", size, 512)
        for changes in [
            dict(model="two"),
            dict(
                usage=dict(
                    usage, prompt_tokens_details=dict(cached_tokens=10, cache_write_tokens=42)
                )
            ),
            dict(
                choices=[dict(choice, message=dict(msg, content="<think>omitted</think> answer"))]
            ),
            dict(usage=dict(usage, completion_tokens_details=dict(reasoning_tokens=1))),
            dict(truncated=True),
            dict(choices=[]),
            dict(choices=[dict(choice, finish_reason="length")]),
            dict(choices=[dict(choice, message=dict(msg, tool_calls=[{}]))]),
            dict(usage=None),
            dict(usage=dict(usage, total_tokens=54)),
            dict(usage=dict(usage, prompt_tokens=52, total_tokens=54)),
            dict(usage=dict(usage, completion_tokens=513, total_tokens=564)),
            dict(usage=dict(usage, prompt_tokens_details=dict(cached_tokens=52))),
        ]:
            with self.assertRaises(tokens.MeterError):
                tokens.validate(dict(reply, **changes), "one", size, 512)

    @patch("myrmia.project.GUIDE_VERSION", 0)
    def test_tool_sequences(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "cases"
            observations = check.run(out)
            for name, case in observations.items():
                if name == "missing":
                    self.assertEqual(case["outcome"], "PromptError")
                    continue
                self.assertTrue(all(case["next_result_visible"]))
                self.assertTrue(case["correction_visible"][6 if name.startswith("client") else 5])
                self.assertTrue(all(n >= 512 for n in case["ceilings"]))
                self.assertEqual(case["outcome"], "text")
                self.assertEqual(
                    case["history_lengths"][6 if name.startswith("client") else 5],
                    11 if name.startswith("client") else 12,
                )
            for name in ("client", "client-spaced"):
                run = json.loads((out / (name + ".json")).read_text())
                sends = [e["data"] for e in run["trace"]["events"] if e["kind"] == "send"]
                self.assertEqual(len(sends), 9)
                self.assertEqual(run["trace"]["balance"]["discrepancies"], [])
                self.assertEqual(sim.results(run)[-1], sim.results(run)[2])
                for event in sends:
                    s = event["project_size"]
                    self.assertLessEqual(
                        s["tokens"] + s["margin"] + s["bos"] + event["payload"]["max_tokens"], 4096
                    )

    def test_bad_qualified_plan(self):
        with tempfile.TemporaryDirectory() as tmp, Client(Path(tmp) / "state") as c:
            folder = Path(tmp) / "folder"
            folder.mkdir()
            (folder / "short.txt").write_text("one")
            worker = c.add_worker(str(sim.MODEL), endpoint=sim.ENDPOINT)
            server = check.TestServer([sim.DRAFT], True)
            original = server.__class__.__call__

            def malformed(self, url, payload, *args, **kwargs):
                result = original(self, url, payload, *args, **kwargs)
                if url.endswith("/chat/completions"):
                    result["usage"]["total_tokens"] += 1
                return result

            with (
                check.metadata(server),
                patch.object(check.TestServer, "__call__", malformed),
                patch("myrmia.documents._get_json", return_value=server.rpc("/props")),
                patch.object(c._store, "transport_slot", return_value=sim.nullcontext()),
            ):
                with self.assertRaisesRegex(ValueError, "Inconsistent metered usage") as exc:
                    c.ask(
                        "Summarize short.txt.",
                        worker=worker,
                        project=folder,
                        documents=DocumentOptions(context=4096),
                        sole_model=True,
                        project_tokenizer="llama.cpp",
                    )
            sid = exc.exception.submission_id
            t = c.trace(sid)
            self.assertIsNone(t["run_id"])
            self.assertEqual(len(server.sent), 1)
            self.assertEqual(c.usage(sid)["generated_tokens"], 1)
            self.assertFalse(
                any(e["kind"] in ("discarded_plan", "receive", "source_read") for e in t["events"])
            )

    def test_reopen_and_rejected_read(self):
        class Fault(check.TestServer):
            def __call__(self, url, payload, *args, **kwargs):
                reply = super().__call__(url, payload, *args, **kwargs)
                if len(self.sent) == 2 and url.endswith("/chat/completions"):
                    if bad == "encoding":
                        reply["choices"][0]["message"]["content"] = chr(0xD800)
                    else:
                        reply["usage"].pop("total_tokens")
                return reply

        for bad in ("encoding", "counts", False):
            with self.subTest(bad=bad), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp) / "folder"
                folder.mkdir()
                (folder / "a.txt").write_text("unrelated")
                (folder / "b.txt").write_text("x" * 6000 + "AMBER")
                server = (Fault if bad else check.TestServer)(
                    ['MYRMIA {"read":1,"offset":5500}', "AMBER", "PASS"], True
                )
                state = Path(tmp) / "state"
                with (
                    check.metadata(server),
                    patch("myrmia.documents._get_json", return_value=server.rpc("/props")),
                ):
                    with Client(state) as c:
                        worker = c.add_worker(str(sim.MODEL), endpoint=sim.ENDPOINT)
                        rid = c.submit_prompt(
                            "What is the last word of b.txt?",
                            project=folder,
                            worker=worker,
                            documents=DocumentOptions(context=4096),
                            plan=False,
                            max_calls=3,
                            sole_model=True,
                            project_tokenizer="llama.cpp",
                        ).id
                    with (
                        Client(state) as c,
                        patch.object(c._store, "transport_slot", return_value=sim.nullcontext()),
                    ):
                        run = c.run(rid).wait(6)
                        t = run.submission_trace()
                        self.assertEqual(bool(run.artifacts()), not bad, t["run"]["error"])
                        self.assertEqual(len(server.sent), 2 if bad else 3)
                        self.assertEqual(t["run"]["calls_made"], len(server.sent))
                        self.assertEqual(
                            any(e["kind"] == "source_read" for e in t["events"]), not bad
                        )
                        self.assertEqual(c.usage(rid)["generated_tokens"], len(server.sent))
                        self.assertEqual(t["balance"]["discrepancies"], [])
                        self.assertTrue(
                            all(
                                "project_size" in e["data"]
                                for e in t["events"]
                                if e["kind"] == "send"
                            )
                        )

    def test_metadata_stops(self):
        self.meter.stopped = lambda: True
        with check.metadata(self.server), self.assertRaises(tokens.MeterError):
            self.meter.measure(self.messages)
        self.meter.stopped = lambda: False
        self.meter.remaining = lambda: 0
        with check.metadata(self.server), self.assertRaises(tokens.MeterError):
            self.meter.measure(self.messages)

    def test_changed_service_and_invalid_wire(self):
        for problem in ("decode", "encoding", "smaller", "pool"):
            with (
                self.subTest(problem=problem),
                tempfile.TemporaryDirectory() as tmp,
                Client(Path(tmp) / "state") as c,
            ):
                folder = Path(tmp) / "input"
                folder.mkdir()
                (folder / "a.txt").write_text("The answer is AMBER.")
                worker = c.add_worker(str(sim.MODEL), endpoint=sim.ENDPOINT)

                class Wire(check.TestServer):
                    def __call__(self, url, payload, *args, **kwargs):
                        result = super().__call__(url, payload, *args, **kwargs)
                        if problem == "pool" and url.endswith("/chat/completions"):
                            result["native_finish"] = {"tokens": [98765]}
                            result["usage"]["raw"] = [98765]
                        if problem == "encoding" and url.endswith("/chat/completions"):
                            result["choices"][0]["message"]["content"] = chr(0xD800)
                        if problem == "decode" and url.endswith("/chat/completions"):
                            raise json.JSONDecodeError("Unparseable", "bad", 0)
                        return result

                server = Wire(["AMBER", "PASS"], True)

                def props(*args, **kwargs):
                    result = server.rpc("/props")
                    if problem == "smaller" and server.sent:
                        result["default_generation_settings"]["n_ctx"] = 3890
                    return result

                with (
                    check.metadata(server),
                    patch("myrmia.documents._get_json", side_effect=props),
                    patch("myrmia.workers.openai_compat._get_json", side_effect=props),
                    patch.object(c._store, "transport_slot", return_value=sim.nullcontext()),
                ):
                    run = c.submit_prompt(
                        "What is the answer in a.txt?",
                        worker=worker,
                        project=folder,
                        sole_model=True,
                        plan=False,
                        shared_pool=problem == "pool",
                        project_tokenizer="llama.cpp",
                        documents=DocumentOptions(context=4096),
                    ).wait(5)
                    self.assertEqual(
                        bool(run.artifacts()), problem == "pool", run.snapshot()["run"]["error"]
                    )
                    self.assertEqual(len(server.sent), 2 if problem == "pool" else 1)
                    t = run.submission_trace()
                    self.assertEqual(t["balance"]["discrepancies"], [])
                    if problem == "pool":
                        for e in t["events"]:
                            if e["kind"] == "receive":
                                self.assertIsNone(e["data"]["native_finish"])
                                self.assertNotIn("raw", e["data"]["usage"])

    def test_no_raw_metadata(self):
        self.assertEqual(
            tokens.counts(
                {
                    "tokens": [1, 2],
                    "prompt_tokens": 2,
                    "prompt_tokens_details": {"cached_tokens": 1, "ids": [1]},
                }
            ),
            {"prompt_tokens": 2, "prompt_tokens_details": {"cached_tokens": 1}},
        )
        with self.assertRaises(tokens.MeterError) as exc:
            tokens.Size(4096, 3328).limit(1800)
        self.assertEqual(
            exc.exception.details,
            {
                "minimum_reply": 512,
                "project_size": {"window": 4096, "tokens": 3328, "bos": 1, "margin": 256},
            },
        )

    def test_reject_before_metadata(self):
        with tempfile.TemporaryDirectory() as tmp, Client(Path(tmp) / "state") as c:
            folder = Path(tmp) / "data"
            folder.mkdir()
            (folder / "file.txt").write_text("x")
            worker = c.add_worker("qwen4-3b.gguf", endpoint=sim.ENDPOINT)
            with (
                patch("myrmia.documents._get_json") as first,
                patch("myrmia.workers.openai_compat._get_json") as second,
                patch("myrmia.workers.openai_compat._post_json") as post,
            ):
                for sole in (True, False):
                    with self.assertRaises(ValueError):
                        c.submit_prompt(
                            "Read file.txt",
                            worker=worker,
                            project=folder,
                            plan=False,
                            sole_model=sole,
                            project_tokenizer="llama.cpp",
                        )
                for mock in (first, second, post):
                    mock.assert_not_called()

    def test_recheck_after_queue(self):
        from contextlib import contextmanager
        from myrmia.workers import WorkerRequest
        from myrmia.workers.openai_compat import OpenAICompatWorker

        for fault in ("draft", "model", "window", "count", "halt", "clock"):
            with self.subTest(fault=fault):
                queued = False
                records = []

                @contextmanager
                def slot(*args):
                    nonlocal queued
                    queued = True
                    yield "test"

                class Changing(check.TestServer):
                    def rpc(self, path, data=None):
                        result = super().rpc(path, data)
                        if queued and fault == "count" and path == "/tokenize":
                            result["tokens"].append(1)
                        return result

                server = Changing(["ok"], True)

                def props(*args, **kwargs):
                    res = server.rpc("/props")
                    if queued and fault == "window":
                        res["default_generation_settings"]["n_ctx"] = 3000
                    if queued and fault == "model":
                        res["model_alias"] = "other"
                    return res

                meta = dict(
                    sole_model=str(sim.MODEL),
                    project_window=4096,
                    meter_project=True,
                    slot=slot,
                    stopped=lambda: queued and fault == "halt",
                    remaining=lambda: 0 if queued and fault == "clock" else 30,
                    record=lambda kind, **kw: records.append((kind, kw)),
                    prior_drafts=[dict(number=1, draft="Previous draft")],
                )
                req = WorkerRequest("Read this.", meta=meta, max_output_tokens=1024)
                worker = OpenAICompatWorker("local", model=str(sim.MODEL), endpoint=sim.ENDPOINT)
                with (
                    check.metadata(server),
                    patch("myrmia.workers.openai_compat._get_json", side_effect=props),
                ):
                    result = worker.run(req)
                self.assertEqual(result.ok, fault == "draft", result.error)
                self.assertEqual(len(server.sent), int(fault == "draft"))
                if result.ok:
                    self.assertIn("Previous draft", server.sent[0]["messages"][0]["content"])
                    send = next(row for kind, row in records if kind == "send")
                    self.assertEqual(
                        send["project_size"]["tokens"], len(server.history[0]["request"]["tokens"])
                    )
