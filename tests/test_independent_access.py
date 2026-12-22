"""Probe the observer with synthetic chats and real isolated local leases."""

from contextlib import ExitStack, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from benchmarks.spending import independent_access as study, measured_access as measured
from benchmarks.spending import scripted_access as sim
from myrmia import project

SMOKE = sim.Source(
    "What is the final value in this log? Include both entries.",
    "Entry Monday. Original value 27.\n"
    + "Additional information.\n" * 366
    + "Revision Thursday. The final value is 32.\n",
)


class Capture(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.server = measured.TestServer([], True)
        self.deadline = time.monotonic() + 60
        self.log = self.root / "server.log"
        self.log.write_text("listening on\n")
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(Path, "home", return_value=self.root))
        stack.enter_context(patch.object(study.probe, "owns_port", return_value=True))
        stack.enter_context(patch.object(project, "GUIDE_VERSION", 1))
        stack.enter_context(measured.metadata(self.server))

    def rpc(self, path, data=None, *, cutoff):
        self.assertGreater(cutoff, time.monotonic())
        if path != study.CHAT:
            return self.server.rpc(path, data)
        self.server.timeout = 120
        self.server.history.append({})
        result = self.server.rpc(path, data)
        key = len(self.server.sent)
        count = result["usage"]["prompt_tokens"]
        with self.log.open("a") as f:
            f.write(f"""slot launch_slot_: id  0 | task {key} | start
slot print_timing: id  0 | task {key} | prompt eval time =  8.0 ms / {count} tokens
slot print_timing: id  0 | task {key} | eval time = 1.2 ms / 1 tokens
slot release: id  0 | task {key} | truncated = 0
""")
        return result

    def gate(self):
        path = self.root / "opening"
        path.mkdir()
        study.probe.save(path / "props.json", self.server.rpc("/props"))
        study.probe.save(path / "start.json", dict(pid=1))
        with patch.object(study.probe, "service", return_value=nullcontext((self.rpc, self.log))):
            return study.gate(path, SMOKE, self.deadline)

    def test_no_send(self):
        opening = self.gate()
        self.assertEqual(opening["forwarded"], 0)
        self.assertFalse(self.server.sent)
        self.assertNotEqual(opening["client"]["original"], opening["direct"]["original"])
        for arm in ("client", "direct"):
            a = study.load(self.root / "opening" / arm / "accounting.json")
            self.assertEqual(a["receipts"], [])
            self.assertEqual(a["admitted"], [0])
            self.assertIsNone(a["failure"])

    def attempt(self, opening, client, replies, source=SMOKE):
        path = self.root / "trial"
        path.mkdir()
        self.server.replies = iter(replies)
        name = "client" if client else "direct"
        obs = study.Observer(
            client, path, self.rpc, 1, self.deadline, self.log, source, opening[name]
        )
        return study.run_case(obs, opening["preview"])

    def test_direct(self):
        case = self.attempt(self.gate(), False, [sim.TOOLS[2], "I cannot tell."])
        self.assertEqual(case["result"], dict(text="I cannot tell."))
        self.assertEqual(len(self.server.sent), 2)

    def test_client(self):
        case = self.attempt(
            self.gate(),
            True,
            [
                sim.DRAFT,
                'MYRMIA {"read":0,"find":"Revision"}',
                "Thursday 32.",
                'PASS "Thursday 32."',
            ],
        )
        self.assertEqual(case["result"], dict(text="Thursday 32."))
        self.assertEqual(len(self.server.sent), 4)

    def test_opening_identity_before_dispatch(self):
        opening = self.gate()
        for n, key in enumerate(opening["direct"]):
            changed = dict(opening["direct"], **{key: "different"})
            dest = self.root / f"changed-{n}"
            dest.mkdir()
            with self.subTest(key=key), self.assertRaises(ValueError):
                obs = study.Observer(
                    False, dest, self.rpc, 1, self.deadline, self.log, SMOKE, changed
                )
                study.run_case(obs, opening["preview"])
            self.assertFalse(self.server.sent)
            self.assertIn("Opening changed", study.load(dest / "failure.json")["reason"])

    def test_lease_changed(self):
        opening = self.gate()
        target = self.root / "other"
        target.write_text("other")
        with (
            patch.object(study.service, "marker", return_value=target),
            self.assertRaises(ValueError),
        ):
            self.attempt(opening, True, [])
        self.assertFalse(self.server.sent)
        self.assertEqual(
            study.load(self.root / "trial/failure.json")["reason"], "Missing active lease"
        )

    def test_bad_receipt_retained(self):
        opening = self.gate()
        original = self.server.rpc

        def changed(path, data=None):
            response = original(path, data)
            if path == study.CHAT:
                response["choices"][0]["finish_reason"] = "length"
            return response

        with patch.object(self.server, "rpc", changed), self.assertRaises(ValueError):
            self.attempt(opening, False, ["partial"])
        self.assertEqual(len(self.server.sent), 1)
        self.assertTrue((self.root / "trial/response-1.json").exists())
        self.assertEqual(study.load(self.root / "trial/accounting.json")["receipts"], [])

    def test_guard_receipt_is_not_a_validated_receipt(self):
        opening = self.gate()
        original = self.server.rpc

        def changed(path, data=None):
            response = original(path, data)
            if path == study.CHAT:
                response["usage"]["completion_tokens_details"] = {"reasoning_tokens": 1}
            return response

        with patch.object(self.server, "rpc", changed), self.assertRaises(ValueError):
            self.attempt(opening, False, ["partial"])
        accounting = study.load(self.root / "trial/accounting.json")
        self.assertEqual(len(accounting["guard_receipts"]), 1)
        self.assertEqual(accounting["receipts"], [])

    def altered(self, change, expected):
        opening = self.gate()
        original = study.submission.Submission.event

        def changed(session, kind, **data):
            change(kind, data)
            return original(session, kind, **data)

        with (
            patch.object(study.submission.Submission, "event", changed),
            self.assertRaises(ValueError),
        ):
            self.attempt(
                opening,
                True,
                [
                    sim.DRAFT,
                    'MYRMIA {"read":0,"find":"Revision"}',
                    "Thursday 32.",
                    'PASS "Thursday 32."',
                ],
            )
        self.assertEqual(len(self.server.sent), expected)

    def test_unregistered_cost(self):
        def change(kind, data):
            if kind == "send" and data["role"]["kind"] == "solve":
                data["balance"]["charged"] = 100

        self.altered(change, 1)

    def test_hidden_hold(self):
        def change(kind, data):
            if kind == "send" and data["role"]["kind"] == "solve":
                b = data["balance"]
                b["held"] = 0
                b["optional"] += 1
                b["uncommitted"] += 1

        self.altered(change, 1)

    def test_missing_mandatory_work(self):
        def change(kind, data):
            if kind == "allowance":
                data["mandatory"] = 1

        self.altered(change, 0)

    def test_prior_identity(self):
        def change(kind, data):
            if kind == "receive":
                data["identity"] = "different"

        self.altered(change, 1)

    def test_last_identity(self):
        def change(kind, data):
            if kind == "receive" and data["role"]["kind"] == "verify":
                data["identity"] = "different"

        self.altered(change, 4)

    def test_interrupted_operation(self):
        opening = self.gate()
        with (
            patch.object(project, "command", side_effect=RuntimeError("Interrupted")),
            self.assertRaises(Exception),
        ):
            self.attempt(opening, True, [sim.DRAFT, sim.TOOLS[0]])
        path = self.root / "trial"
        self.assertEqual(study.load(path / "operation-1.json")["value"], sim.TOOLS[0])
        self.assertEqual(study.load(path / "operation-2.json")["kind"], "exception")
        self.assertEqual(len(self.server.sent), 2)

    def test_lost_measurement(self):
        opening = self.gate()
        original = self.rpc

        def changed(path, data=None, *, cutoff):
            result = original(path, data, cutoff=cutoff)
            if path == "/tokenize":
                result["tokens"][0] += 1
            return result

        with patch.object(self, "rpc", changed), self.assertRaises(ValueError):
            self.attempt(opening, False, [])
        self.assertFalse(self.server.sent)

    def test_candidate_off(self):
        with patch.object(project, "GUIDE_VERSION", 0), self.assertRaises(ValueError):
            self.gate()
        self.assertFalse(self.server.sent)

    def test_both_batches_and_service_order(self):
        from benchmarks.spending import access_trial as trial

        starts = []

        def service(path, deadline, *, transport, handoff=False):
            starts.append((path.name, handoff))
            self.log = path / "server.log"
            self.log.write_text("listening on\n")
            study.probe.save(path / "props.json", self.server.rpc("/props"))
            study.probe.save(path / "start.json", dict(pid=1))
            self.server.sent.clear()
            return nullcontext((self.rpc, self.log))

        replies = [
            "Not sure.",
            sim.DRAFT,
            'MYRMIA {"read":0,"find":"Revision"}',
            "Thursday 32.",
            'PASS "Thursday 32."',
        ]
        self.server.replies = iter(replies)
        with (
            patch.object(study.probe, "service", service),
            patch.object(trial, "revision", side_effect=lambda: dict(revision="synthetic")),
            patch.object(trial, "inputs", return_value=SMOKE),
        ):
            for step in ("freeze-opening", "opening", "freeze-trial", "trial"):
                trial.main(step, self.root)
            with self.assertRaises(FileExistsError):
                trial.main("trial", self.root)
        self.assertEqual(starts, [("opening", False), ("direct", False), ("client", True)])
        results = study.load(self.root / "trial/results.json")
        self.assertEqual(results["direct"]["result"], dict(text="Not sure."))
        self.assertEqual(results["client"]["result"], dict(text="Thursday 32."))

    def test_reconciliation_failure_blocks_handoff(self):
        from benchmarks.spending import access_trial as trial
        from unittest.mock import Mock

        path = self.root / "trial"
        path.mkdir()
        assigned = dict(starts=self.gate())
        study.probe.save(path / "freeze.json", assigned)
        with (
            patch.object(trial, "freeze", return_value=assigned),
            patch.object(trial, "inputs", return_value=SMOKE),
            patch.object(
                study.probe, "service", return_value=nullcontext((self.rpc, self.log))
            ) as launch,
            patch.object(study, "prepare", return_value=Mock()),
            patch.object(study, "run_case"),
            patch.object(trial, "reconcile", side_effect=ValueError("unmatched release")),
            self.assertRaisesRegex(ValueError, "unmatched release"),
        ):
            trial.trial(self.root, True)
        launch.assert_called_once()
        self.assertFalse(launch.call_args.kwargs["handoff"])
        self.assertFalse((path / "client").exists())

    def test_ordinary_rejection_preserves_the_model_reply(self):
        case = self.attempt(
            self.gate(),
            True,
            [sim.DRAFT, 'MYRMIA {"read":0,"find":"Revision"}', "Thursday 32.", "FAIL"],
        )
        self.assertEqual(case["result"]["error"], "PromptError")
        self.assertIn("Invalid verdict.", case["result"]["detail"])
        self.assertEqual(len(self.server.sent), 4)

    def test_caller_failed_before_submission(self):
        with (
            patch.object(
                study.control.Client, "ask", side_effect=RuntimeError("before submission")
            ),
            self.assertRaisesRegex(RuntimeError, "before submission"),
        ):
            self.gate()
        self.assertEqual(
            study.load(self.root / "opening/client/failure.json")["reason"], "before submission"
        )

    def test_cancelled_operation_keeps_partial_trace(self):
        opening = self.gate()
        with (
            patch.object(project, "command", side_effect=study.control.Expired("interrupted")),
            self.assertRaises(study.control.Expired),
        ):
            self.attempt(opening, True, [sim.TOOLS[0]])
        folder = self.root / "trial"
        self.assertEqual(study.load(folder / "failure.json")["reason"], "interrupted")
        self.assertEqual(
            study.load(folder / "partial-trace.json")["request"]["goal"], SMOKE.question
        )

    def test_extra_guidance_rejected(self):
        original = study.submission.Submission.attach

        def contaminated(session, req, *args, **kwargs):
            value = original(session, req, *args, **kwargs)
            req.prompt += "\nExtra content."
            return value

        with (
            patch.object(study.submission.Submission, "attach", contaminated),
            self.assertRaises(ValueError),
        ):
            self.gate()
        self.assertFalse(self.server.sent)
        self.assertIn(
            "opening messages", study.load(self.root / "opening/client/failure.json")["reason"]
        )

    def test_unsupported_allowance(self):
        original = study.submission.Submission.event

        def empty(session, kind, **data):
            if kind == "allowance":
                data["seconds"] = 0
            return original(session, kind, **data)

        with (
            patch.object(study.submission.Submission, "event", empty),
            self.assertRaises(ValueError),
        ):
            self.gate()
        self.assertFalse(self.server.sent)
        self.assertIn(
            "Unfunded dispatch", study.load(self.root / "opening/client/failure.json")["reason"]
        )

    def test_opening_manifest_requires_all_records(self):
        from benchmarks.spending import access_trial as trial

        def service(path, deadline, *, transport):
            study.probe.save(path / "props.json", self.server.rpc("/props"))
            study.probe.save(path / "start.json", dict(pid=1))
            return nullcontext((self.rpc, self.log))

        with (
            patch.object(study.probe, "service", service),
            patch.object(trial, "revision", side_effect=lambda: {}),
            patch.object(trial, "inputs", return_value=SMOKE),
        ):
            trial.main("freeze-opening", self.root)
            trial.main("opening", self.root)
            (self.root / "opening/client/history.json").unlink()
            with self.assertRaisesRegex(ValueError, "Unverified opening"):
                trial.main("freeze-trial", self.root)

    def test_ordinary_split_failure(self):
        import json

        draft = json.dumps(
            dict(
                title="Analyze",
                instructions="Identify both counts.",
                check="All requested counts",
                subtasks=[
                    dict(goal=f"Read log.txt for {i}.", check="Find the entry.")
                    for i in ("original", "revision")
                ],
            )
        )
        case = self.attempt(self.gate(), True, [draft, "no info", "no info"])
        self.assertIn("A dependency did not finish", case["result"]["detail"])
        self.assertEqual(len(self.server.sent), 3)

    def test_unaffordable_split(self):
        import json
        from unittest.mock import Mock

        draft = json.dumps(
            dict(
                title="Analyze",
                instructions="Identify both counts.",
                check="All requested counts",
                subtasks=[
                    dict(goal=f"Read log.txt for {i}.", check="Find the entry.")
                    for i in ("original value", "first date", "revision date", "final value")
                ],
            )
        )
        case = self.attempt(
            self.gate(),
            True,
            [
                sim.TOOLS[0],
                sim.TOOLS[2],
                'MYRMIA {"read":0,"find":"Revision"}',
                draft,
            ],
        )
        self.assertIn("No admissible route: insufficient calls", case["result"]["detail"])
        t = case["trace"]
        self.assertEqual(t["balance"]["uncommitted"], 12)
        [event] = [e["data"] for e in t["events"] if e["kind"] == "allocation"]
        self.assertEqual(event["options"][0]["minimum"], 14)
        for d, bad in [
            (event, dict(selected=4)),
            (event, dict(available_calls=13)),
            (event["options"][0], dict(minimum=12)),
            (event["options"][1], dict(rejected=None)),
        ]:
            with patch.dict(d, bad), self.assertRaisesRegex(ValueError, "allocation"):
                study.live.route_stop(t, Mock(measurements=[]))

    def test_invalid_question(self):
        case = self.attempt(self.gate(), True, [sim.DRAFT, 'MYRMIA {"question":""}'])
        self.assertIn("Invalid or mixed decision request", case["result"]["detail"])

    def test_opening_cannot_shrink(self):
        original = self.server.rpc

        def larger(path, data=None):
            if path == "/tokenize":
                return dict(tokens=[1] * 2560)
            return original(path, data)

        with patch.object(self.server, "rpc", larger), self.assertRaises(ValueError):
            self.gate()
        self.assertEqual(
            study.load(self.root / "opening/client/failure.json")["reason"],
            "Opening allowance reduced",
        )

    def test_receipt_visible_before_operation(self):
        original = sim.Workspace.execute

        def action(workspace, text):
            r = study.load(self.root / "trial/receipt-1.json")
            self.assertEqual(r["admitted"], [0])
            self.assertEqual(r["remaining"], 65536 - r["usage"][0] - 641)
            return original(workspace, text)

        with patch.object(sim.Workspace, "execute", action):
            self.attempt(self.gate(), False, [sim.TOOLS[2], "I cannot tell."])

    def test_direct_final_deadline(self):
        original = study.probe.save
        clock = time.monotonic
        extra = 0

        def delay(path, value):
            nonlocal extra
            original(path, value)
            if path.parent.name == "direct" and path.name == "cancel.json":
                extra += 121

        with (
            patch.object(study.probe, "save", delay),
            patch.object(time, "monotonic", side_effect=lambda: clock() + extra),
            self.assertRaises(ValueError),
        ):
            self.gate()
        self.assertEqual(
            study.load(self.root / "opening/direct/failure.json")["reason"],
            "Late opening cancellation",
        )

    def test_single_use_failed_first_arm(self):
        from benchmarks.spending import access_trial as trial

        path = self.root / "trial"
        path.mkdir()
        assigned = dict(starts=self.gate())
        study.probe.save(path / "freeze.json", assigned)
        with (
            patch.object(trial, "freeze", return_value=assigned),
            patch.object(trial, "inputs", return_value=SMOKE),
            patch.object(trial, "arm", side_effect=ValueError("stop after Direct")) as arm,
        ):
            with self.assertRaisesRegex(ValueError, "stop after Direct"):
                trial.trial(self.root, True)
            with self.assertRaises(FileExistsError):
                trial.trial(self.root, True)
            arm.assert_called_once()
        self.assertFalse((path / "client").exists())
        self.assertTrue((path / "direct" / "end.json").exists())

    def test_input_hashes_and_bytes(self):
        from benchmarks.spending import access_trial as trial

        folder = self.root / "inputs"
        folder.mkdir()
        (folder / "question.txt").write_bytes(SMOKE.question.encode())
        (folder / "log.txt").write_bytes(SMOKE.log.encode())
        with patch.object(trial, "load", return_value=trial.files(folder)):
            self.assertEqual(trial.inputs(self.root), SMOKE)
            (folder / "log.txt").write_text("changed")
            with self.assertRaisesRegex(ValueError, "Source changed"):
                trial.inputs(self.root)


