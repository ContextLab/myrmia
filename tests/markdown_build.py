"""Exercise the gallery renderer with the docs extra installed."""

import json
import unittest
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock

from docs.conf import gallery_content, gallery_dependency, gallery_examples


class Elements(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.tags = []
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class GalleryMarkdownTests(unittest.TestCase):
    def test_nested_prose_and_fences(self):
        raw = {
            "prompt": "Choose **one**.\n- A\n- B",
            "description": "A `sample`",
            "steps": [
                {"note": "Step *one*", "text": "```md\n**Explanation**\n```"},
                {"text": "```javascript\nif (n < 2) return n;\n```"},
            ],
            "versions": [
                {"commentary": "Test", "afterword": "Done", "takeaway": "Read the *result*."},
            ],
        }
        example = gallery_content([raw])[0]
        self.assertNotIn("promptHtml", raw)
        self.assertEqual(example["prompt"], raw["prompt"])
        self.assertIn("<strong>one</strong>", example["promptHtml"])
        self.assertIn("<li>A</li>", example["promptHtml"])
        self.assertIn("<code>sample</code>", example["descriptionHtml"])
        first, second = example["steps"]
        self.assertIn("<em>one</em>", first["noteHtml"])
        self.assertIn("<strong>Explanation</strong>", first["textHtml"])
        self.assertIn('<pre><code class="language-javascript">if (n &lt; 2)', second["textHtml"])
        version = example["versions"][0]
        self.assertIn("<p>Test</p>", version["commentaryHtml"])
        self.assertIn("<p>Done</p>", version["afterwordHtml"])
        self.assertIn("<em>result</em>", version["takeawayHtml"])

    def test_source_and_traces_stay_literal(self):
        for text in [
            "<!DOCTYPE html><html></html>",
            "<style>p { display: none }</style>",
            ".box { color: red }",
            "function filter(rows) { return rows; }",
            "const value = 'secret';",
            '{"status": "ok"}',
            '[{"action": "inspect"}]',
            '1. inspect · #status\n{"text":"OK"}',
            "Opened isolated Chromium\n1. click · #export",
            "PASS filters\nFAIL download",
        ]:
            with self.subTest(text=text):
                self.assertEqual(gallery_content({"text": text}), {"text": text})
        result = gallery_content({"text": "Look *here*", "code": True, "note": "A *note*"})
        self.assertNotIn("textHtml", result)
        self.assertIn("<em>note</em>", result["noteHtml"])

    def test_untrusted_content_is_inert(self):
        text = (
            '<img src=x onerror="alert(1)">\n<script>alert(1)</script>\n'
            '![<svg onload="alert(1)">](https://example.org/pixel)\n'
            "[click](javascript:alert(1)) [bad](java&#x73;cript:alert(1)) "
            "[unsafe](data:text/html,alert) [local](file:///tmp/f) "
            "[network](//example.org) [safe](https://example.org/)\n"
            "```html\n</code></pre><script>alert(1)</script>\n```"
        )
        result = gallery_content({"note": text, "noteHtml": "<iframe>", "textHtml": "<script>"})
        self.assertNotIn("textHtml", result)
        tags = Elements(result["noteHtml"]).tags
        self.assertEqual(
            [attrs for tag, attrs in tags if tag == "a"], [{"href": "https://example.org/"}]
        )
        self.assertTrue(all(tag in {"p", "br", "a", "pre", "code"} for tag, _ in tags))

    def test_page_payload_round_trip(self):
        app = SimpleNamespace(env=Mock())
        gallery_dependency(app, "index", [])
        app.env.note_dependency.assert_not_called()
        gallery_dependency(app, "gallery", [])
        app.env.note_dependency.assert_called_once_with("gallery.json", docname="gallery")
        raw = [{"description": '“中文” "></div><script>alert(1)</script>'}]
        context = {"body": ""}
        with TemporaryDirectory() as app.srcdir:
            Path(app.srcdir, "gallery.json").write_text(json.dumps(raw))
            gallery_examples(app, "gallery", None, context, None)
        [(tag, attrs)] = Elements(context["body"]).tags
        self.assertEqual(tag, "div")
        [record] = json.loads(attrs["data-examples"])
        self.assertEqual(record["description"], raw[0]["description"])
        self.assertNotIn("<script>", record["descriptionHtml"])


if __name__ == "__main__":
    unittest.main()
