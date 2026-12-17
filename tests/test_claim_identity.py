"""Offline controls for equality, publication and outstanding objections."""

from dataclasses import replace
import io
import json
import sqlite3
import tempfile
import unittest

from myrmia import Client, ledger, measurements
from myrmia.adjudication import Atom, Field, Relation, Review, decide, record, relation, replay
from tests.test_evidence import Model


class Identity(unittest.TestCase):
    def setUp(self):
        self.duration = Field("show", "duration", "broadcast", "2026-01-01", "original")
        self.goal = "How long did the show last?"

    def database(self, revision=26, goal=None, fmt="answer"):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.executescript("""
        CREATE TABLE run(config TEXT);
        CREATE TABLE ev_results(id INTEGER PRIMARY KEY,body TEXT);
        CREATE TABLE ev_decisions(id INTEGER PRIMARY KEY,question TEXT,claim TEXT,state TEXT,sources TEXT);
        """)
        cfg = dict(goal=goal or self.goal, revision=revision, format=fmt)
        db.execute("INSERT INTO run VALUES(?)", (json.dumps(cfg),))
        return db

    def duplicate(self, first, second, **opts):
        db = self.database(**opts)
        db.executemany("INSERT INTO ev_results(body) VALUES(?)", [(first,), (second,)])
        return ledger.repeats(db)

    def test_guard_keys_have_types_and_preserve_operators(self):
        for left, right in (
            ("x < 11", "x > 11"),
            ("−11", "11"),
            ("ABC-1", "ABC.1"),
            ("10%", "10"),
            ("12.3", "12/3"),
            ("5 mg", "5 Mg"),
            ("R_10", "R-10"),
            ("A²", "A2"),
        ):
            with self.subTest(pair=(left, right)):
                self.assertFalse(self.duplicate(left, right, fmt="report"))
        for v in ("11 min", "011.0 minutes", "660 seconds", "660000 ms"):
            self.assertTrue(self.duplicate("eleven minutes", v))
        for v in ("660 ms", "11 hours", "660", "660 seconds per minute", "about 660 seconds"):
            self.assertFalse(self.duplicate("eleven minutes", v))
        for a, b in (("007", "7"), ("1.10", "1.1"), ("11 min", "660 s"), ("A", "a")):
            self.assertFalse(self.duplicate(a, b, goal="What is the identifier?"))
        self.assertTrue(self.duplicate("11", "660 s", goal="How many minutes did it last?"))
        self.assertTrue(self.duplicate("x < 11", "x > 11", revision=25))
        self.assertFalse(self.duplicate("eleven minutes", "660 s", revision=25))

    def test_cosmetic_retries(self):
        self.assertTrue(
            self.duplicate("Mira is in Paris", "Mira is in Paris.", goal="Where is Mira?")
        )
        self.assertTrue(
            self.duplicate(
                "Mira; eleven minutes",
                "Mira.; 660 seconds",
                goal="Who spoke and how long did the talk last?",
            )
        )
        self.assertFalse(
            self.duplicate(
                "ABC; eleven minutes",
                "ABC.; 660 seconds",
                goal="Give the identifier and the duration.",
            )
        )

    def test_review_order_invariant_under_malformed_alias(self):
        from itertools import permutations

        f = self.duration
        rows = [
            Review(Atom(f, v), (uid,), "supported")
            for v, uid in (("11 minutes", "a"), ("12 minutes", "b"), ("720\u00a0s", "b"))
        ]
        for order in permutations(rows):
            result = decide(
                {"time": f}, {"time": "660 seconds"}, order, exclusive=(f,), published=True
            )
            self.assertFalse(result["complete"])
            self.assertTrue(result["objections"]["time"])
        for alias in ("660\ns", "660\ts", "660\u00a0s"):
            self.assertFalse(
                decide({"time": f}, {"time": alias}, rows[:1], published=True)["complete"]
            )

    def test_unit_policy_compositions(self):
        from itertools import permutations

        src = measurements.Passage(1, 1, 0, "It lasted eleven minutes.", "", "", False, False)
        for preserve in (
            "Keep the original unit.",
            "Use the units from the source.",
            "Keep units unchanged.",
            "No conversion.",
            "Do not convert to seconds.",
        ):
            for question in (self.goal, "How long did it last in seconds?"):
                for clauses in permutations((preserve, question, "Return the exact answer.")):
                    goal = " ".join(clauses)
                    with self.subTest(goal=goal):
                        reqs = measurements.requests(dict(goal=goal, revision=26, format="answer"))
                        self.assertEqual(list(reqs), [0])
                        req = reqs[0]
                        self.assertNotEqual(
                            measurements.binding(req, "660 seconds", [src])["status"], "bound"
                        )
                        self.assertEqual(
                            measurements.binding(req, "11 min", [src])["status"] == "bound",
                            question == self.goal,
                        )
        for unit in ("second", "seconds", "s", "sec"):
            for clauses in permutations(
                (f"Answer using {unit}.", self.goal, "Keep the original unit.")
            ):
                req = measurements.requests(
                    dict(goal=" ".join(clauses), revision=26, format="answer")
                )[0]
                self.assertEqual(req.target, "s")
                self.assertNotEqual(
                    measurements.binding(req, "eleven minutes", [src])["status"], "bound"
                )
                self.assertNotEqual(
                    measurements.binding(req, "660 seconds", [src])["status"], "bound"
                )
        for clauses in permutations(("Answer using hours.", self.goal)):
            req = measurements.requests(dict(goal=" ".join(clauses), revision=26, format="answer"))[
                0
            ]
            self.assertEqual(req.target, "h")
            self.assertNotEqual(measurements.binding(req, "660 s", [src])["status"], "bound")

    def test_standalone_target_boundary_invariance(self):
        from itertools import product

        src = measurements.Passage(1, 1, 0, "It lasted eleven minutes.", "", "", False, False)
        axes = (
            ("Give the exact answer in", "Answer using", "Answer in"),
            ("seconds", "second", "s"),
            (". ", "; ", ": ", "\n", ";\n"),
            ("Question: ", "", "Question:\n"),
            ("", "Keep the original unit. "),
        )
        seen = set()
        for command, unit, sep, label, prefix in product(*axes):
            task = prefix + command + " " + unit + sep + label + self.goal
            with self.subTest(task=task):
                requests = measurements.requests(dict(goal=task, format="answer", revision=26))
                self.assertEqual(list(requests), [0])
                self.assertEqual(requests[0].target, "s")
                for answer, ok in (
                    ("660 seconds", not prefix),
                    ("660 ms", False),
                    ("eleven minutes", False),
                ):
                    self.assertEqual(
                        measurements.binding(requests[0], answer, [src])["status"] == "bound", ok
                    )
                seen.add(task)
        self.assertEqual(len(seen), 270)

    def test_restatement_and_prior_objection(self):
        db = self.database()
        db.execute(
            "INSERT INTO ev_decisions VALUES(1, ?, 'eleven minutes','CONTRADICTED','[1]')",
            (self.goal,),
        )
        for v in ("011 min", "660 seconds"):
            self.assertEqual(
                ledger.effective(db, self.goal, v, "SUPPORTED", False, [1]), "restatement"
            )
            self.assertEqual(
                ledger.effective(db, self.goal, v, "SUPPORTED", False, []), "prior objection"
            )
        self.assertEqual(
            ledger.effective(db, self.goal, "661 s", "SUPPORTED", False, []), "SUPPORTED"
        )

    def test_typed_comparison_and_opposed_polarity(self):
        for prop, a, b, c in (
            ("duration", "eleven minutes", "660 seconds", "661 s"),
            ("mass", "2 kg", "2000 g", "2 mg"),
            ("length", "0.001 km", "100 cm", "100 mm"),
        ):
            field = replace(self.duration, predicate=prop)
            left = Atom(field, a)
            right = Atom(field, b)
            self.assertIs(relation(left, right, exclusive=True), Relation.AGREES)
            self.assertIs(relation(left, Atom(field, c), exclusive=True), Relation.CONFLICT)
            self.assertIs(
                relation(left, Atom(replace(field, positive=False), b)), Relation.CONFLICT
            )
            self.assertIs(
                relation(left, Atom(replace(field, edition="remake"), b)), Relation.OUTSIDE
            )
            self.assertIs(
                relation(left, Atom(replace(field, instant="", positive=False), b)),
                Relation.UNKNOWN,
            )
            self.assertIs(
                relation(left, Atom(field, "about " + b), exclusive=True), Relation.UNKNOWN
            )
        ident = replace(self.duration, predicate="catalogue ID")
        self.assertIs(
            relation(Atom(ident, "11 min"), Atom(ident, "660 s"), exclusive=True), Relation.CONFLICT
        )
        self.assertIs(
            relation(
                Atom(self.duration, "one month"), Atom(self.duration, "30 days"), exclusive=True
            ),
            Relation.UNKNOWN,
        )

    def test_rephrased_leaf_cannot_erase_an_objection(self):
        f = self.duration
        rows = []
        for i, spelling in enumerate(("eleven minutes", "011.00 min", "660 seconds", "11 minutes")):
            rows.append(
                Review(
                    Atom(f, spelling),
                    (f"source-{i}",),
                    "supported",
                    (rows[-1].key,) if rows else (),
                )
            )
        target = replace(f, predicate="summary")
        rows.append(Review(Atom(target, "Confirmed"), ("root",), "supported", (rows[-1].key,)))
        required, answer = {"a": target}, {"a": "Confirmed"}
        kw = dict(exclusive=(f,), published=True)
        raw = record(required, answer, rows, **kw)
        self.assertTrue(replay(raw, required, answer, rows, **kw)["complete"])
        disputed = replace(rows[0], atom=Atom(f, "660 s"), outcome="rejected")
        for newer in (rows + [disputed], [disputed] + rows):
            self.assertFalse(decide(required, answer, newer, **kw)["approved"])
        with self.assertRaises(ValueError):
            replay(
                raw,
                required,
                answer,
                [replace(rows[0], atom=Atom(f, "11 minutes")), *rows[1:]],
                **kw,
            )
        rival = Review(Atom(f, "12 minutes"), ("rival",), "supported")
        blocked = decide(required, answer, rows + [rival], **kw)
        self.assertFalse(blocked["complete"])
        self.assertTrue({r.key for r in rows}.issubset(blocked["reopened"]))
        different = replace(rival, atom=Atom(replace(f, edition="remake"), "12 minutes"))
        self.assertTrue(decide(required, answer, rows + [different], **kw)["complete"])
        self.assertTrue(decide({"a": f}, {"a": "660 seconds"}, [rows[0]], **kw)["approved"])

    def test_dispute_survives_source_preserving_model_retry(self):
        class Retry(Model):
            first = True

            def reply(self, q):
                if q["role"] == "answer":
                    return ("eleven minutes" if self.first else "660 seconds") + " | A"
                if q["role"] == "challenge" and self.first:
                    self.first = False
                    return "A"
                if q["role"] == "resolve":
                    return "AGREES"
                return super().reply(q)

        with tempfile.TemporaryDirectory() as folder, Client(folder, max_workers=1) as client:
            rd = client.complete_reader
            rd.native_factory = Retry
            rid = rd.stage(
                [("show", io.BytesIO(b"The show lasted eleven minutes."))],
                goal=self.goal,
                operation="evidence",
                worker="native",
                slots=1,
                context=1024,
                max_calls=48,
            )["id"]
            rd.start(rid)
            view = rd.wait(rid)
            self.assertEqual(view["status"], "unresolved", view["error"])
            self.assertIsNone(view["answer"])
            self.assertEqual(view["diagnostic"]["code"], "unverified_objection")
            with rd.connection(rid) as db:
                self.assertEqual(
                    [
                        tuple(row)
                        for row in db.execute("select claim,state from ev_decisions order by id")
                    ],
                    [("eleven minutes", "challenged"), ("660 seconds", "SUPPORTED")],
                )
                self.assertFalse(
                    db.execute("select 1 from ev_turns where role='resolve'").fetchone()
                )
            self.assertEqual(ledger.replay(rd, rid)["status"], "unresolved")

    def test_automatic_conversion_and_legacy_replay(self):
        src = measurements.Passage(1, 1, 0, "It lasted eleven minutes.", "", "", False, False)
        for rev in (24, 25, 26):
            req = measurements.requests(dict(goal=self.goal, format="answer", revision=rev))[0]
            result = measurements.binding(req, "660 seconds", [src])
            self.assertEqual(result["status"], "bound" if rev >= 26 else "missing measurement")
            if rev >= 26:
                self.assertEqual(
                    (result["original_unit"], result["answer_unit"], result["amount"]),
                    ("min", "s", "660"),
                )
