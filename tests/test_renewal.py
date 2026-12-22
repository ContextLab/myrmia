"""Explicit allowance replacements, intervention records and clocks."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client, balances, cli
from myrmia.continuation import project
from tests.test_models import reply
from tests.test_project_inputs import PLAN


class Renewal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "state #1?"
        self.client = Client(self.path)
        self.addCleanup(self.client.close)
        self.worker = self.client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
        self.post = self.enter_patch("myrmia.workers.openai_compat._post_json")
        self.enter_patch("myrmia.documents._get_json").return_value = {}

    def enter_patch(self, target):
        p = patch(target)
        self.addCleanup(p.stop)
        return p.start()

    def completed(self, planned=False):
        self.post.side_effect = ([reply(PLAN)] if planned else []) + [reply("24"), reply("PASS")]
        return self.client.submit_prompt(
            "What is twenty plus four?", worker=self.worker, max_calls=16, plan=planned
        ).wait(5)

    def test_preview_matches_every_surface(self):
        for plan in [False, True]:
            r = self.completed(plan)
            before = r.submission_trace()
            self.assertEqual(r.status, "completed")
            limits = dict(max_calls=4, deadline="2m")
            view = r.preview_resume(**limits)
            self.assertEqual(view["current"]["ceiling"], 16)
            self.assertEqual(view["max_calls"], 6)
            self.assertEqual(view["submission_ceiling"], 6 + int(plan))
            self.assertEqual(view["deadline"] - view["projected_at"], 120)
            self.assertTrue(view["requires_note"])
            self.assertEqual(
                self.client._change("preview-resume", run_id=r.id, **limits)["confirmation"],
                view["confirmation"],
            )
            with self.assertRaisesRegex(ValueError, "changed"):
                r.resume("Show steps", max_calls=5, confirmation=view["confirmation"])
            self.assertEqual(before, r.submission_trace())
            r.resume("Show steps", confirmation=view["confirmation"], **limits)
            t = r.submission_trace()
            self.assertEqual(t["balance"]["discrepancies"], [])
            self.assertEqual(t["balance"]["uncommitted"], 4)
            self.assertEqual(t["balance"]["ceiling"], view["submission_ceiling"])
            self.assertEqual(t["segments"][-1]["kind"], "extension")
            self.assertEqual(t["segments"][-1]["calls"], [])
            t["run"]["max_calls"] += 1
            self.assertTrue(balances.reconcile(t)["discrepancies"])
            r.halt()

    def test_effective_handoff(self):
        self.post.side_effect = [reply(PLAN), reply("result"), reply("PASS")]
        body = dict(worker=self.worker, goal="Compare", max_calls=16, trace=True)
        draft = self.client._change("draft", **body)
        body.update(check="Check", draft_id=draft["submission_id"], max_calls=10)
        rid = self.client._change("submit", **body)["run_id"]
        run = self.client.run(rid).wait(5)
        view = run.preview_resume(max_calls=4)
        self.assertEqual(view["current"]["initial_ceiling"], 16)
        self.assertEqual(view["current"]["handoff_ceiling"], 10)
        self.assertEqual(view["previous_max_calls"], 9)
        self.assertEqual(view["submission_ceiling"], 7)

    def test_waiting_extension_is_not_an_answer(self):
        self.post.side_effect = [
            reply('MYRMIA {"question":"Which county?"}'),
            reply("A"),
            reply("PASS"),
        ]
        r = self.client.submit_prompt(
            "List local options", worker=self.worker, max_calls=3, plan=False
        ).wait(5)
        q = r.submission_trace()["pending"][0]
        self.assertTrue(r.preview_resume()["awaits_response"])
        c = r.preview_resume()["confirmation"]
        self.assertEqual(c["pending"], [dict(id=q["id"], version=q["version"])])
        r.resume(confirmation=c)
        with self.assertRaisesRegex(ValueError, "changed"):
            r.resume(confirmation=c)
        r.resume(max_calls=2)
        self.assertEqual(self.post.call_count, 1)
        self.client.close()
        with Client(self.path) as client:
            r = client.run(r.id)
            r.respond(q["id"], "County Alpha").wait(5)
            trace = r.submission_trace()
            self.assertEqual(r.status, "completed")
            self.assertEqual(trace["balance"]["discrepancies"], [])
            self.assertEqual(
                [(s["kind"], len(s["calls"])) for s in trace["segments"]],
                [("initial", 1), ("extension", 0), ("extension", 0), ("response", 2)],
            )
            events = [e for e in trace["run_events"] if e["type"] == "limits_updated"]
            events[1]["detail"] = json.dumps(
                dict(json.loads(events[1]["detail"]), previous_max_calls=123)
            )
            self.assertTrue(balances.reconcile(trace)["discrepancies"])

    def test_cli_preview_never_recovers(self):
        r = self.completed()
        store = self.client._store
        other = store.create_run("Interrupted")
        task = store.create_task(other, "other", "other")
        self.assertTrue(store.reserve(other, task, "test-interrupted", self.worker, "solve", 0))
        store.mark_dispatched("test-interrupted")
        args = ["--state-dir", str(self.path), "resume", r.id, "--unlimited", "--untimed"]
        before = list(store._conn.iterdump())
        out = StringIO()
        with patch("myrmia.api.Client", side_effect=AssertionError), redirect_stdout(out):
            with patch.dict("os.environ", HOME=str(self.path.parent)):
                cli.main(
                    [
                        args[0],
                        "~/" + self.path.name,
                        *args[2:],
                        "--note",
                        "Use a new file",
                        "--preview",
                    ]
                )
        self.assertEqual(before, list(store._conn.iterdump()))
        data = json.loads(out.getvalue())
        self.assertFalse(data["cleanup_checked"])
        self.assertIsNone(data["max_calls"])
        self.assertIsNone(data["deadline"])
        missing = self.path / "missing"
        with self.assertRaises(SystemExit):
            cli.main(["--state-dir", str(missing), *args[2:], "--preview"])
        self.assertFalse(missing.exists())
        self.client.close()
        with redirect_stdout(StringIO()):
            cli.main([*args, "--note", "Give details"])
        with Client(self.path) as client:
            self.assertIsNone(client.run(r.id).snapshot()["run"]["max_calls"])

    def test_repeated_expiry_and_rollback(self):
        store = self.client._store
        rid = store.create_run("Clock")
        with (
            patch("myrmia.store.time.time", return_value=1000),
            patch("myrmia.store.time.monotonic", return_value=2000) as mono,
        ):
            store.renew_limits(rid, 5, 60)
            mono.return_value = 2061
            self.assertLessEqual(store.remaining_time(rid), 0)
            with self.assertRaises(RuntimeError):
                with store.atomic():
                    store.renew_limits(rid, 5, 60)
                    self.assertEqual(store.remaining_time(rid), 60)
                    raise RuntimeError()
            self.assertLessEqual(store.remaining_time(rid), 0)
            store.renew_limits(rid, 5, 60)
            self.assertEqual(store.remaining_time(rid), 60)
            store._countdowns.clear()
            mono.return_value += 1
            self.assertEqual(store.remaining_time(rid), 59)

    def test_invalid(self):
        r = self.completed()
        run = r.snapshot()["run"]
        for calls, seconds in [
            (True, 60),
            (1, True),
            (0, None),
            (2**63, 60),
            (1, float("inf")),
            (1, 1e-12),
            (1, 1e20),
        ]:
            with self.assertRaises(ValueError):
                project(run, calls, seconds, 2e9)
        with self.assertRaises(ValueError):
            r.resume("Try again", max_calls=2**63)
        self.assertEqual(r.status, "completed")

    def test_planning_overflow_and_stale_ledger(self):
        r = self.completed(True)
        for action in [
            lambda: r.preview_resume(max_calls=2**63 - 3),
            lambda: r.resume("Show work", max_calls=2**63 - 3),
        ]:
            with self.assertRaisesRegex(ValueError, "too large"):
                action()
        view = r.preview_resume()
        with self.client._store.atomic():
            self.client._store._conn.execute("UPDATE runs SET max_calls=9 WHERE id=?", (r.id,))
        with self.assertRaisesRegex(ValueError, "discrepant"):
            r.resume("Show work", confirmation=view["confirmation"])
        self.assertEqual(r.status, "completed")

    def test_failed_transaction_does_not_undo_elapsed_time(self):
        self.post.return_value = reply('MYRMIA {"question":"Which county?"}')
        r = self.client.submit_prompt("List local options", worker=self.worker, plan=False).wait(5)
        q = r.submission_trace()["pending"][0]["id"]
        with (
            patch("myrmia.store.time.time", return_value=1000) as wall,
            patch("myrmia.store.time.monotonic", return_value=5000) as mono,
        ):
            r.resume(max_calls=5, deadline=60)
            wall.return_value = 1061
            with self.assertRaisesRegex(ValueError, "expired"):
                r.respond(q, "County Alpha")
            wall.return_value = 1000
            mono.return_value = 5001
            with self.assertRaisesRegex(ValueError, "expired"):
                r.respond(q, "County Alpha")

    def test_legacy_deadline_and_large_counts(self):
        r = self.completed()
        with self.client._store.atomic():
            self.client._store._conn.execute(
                "UPDATE runs SET deadline=? WHERE id=?", (10**12, r.id)
            )
        limits = dict(deadline=None, max_calls=2**53 + 1)
        view = r.preview_resume(**limits)
        self.assertIn("range", view["previous_expiry"])
        self.assertEqual(view["call_labels"]["updated"], str(2**53 + 3))
        r.resume("Give details", **limits, confirmation=view["confirmation"])
        self.assertEqual(r.snapshot()["run"]["max_calls"], 2**53 + 3)

    def test_missing_or_unsettled_balance(self):
        run = self.completed()
        store = self.client._store
        for query in (
            "UPDATE runs SET calls_reserved=calls_reserved+1",
            "UPDATE runs SET budget_charged=-1",
            "DELETE FROM submission_events WHERE kind='limits'",
            "UPDATE submissions SET run_id=NULL",
        ):
            with store.atomic(), self.assertRaisesRegex(ValueError, "discrepant"):
                try:
                    store._conn.execute("SAVEPOINT edit")
                    store._conn.execute(query)
                    run.preview_resume()
                finally:
                    store._conn.execute("ROLLBACK TO edit")
                    store._conn.execute("RELEASE edit")
