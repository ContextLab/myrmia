"""The reviewer-only controls must differ solely in their stated variables."""

import json
from pathlib import Path
import unittest
from benchmarks import group_review


class Paired(unittest.TestCase):
    def test_controlled_changes(self):
        here = Path(__file__).resolve().parents[1]
        from unittest.mock import patch

        with (
            patch.object(group_review, "WALK", here / group_review.WALK),
            patch.object(group_review, "PROTOCOL", here / group_review.PROTOCOL),
        ):
            tasks = group_review.probes()
        self.assertEqual(list(tasks), ["0A", "0B", "1B", "1A", "2A", "2B", "3B", "3A"])

        def text(key):
            return tasks[key]["messages"][0]["content"]

        baseline = text("0A")
        extra = text("0B")[len(baseline) :]
        self.assertTrue(extra.startswith("\n\nCheck independently."))
        for i in range(4):
            self.assertEqual(text(f"{i}B"), text(f"{i}A") + extra)

        def phrase(s):
            return json.dumps(s)[1:-1]

        self.assertEqual(text("1A"), baseline.replace("Baguette,7", "Baguette,8", 1))
        a, b = "08:30,002,Mei", "08:30,008,Mei"
        self.assertEqual(
            text("2A"), baseline.replace(phrase(a + "\n" + b), phrase(b + "\n" + a), 1)
        )
        self.assertEqual(text("3A"), baseline.replace(phrase('\n09:00,016,"Lee, Jo"'), "", 1))

    def test_wall_clock(self):
        import signal
        import time
        from unittest.mock import patch

        if not hasattr(signal, "setitimer"):
            self.skipTest("The live observer requires a POSIX timer")
        before = signal.getsignal(signal.SIGALRM)
        with (
            patch.object(group_review, "request", side_effect=lambda *args: time.sleep(1)),
            self.assertRaises(TimeoutError),
        ):
            group_review.call({}, None, "fixture", seconds=0.03)
        self.assertEqual(signal.getsignal(signal.SIGALRM), before)
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL)[0], 0)

    def test_incomplete_transport(self):
        from http.client import HTTPResponse
        from io import BytesIO
        from tempfile import TemporaryDirectory
        from unittest.mock import Mock, patch

        sock = Mock()
        sock.makefile.return_value = BytesIO(b"HTTP/1.1 200 OK\r\nContent-Length: 3\r\n\r\n{}")
        response = HTTPResponse(sock)
        response.begin()
        with TemporaryDirectory() as root, patch.object(group_review, "HTTPConnection") as conn:
            conn.return_value.getresponse.return_value = response
            with self.assertRaisesRegex(AssertionError, "Incomplete HTTP"):
                group_review.request({}, Path(root), "fixture")
            self.assertEqual((Path(root) / "fixture.raw").read_bytes(), b"{}")
