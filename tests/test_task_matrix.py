"""Offline admission and coverage checks, never run model or access study inputs."""

from contextlib import closing
from hashlib import sha256
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from unittest.mock import patch

from benchmarks import task_matrix as m
from benchmarks import study_gate as gate


def digest(text):
    return sha256(text.encode()).hexdigest()


class Matrix(unittest.TestCase):
    def test_manifest(self):
        rows = m.rows()
        self.assertEqual(len({row.name for row in rows}), len(rows))
        self.assertEqual({r.stage for r in rows}, set(range(9)))
        self.assertEqual(set(gate.required()), {r.name for r in rows})
        self.assertEqual(m.commitment(), m.PIN)
        self.assertTrue(all(r.evidence and r.oracle and r.source and r.command for r in rows))
        self.assertFalse(any(r.name.startswith("E9") for r in rows))
        for schedule in ("ordinary", "linked"):
            named = {row.name: row for row in rows}
            self.assertEqual(named[f"{schedule}/radio"].calls, 64)
            self.assertEqual(named[f"{schedule}/museum-base"].calls, 400)
            self.assertEqual(named[f"{schedule}/freight-base"].calls, 256)
            self.assertEqual(sum(r.name.startswith(f"{schedule}/recovery/") for r in rows), 52)
            self.assertEqual(named[f"{schedule}/recursive/change-two"].slots, 2)
        self.assertEqual([r.stage for r in rows], sorted(r.stage for r in rows))
        self.assertTrue(all(r.calls == 0 or r.mode == "native" for r in rows))

    def test_every_recovery_obligation(self):
        by_name = {r.name: r for r in m.rows()}
        for schedule in ("ordinary", "linked"):
            self.assertEqual(by_name["multi-slot"].slots, 2)
            for slots, suffix in ((1, ""), (2, "/two")):
                fault_row = by_name[f"{schedule}/recovery-faults" + suffix]
                self.assertEqual(fault_row.slots, slots)
                recovery = by_name[f"{schedule}/recovery-controls" + suffix]
                self.assertEqual(recovery.slots, slots)
                mutations = "role relation direction span vote scope cursor parent eligibility presentation rendered-bytes"
                self.assertTrue(
                    set(mutations.split() + ["resealed", "boundaries", "semantic-equivalence"])
                    <= set(recovery.evidence)
                )
                self.assertTrue(
                    set("dispatch response page-seal invalidation publication".split())
                    <= set(fault_row.evidence)
                )
            for fault in ("wrong", "drop"):
                for route, required in (
                    ("complete", "new-lineage"),
                    ("incomplete", "exact-unmet-obligation"),
                ):
                    row = by_name[f"{schedule}/recursive/{fault}/{route}"]
                    self.assertEqual((row.mode, row.calls), ("replay", 0))
                    self.assertTrue(
                        {fault, required, "base-receipt", "fallback-availability"}
                        <= set(row.evidence)
                    )

    def test_shipped_sources_change_the_build(self):
        with (
            TemporaryDirectory() as directory,
            patch.object(gate, "ROOT", Path(directory)),
            patch.object(gate, "matrix_digest", return_value="matrix"),
        ):
            for path in (
                "pyproject.toml",
                "MANIFEST.in",
                "docs/conf.py",
                "myrmia/static/myrmia.svg",
                "myrmia/py.typed",
                "docs/_static/charts.js",
                "myrmia/static/worker.mjs",
                "myrmia/oz_events.py",
                "examples/data/penguins.csv",
                "examples/data/README.md",
                "examples/data/ridgecrest.json",
                "examples/oz/README.md",
            ):
                f = Path(directory) / path
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text("before")
                before = gate.build()
                f.write_text("after")
                self.assertNotEqual(before, gate.build(), path)

    def test_installed_build(self):
        with TemporaryDirectory() as d, patch.object(gate, "ROOT", Path(d) / "checkout"):
            package = Path(d) / "installed" / "myrmia"
            (package / "static").mkdir(parents=True)
            with (
                patch.object(gate, "RUNTIME", package.resolve()),
                patch.object(gate, "matrix_digest", return_value="matrix"),
            ):
                for name in ("__init__.py", "static/worker.mjs"):
                    f = package / name
                    f.write_text("original")
                    initial = gate.build()
                    f.write_text("changed")
                    self.assertNotEqual(initial, gate.build())

    def test_assurance_and_transfers(self):
        by_name = {r.name: r for r in m.rows()}
        modes = [
            f"{fmt}-{prop}-{mode}"
            for fmt in ("answer", "report")
            for prop in ("delivery", "closure", "diagnostic")
            for mode in ("compiled", "kernel")
            if prop != "diagnostic" or fmt == "answer"
        ]
        for mode in modes:
            self.assertEqual(by_name[f"formal/{mode}"].mode, "native")
            anchored = [r for r in m.rows() if r.name.startswith("scale/anchored/")]
            self.assertEqual(len(anchored), 16)
            self.assertTrue(all(mode in r.evidence for r in anchored))
        for key in ("base", "changed"):
            r = by_name[f"transfer/{key}"]
            self.assertEqual((r.mode, r.calls, r.oracle), ("native", 35, "test_instances"))
            self.assertIn("all-31-nodes", r.evidence)

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "controller.db"
        self.rows = m.rows()[:2]
        self.author = b"a" * 32
        self.observer = b"b" * 32
        self.build = digest("build")
        self.frozen = self.freeze(self.rows)
        self.log = self.open()

    def test_distinct_reviewers(self):
        for names in (["First", "FIRST"], ["René", "René"]):
            with self.assertRaises(ValueError):
                self.freeze(self.rows, names)

    def freeze(self, rows, names=None):
        return m.freeze(
            rows,
            self.build,
            digest("environment"),
            {
                r.name: dict(
                    fixture=digest(r.name),
                    oracle=digest("oracle" + r.name),
                    expected=digest("expected" + r.name),
                    prompts=digest("prompt"),
                    model=digest("model"),
                    tokenizer=digest("tokenizer"),
                    backend=digest("backend"),
                    seed=0,
                    reviewers=names or ["first", "second"],
                )
                for r in rows
            },
            self.author,
            synthetic=True,
        )

    def open(self):
        return m.Journal(
            self.path,
            self.frozen,
            self.author,
            self.observer,
            synthetic=True,
            expected_head=self.log.head if hasattr(self, "log") else None,
        )

    def evidence(self, r, **changes):
        actual = {k: digest("proof/" + r.name + k) for k in r.evidence}
        costs = dict(
            calls=0,
            input_tokens=0,
            output_tokens=0,
            elapsed_ms=300,
            disk=120,
            memory=222,
            free=11 << 30,
            unknown=0,
            usd=0,
        )
        result = dict(
            case=r.name,
            run=digest("run/" + r.name),
            spec=self.log.spec(r.name),
            evidence=actual,
            usage=costs,
            transcript=digest(r.name + "trace"),
            status="pass",
        )
        result.update(changes)
        return m.signed(self.observer, result)

    def test_full_synthetic_sequence(self):
        archive = {}
        self.rows = m.rows()
        self.frozen = self.freeze(self.rows)
        self.path = self.path.with_name("simulated.db")
        self.log = m.Journal(self.path, self.frozen, self.author, self.observer, synthetic=True)
        slots = 0
        for i, row in enumerate(self.rows):
            if i == len(self.rows) // 2:
                self.log = self.open()
            usage = self.evidence(row)["body"]["usage"]
            if row.calls:
                # Fake meter to exercise the native schema without actual calls.
                usage.update(calls=1, input_tokens=1, output_tokens=1)
                slots += 1
            record = self.evidence(row, usage=usage)
            self.log.start(row.name, record["body"]["run"])
            self.log.finish(record)
            for key, sha in record["body"]["evidence"].items():
                archive[sha] = ("proof/" + row.name + key).encode()
            archive[record["body"]["transcript"]] = (row.name + "trace").encode()

        def valid(row, b, trace, proofs):
            return (
                b["fixture"] == digest(row.name)
                and trace == (row.name + "trace").encode()
                and proofs == {key: ("proof/" + row.name + key).encode() for key in row.evidence}
            )

        log = self.open()
        self.assertEqual(len(log.replay(archive.get, valid)), len(self.rows))
        self.assertEqual(log.summary()["calls"], slots)
        self.assertFalse(log.summary()["eligible"])
        with self.assertRaises(ValueError):
            log.release(archive.get, valid)

    def test_synthetic_cannot_be_promoted_or_forged(self):
        with self.assertRaises(ValueError):
            m.Journal(self.path, self.frozen, self.author, self.observer)
        with self.assertRaises(ValueError):
            self.log.summary()
        for row in self.rows:
            self.log.start(row.name, digest("run/" + row.name))
            self.log.finish(self.evidence(row))
        summary = self.open().summary()
        self.assertEqual(summary["elapsed_ms"], 600)
        self.assertEqual(summary["calls"], 0)
        self.assertFalse(summary["eligible"])
        with self.assertRaises(ValueError):
            self.log.start(self.rows[-1].name, digest("late"))
        with self.assertRaises(ValueError):
            m.Journal(self.path, self.frozen, self.author, self.author, synthetic=True)

    def test_chain_and_replay(self):
        first, second = self.rows
        with self.assertRaises(ValueError):
            self.log.start(second.name, digest("early"))
        self.log.start(first.name, digest("run/" + first.name))
        for values in [
            dict(case=second.name),
            dict(spec=digest("different")),
            dict(run=digest("swapped")),
        ]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.log.finish(self.evidence(first, **values))
        good = self.evidence(first)
        forged = {**good, "tag": "0" * 64}
        with self.assertRaises(ValueError):
            self.log.finish(forged)
        self.log.finish(good)
        with self.assertRaises(ValueError):
            self.log.finish(good)
        self.log.start(second.name, digest("run/" + second.name))
        with self.assertRaises(ValueError):
            self.log.finish(self.evidence(second, transcript=good["body"]["transcript"]))
        with self.assertRaises(ValueError):
            self.log.finish(self.evidence(second))
        import sqlite3

        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DELETE FROM events WHERE seq=2")
        with self.assertRaises(ValueError):
            self.open().summary()

    def test_signed_failure_cannot_be_replaced(self):
        first = self.rows[0]
        usage = self.evidence(first)["body"]["usage"]
        failures = [
            dict(status="skipped"),
            dict(status="failed"),
            dict(evidence={}),
            dict(evidence={k: digest("same") for k in first.evidence}),
            dict(transcript="missing"),
            dict(extra=True),
        ]
        failures.extend(
            dict(usage={**usage, k: v})
            for k, v in dict(
                calls=True,
                unknown=1,
                disk=1 << 42,
                free=0,
                output_tokens=1,
                input_tokens=-1,
                memory=0,
                elapsed_ms=0,
                usd=0.1,
            ).items()
        )
        for index, values in enumerate(failures):
            with self.subTest(values=values):
                self.path = self.path.with_name(f"failure{index}.db")
                self.log = m.Journal(
                    self.path, self.frozen, self.author, self.observer, synthetic=True
                )
                self.log.start(first.name, digest("run/" + first.name))
                with self.assertRaises(ValueError):
                    self.log.finish(self.evidence(first, **values))
                log = self.open()
                with self.assertRaises(ValueError):
                    log.finish(self.evidence(first))

    def test_restored_snapshot_and_stale_writer(self):
        first = self.rows[0]
        self.log.start(first.name, digest("run/" + first.name))
        pending = self.path.read_bytes()
        stale = self.open()
        failed = self.log.fail("blocked")
        self.assertEqual(self.log.head, failed)
        with self.assertRaises(ValueError):
            stale.finish(self.evidence(first))
        with self.assertRaises(ValueError):
            m.Journal(self.path, self.frozen, self.author, self.observer, synthetic=True)
        self.path.write_bytes(pending)
        with self.assertRaises(ValueError):
            self.open()
        for log in [self.log, stale]:
            with self.assertRaises(ValueError):
                log.finish(self.evidence(first))

    def test_failed_and_interrupted_stop_advancement(self):
        first, second = self.rows
        self.log.start(first.name, digest("run/" + first.name))
        for target in (first, second):
            with self.assertRaises(ValueError):
                self.open().start(target.name, digest("retry"))
        self.log.fail("unexpected EOF")
        with self.assertRaises(ValueError):
            self.open().start(second.name, digest("early"))
        with self.assertRaises(ValueError):
            self.log.summary()

    def test_terminal_disk_fault_blocks_resume(self):
        for fault in ("rejection", "audit", "failure"):
            with self.subTest(fault=fault):
                self.path = self.path.with_name(f"{fault}.db")
                self.log = m.Journal(
                    self.path, self.frozen, self.author, self.observer, synthetic=True
                )
                for row in self.rows:
                    self.log.start(row.name, digest("run/" + row.name))
                    if fault != "audit":
                        break
                    self.log.finish(self.evidence(row))
                with (
                    patch.object(
                        m.tempfile, "NamedTemporaryFile", side_effect=OSError(28, "disk full")
                    ),
                    self.assertRaises(OSError),
                ):
                    if fault == "audit":
                        self.log.replay(lambda key: None, lambda *a: True)
                    elif fault == "failure":
                        self.log.fail("failed")
                    else:
                        self.log.finish(self.evidence(row, status="failed"))
                with self.assertRaises(ValueError):
                    self.open()

    def test_aborted_audit_remains_terminal(self):
        class Unprintable(Exception):
            def __repr__(self):
                raise ValueError("cannot print")

        for index, exc in enumerate((SystemExit(1), KeyboardInterrupt(), Unprintable())):
            with self.subTest(kind=type(exc)):
                self.path = self.path.with_name(f"abort{index}.db")
                self.log = m.Journal(
                    self.path, self.frozen, self.author, self.observer, synthetic=True
                )
                for row in self.rows:
                    self.log.start(row.name, digest("run/" + row.name))
                    self.log.finish(self.evidence(row))

                def abort(key):
                    raise exc

                prior = self.log.head
                with self.assertRaises(type(exc)):
                    self.log.replay(abort, lambda *args: True)
                self.assertNotEqual(self.log.head, prior)
                with self.assertRaises(ValueError):
                    self.open().summary()

    def test_artifacts_require_replay_and_unchanged_originals(self):
        archive = {}
        for row in self.rows:
            record = self.evidence(row)
            self.log.start(row.name, record["body"]["run"])
            self.log.finish(record)
            for claim, sha in record["body"]["evidence"].items():
                archive[sha] = ("proof/" + row.name + claim).encode()
            archive[record["body"]["transcript"]] = (row.name + "trace").encode()

        def good(row, bindings, trace, proofs):
            return (
                bindings["fixture"] == digest(row.name)
                and set(proofs) == set(row.evidence)
                and trace == (row.name + "trace").encode()
            )

        report = self.log.replay(archive.get, good)
        self.assertEqual(set(report), {r.name for r in self.rows})
        with self.assertRaises(ValueError):
            self.log.replay(archive.get, lambda *a: False)
        with self.assertRaises(ValueError):
            self.log.release(archive.get, good)
        for altered in (None, b"other"):
            archive[next(iter(archive))] = altered
            with self.assertRaises(ValueError):
                self.log.replay(archive.get, good)

    def test_real_boundary_replays_before_admission_under_isolated_catalogue(self):
        # Isolate the catalogue, build and keys. No reader or study handler here.
        env = digest("environment")
        bindings = {
            entry["row"]["name"]: entry["bindings"] for entry in self.frozen["body"]["rows"]
        }
        with (
            patch.object(m, "rows", return_value=self.rows),
            patch.object(m, "commitment", return_value=m.PIN),
            patch.object(gate, "build", return_value=self.build),
        ):
            manifest = m.freeze(self.rows, self.build, env, bindings, self.author)
            self.log = m.Journal(
                self.path.with_name("isolated.db"), manifest, self.author, self.observer
            )
            archive = {}
            for row in self.rows:
                record = self.evidence(row)
                self.log.start(row.name, record["body"]["run"])
                self.log.finish(record)
                for key, sha in record["body"]["evidence"].items():
                    archive[sha] = ("proof/" + row.name + key).encode()
                archive[record["body"]["transcript"]] = (row.name + "trace").encode()

            def valid(row, b, trace, proofs):
                return (
                    b["fixture"] == digest(row.name)
                    and b["usage"]["calls"] == 0
                    and trace == (row.name + "trace").encode()
                    and proofs
                    == {key: ("proof/" + row.name + key).encode() for key in row.evidence}
                )

            specs, artifacts = self.log.release(archive.get, valid)
            boundary = gate.Dispatcher(
                self.path.parent,
                b"p" * 32,
                b"r" * 32,
                self.build,
                env,
                specs,
                evidence=(self.log, archive.get, valid, lambda: env),
            )
            bundle = {
                k: dict(status="pass", spec=boundary.specs[k], artifact=v)
                for k, v in artifacts.items()
            }
            pending = boundary._check_evidence(bundle)
            with boundary._check_evidence(bundle):
                pass
            bad = {
                **bundle,
                self.rows[0].name: dict(bundle[self.rows[0].name], artifact=digest("swapped")),
            }
            with self.assertRaises(PermissionError):
                boundary._check_evidence(bad)
            original = dict(archive)
            archive[next(iter(archive))] = b"edited"
            with self.assertRaises(PermissionError):
                boundary._check_evidence(bundle)

            with self.assertRaises(ValueError), pending:
                self.fail("Audit failed before nonce claim")
            archive.update(original)
            reopened = m.Journal(
                self.path.with_name("isolated.db"),
                manifest,
                self.author,
                self.observer,
                expected_head=self.log.head,
            )
            boundary.evidence = (reopened, archive.get, valid, lambda: env)
            with self.assertRaises(PermissionError):
                boundary._check_evidence(bundle)

    def test_native_meter(self):
        row = next(r for r in m.rows() if r.name == "ordinary/radio")
        cost = dict(
            calls=2,
            input_tokens=1900,
            output_tokens=148,
            elapsed_ms=600000,
            disk=1,
            memory=222,
            free=8 << 30,
            unknown=0,
            usd=0,
        )
        m._usage(row, cost)
        for k, v in dict(
            calls=0,
            input_tokens=1901,
            output_tokens=149,
            elapsed_ms=600001,
            memory=(8 << 30) + 1,
            free=(8 << 30) - 1,
        ).items():
            with self.assertRaises(ValueError):
                m._usage(row, {**cost, k: v})

    def test_changed_contract(self):
        mutated = self.freeze(self.rows[::-1])
        with self.assertRaises(ValueError):
            m.Journal(self.path, mutated, self.author, self.observer, synthetic=True)
        body = self.frozen["body"]
        for broken in [dict(body, synthetic=False), dict(body, environment=1), dict(body, rows=[])]:
            with self.assertRaises(ValueError):
                m.Journal(
                    self.path,
                    m.signed(self.author, broken),
                    self.author,
                    self.observer,
                    synthetic=True,
                )
