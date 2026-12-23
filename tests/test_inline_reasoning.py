"""No reply fragments or operations may cross an ambiguous answer boundary."""

import json
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from myrmia import Client, cli
from myrmia.workers import OpenAICompatWorker, WorkerRequest, openai_compat
from tests.test_ollama_review import PASS, PRIVATE, LocalWorker, reply, review, writes
from tests.test_single_review import BODY, GO, ordinary
from tests.test_tree_planning import NOTE, rows

MARKED = PRIVATE + "</think>24"
COUNTS = {"prompt_tokens": 201, "completion_tokens": 805, "total_tokens": 1006}


def marked(content=MARKED):
    return dict(ordinary(content), usage=dict(COUNTS, untrusted=PRIVATE))


class Withheld(LocalWorker):
    def setUp(self):
        super().setUp()
        self.client.configure_worker(self.worker, reasoning="auto")

    def validate(self, trace):
        self.assertNotIn(PRIVATE, json.dumps(trace))
        self.assertNotIn(PRIVATE, str(self.post.call_args_list))
        self.assertEqual(trace["balance"]["held"], 0)
        self.assertFalse(trace["balance"]["discrepancies"])
        self.assertEqual(trace["balance"]["dispatched"], len(rows(trace, "send")))
        receipt = rows(trace, "receive")[-1]
        self.assertEqual(receipt["withheld"], "inline_reasoning")
        self.assertEqual(receipt["finish"], "withheld")
        self.assertIsNone(receipt["content"])
        self.assertIsNone(receipt["tools"])
        self.assertEqual(rows(trace, "service")[-1]["turn"], "incomplete")
        self.assertFalse(rows(trace, "source_read"))
        self.assertFalse(rows(trace, "note"))

    def test_writer_and_usage(self):
        r = self.submit([marked()], GO, max_calls=12, sole_model=True)
        self.assertEqual(r.status, "failed")
        self.assertEqual(self.post.call_count, 1)
        self.assertFalse(r.artifacts())
        trace = r.submission_trace()
        self.validate(trace)
        [last] = rows(trace, "receive")
        self.assertEqual(last["usage"], COUNTS)
        self.assertFalse(last["separate_reasoning"])
        self.assertEqual((last["identity"], last["native_finish"]), ("match", "stop"))
        self.assertEqual(self.client.usage(r.id)["calls"][0]["generated_tokens"], 805)
        self.client.close()
        with Client(self.state) as reopened:
            self.validate(reopened.trace(r.id))
            self.assertFalse(reopened.run(r.id).artifacts())

    def test_withheld_usage_details(self):
        for reasoning in (0, 805):
            message = marked()
            message["usage"].update(
                prompt_tokens_details={
                    "cached_tokens": 10,
                    "cache_write_tokens": 12,
                    "extra": PRIVATE,
                },
                completion_tokens_details={"reasoning_tokens": reasoning, "extra": PRIVATE},
            )
            run = self.submit([message], GO, max_calls=2)
            self.validate(run.submission_trace())
            [call] = self.client.usage(run.id)["calls"]
            self.assertEqual((call["cached_input"], call["cache_write"]), (10, 12))
            self.assertEqual(call["reasoning_tokens"], reasoning)
            self.assertEqual(call["other_generated_tokens"], 805 - reasoning)

    def test_draft(self):
        with self.assertRaisesRegex(ValueError, "withheld"):
            self.submit([marked()], GO, plan=True, max_calls=16)
        [submission] = self.client.submissions()
        self.assertEqual(submission["status"], "stopped")
        self.assertEqual(self.post.call_count, 1)
        self.validate(self.client.trace(submission["id"]))

    def test_review(self):
        r = self.submit([ordinary(BODY), marked()], GO, max_calls=12)
        self.assertEqual(r.status, "failed")
        self.assertEqual(self.post.call_count, 2)
        self.validate(r.submission_trace())
        self.assertFalse(r.artifacts())

    def test_note_and_page(self):
        for op in (NOTE, 'MYRMIA {"read":0,"offset":0}'):
            run = self.submit(
                [ordinary(op), marked()],
                "Read shade.txt. Give the shade.",
                files={"shade.txt": "BLUE"},
                shared_pool=True,
                max_calls=12,
            )
            trace = run.submission_trace()
            self.assertEqual(run.status, "failed")
            self.assertEqual(len(self.sends), 2)
            self.validate(trace)
            if op == NOTE:
                self.assertIn("note cancelled", [item["decision"] for item in rows(trace, "pool")])
            else:
                self.assertIn("BLUE", str(self.sends[-1]["payload"]))

    def test_discovery(self):
        folder = self.root / "color"
        folder.mkdir()
        (folder / "a.txt").write_text("unrelated")
        (folder / "b.txt").write_text("x" * 6000 + "AMBER")
        for bad in (False, True):
            answer = marked() if bad else ordinary("AMBER")
            query = ordinary('MYRMIA {"read":1,"offset":5500}')
            run = self.submit(
                [query, answer, ordinary('PASS "AMBER"')],
                "What is the last word of b.txt?",
                project=folder,
            )
            trace = run.submission_trace()
            self.assertIn("AMBER", str(self.sends[1]["payload"]))
            self.assertEqual(rows(trace, "service")[1]["operation"], "read")
            self.assertEqual(bool(rows(trace, "source_read")), not bad)
            self.assertEqual(bool(run.artifacts()), not bad)
            self.assertFalse(self.client._store._read_claims)
            self.assertEqual(bool(self.client._store.reads_due(run.id)), bad)
            if bad:
                self.validate(trace)

    def test_native_operations(self):
        write = writes()[0]
        write["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = json.dumps(
            {"path": "report.md", "content": MARKED}
        ).replace("<", r"\u003c")
        for seq in ([write], [writes()[0], marked()]):
            r = self.submit(seq, max_calls=12)
            self.assertEqual(r.status, "failed")
            self.assertEqual(len(self.sends), len(seq))
            self.validate(r.submission_trace())
            self.assertFalse(r.artifacts())
            self.assertEqual(len(rows(r.submission_trace(), "receive")), len(seq))
        self.client.close()
        with Client(self.state) as reopened:
            for s in reopened.submissions():
                self.validate(reopened.trace(s["id"]))

    def test_split_marker_with_operation(self):
        write = writes()[0]
        write["choices"][0]["message"]["content"] = [
            {"type": "text", "text": PRIVATE + "</thi"},
            {"type": "reasoning", "text": "intervening"},
            {"type": "text", "text": "nk>24"},
        ]
        r = self.submit([write], max_calls=12)
        self.validate(r.submission_trace())
        self.assertEqual(r.status, "failed")
        self.assertFalse(r.artifacts())
        self.assertEqual(len(self.sends), 1)

    def test_clean_tool_history(self):
        write, ack = writes()
        write["choices"][0]["message"]["reasoning_content"] = PRIVATE
        r = self.submit([write, ack, ordinary(PASS)])
        self.assertEqual(r.status, "completed")
        self.assertNotIn(PRIVATE, str(self.post.call_args_list))
        self.assertEqual(len(r.artifacts()), 2)

    def test_cli(self):
        self.client.close()
        self.post.side_effect = [marked()]
        out = StringIO()
        with redirect_stdout(out):
            cli.main(
                [
                    "--state-dir",
                    str(self.state),
                    "ask",
                    GO,
                    "--queue",
                    "--worker",
                    self.worker,
                    "--max-calls",
                    "2",
                ]
            )
        rid = out.getvalue().strip()
        with redirect_stderr(out), redirect_stdout(out), self.assertRaises(SystemExit) as error:
            cli.main(["--state-dir", str(self.state), "wait", rid])
        self.assertEqual(error.exception.code, 1)
        self.assertNotIn(PRIVATE, out.getvalue())
        with Client(self.state) as reopened:
            self.validate(reopened.trace(rid))


