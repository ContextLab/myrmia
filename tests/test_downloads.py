"""Named downloads and Finder integration without touching the user's desktop."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from myrmia import downloads
from myrmia.board import change
from tests.helpers import Scenario


class Downloads(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "Downloads" / "Myrmia"
        self.source = Path(tmp.name) / "résumé.csv"
        self.source.write_text("A,B")
        for override in (
            patch.object(downloads, "MAC", True),
            patch.object(downloads, "FOLDER", self.folder),
        ):
            override.start()
            self.addCleanup(override.stop)

    def test_reuse_matching_file_and_keep_existing_copies(self):
        downloads.handle(self.source, reveal=False)
        downloads.handle(self.source, reveal=False)
        self.assertEqual(list(self.folder.iterdir()), [self.folder / self.source.name])
        self.source.write_text("C,D")
        result = downloads.handle(self.source, reveal=False)
        self.assertEqual(result["name"], "résumé (2).csv")
        self.assertEqual((self.folder / self.source.name).read_text(), "A,B")
        self.assertEqual((self.folder / result["name"]).read_text(), "C,D")

    @patch("myrmia.downloads.subprocess.run")
    def test_select_original_then_matching_copy(self, cmd):
        downloads.handle(self.source, reveal=True)
        self.assertEqual(cmd.call_args.args[0], ["/usr/bin/open", "-R", str(self.source)])
        self.assertFalse(self.folder.exists())
        downloads.handle(self.source, reveal=False)
        downloads.handle(self.source, reveal=True)
        self.assertEqual(
            cmd.call_args.args[0], ["/usr/bin/open", "-R", str(self.folder / self.source.name)]
        )
        cmd.side_effect = OSError
        with self.assertRaisesRegex(ValueError, "Finder could not reveal"):
            downloads.handle(self.source, reveal=True)

    def test_skip_symlink_and_reject_empty_file(self):
        self.folder.mkdir(parents=True)
        (self.folder / self.source.name).symlink_to(self.source)
        self.assertEqual(downloads.handle(self.source, reveal=False)["name"], "résumé (2).csv")
        self.source.write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "empty"):
            downloads.handle(self.source, reveal=False)

    def test_only_recorded_run_outputs_can_be_revealed(self):
        with Scenario() as sc, patch("myrmia.downloads.subprocess.run") as cmd:
            rid = sc.controller.submit("example")
            root = Path(sc.state_dir, "runs", rid)
            (root / "versions").mkdir()
            (root / "versions" / "result.txt").write_text("unrecorded")
            for path in (
                "versions/result.txt",
                "inputs/a.txt",
                "versions/../../myrmia.db",
                str(self.source),
            ):
                with self.assertRaises(ValueError):
                    change(sc.controller, "/api/reveal", dict(run_id=rid, path=path))
            cmd.assert_not_called()
