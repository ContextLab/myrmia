"""Check observation rules on disjoint scripted requests."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks.fixed_audit import audit_receipts
from benchmarks.single_return.gate import require_signoff, signoff, terminal, validate
from benchmarks.single_return.signoff import captured, rejected
from benchmarks import queued_trial
from tests.test_ollama_review import LocalWorker, response, review
from tests.test_single_review import ordinary, GO, PLAN, BODY, OK


class Observer(TestCase):
    def test_before_entry(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            folder = base / "captures"
            folder.mkdir()
            evidence = dict(
                error="captures/request.stderr",
                listing="captures/initial-list.stdout",
                invocation="captures/request.json",
                inspection="captures/initial-list.json",
            )
            obs = {"before_entry": evidence}
            (folder / "no-intake.json").write_text('{"submission":null}')
            (folder / "request.stderr").write_text("usage: myrmia ask\nerror: argument")
            (folder / "initial-list.stdout").write_text("[]")
            (folder / "request.json").write_text(
                json.dumps(dict(args=["myrmia", "ask"], start=0, end=1, exit=2))
            )
            listing = folder / "initial-list.json"
            record = dict(args=["myrmia", "trace"], start=0, end=3, exit=0)
            listing.write_text(json.dumps(record))
            with self.assertRaises(AssertionError):
                rejected(base, "B", obs)
            listing.write_text(json.dumps(record | {"start": 2}))
            rejected(base, "B", obs)
            (folder / "request.stderr").write_text(
                "TypeError: Client.ask() got an unexpected keyword argument 'queue'"
            )
            rejected(base, "C", obs)
            (folder / "request.stderr").write_text(
                "TypeError: Internal.do() got an unexpected keyword argument 'queue'"
            )
            with self.assertRaises(AssertionError):
                rejected(base, "C", obs)
            (folder / "request.stderr").write_text("usage: myrmia ask\nerror: argument")
            (folder / "unexpected.stdout").write_text('{"events":[],"request":{},"balance":{}}')
            with self.assertRaises(AssertionError):
                rejected(base, "B", obs)

    def test_handoff(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for role in ("B", "C"):
                root = directory / (role + "-workspace")
                (directory / role).write_text(str(root))
                for i in ("1", "2", "3"):
                    folder = root / i / "captures"
                    folder.mkdir(parents=True)
                    (folder / "trace").write_text('{"prompt":"same"}')
            base = root / "1"
            self.assertEqual(captured(base, "captures/trace"), {"prompt": "same"})
            other = directory / "B-workspace/1/captures/trace"
            with self.assertRaises(AssertionError):
                captured(base, other)
            with self.assertRaises(AssertionError):
                captured(base, "../2/captures/trace")
            approval = directory / "B-checked.json"
            approval.write_text('{"time":1}')
            (directory / "B-complete.json").write_text("{}")
            (directory / "B-inspection.json").write_text(
                '{"verdict":"complete","role":"B","reviewer":"observer"}'
            )
            with self.assertRaises(AssertionError):
                require_signoff(directory, "B")
            approval.write_text(json.dumps(signoff(directory, "B") | {"calls": [1, 2, 0]}))
            require_signoff(directory, "B")
            other.write_text("{}")
            with self.assertRaises(AssertionError):
                require_signoff(directory, "B")


class Capture(LocalWorker):
    def test_review_errors(self):
        self.client.configure_worker(self.worker, reasoning=review.FILES)
        service = dict(models=[dict(name=review.MODEL, context_length=262144)])
        self.live.return_value = service
        self.client._store.service_slots = 1
        for text in (OK, "PASS"):
            with patch("myrmia.documents._get_json", return_value=service):
                setup = [
                    dict(
                        ordinary(t),
                        usage=dict(prompt_tokens=105, completion_tokens=43, total_tokens=148),
                    )
                    for t in (json.dumps(PLAN), BODY)
                ]
                run = self.submit(
                    [*setup, response(text)], GO, plan=True, sole_model=True, max_calls=16
                )
            trace = run.submission_trace()
            usage = self.client.usage(trace["id"])
            self.assertEqual(bool(run.artifacts()), text == OK)
            self.assertEqual(audit_receipts(trace, usage, self.worker, reasoning=review.FILES), 3)
            self.assertEqual(terminal(trace, usage, self.worker, review.FILES), 3)
            stop = {
                "submission": trace["id"],
                "kind": "context_stop",
                "data": {"window": 262144, "required": 300000},
            }
            trace["events"].append(stop)
            self.assertEqual(terminal(trace, usage, self.worker, review.FILES), 3)
            stop["data"].update(previous=262144, window=16384)
            with self.assertRaises(AssertionError):
                terminal(trace, usage, self.worker, review.FILES)
            trace["events"].pop()
            with self.assertRaises(ValueError):
                audit_receipts(trace, usage, self.worker)
            receipt = next(
                e for e in reversed(trace["events"]) if e["kind"] in ("receive", "malformed")
            )
            receipt["data"]["identity"] = "unknown"
            with self.assertRaises(ValueError):
                audit_receipts(trace, usage, self.worker, reasoning=review.FILES)

    def test_stop(self):
        limits = dict(
            unresolved=False,
            connected=0,
            disk=20 * 2**30,
            memory=15,
            version=dict(version="0.40.25"),
            installed=dict(digest=queued_trial.DIGEST),
            active=[],
        )
        validate(limits, before=True)
        for key, value in (
            ("connected", 1),
            ("unresolved", True),
            ("disk", 20 * 2**30 - 1),
            ("memory", 14),
            ("installed", dict(digest="unknown")),
        ):
            with self.assertRaises(AssertionError):
                validate(limits | {key: value}, before=True)
