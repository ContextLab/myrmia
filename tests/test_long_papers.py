"""Exercise the complete public capture path with simulated local transport."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks import queued_trial as trial
from benchmarks import short_observe as prior
from benchmarks.long_papers import observe, process, study
from tests.test_models import reply
from tests.test_tree_planning import DRAFT


def rehearsal(arm, folder, *, fail=False):
    packet = study.qasper.Packet(
        "What is the count for Blue?\n\n" + study.qasper.CONTRACT,
        "[E1] Blue 15 units.\n" * 2600,
        {},
        set(),
    )

    def post(url, payload, **kwargs):
        prompt = payload["messages"][0]["content"]
        if arm == "D" or "subtasks" not in prompt:
            content = '{"answer":"15","evidence":["E1"]}'
        else:
            content = DRAFT
        if "Summarize this passage" in prompt or "Merge ordered summaries" in prompt:
            content = "Blue 15 units [E1]."
        if "acceptance checker" in prompt.lower():
            content = "FAIL Wrong count." if fail else 'PASS "15" "E1"'
        value = reply(content)
        value["choices"][0]["message"]["role"] = "assistant"
        return dict(
            value,
            model=trial.MODEL,
            usage={"prompt_tokens": 120, "completion_tokens": 10, "total_tokens": 130},
        )

    ps = {"models": [{"name": trial.MODEL, "context_length": 262144}]}
    with (
        patch("myrmia.documents._get_json", return_value=ps),
        patch("myrmia.workers.openai_compat._get_json", return_value=ps),
        patch("myrmia.workers.openai_compat._post_json", side_effect=post),
    ):
        observe.collect(packet, arm, folder)
    data = json.loads((folder / "capture.json").read_bytes())
    return data, process.measure(data, packet.text) if arm != "D" else {}


class LongPapers(TestCase):
    def test_observation(self):
        for arm, fail in [("A", False), ("A", True), ("D", False)]:
            with TemporaryDirectory() as folder:
                data, result = rehearsal(arm, Path(folder), fail=fail)
                self.assertEqual(data["answer"] is None, fail)
                if arm != "D":
                    self.assertTrue(result["clean"], result)
                    self.assertTrue(result["reviews"])
                    self.assertFalse(result["held"])
                    self.assertEqual(data["calls"] + result["left"], 16)

    def test_ceiling_before_dispatch(self):
        ps = {"models": [{"name": trial.MODEL, "context_length": 262144}]}
        with (
            TemporaryDirectory() as folder,
            patch("myrmia.documents._get_json", return_value=ps),
            patch("myrmia.workers.openai_compat._get_json", return_value=ps),
            patch("myrmia.workers.openai_compat._post_json", side_effect=AssertionError) as post,
        ):
            packet = study.qasper.Packet("How many seats?", "Red chair.\n" * 30000, {}, set())
            data = observe.ordinary(packet, prior.Wire(), Path(folder))
            self.assertEqual(data["calls"], 0)
            self.assertFalse(process.measure(data, packet.text)["clean"])
            post.assert_not_called()

    def test_first_reply_and_child_links(self):
        from copy import deepcopy

        with TemporaryDirectory() as folder:
            data, _ = rehearsal("A", Path(folder))
            text = "[E1] Blue 15 units.\n" * 2600
            events = data["trace"]["events"]
            for e in events:
                if e["kind"] == "send" and e["data"]["role"]["kind"] == "integrate":
                    msg = e["data"]["payload"]["messages"][0]
                    original = msg["content"]
                    msg["content"] = original.replace("Blue 15 units [E1].", "omitted")
                    self.assertFalse(process.measure(data, text)["clean"])
                    msg["content"] = original
            case = deepcopy(data)
            reply = [e for e in case["trace"]["events"] if e["kind"] == "receive"][1]
            reply["data"]["summary_command"] = True
            self.assertFalse(process.measure(case, text)["clean"])

    def test_exhaustive_coverage(self):
        root = {"level": 1, "children": ["a", "b"]}
        a = {"level": 0, "start": 0, "end": 40}
        b = {"level": 0, "start": 34, "end": 100}

        def covered():
            docs = {
                "r:" + k: {"document": json.dumps(v)}
                for k, v in zip("mab", [root, a, b], strict=True)
            }
            return process.coverage(docs, "r", {"r:m"}, 100)

        self.assertTrue(covered())
        root["children"] = ["b", "a"]
        self.assertFalse(covered())
        root["children"] = ["a", "b"]
        b["start"] = 41
        self.assertFalse(covered())
        b.update(a)
        self.assertFalse(covered())

    def test_flags(self):
        with TemporaryDirectory() as folder:
            data, _ = rehearsal("A", Path(folder))
            trace = data["trace"]
            receipts = [e["data"] for e in trace["events"] if e["kind"] == "receive"]
            answer = data["answer"]
            receipts[0]["content"] = answer
            self.assertEqual(
                observe.accepted(trace, {receipts[0]["call"]: ["error"]}, answer), answer
            )
            self.assertIsNone(observe.accepted(trace, {receipts[-2]["call"]: ["length"]}, answer))
        for part in ({"done": False}, {"tool_calls": [{}]}, {"native_finish": "length"}):
            raw = reply("15")
            raw.update(
                part,
                model=trial.MODEL,
                usage={"prompt_tokens": 20, "completion_tokens": 1, "total_tokens": 21},
            )
            raw["choices"][0]["message"]["role"] = "assistant"
            wire = observe.Wire()
            wire.post = lambda *args, raw=raw, **kwargs: raw
            self.assertIs(
                wire(trial.ENDPOINT + "/chat/completions", prior.direct_payload("hello")), raw
            )
            self.assertTrue(wire.flags[0])

    def test_operations(self):
        from tests.test_shared_pool import LOOK, NOTE, READ, rows
        from tests.test_summary_command import GOOD, SummaryCommands

        retry = rows(SummaryCommands().run_trial(["!"] + GOOD), "send")
        self.assertEqual(retry[1]["role"]["kind"], "repair")
        self.assertEqual(
            *["Your normal reply" in x["payload"]["messages"][0]["content"] for x in retry[:2]]
        )
        for prompt in (NOTE, READ, LOOK):
            trace = SummaryCommands().run_trial([prompt] + GOOD)
            self.assertEqual(trace["run"]["status"], "completed")
            self.assertEqual(trace["balance"]["dispatched"], 12)
            sends = rows(trace, "send")
            self.assertEqual(sends[0]["role"], sends[1]["role"])
            if prompt == NOTE:
                self.assertTrue(rows(trace, "workspace")[0]["result"]["shared"])
                second = sends[2]["payload"]["messages"][0]["content"]
                self.assertIn("Keep the updated count.", second)
                self.assertEqual(
                    "Your normal reply" in second,
                    "Your normal reply" in sends[0]["payload"]["messages"][0]["content"],
                )
            elif prompt == READ:
                self.assertIn("BX-40", rows(trace, "workspace")[0]["result"]["text"])
            else:
                self.assertIn(
                    "Answer now without another lookup",
                    sends[1]["payload"]["messages"][-1]["content"],
                )
                self.assertTrue(any(e["type"] == "document_lookup" for e in trace["run_events"]))

    def test_once(self):
        from benchmarks.long_papers.run import begin

        with TemporaryDirectory() as folder:
            dest = Path(folder) / "series"
            begin(dest)
            with self.assertRaises(FileExistsError):
                begin(dest)

    def test_refusal(self):
        wire = prior.Wire()
        with self.assertRaises(AssertionError):
            wire("invalid", {})
        self.assertTrue(wire.failed)


if __name__ == "__main__":
    import os
    import unittest

    import myrmia
    from tests import test_shared_pool, test_summary_command

    arm = os.environ["PAPER_ARM"]
    expected = "B" if arm == "B" else "A"
    assert Path(myrmia.__file__).resolve().parents[1].name == expected
    data, result = rehearsal(arm, Path.cwd())
    assert data["answer"]
    if arm != "D":
        assert result["revised_attempts"] == (6 if arm == "B" else 0)
        suite = unittest.TestSuite(
            unittest.defaultTestLoader.loadTestsFromModule(module)
            for module in (test_summary_command, test_shared_pool)
        )
        suite.addTest(LongPapers("test_operations"))
        assert unittest.TextTestRunner().run(suite).wasSuccessful()
