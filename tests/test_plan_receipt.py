"""The experimental route needs one unambiguous assistant reply."""

import json
from unittest import TestCase
from unittest.mock import patch

from myrmia.workers.base import WorkerRequest
from myrmia.workers.openai_compat import OpenAICompatWorker
from tests.test_models import reply


PLAN = json.dumps(dict(title="Note", instructions="Save a.md.", check="a.md exists.", subtasks=[]))


def answer(content=PLAN):
    data = dict(reply(content), model="local")
    data["choices"][0]["message"]["role"] = "assistant"
    return data


class PlanReceipt(TestCase):
    def receipt(self, data, *, role="draft", version=1):
        events = []

        def record(kind, **fields):
            if kind == "receive":
                events.append(fields)

        meta = dict(submission_role=role, record=record)
        if version is not None:
            meta["route_agreement"] = version
        worker = OpenAICompatWorker("worker", model="local")
        with patch.object(worker, "_transport", return_value=data) as post:
            worker.run(WorkerRequest("Draft a plan.", meta=meta))
        post.assert_called_once()
        [receipt] = events
        return receipt

    def test_only_experimental_draft(self):
        data = answer()
        for role, version in (
            ("draft", None),
            ("draft", 0),
            ("draft", 2),
            ("solve", 1),
            ("verify", 1),
        ):
            self.assertNotIn("complete_plan", self.receipt(data, role=role, version=version))
        self.assertIs(self.receipt(data)["complete_plan"], True)
        data.update(native_finish="stop", done=True)
        msg = data["choices"][0]["message"]
        msg.update(reasoning="private", refusal=None, tool_calls=[], function_call=None)
        receipt = self.receipt(data)
        self.assertIs(receipt["complete_plan"], True)
        self.assertEqual(receipt["content"], PLAN)
        self.assertTrue(receipt["separate_reasoning"])
        self.assertNotIn("private", json.dumps(receipt))

    def test_multiple_choices_and_missing_role(self):
        data = answer()
        data["choices"].append(answer()["choices"][0])
        original = self.receipt(data, version=None)
        experimental = self.receipt(data)
        self.assertIs(experimental.pop("complete_plan"), False)
        self.assertEqual(experimental, dict(original, call=experimental["call"]))
        self.assertIs(self.receipt(reply(PLAN))["complete_plan"], False)

    def test_contradictions_at_each_level(self):
        for key, value in (
            ("role", "user"),
            ("finish_reason", "length"),
            ("native_finish", "length"),
            ("native_finish_reason", "content_filter"),
            ("done_reason", "tool_calls"),
            ("stop_reason", "length"),
            ("truncated", True),
            ("done", False),
            ("error", {}),
            ("refusal", "declined"),
            ("function_call", {}),
            ("tool_call", {}),
            ("tool_calls", {}),
            ("tool_calls", [{"id": "1"}]),
            ("tool_call_id", "1"),
            ("delta", {"content": "partial"}),
        ):
            for level in range(3):
                with self.subTest(key=key, value=value, level=level):
                    data = answer()
                    choice = data["choices"][0]
                    (data, choice, choice["message"])[level][key] = value
                    receipt = self.receipt(data)
                    self.assertIs(receipt["complete_plan"], False)
                    self.assertEqual(receipt["content"], PLAN)
                    self.assertEqual(receipt["finish"], choice["finish_reason"])
                    self.assertEqual(receipt["native_finish"], data.get("native_finish"))
                    self.assertEqual(receipt["tools"], choice["message"]["tool_calls"])

    def test_incomplete_or_command(self):
        for content in (
            None,
            " ",
            "MYRMIA " + PLAN,
            'LOOKUP {"query":"x"}',
            PLAN + ' MYRMIA {"list":1}',
            "<tool_call>{}</tool_call>",
            '```json\n{"read":1}\n```',
            "<think>partial</think>" + PLAN,
        ):
            with self.subTest(content=content):
                self.assertIs(self.receipt(answer(content))["complete_plan"], False)
        data = answer()
        del data["choices"][0]["finish_reason"]
        self.assertIs(self.receipt(data)["complete_plan"], False)
