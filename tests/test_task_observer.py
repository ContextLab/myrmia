"""Black box controls for the case observer. No model, panel or answer dataset."""

from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import os
import tempfile
import time
import unittest

from benchmarks import task_observer as o
from benchmarks import task_matrix as matrix


def key(text):
    return sha256(text.encode()).hexdigest()


class Trials(unittest.TestCase):
    def setUp(self):
        self.goal = "Which item?"
        self.ref = o.Reference(
            self.goal,
            (b"Bronze", b"Bronze", b""),
            ("a", "b", "c"),
            "answer",
            "silver",
            ((0, 0, 6), (1, 0, 6)),
            ("law", "join"),
            "exact",
            b"silver\n\nSources\n- 1. a [0,6)\n- 2. b [0,6)",
            2,
        )
        self.raw = [
            o.Step("one", "read", (), ((0, 0, b"Bronze"),), b"Bronze", b"proposal", 1),
            o.Step("two", "read", (), ((1, 0, b"Bronze"),), b"Bronze", b"proposal", 1),
            o.Step("three", "read", (), ((2, 0, b""),), b"", b"empty", 1),
        ]
        self.merge = o.Step(
            "four",
            "merge",
            ("one", "two"),
            (),
            b'[["one","proposal"],["two","proposal"]]',
            b"joined",
            1,
        )
        self.write = o.Step(
            "five",
            "write",
            ("four", "three"),
            (),
            b'[["four","joined"],["three","empty"]]',
            b"silver",
            1,
        )
        self.trace = tuple([*self.raw, self.merge, self.write])
        self.verdict = o.Decision(
            key(self.goal),
            "five",
            "answer",
            "silver",
            self.ref.citations,
            self.ref.required,
            "exact",
            self.ref.display,
            self.ref.display,
            1,
            True,
        )
        self.bindings = {s.id: s for s in self.trace}

    def verify(self, sequence=None, verdict=None, bound=True):
        o.inspect(
            self.ref,
            self.trace if sequence is None else sequence,
            verdict or self.verdict,
            (lambda s: self.bindings.get(s.id) == s) if bound else (lambda s: True),
        )

    def test_correct_trace_and_resealed_lies(self):
        self.verify()
        for bad in [
            (replace(self.raw[0], originals=iter(self.raw[0].originals)), *self.trace[1:]),
            self.trace[1:],
            self.trace + (self.trace[-1],),
            (replace(self.raw[0], originals=((0, 0, b"silver"),), packet=b"silver"),)
            + self.trace[1:],
            tuple(self.raw) + (replace(self.merge, parents=("two", "one")), self.write),
            tuple(self.raw) + (self.merge, replace(self.write, packet=b'[["four","joined"]]')),
            tuple(self.raw)
            + (self.merge, replace(self.write, parents=("four",), packet=b'[["four","joined"]]')),
            tuple(self.raw) + (self.merge, replace(self.write, revision=True)),
            (replace(self.raw[0], id="two"),) + self.trace[1:],
        ]:
            with self.assertRaises(ValueError):
                self.verify(bad, bound=False)
        with self.assertRaisesRegex(ValueError, "wrong root"):
            self.verify(
                (*self.raw, self.merge, replace(self.write, result=b"different")), bound=False
            )
        changed = (replace(self.raw[0], result=b"different"),) + self.trace[1:]
        with self.assertRaisesRegex(ValueError, "receipt"):
            self.verify(changed)

    def test_merge_order_independent_of_completion_order(self):
        self.verify((self.raw[1], self.raw[0], *self.trace[2:]))
        reversed_merge = replace(
            self.merge, parents=("two", "one"), packet=b'[["two","proposal"],["one","proposal"]]'
        )
        with self.assertRaises(ValueError):
            self.verify((*self.raw, reversed_merge, self.write), bound=False)
        with self.assertRaises(ValueError):
            self.verify((*self.raw, self.merge, replace(self.write, result=b"")), bound=False)

    def test_wrong_task_answer_and_view_fail_separately(self):
        for field, value in dict(
            goal=key("wrong-task"),
            root="four",
            kind="draft",
            claim="bronze",
            citations=((0, 0, 6),),
            required=("join",),
            assurance="empirical",
            display=b"wrong",
            download=b"other",
            revision=False,
            approved=1,
        ).items():
            with self.subTest(key=field), self.assertRaises(ValueError):
                self.verify(verdict=replace(self.verdict, **{field: value}))
        for citation in [((False, 0, 6), (1, 0, 6)), ((0, 0, 6), (0, 0, 6))]:
            with self.assertRaises(ValueError):
                self.verify(verdict=replace(self.verdict, citations=citation))

    def test_all_recovery_keys(self):
        keys = o.recovery()
        self.assertEqual(len(keys), 52)
        for name, ref in keys.items():
            self.assertIn(ref.kind, ("answer", "unresolved"))
            self.assertEqual(bool(ref.claim), ref.kind == "answer")
            self.assertEqual(bool(ref.citations), ref.kind == "answer")
            if ref.claim:
                self.assertTrue(ref.display.startswith(ref.claim.encode() + b"\n\nSources\n"))
            else:
                self.assertIsNone(ref.display)
        self.assertEqual(keys["chosen"].claim, "540 seconds")
        self.assertNotEqual(keys["chosen"].goal, "")

    def test_recovery_decisions_must_follow_script_and_actual_order(self):
        for name, ref in o.recovery().items():
            with self.subTest(name=name):
                units = tuple((i + 1, i, 0, len(d)) for i, d in enumerate(ref.documents))
                originals = tuple((i, 0, d) for i, d in enumerate(ref.documents))
                trace = [o.Step("0", "read", (), originals, b"".join(ref.documents), b"probe", 1)]
                for level in range(1, max(ref.depth, 1)):
                    trace.append(
                        o.Step(
                            str(level),
                            "merge",
                            (trace[-1].id,),
                            (),
                            matrix.data([[trace[-1].id, "probe"]]),
                            b"probe",
                            1,
                        )
                    )
                trace.append(
                    o.Step(
                        "w",
                        "write",
                        (trace[-1].id,),
                        (),
                        matrix.data([[trace[-1].id, "probe"]]),
                        (ref.claim or "unresolved").encode(),
                        1,
                    )
                )
                citations = ref.citations[::-1]
                display = None
                if ref.claim:
                    sources = [f"- {i + 1}. {i}.txt · bytes [0, {b})" for i, _, b in citations]
                    display = (ref.claim + "\n\nSources\n" + "\n".join(sources)).encode()
                decision = o.Decision(
                    key(ref.goal),
                    "w",
                    ref.kind,
                    ref.claim,
                    citations,
                    ref.required,
                    ref.assurance,
                    display,
                    display,
                    1,
                    True,
                )

                def accepted(result=decision, attempts=[ref.proposal], spans=units):
                    o.inspect(ref, trace, result, lambda s: True, attempts=attempts, units=spans)

                accepted()
                text, chosen = ref.proposal
                accepted(attempts=[(text, chosen[::-1])])
                for wrong in (chosen + chosen[:1], (True, *chosen[1:]), (99, *chosen[1:])):
                    with self.assertRaisesRegex(ValueError, "proposal"):
                        accepted(attempts=[(text, wrong)])
                for bad in ([], iter(()), [("invented", ref.proposal[1])], [(ref.proposal[0], ())]):
                    with self.assertRaisesRegex(ValueError, "proposal"):
                        accepted(attempts=bad)
                with self.assertRaisesRegex(ValueError, "units"):
                    accepted(spans=units[:-1])
                if ref.display != display:
                    with self.assertRaisesRegex(ValueError, "presentation"):
                        accepted(result=replace(decision, download=ref.display))
                if citations:
                    with self.assertRaisesRegex(ValueError, "support"):
                        accepted(result=replace(decision, citations=citations + citations[:1]))

    def test_live_diagnostic(self):
        e = ("missing", "Y", ("origin",), ("index", "fallback"))
        d = o.Gap("missing", "Y", ("origin",), ("index", "fallback"), True, False)
        o.diagnosis(e, d)
        for name, value in dict(
            code="conflict", binding="X", facts=(), cursors=("index",), live=False, alternative=True
        ).items():
            with self.assertRaises(ValueError):
                o.diagnosis(e, replace(d, **{name: value}))

    def test_no_pooled_challenges(self):
        pages = [(1, 2), (3, 4), (5,)]
        events = [
            ("support", "f", (2, 4)),
            ("challenge", "f", (1, 2)),
            ("challenge", "f", (3, 4)),
            ("challenge", "f", (5,)),
            ("field", "f", (2, 4)),
        ]
        o.challenge("f", (2, 4), pages, events)
        o.challenge("f", (2, 4), map(iter, pages), events)
        with self.assertRaisesRegex(ValueError, "incomplete final"):
            o.challenge("f", (2, 4), iter(pages), [events[0], events[-1]])
        for i in range(len(events)):
            bad = deepcopy(events)
            bad[i] = (bad[i][0], "intermediate", bad[i][2])
            with self.assertRaises(ValueError):
                o.challenge("f", (2, 4), pages, bad)
            with self.assertRaises(ValueError):
                o.challenge("f", (2, 4), pages, events[:i] + events[i + 1 :])

    def test_proof_authority(self):
        trust = {
            "intent": "assumed",
            "source": "verified",
            "join": "kernel",
            "narrative": "empirical",
        }
        graph = {"join": ("intent", "source"), "narrative": ("join",)}
        self.assertEqual(o.weakest(trust, graph, "join"), "assumed")
        transient = {**graph, "join": iter(("intent",))}
        for root in ("join", "narrative"):
            with self.assertRaisesRegex(ValueError, "unstable"):
                o.weakest(trust, transient, root)
        self.assertEqual(o.weakest(trust, graph, "narrative"), "empirical")
        for altered in [{**graph, "source": ("join",)}, {**graph, "join": ("lost",)}]:
            with self.assertRaises(ValueError):
                o.weakest(trust, altered, "narrative")


