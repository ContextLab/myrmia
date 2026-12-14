"""Verify the curated gallery records against their prompts and browser reports."""

import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.gallery import ozatlas, workshop
from examples.gallery.briefs import BRIEFS
from examples.gallery.compare import compare, load
from examples.gallery.revise import revise
from examples.gallery.studio import attach
from myrmia.artifacts import apply_edits, html_document


class GalleryTests(unittest.TestCase):
    def test_published_snapshots(self):
        path = Path(__file__).resolve().parents[1] / "docs" / "gallery.json"
        pieces = json.loads(path.read_text(encoding="utf-8"))
        briefs = {**BRIEFS, **workshop.BRIEFS, "ozatlas": ozatlas.BRIEF}
        self.assertCountEqual([p["id"] for p in pieces], briefs)
        suite_dir = path.parents[1] / "examples" / "gallery"
        suite = hashlib.sha256(
            (suite_dir / "check.py").read_bytes() + (suite_dir / "lab_checks.py").read_bytes()
        ).hexdigest()
        images = set()
        for piece in pieces:
            with self.subTest(title=piece["title"]):
                self.assertTrue(piece["model"])
                self.assertTrue(piece["steps"])
                self.assertTrue(all(s["title"] and s["note"] for s in piece["steps"]))
                versions = [v["name"] for v in piece["versions"]]
                self.assertEqual(versions, ["Myrmia", "One call"])
                self.assertEqual(piece["prompt"], briefs[piece["id"]])
                self.assertIn(piece["decision"]["route"], ("single", "split", "fallback"))
                self.assertTrue(piece["decision"]["note"])
                self.assertEqual(piece["flow"][1][0]["state"], "decision")
                stages = sum(piece["flow"], [])
                self.assertEqual((stages[0]["label"], stages[-1]["label"]), ("Prompt", "Compare"))
                self.assertCountEqual([n["version"] for n in stages if n.get("version")], versions)
                self.assertCountEqual(
                    [i for n in stages for i in n["steps"]], range(len(piece["steps"]))
                )
                for i, stage in enumerate(stages):
                    self.assertTrue(stage["commentary"].strip())
                    self.assertTrue(all(0 <= parent < i for parent in (stage.get("parents") or [])))
                images.update(
                    item["image"] for item in stages + piece["versions"] if "image" in item
                )
                team, solo = piece["versions"]
                expected_suite = suite
                if piece["id"] not in BRIEFS:
                    name = "ozatlas.py" if piece["id"] == "ozatlas" else "workshop_checks.py"
                    expected_suite = hashlib.sha256((suite_dir / name).read_bytes()).hexdigest()
                self.assertEqual(team["suite"], expected_suite)
                self.assertEqual(team["task"], piece["id"])
                self.assertEqual(compare(solo, team)["missing"], [])
                original = html_document(solo["raw"])
                direct = (
                    ozatlas.embed(original, ozatlas.index())
                    if piece["id"] == "ozatlas"
                    else attach(piece["id"], original)
                )
                self.assertEqual(direct, solo["source"])
                for version in piece["versions"]:
                    digest = hashlib.sha256(version["source"].encode("utf-8")).hexdigest()
                    self.assertEqual(digest, version["sha256"])
                    checks = version["checks"]
                    self.assertTrue(checks)
                    self.assertTrue(all(label and type(ok) is bool for label, ok in checks))
                    passed = sum(ok for _, ok in checks)
                    self.assertTrue(version["note"].startswith(f"{passed} of {len(checks)} "))
                    if passed < len(checks):
                        self.assertEqual(
                            version["status"],
                            "Direct response" if version is solo else "Partial result",
                        )
        screenshots = path.parent / "_static" / "gallery"
        self.assertEqual(images, {file.stem for file in screenshots.glob("*.png")})
        self.assertEqual(
            len(images),
            len({hashlib.sha256(file.read_bytes()).digest() for file in screenshots.glob("*.png")}),
        )

    def test_one_html_document(self):
        page = '<html><!-- </html> --><script>const tag="</html>"</script></html>'
        self.assertEqual(
            html_document("Here is the <html> code\n```html\n" + page + "\n```\n**Done**"), page
        )
        self.assertEqual(html_document(page + "\nA closing </html> tag"), page)
        for invalid in [
            page + page,
            "<!doctype html>a<!doctype html>b",
            "```html\n<b>one</b>\n```\n```html\n<b>two</b>\n```",
        ]:
            with self.assertRaises(ValueError):
                html_document(invalid)

    def test_edits_are_anchored_to_original(self):
        def apply(text, *changes):
            return apply_edits(text, json.dumps([dict(before=a, after=b) for a, b in changes]))

        self.assertEqual(apply("a b", ("a", "b"), ("b", "x")), "b x")
        for changes in [[("z", "a")], [("aa", "x")], [("ab", "c"), ("bc", "d")], [("b", "b")]]:
            with self.assertRaises(ValueError):
                apply("aaabc", *changes)

    def test_version_collision_before_inference(self):
        with TemporaryDirectory() as folder:
            base = Path(folder)
            (base / "old.layout.json").touch()
            for version in ("team", "old", "../other"):
                with self.assertRaises(ValueError):
                    revise("atlas", base, None, {"layout": "test"}, version=version, patch=True)
            (base / "old.html").write_text("changed")
            (base / "old.checks.json").write_text('{"sha256":"stale"}')
            with self.assertRaisesRegex(ValueError, "Stale"):
                load(base, "old")

    def test_losing_evidence_is_never_a_gain(self):
        def data(*checks):
            return dict(task="test", suite="s", checks=checks)

        a = ("download", True)
        b = ("style", True)
        for before in [data(a, a), data(a, ("export", False))]:
            self.assertEqual(compare(before, data(a, b))["decision"], "Hold for review")
        with self.assertRaises(ValueError):
            compare(data(a), dict(data(a, b), suite="v2"))
