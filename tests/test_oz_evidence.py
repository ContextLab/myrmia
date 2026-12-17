"""Full source audit and independent review gates, without model inference."""

import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from benchmarks import oz_evidence as oz
from tests.test_evidence import Model


class ReviewerFixture(Model):
    def reply(self, r):
        if r["role"] == "probe":
            return "OK"
        if r["role"] == "read":
            return "Mira was born in the city. | A"
        if r["role"] == "section":
            return f"Mira visited the city in year {r['seq']}."
        if r["role"] in ("plan", "write", "merge"):
            return "NONE"
        return "YES"


class OzTest(unittest.TestCase):
    def test_busy_pool_preserves_single_dispatch(self):
        from myrmia.admission import Pool

        pool_path = self.folder / "test-pool"
        client = oz.Client(self.folder / "state", max_workers=1)
        self.addCleanup(client.close)
        client.complete_reader.controller.local_pool.path = pool_path
        manifest = dict(files=self.files, source=oz.code(), options=oz.OPTIONS)
        with (
            patch.object(oz, "verify_threads"),
            patch.object(oz, "readiness"),
            patch.object(oz, "Client", return_value=client),
            patch.object(client.complete_reader, "stage") as stage,
            Pool(pool_path).reserve(),
            self.assertRaisesRegex(ValueError, "pool is in use"),
        ):
            oz.run(self.folder, manifest)
        stage.assert_not_called()
        self.assertFalse((self.folder / "dispatch.json").exists())

    def test_unavailable_runtime_or_layout_blocks_dispatch(self):
        pinned = dict(weights="abc", build="native", libraries={}, cpu_threads=4)
        with patch.object(oz, "preflight", return_value={}), patch.object(oz, "render") as render:
            with self.assertRaisesRegex(ValueError, "runtime changed"):
                oz.readiness(pinned)
            render.assert_not_called()
        with (
            patch.object(oz, "preflight", return_value=pinned),
            patch.object(oz, "render", side_effect=FileNotFoundError),
        ):
            with self.assertRaises(FileNotFoundError):
                oz.readiness(pinned)

    def setUp(self):
        # Isolate this legacy unit test from the production study launcher.
        from tests.study_fixtures import archived_functions, OZ_EVIDENCE

        archived_functions(self, OZ_EVIDENCE)

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        from tests.literary_fixture import install

        self.books, self.files, self.events = install(self, oz, self.folder)
        self.report = [
            dict(
                book=i,
                title=name[3:-4],
                claims=[dict(id=i, text=" ".join(t.decode().split()[:60]))],
            )
            for i, (name, t) in enumerate(self.books.items(), 1)
        ]

    def test_exact_chapters_and_blinded_references(self):
        self.assertEqual(len(self.books), 14)
        self.assertEqual(sum(len(f["chapters"]) for f in self.files), 341)
        self.assertEqual(sum(map(len, self.books.values())), 3404273)
        self.assertEqual(len(self.events), 28)
        for e in self.events:
            file = self.files[e["book"] - 1]
            raw = self.books[file["name"]]
            self.assertEqual(e["quote"].encode(), raw[e["start"] : e["end"]])
            ch = file["chapters"][e["chapter"] - 1]
            self.assertTrue(ch["start"] <= e["start"] < e["end"] <= ch["end"])
            self.assertFalse(e["required"] in oz.TASK or e["paraphrase"] in oz.TASK)
        self.assertEqual("Lane 1 flooded", self.events[0]["required"])
        self.assertEqual("Lane 4 flooded", self.events[6]["required"])
        with patch("myrmia.native_worker.Worker.__init__", side_effect=AssertionError):
            prereg = oz.preregister(self.folder / "prereg")
        self.assertEqual(prereg["event_hash"], oz.KEY)
        self.assertNotIn("benchmarks/oz_events.py", oz.code())
        self.assertIn("benchmarks/oz_evidence.py", oz.code())
        self.assertEqual(oz.code()["library.zip"], oz.ARCHIVE)

    def test_verify_production_read_shapes_and_mutations(self):
        with oz.Client(self.folder / "state", max_workers=1) as client:
            reader = client.complete_reader
            reader.native_factory = ReviewerFixture
            books = {
                "01 First.txt": b"Mira was born in the city.",
                "02 Second.txt": b"Mira was born in the city.",
            }
            files = [
                dict(
                    name=n,
                    sha256=oz.digest(b),
                    chapters=[dict(start=0, end=len(b), sha256=oz.digest(b))],
                )
                for n, b in books.items()
            ]
            plan = reader.stage(
                [(n, io.BytesIO(raw)) for n, raw in books.items()], **dict(oz.OPTIONS, sections=2)
            )
            rid = plan["id"]
            reader.start(rid)
            state = reader.wait(rid)
            self.assertEqual(state["status"], "complete", state["error"])
            with reader.connection(rid) as db:
                self.assertEqual(len(oz.delivery(db, books, files)), 2)
                self.assertEqual(len(oz.sections(db, books)), 2)
                db.execute("UPDATE ev_units SET start=start+1 WHERE id=1")
                with self.assertRaises(ValueError):
                    oz.delivery(db, books, files)
                with self.assertRaises(ValueError):
                    oz.sections(db, books)
                db.rollback()
                db.execute("DELETE FROM ev_turns WHERE role='read'")
                with self.assertRaises(ValueError):
                    oz.delivery(db, books, files)

    def submit(self, name, fail=None):
        form = json.loads((self.folder / (name + ".json")).read_bytes())
        form["reviewer"] = name
        for row in form["checks"]:
            row.update(passes=row["check"] != fail, reason="Reviewed the cited spans")
            if "claims" in row:
                row["claims"] = [row["detail"]["book"]]
            if "unsupported" in row:
                row.update(unsupported=not row["passes"], contradictory_attribution=False)
        oz.write(self.folder / (name + "-submitted.json"), form)

    def grade(self):
        return oz.grade(self.folder, self.report, self.events, "seed")

    def test_missing_or_unsupported_fails_even_with_28(self):
        self.assertFalse(self.grade()["passed"])
        self.submit("first", "claim-3")
        self.submit("second")
        self.assertEqual(self.grade()["waiting_for"], "third")
        self.submit("third", "claim-3")
        score = self.grade()
        self.assertEqual(score["accuracy"], 1)
        self.assertEqual(score["unsupported"], 1)
        self.assertFalse(score["passed"])

    def test_review_may_not_add_out_of_schema_flags(self):
        self.grade()
        self.submit("first")
        path = self.folder / "first-submitted.json"
        form = json.loads(path.read_bytes())
        for row in form["checks"]:
            if "claims" in row:
                row["unsupported"] = True
        oz.write(path, form)
        with self.assertRaisesRegex(ValueError, "Invalid review item"):
            self.grade()

    def test_study_usage_bound_to_exact_dispatch(self):
        with oz.Client(self.folder / "state") as client:
            reader = client.complete_reader
            reader.native_factory = ReviewerFixture
            rid = reader.stage(
                [("first", io.BytesIO(b"one")), ("last", io.BytesIO(b"two"))],
                **dict(oz.OPTIONS, sections=2),
            )["id"]
            oz.write(self.folder / "dispatch.json", dict(id=rid, started=1))
            usage = dict(
                seconds=81, controller_rss_bytes=10, child_peak_rss_bytes=8, local_api_usd=0
            )
            with reader.connection(rid) as db:
                oz.write(self.folder / "usage.json", usage)
                self.assertIsNone(oz.verified_usage(self.folder, reader, rid, db))
                oz.commit_usage(self.folder, reader, rid, usage)
                self.assertEqual(oz.verified_usage(self.folder, reader, rid, db), usage)
                db.execute("UPDATE files SET credited=1234")
                with self.assertRaisesRegex(ValueError, "Changed dispatch"):
                    oz.verified_usage(self.folder, reader, rid, db)
                db.rollback()
                with self.assertRaises(FileExistsError):
                    oz.commit_usage(self.folder, reader, rid, usage)
                oz.write(self.folder / "usage.json", dict(usage, seconds=1))
                with self.assertRaisesRegex(ValueError, "Changed usage"):
                    oz.verified_usage(self.folder, reader, rid, db)
                oz.write(self.folder / "usage.json", usage)
                oz.write(self.folder / "dispatch.json", dict(id=rid, started=2))
                with self.assertRaisesRegex(ValueError, "Changed dispatch"):
                    oz.verified_usage(self.folder, reader, rid, db)

    def test_complete_measurements_required(self):
        usage = dict(
            seconds=1.1, controller_rss_bytes=123, child_peak_rss_bytes=321, local_api_usd=0
        )
        self.assertTrue(oz.measured(usage))
        for key in usage:
            self.assertFalse(oz.measured({k: v for k, v in usage.items() if k != key}))
            self.assertFalse(oz.measured({**usage, key: -1}))
        self.assertFalse(oz.measured({**usage, "seconds": float("inf")}))

    def test_event_and_continuity_required(self):
        base = self.folder
        for fail in (
            "1-conflict",
            "chronology",
            "coherence",
            "causal_continuity",
            "visual_layout",
            None,
        ):
            self.folder = base / str(fail)
            self.folder.mkdir()
            self.grade()
            self.submit("first", fail)
            self.submit("second", fail)
            score = self.grade()
            self.assertEqual(score["passed"], fail is None)
            self.assertEqual(score["supported_events"], 27 if fail == "1-conflict" else 28)
        self.submit("second", "chronology")
        with self.assertRaisesRegex(ValueError, "Changed accepted review"):
            self.grade()

    @unittest.skipUnless(
        all(shutil.which(k) for k in ("xelatex", "pdftoppm", "pdftohtml", "pdftotext")),
        "Requires XeLaTeX and Poppler",
    )
    def test_real_two_page_layout_and_overflow(self):
        self.report[0]["claims"][0]["text"] += r" % & # $ \input{never}"
        layout = oz.render(self.folder, self.report)
        self.assertEqual(layout["pages"], 2)
        self.assertTrue((self.folder / "page-2.png").exists())
        key = b"S" * 32
        oz.write(self.folder / "completion.json", {"demo": True})
        frozen = oz.frozen_layout(self.folder, self.report, key)
        with patch.object(oz, "render", side_effect=AssertionError):
            self.assertEqual(oz.frozen_layout(self.folder, self.report, key), frozen)
        path = self.folder / "review/layout.json"
        original = json.loads(path.read_bytes())
        oz.write(path, dict(original, layout=dict(original["layout"], pages=0)))
        with self.assertRaisesRegex(ValueError, "Changed layout commitment"):
            oz.frozen_layout(self.folder, self.report, key)
        oz.write(path, original)
        (self.folder / "review/page-2.png").write_bytes(b"replacement")
        with self.assertRaisesRegex(ValueError, "Changed review artifacts"):
            oz.frozen_layout(self.folder, self.report, key)
        self.report[0]["claims"][0]["text"] = "Overflow " * 3000
        with self.assertRaises(ValueError):
            oz.render(self.folder, self.report)

    def test_mismatched_runtime_rejected_before_run_or_score(self):
        import os

        with patch.dict(os.environ, MYRMIA_CPU_THREADS="4"):
            for step in (oz.run, oz.score):
                with self.assertRaisesRegex(ValueError, "MYRMIA_CPU_THREADS=3"):
                    step(self.folder, dict(cpu_threads=3))