class Resources(unittest.TestCase):
    def test_independent_call_and_peak_meter(self):
        row = next(r for r in matrix.rows() if r.name == "ordinary/radio")
        calls = [o.Charge(1, 0, 800, 200, 123, False), o.Charge(2, 0, 900, 110, 94, True)]
        samples = [
            o.Sample(ms * 1000000, ms * 1000000, 200, 322, 10 << 30) for ms in range(0, 500, 50)
        ]
        usage = o.account(row, calls, samples)
        self.assertEqual(
            (usage["calls"], usage["input_tokens"], usage["output_tokens"]), (2, 1700, 217)
        )
        matrix._usage(row, usage)
        with self.assertRaisesRegex(ValueError, "no accepted"):
            o.account(row, calls[:1], samples)
        for key, bad in dict(
            sequence=1, slot=1, prefill=916, reserved=125, output=-1, accepted=1
        ).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                o.account(row, [calls[0], replace(calls[1], **{key: bad})], samples)
        for bad in [
            samples[:2] + samples[-1:],
            samples[::-1],
            samples + [o.Sample(490000000, 490000000, 10 << 30, 5, 12 << 30)],
            samples + [o.Sample(499000000, 499000000, 24, 2, 1)],
        ]:
            with self.assertRaises(ValueError):
                o.account(row, calls, bad)

    def test_sampling_and_children(self):
        self.assertEqual(o.rss(3, "1 0 999\n3 1 1\n4 3 1\n5 4 1"), 3 * 1024)
        row = next(r for r in matrix.rows() if r.name == "oracle")
        with tempfile.TemporaryDirectory() as d:
            with o.Watch(d, row) as watch:
                with open(os.path.join(d, "artifact"), "wb") as f:
                    f.write(os.urandom(65536))
                os.link(os.path.join(d, "artifact"), os.path.join(d, "alias"))
                time.sleep(0.13)
            use = o.account(row, [], watch.samples)
            self.assertGreater(use["memory"], 0)
            self.assertGreaterEqual(use["disk"], 65000)
            self.assertEqual(use["disk"], os.stat(os.path.join(d, "artifact")).st_blocks * 512)

    def test_measure_setup_and_sampling_deadlines_separately(self):
        from unittest.mock import patch

        row = next(r for r in matrix.rows() if r.name == "oracle")
        with tempfile.TemporaryDirectory() as d:
            w = o.Watch(d, row)
            w.started = 0
            with patch.object(
                o.time,
                "monotonic_ns",
                side_effect=[60000000, 60000000, 120000000, 120000000, 221000000, 221000000],
            ):
                w._sample()
                w._sample()
                self.assertEqual([s.ms for s in w.samples], [0, 60, 120])
                with self.assertRaisesRegex(ValueError, "missed peak"):
                    w._sample()

    def test_nanosecond_process_and_disk_samples(self):
        from unittest.mock import patch

        row = next(r for r in matrix.rows() if r.name == "oracle")
        for moments in (
            (60100000, 60100000, 160900000, 160900000),
            (10000000, 80000000, 150000000, 155000000),
            (40000000, 50000000, 135000000, 150000001),
        ):
            with tempfile.TemporaryDirectory() as d:
                w = o.Watch(d, row)
                w.started = 0
                with patch.object(o.time, "monotonic_ns", side_effect=moments):
                    w._sample()
                    with self.assertRaisesRegex(ValueError, "missed peak"):
                        w._sample()
                with self.assertRaisesRegex(ValueError, "missed peak"):
                    o.account(row, [], w.samples)

    def test_stops_cancel_work(self):
        row = next(r for r in matrix.rows() if r.name == "oracle")
        cancels = []
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError, "physical"):
                with o.Watch(d, replace(row, memory=1), lambda: cancels.append(True)):
                    self.fail("admitted")
            self.assertEqual(cancels, [True])
            with self.assertRaisesRegex(ValueError, "physical"):
                with o.Watch(d, replace(row, disk=1), lambda: cancels.append(True)):
                    with open(os.path.join(d, "record"), "wb") as f:
                        f.write(os.urandom(65536))
            self.assertEqual(cancels, [True, True])

    def test_disk_access_error_cannot_hide_usage(self):
        from unittest.mock import patch

        row = next(r for r in matrix.rows() if r.name == "oracle")
        with tempfile.TemporaryDirectory() as d:
            watch = o.Watch(d, row)
            with (
                patch.object(os, "scandir", side_effect=PermissionError),
                self.assertRaises(PermissionError),
            ):
                with watch:
                    self.fail("unobserved disk")
            with open(os.path.join(d, "item"), "wb") as f:
                f.write(b"content")
            os.symlink("item", os.path.join(d, "link"))
            with self.assertRaisesRegex(ValueError, "external"):
                with o.Watch(d, row):
                    self.fail("external")


