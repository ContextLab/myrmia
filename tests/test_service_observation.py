"""Close simulated observations at the actual metadata cutoff, without a live worker."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from myrmia import local_ollama
from benchmarks.long_papers import isolated_trial as smoke
from tests.test_capacity_trial import PACKET, cap, fake
from tests.test_isolated_trial import PS, ENDPOINT, MODEL, simulated

WORKER = dict(
    ollama=1, kind="openai", endpoint=ENDPOINT, reasoning="auto", model=MODEL, est_cost_per_call=0
)
URL = ENDPOINT[:-3] + "/api/ps"


def observer(owner=lambda: None):
    return smoke.Observer(SimpleNamespace(endpoint=ENDPOINT, owner=owner))


class Observation(TestCase):
    def test_deadline(self):
        for phase, close_early in [("ownership", True), ("transport", False)]:
            with self.subTest(phase=phase):
                entered, release, finished = Event(), Event(), Event()

                def pause(stage):
                    if stage == phase:
                        entered.set()
                        if not release.wait(5):
                            raise TimeoutError

                check = observer(lambda: pause("ownership"))
                fetch = Mock(side_effect=lambda *a, **k: pause("transport") or PS)
                observed = check.wrap(fetch, "input")

                def attempt(*args, **kwargs):
                    try:
                        return observed(*args, **kwargs)
                    finally:
                        finished.set()

                with check.monitor():
                    try:
                        with self.assertRaisesRegex(ValueError, "Cannot verify") as caught:
                            local_ollama.active(WORKER, attempt, timeout=0.2)
                        self.assertIsInstance(caught.exception.__cause__, TimeoutError)
                        self.assertTrue(entered.is_set())
                        self.assertTrue(check.failed)
                        if close_early:
                            before = check.close()
                    finally:
                        release.set()
                        self.assertTrue(finished.wait(2))
                    first, error = check.close()
                    self.assertEqual(
                        first, dict(kind="input", url=URL, error="Incomplete", stage=phase)
                    )
                    self.assertEqual(
                        error,
                        dict(kind="metadata_failure", error="ValueError", cause="TimeoutError"),
                    )
                    if close_early:
                        self.assertEqual(before, [first, error])
                    self.assertEqual(fetch.call_count, int(phase == "transport"))
                    with self.assertRaisesRegex(ValueError, "stopped"):
                        observed(URL)

    def test_caller_failure(self):
        for got_response in (False, True):
            with self.subTest(got_response=got_response):
                check = observer()

                def stopped(*args):
                    if got_response:
                        smoke.adapter._get_json(URL)
                    raise TimeoutError

                with (
                    patch.object(local_ollama, "active", stopped),
                    patch.object(smoke.adapter, "_get_json", return_value=PS),
                    check.monitor(),
                ):
                    with self.assertRaises(TimeoutError):
                        local_ollama.active(WORKER, smoke.adapter._get_json)
                self.assertTrue(check.failed)
                wire = check.close()
                self.assertEqual(wire[-1]["kind"], "metadata_failure")
                self.assertEqual(len(wire), 1 + int(got_response))
                if got_response:
                    self.assertEqual(wire[0]["model"], PS["models"][0])

    def test_close_during_reply(self):
        started, release = Event(), Event()

        def verify(_):
            started.set()
            release.wait(3)

        check = observer()
        call = check.wrap(lambda _: PS, "admission")
        errors = []

        def run():
            try:
                call(URL)
            except ValueError as e:
                errors.append(str(e))

        with patch.object(smoke.service, "verify_active", verify):
            thread = Thread(target=run)
            thread.start()
            try:
                self.assertTrue(started.wait(2))
                before = check.close()
                self.assertEqual(before[0]["stage"], "verification")
            finally:
                release.set()
                thread.join(2)
        self.assertEqual(errors, ["Observation stopped"])
        self.assertTrue(check.failed)
        self.assertEqual(before, check.close())

    def test_success_and_failure(self):
        check = observer()
        response = deepcopy(PS)
        check.wrap(lambda _: response, "input")(URL)
        wire = check.close()
        self.assertEqual(wire, [dict(kind="input", url=URL, model=PS["models"][0])])
        self.assertFalse(check.failed)
        response["models"].clear()
        wire[0]["model"].clear()
        self.assertEqual(check.close()[0]["model"], PS["models"][0])
        check = observer()
        with self.assertRaises(OSError):
            check.wrap(Mock(side_effect=OSError), "admission")(URL)
        self.assertEqual(check.close()[0]["error"], "OSError")
        self.assertTrue(check.failed)

    def test_incomplete_replay(self):
        with TemporaryDirectory() as tmp:
            data, wire = simulated(Path(tmp))
        next(e for e in wire if e["kind"] == "input").pop("model")
        with self.assertRaisesRegex(ValueError, "Incomplete service observation"):
            smoke.audit(data, wire, ENDPOINT, smoke.packet())

    def test_collectors_close_on_exception(self):
        for key in "AD":
            with self.subTest(key=key), TemporaryDirectory() as tmp:
                root = Path(tmp)
                with fake(root) as server:
                    server.owner = Mock(side_effect=OSError("ownership failure"))
                    with self.assertRaises((OSError, ValueError)):
                        cap.run_arm(server, root / key, PACKET, key)
                wire = cap.read(root / key / "wire.json")
                self.assertEqual(wire[0]["error"], "OSError")
                self.assertEqual(wire[0]["stage"], "ownership")
                self.assertFalse((root / key / "summary.json").exists())

    def test_close_during_metadata_caller(self):
        for fetched in (False, True):
            with self.subTest(fetched=fetched):
                check = observer()
                ready, release = Event(), Event()
                errors = []

                def active():
                    if fetched:
                        smoke.documents._get_json(URL)
                    ready.set()
                    release.wait(3)
                    if fetched:
                        raise TimeoutError
                    return 262144

                def run():
                    try:
                        local_ollama.active()
                    except (TimeoutError, ValueError) as exc:
                        errors.append(type(exc))

                with (
                    patch.object(local_ollama, "active", active),
                    patch.object(smoke.documents, "_get_json", return_value=PS),
                    check.monitor(),
                ):
                    thread = Thread(target=run)
                    thread.start()
                    try:
                        self.assertTrue(ready.wait(2))
                        snapshot = check.close()
                        self.assertTrue(check.failed)
                        self.assertEqual(
                            snapshot[-1],
                            dict(
                                kind="metadata_failure",
                                error="Incomplete",
                                stage="caller",
                                outstanding=1,
                            ),
                        )
                    finally:
                        release.set()
                        thread.join(2)
                self.assertEqual(errors, [TimeoutError if fetched else ValueError])
                self.assertEqual(snapshot, check.close())
                self.assertEqual(len(snapshot), 1 + int(fetched))
