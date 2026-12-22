"""Live board demo, original source integrity and question-led follow-ups."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode
from urllib.request import urlopen

from examples.books import novels
from myrmia import Client, DocumentOptions, Job, PassageIndex
from myrmia.board import add_reading, change
from myrmia.reading import openings, unpack


class ReadingTests(unittest.TestCase):
    def setUp(self):
        # Isolate this legacy unit test from the production study launcher.
        from tests.study_fixtures import archived_functions, READING

        archived_functions(self, READING)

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

    def test_standalone_markdown_answer_uses_entire_published_text(self):
        from tests.test_models import reply

        body = "    indented code\n\n" + "**Markdown response** " * 40 + "\n\n## Last line"
        with tempfile.TemporaryDirectory() as tmp:
            with (
                Client(tmp) as client,
                patch("myrmia.documents._get_json", return_value={}),
                patch(
                    "myrmia.workers.openai_compat._post_json",
                    side_effect=[reply(body), reply("PASS " + json.dumps(body))],
                ) as post,
            ):
                worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
                run = client.submit_prompt("Write report.md.", worker=worker, max_calls=2).wait(5)
                self.assertEqual(run.status, "completed")
                self.assertEqual(post.call_count, 2)
                rid = run.id
            with Client(tmp) as client:
                reopened = client.run(rid)
                [file] = reopened.artifacts()
                self.assertEqual(file.name, "report.md")
                self.assertEqual(file.read_bytes(), body.encode())
                state = reopened.snapshot()
                [task] = state["tasks"]
                add_reading(client._store, state, task["id"])
                self.assertEqual(task["summary_text"], body)
                self.assertEqual(task["reading"]["children"], [])

    def test_unregistered_markdown_is_not_a_publication(self):
        with tempfile.TemporaryDirectory() as tmp, Client(tmp) as client:
            path = Path(tmp, "runs", "example", "artifacts", "id", "report.md")
            path.parent.mkdir(parents=True)
            body = "    indented code\n\n" + "**Markdown response** " * 40 + "\n\n## Last line"
            path.write_text(body)
            task = dict(
                id="one",
                run_id="example",
                status="done",
                document=None,
                digest=None,
                parent_id=None,
            )
            detail = dict(attempt="id", files=["artifacts/id/report.md"])
            state = dict(
                tasks=[task],
                events=[dict(task_id="one", type="artifact_published", detail=json.dumps(detail))],
            )
            add_reading(client._store, state, "one")
            self.assertNotIn("summary_text", task)
            self.assertNotIn("reading", task)

    def test_card_loads_only_its_published_inputs_in_plan_order(self):
        with tempfile.TemporaryDirectory() as tmp, Client(tmp) as client:
            run = client.reading().wait(30)
            store = client._store

            def snapshot(key):
                state = store.snapshot(run.id)
                add_reading(store, state, run.id + ":" + key)
                return {t["id"].split(":")[-1]: t for t in state["tasks"]}

            tasks = snapshot("doc-000005")
            merge = tasks["doc-000005"]
            self.assertEqual(
                merge["reading"]["children"], [run.id + ":doc-000004", run.id + ":doc-000003"]
            )
            self.assertEqual(
                {k for k, t in tasks.items() if "summary_text" in t},
                {"doc-000005", "doc-000004", "doc-000003"},
            )
            self.assertNotIn("passage", merge["reading"])
            self.assertEqual(len(merge["oz"][0]["offsets"]), 13)
            self.assertIn("gray Kansas prairie", merge["summary_text"])
            self.assertIn("cyclone lifts the house", merge["summary_text"])
            self.assertEqual(merge["summary_text"].count("2764"), 1)
            self.assertIn("Tip carves", snapshot("doc-000010")["doc-000010"]["summary_text"])
            self.assertIn(
                "resting in his berth", snapshot("doc-000015")["doc-000015"]["summary_text"]
            )
            self.assertFalse(any("reading" in t for t in snapshot("missing").values()))
            self.assertFalse(any("reading" in t for t in store.project_snapshot()["tasks"]))
            root = snapshot("references")
            self.assertEqual(root["references"]["reading"]["children"], [run.id + ":doc-000017"])

            state = store.snapshot(run.id)
            leaf = next(t for t in state["tasks"] if t["id"].endswith(":doc-000003"))
            leaf["status"] = "ready"  # Reopened, with an older publication in history.
            add_reading(store, state, leaf["id"])
            self.assertNotIn("summary_text", leaf)
            meta = json.loads(leaf["document"])
            raw = openings()[meta["file"]].encode()
            self.assertEqual(leaf["reading"]["passage"].encode(), raw[meta["start"] : meta["end"]])
            path = Path(
                tmp, "runs", run.id, "inputs", run.snapshot()["run"]["root_task_id"], meta["file"]
            )
            path.write_text("Replacement content")
            task = snapshot("doc-000003")["doc-000003"]
            self.assertIn("source_error", task["reading"])
            self.assertNotIn("passage", task["reading"])
            self.assertIn("summary_text", task)

    def test_oz_downloads_match_the_story_on_old_and_new_cards(self):
        with tempfile.TemporaryDirectory() as tmp, Client(tmp) as client:
            run = client.reading().wait(30)
            task_id = run.id + ":doc-000005"
            published = next(
                e["detail"]
                for e in run.events()
                if e["type"] == "artifact_published" and e["task_id"] == task_id
            )
            path = published["files"][0]
            file = run.file(path)
            story = file.read_text()
            self.assertIn("13 mentions of Dorothy", story)
            self.assertIn("cyclone lifts the house", story)
            old = json.dumps(unpack(story)[0])
            downloads = Path(tmp, "saved")
            with (
                client.board() as url,
                patch("myrmia.downloads.MAC", True),
                patch("myrmia.downloads.FOLDER", downloads),
            ):
                for version in (story, old):
                    # Recreate a pre-upgrade artifact and its immutable receipt.
                    file.write_text(version)
                    with patch.object(client._store, "get_receipt", return_value=version):
                        query = urlencode(dict(run_id=run.id, path=path, download=1))
                        with urlopen(url + "/api/artifact/summary.txt?" + query) as response:
                            self.assertEqual(response.read().decode(), story)
                        args = dict(run_id=run.id, path=path)
                        saved = change(client._controller, "/api/download", args)
                        self.assertEqual((downloads / saved["name"]).read_text(), story)
                        self.assertEqual(file.read_text(), version)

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
