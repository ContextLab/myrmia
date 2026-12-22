"""No inference or held requests needed for intake diagnostic checks."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from benchmarks import intent as probe


def reply(content="[]"):
    return dict(
        model=probe.trial.MODEL,
        choices=[dict(finish_reason="stop", message=dict(content=content, role="assistant"))],
        usage=dict(prompt_tokens=45, completion_tokens=8, total_tokens=53),
    )


class Diagnostic(unittest.TestCase):
    def test_frozen_baselines(self):
        with patch.object(probe, "ROOT", Path(__file__).resolve().parents[1] / probe.ROOT):
            rows = probe.development()
        self.assertEqual(len(rows), 48)
        raw = (
            Path(__file__).resolve().parents[1] / probe.ROOT / "baseline-e5b2a02.json"
        ).read_bytes()
        self.assertEqual(
            probe.trial.digest(raw),
            "c0233677f59a431d801d4db0038dcf03b9bc7b99fa8641e93b9c921467734cf9",
        )
        literal = [probe.literal(r["goal"], r["inputs"]) for r in rows]
        for predictions, expected in [(json.loads(raw), [19, 1, 8]), (literal, [36, 2, 0])]:
            ok = [p == r["outputs"] for p, r in zip(predictions, rows, strict=True)]
            self.assertEqual([sum(part) for part in (ok[:36], ok[36:38], ok[38:])], expected)
        for row in rows:
            messages = probe.payload(row["goal"], row["inputs"])["messages"]
            self.assertEqual(
                messages,
                [
                    dict(
                        role="system",
                        content=probe.RULE + json.dumps(row["inputs"], ensure_ascii=False),
                    ),
                    dict(role="user", content=row["goal"]),
                ],
            )
            self.assertEqual(
                probe.guard(row["outputs"], row["goal"], row["inputs"]), row["outputs"]
            )

    def test_guard(self):
        raw = 'Use "A B.md". Save r/list.csv and "other file.txt".'
        names = ["r/list.csv", "other file.txt"]
        for x in [names[::-1], names * 2, ["invented.csv"], ["A B.md"], None]:
            self.assertIsNone(probe.guard(x, raw, ["a b.md"]))
        self.assertEqual(probe.guard(names, raw, ["A B.md"]), names)
        for text in ["Save foo+new.md.", "Save a.jſ.", "Save a.csv+more.md."]:
            self.assertEqual(probe.literal(text, []), [])
        for text in ["oops", "{}", "[3]", "null", '["a.md"] extra']:
            self.assertEqual(probe.score(probe.decode(text), []), "invalid")
        self.assertEqual(probe.score(["x.txt", "a.md"], ["a.md"]), "extra")
        self.assertEqual(probe.literal('Mark "done". Save "New list.md".', []), ["New list.md"])
        self.assertIsNone(probe.guard(["../new.txt"], "Save ../new.txt.", []))

    def test_fixed_comparison(self):
        rows = [dict(scores=dict(current="partial", guarded="exact"))] * 4
        self.assertEqual(
            probe.comparison(rows, "guarded"), dict(wins=4, losses=0, points=[100, 100, 100])
        )

    def test_public_fields(self):
        r = reply()
        r["system_fingerprint"] = "sentinel"
        with TemporaryDirectory() as root, patch.object(probe.service, "call", return_value=r):

            def observe():
                (Path(root) / "test.raw").write_text(json.dumps(r))
                return probe.observe(Path(root), "test", probe.payload("Hi", []))

            self.assertNotIn("sentinel", json.dumps(observe()))
            for obj, extra in [
                (r, dict(reasoning="sentinel")),
                (r["choices"][0], dict(done_reason="length")),
                (r["choices"][0]["message"], dict(reasoning="sentinel")),
                (r["choices"][0]["message"], dict(content=r'["\u003cthink\u003eprivate"]')),
                (r["choices"][0]["message"], dict(content=r'["sample<\/think>"]')),
                (r["choices"][0]["message"], dict(content=r'["\u003c\/analysis>"]')),
                (r["usage"], dict(prompt_tokens_details=[])),
                (r["usage"], dict(prompt_tokens=262144, total_tokens=262152)),
            ]:
                with patch.dict(obj, extra), self.assertRaises(AssertionError):
                    observe()
        with self.assertRaises(ValueError):
            probe.envelope('{"usage":{},"usage":{}}')
        self.assertIsNone(probe.decode(r'["\ud800"]'))

    def test_stops(self):
        with (
            TemporaryDirectory() as root,
            patch.object(probe, "PLAN", Path(__file__)),
            patch.object(probe, "clean"),
            patch.object(probe.service, "verify_service", return_value=dict(active=[{}])),
            patch.object(probe.trial, "loaded"),
            patch.object(probe.service, "call", side_effect=TimeoutError) as send,
        ):
            out = Path(root) / "new"
            rows = [dict(goal="test", inputs=[], outputs=[])] * 3
            with self.assertRaises(TimeoutError):
                probe.run(rows, out, "abc")
            self.assertEqual(send.call_count, 1)
            self.assertEqual(json.loads((out / "stop.json").read_bytes())["item"], "00")
            with self.assertRaises(FileExistsError):
                probe.run(rows, out, "abc")
            self.assertEqual(send.call_count, 1)
            with self.assertRaises(ValueError):
                probe.load("held", out / "stop.json")
