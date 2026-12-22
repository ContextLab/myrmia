import time
import unittest

from benchmarks.spending.paper_transport import Guard, usage, reconcile
from benchmarks.spending.probe_transport import PROBES


def reply():
    return dict(
        model="small",
        choices=[dict(finish_reason="stop", message=dict(role="assistant", content="green"))],
        usage=dict(prompt_tokens=4, completion_tokens=1, total_tokens=5),
    )


class Transport(unittest.TestCase):
    def setUp(self):
        self.data = []
        self.sent = []
        self.guard = Guard("small", time.monotonic() + 20, lambda *record: self.data.append(record))
        self.request = dict(
            model="small", messages=PROBES[0], stream=False, temperature=0.2, max_tokens=1800
        )
        self.count = 4

    def rpc(self, path, data=None):
        if path == "/props":
            return dict(
                model_alias="small", default_generation_settings=dict(n_ctx=4096), total_slots=1
            )
        if path == "/apply-template":
            self.assertEqual(data, dict(messages=PROBES[0]))
            return dict(prompt="rendered")
        if path == "/tokenize":
            self.assertEqual(data, dict(content="rendered", add_special=False, parse_special=True))
            return dict(tokens=[0] * self.count)
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(self.data[-1][1], "request")
        self.sent.append(data)
        return reply()

    def test_equal_cap_and_original(self):
        self.guard.send(1, self.request, self.rpc)
        self.assertEqual(self.sent, [dict(self.request, temperature=0, max_tokens=512)])
        self.assertEqual(self.request["temperature"], 0.2)
        self.assertEqual(self.request["max_tokens"], 1800)
        self.assertEqual(self.guard.remaining, 8192 - 645)
        with self.assertRaises(ValueError):
            self.guard.send(1, self.request, self.rpc)
        with self.assertRaises(ValueError):
            self.guard.send(2, self.request, self.rpc)
        self.assertEqual(len(self.sent), 1)

    def test_bad_setting(self):
        for change in (
            dict(model="other"),
            dict(max_tokens=511),
            dict(tools=[]),
            dict(stream=True),
        ):
            guard = Guard("small", time.monotonic() + 10, lambda *r: None)
            with self.assertRaises(ValueError):
                guard.send(1, dict(self.request, **change), self.rpc)
        self.assertFalse(self.sent)

    def test_overflow_expiry_and_budget(self):
        self.count = 3456
        with self.assertRaises(ValueError):
            self.guard.send(1, self.request, self.rpc)
        self.count = 4
        guard = Guard("small", time.monotonic() + 10, lambda *r: None)
        guard.remaining = 644
        with self.assertRaises(ValueError):
            guard.send(1, self.request, self.rpc)
        with self.assertRaises(ValueError):
            Guard("small", time.monotonic() - 1, None).send(1, self.request, self.rpc)
        self.assertFalse(self.sent)

    def test_inconsistent_reply(self):
        self.assertEqual(usage(reply(), "small", 3), (4, 1))
        for bad in (
            dict(prompt_tokens=3, total_tokens=4),
            dict(prompt_tokens=6, total_tokens=7),
            dict(completion_tokens=513, total_tokens=517),
            dict(total_tokens=6),
            dict(completion_tokens=True),
            dict(prompt_tokens_details=dict(cached_tokens=5)),
        ):
            r = reply()
            r["usage"].update(bad)
            with self.assertRaises(ValueError):
                usage(r, "small", 4)
        for change in (dict(model="other"), dict(truncated=True), dict(usage={})):
            with self.assertRaises((ValueError, KeyError)):
                usage(dict(reply(), **change), "small", 4)
        r = reply()
        r["choices"][0]["finish_reason"] = "length"
        with self.assertRaises(ValueError):
            usage(r, "small", 4)

    def test_independent_receipts(self):
        log = """slot launch_slot_: id  0 | task 0 | processing task
slot print_timing: id  0 | task 0 | prompt eval time =  8.0 ms / 4 tokens
slot print_timing: id  0 | task 0 |        eval time = 1.2 ms / 1 tokens
slot release: id  0 | task 0 | stop processing: n_tokens = 4, truncated = 0"""
        reconcile(log, [(4, 1)])
        for bad in (
            "",
            log + chr(10) + log,
            log.replace("4 tokens", "2 tokens"),
            log.replace("truncated = 0", "truncated = 1"),
        ):
            with self.assertRaises(ValueError):
                reconcile(bad, [(4, 1)])

    def test_malformed_messages_and_metadata(self):
        for msg in (
            dict(role="user", content=" "),
            dict(role="assistant", content="hi", tool_calls=[]),
        ):
            with self.assertRaises(ValueError):
                Guard("small", time.monotonic() + 10, None).send(
                    1, dict(self.request, messages=[msg]), self.rpc
                )
        for route, change in [
            ("/props", dict(total_slots=True)),
            ("/apply-template", dict(prompt="")),
            ("/tokenize", dict(tokens=[-1])),
        ]:

            def fake(path, data=None):
                r = self.rpc(path, data)
                if path == route:
                    r.update(change)
                return r

            with self.assertRaises(ValueError):
                Guard("small", time.monotonic() + 10, None).send(1, self.request, fake)
        self.assertFalse(self.sent)


