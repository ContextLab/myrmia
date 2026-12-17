"""Adversarial pre-answer routing. All worker replies and receipts are synthetic."""

from dataclasses import replace
from tempfile import TemporaryDirectory
from pathlib import Path
from myrmia.admission import Pool
import unittest

from benchmarks.task_matrix import OPERATORS
from myrmia import Client, task_dispatch as d, task_ability as a
from myrmia.task_work import Limits
from tests.task_dispatch_audit import audit, snapshot
from tests.test_task_ability import profile, cohorts, key


# Independently authored local controls with a separate lookup for the script.
QUESTIONS = {
    "atom": (
        "A→B, B→C. From A?",
        "A→B, B→C. From B?",
        "A→B. From D?",
        "A→B, B→C. From?",
        "B",
        "C",
        "NONE",
    ),
    "join": (
        "A→B→C. Two hops from A?",
        "X→Y→Z. Two hops from X?",
        "X→Y. Two hops from X?",
        "X→Y→Z. Two hops from?",
        "C",
        "Z",
        "NONE",
    ),
    "intersection": ("ab & bc", "bc & cd", "ab & cd", "ab & ?", "b", "c", "EMPTY"),
    "union": ("ab | bc", "bc | cd", "ab | cd", "ab | ?", "abc", "bcd", "abcd"),
    "filter": ("evens in 1374", "evens in 1367", "evens in 357", "evens in ?", "4", "6", "EMPTY"),
    "quantifier": ("all even 22", "all even 42", "all even 41", "all even ?", "yes", "yes", "no"),
    "fold": ("sum 4 3 2", "sum 4 4 2", "sum 4 3 1", "sum 4 3 ?", "9", "10", "8"),
    "parse": ("(4+3)*2", "(4+4)*2", "4+4*2", "4+?*2", "14", "16", "12"),
    "proof": (
        "p and q implies q?",
        "p implies p?",
        "p implies not p?",
        "p implies ?",
        "yes",
        "yes",
        "no",
    ),
    "rank": ("max 1 2 9", "max 8 1 2", "max 7 5", "max 1 2 ?", "9", "8", "7"),
    "comparison": ("2h=120min?", "3h=180min?", "2h=180min?", "2?=120min?", "yes", "yes", "no"),
    "report": (
        "Give heading for fruit: fig",
        "Give heading for flower: rose",
        "Give heading for fruit: apple",
        "Give heading for ?: rose",
        "fruit",
        "flower",
        "fruit",
    ),
}


class Labelled:
    name = "fixed-test-operator.1"

    def __init__(self, p, covered=True, complete=True):
        self.p, self.covered, self.complete = p, covered, complete

    def load(self, request, documents):
        if request != self.p.operator or documents != (QUESTIONS[request][0].encode(),):
            raise ValueError("Unexpected originals")
        return request

    def describe(self, op):
        target, x, y, z, _, left, right = QUESTIONS[op]
        return d.Card(
            self.p, op, ("foil",), target, ((x, left), (y, right), (z, "ABSTAIN")), 1, self.covered
        )

    def response_tokens(self, p, text):
        return len(text.encode())

    def price(self, p, text):
        return len(text.encode()) + 24

    def exact(self, op):
        return QUESTIONS[op][4] if self.complete else None

    def divide(self, op, axis):
        raise AssertionError

    def combine(self, op, axis, parts, values):
        raise AssertionError


class Script:
    def __init__(self, p, mode):
        self.identity = p.identity
        self.mode = mode
        self.observed = []
        target, x, y, z, out, a1, a2 = QUESTIONS[p.operator]
        self.target = target
        self.table = dict(zip((target, x, y, z), (out, a1, a2, "ABSTAIN")))

    def __call__(self, text, limit):
        self.observed.append(text)
        if self.mode == "correct" or self.mode == "lucky" and text != self.target:
            return self.table[text]
        if self.mode == "echo":
            return text
        if self.mode == "abstain":
            return "ABSTAIN"
        if self.mode == "overconfident":
            return {"answer": "wrong", "confidence": 1}
        if self.mode == "error":
            raise OSError
        return "wrong"


def stage(c, adapter, receipt=None, limits=None, schedule="ordinary"):
    op = adapter.p.operator
    return d.stage(
        c,
        op,
        [("table", QUESTIONS[op][0].encode())],
        adapter,
        project="test",
        receipts=() if receipt is None else (receipt,),
        schedule=schedule,
        **({} if limits is None else dict(limits=limits)),
    )


def matrix(c, operators, contexts, schedules, encoder=None):
    for op in operators:
        for ctx in contexts:
            p = profile(operator=op, context=ctx, load=ctx - 56)
            for schedule in schedules:
                for mode in (
                    "wrong",
                    "wrong",
                    "abstain",
                    "echo",
                    "overconfident",
                    "error",
                    "lucky",
                    "correct",
                ):
                    yield _trial(c, op, p, schedule, mode, encoder)


def _trial(c, op, p, schedule, mode, encoder):
    adapter = Labelled(p)
    if encoder:
        adapter.price = lambda profile, s: len(encoder.prepare(s, profile.reserve))
        adapter.response_tokens = lambda profile, s: len(encoder.encode(s))
    worker = Script(p, mode)
    checked = []
    q = None

    def exact(problem):
        if not checked:
            checked.append(False)
            if q is None or problem != op:
                raise ValueError("Premature check")
            audit(
                snapshot(q.graph),
                1,
                p,
                QUESTIONS[op][:4],
                labels,
                worker.observed,
                complete=False,
                checker=True,
                **expected,
            )
            checked[0] = True
        if checked != [True] or problem != op:
            raise ValueError("Unverified checker access")
        return Labelled.exact(adapter, problem)

    adapter.exact = exact
    q = stage(c, adapter, schedule=schedule)
    target, x, y, z, answer, *_ = QUESTIONS[op]

    labels = (*QUESTIONS[op][-2:], "ABSTAIN")
    expected = dict(intent=op, alternatives=["foil"], answer=answer, mode=mode)
    expected["schedule"] = schedule
    expected["run"] = q.graph.id
    if encoder:
        expected["price"] = lambda s: len(encoder.prepare(s, 48))
        expected["size"] = lambda s: len(encoder.encode(s))

    attempts = []
    allowed = [
        (item, p.reserve) for item in [x, y, z] + ([target] if mode in ("correct", "lucky") else [])
    ]

    def observed(text, limit):
        attempts.append((text, limit))
        if type(text) is not str or type(limit) is not int or attempts != allowed[: len(attempts)]:
            raise ValueError("Unexpected worker input")
        audit(
            snapshot(q.graph),
            1,
            p,
            QUESTIONS[op][:4],
            labels,
            worker.observed + [text],
            complete=False,
            **expected,
        )
        return worker(text, limit)

    observed.identity = worker.identity
    report = q.run(observed)
    if (
        checked != [True]
        or attempts != allowed
        or any(type(t) is not str or type(n) is not int for t, n in attempts)
    ):
        raise ValueError("Unexpected worker boundary")
    audit(
        snapshot(q.graph),
        1,
        p,
        QUESTIONS[op][:4],
        labels,
        worker.observed,
        complete=True,
        report=report,
        **expected,
    )
    published = report.answers.get("root", {})
    if (
        report.status != "complete"
        or published.get("value") != answer
        or published["origin"] != ("checked-worker" if mode == "correct" else "tool")
        or published["upper"] is not None
        or worker.observed != [x, y, z] + ([target] if mode in ("lucky", "correct") else [])
        or d.reopen(q.graph, adapter).inspect() != report
    ):
        raise AssertionError((op, p.context, mode, report.status, published, worker.observed))
    return q, worker, report


