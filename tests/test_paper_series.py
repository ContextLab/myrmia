"""Offline collection with every frozen order, early failures and changed inputs."""

from contextlib import contextmanager, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from benchmarks.long_papers import paper_series as series
from tests.test_capacity_trial import ANSWER, PACKET, cap, fake


@contextmanager
def fixture(folder, fail=None):
    items = [(dict(order=o, paper=str(i)), PACKET) for i, o in enumerate(series.ORDERS)]
    run = cap.run_arm

    @contextmanager
    def isolated(root):
        with fake(root) as server:
            yield server

    def play(server, path, packet, arm):
        result = run(server, path, packet, arm)
        if (path.parent.name, arm) == fail:
            raise ValueError("Stop before sealing")
        return result

    with (
        patch.object(cap.service, "isolated", isolated),
        patch.object(cap, "run_arm", play),
        patch.object(series, "assignments", return_value=items),
        redirect_stdout(StringIO()),
    ):
        if fail:
            try:
                series.execute(folder, "mock", items)
            except ValueError as exc:
                if str(exc) != "Stop before sealing":
                    raise
            else:
                raise AssertionError("Did not stop")
        else:
            series.execute(folder, "mock", items)
        yield items


class Series(TestCase):
    def test_orders(self):
        for a, b in zip(series.ORDERS[::2], series.ORDERS[1::2], strict=True):
            self.assertEqual(a, b[::-1])
            self.assertCountEqual(a, cap.ORDER)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "series"
            with fixture(folder) as items:
                rows = series.replay(folder)
                self.assertEqual(len(rows), 6)
                for (saved, packet, answers), order in zip(rows, series.ORDERS, strict=True):
                    self.assertEqual(saved["order"], order)
                    self.assertEqual(packet, PACKET)
                    self.assertEqual("".join(answers), order)
                    self.assertTrue(all(x[1] == ANSWER for x in answers.values()))
                with self.assertRaises(FileExistsError):
                    series.execute(folder, "new", items)
                items[0][0]["order"] = "PSDWA"
                with self.assertRaisesRegex(ValueError, "assignments"):
                    series.replay(folder)
                items[0][0]["order"] = cap.ORDER
                (folder / "1/P/capture.json").write_text("{}")
                with self.assertRaisesRegex(ValueError, "Changed series"):
                    series.replay(folder)

    def test_early_stops(self):
        for fail, expected in [
            (("0", "A"), [""]),
            (("1", "P"), [cap.ORDER, ""]),
            (("1", "D"), [cap.ORDER, "PS"]),
        ]:
            with self.subTest(fail=fail), TemporaryDirectory() as tmp:
                folder = Path(tmp) / "series"
                with fixture(folder, fail):
                    rows = series.replay(folder)
                    self.assertEqual(["".join(r) for _, _, r in rows], expected)
                    attempted = cap.read(folder / fail[0] / "failure.json")["attempted"]
                    self.assertEqual(attempted[-1], fail[1])
                    self.assertFalse((folder / "2").exists())
                    (folder / fail[0] / fail[1] / "wire.json").write_text("[]")
                    with self.assertRaisesRegex(ValueError, "Changed series"):
                        series.replay(folder)

    def test_preflight_abort(self):
        items = [(dict(order=o, paper=str(i)), PACKET) for i, o in enumerate(series.ORDERS)]
        for index, mode in [(0, "print"), (1, "print"), (1, "input")]:
            with self.subTest(index=index, mode=mode), TemporaryDirectory() as tmp:
                folder = Path(tmp) / "series"
                save = cap.trial.save

                def interrupt(path, data):
                    if mode == "input" and path == folder / str(index) / "input.json":
                        path.write_text("{")
                        raise OSError
                    save(path, data)

                def before(*args, **kwargs):
                    if mode == "print" and args[:2] == ("Paper", index + 1):
                        raise OSError

                with (
                    patch.object(series, "assignments", return_value=items),
                    patch.object(series, "print", before, create=True),
                    patch.object(cap.trial, "save", interrupt),
                    patch.object(cap.service, "isolated", fake),
                    redirect_stdout(StringIO()),
                ):
                    with self.assertRaises(OSError):
                        series.execute(folder, "mock", items)
                    self.assertEqual(len(series.replay(folder)), index)

    def test_details(self):
        data = dict(
            cached=0,
            reasoning=None,
            error=None,
            trace=dict(run=dict(status="completed"), request=dict(options={})),
        )
        usage = dict(
            prompt_tokens=2, completion_tokens=4, prompt_tokens_details=dict(cached_tokens=0)
        )
        wire = [
            dict(kind="chat", usage=usage),
            dict(
                kind="chat", usage=dict(usage, completion_tokens_details=dict(reasoning_tokens=2))
            ),
        ]
        with patch.object(
            series, "read", side_effect=lambda p: wire if p.name == "wire.json" else data
        ):
            series.check_protocol(Path(), "A")
            data["cached"] = None
            with self.assertRaisesRegex(ValueError, "Token detail"):
                series.check_protocol(Path(), "D")
            data.update(cached=0, error="ValueError")
            with self.assertRaisesRegex(ValueError, "caller error"):
                series.check_protocol(Path(), "S")

    def test_interrupted_markers(self):
        items = [(dict(order=o, paper=str(i)), PACKET) for i, o in enumerate(series.ORDERS)]
        for marker, expected in [
            ("S/dispatch.json", "P"),
            ("S.json", "P"),
            ("complete.json", "PSDWA"),
        ]:
            with self.subTest(marker=marker), TemporaryDirectory() as tmp:
                folder = Path(tmp) / "series"
                publish = cap.publish
                target = folder / "1" / marker

                def interrupt(data, file, **opts):
                    file.write("{")
                    raise OSError("interrupted marker")

                def interrupted(path, data):
                    if path == target:
                        with patch.object(cap.json, "dump", interrupt):
                            publish(path, data)
                    else:
                        publish(path, data)

                with (
                    patch.object(series, "assignments", return_value=items),
                    patch.object(cap, "publish", interrupted),
                    patch.object(cap.service, "isolated", fake),
                    redirect_stdout(StringIO()),
                ):
                    # The adapter wraps a dispatch error as a failed observation.
                    expected_error = (
                        (ValueError, "Incomplete observation")
                        if marker == "S/dispatch.json"
                        else (OSError, "interrupted marker")
                    )
                    with self.assertRaisesRegex(*expected_error):
                        series.execute(folder, "mock", items)
                    self.assertFalse(target.exists())
                    if marker == "S/dispatch.json":
                        self.assertEqual(cap.read(folder / "1/failure.json")["attempted"], ["P"])
                    self.assertEqual(
                        ["".join(r) for _, _, r in series.replay(folder)], [cap.ORDER, expected]
                    )
                    with self.assertRaises(FileExistsError):
                        publish(folder / "0/complete.json", {})
                    self.assertEqual(len(series.replay(folder)), 2)

    def test_finalization(self):
        items = [(dict(order="D", paper="0"), PACKET)]
        for marker in ["0/complete.json", "complete.json"]:
            for linked in (False, True):
                with self.subTest(marker=marker, linked=linked), TemporaryDirectory() as tmp:
                    folder = Path(tmp) / "series"
                    publish = cap.publish

                    def interrupt(path, data):
                        if path != folder / marker or linked:
                            publish(path, data)
                        if path == folder / marker:
                            raise KeyboardInterrupt

                    with (
                        patch.object(series, "assignments", return_value=items),
                        patch.object(cap, "publish", interrupt),
                        patch.object(cap.service, "isolated", fake),
                        redirect_stdout(StringIO()),
                    ):
                        with self.assertRaises(KeyboardInterrupt):
                            series.execute(folder, "mock", items)
                        self.assertEqual(
                            (folder / "complete.json").exists(),
                            linked and marker == "complete.json",
                        )
                        self.assertEqual(["".join(r) for _, _, r in series.replay(folder)], ["D"])
