"""Live board demo, original source integrity and question-led follow-ups."""

import json
import tempfile
import unittest
from pathlib import Path

from examples.books import novels
from myrmia import Client, DocumentOptions, Job, PassageIndex
from myrmia.reading import openings


class ReadingTests(unittest.TestCase):
    def test_offline_replay(self):
        from benchmarks.discovery import OZ, replay

        path = Path(__file__).resolve().parents[1] / "docs/assets/discovery.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        replay(novels(True), OZ, rows)
        self.assertNotIn("Chopfyt", str(rows[1]["searches"][:2]))
        self.assertNotIn("P04187", rows[0]["calls"][0]["sources"])
        self.assertIn("P04187", rows[1]["calls"][1]["sources"])
        self.assertIn("I married Chopfyt", rows[1]["calls"][-1]["reply"])

    def test_zip_time_probe(self):
        from benchmarks.discovery import check_zip_times

        check_zip_times()

    def test_bundled_excerpts_and_saved_search(self):
        starts = openings()
        self.assertEqual(
            starts, {k: t[:4400].rsplit(" ", 1)[0] for k, t in list(novels(True).items())[:3]}
        )
        with tempfile.TemporaryDirectory() as tmp, Client(tmp) as client:
            run = client.reading().wait(30)
            self.assertEqual(run.status, "completed")
            state = run.snapshot()
            self.assertEqual(state["run"]["calls_made"], 18)
            self.assertEqual(sum(bool(t["document"]) for t in state["tasks"]), 17)
            (report,) = run.artifacts()
            self.assertEqual(report.name, "references.txt")
            for (name, t), count in zip(starts.items(), [13, 0, 5]):
                self.assertEqual(t.count("Dorothy"), count)
                self.assertIn(f"{name} · {count} mentions", report.read_text())
            self.assertIn("Byte 1759 · Dorothy Gale", report.read_text())
            self.assertTrue(any(e["type"] == "document_lookup" for e in run.events()))
            self.assertEqual(run.passage_index().passages, PassageIndex(starts).passages)
            original = Path(
                tmp, "runs", run.id, "inputs", state["run"]["root_task_id"], next(iter(starts))
            )
            original.write_text("changed")
            with self.assertRaisesRegex(ValueError, "changed"):
                run.passage_index()

    def test_trailing_whitespace_has_a_file_digest(self):
        with tempfile.TemporaryDirectory() as tmp, Client(tmp) as client:
            worker = client.scripted("read", lambda request: "ok")
            content = "item" + " " * 2000
            run = client.submit(
                Job(
                    "read",
                    worker,
                    "ok",
                    files={"book": content},
                    documents=DocumentOptions(section_bytes=1100),
                )
            )
            self.assertTrue(run.passage_index().search("item"))
            original = Path(
                tmp, "runs", run.id, "inputs", run.snapshot()["run"]["root_task_id"], "book"
            )
            original.write_text(content + " ")
            with self.assertRaisesRegex(ValueError, "changed"):
                run.passage_index()

    def test_followup_can_overflow_without_losing_the_answer(self):
        idx = PassageIndex({"intro": "a passage"})
        calls = []

        def reply(prompt):
            calls.append(prompt)
            return json.dumps(["🌈" * 120]) if len(calls) == 1 else "answer"

        result = idx.investigate("passage", reply, prompt_bytes=1500)
        self.assertEqual(result.answer, "answer")
        self.assertEqual(len(calls), 2)
        self.assertIn("Answer only", calls[-1])
        for bad in [{"workers": 1.5}, {"section_bytes": 128.5}, {"workers": True}]:
            with self.assertRaises(ValueError):
                PassageIndex({"title": "text"}, **bad)
        with self.assertRaises(ValueError):
            idx.search("word", 2.5)
        with self.assertRaises(ValueError):
            idx.investigate("passage", self.fail, prompt_bytes=1.5)

    def test_parallel_order_and_exact_unicode_locations(self):
        docs = {
            "b": "Chapter 2\n\n" + ("Another line 🌈!\n" * 40),
            "a": "Chapter I\nA résumé.\nChapter II\nMore.",
        }
        index = PassageIndex(docs, section_bytes=128)
        self.assertEqual(index.passages, PassageIndex(docs, section_bytes=128, workers=1).passages)
        for p in index.passages:
            raw = docs[p.file].encode()
            self.assertEqual(p.text.encode(), raw[p.start : p.end])
            self.assertEqual(p.line, 1 + raw[: p.start].count(b"\n"))
            self.assertEqual(p.last_line, 1 + raw[: p.end - 1].count(b"\n"))
        self.assertEqual(index.search("résumé")[0].heading, "Chapter I")

    def test_model_can_find_a_new_file(self):
        idx = PassageIndex(
            {"a": "The architect was Derya.", "b": "Derya designed the reading room."}
        )
        prompts = []

        def complete(prompt):
            prompts.append(prompt)
            if len(prompts) == 1:
                self.assertNotIn("reading room", prompt)
                return '```json\n[{"query":"Derya designed"}]\n```'
            self.assertIn("reading room", prompt)
            return "The reading room [P00002] [P99999]."

        result = idx.investigate("Who was the architect?", complete, rounds=1)
        self.assertEqual(result.searches[-1], ("Derya designed",))
        self.assertEqual([p.file for p in result.citations], ["b"])
        self.assertEqual(result.unknown_ids, ["P99999"])
        self.assertEqual(len(prompts), 2)

    def test_boundaries_and_bad_model_output(self):
        idx = PassageIndex({"intro": "passage one", "end": "passage two"})
        for bad in ["not JSON", "[]", json.dumps([None, "", 1]), '["passage"]']:
            calls = []
            answer = idx.investigate(
                "passage", lambda prompt: calls.append(prompt) or bad, rounds=4, prompt_bytes=520
            )
            self.assertEqual(len(calls), 2)
            self.assertTrue(all(len(c.encode()) <= 520 for c in calls))
            self.assertEqual(answer.searches, (("passage",),))
        self.assertFalse(idx.investigate("missing", self.fail).sources)
        for kwargs in ({"rounds": 5}, {"prompt_bytes": 5}):
            with self.assertRaises(ValueError):
                idx.investigate("passage", self.fail, **kwargs)
