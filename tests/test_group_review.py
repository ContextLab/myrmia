"""The reviewer-only controls must differ solely in their stated variables."""

import json
from pathlib import Path
import unittest
from benchmarks import group_review


class Paired(unittest.TestCase):
    def test_controlled_changes(self):
        here = Path(__file__).resolve().parents[1]
        from unittest.mock import patch

        with (
            patch.object(group_review, "WALK", here / group_review.WALK),
            patch.object(group_review, "PROTOCOL", here / group_review.PROTOCOL),
        ):
            tasks = group_review.probes()
        self.assertEqual(list(tasks), ["0A", "0B", "1B", "1A", "2A", "2B", "3B", "3A"])

        def text(key):
            return tasks[key]["messages"][0]["content"]

        baseline = text("0A")
        extra = text("0B")[len(baseline) :]
        self.assertTrue(extra.startswith("\n\nCheck independently."))
        for i in range(4):
            self.assertEqual(text(f"{i}B"), text(f"{i}A") + extra)

        def phrase(s):
            return json.dumps(s)[1:-1]

        self.assertEqual(text("1A"), baseline.replace("Baguette,7", "Baguette,8", 1))
        a, b = "08:30,002,Mei", "08:30,008,Mei"
        self.assertEqual(
            text("2A"), baseline.replace(phrase(a + "\n" + b), phrase(b + "\n" + a), 1)
        )
        self.assertEqual(text("3A"), baseline.replace(phrase('\n09:00,016,"Lee, Jo"'), "", 1))

    def test_wall_clock(self):
        import signal
        import time
        from unittest.mock import patch

        if not hasattr(signal, "setitimer"):
            self.skipTest("The live observer requires a POSIX timer")
        before = signal.getsignal(signal.SIGALRM)
        with (
            patch.object(group_review, "request", side_effect=lambda *args: time.sleep(1)),
            self.assertRaises(TimeoutError),
        ):
            group_review.call({}, None, "fixture", seconds=0.03)
        self.assertEqual(signal.getsignal(signal.SIGALRM), before)
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL)[0], 0)

    def test_incomplete_transport(self):
        from http.client import HTTPResponse
        from io import BytesIO
        from tempfile import TemporaryDirectory
        from unittest.mock import Mock, patch

        sock = Mock()
        sock.makefile.return_value = BytesIO(b"HTTP/1.1 200 OK\r\nContent-Length: 3\r\n\r\n{}")
        response = HTTPResponse(sock)
        response.begin()
        with TemporaryDirectory() as root, patch.object(group_review, "HTTPConnection") as conn:
            conn.return_value.getresponse.return_value = response
            with self.assertRaisesRegex(AssertionError, "Incomplete HTTP"):
                group_review.request({}, Path(root), "fixture")
            self.assertEqual((Path(root) / "fixture.raw").read_bytes(), b"{}")

    def test_matched_effort(self):
        from unittest.mock import patch

        here = Path(__file__).resolve().parents[1]
        with (
            patch.object(group_review, "WALK", here / group_review.WALK),
            patch.object(group_review, "PROTOCOL", here / group_review.PROTOCOL),
        ):
            original = group_review.probes()
            pairs = group_review.effort_probes()
        self.assertEqual(list(pairs), ["0N", "0M", "1M", "1N", "2N", "2M", "3M", "3N"])
        for label, payload in pairs.items():
            self.assertEqual(
                payload,
                dict(
                    original[label[0] + "A"],
                    reasoning_effort="medium" if label[1] == "M" else "none",
                    max_tokens=4096,
                ),
            )

    def test_observable_reply(self):
        msg = dict(role="assistant", content="FAIL reason", reasoning="private")
        row = dict(
            model=group_review.trial.MODEL,
            choices=[dict(message=msg, finish_reason="stop")],
            usage=dict(prompt_tokens=100, completion_tokens=2000, total_tokens=2100),
        )

        def observe():
            return group_review.public_result(row, dict(max_tokens=4096))

        self.assertEqual(observe(), "FAIL reason")
        from unittest.mock import patch

        for change in [
            dict(content=""),
            dict(refusal="no"),
            dict(function_call={"name": "other"}),
            dict(content="<think>private</think>FAIL"),
            dict(tool_calls=[{}]),
        ]:
            with patch.dict(msg, change), self.assertRaises(AssertionError):
                observe()

    def test_invalid_evidence(self):
        from unittest.mock import patch

        msg = dict(role="assistant", content="FAIL reason")
        counts = dict(prompt_tokens=90, completion_tokens=10, total_tokens=100)
        choice = dict(message=msg, finish_reason="stop")
        raw = dict(model=group_review.trial.MODEL, choices=[choice], usage=counts)
        with patch.dict(msg, content="FAIL The reasoning about the total is invalid."):
            self.assertEqual(group_review.public_result(raw, dict(max_tokens=4096)), msg["content"])
        with patch.dict(msg, content="FAIL The reasoning is unsupported by the source."):
            self.assertEqual(group_review.public_result(raw, dict(max_tokens=4096)), msg["content"])
        with patch.dict(msg, content="FAIL The reasoning is unsupported. The orders total seven."):
            self.assertEqual(group_review.public_result(raw, dict(max_tokens=4096)), msg["content"])
        for target, change in [
            (msg, dict(content="Reasoning is unsupported.")),
            (counts, dict(completion_tokens_details=dict(reasoning_tokens=10))),
            (msg, dict(content="This model does not support thinking.")),
            (msg, dict(content="Model does not support reasoning_effort.")),
            (msg, dict(content="Unsupported parameter:\nreasoning_effort")),
            (msg, dict(content="reasoning_effort is not allowed for this model")),
            (counts, dict(completion_tokens_details=dict(reasoning_tokens=11))),
            (counts, dict(prompt_tokens_details=dict(cached_tokens=-1))),
            (msg, dict(content="reasoning_effort medium is unsupported")),
            (msg, dict(content="<|channel|>analysis<|message|>internal")),
            (raw, dict(truncated=True)),
            (choice, dict(error="failure")),
        ]:
            with patch.dict(target, change), self.assertRaises(AssertionError):
                group_review.public_result(raw, dict(max_tokens=4096))
        for change, present, nonempty in [
            ({}, False, False),
            ({"thinking": ""}, True, False),
            ({"reasoning": "private"}, True, True),
        ]:
            with patch.dict(msg, change):
                self.assertEqual(
                    group_review.reasoning_summary(raw),
                    dict(separate_field=present, nonempty=nonempty, reported=None),
                )
