"""No dataset access, runtime or external service is used by these tests."""

from contextlib import nullcontext
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from benchmarks import study_gate as gate
from myrmia.delivery import canonical, digest


class StudyGateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.key = b"a" * 32
        self.review = b"b" * 32
        self.build = digest(b"fixture")
        self.job = dict(
            name="schedule",
            phase="offline",
            entry="scheduling.rank",
            arms=["ordinary", "linked"],
            dataset=digest(b"data"),
            output="run-01",
            queue=["a", "b"],
            config=digest(b"config"),
            calls=0,
            seconds=60,
            disk=4096,
            memory=4096,
        )
        # Simulate only the independently audited, full journal. No benchmark files.
        self.audit = patch.object(gate.Dispatcher, "_check_evidence", return_value=nullcontext())
        self.verified = self.audit.start()
        self.addCleanup(self.audit.stop)
        self.effects = Mock()
        self.effects.read.return_value = b"data"
        self.effects.rank.return_value = self.effects.infer.return_value = b"result"
        specs = {
            k: dict(
                fixture=self.build,
                oracle=digest(b"oracle"),
                expected=digest(k.encode()),
                prompts=self.build,
                model=self.build,
                tokenizer=self.build,
                backend=self.build,
                seed=0,
                reviewers=["fixture"],
                limits=dict(calls=1, tokens=10, disk=1024, seconds=1, memory=1024),
            )
            for k in gate.required()
        }
        self.dispatcher = gate.Dispatcher(
            self.home, self.key, self.review, self.build, digest(b"env"), specs
        )
        self.bundle = dict(
            build=self.build,
            matrix=gate.matrix_digest(),
            checks={
                k: dict(status="pass", artifact=digest(k.encode()), spec=gate.spec_digest(k, v))
                for k, v in specs.items()
            },
            verdict="clean",
            environment=digest(b"env"),
        )

    def approval(self, job=None, offline=None):
        record = gate.seal(self.review, self.bundle)
        permit = dict(
            job=job or self.job,
            release=digest(canonical(record)),
            offline=offline,
            expires=4102444800,
            nonce="f" * 32,
        )
        return gate.seal(self.key, permit), record

    def submit(self, job=None, approval=None):
        return self.dispatcher.execute(
            job or self.job, *(approval or self.approval()), self.effects
        )

    def test_missing_real_journal_blocks_even_a_reviewed_release(self):
        self.audit.stop()
        with self.assertRaises(PermissionError):
            self.submit()
        self.assertFalse(self.effects.mock_calls)

    def test_first_offline_and_single_use(self):
        self.submit()
        self.effects.read.assert_called_once()
        self.effects.rank.assert_called_once()
        self.effects.infer.assert_not_called()
        self.effects.charge.assert_not_called()
        self.effects.write.assert_called_once()
        with self.assertRaises(PermissionError):
            self.submit()
        self.effects.read.assert_called_once()

    def test_wrong_binding_no_effects(self):
        for k, v in dict(
            queue=["b", "a"],
            calls=False,
            dataset=digest(b"other"),
            entry="other",
            phase="live",
            output="../other",
            arms=["linked"],
            memory=4097,
        ).items():
            with self.subTest(k=k), self.assertRaises(PermissionError):
                self.submit(dict(self.job, **{k: v}))
        self.assertFalse(self.effects.mock_calls)

    def test_no_skipped_or_forged_records(self):
        for changes in (
            dict(checks={}),
            dict(matrix="stale"),
            dict(environment=digest(b"other")),
            dict(build="other"),
            dict(verdict="skipped"),
            dict(checks={**self.bundle["checks"], "delivery": "skipped"}),
        ):
            with patch.dict(self.bundle, changes), self.assertRaises(PermissionError):
                self.submit()
        permit, release = self.approval()
        release["body"]["checks"]["delivery"] = digest(b"changed")
        with self.assertRaises(PermissionError):
            self.submit(approval=(permit, release))
        self.assertFalse(self.effects.mock_calls)

    def test_no_expired_or_unbound_live(self):
        with (
            patch.object(gate.time, "time", return_value=4102444801),
            self.assertRaises(PermissionError),
        ):
            self.submit()
        live = dict(self.job, phase="live", entry="scheduling.infer", calls=64)
        with self.assertRaises(PermissionError):
            self.submit(live, self.approval(live))
        self.assertFalse(self.effects.mock_calls)

    def test_no_disguised_test(self):
        job = dict(self.job, phase="test")
        with self.assertRaises(PermissionError):
            self.submit(job, self.approval(job))
        self.assertFalse(self.effects.mock_calls)

    def test_bad_input_blocks_after_read(self):
        self.effects.read.return_value = b"changed"
        with self.assertRaises(PermissionError):
            self.submit()
        self.effects.rank.assert_not_called()
        self.effects.write.assert_not_called()

    def test_legacy_launch_is_closed_before_read_or_dispatch(self):
        from benchmarks import hotpot_v2, hotpot_v2_runner, oz_evidence

        with (
            patch.object(Path, "read_bytes", side_effect=AssertionError),
            patch.object(Path, "open", side_effect=AssertionError),
        ):
            for f, args in [
                (hotpot_v2.run, (self.home, {})),
                (hotpot_v2.arm, (self.home, {}, 0)),
                (hotpot_v2.score, (self.home, {})),
                (hotpot_v2.validate, (self.home,)),
                (hotpot_v2_runner.execute, (None, self.home, {}, "reader", 10, "x")),
                (oz_evidence.score, (self.home, {})),
                (oz_evidence.run, (self.home, {})),
            ]:
                with self.subTest(entry=f.__name__), self.assertRaises(PermissionError):
                    f(*args)

    def test_oracle(self):
        from benchmarks.correctness_oracle import delivery, coverage

        self.assertTrue(coverage([2, 0, 2], [(0, 0, 2), (1, 0, 0), (2, 0, 2)]))
        self.assertFalse(coverage([2, 0, 2], [(0, 0, 2), (2, 0, 2)]))
        path = {"a": [], "b": ["a"]}

        def sent(*rows):
            return delivery(path, {"r"}, rows, capacity=10, pages=2)

        self.assertTrue(sent((5, ["a"], []), (10, ["b", "r"], ["a"])))
        self.assertFalse(sent((5, ["b"], []), (10, ["a", "r"], ["b"])))
        self.assertFalse(sent((5, ["a"], []), (10, ["b"], ["a"])))
        self.assertFalse(sent((5, ["a"], []), (11, ["b", "r"], ["a"])))
        self.assertFalse(sent((5, ["a"], []), (10, ["b", "r"], [])))

    def test_scorer_controls(self):
        from benchmarks.correctness_oracle import (
            delivery,
            improves as check_gain,
            compatible,
            grounded,
            witness,
            fields,
        )

        def improves(a, b):
            return check_gain(a, b, all_rivals=True, controls_passed=True)

        self.assertFalse(
            check_gain({"a": False}, {"a": True}, all_rivals=False, controls_passed=True)
        )
        self.assertFalse(
            check_gain({"a": False}, {"a": True}, all_rivals=True, controls_passed=False)
        )
        self.assertFalse(
            delivery(
                {"a": [], "b": ["a"]},
                set(),
                [(1, ["a"], []), (1, [], []), (1, ["b"], ["a"])],
                capacity=2,
                pages=2,
            )
        )
        self.assertFalse(delivery({"b": ["a"]}, set(), [(1, ["b"], ["a"])], capacity=2, pages=2))
        self.assertFalse(
            improves({"a": True, "b": False, "c": False}, {"a": False, "b": True, "c": True})
        )
        self.assertFalse(improves({"a": True}, {"a": True}))
        self.assertTrue(improves({"a": False}, {"a": True}))
        first = ("Ada", "works", "Paris", True, 1900, "one", False)
        self.assertTrue(compatible(first, ("Ada", "works", "Lyon", False, 1900, "one", False)))
        self.assertFalse(
            compatible(first, ("A", "works", "Paris", False, 1900, "one", False), {("A", "Ada")})
        )
        self.assertIsNone(compatible(first, ("Ada", "works", "Paris", False, None, "one", False)))
        graph = {1: [[2, 3]], 2: [[1], [4]]}
        self.assertFalse(grounded([1], graph, [3]))
        self.assertTrue(grounded([1], graph, [3, 4]))
        self.assertFalse(witness({"1": first}, [], ["1"]))
        self.assertEqual(fields("ab", {"a": 1}, {("a", 1): True}), (False, True))
        self.assertEqual(fields("ab", {"a": 1, "b": 2}, {("a", 1): True}), (True, False))

    def test_live_needs_exact_offline_design(self):
        job = dict(self.job, phase="live", entry="scheduling.infer", calls=64)
        design = {k: job[k] for k in ("name", "arms", "dataset", "queue", "config")}
        _, release = self.approval()
        result = dict(
            design=digest(canonical(design)),
            release=digest(canonical(release)),
            result=digest(b"offline"),
            verdict="pass",
        )
        for changes in (
            dict(design=digest(b"stale")),
            dict(verdict="failed"),
            dict(release="wrong"),
        ):
            with self.assertRaises(PermissionError):
                self.submit(job, self.approval(job, gate.seal(self.review, {**result, **changes})))
        self.assertFalse(self.effects.mock_calls)
        self.submit(job, self.approval(job, gate.seal(self.review, result)))
        self.effects.write.assert_called_once()

    def test_test_job_is_single_and_bounded(self):
        from benchmarks.check_contract import contract, Registrar
        import os
        from concurrent.futures import ThreadPoolExecutor

        with (
            patch("benchmarks.check_contract.build", return_value=self.build),
            patch.dict(os.environ, MYRMIA_CPU_THREADS="4"),
        ):
            for case in ("panel", "dev0", "schedule", "approval"):
                with self.assertRaises(PermissionError):
                    contract(case, *[self.build] * 3)
            expected = contract("delivery", *[self.build] * 3)

            def registrar():
                return Registrar(self.home, self.key, {"delivery": [self.build] * 3})

            def ticket(manifest, key=self.key):
                return gate.seal(
                    key,
                    dict(
                        case="delivery",
                        manifest=digest(canonical(manifest)),
                        expires=4102444800,
                        nonce="c" * 32,
                    ),
                )

            for change in (
                dict(tokens=999),
                dict(phase="live"),
                dict(fixture=digest(b"other")),
                dict(case="interleaved"),
                dict(prompts=digest(b"other")),
            ):
                with self.assertRaises(PermissionError):
                    registrar().admit("delivery", ticket({**expected, **change}))
            with self.assertRaises(PermissionError):
                registrar().admit("delivery", ticket(expected, self.review))
            limit = registrar().admit("delivery", ticket(expected))
            with self.assertRaises(PermissionError):
                registrar().admit("delivery", ticket(expected))
            with self.assertRaises(PermissionError):
                limit.charge(1, 5, 8)
            with self.assertRaises(PermissionError):
                limit.charge(0, 1009, 8)

            def charge(i):
                try:
                    limit.charge(0, 5, 8)
                    return True
                except PermissionError:
                    return False

            with ThreadPoolExecutor(4) as pool:
                self.assertEqual(sum(pool.map(charge, range(32))), 16)

    def test_independent_negative_controls(self):
        from benchmarks import correctness_oracle as o
        import hmac

        self.assertFalse(o.grounded([1], {}, [True]))
        self.assertFalse(o.witness({1: "fact"}, ["fact"], [True]))
        self.assertFalse(o.spans([b"X\n\nY"], [(0, 1, 3)]))
        self.assertFalse(o.spans([b"X"], [(False, 0, 1)]))
        self.assertTrue(o.spans([b"X"], [(0, 0, 1)]))
        edges = [("a", "wrote", "work1"), ("work2", "features", "person")]
        self.assertFalse(o.path(edges, ["wrote", "features"]))
        self.assertTrue(o.path(edges, ["wrote", "features"], [("work1", "work2")]))
        args = dict(live=True, exhausted=True, alternate=False)
        self.assertTrue(o.diagnosis("missing_dependency", [1], ["missing_dependency", [1]], **args))
        self.assertFalse(
            o.diagnosis("disputed", [1], ["disputed", [1]], **dict(args, alternate=True))
        )
        self.assertTrue(o.publication("A", b"A\n\nSources\nfile", "A", ["file"]))
        self.assertFalse(o.publication("A", b"B\n\nSources\nfile", "A", ["file"]))
        secret = b"synthetic only"

        def signed(row):
            return row, hmac.digest(secret, o.key(row), "sha256")

        def replay(expected, actual):
            return o.recorded_pages(secret, expected, actual, capacity=10, pages=2)

        first = dict(tokens=[1], units=["a"], predecessors=[], used=[])
        one = replay([first], [signed(first)])
        second = dict(tokens=[2], units=["b"], predecessors=[0], used=[one[0]])
        self.assertEqual(len(replay([first, second], [signed(first), signed(second)])), 2)

        def delivered(deps):
            return o.verified_delivery(
                secret,
                [first, second],
                [signed(first), signed(second)],
                deps,
                set(),
                capacity=10,
                pages=2,
            )

        self.assertTrue(delivered({"a": [], "b": ["a"]}))
        self.assertFalse(delivered({"a": [], "b": ["other"]}))
        wrong = dict(second, used=["x"])
        with self.assertRaisesRegex(ValueError, "Wrong predecessor"):
            replay([first, second], [signed(first), signed(wrong)])
        with self.assertRaisesRegex(ValueError, "Changed after sealing"):
            replay([first, second], [signed(first), (wrong, signed(second)[1])])

    def test_legacy_queue_and_preparation(self):
        from benchmarks import (
            prefill,
            museum_chain,
            route_replay,
            freight_replay,
            compute,
            scale,
            flash,
            frontier,
            hotpot_v2_runner,
        )
        import inspect

        for f in (
            prefill.main,
            museum_chain.freeze,
            museum_chain.prepare,
            museum_chain.dispatch,
            route_replay.main,
            freight_replay.clone,
            compute.measure,
            scale.run,
            flash.collect,
            frontier.collect,
            hotpot_v2_runner.reservation,
        ):
            args = [None for p in inspect.signature(f).parameters.values() if p.default is p.empty]
            with self.subTest(f=f), self.assertRaises(PermissionError):
                f(*args)

    def test_build_excludes_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "examples").mkdir()
            (root / "examples/data.zip").write_bytes(b"secret")
            with (
                patch.object(gate, "ROOT", root),
                patch.object(gate, "RUNTIME", (root / "myrmia").resolve()),
                patch.object(gate, "matrix_digest", return_value="x"),
                patch.object(Path, "read_bytes", side_effect=AssertionError),
            ):
                gate.build()

    def test_typed_facts_and_server(self):
        from benchmarks import correctness_oracle as o, server

        self.assertEqual(o.fields(["a"], {"a": True}, {("a", 1): True}), (True, False))
        self.assertFalse(o.path([("a", True, "b")], [1]))
        self.assertFalse(o.delivery({True: []}, {1}, [(1, [1], [])], capacity=10, pages=2))
        self.assertFalse(
            o.improves({1: False}, {True: True}, all_rivals=True, controls_passed=True)
        )
        valid = (1, "r", "B", True, 1, "all", False)
        with self.assertRaises(ValueError):
            o.compatible(valid, (True, *valid[1:]))
        with self.assertRaises(ValueError):
            o.compatible(valid, valid, [(True, 1)])
        with patch.object(server, "_post_json") as transport:
            with self.assertRaises(PermissionError):
                server.call(0, "m", "q")
            transport.assert_not_called()

    def test_offline_helpers_never_touch_the_study(self):
        from benchmarks import paged_reader, museum_chain, oz_evidence

        with patch.object(paged_reader, "ZipFile") as archive:
            with self.assertRaises(PermissionError):
                list(paged_reader.cases())
            archive.assert_not_called()
        db = Mock()
        for operation in (
            lambda: museum_chain.mutation_tests(db, None, None, None),
            lambda: museum_chain.grade(db, None, None, None),
            lambda: oz_evidence.completion_record(None, None, None, db, None),
        ):
            with self.assertRaises(PermissionError):
                operation()
        self.assertFalse(db.mock_calls)

    def test_unbound_benchmark_constructors(self):
        from benchmarks.deep_text import LookupLlama
        from benchmarks.hotpot_v2_runner import Development

        for cls in (LookupLlama, Development):
            with patch.object(cls.__base__, "__init__", return_value=None) as parent:
                with self.assertRaises(PermissionError):
                    cls()
                parent.assert_not_called()

    def test_ticket_cannot_change_during_contract_scan(self):
        from benchmarks import check_contract as c

        job = dict(environment=dict(threads=4))
        expired = gate.seal(
            self.key,
            dict(case="delivery", expires=1, nonce="a" * 32, manifest=digest(canonical(job))),
        )

        def scan(*args):
            expired["body"].update(expires=4102444800, nonce="b" * 32)
            return job

        reg = c.Registrar(self.home, self.key, {"delivery": [self.build] * 3})
        with patch.object(c, "contract", side_effect=scan), self.assertRaises(PermissionError):
            reg.admit("delivery", expired)
        self.assertFalse(list(self.home.iterdir()))

    def test_no_direct_report_probe(self):
        from benchmarks import oz_evidence as oz

        with (
            patch.object(oz.subprocess, "check_output") as probe,
            self.assertRaises(PermissionError),
        ):
            oz.inspect_pdf(self.home / "no.pdf", [])
        probe.assert_not_called()

    def test_verified_delivery_uses_checked_snapshot(self):
        from benchmarks import correctness_oracle as o
        import hmac

        secret = b"test"
        row = dict(tokens=[1], units=["decoy"], predecessors=[], used=[])
        signed = [(row, hmac.digest(secret, o.key(row), "sha256"))]
        check = o.recorded_pages

        def mutate(*args, **kw):
            checked = check(*args, **kw)
            row["units"] = ["needed"]
            return checked

        with patch.object(o, "recorded_pages", side_effect=mutate):
            self.assertFalse(
                o.verified_delivery(
                    secret, [row], signed, {"needed": []}, set(), capacity=1, pages=1
                )
            )
