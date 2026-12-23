"""The offline reader needs no model service or real paper for these checks."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from benchmarks import queued_trial as trial
from benchmarks.field_return.report import record, rows
from benchmarks.fixed_report import exposure
from benchmarks.long_papers import followup as reader
from myrmia import project
from tests.test_long_papers import rehearsal


class PaperReader(TestCase):
    def test_coverage(self):
        case = {"item": {"order": "ABD"}}
        case.update({k: {"status": "unattempted"} for k in "ABD"})
        scores = {"complete": False, "rows": [case]}
        terminal = {"case": "0-A", "claimed": False, "captures": {}}
        case["A"]["status"] = "stopped before dispatch"
        self.assertEqual(reader.coverage(scores, terminal)["0-D"], "unattempted")
        case["A"]["status"] = "before dispatch"
        case["B"]["status"] = "quarantined"
        terminal.update(case="0-B", claimed=True, captures={"0-A": "digest"})
        self.assertEqual(reader.coverage(scores, terminal)["0-B"], "quarantined")
        terminal["captures"].clear()
        with self.assertRaises(AssertionError):
            reader.coverage(scores, terminal)

    def test_archive(self):
        records = {"0-A": {"arm": "A", "status": "unattempted"}, "0-B": {"text": "</script><img>"}}
        self.assertEqual(record(reader.render(records)), records)
        self.assertNotIn("</script><img>", reader.render(records))
        with TemporaryDirectory() as folder:
            p = Path(folder) / "example.json"
            p.write_text("{}")
            with self.assertRaises(ValueError):
                reader.checked(p, trial.digest(b"[]"))

    def test_examples(self):
        text = "A guide inside a paper\n" + project.SHORT
        user = [{"role": "user", "content": text}]
        self.assertEqual(reader.instructions(user, text), [])
        self.assertIn(project.SHORT.strip(), reader.instructions(user, "paper"))
        for message, expected in [
            ('{"id":0,"found":false}', []),
            ('{"id":0,"found":false,"text":"ab","start":0}', [[0, 0, 2, "original", 1]]),
        ]:
            self.assertEqual(
                exposure([{"role": "user", "content": message}], {0: b"abc"}, {})["ranges"],
                expected,
            )
        self.assertEqual(
            reader.normalize("Local summary check · bytes 1–18"), "Local summary check · bytes 0–17"
        )
        self.assertEqual(reader.normalize("Read paper · bytes 1–18"), "Read paper · bytes 1–18")

    def test_handoffs(self):
        with TemporaryDirectory() as folder:
            data, _ = rehearsal("A", Path(folder))
        packet = reader.study.qasper.Packet("", "[E1] Blue 15 units.\n" * 2600, {}, set())
        reader.prepare(data, packet)
        self.assertEqual(data["steps"][-1]["review_of"], data["calls"] - 1)
        events = data["trace"]["events"]
        rows(events, "receive")[0]["model"] = "other"
        with self.assertRaises(AssertionError):
            reader.prepare(data, packet)

    def test_no_dispatch(self):
        data = {
            "calls": 0,
            "drafts": {},
            "trace": {
                "events": [{"kind": "not_sent", "data": {"call": "cancelled"}}],
                "run": None,
                "balance": {"dispatched": 0},
                "request": {},
                "files": [{"id": 0}],
                "tasks": [],
                "run_events": [],
            },
        }
        packet = reader.study.qasper.Packet("", "blue", {}, set())
        reader.prepare(data, packet)
        self.assertEqual(data["steps"], [])
        self.assertEqual(data["cancelled"], [{"call": "cancelled"}])
