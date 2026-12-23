"""Disconnected rehearsals of the paired launch and recovery checks."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks import assignment, route_trial as study
from benchmarks.queued_trial import digest
from myrmia import Client, Run
from tests.test_models import reply
from tests.test_ollama_review import writes


class Offline(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.override(
            patch.dict(os.environ, HOME=str(self.root), MYRMIA_STATE=str(self.root / "isolated"))
        )
        ps = {"models": [dict(name=study.trial.MODEL, context_length=262144)]}
        self.override(patch("myrmia.documents._get_json", return_value=ps))
        self.override(patch("myrmia.workers.openai_compat._get_json", return_value=ps))
        self.post = self.override(patch("myrmia.workers.openai_compat._post_json"))

    def override(self, replacement):
        value = replacement.start()
        self.addCleanup(replacement.stop)
        return value

    def observe(self, prompt, responses, *, files=None, arm="B"):
        case = dict(prompt=prompt, expected=["hidden.txt"], checks=["rubric sentinel"])
        if files:
            case["files"] = files
        for r in responses:
            r["choices"][0]["message"]["role"] = "assistant"
            r["model"] = study.trial.MODEL
            r["usage"] = dict(prompt_tokens=20, completion_tokens=10, total_tokens=30)
        self.post.side_effect = responses
        data = study.observe(self.root, case, arm)
        self.assertEqual(self.post.call_count, len(responses))
        self.assertEqual(study.verify_case(case, data, arm), len(responses))
        self.assertEqual(data, study.read(self.root / "verified.json"))
        self.assertNotIn("rubric sentinel", str(data))
        self.assertNotIn("hidden.txt", str(data))
        return case, data

    @staticmethod
    def draft(*names):
        paths = ", ".join(names)
        return reply(
            json.dumps(
                dict(
                    title="Greetings",
                    instructions="Save files " + paths,
                    check="Files exist: " + paths,
                    subtasks=[],
                )
            )
        )

    def test_early_stop(self):
        _, data = self.observe("Read notes.txt and write a summary in result.md.", [])
        self.assertEqual(data["first"]["phase"], "submit")
        self.assertIn("notes.txt", data["first"]["detail"])
        self.assertEqual(data["trace"]["status"], "stopped")
        self.assertFalse(data["files"])

    def test_question(self):
        question = 'MYRMIA {"kind":"permission","question":"May I continue?"}'
        _, data = self.observe("Write red.txt and blue.txt.", [self.draft(), reply(question)])
        self.assertEqual(len(data["trace"]["pending"]), 1)
        self.assertFalse(data["files"])

    def test_baseline(self):
        case, data = self.observe(
            "Tell me a joke.", [self.draft(), reply("Knock knock."), reply("PASS")], arm="A"
        )
        self.assertEqual(data["files"], {"response.txt": "Knock knock."})
        self.assertNotIn("manifest", data["trace"]["result_manifest"]["publication"])
        with self.assertRaises(AssertionError):
            study.verify_case(case, data, "B")
        data["candidate_digests"].clear()
        with self.assertRaises(AssertionError):
            study.verify_case(case, data, "A")

    def test_changed_version(self):
        original = Run.file

        def changed(run, name):
            ref = original(run, name)
            if str(name).startswith("versions/"):
                fake = self.root / "changed"
                fake.write_bytes(b"altered")
                return fake
            return ref

        with patch.object(Run, "file", changed), self.assertRaises(AssertionError):
            self.observe("Tell me a joke.", [self.draft(), reply("Knock knock."), reply("PASS")])
        self.assertTrue((self.root / "initial-files.json").is_file())
        self.assertFalse((self.root / "verified.json").exists())

    def test_review_must_match_published_version(self):
        case, data = self.observe(
            "Tell me a joke.", [self.draft(), reply("Knock knock."), reply("PASS")]
        )
        trace = data["trace"]
        [check] = [e for e in trace["run_events"] if e["type"] == "check"]
        for field, value in (("passed", False), ("attempt", "wrong"), ("files", [])):
            detail = json.loads(check["detail"])
            detail[field] = value
            with patch.dict(check, detail=json.dumps(detail)), self.assertRaises(AssertionError):
                study.verify_case(case, data, "B")
        review = study.rows(trace, "receive")[-1]
        review["content"] = "FAIL unverified"
        with self.assertRaises(AssertionError):
            study.verify_case(case, data, "B")

    def test_inline(self):
        files = {"greeting.txt": "Bonjour, Zoé.\n"}
        original = Client.original
        reads = []

        def record(client, sid, path):
            reads.append(client)
            return original(client, sid, path)

        with patch.object(Client, "original", record):
            case, data = self.observe(
                "Save a greeting in hello.md.",
                [self.draft("hello.md"), reply("Bonjour."), reply('PASS "Bonjour."')],
                files=files,
            )
        self.assertEqual(len(reads), 2)
        self.assertIsNot(reads[0], reads[1])
        self.assertEqual(data["files"], {"hello.md": "Bonjour."})
        self.assertTrue(study.rows(data["trace"], "route_bound"))
        data["original_digests"].clear()
        with self.assertRaises(AssertionError):
            study.verify_case(case, data, "B")

    def test_group(self):
        files = {"red.txt": "Stop.", "blue.txt": "Wait."}
        case, data = self.observe(
            "Write red.txt and blue.txt.",
            [self.draft(*files), *writes(files), reply("PASS " + json.dumps(files))],
        )
        self.assertEqual(data["files"], files)
        self.assertEqual(data["candidate_digests"], data["digests"])
        study.rows(data["trace"], "tool_result")[0]["write"]["size"] = 0
        with self.assertRaises(AssertionError):
            study.verify_case(case, data, "B")

    def test_failed_group(self):
        case, data = self.observe(
            "Write red.txt and blue.txt.",
            [self.draft(), writes({"wrong.txt": "Stop."})[0]],
        )
        self.assertFalse(data["files"])
        self.assertFalse(study.rows(data["trace"], "tool_result"))
        self.assertIn("wrong.txt", str(study.rows(data["trace"], "receive")))
        data["trace"]["attempts"][0]["finished_at"] = None
        with self.assertRaises(AssertionError):
            study.verify_case(case, data, "B")

    def test_mixed_command_refused(self):
        request = writes({"red.txt": "Stop.", "blue.txt": "Wait."})[0]
        choice = request["choices"][0]
        choice["finish_reason"] = "tool_calls"
        choice["message"]["content"] = 'MYRMIA {"kind":"permission","question":"Proceed?"}'
        case, data = self.observe("Write red.txt and blue.txt.", [self.draft(), request])
        trace = data["trace"]
        self.assertFalse(study.rows(trace, "tool_result"))
        self.assertEqual(trace["attempts"][0]["error"], "Mixed command and native tools")
        trace["attempts"][0]["error"] = "Unrelated failure"
        with self.assertRaisesRegex(ValueError, "without execution receipts"):
            study.verify_case(case, data, "B")

    def test_invalid_tool_turn(self):
        request = writes({"red.txt": "Stop."})[0]
        request["choices"][0]["message"]["refusal"] = "No"
        _, data = self.observe("Tell me a joke.", [self.draft(), request])
        self.assertEqual(data["trace"]["attempts"][0]["error"], "Invalid decision or tool turn")
        self.assertFalse(study.rows(data["trace"], "tool_result"))

    def test_draft_tool_refused(self):
        request = writes({"red.txt": "Stop."})[0]
        request["choices"][0]["finish_reason"] = "tool_calls"
        case, data = self.observe("Write red.txt and blue.txt.", [request])
        trace = data["trace"]
        self.assertFalse(trace["attempts"])
        self.assertEqual(trace["status"], "stopped")
        self.assertFalse(study.rows(trace, "tool_result"))
        [sent] = study.rows(trace, "send")
        sent["payload"]["tools"] = ["write_file"]
        with self.assertRaisesRegex(ValueError, "without execution receipts"):
            study.verify_case(case, data, "B")
        del sent["payload"]["tools"]
        [error] = study.rows(trace, "error")
        error["message"] = error["message"].replace("red.txt", "wrong.txt")
        with self.assertRaisesRegex(ValueError, "without execution receipts"):
            study.verify_case(case, data, "B")

    def test_draft_tool_refused_after_note(self):
        request = writes({"red.txt": "Stop."})[0]
        _, data = self.observe(
            "Save a greeting in hello.md.",
            [reply('MYRMIA {"note":"A tentative note."}'), request],
            files={"file.txt": "Hello."},
        )
        self.assertIn("tool call after 2 round(s)", data["first"]["detail"])
        self.assertFalse(data["files"])

    def test_length_stop(self):
        _, data = self.observe(
            "Write red.txt and blue.txt.", [self.draft(), reply("Unfinished", finish="length")]
        )
        self.assertEqual(data["first"]["status"], "failed")
        self.assertFalse(data["files"])

    @staticmethod
    def unfinished(finish):
        request = writes({"other.txt": "Unused."})[0]
        request["choices"][0]["finish_reason"] = finish
        return request

    def test_discarded_draft_before_delivery(self):
        files = {"red.txt": "Stop.", "blue.txt": "Wait."}
        _, data = self.observe(
            "Write red.txt and blue.txt.",
            [self.unfinished("length"), *writes(files), reply("PASS " + json.dumps(files))],
        )
        self.assertEqual(data["files"], files)
        trace = data["trace"]
        self.assertEqual(len(study.rows(trace, "tool_result")), 2)
        [discarded] = study.rows(trace, "discarded_plan")
        sent = study.rows(trace, "send")[0]
        for change in (
            patch.dict(discarded, reason="Unrelated discard"),
            patch.dict(sent["payload"], max_tokens=99),
            patch.dict(sent["payload"], tools=["write_file"]),
            patch.dict(study.rows(trace, "receive")[0], finish="stop"),
        ):
            with change, self.assertRaisesRegex(ValueError, "without execution receipts"):
                study.check_tools(trace)

    def test_unfinished_draft_stop(self):
        _, data = self.observe("Save a greeting in hello.md.", [self.unfinished("length")])
        self.assertEqual(data["trace"]["status"], "stopped")
        self.assertIn("1,800-token limit", data["first"]["detail"])

    def test_filtered_draft(self):
        _, data = self.observe("Write red.txt and blue.txt.", [self.unfinished("content_filter")])
        self.assertEqual(data["trace"]["status"], "stopped")
        self.assertIn("filtered", data["first"]["detail"])

    def test_filtered_writer(self):
        case, data = self.observe(
            "Write red.txt and blue.txt.", [self.draft(), self.unfinished("content_filter")]
        )
        self.assertFalse(data["files"])
        self.assertFalse(study.rows(data["trace"], "tool_result"))
        data["trace"]["attempts"][0]["error"] = "Unexpected failure"
        with self.assertRaisesRegex(ValueError, "without execution receipts"):
            study.verify_case(case, data, "B")

    def test_filtered_review(self):
        _, data = self.observe(
            "Write red.txt and blue.txt.",
            [
                self.draft(),
                *writes({"red.txt": "Stop.", "blue.txt": "Wait."}),
                self.unfinished("content_filter"),
            ],
        )
        self.assertFalse(data["files"])
        self.assertEqual(len(study.rows(data["trace"], "tool_result")), 2)
        self.assertTrue(data["trace"]["result_manifest"]["candidates"])

    def test_failed_review_and_usage(self):
        case, data = self.observe(
            "Write red.txt and blue.txt.",
            [self.draft(), *writes({"red.txt": "Stop.", "blue.txt": "Wait."}), reply("Unsure")],
        )
        self.assertTrue(data["trace"]["result_manifest"]["candidates"])
        self.assertFalse(data["files"])
        data["usage"]["input_tokens"] += 1
        with self.assertRaises(ValueError):
            study.verify_case(case, data, "B")
        data["usage"]["input_tokens"] -= 1
        study.rows(data["trace"], "receive")[0]["model"] = "unexpected"
        with self.assertRaises(ValueError):
            study.verify_case(case, data, "B")

    def fixture(self):
        hashes = []
        for name, count in study.GROUPS.items():
            items = [
                dict(
                    id=f"{name[0]}{n}",
                    prompt="Say hello.",
                    expected=[],
                    checks=[],
                    files={"hello.txt": "Hi"} if name == "source" else {},
                )
                for n in range(count, 0, -1)
            ]
            raw = json.dumps(items).encode()
            (self.root / f"{name}.json").write_bytes(raw)
            hashes.append(f"{digest(raw)}  {name}.json")
        (self.root / "cases.sha256").write_text("\n".join(hashes))
        (self.root / "README.md").write_text("Rehearsal")
        self.override(
            patch.multiple(study, ROOT=self.root, BASE=self.root, OUT=self.root / "attempt")
        )
        self.override(patch.object(study, "revision", return_value={"head": "mock"}))

    def test_order_and_hash(self):
        self.fixture()
        order = study.register()["order"]
        self.assertEqual(len(order), 32)
        self.assertEqual(order[:4], ["e1A", "e1B", "e2B", "e2A"])
        self.assertEqual(order[12:14], ["w1A", "w1B"])
        self.assertEqual(order[24:26], ["s1A", "s1B"])
        self.assertEqual(order[-2:], ["s4B", "s4A"])
        (self.root / "source.json").write_text("[]")
        with self.assertRaises(AssertionError):
            study.register()

    def test_closed_attempt(self):
        self.fixture()
        with (
            patch.object(
                assignment.pwd, "getpwuid", return_value=type("User", (), {"pw_dir": self.root})
            ),
            patch.object(assignment.os, "umask"),
            patch.object(assignment, "resources", return_value={"active": True}),
            patch.object(assignment.gate, "validate"),
            patch.object(assignment.trial, "loaded"),
            patch.object(study, "observe", side_effect=RuntimeError("lost worker")) as attempt,
        ):
            with self.assertRaisesRegex(RuntimeError, "lost worker"):
                study.run()
            with self.assertRaises(FileExistsError):
                study.run()
        self.assertEqual(attempt.call_count, 1)
        self.assertTrue((study.OUT / "e1A/after.json").exists())
        self.assertFalse((study.OUT / "complete.json").exists())