class ServerControl(unittest.TestCase):
    def test_owner_and_http_captures(self):
        from benchmarks.spending import probe_transport as p
        from tempfile import TemporaryDirectory
        from unittest.mock import Mock, patch
        from pathlib import Path
        from http.client import IncompleteRead

        child = Mock(pid=7)
        child.poll.return_value = None
        with (
            TemporaryDirectory() as tmp,
            patch.object(p, "owns_port") as owner,
            patch.object(p.http.client, "HTTPConnection") as conn,
        ):
            folder = Path(tmp)
            rpc = p.endpoint(child, time.monotonic() + 30, folder)
            owner.return_value = False
            with self.assertRaises(ValueError):
                rpc("/health")
            owner.return_value = True
            with self.assertRaises(ValueError):
                p.endpoint(child, 0, folder)("/health")
            conn.assert_not_called()
            resp = conn.return_value.getresponse.return_value
            resp.status = 503
            resp.read.return_value = b"not JSON"
            with self.assertRaises(ValueError):
                rpc("/test", dict(x=1))
            self.assertEqual((folder / "wire-01.request").read_bytes(), b'{"x": 1}')
            self.assertEqual((folder / "wire-01.response").read_bytes(), b"not JSON")
            self.assertEqual((folder / "wire-01.status").read_text(), "503")
            resp.status = 200
            resp.read.side_effect = IncompleteRead(b"partial")
            with self.assertRaises(IncompleteRead):
                rpc("/test")
            self.assertEqual((folder / "wire-02.response").read_bytes(), b"partial")
            self.assertEqual(conn.return_value.close.call_count, 2)

    def test_failed_launch_drains_child_once(self):
        from benchmarks.spending import probe_transport as p
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from pathlib import Path

        with (
            TemporaryDirectory() as tmp,
            patch.object(p, "manifest", return_value={}),
            patch.object(p.subprocess, "check_output", return_value="90%"),
            patch.object(p.shutil, "disk_usage") as disk,
            patch.object(p.socket, "socket"),
            patch.object(p.subprocess, "Popen") as proc,
        ):
            disk.return_value.free = 40 * 2**30
            folder = Path(tmp)
            p.save(folder / "freeze.json", {})
            proc.return_value.pid = 12
            proc.return_value.poll.return_value = 1
            proc.return_value.returncode = proc.return_value.wait.return_value = 1
            with self.assertRaises(ValueError):
                p.main("run", folder)
            proc.return_value.terminate.assert_called_once()
            proc.return_value.wait.assert_called_once()
            self.assertTrue((folder / "stop.json").exists())
            self.assertEqual((folder / "exit.json").read_text().strip(), '{\n  "returncode": 1\n}')
            with self.assertRaises(FileExistsError):
                p.main("run", folder)
            proc.assert_called_once()
