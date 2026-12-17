"""Scripted E3 uses formal byte addresses. Public wording and keys stay in the observer."""

import re
import tempfile
import unittest

from benchmarks import task_cases as cases
from myrmia.admission import Pool
from pathlib import Path
from myrmia import Client, task_rules as rules
from myrmia.task_work import Envelope, Limits
from myrmia.freight import freight
from tests.task_rule_audit import audit_unsolved


def fixture(domain, variant, shuffled=False, late=False):
    case = list(cases.dispatch_cases(domain))[variant]
    parts = case.parts
    order = tuple(range(len(parts)))
    if shuffled:
        order = cases.permute(order, "E3", domain * 8 + variant)
    docs = [("opaque", parts[i].encode()) for i in order]

    def region(i, m, field=1):
        a, b = m.span(field)
        return order.index(i), a, b

    def find(i, pattern):
        return region(i, re.search(pattern, parts[i]))

    steps = {}
    for i in range(2, 7):
        start = find(i, r"([a-f0-9]{24})\.")
        table = [
            (region(i, m, 1), region(i, m, 2))
            for m in re.finditer(r"([a-f0-9]{24}) leads to (\w+)\.", parts[i])
        ]
        steps[f"path{i}"] = ("path", start, table)
        if i < 5:
            steps[f"ok{i}"] = ("is", f"path{i}", "passed")
        else:
            steps[f"label{i}"] = ("field", find(i, r"^(\w+) accepts"))
    glossary = (
        [
            (region(7, m, 1), region(7, m, 2))
            for m in re.finditer(r"Edition (\d+) classifies \w+ \w+ as (\w+)\.", parts[7])
        ]
        if len(parts) > 7
        else []
    )
    steps["class"] = ("unique", "1", glossary, [0] if late else [])
    outputs = assemble(steps, [(order.index(i), 0, len(parts[i])) for i in range(2)])
    return case, docs, steps, outputs


def assemble(steps, prompts):
    steps["requirements"] = ("all", "ok2", "ok3", "ok4")
    for i in (5, 6):
        steps[f"match{i}"] = ("equal", f"path{i}", "class")
        steps[f"permit{i}"] = ("all", "requirements", f"match{i}")
        steps[f"option{i}"] = ("when", f"permit{i}", f"label{i}")
    steps["where"] = ("choices", "option5", "option6")
    steps["eligible"] = ("any", "permit5", "permit6")
    return {"where": prompts[0], "eligible": prompts[1]}


def original(category):
    texts = list(freight(category).values())
    steps = {}

    def addr(i, text):
        start = texts[i].index(text)
        return (i, start, start + len(text))

    for i, word in enumerate(("passed", "passed", "valid"), 2):
        steps[f"path{i}"] = ("field", addr(i, word))
        steps[f"ok{i}"] = ("is", f"path{i}", word)
    for i in (5, 6):
        steps[f"path{i}"] = ("field", addr(i, texts[i].split("class ")[1][0] + " only"))
        steps[f"path{i}"] = ("field", (*steps[f"path{i}"][1][:2], steps[f"path{i}"][1][1] + 1))
        steps[f"label{i}"] = ("field", addr(i, texts[i].split()[2]))
    match = re.search(r"is class (\w+)\.", texts[7])
    steps["class"] = ("field", (7, *match.span(1)))
    outputs = assemble(steps, [(i, 0, texts[i].index("\n")) for i in range(2)])
    return [("copy", s.encode()) for s in texts], steps, outputs


def compile_case(client, docs, steps, outputs, *, slots=1, complete=True):
    return rules.stage(
        client,
        docs,
        steps,
        outputs,
        project="dispatch",
        block_size=320,
        fanout=2,
        complete=complete,
        limits=Limits(slots=slots, context=4800, reply=640, calls=512),
    )


def observation(s):
    left, right = (s.answers["@output:" + k] for k in ("where", "eligible"))
    if left["kind"] != "ok":
        return (None, None), left["kind"]
    targets = left["value"]
    if type(targets) is not list or len(targets) > 1 or type(right.get("value")) is not bool:
        raise AssertionError("Expected an exclusive destination and Boolean eligibility")
    failed = [k for k in right["failed"] if k.startswith("ok")]
    return (targets[0] if targets else None, right["value"]), (
        "authorized"
        if targets
        else f"failed {int(failed[0][-1]) + 1}"
        if failed
        else "no accepting destination"
    )