class Replies(TestCase):
    def test_scope(self):
        for endpoint, model, provider in [
            ("http://[::1]:5678/v1", "Qwen/Qwen4.0-35B", None),
            ("http://localhost:18712/v1", "/local/Qwen4-35B.gguf", None),
            ("http://localhost/v1", "qwen3.5:8b", None),
            ("remote", "QWEN4:35B", "ssh"),
            ("http://[0:0:0:0:0:0:0:1]/v1", review.MODEL, None),
            ("http://127.0.0.2/v1", review.MODEL, None),
            ("http://localhost./v1", review.MODEL, None),
        ]:
            self.assertTrue(openai_compat.guarded_qwen(endpoint, model, provider))
        for endpoint, model, provider in [
            ("https://example.com/v1", review.MODEL, None),
            (review.ENDPOINT, review.MODEL, "openai"),
            (review.ENDPOINT, "another", None),
        ]:
            self.assertFalse(openai_compat.guarded_qwen(endpoint, model, provider))

    def test_unaffected(self):
        for endpoint, model, provider in [
            ("https://example.com/v1", review.MODEL, None),
            (review.ENDPOINT, review.MODEL, "openai"),
            (review.ENDPOINT, "another", None),
        ]:
            worker = OpenAICompatWorker("test", endpoint=endpoint, model=model, provider=provider)
            for text in ("24", "Quote <analysis> as markup"):
                with patch.object(worker, "_transport", return_value=reply(text)):
                    result = worker.run(WorkerRequest("Quote the text"))
                self.assertTrue(result.ok, result.error)
                self.assertEqual(result.content, text)

    def test_document_callback(self):
        worker = OpenAICompatWorker("test", endpoint=review.ENDPOINT, model=review.MODEL)
        for unsafe in ({"prompt_tokens": PRIVATE}, [PRIVATE]):
            usage = Mock()
            request = WorkerRequest("example", meta={"budget": Mock(), "record_usage": usage})
            with patch.object(worker, "_transport", return_value=dict(marked(), usage=unsafe)):
                result = worker.run(request)
            self.assertFalse(result.ok)
            self.assertEqual(result.usage, {})
            self.assertEqual(result.meta["model"], review.MODEL)
            self.assertEqual(usage.call_args.args[0], {})
            self.assertNotIn(PRIVATE, str(usage.call_args_list))

    def test_probe(self):
        for name in (review.MODEL, "Qwen4-35B.gguf"):
            worker = OpenAICompatWorker("local", model=name, endpoint=review.ENDPOINT)
            for content in [
                MARKED,
                PRIVATE + r"</think\u0061>",
                [{"type": "text", "text": PRIVATE + "</thi"}, {"type": "text", "text": "nk>24"}],
                "<analysis>" + PRIVATE,
                "<|think|>" + PRIVATE,
                [{"type": "text", "text": MARKED}],
                [{"text": PRIVATE + r"\u00"}, {"text": "3c/think>24"}],
                [PRIVATE + "</thi", "nk>24"],
                r"\u003c\/ThInK\u003e" + PRIVATE,
            ]:
                with patch.object(worker, "_transport", return_value=reply(content)):
                    r = worker.run(WorkerRequest("test"))
                    self.assertFalse(r.ok)
                    self.assertFalse(r.meta["retryable"])
                    self.assertNotIn(PRIVATE, str(r))
            with patch.object(worker, "_transport", return_value=reply("24")):
                self.assertTrue(worker.run(WorkerRequest("Quote </think> in this question")).ok)
            with patch.object(
                worker,
                "_transport",
                side_effect=HTTPError("test", 409, "test", {}, BytesIO(MARKED.encode())),
            ):
                result = worker.run(WorkerRequest("test"))
                self.assertFalse(result.ok)
                self.assertNotIn(PRIVATE, str(result))
