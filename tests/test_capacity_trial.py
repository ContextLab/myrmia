"""Run the entire comparison with a fake service and verify its stopping conditions."""

from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import json

from benchmarks.long_papers import capacity_trial as cap, study
from tests.test_models import reply
from tests.test_tree_planning import DRAFT

MODEL = cap.trial.MODEL
ACTIVE = dict(name=MODEL, digest=cap.trial.DIGEST, context_length=262144)
PACKET = study.qasper.Packet(
    "What is the count for Blue?\n\n" + study.qasper.CONTRACT,
    "[E1] Blue 15 units.\n" * 2600,
    {"E1": "Blue 15 units."},
    set(),
)
ANSWER = '{"answer":"15","evidence":["E1"]}'


@contextmanager
def fake(root, *, flag=False, repair=False, broken=False, note=False):
    home = root / "client-home"
    home.mkdir()
    server = SimpleNamespace(
        endpoint=cap.controls.ENDPOINT,
        client_home=home,
        owner=lambda: None,
        snapshot=lambda *, loaded: dict(
            active=[ACTIVE] if loaded else [],
            installed=ACTIVE,
            version={"version": cap.service.VERSION},
            resources=dict(memory=90, disk=80 * 2**30, unwired=60 * 2**30),
        ),
        control=lambda route, payload: dict(model=MODEL, done=True),
    )

    @contextmanager
    def isolated(folder):
        yield server

    writers = 0

    def post(url, payload, **kw):
        nonlocal writers, note
        assert url == server.endpoint + "/chat/completions"
        msg = payload["messages"][0]["content"]
        flagged = False
        if "subtasks" in msg:
            text = DRAFT
        elif "Summarize this passage" in msg or "Merge ordered summaries" in msg:
            text = 'MYRMIA {"note":"Blue 15"}' if note else "Blue 15 units [E1]."
            note = False
        elif "acceptance checker" in msg.lower():
            text = 'PASS "15" "E1"'
        else:
            writers += 1
            flagged = flag and writers == 1
            text = "not json" if repair and writers == 1 else ANSWER
        value = reply(text)
        value["choices"][0]["message"]["role"] = "assistant"
        return dict(
            value,
            model="wrong" if broken else MODEL,
            done=not flagged,
            usage=dict(prompt_tokens=120, completion_tokens=10, total_tokens=130),
        )

    with (
        patch.object(cap.service, "isolated", isolated),
        patch.object(cap.smoke.documents, "_get_json", return_value=dict(models=[ACTIVE])),
        patch.object(cap.smoke.adapter, "_get_json", return_value=dict(models=[ACTIVE])),
        patch.object(cap.smoke.adapter, "_post_json", side_effect=post),
    ):
        yield server


class Trial(TestCase):
    def test_series(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with (
                fake(root),
                patch.object(cap, "inputs", return_value=({"order": cap.ORDER}, PACKET)),
            ):
                cap.execute(root, dict(order=cap.ORDER, commit="fake"), PACKET)
                _, _, r = cap.replay(root)
                self.assertEqual("".join(r), cap.ORDER)
                self.assertTrue(all(ans == ANSWER for _, ans in r.values()))
                self.assertLess(r["W"][0]["calls"], r["A"][0]["calls"])
                with self.assertRaisesRegex(ValueError, "comparison setting"):
                    cap.audit(root / "A", "W", PACKET, cap.controls.ENDPOINT)
                path = root / "P" / "wire.json"
                path.write_text("[]")
                with self.assertRaisesRegex(ValueError, "Sealed"):
                    cap.replay(root)

    def test_partial(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with fake(root, broken=True), self.assertRaises((ValueError, AssertionError)):
                cap.execute(root, {}, PACKET)
            self.assertFalse((root / "W").exists())
            self.assertFalse((root / "complete.json").exists())
            self.assertTrue((root / "A" / "wire.json").exists())

    def test_interrupted_before_second_arm(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with (
                fake(root) as server,
                patch.object(cap, "inputs", return_value=({"order": cap.ORDER}, PACKET)),
            ):
                snapshot = server.snapshot

                def inspect(*, loaded):
                    if (root / "W").exists():
                        raise ValueError("Interrupted preflight")
                    return snapshot(loaded=loaded)

                server.snapshot = inspect
                with self.assertRaisesRegex(ValueError, "Interrupted") as raised:
                    cap.execute(root, dict(order=cap.ORDER, commit="fake"), PACKET)
                cap.stopped(root, raised.exception)
                failure = cap.read(root / "failure.json")
                self.assertEqual(failure["opened"], ["A", "W"])
                self.assertEqual(failure["attempted"], ["A"])
                self.assertEqual(list(cap.replay(root)[2]), ["A"])
                (root / "A" / "flags.json").write_text("[]")
                with self.assertRaisesRegex(ValueError, "Sealed"):
                    cap.replay(root)

    def test_flagged_delivery(self):
        for repair in (False, True):
            with self.subTest(repair=repair), TemporaryDirectory() as tmp:
                root = Path(tmp)
                with fake(root, flag=True, repair=repair) as server:
                    case = root / "S"
                    summary = cap.run_arm(server, case, PACKET, "S")
                    self.assertEqual(summary["delivered"], 1)
                    self.assertEqual(summary["flagged"], 1)
                    self.assertEqual(summary["eligible"], repair)
                    data = cap.read(case / "capture.json")
                    sends = cap.controls.rows(data["trace"], "send")
                    self.assertFalse(any("paragraph_labels" in s for s in sends))
                    self.assertFalse(
                        data["trace"]["request"]["options"].get("paragraph_labels", False)
                    )
                    sends[0]["paragraph_labels"] = {}
                    (case / "capture.json").write_text(json.dumps(data))
                    with self.assertRaisesRegex(ValueError, "Unexpected labels"):
                        cap.audit(case, "S", PACKET, server.endpoint)
                    del sends[0]["paragraph_labels"]
                    if repair:
                        self.assertIn("repair", summary["roles"])
                    data["trace"]["request"]["goal"] = "changed"
                    (case / "capture.json").write_text(json.dumps(data))
                    with self.assertRaisesRegex(ValueError, "Request changed"):
                        cap.audit(case, "S", PACKET, server.endpoint)