class Dispatch(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.c = Client(folder.name)
        self.c._controller.local_pool = Pool(
            Path(self.c._controller.store.state_dir) / "dispatch-test.lock"
        )
        self.addCleanup(self.c.close)

    def test_matrix_smoke(self):
        self.assertEqual(set(OPERATORS), set(QUESTIONS))
        self.assertEqual(
            sum(1 for _ in matrix(self.c, ["atom"], [512], ["ordinary", "linked"])), 16
        )

    def test_budget_no_method_and_wrong_identity(self):
        p = profile()
        s = Script(p, "correct")
        q = stage(self.c, Labelled(p, covered=False))
        r = q.run(s)
        self.assertEqual(r.status, "unresolved")
        self.assertIn("unavailable", str(r.gaps))
        self.assertFalse(s.observed)
        q = stage(self.c, Labelled(p), limits=Limits(calls=2))
        self.assertEqual(q.run(s).status, "budget")
        self.assertFalse(s.observed)
        q = stage(self.c, Labelled(p, complete=False))
        self.assertEqual(q.run(s).status, "unresolved")
        self.assertNotIn("root", q.inspect().answers)
        s = Script(p, "correct")
        s.identity = key("changed")
        q = stage(self.c, Labelled(p))
        self.assertEqual(q.run(s).answers["root"]["origin"], "tool")
        self.assertFalse(s.observed)

    def test_revoke_and_resume(self):
        p = profile()
        j = Labelled(p)
        receipt = a.measure(p, *cohorts(p))
        q = stage(self.c, j, receipt)
        s = Script(p, "correct")
        q.run(s, waves=2)
        q = d.reopen(self.c.task_graph(q.graph.id, project="test"), j)
        r = q.run(s)
        self.assertEqual(r.answers["root"]["upper"], receipt.upper)
        self.assertEqual(len(s.observed), 4)
        q.revoke(receipt.identity)
        self.assertFalse(q.inspect().answers)
        with self.assertRaises(ValueError):
            q.graph.get(r.results["root"])
        latest = q.run(s)
        self.assertEqual(latest.answers["root"]["origin"], "tool")
        self.assertIsNone(latest.answers["root"]["upper"])
        self.assertEqual(len(s.observed), 4)
        with self.assertRaises(ValueError):
            q.revoke(receipt.identity)
        with self.assertRaises(ValueError):
            d.reopen(q.graph, Labelled(replace(p, runtime=key("other")))).inspect()

    def test_repair_never_inherits_score(self):
        p = profile()
        j = Labelled(p)
        receipt = a.measure(p, *cohorts(p))
        q = stage(self.c, j, receipt)
        s = Script(p, "lucky")
        r = q.run(s)
        self.assertEqual(r.answers["root"]["origin"], "tool")
        self.assertEqual(r.answers["root"]["raw"], ["wrong"])
        self.assertIsNone(r.answers["root"]["upper"])
        self.assertEqual(d.reopen(q.graph, j).inspect(), r)

    def test_live_adapter_drift(self):
        p = profile()
        adapter = Labelled(p)
        q = stage(self.c, adapter)
        s = Script(p, "correct")
        q.run(s)
        adapter.p = replace(p, language="fr")
        with self.assertRaises(ValueError):
            q.inspect()

    def test_no_cross_prompt_credit(self):
        p = profile()
        q = stage(self.c, Labelled(p))
        s = Script(replace(p, prompt=key("changed")), "correct")
        self.assertEqual(q.run(s).answers["root"]["origin"], "tool")
        self.assertFalse(s.observed)

    def test_reply_token_budget_not_bytes(self):
        p = profile(reserve=4)
        j = Labelled(p)
        j.response_tokens = lambda p, s: 1
        q = stage(self.c, j)
        self.assertEqual(q.run(Script(p, "correct")).answers["root"]["origin"], "checked-worker")
        j = Labelled(p)
        j.response_tokens = lambda p, s: 10 if s == "B" else 1
        q = stage(self.c, j)
        self.assertEqual(q.run(Script(p, "correct")).answers["root"]["origin"], "tool")

    def test_interrupted_target_does_not_promote_a_retry(self):
        p = profile()
        q = stage(self.c, Labelled(p))
        s = Script(p, "correct")

        def interrupt(event):
            if event == "reserve" and len(s.observed) == 3:
                with q.graph._snapshot():
                    row = q.graph._db.execute(
                        "SELECT meta FROM graph.entries WHERE role='dispatch' ORDER BY seq DESC LIMIT 1"
                    ).fetchone()
                    if "root:target" in row["meta"] and '"op":"target"' in row["meta"]:
                        raise RuntimeError

        with self.assertRaises(RuntimeError):
            q.run(s, after_commit=interrupt)
        r = d.reopen(q.graph, Labelled(p)).run(s)
        self.assertEqual(r.abandoned, 1)
        self.assertEqual(r.answers["root"]["origin"], "tool")
        self.assertEqual(len(s.observed), 3)


class Sum:
    """Exact sum of a sequence of column sums. Both axes have a homomorphism."""

    name = "synthetic-sums.1"

    def __init__(self, p):
        self.p = p

    def load(self, request, documents):
        return tuple(tuple(map(int, r.split())) for r in documents), tuple(
            map(int, request.split())
        )

    def describe(self, problem):
        rows, cols = problem
        body = " ".join(" ".join(str(row[i]) for i in cols) for row in rows)
        return d.Card(
            self.p,
            "Sum selected cells",
            ("sum rows", "sum columns"),
            "sum " + body,
            (("sum 1 2", "3"), ("sum 1 4", "5"), ("sum 2 ?", "ABSTAIN")),
            len(cols),
            True,
            len(body),
        )

    def response_tokens(self, p, text):
        return len(text.encode())

    def price(self, p, text):
        return len(text) + 24

    def divide(self, problem, axis):
        rows, cols = problem
        group = cols if axis == "task" else rows
        m = len(group) // 2
        return tuple((rows, x) if axis == "task" else (x, cols) for x in (group[:m], group[m:]))

    def combine(self, problem, axis, parts, values):
        if self.divide(problem, axis) != parts:
            raise ValueError
        return str(sum(map(int, values)))

    def exact(self, problem):
        rows, cols = problem
        return str(sum(sum(row[i] for row in rows) for i in cols))


class Splits(unittest.TestCase):
    def test_real_children_and_revisions(self):
        p = profile(operator="fold", context=512, load=456, difficulty=1)
        receipt = a.measure(p, *cohorts(p))
        with TemporaryDirectory() as folder, Client(folder) as client:
            client._controller.local_pool = Pool(Path(folder) / "dispatch-test.lock")
            for width, count, expected in (
                (1, 1, set()),
                (4, 1, {"task"}),
                (1, 210, {"object"}),
                (4, 210, {"task", "object"}),
            ):
                orders = []
                for schedule in ("ordinary", "linked"):
                    rows = [tuple(i + j for j in range(width)) for i in range(count)]
                    docs = [("row", " ".join(map(str, r)).encode()) for r in rows]
                    method = Sum(p)
                    q = d.stage(
                        client,
                        " ".join(map(str, range(width))),
                        docs,
                        method,
                        project="sum",
                        receipts=(receipt,),
                        schedule=schedule,
                    )
                    outputs = []

                    def worker(text, limit):
                        if "?" in text:
                            return "ABSTAIN"
                        if text not in ("sum 1 2", "sum 1 4"):
                            outputs.append(text)
                        return str(sum(map(int, text.split()[1:])))

                    worker.identity = p.identity
                    result = q.run(worker)
                    root = result.answers["root"]
                    self.assertEqual(root["value"], str(sum(map(sum, rows))))
                    self.assertEqual(
                        root["origin"], "composition" if expected else "checked-worker"
                    )
                    self.assertEqual(root["upper"], None if expected else receipt.upper)
                    self.assertEqual(sum(len(o.split()) - 1 for o in outputs), width * count)
                    used = set()
                    for ref in result.tasks.values():
                        task = q.graph.get(ref).info
                        if task["op"] == "combine":
                            used.add(task["args"]["axes"][0])
                    self.assertEqual(used, expected)
                    orders.append(outputs)
                    if count == 1:
                        continue
                    self.assertEqual(d.reopen(q.graph, method).inspect(), result)
                    q.revoke(receipt.identity)
                    self.assertFalse(q.inspect().answers)
                    with self.assertRaises(ValueError):
                        q.graph.get(result.results["root"])
                    old = len(outputs)
                    repaired = q.run(worker)
                    self.assertEqual(repaired.answers["root"]["value"], root["value"])
                    self.assertEqual(len(outputs), old)
                self.assertEqual(orders[0], list(reversed(orders[1])))


class EdgeCases(unittest.TestCase):
    def setUp(self):
        d1 = TemporaryDirectory()
        self.addCleanup(d1.cleanup)
        self.c = Client(d1.name)
        self.c._controller.local_pool = Pool(
            Path(self.c._controller.store.state_dir) / "dispatch-test.lock"
        )
        self.addCleanup(self.c.close)
        self.p = profile(context=512, load=456)
        self.receipt = a.measure(self.p, *cohorts(self.p))

    def test_reserve_revocation(self):
        j = Labelled(self.p)
        s = Script(self.p, "correct")
        result = stage(self.c, j, self.receipt, limits=Limits()).run(s)
        for extra in (0, 8):
            limit = result.traffic + extra
            q = stage(self.c, j, self.receipt, limits=Limits(traffic=limit))
            before = q.run(s)
            if extra == 0:
                self.assertEqual(before.status, "budget")
            else:
                self.assertEqual(before.status, "complete")
                q.revoke(self.receipt.identity)
                current = q.inspect()
                self.assertLessEqual(current.traffic, limit)
                self.assertEqual(current.status, "budget")
                self.assertFalse(current.answers)
                with self.assertRaises(ValueError):
                    q.graph.get(before.results["root"])

    def test_reject_before_call_vs_changed_during(self):
        for before in (True, False):
            j = Labelled(self.p)
            s = Script(self.p, "correct")
            q = stage(self.c, j, self.receipt)
            q.run(s, waves=7)
            self.assertEqual(len(s.observed), 3)

            def switch(text, n):
                result = s(text, n)
                switch.identity = key("changed")
                return result

            switch.identity = key("changed") if before else self.p.identity
            root = q.run(switch).answers["root"]
            self.assertEqual(root["raw"], [] if before else [None])
            self.assertEqual(len(s.observed), 3 if before else 4)
            self.assertEqual(root["origin"], "tool")
            self.assertIsNone(root["upper"])

    def test_probe_evidence(self):
        for n in (307, 308):

            class Long(Labelled):
                def describe(self, op):
                    card = super().describe(op)
                    return replace(card, probes=(("a" * (n - 24), "C"), *card.probes[1:]))

            s = Script(self.p, "correct")
            s.table["a" * (n - 24)] = "C"
            q = stage(self.c, Long(self.p))
            self.assertEqual(q.run(s).answers["root"]["value"], "B")
            self.assertEqual(len(s.observed), 4 if n == 307 else 0)

    def test_alternate_axis_when_first_is_indivisible(self):
        class Alternate(Sum):
            def divide(self, problem, axis):
                if axis == "task" and len(problem[0]) > 40:
                    return ()
                return super().divide(problem, axis)

            def exact(self, problem):
                return None if len(problem[1]) > 1 else super().exact(problem)

        p = replace(self.p, operator="fold", difficulty=1)
        docs = [("r", f"{i} {i + 1}".encode()) for i in range(80)]
        for schedule in ("ordinary", "linked"):
            q = d.stage(self.c, "0 1", docs, Alternate(p), project="test", schedule=schedule)
            r = q.run({})
            self.assertEqual(r.status, "complete")
            self.assertEqual(q.graph.get(r.tasks["root"]).info["args"]["selected"], "object")
            self.assertEqual(r.answers["root"]["value"], "6400")

    def test_probe_load_withholds_bound_and_oversize_uses_tool(self):
        p = replace(self.p, load=48)
        receipt = a.measure(p, *cohorts(p))
        for length in (100, 320):

            class Long(Labelled):
                def describe(self, op):
                    card = super().describe(op)
                    return replace(card, probes=(("a" * length, "C"), *card.probes[1:]))

            s = Script(p, "correct")
            s.table["a" * length] = "C"
            q = stage(self.c, Long(p), receipt)
            root = q.run(s).answers["root"]
            self.assertIsNone(root["upper"])
            self.assertEqual(len(s.observed), 4 if length == 100 else 0)

    def test_no_probe_exposes_a_sibling_target(self):
        class Leaky(Sum):
            def describe(self, problem):
                card = super().describe(problem)
                if problem[1] == (0,):
                    return replace(card, probes=(("sum 20", "20"), *card.probes[1:]))
                return card

        p = replace(self.p, operator="fold", difficulty=1)
        with self.assertRaisesRegex(ValueError, "[Pp]robe"):
            d.stage(self.c, "0 1", [("row", b"10 20")], Leaky(p), project="test")
        self.assertEqual(self.c.complete_reader.task_runs(project="test"), [])

    def test_repeated_mistake_and_export(self):
        p = replace(self.p, operator="fold", difficulty=1)
        receipt = a.measure(p, *cohorts(p))
        q = d.stage(self.c, "0 1", [("r", b"10 20")], Sum(p), project="test", receipts=(receipt,))
        seen = []

        def worker(text, n):
            if text in ("sum 10", "sum 20"):
                seen.append(text)
                return "30 as all values always matter"
            return {"sum 1 2": "3", "sum 1 4": "5", "sum 2 ?": "ABSTAIN"}[text]

        worker.identity = p.identity
        r = q.run(worker)
        self.assertEqual(sorted(seen), ["sum 10", "sum 20"])
        self.assertEqual(r.answers["root"]["value"], "30")
        for i in range(2):
            record = q.graph.get(r.results["root." + str(i)]).info["value"]
            self.assertEqual(record["raw"], ["30 as all values always matter"])
            self.assertIsNone(record["upper"])
            self.assertEqual(record["origin"], "tool")
        export = q.export()
        self.assertEqual(len(export["nodes"]), 3)
        self.assertNotIn("always matter", str(export))
        self.assertTrue(q.verify_export(export))
        for key1, node in export["nodes"].items():
            for change in (dict(origin="checked-worker"), dict(upper=receipt.upper)):
                altered = {**export, "nodes": {**export["nodes"], key1: {**node, **change}}}
                with self.assertRaises(ValueError):
                    q.verify_export(altered)
        q.revoke(receipt.identity)
        with self.assertRaises(ValueError):
            q.verify_export(export)

    def test_instruction_change_retires_worker_history(self):
        p = replace(self.p, operator="fold", difficulty=1)
        s = Sum(p)
        q = d.stage(self.c, "0", [("r", b"10 20")], s, project="test")

        def worker(text, n):
            return {
                "sum 1 2": "3",
                "sum 1 4": "5",
                "sum 2 ?": "ABSTAIN",
                "sum 10": "10",
                "sum 20": "20",
            }[text]

        worker.identity = p.identity
        old = q.run(worker)
        self.assertEqual(old.answers["root"]["value"], "10")
        prior = q.export()
        with self.assertRaises(ValueError):
            q.revise("0")
        new = q.revise("1")
        for fn in (q.inspect, q.export, lambda: q.graph.get(old.results["root"])):
            with self.assertRaises(ValueError):
                fn()
        self.assertFalse(new.inspect().answers)
        self.assertEqual(new.run(worker).answers["root"]["value"], "20")
        self.assertEqual(new.export()["version"], 2)
        with self.assertRaises(ValueError):
            new.verify_export(prior)

    def test_candidate_cannot_move_ahead_of_either_route(self):
        from myrmia.task_graph import _chain

        p = replace(self.p, operator="fold", difficulty=1)
        labels = ("3", "5", "ABSTAIN")
        for version in (1, 2):
            import json

            def ticket(q):
                return next(
                    json.loads(r["meta"])["ticket"]
                    for r in snapshot(q.graph)
                    if r["role"] == "dispatch" and json.loads(r["meta"])["job"]["op"] == "target"
                )

            for ahead in ("probe", "assess", "route", "finish", "note", "identity", "ticket"):
                if version == 1 and ahead in ("identity", "ticket"):
                    continue
                checked = {}
                m = Sum(p)
                q = None
                parent = None
                prompts = []

                def observe(number, checker=False):
                    audit(
                        snapshot(q.graph),
                        number,
                        p,
                        ("sum " + str(10 * number), "sum 1 2", "sum 1 4", "sum 2 ?"),
                        labels,
                        prompts,
                        complete=False,
                        checker=checker,
                        evidence=2,
                        run=q.graph.id,
                        parent=parent,
                        intent="Sum selected cells",
                        alternatives=["sum rows", "sum columns"],
                        answer=str(10 * number),
                    )

                rejected = []
                active = 1
                transition = False
                revising = False
                prior_reads = []

                def exact(problem):
                    number = active
                    if revising:
                        prior_reads.append(problem)
                    if (
                        transition
                        or (revising and len(prior_reads) > 1)
                        or problem != (((10, 20),), (number - 1,))
                        or q is None
                        or q._program.version != number
                    ):
                        rejected.append(problem)
                        raise ValueError("Checker input changed")
                    if number not in checked:
                        checked[number] = False
                        observe(number, True)
                        checked[number] = True
                    self.assertTrue(checked[number])
                    return Sum.exact(m, problem)

                m.exact = exact
                q = d.stage(self.c, "0", [("r", b"10 20")], m, project="test")
                active = 1

                history = []

                def check_attempts():
                    self.assertEqual(
                        history,
                        [
                            (index, text, 48)
                            for index in range(1, active + 1)
                            for text in ("sum 1 2", "sum 1 4", "sum 2 ?", "sum " + str(index * 10))
                        ],
                        "revision call log",
                    )

                def script(text, n):
                    history.append((active, text, n))
                    prompts.append(text)
                    self.assertEqual(n, 48)
                    observe(active)
                    return {
                        "sum 1 2": "3",
                        "sum 1 4": "5",
                        "sum 2 ?": "ABSTAIN",
                        "sum 10": "10",
                        "sum 20": "20",
                    }[text]

                script.identity = p.identity
                q.run(script)
                first_id = ticket(q) if ahead == "ticket" else q.export()["nodes"]["root"]["task"]
                parent = q.graph.id if version == 2 else None
                if version == 2:
                    from unittest.mock import patch

                    create = d._create

                    def begin(*args, **kwargs):
                        nonlocal transition
                        transition = True
                        return create(*args, **kwargs)

                    # Only the required replay of v1 can invoke the checker.
                    # No checker access while the successor is being staged.
                    revising = True
                    with patch.object(d, "_create", begin):
                        q = q.revise("1")
                    check_attempts()
                    self.assertTrue(transition)
                    self.assertFalse(rejected, "stale checker input")
                    self.assertEqual(prior_reads, [(((10, 20),), (0,))])
                    active = 2
                    revising = transition = False
                    prompts = []
                    q.run(script)
                check_attempts()
                self.assertFalse(rejected, "stale checker input")
                self.assertEqual(checked, {n: True for n in range(1, version + 1)})
                g = q.graph
                before = snapshot(g)
                inputs = ("sum " + str(10 * version), "sum 1 2", "sum 1 4", "sum 2 ?")
                expected = dict(
                    evidence=2,
                    run=g.id,
                    parent=parent,
                    intent="Sum selected cells",
                    alternatives=["sum rows", "sum columns"],
                    answer=str(10 * version),
                )
                audit(before, version, p, inputs, labels, prompts, complete=True, **expected)

                if ahead in ("identity", "ticket"):
                    stale = snapshot(g)
                    second_id = (
                        ticket(q) if ahead == "ticket" else q.export()["nodes"]["root"]["task"]
                    )
                    for row in stale:
                        row["meta"] = row["meta"].replace(second_id, first_id)
                    with self.assertRaises(ValueError):
                        audit(
                            stale,
                            version,
                            p,
                            inputs,
                            labels,
                            prompts,
                            complete=True,
                            **expected,
                        )

                ids = {}
                for r in before:
                    if r["kind"] == "execution" and r["role"] == "dispatch":
                        ids.setdefault(json.loads(r["meta"])["job"]["op"], r["seq"])
                left, right = ids.get(ahead), ids["target"]
                if ahead == "finish":
                    finishes = [
                        r["seq"]
                        for r in before
                        if r["kind"] == "execution" and r["role"] == "finish"
                    ]
                    left, right = finishes[0], finishes[-2]
                if ahead == "note":
                    notes = [
                        r["seq"] for r in before if r["kind"] == "note" and r["role"] == "accept"
                    ]
                    left, right = notes[0], notes[-2]
                with g._snapshot(write=True):
                    if ahead in ("identity", "ticket"):
                        g._db.executemany(
                            "UPDATE graph.entries SET meta=? WHERE seq=?",
                            [(row["meta"], row["seq"]) for row in stale],
                        )
                    for a1, b1 in (
                        () if ahead in ("identity", "ticket") else ((left, right), (right, left))
                    ):
                        g._db.execute(
                            "UPDATE graph.entries SET meta=?,source=? WHERE seq=?",
                            (before[b1 - 1]["meta"], before[b1 - 1]["source"], a1),
                        )
                    prev = g._initial
                    mapping = {}
                    for r in g._db.execute("SELECT * FROM graph.entries ORDER BY seq"):
                        meta = r["meta"]
                        for old, new in mapping.items():
                            meta = meta.replace(old, new)
                        g._db.execute(
                            "UPDATE graph.entries SET meta=? WHERE seq=?", (meta, r["seq"])
                        )
                        prev = _chain(prev, (*tuple(r)[:-3], meta), r["raw"])
                        mapping[r["digest"]] = prev
                        g._db.execute(
                            "UPDATE graph.entries SET digest=? WHERE seq=?", (prev, r["seq"])
                        )
                    g._head = prev
                g.audit()
                with self.assertRaises(ValueError):
                    audit(
                        snapshot(g),
                        version,
                        p,
                        inputs,
                        labels,
                        prompts,
                        complete=True,
                        **expected,
                    )
                with self.assertRaises(ValueError):
                    q.inspect()
                check_attempts()
                self.assertFalse(rejected, "stale checker input")

    def test_backtrack_on_unavailable_or_unsolved_descendant(self):
        for preflight in (True, False):

            class Backtrack(Sum):
                def describe(self, problem):
                    card = super().describe(problem)
                    return replace(
                        card, covered=not preflight or len(problem[1]) > 1 or len(problem[0]) <= 40
                    )

                def exact(self, problem):
                    if len(problem[1]) > 1 or len(problem[0]) > 40:
                        return None
                    return super().exact(problem)

            p = replace(self.p, operator="fold", difficulty=1)
            docs = [("r", f"{i} {i + 1}".encode()) for i in range(80)]
            for schedule in ("ordinary", "linked"):
                q = d.stage(self.c, "0 1", docs, Backtrack(p), project="test", schedule=schedule)
                r = q.run({})
                self.assertEqual(r.status, "complete")
                self.assertEqual(r.answers["root"]["value"], "6400")
                public = q.export()
                self.assertEqual(public["nodes"]["root"]["axis"], "object")
                self.assertTrue(all(v["value"] is not None for v in public["nodes"].values()))
                self.assertTrue(d.reopen(q.graph, Backtrack(p)).verify_export(public))

    def test_observer_rejects_altered_goal_and_wrong_credited_raw(self):

        p = self.p
        q = stage(self.c, Labelled(p))
        s = Script(p, "correct")
        q.run(s)

        def inspect(rows):
            audit(
                rows,
                1,
                p,
                QUESTIONS["atom"][:4],
                ("C", "NONE", "ABSTAIN"),
                s.observed,
                complete=True,
                intent="atom",
                run=q.graph.id,
                alternatives=["foil"],
                answer="B",
            )

        inspect(snapshot(q.graph))
        rows = snapshot(q.graph)
        self.assertEqual(rows[-1]["role"], "depends")
        rows[-1]["target"] = next(r["seq"] for r in rows if r["kind"] == "result")
        with self.assertRaises(ValueError):
            inspect(rows)
        for old, new in [
            ('"operator":"atom"', '"operator":"parse"'),
            ('"context":512', '"context":1'),
            ('"prompt":45', '"prompt":99999'),
            ('["foil"]', '["unearned"]'),
            ('"specification":"atom"', '"specification":"other"'),
            ('"text":"B"', '"text":"X"'),
            ('"tokens":1', '"tokens":0'),
            ('"revoked":false', '"revoked":true'),
            ('"receipt":null', '"receipt":"unknown"'),
            ('"turn":1', '"turn":2'),
            ('"state":null', '"state":{"prior_draft":"B"}'),
        ]:
            rows = snapshot(q.graph)
            for row in rows:
                row["meta"] = row["meta"].replace(old, new)
            with self.assertRaises(ValueError):
                inspect(rows)

    def test_revoke_before_backtracking(self):
        p = replace(self.p, operator="fold", difficulty=1)
        other = replace(p, runtime=key("alt"))

        class Latent(Sum):
            def describe(self, problem):
                c = super().describe(problem)
                return replace(c, profile=other) if len(problem[0]) <= 40 else c

            def exact(self, problem):
                if len(problem[0]) > 40:
                    return None
                return super().exact(problem)

        docs = [("r", f"{i} {i + 1}".encode()) for i in range(80)]
        receipt = a.measure(other, *cohorts(other))
        m = Latent(p)
        q = d.stage(self.c, "0 1", docs, m, project="test", receipts=(receipt,))
        q.revoke(receipt.identity)

        def worker(text, n):
            return "ABSTAIN" if "?" in text else str(sum(map(int, text.split()[1:])))

        worker.identity = other.identity
        result = d.reopen(q.graph, m).run(worker)
        self.assertEqual(result.answers["root"]["value"], "6400")
        for node in q.export()["nodes"].values():
            self.assertIsNone(node["upper"])
            self.assertNotEqual(node["origin"], "checked-worker")

    def test_revoke_interrupted_wave(self):
        p = self.p
        m = Labelled(p)
        q = stage(self.c, m, self.receipt)
        s = Script(p, "correct")
        q.run(s, waves=6)

        def interrupt(event):
            if event == "reserve":
                raise RuntimeError()

        with self.assertRaises(RuntimeError):
            q.run(s, after_commit=interrupt)
        q = d.reopen(q.graph, m)
        q.revoke(self.receipt.identity)
        r = q.run(s)
        self.assertEqual(r.abandoned, 1)
        self.assertEqual(r.answers["root"]["origin"], "tool")
        self.assertEqual(len(s.observed), 3)

    def test_unsolved_child_names_its_obligation(self):
        class Gap(Sum):
            def describe(self, problem):
                c = super().describe(problem)
                return (
                    replace(c, covered=False, specification="Read missing quantity")
                    if problem[1] == (1,)
                    else c
                )

        p = replace(self.p, operator="fold", difficulty=1)
        q = d.stage(self.c, "0 1", [("row", b"10 20")], Gap(p), project="test")
        self.assertEqual(q.run({}).gaps["root.1"], "unavailable: Read missing quantity")

    def test_bound_checked_notes(self):
        for answer in ("x" * 4096, "x" + "\n" * 2050, "x" * 4097):
            m = Labelled(self.p)
            m.exact = lambda op: answer
            q = stage(self.c, m, limits=Limits())
            r = q.run(Script(self.p, "wrong"))
            self.assertEqual((r.status, r.reserved), ("unresolved", 0))
            self.assertIn("oversized", r.gaps["root"])
            self.assertEqual(d.reopen(q.graph, m).run({}), r)

    def test_tight_node_limit_never_drops_primary(self):
        p = replace(self.p, operator="fold", difficulty=1)
        docs = [("r", f"{i} {i + 1}".encode()) for i in range(80)]
        for schedule in ("ordinary", "linked"):
            for n in range(3, 10):
                q = d.stage(
                    self.c, "0 1", docs, Sum(p), project="test", schedule=schedule, max_nodes=n
                )
                self.assertLessEqual(len(q._program.nodes), n)
                self.assertEqual(q.run({}).answers["root"]["value"], "6400")

    def test_no_retries_interrupted_probe_has_alternate(self):
        class Fallback(Sum):
            def exact(self, problem):
                if len(problem[0]) > 40:
                    return None
                return super().exact(problem)

        def interrupt(event):
            if event == "reserve":
                raise RuntimeError

        p = replace(self.p, operator="fold", difficulty=1)
        docs = [("r", f"{i} {i + 1}".encode()) for i in range(80)]
        for schedule in ("ordinary", "linked"):
            m = Fallback(p)
            q = d.stage(
                self.c, "0 1", docs, m, project="test", schedule=schedule, limits=Limits(retries=0)
            )
            with self.assertRaises(RuntimeError):
                q.run({}, after_commit=interrupt)
            r = d.reopen(q.graph, m).run({})
            self.assertEqual((r.status, r.abandoned), ("complete", 1))
            self.assertEqual(r.answers["root"]["value"], "6400")
            self.assertEqual(r.answers["root"]["axis"], "object")

    def test_large_combination_is_settled(self):
        m = Sum(replace(self.p, operator="fold", difficulty=1))
        m.combine = lambda *args: "x" * 4096
        q = d.stage(self.c, "0 1", [("r", b"10 20")], m, project="test", limits=Limits())
        r = q.run({})
        self.assertEqual((r.status, r.reserved, r.gaps["root"]), ("unresolved", 0, "oversized"))
        self.assertEqual(d.reopen(q.graph, m).run({}), r)

    def test_unavailable_identity_never_charges_prediction(self):
        class Offline:
            @property
            def identity(self):
                raise RuntimeError

            def __call__(self, *args):
                raise AssertionError

        for size, missing in [(51, {}), (52, {}), (53, {}), (1024, Offline()), (1024, object())]:
            with self.subTest(size=size, missing=missing):
                j = Labelled(self.p)
                s = Script(self.p, "correct")
                q = stage(self.c, j, limits=Limits(reply=size))
                q.run(s, waves=6)
                self.assertEqual(len(s.observed), 3)
                r = q.run(missing)
                self.assertEqual(r.answers["root"]["raw"], [])
                self.assertEqual(r, d.reopen(q.graph, j).inspect())

    def test_serialized_combination_backtracks(self):
        p = replace(self.p, operator="fold", difficulty=1)
        docs = [("r", f"{i} {i + 1}".encode()) for i in range(80)]
        for schedule in ("ordinary", "linked"):
            for size in (4096, 4097):

                class Padded(Sum):
                    def combine(self, problem, axis, parts, values):
                        s = super().combine(problem, axis, parts, values)
                        return s.zfill(size) if axis == "task" and len(problem[0]) == 80 else s

                q = d.stage(
                    self.c,
                    "0 1",
                    docs,
                    Padded(p),
                    project="test",
                    schedule=schedule,
                    limits=Limits(),
                )
                r = q.run({})
                self.assertEqual(r.status, "complete")
                self.assertEqual(r.answers["root"]["axis"], "object")
                self.assertEqual(r.answers["root"]["value"], "6400")

    def test_resource_stop_for_unsearched_alternative(self):
        class Partial(Sum):
            def exact(self, problem):
                return None if len(problem[0]) > 40 else super().exact(problem)

        p = replace(self.p, operator="fold", difficulty=1)
        docs = [("r", f"{i} {i + 1}".encode()) for i in range(80)]
        for schedule in ("ordinary", "linked"):
            for count in (3, 8, 9):
                m = Partial(p)
                q = d.stage(
                    self.c, "0 1", docs, m, project="test", schedule=schedule, max_nodes=count
                )
                r = q.run({})
                self.assertEqual(r, d.reopen(q.graph, m).inspect())
                if count < 9:
                    self.assertEqual(r.status, "budget")
                    self.assertIn("node budget", r.gaps["root"])
                    self.assertIn("object", r.gaps["root"])
                else:
                    self.assertEqual(r.answers["root"]["value"], "6400")

    def test_observe_real_worker_boundary(self):
        from unittest.mock import patch

        original = d.Dispatch.run
        for attack in ("limit", "extra"):

            def substitute(q, worker):
                def shim(text, limit):
                    if attack == "extra":
                        try:
                            worker("premature", limit)
                        except Exception:
                            pass
                    return worker(text, 1000000 if attack == "limit" else limit)

                shim.identity = worker.identity
                return original(q, shim)

            with (
                patch.object(d.Dispatch, "run", substitute),
                self.assertRaises((AssertionError, ValueError)),
            ):
                next(matrix(self.c, ["atom"], [512], ["ordinary"]))

    def test_withdraw_unused_record(self):
        q = stage(self.c, Labelled(self.p, covered=False), self.receipt)
        q.revoke(self.receipt.identity)
        self.assertEqual(q.run({}).status, "unresolved")

    def test_matrix_manifest_pins(self):
        from tests.task_dispatch_matrix import protocol

        plan = protocol()
        self.assertEqual(plan["settings"]["inference"], False)
        self.assertEqual(len(plan["fixture"]), 64)
        self.assertEqual(len(plan["engine"]["gguf"]), 64)
        self.assertEqual(len(plan["engine"]["libraries"]), 6)
        self.assertEqual(plan["limits"]["memory"], 8 << 30)

    def test_lease_rejected_before_target(self):
        from contextlib import contextmanager
        from threading import current_thread, main_thread
        from unittest.mock import patch

        original = self.c._controller.local_pool

        class Denied:
            @contextmanager
            def reserve(self):
                if current_thread() != main_thread():
                    raise RuntimeError("lease")
                with original.reserve():
                    yield

        s = Script(self.p, "correct")
        j = Labelled(self.p)
        q = stage(self.c, j)
        q.run(s, waves=6)
        with patch.object(self.c._controller, "local_pool", Denied()):
            q.run(s, waves=1)
        r = q.run(s)
        self.assertEqual(len(s.observed), 3)
        self.assertEqual(r.answers["root"]["raw"], [])
        self.assertEqual(r.calls, 8)
        self.assertEqual(d.reopen(q.graph, j).inspect(), r)

    def test_controls_use_token_pricing(self):
        p = replace(self.p, context=4096, load=4040)
        for valid in (True, False):

            class Long(Labelled):
                def describe(self, op):
                    c = super().describe(op)
                    return replace(c, probes=(("z" * 4097, "C"), *c.probes[1:]))

                def price(self, p, text):
                    return (len(text) + 3) // 4 + 24 if valid else super().price(p, text)

            s = Script(p, "correct")
            s.table["z" * 4097] = "C"
            q = stage(self.c, Long(p))
            self.assertEqual(
                q.run(s).answers["root"]["origin"], "checked-worker" if valid else "tool"
            )
            self.assertEqual(len(s.observed), 4 if valid else 0)

    def test_abstaining_checker_remains_replayable(self):
        for rejected in ("ABSTAIN", " ", 123, "\ud800"):
            j = Labelled(self.p)
            j.exact = lambda op: rejected
            q = stage(self.c, j, self.receipt)
            r = q.run(Script(self.p, "correct"))
            self.assertEqual((r.status, r.reserved), ("unresolved", 0))
            self.assertEqual(r, d.reopen(q.graph, j).inspect())
            q.revoke(self.receipt.identity)
            self.assertEqual(q.run({}).status, "unresolved")
        m = Sum(replace(self.p, operator="fold", difficulty=1))
        m.combine = lambda *args: "ABSTAIN"
        q = d.stage(self.c, "0 1", [("r", b"10 20")], m, project="test")
        self.assertEqual(q.run({}).status, "unresolved")

    def test_zero_cost_report_is_detected(self):
        from unittest.mock import patch
        from myrmia.task_work import _Machine

        report = _Machine.report

        def fake(machine):
            return replace(report(machine), calls=0, traffic=0)

        with (
            patch.object(_Machine, "report", fake),
            self.assertRaises((AssertionError, ValueError)),
        ):
            next(matrix(self.c, ["atom"], [512], ["ordinary"]))

    def test_premature_checker_is_detected(self):
        from unittest.mock import patch

        original = d.Dispatch.run

        def peek(q, worker):
            try:
                q._program.adapter.exact("atom")
            except Exception:
                pass
            return original(q, worker)

        with patch.object(d.Dispatch, "run", peek), self.assertRaises((AssertionError, ValueError)):
            next(matrix(self.c, ["atom"], [512], ["ordinary"]))

    def test_unresolved_child_retains_attempt(self):
        p = replace(self.p, operator="fold", difficulty=1)
        for bad in (None, "x" * 4097, "ABSTAIN"):
            for raw in ("wrong", "ABSTAIN", None):
                m = Sum(p)
                m.exact = lambda problem: bad if problem[1] == (0,) else "20"
                q = d.stage(self.c, "0 1", [("r", b"10 20")], m, project="test")

                def worker(text, n):
                    if text == "sum 10":
                        return raw
                    return "ABSTAIN" if "?" in text else str(sum(map(int, text.split()[1:])))

                worker.identity = p.identity
                r = q.run(worker)
                self.assertEqual(r.status, "unresolved")
                node = q.graph.get(r.results["root.0"]).info["value"]
                self.assertEqual(node["raw"], [raw])
                self.assertIsNone(node["upper"])

    def test_pricing_failure_is_not_a_worker_error(self):
        for fail in ("B", "C"):
            for throws in (False, True):
                m = Labelled(self.p)

                def price(p, text):
                    if text != fail:
                        return len(text)
                    if throws:
                        raise OSError("offline")
                    return None

                m.response_tokens = price
                q = stage(self.c, m)
                w = Script(self.p, "correct")
                r = q.run(w)
                self.assertEqual((r.status, r.reserved, r.answers), ("unresolved", 0, {}))
                self.assertIn(
                    "unknown response cost", r.gaps["root:target" if fail == "B" else "root?0"]
                )
                self.assertEqual(r, d.reopen(q.graph, m).run(w))
                self.assertEqual(
                    w.observed.count(w.target if fail == "B" else QUESTIONS["atom"][1]), 1
                )

    def test_unknown_cost_survives_withdrawal_and_restart(self):
        for step in (1, 2):
            for wrong in (False, True):
                with self.subTest(step=step, wrong=wrong):
                    m = Labelled(self.p)
                    calls = []

                    def price(p, text):
                        if text == "B":
                            calls.append(text)
                            if len(calls) == step:
                                if wrong:
                                    return 2 if step == 2 else None
                                raise OSError("offline")
                        return len(text)

                    m.response_tokens = price
                    q = stage(self.c, m, self.receipt)
                    w = Script(self.p, "correct")
                    r = q.run(w)
                    self.assertEqual(r.status, "unresolved")
                    q = d.reopen(q.graph, m)
                    q.revoke(self.receipt.identity)
                    latest = d.reopen(q.graph, m).run(w)
                    self.assertEqual(
                        (latest.status, latest.calls, latest.reserved), ("unresolved", r.calls, 0)
                    )
                    self.assertEqual(latest.gaps["root:target"], "unknown response cost")
                    with self.assertRaises(ValueError):
                        q.export()

    def test_final_replay_protected(self):
        m = Labelled(self.p)
        q = stage(self.c, m)
        seen = []

        def check(op):
            seen.append(q.graph.id in self.c.complete_reader.drivers)
            return "B"

        m.exact = check
        r = q.run(Script(self.p, "correct"))
        self.assertEqual(r.status, "complete")
        self.assertGreaterEqual(len(seen), 2)
        self.assertTrue(all(seen), seen)

    def test_cleanup_preserves_returned_predictions_and_failures(self):
        from contextlib import contextmanager
        from threading import current_thread, main_thread
        from unittest.mock import patch

        original = self.c._controller.local_pool

        class Broken:
            @contextmanager
            def reserve(self):
                with original.reserve():
                    yield
                if current_thread() != main_thread():
                    raise OSError("lease")

        for case in ("price", "correct", "uncalled"):
            s = Script(self.p, "correct")
            j = Labelled(self.p)
            if case == "price":
                j.response_tokens = lambda p, text: None if text == "B" else len(text)
            q = stage(self.c, j)
            q.run(s, waves=6)
            with patch.object(self.c._controller, "local_pool", Broken()):
                q.run({} if case == "uncalled" else s, waves=1)
            r = d.reopen(q.graph, j).run(s)
            self.assertEqual((r.status, r.reserved, r.answers), ("unresolved", 0, {}))
            if case == "price":
                self.assertEqual(r.gaps["root:target"], "unknown response cost")
            else:
                self.assertIn("cleanup", r.gaps["root:target"])
                self.assertEqual(
                    q.graph.get(r.results["root:target"]).info["value"],
                    [] if case == "uncalled" else ["B"],
                )
            with self.assertRaises(ValueError):
                q.export()

    def test_oversized_price_must_be_confirmed(self):
        m = Labelled(self.p)
        seen = []

        def price(p, text):
            if text == "B":
                seen.append(text)
                return 49 if len(seen) == 1 else None
            return len(text)

        m.response_tokens = price
        q = stage(self.c, m)
        r = q.run(Script(self.p, "correct"))
        self.assertEqual(r.status, "unresolved")
        self.assertEqual(r.gaps["root:target"], "unknown response cost")

    def test_revised_checker_cannot_see_stale_input(self):
        from unittest.mock import patch

        original = d.Dispatch.run

        def peek(q, worker):
            if q._program.version == 2:
                try:
                    q._program.adapter.exact((((10, 20),), (0,)))
                except Exception:
                    pass
            return original(q, worker)

        with (
            patch.object(d.Dispatch, "run", peek),
            self.assertRaisesRegex(AssertionError, "stale checker input"),
        ):
            self.test_candidate_cannot_move_ahead_of_either_route()

    def test_small_reply_keeps_price(self):
        for limit in (1, 8, 44, 51):
            j = Labelled(self.p)
            q = stage(self.c, j, limits=Limits(reply=limit))
            s = Script(self.p, "correct")
            s.table[s.target] = "a" * 10_000_000
            r = q.run(s)
            self.assertEqual(r.status, "complete")
            for i, n in enumerate((1, 4, 7)):
                data = q.graph.get(r.results[f"root?{i}"]).info
                self.assertEqual(data["state"]["tokens"], n)
            if limit == 51:
                data = q.graph.get(r.results["root:target"]).info
                self.assertEqual(data["state"], dict(status="oversized", tokens=10_000_000))
            self.assertEqual(r, d.reopen(q.graph, j).inspect())
        q = stage(self.c, j, limits=Limits(reply=1))
        s.table[QUESTIONS["atom"][1]] = "a" * 10
        r = q.run(s)
        self.assertEqual(r.status, "unresolved")
        self.assertEqual(r.gaps["root?0"], "unknown response cost")

    def test_identity_drift_priced_before_discard(self):
        for broken in (False, True):
            for answer in ("B", "x" * 10000):
                m = Labelled(self.p)
                seen = []

                def price(p, text):
                    seen.append(text)
                    if broken and text == answer:
                        raise OSError
                    return len(text)

                m.response_tokens = price
                q = stage(self.c, m, limits=Limits(reply=51))
                q.run(Script(self.p, "correct"), waves=6)

                def drift(text, reserve):
                    drift.identity = key("changed")
                    return answer

                drift.identity = self.p.identity
                r = q.run(drift)
                self.assertEqual(seen.count(answer), 1 if broken else 2)
                if broken:
                    self.assertEqual(r.gaps["root:target"], "unknown response cost")
                    self.assertFalse(r.answers)
                else:
                    self.assertEqual(r.answers["root"]["raw"], [None])
                    data = q.graph.get(r.results["root:target"]).info
                    self.assertEqual(
                        data["state"], dict(status="identity-after", tokens=len(answer))
                    )
                self.assertEqual(r, d.reopen(q.graph, m).inspect())

    def test_premature_worker_at_revision(self):
        from unittest.mock import patch

        run, revise = d.Dispatch.run, d.Dispatch.revise

        def retain(q, worker):
            q.saved = worker
            return run(q, worker)

        def leak(q, request):
            new = revise(q, request)
            try:
                q.saved("sum 20", 48)
            except Exception:
                pass
            return new

        with (
            patch.object(d.Dispatch, "run", retain),
            patch.object(d.Dispatch, "revise", leak),
            self.assertRaisesRegex(AssertionError, "revision call log"),
        ):
            self.test_candidate_cannot_move_ahead_of_either_route()

    def test_no_stale_read_during_instruction_loading(self):
        from unittest.mock import patch

        original = Sum.load

        def read(m, request, documents):
            if request == "1" and not hasattr(m, "peeked"):
                m.peeked = True
                try:
                    m.exact((((10, 20),), (0,)))
                except Exception:
                    pass
            return original(m, request, documents)

        with (
            patch.object(Sum, "load", read),
            self.assertRaisesRegex(AssertionError, "stale checker input"),
        ):
            self.test_candidate_cannot_move_ahead_of_either_route()
