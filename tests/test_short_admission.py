"""Synthetic preflight tests. Never load any private trial inputs."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from benchmarks import short_admission as launch


class Admission(unittest.TestCase):
    def test_exclusive(self):
        with TemporaryDirectory() as t:
            with self.assertRaises(ValueError):
                launch.verify(Path(t), Path(t))

    def test_no_reload_on_uncertain_status(self):
        with (
            TemporaryDirectory() as t,
            patch.object(launch.observer.local, "verify_service", return_value={"active": None}),
            patch.object(launch.trial, "local") as post,
        ):
            with self.assertRaises(ValueError):
                launch.setup(Path(t))
            post.assert_not_called()

    def test_setup(self):
        for active, expired in [(True, True), (False, False), (False, True)]:
            with (
                self.subTest(active=active, expired=expired),
                TemporaryDirectory() as t,
                patch.object(
                    launch.observer.local,
                    "verify_service",
                    return_value={"active": [{}] if active else []},
                ),
                patch.object(launch.observer, "ready", return_value={}) as ready,
                patch.object(
                    launch.time, "time", return_value=launch.EXPIRES + (1 if expired else -1)
                ),
                patch.object(launch.trial, "local") as post,
            ):
                folder = Path(t)
                if not active and not expired:
                    with self.assertRaises(ValueError):
                        launch.setup(folder)
                    ready.assert_not_called()
                else:
                    launch.setup(folder)
                    ready.assert_called_once()
                    with self.assertRaises(FileExistsError):
                        launch.setup(folder)
                if not active and expired:
                    post.assert_called_once_with(
                        "generate", dict(model=launch.trial.MODEL, stream=False)
                    )
                    self.assertTrue((folder / "reload.json").exists())
                else:
                    post.assert_not_called()

    def test_reject_different_answer(self):
        direct = dict(
            payload=launch.observer.direct_payload(launch.observer.SMOKE),
            flags=[[]],
            finish="stop",
            calls=1,
            input=91,
            generated=19,
            usd=0,
        )
        with self.assertRaises(AssertionError):
            launch.inspect_pair(direct, dict(error=None, returned="A"))
