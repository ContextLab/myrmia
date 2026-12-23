"""Offline checks for the private Ollama lifecycle. Never start a model."""

from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from benchmarks.long_papers import isolated_service as service


class Isolated(TestCase):
    def test_limits(self):
        base = dict(memory=42, unwired=40 * service.GIB, disk=20 * service.GIB)
        service.headroom(base, loading=True)
        for key in base:
            with self.subTest(key=key), self.assertRaises(ValueError):
                service.headroom({**base, key: base[key] - 1}, loading=True)
        service.headroom(dict(base, memory=15))
        with self.assertRaises(ValueError):
            service.headroom(dict(base, memory=14))

    def test_model(self):
        item = dict(name=service.trial.MODEL, context_length=262144, digest=service.trial.DIGEST)
        service.verify_active([item])
        for models in (
            [],
            [item, item],
            [dict(item, name="other")],
            [dict(item, model="other")],
            [dict(item, context_length=8192)],
            [dict(item, digest="wrong")],
        ):
            with self.assertRaises(ValueError):
                service.verify_active(models)

    def test_owner_and_lanes(self):
        with TemporaryDirectory() as tmp, ExitStack() as stack:
            base = Path(tmp)
            server = service.Server(21434, base, base / "client", base, stack)
            server.process = SimpleNamespace(pid=42, poll=lambda: None)
            with (
                patch.object(service, "sockets", return_value=["p41", "n127.0.0.1:21434"]),
                self.assertRaises(ValueError),
            ):
                server.owner()
            valid = ["p42", "n127.0.0.1:21434"]
            with (
                patch.object(service, "sockets", side_effect=[valid, ["p75"]]),
                self.assertRaisesRegex(ValueError, "client"),
            ):
                server.idle()
            with self.assertRaises(ValueError):
                service.Server(21434, base, base / "client", base, stack)
            lease = next(iter(server.locked))
            lease.with_suffix(".1").touch()
            with (
                patch.object(service, "sockets", return_value=valid),
                self.assertRaisesRegex(ValueError, "lanes"),
            ):
                server.owner()

    def test_cleanup_on_failure(self):
        for stage in ("startup", "body"):
            with TemporaryDirectory() as tmp:
                process = Mock(pid=42)
                process.poll.return_value = None
                listing = ["p42", "n127.0.0.1:21434"]
                with (
                    patch.object(service.sys, "platform", "darwin"),
                    patch.object(service.Path, "home", return_value=Path(tmp)),
                    patch.object(
                        service, "resources", return_value=dict(memory=70, disk=60 * service.GIB)
                    ),
                    patch.object(service, "clone_store", return_value={}),
                    patch.object(service.socket, "socket") as sock,
                    patch.object(service.subprocess, "Popen", return_value=process),
                    patch.object(
                        service,
                        "sockets",
                        side_effect=[listing, listing if stage == "body" else [], []],
                    ),
                    patch.object(service, "members", side_effect=[{42}, set(), set(), set()]),
                    patch.object(service.os, "killpg") as kill,
                    self.assertRaisesRegex(
                        ValueError, "Unexpected listener" if stage == "startup" else "simulated"
                    ),
                ):
                    sock.return_value.__enter__.return_value.getsockname.return_value = (
                        service.HOST,
                        21434,
                    )
                    with service.isolated(Path(tmp)):
                        raise ValueError("simulated")
                self.assertEqual(kill.call_args_list[0].args, (42, service.signal.SIGTERM))
                process.wait.assert_called_once()
                self.assertFalse(list(Path(tmp).glob("tmp*")))

    def test_surviving_runner(self):
        for leader in (set(), {42}):
            process = Mock(pid=42)
            with (
                patch.object(service, "members", side_effect=[leader | {44}, {44}, set()]),
                patch.object(service.time, "monotonic", side_effect=[1, 20, 21, 30]),
                patch.object(service.os, "killpg") as kill,
                patch.object(service, "sockets", return_value=[]),
            ):
                service.stop(process, 21434)
                self.assertEqual(
                    [c.args for c in kill.call_args_list],
                    [(42, service.signal.SIGTERM), (42, service.signal.SIGKILL)],
                )

    def test_session_identity(self):
        process = Mock(pid=42)
        process.poll.return_value = 1
        listing = SimpleNamespace(stdout="44\n", returncode=0, stderr="")
        with (
            patch.object(service.subprocess, "run", return_value=listing),
            patch.object(service.os, "getpgid", return_value=42),
            patch.object(service.os, "getsid", return_value=42) as sid,
        ):
            self.assertEqual(service.members(process), {44})
            sid.return_value = 20
            with self.assertRaises(ValueError):
                service.members(process)