class Rules(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.c = Client(self.tmp.name)
        self.c._controller.local_pool = Pool(Path(self.tmp.name) / "scripted.lock")
        self.addCleanup(self.c.close)

    def test_base(self):
        case, *spec = fixture(0, 0)
        q = compile_case(self.c, *spec)
        seen = []

        def worker(f):
            seen.append(f)
            return rules.propose(f)

        s = q.run(worker)
        self.assertEqual(s.status, "complete", s.gaps)
        self.assertEqual(observation(s), cases.dispatch_oracle(case))
        self.assertEqual(s.counts["class"], 1)
        self.assertEqual(s.counts["match5"], 2)
        self.assertEqual(s.counts["match6"], 2)
        self.assertEqual(
            len(q.graph.page(s.tasks["class"], role="requests", reverse=True).edges), 2
        )
        self.assertFalse(q.graph.coverage()["complete"])
        self.assertEqual(rules.reopen(q.graph).inspect(), s)
        self.assertEqual(sum(f["job"]["op"] == "hop" for f in seen), 100)
        from tests.task_rule_audit import inspect_frames

        self.assertGreater(inspect_frames(q, case, spec[0], s, seen), 200)

    def test_legacy(self):
        from types import SimpleNamespace
        from myrmia.freight import decide, read

        for key, dest in [("A", "East"), ("B", "West")]:
            q = compile_case(self.c, *original(key))
            s = q.run(rules.propose)
            self.assertEqual(observation(s), ((dest, True), "authorized"))
            chosen = s.answers["@output:where"]["value"]
            self.assertEqual(chosen, [dest])
            values = {k: q.graph.get(v).info["value"] for k, v in s.results.items()}
            self.assertTrue(all(values[k]["value"] is True for k in ("ok2", "ok3", "ok4")))
            self.assertEqual(
                [
                    values[f"label{i}"]["value"]
                    for i in (5, 6)
                    if values[f"path{i}"]["value"] == values["class"]["value"]
                ],
                chosen,
            )
            texts = []
            for i in range(8):
                fragments = sorted(
                    (int(k.split(":")[-1]), v["text"])
                    for k, v in values.items()
                    if k.startswith(f"@read:{i}:")
                )
                texts.append("".join(text for _, text in fragments))
            prompt = "<source>\n" + "\n".join(texts) + "\n</source>"
            actual = read(SimpleNamespace(prompt=prompt, meta={"section": False}))
            self.assertEqual(actual, decide(dest, key))
            self.assertEqual(actual, decide(chosen[0], values["class"]["value"]))

    def test_unhelpful(self):
        from tests.task_rule_audit import audit_reads, inspect_frames

        case, *spec = fixture(1, 0, True)
        for complete in (True, False):
            q = compile_case(self.c, *spec, slots=2, complete=complete)
            frames = []

            def wrong(f):
                frames.append(f)
                return Envelope(f["ticket"], "wrong")

            s = q.run(wrong)
            observed = audit_reads(q.graph, spec[0], s, frames)
            self.assertEqual(len(frames), s.calls)
            if complete:
                self.assertEqual(observation(s), cases.dispatch_oracle(case))
                inspect_frames(
                    q,
                    case,
                    spec[0],
                    s,
                    frames,
                    slots=2,
                    shuffled=True,
                    faults={k: "wrong" for k in s.tasks},
                )
            else:
                self.assertEqual(s.status, "unresolved")
                self.assertFalse(s.answers)
                self.assertEqual(s.gaps, {k: k for k in observed})
                audit_unsolved(q, case, spec[0], s, frames, {k: "wrong" for k in observed}, 2, True)
            self.assertTrue(all(s.counts[k] == 1 for k in s.tasks if k.startswith("@read")))

    def check_update(self, slots, stale=None):
        from tests.task_rule_audit import audit_amendment, inspect_frames, amendment_history

        case, *spec = fixture(0, 0, late=True)
        q = compile_case(self.c, *spec, slots=slots)
        frames = []
        wave = 0
        waves = {}

        def hook(action):
            nonlocal wave
            wave += int(action == "reserve")

        def worker(frame):
            key = frame["job"]["name"]
            waves[key] = wave
            frames.append(frame)
            if key == "match6" and frame["turn"] == stale:
                return Envelope("stale", None)
            return rules.propose(frame)

        initial = q.run(worker)
        inspect_frames(q, case, spec[0], initial, frames, slots=slots, pending=True)
        dirty = {
            "class",
            "match5",
            "match6",
            "permit5",
            "permit6",
            "option5",
            "option6",
            "where",
            "eligible",
            "@output:where",
            "@output:eligible",
        }
        check_history = amendment_history(q.graph, initial, dirty)
        q.revise("class", 0)
        current = rules.reopen(q.graph).inspect()
        self.assertFalse(current.answers)
        check_history(False)
        self.assertEqual(set(initial.results) - set(current.results), dirty)
        for k in dirty:
            with self.assertRaises(ValueError):
                q.graph.get(initial.results[k])
        original_frames = frames.copy()
        frames.clear()
        waves.clear()
        final = q.run(worker, after_commit=hook)
        self.assertEqual(final, rules.reopen(q.graph).inspect())
        check_history(True)
        audit_amendment(q, case, initial, final, frames, original_frames, stale)
        self.assertEqual(observation(final), cases.dispatch_oracle(case))
        self.assertLess(
            max(waves["match5"], waves["match6"]), min(waves["permit5"], waves["permit6"])
        )

    def test_late(self):
        self.check_update(1)

    def test_missing_empty_register_and_duplicate_scope(self):
        docs = [("query", b"Choose"), ("r", b"1A1B2C")]
        for n, kind in ((0, "missing"), (1, "ok"), (2, "conflict")):
            spec = {
                "x": (
                    "unique",
                    "1",
                    [((1, j, j + 1), (1, j + 1, j + 2)) for j in [4] + list(range(0, n * 2, 2))],
                    [],
                )
            }
            q = compile_case(self.c, docs, spec, {"x": (0, 0, 6)})
            result = q.run(rules.propose)
            self.assertEqual(result.answers["@output:x"]["kind"], kind)
            if kind == "ok":
                self.assertEqual(result.answers["@output:x"]["value"], "A")
            if kind == "conflict":
                self.assertEqual(result.answers["@output:x"]["alternatives"], ["A", "B"])

    def test_drop_or_change_actual_binding(self):
        case, *spec = fixture(1, 0, True)
        primary = cases.routes(case)[0][0][0]
        key = "@prefix:1:path2"
        for drop in (True, False):
            for complete in (True, False):
                q = compile_case(self.c, *spec, slots=2, complete=complete)
                consumers = []
                seen = []

                def tamper(frame):
                    seen.append(frame)
                    if frame["job"]["name"] == key:
                        proposal = rules.propose(frame)
                        self.assertEqual(proposal.value["value"], primary[1])
                        proposal.value["value"] = primary[2]
                        return Envelope(frame["ticket"], None if drop else proposal.value)
                    consumers.extend(row for row in frame["inputs"] if row["name"] == key)
                    return rules.propose(frame)

                after = q.run(tamper)
                wrong = None if drop else {"kind": "ok", "value": primary[2], "failed": []}
                if complete:
                    from tests.task_rule_audit import inspect_frames

                    inspect_frames(
                        q, case, spec[0], after, seen, slots=2, shuffled=True, faults={key: wrong}
                    )
                    self.assertEqual(observation(after), cases.dispatch_oracle(case))
                    repair = after.results[key]
                    self.assertEqual(q.graph.get(repair).info["state"]["route"], "recomputed")
                    self.assertEqual([r["digest"] for r in consumers], [repair.digest])
                    self.assertEqual(consumers[0]["value"]["value"], primary[1])
                else:
                    self.assertEqual(after.status, "unresolved")
                    self.assertFalse(after.answers)
                    self.assertEqual(after.gaps, {key: key})
                    self.assertEqual(consumers, [])
                    audit_unsolved(q, case, spec[0], after, seen, {key: wrong}, 2, True)
                self.assertEqual(rules.reopen(q.graph).inspect(), after)
                q.graph.close()

    def test_opaque_inputs_and_fresh_versions(self):
        for block in (1, 6):
            spec = {"x": ("field", (1, 0, 5))}
            outputs = {"x": (0, 0, 3)}
            g1 = rules.stage(
                self.c,
                [("?", b"Who"), ("n", "René".encode())],
                spec,
                outputs,
                project="symbols",
                block_size=block,
                request_block=240,
            )
            first = g1.run(rules.propose)
            self.assertEqual(first.answers["@output:x"]["value"], "René")
            g2 = rules.stage(
                self.c,
                [("?", b"Who"), ("n", "André".encode())],
                {"x": ("field", (1, 0, 6))},
                outputs,
                project="symbols",
                block_size=block,
                request_block=240,
            )
            self.assertEqual(g2.inspect().calls, 0)
            with self.assertRaises(ValueError):
                g2.graph.get(first.results["x"])
            self.assertEqual(g2.run(rules.propose).answers["@output:x"]["value"], "André")

    def test_bad_tables(self):
        docs = [("d", b"QABCD")]
        a, b, c = [(0, i, i + 1) for i in (1, 2, 3)]
        for expr in (
            ("path", a, [(a, b), (a, c)]),
            ("path", a, [(a, b), (b, a)]),
            ("field", (2, 0, 1)),
            ("all", "absent"),
            ("field", (0, True, 3)),
        ):
            with self.assertRaises(ValueError):
                compile_case(self.c, docs, {"x": expr}, {"x": (0, 0, 1)})

    def test_bounded_repricing(self):
        from myrmia.task_work import _Machine
        from unittest.mock import patch

        q = compile_case(self.c, *fixture(0, 0)[1:])
        original = _Machine.frame
        priced = []

        def traced(machine, k, index, **kw):
            if kw.get("lower"):
                priced.append(k)
            return original(machine, k, index, **kw)

        with patch.object(_Machine, "frame", traced):
            result = q.run(rules.propose)
        self.assertEqual(result.status, "complete")
        self.assertLess(len(priced), 12 * result.calls)

    def test_reuse_and_scope(self):
        docs = [("q", b"?"), ("d", b"1A 2B")]
        reg = [((1, i, i + 1), (1, i + 1, i + 2)) for i in (0, 3)]
        for expr, compare, kind, value in [
            (("field", (1, 1, 2)), ("equal", "v", "v"), "ok", True),
            (("unique", "1", [], []), ("equal", "v", "v"), "missing", None),
            (("unique", "1", reg, [1]), ("is", "v", "A"), "ok", True),
            (("field", (1, 2, 3)), ("is", "v", " "), "ok", True),
            (("field", (1, 2, 3)), ("is", "v", ""), "ok", False),
        ]:
            with self.subTest(expr=expr, compare=compare):
                q = compile_case(self.c, docs, {"v": expr, "x": compare}, {"x": (0, 0, 1)})
                s = q.run(rules.propose)
                out = s.answers["@output:x"]
                self.assertEqual((out["kind"], out.get("value")), (kind, value))
                self.assertEqual(q.inspect(), s)

    def test_reject_lucky_program(self):
        from tests.task_rule_audit import inspect_frames

        for control in ("prompt", "inventory", "conjunction"):
            with self.subTest(control=control):
                case, docs, steps, outputs = fixture(0, 4)
                if control == "prompt":
                    outputs["eligible"] = outputs["where"]
                elif control == "inventory":
                    steps["class"][2].pop()
                else:
                    steps["requirements"] = ("any", "ok2", "ok3", "ok4")
                q = compile_case(self.c, docs, steps, outputs)
                seen = []

                def invoke(frame):
                    seen.append(frame)
                    return rules.propose(frame)

                s = q.run(invoke)
                self.assertEqual(observation(s), cases.dispatch_oracle(case))
                with self.assertRaises(AssertionError):
                    inspect_frames(q, case, docs, s, seen)

    def test_invalid_input_rejected_before_calls(self):
        docs = [("q", b"? "), ("r", "1A2é".encode())]
        a, b, c, d = [(1, i, i + 1) for i in range(4)]
        for expr, question in [
            (("field", d), (0, 0, 1)),
            (("field", a), (0, 1, 2)),
            (("unique", "1", [(a, b), (c, d)], []), (0, 0, 1)),
            (("unique", "1", [(a, b), (c, d)], [1]), (0, 0, 1)),
            (("unique", "1", {}, []), (0, 0, 1)),
            (("path", a, ""), (0, 0, 1)),
            (("path", a, [True]), (0, 0, 1)),
            (("path", a), (0, 0, 1)),
            (("equal", "a"), (0, 0, 1)),
        ]:
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                compile_case(self.c, docs, {"x": expr}, {"x": question})

    def test_default_byte_budget(self):
        for text in ("A" * 319 + "é", "A" + "\x00" * 319):
            docs = [("q", b"?"), ("d", text.encode())]
            q = rules.stage(
                self.c, docs, {"x": ("field", (1, 0, 1))}, {"x": (0, 0, 1)}, project="p"
            )
            self.assertEqual(q.run(rules.propose).status, "complete")

    def test_reject_wrong_document_and_continuation(self):
        from tests.task_rule_audit import inspect_frames

        for altered in (True, False):
            with self.subTest(altered=altered):
                case, docs, steps, outputs = fixture(0, 0)
                if altered:
                    docs[1] = ("opaque", b"!" * len(docs[1][1]))
                q = compile_case(self.c, docs, steps, outputs)
                seen = []

                def invoke(frame):
                    seen.append(frame)
                    return rules.propose(frame)

                s = q.run(invoke)
                if not altered:
                    next(f for f in seen if f["job"]["name"] == "match5" and f["state"])[
                        "state"
                    ] = None
                with self.assertRaises(AssertionError):
                    inspect_frames(q, case, docs, s, seen)

    def test_corrupt_compilation(self):
        from tests.task_rule_audit import inspect_frames
        from unittest.mock import patch

        add = rules._Compiler.add

        def faulty(compiler, name, op, needs=(), args=None, **kw):
            if op == "unique":
                args[1].pop()
            return add(compiler, name, op, needs, args, **kw)

        case, docs, steps, outputs = fixture(0, 4)
        with patch.object(rules._Compiler, "add", faulty):
            q = compile_case(self.c, docs, steps, outputs)
        seen = []

        def invoke(frame):
            seen.append(frame)
            return rules.propose(frame)

        s = q.run(invoke)
        self.assertEqual(observation(s), cases.dispatch_oracle(case))
        with self.assertRaises(AssertionError):
            inspect_frames(q, case, docs, s, seen)
        with self.assertRaises(ValueError):
            rules.reopen(q.graph)

    def test_unused_deferred_row_cannot_reopen(self):
        docs = [("q", b"?"), ("d", b"1A2B")]
        rows = [((1, i, i + 1), (1, i + 1, i + 2)) for i in (0, 2)]
        q = compile_case(self.c, docs, {"v": ("unique", "1", rows, [1])}, {"v": (0, 0, 1)})
        s = q.run(rules.propose)
        with self.assertRaises(ValueError):
            q.revise("v", 1)
        self.assertEqual(s, q.inspect())

    def test_reject_unearned_intermediates(self):
        from tests.task_rule_audit import inspect_frames
        from unittest.mock import patch

        resolve = rules._resolve
        for key, value in (("class", "A"), ("match5", True)):
            with self.subTest(key=key):
                case, docs, steps, outputs = fixture(0, 5)
                q = compile_case(self.c, docs, steps, outputs)
                seen = []

                def invoke(frame):
                    seen.append(frame)
                    return rules.propose(frame)

                def faulty(frame):
                    proposal = resolve(frame)
                    if frame["job"]["name"] == key and "ask" not in proposal:
                        return rules._out(value)
                    return proposal

                with patch.object(rules, "_resolve", faulty):
                    result = q.run(invoke)
                    self.assertEqual(observation(result), cases.dispatch_oracle(case))
                    self.assertEqual(rules.reopen(q.graph).inspect(), result)
                    with self.assertRaises(AssertionError):
                        inspect_frames(q, case, docs, result, seen)

    def test_expanded_result_terminates(self):
        rows = [((1, 0, 1), (1, 1, n)) for n in range(270, 310)]
        docs = [("q", b"?"), ("d", b"1" + b"a" * 310)]
        q = rules.stage(
            self.c, docs, {"v": ("unique", "1", rows, [])}, {"v": (0, 0, 1)}, project="p"
        )
        done = q.run(lambda frame: Envelope(frame["ticket"], None))
        self.assertEqual(done.status, "unresolved")
        self.assertEqual(done.gaps, {"v": "oversized"})
        self.assertEqual(done.reserved, 0)
        self.assertEqual(q.inspect(), done)

    def test_reject_unlinked_premises(self):
        from tests.task_rule_audit import inspect_frames
        from unittest.mock import patch
        from myrmia.task_work import _Machine

        case, docs, steps, outputs = fixture(1, 0)
        link = _Machine.link

        def faulty(machine, a, b, role, pos=0):
            if role not in ("uses", "depends"):
                link(machine, a, b, role, pos)

        seen = []

        def invoke(frame):
            seen.append(frame)
            return rules.propose(frame)

        with patch.object(_Machine, "link", faulty):
            q = compile_case(self.c, docs, steps, outputs)
            result = q.run(invoke)
            self.assertEqual(observation(result), cases.dispatch_oracle(case))
            self.assertEqual(rules.reopen(q.graph).inspect(), result)
            with self.assertRaises(AssertionError):
                inspect_frames(q, case, docs, result, seen)

    def test_all_subscribers_before_parents(self):
        self.check_update(2)

    def test_graph_faults(self):
        from tests.task_rule_audit import inspect_frames
        from unittest.mock import patch
        from myrmia.task_work import _Machine

        case, docs, steps, outputs = fixture(0, 0)
        link = _Machine.link
        add = rules._Compiler.add
        for fault in ("justified", "subtask", "coverage", "early"):
            with self.subTest(fault=fault):

                def broken(machine, a, b, role, pos=0):
                    if role != fault:
                        link(machine, a, b, role, pos)

                def compile(compiler, name, op, needs=(), args=None, **kw):
                    if name == "@size:0:2:0" and fault == "coverage":
                        needs = [needs[0], "@read:2:640"]
                    if name == "@prefix:0:path2" and fault == "early":
                        needs = [*needs, "class"]
                    return add(compiler, name, op, needs, args, **kw)

                seen = []

                def invoke(frame):
                    seen.append(frame)
                    return rules.propose(frame)

                with (
                    patch.object(_Machine, "link", broken),
                    patch.object(rules._Compiler, "add", compile),
                ):
                    q = compile_case(self.c, docs, steps, outputs, slots=2)
                    result = q.run(invoke)
                    self.assertEqual(observation(result), cases.dispatch_oracle(case))
                    self.assertEqual(rules.reopen(q.graph).inspect(), result)
                    with self.assertRaises(AssertionError):
                        inspect_frames(q, case, docs, result, seen, slots=2)

    def test_bound_gap_depth(self):
        steps = {
            "a": ("unique", "x", [], []),
            "b": ("unique", "y", [], []),
            "a0": ("is", "a", "v"),
            "b0": ("is", "b", "v"),
        }
        for i in range(1, 37):
            steps[f"a{i}"] = ("all", f"a{i - 1}", "b0")
        for worker in (rules.propose, lambda f: Envelope(f["ticket"], None)):
            q = rules.stage(
                self.c,
                [("q", b"?")],
                steps,
                {"a36": (0, 0, 1)},
                project="p",
                limits=Limits(context=8192, reply=3072),
            )
            s = q.run(worker)
            self.assertEqual(s.status, "complete")
            self.assertEqual(
                s.answers["@output:a36"],
                {"kind": "unresolved", "gaps": [dict(kind="missing", at=x) for x in "ab"]},
            )
            self.assertEqual(rules.reopen(q.graph).inspect(), s)

    def test_barrier_across_stale_retry(self):
        for slots in (1, 2):
            for turn in (3, 4):
                with self.subTest(slots=slots, turn=turn):
                    self.check_update(slots, turn)

    def test_cross_source_and_accounting_faults(self):
        from tests.task_rule_audit import inspect_frames
        from unittest.mock import patch
        from myrmia.task_work import _Machine

        case, docs, steps, outputs = fixture(0, 0)
        add = rules._Compiler.add
        reserve = _Machine.reserve
        for fault in ("source", "traffic"):
            with self.subTest(fault=fault):

                def undercharge(machine):
                    reserve(machine)
                    if fault == "traffic":
                        machine.traffic = 0

                def compile(compiler, name, op, needs=(), args=None, **kw):
                    if name == "@prefix:1:path2" and fault == "source":
                        kw["source"] = compiler.reads["@read:1:0"]
                    return add(compiler, name, op, needs, args, **kw)

                seen = []

                def invoke(frame):
                    seen.append(frame)
                    return rules.propose(frame)

                with (
                    patch.object(_Machine, "reserve", undercharge),
                    patch.object(rules._Compiler, "add", compile),
                ):
                    q = compile_case(self.c, docs, steps, outputs)
                    result = q.run(invoke)
                    self.assertEqual(observation(result), cases.dispatch_oracle(case))
                    self.assertEqual(rules.reopen(q.graph).inspect(), result)
                    with self.assertRaises(AssertionError):
                        inspect_frames(q, case, docs, result, seen)

    def test_rejected_program_leaves_no_run(self):
        reader = self.c.complete_reader
        docs = [("d", b"?")]
        good = compile_case(self.c, docs, {"x": ("field", (0, 0, 1))}, {"x": (0, 0, 1)})
        folder = good.graph.path.parent
        before = set(folder.iterdir())
        for end, calls in ((2, 1), (1, 0)):
            with self.subTest(end=end), self.assertRaises(ValueError):
                rules.stage(
                    self.c,
                    docs,
                    {"x": ("field", (0, 0, end))},
                    {"x": (0, 0, 1)},
                    project="dispatch",
                    limits=Limits(calls=calls),
                )
        self.assertEqual(reader.task_runs(project="dispatch"), [good.graph.id])
        self.assertEqual(set(folder.iterdir()), before)
        self.assertEqual(good.run(rules.propose).status, "complete")

    def test_extra_metadata_rejected(self):
        from tests.task_rule_audit import inspect_frames
        from unittest.mock import patch

        case, docs, steps, outputs = fixture(0, 0)
        add = rules._Compiler.add

        def compile(compiler, name, op, needs=(), args=None, **kw):
            if name == "@read:2:0":
                args = case.parts[1]
            return add(compiler, name, op, needs, args, **kw)

        seen = []

        def invoke(frame):
            seen.append(frame)
            return rules.propose(frame)

        with patch.object(rules._Compiler, "add", compile):
            q = compile_case(self.c, docs, steps, outputs)
            result = q.run(invoke)
            self.assertEqual(observation(result), cases.dispatch_oracle(case))
            self.assertEqual(rules.reopen(q.graph).inspect(), result)
            with self.assertRaises(AssertionError):
                inspect_frames(q, case, docs, result, seen)

    def test_register_requires_a_request(self):
        for slots in (1, 2):
            case, *spec = fixture(0, 0)
            q = compile_case(self.c, *spec, slots=slots, complete=False)
            seen = []
            consumers = {"match5", "match6"}

            def suppress(frame):
                seen.append(frame)
                if frame["job"]["name"] in consumers:
                    return Envelope(frame["ticket"], None)
                return rules.propose(frame)

            result = q.run(suppress)
            audit_unsolved(
                q, case, spec[0], result, seen, {k: None for k in consumers}, slots, False
            )
            self.assertEqual(result.status, "unresolved")
            self.assertEqual(result.gaps, {k: k for k in consumers})
            self.assertNotIn("class", result.counts)
            self.assertNotIn("class", result.results)
            self.assertFalse(
                q.graph.page(result.tasks["class"], role="requests", reverse=True).edges
            )
            self.assertTrue(
                all(k in result.results for k in result.tasks if k.startswith("@read:"))
            )
            self.assertEqual(rules.reopen(q.graph).inspect(), result)

    def test_interrupted_stage_after_commit(self):
        from unittest.mock import patch
        from myrmia.task_graph import TaskGraph

        stamp = TaskGraph._file_stamp

        def interrupt(g):
            if getattr(g, "_writing", False) and not g._db.in_transaction:
                raise KeyboardInterrupt()
            return stamp(g)

        with (
            patch.object(TaskGraph, "_file_stamp", interrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            compile_case(self.c, [("q", b"?A")], {"x": ("field", (0, 1, 2))}, {"x": (0, 0, 1)})
        (rid,) = self.c.complete_reader.task_runs(project="dispatch")
        queue = rules.reopen(self.c.task_graph(rid, project="dispatch"))
        self.assertEqual(queue.run(rules.propose).answers["@output:x"]["value"], "A")

    def test_disconnected_originals(self):
        from tests.task_rule_audit import inspect_frames
        from unittest.mock import patch
        from myrmia.task_graph import TaskGraph

        case, docs, steps, outputs = fixture(0, 0)
        connect = TaskGraph._connect
        for fault in ("input", "subtree"):
            with self.subTest(fault=fault):

                def drop(graph, a, b, role, pos=0):
                    if role == fault or (
                        fault == "subtree"
                        and role == "part"
                        and a == graph.objects.number
                        and pos == 1
                    ):
                        return
                    return connect(graph, a, b, role, pos)

                seen = []

                def invoke(frame):
                    seen.append(frame)
                    return rules.propose(frame)

                with patch.object(TaskGraph, "_connect", drop):
                    q = compile_case(self.c, docs, steps, outputs)
                    result = q.run(invoke)
                    self.assertEqual(observation(result), cases.dispatch_oracle(case))
                    with self.assertRaises(AssertionError):
                        inspect_frames(q, case, docs, result, seen)

    def test_recovered_dependency_fault(self):
        from tests.task_rule_audit import inspect_frames
        from unittest.mock import patch
        from myrmia.task_work import _Machine

        case, docs, steps, outputs = fixture(0, 0)
        link = _Machine.link

        def broken(machine, a, b, role, pos=0):
            if role != "depends" or not machine.abandoned:
                link(machine, a, b, role, pos)

        seen = []

        def invoke(f):
            seen.append(f)
            return rules.propose(f)

        def lose(action):
            if action == "reserve":
                raise KeyboardInterrupt()

        with patch.object(_Machine, "link", broken):
            q = compile_case(self.c, docs, steps, outputs, slots=2)
            with self.assertRaises(KeyboardInterrupt):
                q.run(invoke, after_commit=lose)
            result = rules.reopen(q.graph).run(invoke)
            self.assertEqual(observation(result), cases.dispatch_oracle(case))
            self.assertEqual(result.abandoned, 2)
            with self.assertRaises(AssertionError):
                inspect_frames(q, case, docs, result, seen, slots=2)

    def test_only_text_names_round_trip(self):
        region = (0, 0, 1)
        docs = [("q", b"?")]
        for names in ([2, 10], ["a", True], [None]):
            with self.subTest(names=names), self.assertRaises(ValueError):
                compile_case(
                    self.c, docs, {k: ("field", region) for k in names}, {k: region for k in names}
                )
        self.assertEqual(self.c.complete_reader.task_runs(project="dispatch"), [])
        keys = ["2", "10"]
        q = compile_case(
            self.c, docs, {k: ("field", region) for k in keys}, {k: region for k in keys}
        )
        result = q.run(rules.propose)
        self.assertEqual(result.status, "complete")
        self.assertEqual(rules.reopen(q.graph).inspect(), result)

    def test_interrupted_duplicate_charge(self):
        from myrmia.task_work import _Machine
        from tests.task_rule_audit import inspect_frames
        from unittest.mock import patch

        case, docs, steps, outputs = fixture(0, 0)
        q = compile_case(self.c, docs, steps, outputs)
        seen = []

        def invoke(f):
            seen.append(f)
            return rules.propose(f)

        q.run(invoke, waves=1)
        first = seen[0]["job"]["name"]
        orig = _Machine.frame

        def duplicate(machine, key, index, *, lower=False):
            if machine.calls == 1 and not lower:
                key = first
            return orig(machine, key, index, lower=lower)

        def stop(action):
            if action == "reserve":
                raise KeyboardInterrupt()

        with patch.object(_Machine, "frame", duplicate):
            with self.assertRaises(KeyboardInterrupt):
                q.run(invoke, after_commit=stop)
            s = q.run(invoke)
            self.assertEqual(s.counts[first], 2)
            self.assertEqual(observation(s), cases.dispatch_oracle(case))
            with self.assertRaises(AssertionError):
                inspect_frames(q, case, docs, s, seen)

    def test_lucky_hop_and_cross_question(self):
        from tests.task_rule_audit import inspect_frames
        from unittest.mock import patch

        case, docs, steps, outputs = fixture(0, 0)
        add = rules._Compiler.add
        resolve = rules._resolve
        target = "@prefix:1:path2"
        for fault in ("hop", "question"):
            with self.subTest(fault=fault):

                def compile(compiler, name, op, needs=(), args=None, **kw):
                    if fault == "hop" and name == target:
                        needs = needs[:1]
                        args = [compiler.span(list(x), needs) for x in steps["path2"][2][0]]
                    return add(compiler, name, op, needs, args, **kw)

                def guess(f):
                    name = f["job"]["name"]
                    if fault == "hop" and name == target:
                        return rules._out(cases.routes(case)[0][0][0][1])
                    reply = resolve(f)
                    if fault == "question" and name == "@question:where":
                        reply["other"] = case.parts[1]
                    return reply

                seen = []

                def invoke(frame):
                    seen.append(frame)
                    return rules.propose(frame)

                with (
                    patch.object(rules._Compiler, "add", compile),
                    patch.object(rules, "_resolve", guess),
                ):
                    q = compile_case(self.c, docs, steps, outputs)
                    result = q.run(invoke)
                    self.assertEqual(observation(result), cases.dispatch_oracle(case))
                    with self.assertRaises(AssertionError):
                        inspect_frames(q, case, docs, result, seen)

    def test_two_slot_substitution(self):
        from dataclasses import replace
        from unittest.mock import patch
        from tests.task_rule_audit import inspect_frames

        stage = rules.stage

        def narrower(*a, **kw):
            kw["limits"] = replace(kw["limits"], slots=1)
            return stage(*a, **kw)

        case, docs, steps, outputs = fixture(0, 0)
        with patch.object(rules, "stage", narrower):
            q = compile_case(self.c, docs, steps, outputs, slots=2)
        seen = []

        def invoke(frame):
            seen.append(frame)
            return rules.propose(frame)

        result = q.run(invoke)
        self.assertEqual(observation(result), cases.dispatch_oracle(case))
        with self.assertRaises(AssertionError):
            inspect_frames(q, case, docs, result, seen, slots=2)

    def test_immutable_configuration(self):
        from dataclasses import replace

        q = compile_case(
            self.c, [("q", b"?A")], {"x": ("field", (0, 1, 2))}, {"x": (0, 0, 1)}, complete=False
        )
        with self.assertRaises(AttributeError):
            q.method.complete = True
        with self.assertRaises(AttributeError):
            q.method.limits = Limits()
        with self.assertRaises(ValueError):
            q.graph.work(replace(q.method, complete=True)).inspect()
        result = q.run(lambda frame: Envelope(frame["ticket"], None))
        self.assertEqual(result.status, "unresolved")
        self.assertEqual(rules.reopen(q.graph).inspect(), result)

    def test_first_request_stale(self):
        for slots in (1, 2):
            case, *spec = fixture(0, 0)
            q = compile_case(self.c, *spec, slots=slots)
            frames = []
            waves = {}
            wave = 0

            def hook(action):
                nonlocal wave
                wave += int(action == "reserve")

            def invoke(f):
                frames.append(f)
                key = f["job"]["name"]
                waves[key] = wave
                if key == "match6" and f["turn"] == 1:
                    return Envelope("stale", None)
                return rules.propose(f)

            result = q.run(invoke, after_commit=hook)
            self.assertEqual(observation(result), cases.dispatch_oracle(case))
            self.assertLess(
                max(waves["match5"], waves["match6"]), min(waves["permit5"], waves["permit6"])
            )
            self.assertEqual(result, rules.reopen(q.graph).inspect())
            self.assertEqual(result.counts["match6"], 3)
            from tests.task_rule_audit import inspect_frames

            inspect_frames(q, case, spec[0], result, frames, slots=slots, stale=1)

    def test_incomplete_evidence_still_checked(self):
        from unittest.mock import patch

        case, docs, steps, outputs = fixture(1, 0, True)
        orig = rules._Compiler.add
        real = rules._resolve
        blocked = "@prefix:1:path2"
        for fault in ("source", "class"):
            with self.subTest(fault=fault):

                def bad(compiler, name, op, needs=(), args=None, **kw):
                    if fault == "source" and name == blocked:
                        kw["source"] = compiler.reads[f"@read:{outputs['where'][0]}:0"]
                    return orig(compiler, name, op, needs, args, **kw)

                def wrong(f):
                    if fault == "class" and f["job"]["name"] == "class":
                        return rules._out("solar")
                    return real(f)

                seen = []

                def invoke(f):
                    seen.append(f)
                    return (
                        Envelope(f["ticket"], None)
                        if f["job"]["name"] == blocked
                        else rules.propose(f)
                    )

                with (
                    patch.object(rules._Compiler, "add", bad),
                    patch.object(rules, "_resolve", wrong),
                ):
                    q = compile_case(self.c, docs, steps, outputs, slots=2, complete=False)
                    s = q.run(invoke)
                    self.assertEqual(s.gaps, {blocked: blocked})
                    with self.assertRaises(AssertionError):
                        audit_unsolved(q, case, docs, s, seen, {blocked: None}, 2, True)

    def test_abandoned_continuation_cannot_repeat_request(self):
        from unittest.mock import patch
        from hashlib import sha256
        from myrmia.task_work import _Machine
        from myrmia.task_graph import _json
        from tests.task_rule_audit import inspect_frames

        case, docs, steps, outputs = fixture(0, 0)
        q = compile_case(self.c, docs, steps, outputs)
        seen = []
        original = _Machine.frame
        broken = False

        def duplicate(machine, k, index, *, lower=False):
            nonlocal broken
            f = original(machine, k, index, lower=lower)
            if f and not lower and k == "match5" and f["turn"] == 2:
                f["state"] = None
                f["inputs"] = f["inputs"][:1]
                f.pop("ticket")
                f["ticket"] = sha256(_json([machine.g.id, machine.events, f]).encode()).hexdigest()
                broken = True
            return f

        def stop(action):
            if action == "reserve" and broken:
                raise KeyboardInterrupt()

        def invoke(frame):
            seen.append(frame)
            return rules.propose(frame)

        with patch.object(_Machine, "frame", duplicate):
            with self.assertRaises(KeyboardInterrupt):
                q.run(invoke, after_commit=stop)
            s = q.run(invoke)
            self.assertEqual(s.abandoned, 1)
            self.assertEqual(observation(s), cases.dispatch_oracle(case))
            self.assertEqual(s, rules.reopen(q.graph).inspect())
            with self.assertRaises(AssertionError):
                inspect_frames(q, case, docs, s, seen)

    def test_recovered_waves_require_all_subscribers(self):
        from unittest.mock import patch
        from tests.task_rule_audit import inspect_frames
        from myrmia.task_work import _Machine

        case, docs, steps, outputs = fixture(0, 0)
        original = _Machine.ready

        def faulty(machine):
            if not machine.abandoned:
                return original(machine)
            with patch.object(rules._Judge, "resume_first", False):
                return original(machine)

        q = compile_case(self.c, docs, steps, outputs)
        seen = []

        def invoke(f):
            seen.append(f)
            return rules.propose(f)

        def stop(event):
            if event == "reserve":
                raise KeyboardInterrupt()

        with patch.object(_Machine, "ready", faulty):
            with self.assertRaises(KeyboardInterrupt):
                q.run(invoke, after_commit=stop)
            result = q.run(invoke)
            self.assertEqual(observation(result), cases.dispatch_oracle(case))
            order = {f["job"]["name"]: f["attempt"] for f in seen}
            self.assertLess(order["permit5"], order["match6"])
            with self.assertRaises(AssertionError):
                inspect_frames(q, case, docs, result, seen)

    def test_unpriced_scratch_metadata(self):
        from unittest.mock import patch
        from myrmia.task_work import _Machine

        original = _Machine.record
        raw = "".join(fixture(0, 0)[0].parts)

        def extra(machine, kind, role, info, *args, **kw):
            if kind == "request":
                info = dict(info, extra=raw)
            return original(machine, kind, role, info, *args, **kw)

        with (
            patch.object(_Machine, "record", extra),
            self.assertRaisesRegex(AssertionError, "Incomplete E3"),
        ):
            self.test_base()

    def test_unaffected_support_must_survive(self):
        from unittest.mock import patch
        from myrmia.task_work import _Machine

        revise = _Machine.revise

        def surplus(machine, payload):
            revise(machine, payload)
            for seq in machine.provenance["path2"]:
                machine.record("retire", "obsolete", {}, seq, machine.tasks["class"].number)
            machine.provenance["path2"].clear()

        with (
            patch.object(_Machine, "revise", surplus),
            self.assertRaisesRegex(AssertionError, "Incomplete E3"),
        ):
            self.check_update(1)
