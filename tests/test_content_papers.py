"""Public inputs and reference scores meet only after the model is finished."""

import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from benchmarks import short_papers as short
from benchmarks.spending import qasper
from examples.content.paper_run import observe
from examples.content.paper_scores import delivered, score
from examples.content.paper_report import build
from examples.content.serve import challenge
from contextlib import redirect_stdout


class PaperTests(unittest.TestCase):
    def test_only_full_identified_paragraphs_count_once(self):
        packet = qasper.Packet(
            "Which day?", "[E1] café\n\n[E2] café", {"E1": "café", "E2": "café"}, set()
        )
        source = short.request(packet).encode()
        last = source.index(b"[E2]")
        for intervals, seen in (
            ([(last + 1, len(source))], False),
            ([(last, len(source) - 1)], False),
            ([(last, len(source))], True),
            ([(0, len(source))], True),
        ):
            rows = delivered(packet, {"café", "missing"}, intervals)
            self.assertEqual(
                rows,
                [
                    dict(text="café", ids=["E1", "E2"], seen=seen),
                    dict(text="missing", ids=[], seen=False),
                ],
            )

    def test_observe_never_reads_keys_or_calls_a_scorer(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            cases = [
                dict(id=f"paper{i:02d}", request="Read this.", sources=[], window=4096)
                for i in (1, 2)
            ]
            (folder / "inputs.json").write_text(json.dumps(cases))
            with (
                patch("examples.content.paper_run.tokenizer"),
                patch(
                    "examples.content.paper_run.run", side_effect=[True, False, True, True]
                ) as trial,
            ):
                observe(folder)
            self.assertEqual(
                [(a.args[1], a.args[3]) for a in trial.call_args_list],
                [
                    (cases[0], "relate"),
                    (cases[0], "single"),
                    (cases[1], "single"),
                    (cases[1], "relate"),
                ],
            )
            self.assertEqual(
                json.loads((folder / "finished.json").read_text()),
                dict(cases=2, failures=[["paper01", "single"]]),
            )

    def test_early_scoring_rejected_before_reading_data(self):
        with (
            TemporaryDirectory() as tmp,
            patch("examples.content.paper_scores.short.verified") as read,
        ):
            with self.assertRaises(FileNotFoundError):
                score(Path(tmp))
            read.assert_not_called()

    def test_paper_report_linked_to_both_recordings(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            logs = folder / "recordings"
            logs.mkdir()
            events = [dict(action="result", text="answer")]
            row = dict(
                id="paper01",
                ids=dict(tokens=5750),
                title="A paper",
                prompt="Question?",
                references=["today"],
            )
            for mode in ("relate", "single"):
                (logs / (mode + "-paper01.jsonl")).write_text(json.dumps(events[0]) + "\n")
                summary = dict(answer=1, evidence=0)
                row[mode] = dict(
                    answer="answer",
                    delivery=[],
                    audit=dict(finished=True),
                    recording=short.hashed(json.dumps(events, sort_keys=True)),
                    malformed=False,
                    unmapped=0,
                    calls=1,
                    tokens=77,
                    max_input=62,
                    full=summary,
                    text=summary,
                )
            (folder / "scores.json").write_text(json.dumps([row]))
            with redirect_stdout(io.StringIO()):
                build(folder)
            self.assertEqual(len(challenge(logs)["relationships"]), 1)
            (logs / "single-paper01.jsonl").write_text('{"action":"failure"}\n')
            self.assertNotIn("relationships", challenge(logs))
