"""Reopen recorded output contracts separately from private calls and working files."""

from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from myrmia.store import Store
from myrmia import Client, Job, results
from tests.test_models import reply
from tests.test_project_inputs import nested_outputs


class Outcomes(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.state = self.root / "state"
        self.client = Client(self.state, repair_limit=0)
        self.addCleanup(self.client.close)
        self.client._controller.capacity.directory = self.root / "leases"
        self.worker = self.client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
        for target in ("myrmia.documents._get_json", "myrmia.workers.openai_compat._post_json"):
            p = patch(target)
            self.addCleanup(p.stop)
            self.post = p.start()
            self.post.return_value = dict(
                model_alias="mock", default_generation_settings=dict(n_ctx=32768)
            )

    def cli(self, *args, check=True):
        return subprocess.run(
            [sys.executable, "-m", "myrmia", "--state-dir", str(self.state), *args],
            capture_output=True,
            text=True,
            check=check,
            timeout=12,
        )

    def test_nested(self):
        run, expected = nested_outputs(self.client, self.worker, self.root / "nested", self.post)
        m = run.result_manifest()
        self.assertEqual(
            {x["target"]: run.file(x["path"]).read_text() for x in m["items"]}, expected
        )
        self.assertEqual(m, run.submission_trace()["result_manifest"])
        self.client.close()
        self.assertEqual(
            json.loads(self.cli("results", run.id, "--candidates").stdout), m.pop("candidates")
        )
        self.assertEqual(json.loads(self.cli("results", m["submission_id"]).stdout), m)

    def test_renamed(self):
        self.post.side_effect = [reply("print(2)"), reply("PASS")]
        run = self.client.submit(
            Job(
                "Fix main.py and return the modified source as result.py.",
                self.worker,
                "Correct",
                files={"main.py": "print(1)"},
                max_calls=2,
            )
        ).wait(5)
        m = run.result_manifest()
        self.assertEqual(
            [(x["source"], x["target"], x["status"]) for x in m["items"]],
            [(None, "result.py", "published"), ("main.py", "result.py", "published")],
        )
        self.assertEqual(len(m["publication"]["files"]), 1)

    def test_implicit_page_name_does_not_rename_an_edit(self):
        job = Job(
            "Modify main.html and return a single HTML page.",
            self.worker,
            "Correct",
            files={"main.html": "<html>Old</html>"},
        )
        self.post.return_value = reply("<html>Updated</html>")
        run = self.client.submit(job).wait(5)
        self.assertEqual(run.status, "failed")
        items = run.result_manifest()["items"]
        self.assertIn(
            ("main.html", "main.html", "missing"),
            [(x["source"], x["target"], x["status"]) for x in items],
        )
        self.assertIn(("index.html", "candidate_only"), [(x["target"], x["status"]) for x in items])

    def test_separate_preflight_edit(self):
        job = Job(
            "Modify main.py in place and write report.md.",
            self.worker,
            "Check files",
            files={"main.py": "A"},
        )
        with self.assertRaisesRegex(ValueError, "separate project change") as exc:
            self.client.submit(job)
        m = self.client.trace(exc.exception.submission_id)["result_manifest"]
        self.assertIn(
            ("main.py", None, "not_started"),
            [(i["source"], i["target"], i["status"]) for i in m["items"]],
        )

    def test_cached_row(self):
        from myrmia import submission

        store = self.client._store
        with submission.intake(store, "ask", "Return a sentence") as session:
            old = submission.load(store, session.id)
            session.capture([("notes.txt", b"A")])
            session.finish("stopped")
        t = old.trace()
        self.assertEqual(t["result_manifest"], results.read(store, session.id))
        self.assertEqual(t["status"], "stopped")
        self.assertEqual(t["files"][0]["path"], "notes.txt")

    def test_missing_input_targets(self):
        self.client.close()
        result = self.cli(
            "ask",
            "Write report.md and data.csv.",
            "--input",
            str(self.root / "missing.txt"),
            "--worker",
            self.worker,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        sid = json.loads(self.cli("trace").stdout)[0]["id"]
        m = json.loads(self.cli("results", sid).stdout)
        self.assertEqual([item["target"] for item in m["items"]], ["report.md", "data.csv"])

    def test_preflight(self):
        self.client.close()
        for goal, names in [
            ("Write report.md.", ["report.md"]),
            ("Write report.md and results.csv.", ["report.md", "results.csv"]),
        ]:
            result = self.cli("ask", goal, "--worker", self.worker, check=False)
            self.assertNotEqual(result.returncode, 0)
            sid = json.loads(self.cli("trace").stdout)[0]["id"]
            self.assertIn(sid, result.stderr)
            m = json.loads(self.cli("results", sid).stdout)
            self.assertTrue(m["contract_recorded"])
            self.assertEqual([i["target"] for i in m["items"]], names)
            self.assertIsNone(m["run_id"])
            self.assertEqual([i["status"] for i in m["items"]], ["not_started"] * len(names))
        with self.assertRaisesRegex(ValueError, "Unknown submission"):
            with closing(Store(self.state)) as store:
                results.read(store, "unknown")

    def test_reopen(self):
        self.post.side_effect = [reply("A"), reply("PASS"), reply("B"), reply("PASS")]
        run = self.client.submit_prompt("Say A", worker=self.worker, plan=False).wait(5)
        old = run.result_manifest()
        self.assertTrue(old["publication"])
        store = self.client._store
        with store.atomic():
            for i in range(510):
                store.log_event(run.id, None, "diagnostic", dict(n=i))
        with patch("myrmia.submission.load", side_effect=AssertionError("loaded call history")):
            self.assertEqual(run.result_manifest(), old)
        with closing(Store(self.state)) as observer:
            with results.snapshot(observer):
                self.assertEqual(results.read(observer, run.id), old)
                run.resume("Now say B")
                self.assertEqual(results.read(observer, run.id), old)
            changed = results.read(observer, run.id)
            self.assertIsNone(changed["publication"])
            self.assertEqual(changed["items"][0]["status"], "candidate_only")
            run.wait(5)
            updated = results.read(observer, run.id)
            self.assertEqual(updated, run.submission_trace()["result_manifest"])
            self.assertEqual(run.file(updated["publication"]["files"][0]).read_text(), "B")
            self.assertEqual(len(updated["candidates"]), 2)

    def test_legacy(self):
        # The scripted demo deliberately fails its first attempt.
        self.client.close()
        with Client(self.state) as client:
            run = client.demo().wait(8)
            self.assertTrue(run.artifacts())
            with self.assertRaisesRegex(ValueError, "no linked submission"):
                run.result_manifest()
            self.assertIn("no linked submission", self.cli("results", run.id, check=False).stderr)
            self.assertIn(run.artifacts()[0].name, self.cli("artifacts", run.id).stdout)
        data = results.describe(
            dict(id="s", run_id="r", status="linked"),
            dict(status="running"),
            dict(id="root", expected=None, reply_name="changes.patch"),
            [dict(kind="requirements", data=dict(output="patch", kind_of_request="artifact"))],
            [],
        )
        self.assertEqual([x["description"] for x in data["items"]], ["Output file", "patch"])

    def test_root_only(self):
        def event(task, kind, name):
            return dict(
                task_id=task,
                type=kind,
                detail=json.dumps(dict(attempt="same", files=["artifacts/same/" + name])),
            )

        run = dict(status="completed", root_task_id="root")
        versions = results.versions(
            run,
            [
                event("root", "artifact_published", "old"),
                event("root", "artifact_published", "new"),
                event("child", "artifact_published", "other"),
            ],
        )
        self.assertEqual([v["current"] for v in versions], [False, True, False])
        data = results.describe(
            dict(id="s", run_id="r", status="linked"),
            run,
            dict(id="root", expected=None, reply_name=None),
            [
                dict(kind="requirements", data=dict(edit_targets=["old", "new"])),
                dict(kind="additional_edits", data=dict(paths=["other"])),
            ],
            versions,
        )
        self.assertEqual([i["status"] for i in data["items"]], ["missing", "published", "missing"])
