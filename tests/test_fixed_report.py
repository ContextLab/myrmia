"""Synthetic evidence only. See tests.fixed_browser for full private-record replay."""

import base64
from io import BytesIO
import json
import unittest
from zipfile import ZipFile

from benchmarks.fixed_report import archive, exposure, render


class Walkthrough(unittest.TestCase):
    def test_utf8_and_binary(self):
        original = {0: b"\r\nhello", 1: b"\x80\x02\x03"}
        view = {1: "a¿b".encode()}
        sample = dict(id=1, start=1, text="¿", next=3)
        sources = json.dumps(dict(count=2, files=[[1, "b"]], samples=[sample]))
        sent = [dict(role="assistant", content="\r\nhello"), dict(role="user", content=sources)]
        self.assertEqual(
            exposure(sent, original, view), dict(listed=[1], ranges=[[1, 1, 3, "derived", 2]])
        )
        with self.assertRaisesRegex(ValueError, "Source range"):
            exposure(sent, original, {1: b"unknown"})
        items = [dict(id=0, path="a/.hello"), dict(id=1, path="b/.hello")]
        with ZipFile(BytesIO(base64.b64decode(archive(items, original)["data"]))) as z:
            for item in items:
                self.assertEqual(z.read(item["path"]), original[item["id"]])

    def test_text_only(self):
        raw = {"value": "</script><b>untrusted & quoted</b>\r\n\u2028"}
        page = render(raw)
        data = page.split('id="data">', 1)[1].split("</script>", 1)[0]
        self.assertNotIn("<", data)
        self.assertEqual(json.loads(data), raw)
