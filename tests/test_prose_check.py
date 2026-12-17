"""No native inference. Exercise the admission boundary and independent T5 checks."""

import os
from pathlib import Path
import secrets
import tempfile
import time
import unittest
from unittest.mock import patch

from benchmarks import prose_check as case
from benchmarks.study_gate import seal
from myrmia.delivery import canonical, digest

NAME = "ordinary/weave"


class ProseChecks(unittest.TestCase):
    def setUp(self):
        self.fixture, self.oracle = case.inputs(NAME)
        self.spans = []
        for i, j in self.oracle["support"]:
            lines = self.fixture["files"][i][1].encode().split(b"\n\n")
            start = sum(len(line) + 2 for line in lines[:j])
            self.spans.append((i, start, start + len(lines[j])))
        self.answer = "Lethmere Mill"
        self.render = (
            self.answer
            + "\n\nSources\n"
            + "\n".join(f"- {i + 1}. {i}.txt · bytes [{a}, {b})" for i, a, b in self.spans)
        )

    def test_exact_support_and_visible_answer(self):
        def check(spans, answer=self.answer, rendered=self.render):
            return case.positive(self.fixture, self.oracle, spans, [answer], rendered)

        self.assertTrue(all(check(self.spans).values()))
        self.assertFalse(check(self.spans, "wrong")["claim"])
        self.assertFalse(check(self.spans, rendered=self.render + " extra")["display"])
        self.assertFalse(check(self.spans, rendered=self.render.replace("10. ", "3. "))["display"])
        i, a, b = self.spans[0]
        for invalid in (
            self.spans[1:],
            self.spans * 2,
            [(True, 0, 1)],
            [(i, a - 2, a)],
            [(i, a + 1, b), *self.spans[1:]],
            [(i, 0, b), *self.spans[1:]],
            [*self.spans, (5, 0, 32)],
        ):
            with self.subTest(spans=invalid):
                self.assertFalse(check(invalid)["support"])

    def test_admission_before_staging(self):
        with (
            tempfile.TemporaryDirectory() as state,
            patch.dict(os.environ, MYRMIA_CPU_THREADS="4"),
            patch.object(case, "Client") as client,
            patch.object(case.subprocess, "check_output", return_value="fixture"),
        ):
            spec = case.manifest(NAME)
            self.assertEqual(spec["tokens"], 65536)
            key = secrets.token_bytes(32)

            def ticket(**changes):
                body = dict(
                    case=NAME,
                    manifest=digest(canonical(spec)),
                    expires=int(time.time()) + 900,
                    nonce=secrets.token_hex(16),
                )
                return seal(key, body | changes)

            for bad in (ticket(expires=0), ticket(case="linked/weave"), ticket(manifest="0" * 64)):
                with self.assertRaises(PermissionError):
                    case.execute(NAME, Path(state), key, bad)
            with self.assertRaises(PermissionError):
                case.execute("ordinary/dev0", Path(state), key, ticket())
            client.assert_not_called()
            self.assertFalse(list(Path(state).iterdir()))

    def test_process_tree(self):
        self.assertEqual(
            case.tree_rss(23, "1 0 200\n23 1 20\n25 24 40\n24 23 100\n11 1 500"), 160 * 1024
        )
        with self.assertRaises(ValueError):
            case.tree_rss(23, "1 0 100")

    def test_original_delivery_and_merge_parents(self):
        files = [("0.txt", "One.\n\nTwo."), ("1.txt", "ø")]
        units = {1: (0, 0, 6), 2: (0, 6, 10), 3: (1, 0, 2)}
        turns = [
            (
                1,
                "read",
                [1, 2],
                [],
                '[A] Document 1 "0.txt"\nOne.\n\n\n[B] Document 1 "0.txt"\nTwo.',
            ),
            (2, "read", [3], [], '[A] Document 2 "1.txt"\nø'),
            (3, "write", [], [1, 2], "Note 1\na\nNote 2\nb"),
        ]
        tree = {1: (1, 3, "a"), 2: (2, 3, "b"), 3: (3, None, "c")}
        self.assertTrue(case.delivered(files, units, turns, tree))
        for change in (
            turns[:-1],
            turns[1:],
            [*turns[:-1], (3, "write", [], [2, 1], turns[-1][-1])],
            [*turns[:-1], (3, "write", [], [1, 2], "Note 1\na\nNote 2\na")],
            [(*turns[0][:4], turns[0][-1].strip("O.")), *turns[1:]],
        ):
            self.assertFalse(case.delivered(files, units, change, tree))

    def test_scripted_wrong_answer_cannot_pass(self):
        import io
        from tests.test_evidence import Model

        plan, receipts = {}, []

        class Script(Model):
            def __init__(self, *args):
                super().__init__(*args)
                plan.update(case.preflight(reader, rid, self))

            def infer(self, slot, req):
                answer, proof = super().infer(slot, req)
                receipts.append(digest(canonical([req, proof])))
                return answer, proof

        with (
            tempfile.TemporaryDirectory() as folder,
            case.Client(Path(folder), max_workers=1) as client,
        ):
            reader = client.complete_reader
            reader.native_factory = Script
            rid = reader.stage(
                [(n, io.BytesIO(t.encode())) for n, t in self.fixture["files"]],
                worker="native",
                goal=self.fixture["task"],
                operation="evidence",
                context=1024,
                max_calls=64,
                fraction=0.6,
                slots=1,
            )["id"]
            reader.start(rid)
            view = reader.wait(rid)
            self.assertTrue(plan, view["error"])
            self.assertEqual(view["status"], "complete", view["error"])
            checks = case.observe(reader, rid, view, self.fixture, self.oracle, receipts)["checks"]
            self.assertEqual(
                {k for k, v in checks.items() if not v}, {"support", "display", "claim"}
            )
            checks = case.observe(reader, rid, view, self.fixture, self.oracle, receipts[::-1])[
                "checks"
            ]
            self.assertFalse(checks["receipts"])

    def test_watchdog_refuses_over_budget_before_charge(self):
        from benchmarks.check_contract import Allowance

        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(
                case.subprocess, "check_output", return_value=f"{os.getpid()} 1 {9 << 20}"
            ),
        ):
            budget = Allowance({"case": NAME}, time.time() + 600)
            guard = case.Guard(Path(folder), budget, time.monotonic())
            with self.assertRaisesRegex(ValueError, "memory"):
                guard.check()
            self.assertEqual(budget.calls, 0)

    def test_one_changed_binding_and_radio(self):
        for mode in ("ordinary", "linked"):
            base, first = case.inputs(mode + "/weave")
            changed, second = case.inputs(mode + "/weave_changed")
            radio, third = case.inputs(mode + "/radio")
            self.assertEqual(base["task"], changed["task"])
            self.assertEqual(
                base["files"][4][1].replace("Briar Sound", "Briar Shoal"), changed["files"][4][1]
            )
            self.assertEqual(
                [i for i, x in enumerate(changed["files"]) if x != base["files"][i]], [4]
            )
            for f, o, answer, support in (
                (base, first, "Lethmere Mill", [[9, 1], [4, 1], [0, 1]]),
                (changed, second, "Orven Wick Mill", [[9, 1], [4, 1], [1, 0]]),
                (radio, third, "eleven minutes", [[4, 1], [0, 1], [9, 1]]),
            ):
                self.assertEqual(f["scheduler"], mode)
                self.assertEqual((o["answer"], o["support"]), (answer, support))
                self.assertNotIn(answer, f["task"])
                self.assertEqual(len(f["files"]), 10)
                self.assertEqual([n for n, _ in f["files"]], [f"{i}.txt" for i in range(10)])
            self.assertFalse(
                case.positive(changed, second, self.spans, [self.answer], self.render)["support"]
            )
            self.assertFalse(
                case.positive(changed, second, self.spans, [self.answer], self.render)["claim"]
            )
