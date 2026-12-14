"""Verify the concordance against the original books without requiring a model."""

import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from examples.books import novels
from examples.gallery import ozatlas
from examples.oz.prepare import EDITIONS


class AtlasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = ozatlas.index()

    def test_all_chapters_and_excerpts(self):
        self.assertEqual(len(self.data["books"]), 14)
        totals = [0] * len(self.data["names"])
        chapters = 0
        for (name, text), (edition, count), book in zip(
            novels(full=True).items(), EDITIONS, self.data["books"], strict=True
        ):
            self.assertEqual(book["title"], name[3:-4])
            self.assertEqual(book["url"], f"https://www.gutenberg.org/ebooks/{edition}")
            self.assertEqual(len(book["chapters"]), count)
            for i, chapter in enumerate(book["chapters"], 1):
                chapters += 1
                body = text.split(f"Chapter {i}\n", 1)[1].split(f"Chapter {i + 1}\n")[0].strip()
                title, body = body.split("\n\n", 1)
                self.assertEqual(chapter["title"], title)
                for j, character in enumerate(self.data["names"]):
                    mentions = re.findall(rf"(?<!\w){character}(?!\w)", body, re.I)
                    self.assertEqual(chapter["n"][j], len(mentions))
                    totals[j] += len(mentions)
                    quote = chapter["q"][j]
                    self.assertIn(quote, body)
                    self.assertEqual(bool(mentions), bool(quote))
                    if quote:
                        self.assertIn(character.lower(), quote.lower())
        self.assertEqual(chapters, 341)
        self.assertEqual(totals, [2581, 1475, 1324, 351, 479, 633])

    def test_data_is_inert_and_compact(self):
        html = "<html><head></head><body></body></html>"
        page = ozatlas.embed(html, {"quote": "</script><script>alert(1)</script>"})
        self.assertEqual(page.count("<script>"), 1)
        self.assertEqual(page.count("</script>"), 1)
        self.assertLess(len(ozatlas.embed(html, self.data).encode()), 210000)

    def test_extract_requested_fragment_only(self):
        source = "```html\n<html><style>.a{color:red}</style><script>draw()</script></html>\n```"
        self.assertEqual(ozatlas.fragment(source, "design"), ".a{color:red}")
        self.assertEqual(ozatlas.fragment(source, "interaction"), "draw()")
        with self.assertRaises(ValueError):
            ozatlas.fragment("<script>a()</script><script>b()</script>", "interaction")

    def test_controller_uses_both_handoffs(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            parts = {"design": "body{color:green}", "interaction": "console.log(oz.names)"}
            with patch.object(ozatlas, "request", side_effect=lambda role, *args: parts[role]):
                page = ozatlas.team(folder, None, self.data)
            self.assertEqual(page, ozatlas.assemble(parts, self.data))
            events = json.loads((folder / "trace.json").read_text())
            owners = {
                event["task_id"].split(":")[-1]
                for event in events
                if event["type"] == "artifact_published"
            }
            self.assertEqual(owners, {"design", "interaction", "page"})

    def test_replay_requires_exact_cached_input(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                ozatlas.request("solo", folder, None)
            record = dict(
                prompt=ozatlas.BRIEF, system="", model=ozatlas.MODEL, text="<html></html>"
            )
            ozatlas.save(folder / "solo.json", record)
            self.assertEqual(ozatlas.request("solo", folder, None), record["text"])
            ozatlas.save(folder / "solo.json", {**record, "prompt": "different brief"})
            with self.assertRaisesRegex(ValueError, "fresh output folder"):
                ozatlas.request("solo", folder, None)

    def test_feedback_must_match_recorded_source(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            reply = dict(
                prompt="Review the script\n\nlet word = 'Dorothy'",
                text=json.dumps([dict(before="'Dorothy'", after="search.value")]),
                error="",
                model=ozatlas.MODEL,
            )
            ozatlas.save(folder / "highlight.json", reply)
            with patch.object(ozatlas, "request", return_value="let word = 'Dorothy'"):
                self.assertEqual(
                    ozatlas.handoff(folder, "interaction", None), "let word = search.value"
                )
            with patch.object(ozatlas, "request", return_value="var word = 'Dorothy'"):
                with self.assertRaisesRegex(ValueError, "Stale"):
                    ozatlas.handoff(folder, "interaction", None)

    def test_scope_duplicate_search_expression_to_requested_declaration(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            script = "var sv=input.value;\nvar search=input.value;"
            reply = dict(
                prompt="Review declaration var sv=\n\n" + script,
                text=json.dumps([dict(before="input.value", after="input.value||name")]),
                error="",
                model=ozatlas.MODEL,
            )
            ozatlas.save(folder / "fallback.json", reply)
            with patch.object(ozatlas, "request", return_value=script):
                self.assertEqual(
                    ozatlas.handoff(folder, "interaction", None),
                    "var sv=input.value||name;\nvar search=input.value;",
                )
