"""Dedicated service registration, active metadata, admission and call fidelity."""

import json
import os
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from myrmia import (
    Client,
    allocation,
    cli,
    delivery_choice,
    documents,
    ollama_review,
    paged,
    project_tokens,
    resources,
    submission,
    usage,
)
from myrmia.workers import worker_from_row, openai_compat as adapter
from myrmia.workers.base import WorkerRequest
from tests.test_models import reply
from tests.test_paragraph_delivery import delivery, rows

ENDPOINT = "http://127.0.0.1:21434/v1"
MODEL = ollama_review.MODEL
ITEM = dict(name=MODEL, model=MODEL, context_length=262144)
PS = {"models": [ITEM]}
API = ENDPOINT[:-3] + "/api/ps"
GGUF = "Qwen4-local.GGUF"


class LocalOllama(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(
            os.environ, HOME=self.tmp.name, MYRMIA_OPENJEV="off", MYRMIA_API_ENDPOINT=""
        )
        env.start()
        self.addCleanup(env.stop)
        self.client = Client(self.tmp.name)
        self.addCleanup(self.client.close)
        self.store = self.client._store
        self.wid = self.client.add_worker(MODEL, endpoint=ENDPOINT, ollama=True)
        self.row = self.store.get_worker(self.wid)

    def upsert(self, **overrides):
        options = dict(model=MODEL, endpoint=ENDPOINT, est_cost_per_call=0, ollama=True)
        options.update(overrides)
        self.store.upsert_worker(self.wid, "openai", "local", **options)

    def test_invalid_registrations(self):
        for endpoint in [
            None,
            ollama_review.ENDPOINT,
            ENDPOINT.replace("21434", "1234"),
            ENDPOINT.replace("21434", "65536"),
            ENDPOINT.replace("21434", "021434"),
            ENDPOINT.replace("127.0.0.1", "localhost"),
            "https://example.org/v1",
            "http://localhost:9876/v1",
            ENDPOINT + "/",
            ENDPOINT + "?test",
        ]:
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                self.client.add_worker("other", endpoint=endpoint, ollama=True)
        with self.assertRaises(TypeError):
            self.client.add_worker("other", endpoint=ENDPOINT, ollama=1)
        with patch("myrmia.board.cloud.register") as register:
            for more in (dict(provider="ssh"), dict(source="keychain"), dict(provider="openai")):
                with self.assertRaises(ValueError):
                    self.client.add_worker("other", endpoint=ENDPOINT, ollama=True, **more)
            with self.assertRaises(ValueError):
                self.client._change("workers", model=MODEL, provider="openai", ollama=True)
            register.assert_not_called()
        for options in [
            dict(provider="ssh"),
            dict(credential_source="env"),
            dict(ollama=1),
            dict(est_cost_per_call=0.01),
            dict(model=GGUF),
            dict(model="chat:cloud"),
        ]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.upsert(**options)
        self.assertEqual(self.client.workers(), [self.row])

    def test_worker_identity_and_protocol_change(self):
        self.assertFalse(ollama_review.eligible(self.row))
        self.client.configure_worker(self.wid, reasoning="auto")
        with self.assertRaises(ValueError):
            self.client.configure_worker(self.wid, reasoning="medium")
        self.store.record_worker_test(self.wid, {"ok": True})
        self.upsert(ollama=False)
        new = self.store.get_worker(self.wid)
        self.assertFalse(new["ollama"])
        self.assertIsNone(new["last_test"])
        self.assertIsNone(new["last_tested_at"])
        session = SimpleNamespace(request={"options": {}, "goal": "blue"}, files=[])

        def key(row):
            return allocation.identity(row, 1, session)

        self.assertNotEqual(key(self.row), key(new))
        self.assertEqual(resources.endpoint(new), resources.endpoint(self.row))
        with patch.object(documents, "_get_json", return_value={}) as fetch:
            self.assertEqual(documents.context(new), documents.DEFAULT_CONTEXT)
            self.assertEqual(fetch.call_args.args[0], ENDPOINT[:-3] + "/props")
        self.upsert(ollama=False, model=GGUF)
        self.store.set_reasoning(self.wid, "high")
        self.upsert()
        self.assertEqual(self.store.get_worker(self.wid)["reasoning"], "auto")

    def test_earlier_booking_uses_saved_protocol(self):
        session = SimpleNamespace(store=self.store, row={})
        for original in (True, False):
            self.upsert(ollama=not original)
            selected = dict(ollama=True) if original else {}
            prior = SimpleNamespace(
                events=lambda kind: [dict(data=selected)],
                request={"options": {}, "goal": "blue"},
                files=[],
            )
            with (
                patch.object(
                    self.store,
                    "list_runs",
                    return_value=[dict(id="previous", deadline=None, root_task_id="root")],
                ),
                patch.object(self.store, "get_task", return_value=dict(worker_id=self.wid)),
                patch.object(submission, "load", return_value=prior),
                patch.object(allocation, "samples", return_value={}) as samples,
                patch.object(allocation, "_forecast_graph", return_value={}),
            ):
                allocation.commitments(session, self.row)
            self.assertEqual(
                samples.call_args.args[1],
                allocation.identity(dict(self.row, ollama=original), 1, prior),
            )

    def test_migration(self):
        with TemporaryDirectory() as state:
            with Client(state) as client:
                wid = client.add_worker(MODEL, endpoint=ENDPOINT)
                path = client._store.db_path
            with sqlite3.connect(path) as conn:
                # Emulate a previous registration without the opt-in column.
                columns = ",".join(
                    r[1] for r in conn.execute("pragma table_info(workers)") if r[1] != "ollama"
                )
                conn.execute("CREATE TABLE vintage AS SELECT " + columns + " FROM workers")
                conn.execute("DROP TABLE workers")
                conn.execute("ALTER TABLE vintage RENAME TO workers")
            conn.close()
            with Client(state) as client:
                row = client.workers()[0]
                self.assertEqual(row["id"], wid)
                self.assertFalse(row["ollama"])
                self.assertFalse(worker_from_row(row).ollama)

    def test_credentials(self):
        worker = worker_from_row(self.row)
        with (
            patch.dict(os.environ, MYRMIA_API_ENDPOINT=ENDPOINT, MYRMIA_API_KEY="test"),
            patch.object(adapter, "_get_json") as get,
            patch.object(adapter, "_post_json") as send,
        ):
            for callback in [
                self.upsert,
                lambda: worker_from_row(self.row),
                lambda: documents.context(self.row),
            ]:
                with self.assertRaises(ValueError):
                    callback()
            self.assertFalse(worker.test()["ok"])
            get.assert_not_called()
            send.assert_not_called()

    def test_metadata_is_required(self):
        with patch.object(documents, "_get_json", return_value=PS) as fetch:
            self.assertEqual(documents.active_window(self.row, 4096), 4096)
            self.assertEqual(documents.active_window(self.row), 262144)
            self.assertEqual(fetch.call_args.args[0], API)
        for data in [
            None,
            {},
            {"models": []},
            {"models": [ITEM, dict(name="other")]},
            {"models": [dict(ITEM, name="other")]},
            {"models": [dict(ITEM, model="other")]},
            *(
                {"models": [dict(ITEM, context_length=size)]}
                for size in (True, -1, 0, "5000", None)
            ),
        ]:
            with (
                self.subTest(data=data),
                patch.object(documents, "_get_json", return_value=data),
                self.assertRaises(ValueError),
            ):
                documents.active_window(self.row, 4096)
        with (
            patch.object(documents, "_get_json", side_effect=OSError),
            self.assertRaises(ValueError),
        ):
            documents.context(self.row)

    def test_duplicate_metadata_keys(self):
        with patch("urllib.request.build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.read.return_value = b'{"models":[{"name":"a","name":"b"}]}'
            with self.assertRaises(ValueError):
                adapter._get_json(API)

    def test_wrong_meter_and_conflicting_model(self):
        config = paged.configuration(
            self.row,
            documents.DocumentOptions(context=4096, tokenizer="llama.cpp", evidence_fraction=1),
        )
        with patch("myrmia.paged._get_json") as get:
            with self.assertRaises(ValueError):
                paged.Budget(self.row, config)
            with self.assertRaises(ValueError):
                project_tokens.check_worker(self.row)
            get.assert_not_called()
        with self.assertRaises(ValueError):
            worker_from_row(dict(self.row, model=GGUF))
        with patch.object(usage, "_get_json") as fetch, patch.object(usage, "_post_json") as post:
            usage._estimate(
                dict(endpoint=ENDPOINT, ollama=True),
                dict(content="answer"),
                dict(provider="local", model=GGUF, identity="match", generated_tokens=3),
            )
            fetch.assert_not_called()
            post.assert_not_called()

    def test_confirmation_cannot_change_protocol(self):
        with submission.intake(
            self.store, "ask", "Hi", format="auto", confirm_delivery=True
        ) as session:
            session.select(self.row, False, True)
            delivery_choice.check_worker(session, self.row)
            with self.assertRaisesRegex(ValueError, "changed"):
                delivery_choice.check_worker(session, dict(self.row, ollama=False))
            with (
                patch.dict(os.environ, MYRMIA_API_ENDPOINT=ENDPOINT, MYRMIA_API_KEY="test"),
                self.assertRaisesRegex(ValueError, "credentials"),
            ):
                delivery_choice.check_worker(session, self.row)

    def test_probe_cannot_certify_a_replacement(self):
        args = SimpleNamespace(workers_cmd="test", id=self.wid)
        for phase in ("metadata", "post"):

            def metadata(*args, **kwargs):
                if phase == "metadata":
                    self.upsert(ollama=False)
                return PS

            def post(*args, **kwargs):
                self.upsert(ollama=False)
                return dict(reply("OK"), model=MODEL)

            for probe in (lambda: self.client.test_worker(self.wid), lambda: cli.cmd_workers(args)):
                self.upsert()
                with (
                    patch.object(cli, "open_store", return_value=self.store),
                    patch.object(adapter, "_get_json", side_effect=metadata),
                    patch.object(adapter, "_post_json", side_effect=post) as send,
                    self.assertRaisesRegex(ValueError, "registration changed"),
                ):
                    probe()
                self.assertEqual(send.call_count, int(phase == "post"))
                self.assertIsNone(self.store.get_worker(self.wid)["last_test"])

    def test_named_plan_cannot_change_protocol_while_queued(self):
        plan = dict(root=dict(id="root", goal="Name one color", worker=self.wid))
        run = self.client.submit_plan("Name one color", plan, max_calls=1)
        with self.assertRaisesRegex(ValueError, "tasks are queued"):
            self.upsert(ollama=False)
        with (
            patch.object(adapter, "_get_json", return_value=PS) as get,
            patch.object(
                adapter, "_post_json", return_value=dict(reply("blue"), model=MODEL)
            ) as send,
        ):
            run.wait(timeout=5)
            get.assert_called_once()
            self.assertEqual(send.call_args.args[1]["reasoning_effort"], "none")
            self.assertEqual(run.status, "completed")
        self.upsert(ollama=False)

    def test_reserved_review_keeps_the_service(self):
        attempts = []

        def post(url, payload, **kwargs):
            self.assertEqual(url, ENDPOINT + "/chat/completions")
            self.assertEqual(payload["reasoning_effort"], "none")
            if not attempts:
                with self.assertRaisesRegex(ValueError, "reserved or running"):
                    self.upsert(ollama=False)
            attempts.append(payload)
            return dict(reply("blue" if len(attempts) == 1 else "PASS"), model=MODEL)

        plan = dict(
            root=dict(id="root", goal="Name one color", check="Correct color name", worker=self.wid)
        )
        with (
            patch.object(adapter, "_get_json", return_value=PS) as get,
            patch.object(adapter, "_post_json", side_effect=post),
        ):
            run = self.client.submit_plan("Name one color", plan, max_calls=2).wait(timeout=5)
            self.assertEqual(run.status, "completed")
            self.assertEqual(get.call_count, 2)
            self.assertEqual(len(attempts), 2)
        self.upsert(ollama=False)

    def test_plan_without_submission_rechecks_registration(self):
        def change_protocol(*args, **kwargs):
            self.upsert(ollama=False)
            return PS

        plan = dict(root=dict(id="root", goal="Name one color", worker=self.wid))
        with (
            patch.object(adapter, "_get_json", side_effect=change_protocol) as get,
            patch.object(
                adapter, "_post_json", return_value=dict(reply("blue"), model=MODEL)
            ) as send,
        ):
            run = self.client.submit_plan("Name one color", plan, max_calls=1).wait(timeout=5)
            get.assert_called_once()
            send.assert_not_called()
            self.assertEqual(run.status, "failed")

    def test_admission(self):
        worker = worker_from_row(self.row)
        for data in (
            {"models": [dict(ITEM, context_length=2048)]},
            {"models": []},
            {"models": [ITEM, ITEM]},
        ):
            with (
                patch.object(adapter, "_get_json", return_value=data),
                patch.object(adapter, "_post_json") as post,
            ):
                result = worker.run(WorkerRequest(prompt="Hi", meta={"project_window": 4096}))
                self.assertFalse(result.ok)
                self.assertFalse(result.meta["retryable"])
                post.assert_not_called()
        with submission.intake(self.store, "ask", "Hi", format="auto") as session:
            session.select(self.row, False, True)
            session.limits(16, 600)
            role = dict(kind="draft", worker=self.wid)
            self.upsert(ollama=False)
            with self.assertRaisesRegex(ValueError, "switch workers"):
                session.attach(WorkerRequest(prompt="Hi"), role, planning=True)
            self.upsert()
            req = WorkerRequest(prompt="Hi")
            with patch.object(documents, "_get_json", return_value=PS):
                session.attach(req, role, planning=True)
            self.assertTrue(req.meta["authorized"]())
            self.upsert(ollama=False)
            with (
                patch.object(adapter, "_get_json", return_value=PS),
                patch.object(adapter, "_post_json") as post,
            ):
                result = worker.run(req)
                self.assertFalse(result.ok)
                self.assertIn("changed", result.error)
                post.assert_not_called()


class Equivalence(TestCase):
    def test_scripted_document_routes(self):
        def capture(trace):
            events = trace["events"]
            sends = rows(events, "send")
            self.assertEqual(len(sends), 11)
            self.assertTrue(all(e["payload"]["reasoning_effort"] == "none" for e in sends))
            self.assertTrue(all(e["window"] == 262144 for e in rows(events, "context")))
            self.assertEqual(trace["result_manifest"]["run_status"], "completed")
            return dict(
                requests=[
                    json.loads(json.dumps(e["payload"]).replace(trace["run_id"], "RUN"))
                    for e in sends
                ],
                labels=[e.get("paragraph_labels") for e in sends],
                roles=[e["role"]["kind"] for e in sends],
                commands=[(e["command"], e["result"]) for e in rows(events, "workspace")],
                replies=[
                    (e["model"], e["content"], e["tools"], e["finish"], e["usage"])
                    for e in rows(events, "receive")
                ],
                limits=[
                    (
                        e["role"]["kind"],
                        e["remaining_calls"],
                        e["mandatory"],
                        e["service_class"],
                        e["request_floor_s"],
                    )
                    for e in rows(events, "allowance")
                ],
                service=[
                    (e["operation"], e["turn"], e["complete"], e["slots"])
                    for e in rows(events, "service")
                ],
                balance=trace["balance"],
            )

        for labels in (False, True):
            ordinary = delivery(labels)
            dedicated = delivery(labels, endpoint=ENDPOINT, ollama=True)
            self.assertNotIn("ollama", rows(ordinary["events"], "selected")[0])
            self.assertIs(rows(dedicated["events"], "selected")[0]["ollama"], True)
            self.assertEqual(capture(ordinary), capture(dedicated))