class Deadline(unittest.TestCase):
    def test_slow_headers_and_body(self):
        import http.client
        import socket
        import threading

        for body in (True, False):
            with self.subTest(body=body), TemporaryDirectory() as tmp:
                client, server = socket.socketpair()
                with client, server:
                    conn = http.client.HTTPConnection("localhost")
                    conn.sock = client
                    conn.connect = lambda: None
                    response = b"HTTP/1.1 200 OK\r\nContent-Length: 3000\r\n"
                    server.sendall(response + (b'\r\n{"text":"' if body else b"X-Test: "))
                    stop = threading.Event()

                    def trickle():
                        while not stop.wait(0.01):
                            try:
                                server.sendall(b"a")
                            except OSError:
                                return

                    writer = threading.Thread(target=trickle, daemon=True)
                    writer.start()
                    start = time.monotonic()
                    try:
                        with (
                            patch.object(
                                study.service.admission, "before_post", side_effect=[0.5, 0.15]
                            ),
                            self.assertRaises((ValueError, OSError, http.client.HTTPException)),
                        ):
                            study.service.exchange(
                                conn, "POST", study.CHAT, b"{}", Path(tmp) / "probe", start + 2, {}
                            )
                    finally:
                        stop.set()
                        writer.join(1)
                    self.assertLess(time.monotonic() - start, 1.5)
                    if body:
                        self.assertTrue(
                            (Path(tmp) / "probe.response").read_bytes().startswith(b'{"text":"')
                        )

    def test_teardown_deadline_reaps_before_disarming(self):
        from unittest.mock import Mock

        for point in ("wait", "join"):
            with self.subTest(point=point):
                owned = Mock()
                owned.poll.return_value = None
                owned.wait.return_value = 0
                expired = study.control.Expired("assignment expired")
                getattr(owned, point).side_effect = [expired, None]
                errors = study.probe._reap(owned, owned)
                self.assertEqual(errors, [expired])
                methods = [c[0] for c in owned.mock_calls]
                self.assertLess(methods.index("wait"), methods.index("cancel"))
                if point == "wait":
                    self.assertEqual(methods[1:5], ["terminate", "wait", "kill", "wait"])
                self.assertEqual(methods[-1], "join")

    def test_stalled_caller_is_joined_before_restoring(self):
        from threading import Event, current_thread
        from unittest.mock import Mock
        from myrmia.workers import openai_compat as chat

        with TemporaryDirectory() as tmp:
            finished = Event()
            process = Mock()
            process.kill.side_effect = finished.set
            folder = Path(tmp)
            deadline = time.monotonic() + 10
            rpc = study.service.Endpoint(process, deadline, folder)
            obs = study.Observer(False, folder, rpc, 1, deadline, folder / "log", SMOKE)

            threads = []

            def blocked(*args, **kwargs):
                threads.append(current_thread())
                finished.wait(3)
                return dict(unavailable=True)

            with (
                patch.object(study.probe, "owns_port", return_value=True),
                patch.object(chat, "_get_json", blocked),
                self.assertRaises(TimeoutError),
                obs.capture(),
            ):
                study.admission.metadata(chat._get_json, sim.ENDPOINT[:-3] + "/slots", timeout=0.15)
            process.kill.assert_called_once()
            self.assertEqual(len(threads), 1)
            self.assertFalse(threads[0].is_alive())

    def test_durable_request_boundary(self):
        from unittest.mock import Mock

        with TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "wire-001"
            conn = Mock()

            def inspect(*args):
                self.assertGreater(study.load(prefix.with_suffix(".boundary"))["remaining"], 0)
                raise TimeoutError("during request")

            conn.request.side_effect = inspect
            with (
                patch.object(study.admission, "before_post", side_effect=lambda left: left),
                self.assertRaisesRegex(TimeoutError, "during request"),
            ):
                study.service.exchange(
                    conn, "POST", study.CHAT, b"{}", prefix, time.monotonic() + 5, {}
                )
            conn.request.assert_called_once()

    def test_service_crash_is_a_stop(self):
        from unittest.mock import Mock

        process = Mock()
        process.poll.return_value = process.wait.return_value = -11
        errors = study.probe._reap(process, None)
        self.assertIn("Service exit status -11", [str(e) for e in errors])

    def test_cleanup_error_does_not_mask_primary_error(self):
        from unittest.mock import Mock

        conn = Mock()
        conn.close.side_effect = OSError("cleanup failed")
        info = {}
        with patch.object(study.service.threading, "Timer") as timer:
            with (
                self.assertRaisesRegex(TimeoutError, "primary"),
                study.service.connected(conn, time.monotonic() + 5, False, info),
            ):
                raise TimeoutError("primary")
            timer.return_value.join.assert_called_once()
        self.assertIn("cleanup failed", info["cleanup_errors"])
