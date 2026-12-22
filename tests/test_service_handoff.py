"""No model or registered endpoint is used by these checks."""

import errno
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from benchmarks.spending import probe_transport as probe
from benchmarks.spending.checked_access import load


class Handoff(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)

    def check(self, handoff=True, seconds=60):
        return probe.check_port(self.path, time.monotonic() + seconds, handoff=handoff)

    def test_busy_port(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            with patch.object(probe, "PORT", s.getsockname()[1]):
                with self.assertRaises(OSError) as e:
                    self.check(False)
                self.assertEqual(e.exception.errno, errno.EADDRINUSE)
                self.assertEqual(load(self.path / "port.json")["busy"], 1)
                (self.path / "port.json").unlink()
                with self.assertRaises(TimeoutError):
                    self.check(seconds=0.05)
                self.assertFalse(load(self.path / "port.json")["ready"])
                with socket.create_connection(s.getsockname(), timeout=1) as peer:
                    with s.accept()[0] as accepted:
                        self.assertEqual(accepted.getpeername(), peer.getsockname())

    def test_released_listener(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            with (
                patch.object(probe, "PORT", s.getsockname()[1]),
                patch.object(probe.time, "sleep", side_effect=lambda _: s.close()),
            ):
                self.assertEqual(self.check(), 1)
            self.assertTrue(load(self.path / "port.json")["ready"])

    def test_limit(self):
        for deadline, expected in [(60, 45), (1.125, 1.125)]:
            with (
                self.subTest(deadline=deadline),
                patch.object(probe.socket, "socket") as sock,
                patch.object(probe.time, "monotonic") as clock,
                patch.object(probe.time, "sleep") as sleep,
            ):
                clock.return_value = 0

                def advance(dt):
                    clock.return_value += dt

                sleep.side_effect = advance
                sock.return_value.__enter__.return_value.bind.side_effect = OSError(
                    errno.EADDRINUSE, "busy"
                )
                with self.assertRaises(TimeoutError):
                    self.check(seconds=deadline)
                self.assertEqual(load(self.path / "port.json")["elapsed"], expected)
                (self.path / "port.json").unlink()

    def test_other_error(self):
        with patch.object(probe.socket, "socket") as sock:
            bind = sock.return_value.__enter__.return_value.bind
            bind.side_effect = OSError(errno.EINVAL, "bad bind")
            with self.assertRaises(OSError):
                self.check()
            bind.assert_called_once()

    def test_resource_expiry(self):
        with (
            patch.object(probe, "check_port", return_value=1),
            patch.object(
                probe, "resources", side_effect=[("80%", 33), ValueError("Resources")]
            ) as check,
            patch.object(probe.subprocess, "Popen") as launch,
        ):
            deadline = time.monotonic() + 5
            with (
                self.assertRaisesRegex(ValueError, "Resources"),
                probe.service(self.path, deadline, handoff=True),
            ):
                self.fail()
            self.assertEqual([c.args[1] for c in check.call_args_list], [deadline] * 2)
            launch.assert_not_called()

    def test_late_eligibility(self):
        with (
            patch.object(probe, "check_port", return_value=1),
            patch.object(probe, "resources", return_value=("80%", 33)),
            patch.object(probe.subprocess, "Popen") as launch,
            patch.object(probe.time, "monotonic", return_value=5),
        ):
            with (
                self.assertRaisesRegex(ValueError, "Expired before launch"),
                probe.service(self.path, 5, handoff=True),
            ):
                self.fail()
            launch.assert_not_called()
