"""Test the observation path and live-lease boundary with no server."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from benchmarks.spending import checked_access as control
from benchmarks.spending import measured_access, scripted_access as sim
from myrmia import admission


class ScriptedMeter(unittest.TestCase):
    def setUp(self):
        # Reconstruct the archived version-zero control on either build.
        guide = patch("myrmia.project.GUIDE_VERSION", 0)
        self.addCleanup(guide.stop)
        guide.start()
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        # Exercise real file leases in an isolated profile.
        p = patch.object(Path, "home", return_value=self.folder)
        self.addCleanup(p.stop)
        p.start()
        p = patch.object(control.probe, "owns_port", return_value=True)
        self.addCleanup(p.stop)
        p.start()
        self.fake = measured_access.TestServer([], True)

    def test_startup_identity(self):
        from contextlib import nullcontext

        frozen = {"paths": {}}
        control.probe.save(self.folder / "freeze.json", frozen)
        control.probe.save(self.folder / "client-observe.json", {})
        for alias, slots, context in (
            ("wrong", 1, 4096),
            (str(sim.MODEL), True, 4096),
            (str(sim.MODEL), 1, 4096.0),
        ):
            props = dict(
                model_alias=alias,
                total_slots=slots,
                default_generation_settings=dict(n_ctx=context),
            )
            (self.folder / "props.json").write_text(json.dumps(props))
            with (
                self.subTest(props=props),
                patch.object(control, "manifest", return_value=frozen),
                patch.object(control.probe, "service", return_value=nullcontext((None, None))),
                patch.object(sim, "results", return_value=[]),
                self.assertRaisesRegex(ValueError, "Wrong service"),
            ):
                control.run(self.folder, self.folder, self.folder, time.monotonic() + 30)

    def test_full_client(self):
        offline = measured_access.client(sim.TOOLS)
        expected = []
        for req in offline["requests"]:
            data = req["request"]
            expected.append(
                dict(
                    messages=control.digest(data["wire"]["messages"]),
                    render=control.digest([data["rendered"], data["tokens"]]),
                )
            )
        observer = control.Observer(
            [sim.DRAFT, *sim.TOOLS, sim.ANSWER, sim.TOOLS[2], sim.APPROVE],
            self.folder,
            expected,
            self.fake.rpc,
            1,
            time.monotonic() + 30,
            True,
        )

        def get(url, **kw):
            self.assertEqual(url, control.ROOT + "/props")
            return self.fake.rpc("/props")

        with (
            patch.object(control.chat, "_post_json", side_effect=self.fake),
            patch.object(control.chat, "_get_json", side_effect=get),
        ):
            case = control.workflow(observer, sim.TOOLS, None, None)
        self.assertEqual(case["result"], dict(text=sim.ANSWER))
        measured_access.verify(case, sim.TOOLS, sim.results(offline)[:5], is_client=True)
        leases = [e["data"]["reservation"] for e in case["trace"]["events"] if e["kind"] == "send"]
        self.assertEqual(len(set(leases)), 9)
        self.assertTrue(all(leases))
        self.assertEqual(self.fake.sent, [])
        self.assertEqual(len(observer.sent), 9)
        self.assertEqual(len(observer.guard.receipts), 9)

    def test_reject_extra_metadata_before_forwarding(self):
        for path, data in [
            ("/apply-template", dict(messages=[], extra=1)),
            ("/tokenize", dict(content="abc", add_special=0, parse_special=1)),
        ]:
            observer = control.Observer(
                [], self.folder, [], self.fake.rpc, 1, time.monotonic() + 30, True
            )
            if path == "/tokenize":
                observer.pending = ([], "abc")
            with self.assertRaises(ValueError):
                observer.metadata(
                    lambda *a, **kw: self.fail("Unexpected forwarding"),
                    control.ROOT + path,
                    data,
                    None,
                    10,
                )

    def test_wrong_destination(self):
        observer = control.Observer(
            [], self.folder, [], self.fake.rpc, 1, time.monotonic() + 30, True
        )
        with observer.capture(), self.assertRaisesRegex(ValueError, "destination"):
            control.chat._get_json(control.ROOT + "/unknown")
        with self.assertRaisesRegex(ValueError, "stopped"):
            observer.check()

    def test_admission_and_reference(self):
        messages = [dict(role="user", content="short")]
        payload = dict(
            model=str(sim.MODEL), messages=messages, temperature=0, max_tokens=1800, stream=False
        )
        render = self.fake.rpc("/apply-template", dict(messages=messages))["prompt"]
        ids = self.fake.rpc(
            "/tokenize", dict(content=render, add_special=False, parse_special=True)
        )["tokens"]
        hashes = (control.digest(messages), control.digest([render, ids]))
        for fault in ("caller", "reference", "deadline"):
            with self.subTest(fault=fault):
                clock = [5]

                def rpc(path, data):
                    if fault == "deadline" and path == "/tokenize":
                        clock[0] = 0
                    return self.fake.rpc(path, data)

                observer = control.Observer(
                    ["test"],
                    self.folder,
                    [
                        dict(
                            messages="changed" if fault == "reference" else hashes[0],
                            render=hashes[1],
                        )
                    ],
                    rpc,
                    1,
                    time.monotonic() + 30,
                    True,
                )
                observer.measurements = [hashes if fault != "caller" else ("bad", "bad")]
                with self.assertRaises((ValueError, admission.NotSent)):
                    admission.transmit(
                        lambda t: observer(
                            sim.ENDPOINT + "/chat/completions",
                            json.loads(json.dumps(payload)),
                            timeout=t,
                        ),
                        time.monotonic() + 5,
                        lambda: clock[0],
                        lambda: False,
                        lambda: None,
                    )
                self.assertEqual(observer.sent, [])
                self.assertTrue(observer.guard.stopped)
