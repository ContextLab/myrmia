"""No live server or benchmark data required."""

from pathlib import Path
import json
import tempfile
import time
import unittest

from benchmarks.spending import scripted_access as control
from myrmia import admission


class ScriptedAccess(unittest.TestCase):
    def test_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = control.run(Path(tmp) / "trial", legacy=True)
            paths = summary["paths"]
            self.assertTrue(summary["simulated"])
            self.assertTrue(all(paths["client-observe"]["next_result_visible"]))
            self.assertTrue(all(paths["direct-full-guard"]["next_result_visible"]))
            first = paths["client-guard"]
            self.assertTrue(first["stops"])
            self.assertLess(first["ceilings"][first["delivered_to_server"]], 512)
            self.assertFalse(summary["guarded_sequences_complete"])
            for key, bound in [("client-guard", 218), ("client-spaced-guard", 215)]:
                path = paths[key]
                self.assertEqual(path["delivered_to_server"], 4)
                self.assertEqual(path["ceilings"][4], bound)
                self.assertEqual(
                    path["stops"], ["Unsupported request", "Transport stopped", "Transport stopped"]
                )
            for key, bound in [("direct-full-guard", 513), ("direct-full-spaced-guard", 510)]:
                path = paths[key]
                self.assertEqual(path["ceilings"][3], bound)
                self.assertEqual(path["delivered_to_server"], 6 if bound >= 512 else 3)
            self.assertEqual(paths["client-observe"]["outcome"], "PromptError")
            self.assertFalse(paths["client-observe"]["correction_visible"][6])
            self.assertFalse(paths["direct-full-guard"]["correction_visible"][-1])
            self.assertTrue(paths["direct-short-guard"]["correction_visible"][-1])

    def test_current_decision_access(self):
        # Keep measuring the same 4096-window fixture on the current grammar.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "current"
            summary = control.run(path)
            self.assertEqual(summary["decision_protocol"], "current")
            case = json.loads((path / "client-guard.json").read_text())
        writer = control.view(case["sent"][1])[1]
        self.assertEqual(writer["samples"][0]["text"], control.LOG[:618])
        self.assertFalse(case["trace"]["balance"]["discrepancies"])
        self.assertEqual(len(control.results(case)), len(control.TOOLS))
        self.assertFalse(control.inspect(case, True)["stops"])
        self.assertIn("Required source ranges", case["result"]["detail"])
        mixed = control.autonomous(['MYRMIA {"question":"Which log?","read":0}'], False)
        self.assertFalse(control.results(mixed))
        self.assertFalse(mixed["trace"]["pending"])
        self.assertIn("Invalid or mixed decision", mixed["result"]["detail"])

    def test_wire_changed(self):
        with self.assertRaisesRegex(ValueError, "Payload changed"):
            control.inspect(
                dict(
                    requests=[dict(proposed={"messages": []})],
                    sent=[dict(messages=[], temperature=0, max_tokens=513)],
                    tools=[],
                ),
                True,
            )

    def test_admission_expires_during_metadata(self):
        clock = [10]
        server = control.Simulated(["unreachable"], True, lambda: clock.__setitem__(0, 0))
        payload = dict(
            model=str(control.MODEL),
            messages=[dict(role="user", content="Short.")],
            temperature=0.2,
            max_tokens=512,
            stream=False,
        )
        cancelled = []
        with self.assertRaises(admission.NotSent):
            admission.transmit(
                lambda timeout: server(
                    control.ENDPOINT + "/chat/completions", payload, timeout=timeout
                ),
                time.monotonic() + 10,
                lambda: clock[0],
                lambda: False,
                lambda: cancelled.append(True),
            )
        self.assertEqual(cancelled, [True])
        self.assertEqual(server.sent, [])
        self.assertTrue(server.guard.stopped)
        self.assertEqual(server.guard.receipts, [])

    def test_http_expiry_before_generation(self):
        from benchmarks.spending import probe_transport as probe
        from unittest.mock import Mock, patch
        from threading import Event

        drained = Event()
        clock = [10]
        process = Mock()
        process.poll.return_value = None
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(probe, "owns_port", return_value=True),
            patch.object(probe.http.client, "HTTPConnection") as conn,
        ):
            rpc = probe.endpoint(process, time.monotonic() + 10, Path(tmp))

            def operation(timeout):
                try:
                    response = conn.return_value.getresponse.return_value
                    response.status = 200
                    response.read.side_effect = lambda: (
                        clock.__setitem__(0, 0),
                        b'{"tokens":[1]}',
                    )[1]
                    rpc("/tokenize", dict(content="short"))
                    rpc("/v1/chat/completions", dict(messages=[]))
                finally:
                    drained.set()

            with self.assertRaises(admission.NotSent):
                admission.transmit(
                    operation, time.monotonic() + 10, lambda: clock[0], lambda: False, lambda: None
                )
            self.assertTrue(drained.wait(1))
            self.assertEqual(conn.return_value.request.call_count, 1)
            self.assertEqual(conn.return_value.request.call_args.args[1], "/tokenize")

    def test_seventeenth_dispatch_refused(self):
        s = control.Simulated(["ok"] * 17, True)
        payload = dict(
            model=str(control.MODEL),
            messages=[dict(role="user", content="Short.")],
            temperature=0.2,
            max_tokens=512,
            stream=False,
        )
        for i in range(16):
            s(control.ENDPOINT + "/chat/completions", payload)
        with self.assertRaisesRegex(ValueError, "Invalid admission"):
            s(control.ENDPOINT + "/chat/completions", payload)
        self.assertEqual(len(s.sent), 16)