class Mutation(unittest.TestCase):
    def test_complete_and_incomplete_mutations(self):
        rows = {r.name: r for r in matrix.rows()}
        for schedule in matrix.SCHEDULES:
            for fault in ("wrong", "drop"):
                for route in ("complete", "incomplete"):
                    row = rows[f"{schedule}/recursive/{fault}/{route}"]
                    full = route == "complete"
                    truth = o.RepairKey(
                        "root", "p1", "class", "B", "A", "West", ("proof", "writer")
                    )
                    trace = o.Repair(
                        "root",
                        "p1",
                        "class",
                        None if fault == "drop" else "A",
                        full,
                        ("p1",),
                        ("p2", "B") if full else None,
                        (("proof", "p2", "B"), ("writer", "p2", "B")) if full else (),
                        "West" if full else None,
                        None if full else "class",
                    )
                    o.repair(row, truth, trace)
                    for field, value in dict(
                        base="other",
                        receipt="p2",
                        binding="rule",
                        injection="B",
                        available=not full,
                        invalidated=(),
                        replacement=("p1", "B"),
                        consumed=(("proof", "p1", "B"),),
                        answer="East",
                        gap="unsolved",
                    ).items():
                        with self.subTest(row=row.name, field=field), self.assertRaises(ValueError):
                            o.repair(row, truth, replace(trace, **{field: value}))
                    if full:
                        for value in (
                            (),
                            trace.consumed[:1],
                            (("proof", "p2", "A"), ("writer", "p2", "B")),
                        ):
                            with self.assertRaises(ValueError):
                                o.repair(row, truth, replace(trace, consumed=value))
