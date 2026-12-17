"""Single-scheduler correctness controls. All originals are synthetic."""

import io
from html import unescape
import json
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client, ledger, occurrences
from tests.test_core_reader import Local

PREFIX = "[Atlas/2024/E2] "
GOAL = PREFIX + "What is the birthplace of the author of work[Rain]?"
WRITER = PREFIX + "person[Mira#1] wrote work[Rain]."
BIRTH = PREFIX + "person[Mira#1] was born in city[Åbo]."


class Script(Local):
    def reply(self, q):
        if q["role"] == "conclude":
            return q["text"].split("Verified conclusion: ")[1].splitlines()[0]
        return super().reply(q)


class Checks:
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        c = Client(tmp.name, max_workers=2)
        self.addCleanup(c.close)
        self.r = c.complete_reader
        self.r.native_factory = Script
        self.r._correctness_scheduler = self.scheduler

    def run_case(self, docs, goal=GOAL, *, value=None, code=None, cites=None, slots=1):
        self.rid = self.r.stage(
            [(str(i), io.BytesIO(s.encode())) for i, s in enumerate(docs)],
            goal=goal,
            worker="native",
            operation="evidence",
            context=1024,
            max_calls=400,
            slots=slots,
        )["id"]
        self.r.start(self.rid)
        view = self.r.wait(self.rid)
        self.assertEqual(view["status"], "unresolved" if code else "complete", view.get("error"))
        self.assertEqual(ledger.replay(self.r, self.rid)["status"], view["status"])
        with self.r.connection(self.rid) as db:
            self.assertEqual(
                json.loads(db.execute("SELECT config FROM run").fetchone()[0])["scheduler"],
                self.scheduler,
            )
            if code:
                self.assertEqual(view["diagnostic"]["code"], code)
                self.assertIsNone(view["answer"])
                self.assertFalse(db.execute("SELECT 1 FROM ev_results").fetchone())
            else:
                self.assertEqual(unescape(view["answer"].split("\n")[0]), value)
                self.assertEqual(db.execute("SELECT body FROM ev_results").fetchone()[0], value)
                self.assertEqual(
                    json.loads(db.execute("SELECT sources FROM ev_decisions").fetchone()[0]), cites
                )

            def ids(role):
                return [
                    json.loads(r[0])["sources"]
                    for r in db.execute(
                        "SELECT request FROM ev_turns WHERE role=? AND state='accepted' ORDER BY seq",
                        (role,),
                    )
                ]

            total = db.execute("SELECT COUNT(*) FROM ev_units").fetchone()[0]
            self.assertEqual(sorted(i for p in ids("search") for i in p), list(range(1, total + 1)))
            if goal.startswith(PREFIX):
                self.assertEqual(ids("fallback"), [[i + 1] for i in range(total)])
            else:
                self.assertEqual(
                    [u for p in ids("challenge") for u in p], list(range(1, total + 1))
                )
            return ids("search")

    def test_prose_pages(self):
        class Answer(Script):
            def reply(self, q):
                if q["role"] == "answer":
                    return "Helsinki | A"
                return super().reply(q)

        self.r.native_factory = Answer
        docs = [
            s.ljust(480)
            for s in [
                "Mira lives in Helsinki.",
                "Helsinki links to Lin.",
                "Blue and orange.",
                "Lin plays cello.",
                "Other details.",
                "residence is unknown.",
                "Other text.",
            ]
        ]
        pages = self.run_case(docs, "Where is the residence of Mira?", value="Helsinki", cites=[1])
        self.assertEqual(pages, self.prose)

    def test_exact_pages(self):
        docs = [
            s.ljust(480)
            for s in ["flowers", BIRTH, "the work of rain", "lights", WRITER, "power", "rising"]
        ]
        got = self.run_case(docs, value="Åbo", cites=[5, 2])
        self.assertEqual(got, [self.first, [1, 4, 6], [7]])
        with self.r.connection(self.rid) as db:
            cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
            db.execute("""UPDATE ev_turns SET request=json_set(request,'$.sources',json('[7,1,2]'))
                WHERE role='search' AND seq=(SELECT min(seq) FROM ev_turns WHERE role='search')""")
            with self.assertRaisesRegex(ValueError, "search order"):
                ledger.closure(db, cfg, None)
            db.rollback()

    def test_no_implicit_inverse_or_unsafe_fallback(self):
        self.run_case(
            [PREFIX + "person[Mira#1] was born in city[Åbo]."],
            PREFIX + "What is the birthplace of city[Åbo]?",
            code="type",
        )
        self.run_case(
            [WRITER], PREFIX + "What is the editor of work[Rain]?", code="unsupported_predicate"
        )

        class Objection(Script):
            def reply(self, q):
                if q["role"] == "fallback" and q["sources"] == [2]:
                    return "FOUND"
                return super().reply(q)

        self.r.native_factory = Objection
        self.run_case([WRITER, BIRTH], code="unverified_objection")
        self.run_case([WRITER, "Unparsed material."], code="unverified_objection")

    def test_distant_four_step_path_and_challenge(self):
        docs = [
            PREFIX + "city[Åbo] belongs to country[Finland].",
            WRITER,
            PREFIX + "person[Zara] was born in city[Åbo].",
            PREFIX + "person[Mira#1] has parent person[Zara].",
        ]
        goal = (
            PREFIX
            + "What is the country of the birthplace of the parent of the author of work[Rain]?"
        )
        self.run_case(docs, goal, value="Finland", cites=[2, 4, 3, 1])
        with self.r.connection(self.rid) as db:
            rows = [
                (i, json.loads(q))
                for i, q in db.execute(
                    "SELECT seq,request FROM ev_turns WHERE role='binding' ORDER BY seq"
                )
            ]
            self.assertEqual([q["sources"] for i, q in rows], [[2], [4], [3], [1]])
            for (seq, _), (_, q) in zip(rows, rows[1:]):
                self.assertEqual(q["parents"], [seq])
                self.assertIn("Checked connector", q["text"])

        class Abstain(Script):
            def reply(self, q):
                if q["role"] == "binding" and q["sources"] == [4]:
                    return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Abstain
        self.run_case(docs, goal, code="unverified_binding")

    def test_late_bridge_repeats_and_non_evidence(self):
        docs = [
            BIRTH,
            "ASK Where is Mira?",
            PREFIX + "person[Mira#2] was born in city[York].",
            BIRTH.replace("/E2", "/E1").replace("Åbo", "Lima"),
            "",
            WRITER,
            BIRTH,
        ]
        self.run_case(docs, value="Åbo", cites=[6, 1], slots=2)
        with self.r.connection(self.rid) as db:
            self.assertEqual(
                db.execute("SELECT count(DISTINCT occurrence) FROM ev_occurrences").fetchone()[0], 7
            )
            self.assertFalse(db.execute("SELECT 1 FROM ev_turns WHERE role='respond'").fetchone())
            self.assertEqual(
                db.execute(
                    "SELECT count(*) FROM ev_candidates WHERE predicate='birthplace'"
                ).fetchone()[0],
                4,
            )
            self.assertEqual(
                db.execute("SELECT count(*) FROM ev_turns WHERE role='binding'").fetchone()[0], 3
            )

    def test_wrong_type_reversal_and_quantity(self):
        for bad, reason in (
            (WRITER.replace("person", "city"), "type"),
            (PREFIX + "work[Rain] wrote person[Mira#1].", "type"),
            (WRITER.replace("person", "unknown"), "unresolved_type"),
        ):
            self.run_case([bad, BIRTH], code=reason)
        self.run_case(
            [PREFIX + "person[Mira#1] is identified.", WRITER.replace("person", "unknown"), BIRTH],
            value="Åbo",
            cites=[1, 2, 3],
        )
        goal = PREFIX + "What is the height of person[Mira#1]?"
        item = PREFIX + "person[Mira#1] has height "
        self.run_case([item + "1.70 m.", item + "170 cm."], goal, value="170 cm", cites=[1])
        for x in ("- kg", "3 kg", "NaN m", "1e309 m", "2 m kg"):
            self.run_case([item + x + "."], goal, code="quantity")

    def test_ill_typed_incoming_edge_cannot_block_valid_answer(self):
        for goal, good, bad, answer in (
            (
                PREFIX + "What is the parent of person[M]?",
                PREFIX + "person[M] has parent person[A].",
                PREFIX + "city[X] has parent person[M].",
                "A",
            ),
            (
                PREFIX + "What is the author of work[Rain]?",
                WRITER,
                PREFIX + "work[Rain] wrote person[Lin].",
                "Mira#1",
            ),
        ):
            for docs in ([good, bad], [bad, good]):
                with self.subTest(docs=docs):
                    self.run_case(docs, goal, value=answer, cites=[docs.index(good) + 1])
                    with self.r.connection(self.rid) as db:
                        self.assertEqual(
                            db.execute(
                                "SELECT state FROM ev_candidates WHERE unit=? AND producer='original-v1'",
                                (docs.index(bad) + 1,),
                            ).fetchone()[0],
                            "type",
                        )
                        self.assertTrue(
                            db.execute(
                                "SELECT 1 FROM ev_obligations WHERE kind='rejected'"
                            ).fetchone()
                        )

    def test_invalid_endpoint_rejected_per_alternative(self):
        for goal, good, bad, answer in (
            (
                PREFIX + "What is the author of work[Rain]?",
                WRITER,
                PREFIX + "city[X] wrote work[Rain].",
                "Mira#1",
            ),
            (
                PREFIX + "What is the birthplace of person[Mira#1]?",
                BIRTH,
                PREFIX + "person[Mira#1] was born in work[X].",
                "Åbo",
            ),
        ):
            self.run_case([bad], goal, code="type")
            for docs in ([good, bad], [bad, good]):
                with self.subTest(docs=docs):
                    self.run_case(docs, goal, value=answer, cites=[docs.index(good) + 1])
                    with self.r.connection(self.rid) as db:
                        self.assertTrue(
                            db.execute(
                                "SELECT 1 FROM ev_obligations WHERE kind='rejected'"
                            ).fetchone()
                        )
                        self.assertEqual(
                            db.execute(
                                "SELECT count(*) FROM ev_turns WHERE role='binding'"
                            ).fetchone()[0],
                            1,
                        )
                    uncertain = bad.replace("city[X]", "unknown[X]").replace(
                        "work[X]", "unknown[X]"
                    )
                    self.run_case([good, uncertain], goal, code="unresolved_type")

    def test_person_pronoun_on_nonperson_input(self):
        for goal, good, bad, answer in (
            (
                PREFIX + "What is the author of work[Rain]?",
                WRITER,
                PREFIX + "person[Lin] wrote she[Rain].",
                "Mira#1",
            ),
            (
                PREFIX + "What is the country of city[Paris]?",
                PREFIX + "city[Paris] belongs to country[France].",
                PREFIX + "he[Paris] belongs to country[X].",
                "France",
            ),
        ):
            for docs in ([good, bad], [bad, good]):
                with self.subTest(docs=docs):
                    self.run_case(docs, goal, value=answer, cites=[docs.index(good) + 1])
                    with self.r.connection(self.rid) as db:
                        self.assertTrue(
                            db.execute(
                                "SELECT 1 FROM ev_obligations WHERE kind='rejected'"
                            ).fetchone()
                        )
                        self.assertEqual(
                            db.execute(
                                "SELECT count(*) FROM ev_turns WHERE role='binding'"
                            ).fetchone()[0],
                            1,
                        )
            self.run_case([bad], goal, code="type")
            self.run_case(
                [good, bad.replace("she[", "unknown[").replace("he[", "unknown[")],
                goal,
                code="unresolved_type",
            )
        self.run_case(
            [PREFIX + "person[Lin] wrote unknown[Rain].", PREFIX + "work[Rain] is identified."],
            PREFIX + "What is the author of work[Rain]?",
            value="Lin",
            cites=[2, 1],
        )

    def test_reject_bad_quantity_per_occurrence(self):
        goal = PREFIX + "What is the height of person[M]?"
        base = PREFIX + "person[M] has height "
        valid = base + "170 cm."
        for value in ("3 kg", "city[X]", "1e309 m", "She"):
            bad = base + value + "."
            for docs in ([valid, bad], [bad, valid]):
                with self.subTest(docs=docs):
                    self.run_case(docs, goal, value="170 cm", cites=[docs.index(valid) + 1])
                    with self.r.connection(self.rid) as db:
                        self.assertTrue(
                            db.execute(
                                "SELECT 1 FROM ev_obligations WHERE kind='rejected'"
                            ).fetchone()
                        )
                        self.assertEqual(
                            db.execute(
                                "SELECT count(*) FROM ev_turns WHERE role='binding'"
                            ).fetchone()[0],
                            1,
                        )
            self.run_case([bad], goal, code="quantity")

    def test_exclude_incompatible_declared_endpoint(self):
        class Withdraw(Script):
            votes = 0

            def reply(self, q):
                if q["role"] == "binding" and q["sources"] == [uid]:
                    self.votes += 1
                    if self.votes == fail:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Withdraw
        for goal, good, other, value, label in (
            ("the author of work[Rain]", WRITER, "unknown[X] wrote work[Rain].", "Mira#1", "X"),
            (
                "the birthplace of person[Mira#1]",
                BIRTH,
                "unknown[Mira#1] was born in city[Lima].",
                "Åbo",
                "Mira#1",
            ),
        ):
            decl = PREFIX + "city[" + label + "] is identified."
            base = [good, PREFIX + other, decl]
            q = PREFIX + "What is " + goal + "?"
            for docs in (base, base[::-1]):
                with self.subTest(goal=goal, docs=docs):
                    uid = docs.index(decl) + 1
                    fail = 0
                    self.run_case(docs, q, value=value, cites=[docs.index(good) + 1])
                    with self.r.connection(self.rid) as db:
                        self.assertTrue(
                            db.execute(
                                "SELECT 1 FROM ev_obligations o JOIN ev_revisions r ON r.issue=o.id WHERE kind='rejected' AND parents<>'[]'"
                            ).fetchone()
                        )
                    fail = 1
                    self.run_case(docs, q, code="unverified_binding")
                    fail = 2
                    self.run_case(
                        docs + [PREFIX + "city[" + label + "] belongs to country[P]."],
                        q[:-1] + " and the country of unknown[" + label + "]?",
                        code="unverified_binding",
                    )
            fail = 0
            self.run_case(base[:2], q, code="unresolved_type")
            self.run_case(base + [decl.replace("city", "person")], q, code="unresolved_type")

    def test_distinct_denials_need_no_type_exclusion(self):
        class Vote(Script):
            votes = 0

            def reply(self, q):
                if q["role"] == "binding" and "city[M] is identified" in q["text"]:
                    self.votes += 1
                    if self.votes == 2:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Vote
        goal = PREFIX + "What is the birthplace of person[M]?"
        for cities in ("BC", "AA"):
            facts = [
                PREFIX + "person[M] was born in city[A].",
                *(PREFIX + f"unknown[M] was not born in city[{name}]." for name in cities),
                PREFIX + "city[M] is identified.",
            ]
            for docs in (facts, facts[::-1]):
                with self.subTest(docs=docs):
                    if cities == "AA":
                        self.run_case(docs, goal, code="unverified_binding")
                    else:
                        self.run_case(docs, goal, value="A", cites=[docs.index(facts[0]) + 1])
                        with self.r.connection(self.rid) as db:
                            self.assertEqual(
                                db.execute(
                                    "SELECT count(*) FROM ev_turns WHERE role='binding'"
                                ).fetchone()[0],
                                1,
                            )

    def test_compatible_positive_needs_no_subject_exclusion(self):
        class Vote(Script):
            votes = 0

            def reply(self, q):
                if q["role"] == "binding" and "city[M] is identified" in q["text"]:
                    self.votes += 1
                    if self.votes == 2:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Vote
        goal = PREFIX + "What is the birthplace of person[M]?"
        positive = PREFIX + "person[M] was born in city[A]."
        for scope in ("", PREFIX):
            for city in ("A", "B"):
                duplicate = scope + f"unknown[M] was born in city[{city}]."
                facts = [positive, duplicate, duplicate, PREFIX + "city[M] is identified."]
                for docs in (facts, facts[::-1]):
                    with self.subTest(docs=docs):
                        if city == "B":
                            self.run_case(docs, goal, code="unverified_binding")
                        else:
                            self.run_case(docs, goal, value="A", cites=[docs.index(positive) + 1])
                            with self.r.connection(self.rid) as db:
                                self.assertEqual(
                                    db.execute(
                                        "SELECT count(*) FROM ev_turns WHERE role='binding'"
                                    ).fetchone()[0],
                                    1,
                                )
            self.run_case(
                [positive, scope + "unknown[M] was born in city[A]."], goal, value="A", cites=[1]
            )

    def test_unclear_declaration_cannot_block_compatible_record(self):
        class Vote(Script):
            def reply(self, q):
                if q["role"] == "binding" and "is identified" in q["text"]:
                    return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Vote
        goal = PREFIX + "What is the birthplace of person[M]?"
        known = PREFIX + "person[M] was born in city[A]."
        decl = PREFIX + "person[M] is identified."
        for rest in ("was born in city[A].", "was born in city[B].", "was not born in city[A]."):
            facts = [known, PREFIX + "unknown[M] " + rest, decl]
            for docs in (facts, facts[::-1]):
                with self.subTest(docs=docs):
                    if rest == "was born in city[A].":
                        self.run_case(docs, goal, value="A", cites=[docs.index(known) + 1])
                    else:
                        self.run_case(docs, goal, code="unverified_binding")
        self.r.native_factory = Script
        self.run_case(
            [decl, known.replace("person[M]", "unknown[M]")], goal, value="A", cites=[1, 2]
        )

    def test_declared_agreement_needs_no_subject_exclusion(self):
        class Vote(Script):
            votes = 0

            def reply(self, q):
                if q["role"] == "binding" and "city[M] is identified" in q["text"]:
                    self.votes += 1
                    if self.votes == 2:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Vote
        goal = PREFIX + "What is the birthplace of person[M]?"
        for city, verb in (("A", "was born"), ("B", "was born"), ("A", "was not born")):
            other = PREFIX + f"unknown[M] {verb} in unknown[{city}]."
            facts = [
                PREFIX + "person[M] was born in city[A].",
                other,
                other,
                PREFIX + "city[M] is identified.",
                PREFIX + f"city[{city}] is identified.",
            ]
            for docs in (facts, facts[::-1]):
                with self.subTest(docs=docs):
                    if city == "A" and verb == "was born":
                        self.run_case(docs, goal, value="A", cites=[docs.index(facts[0]) + 1])
                        with self.r.connection(self.rid) as db:
                            self.assertEqual(
                                {
                                    json.loads(q)["sources"][0]
                                    for (q,) in db.execute(
                                        "SELECT request FROM ev_turns WHERE role='binding'"
                                    )
                                },
                                {1, 5},
                            )
                    else:
                        self.run_case(docs, goal, code="unverified_binding")

    def test_scope_blockers_and_polarity(self):
        for other in (
            BIRTH.replace("2024", "2025"),
            BIRTH.replace("E2", "E1"),
            BIRTH.replace("Atlas", "Survey"),
            BIRTH.replace("#1", "#2"),
        ):
            self.run_case([WRITER, other], code="missing_dependency")
        for rival in (BIRTH.replace("Åbo", "York"), BIRTH.replace("was born", "was not born")):
            self.run_case([WRITER, BIRTH, rival], code="disputed")
        self.run_case(
            [WRITER, BIRTH, BIRTH.replace("Åbo", "York").replace("was born", "was not born")],
            value="Åbo",
            cites=[1, 2],
        )

    def test_alias_and_qualified_reference(self):
        alias = PREFIX + "person[Mira#1] aliases person[Mar#8]."
        birth = BIRTH.replace("Mira#1", "Mar#8")
        self.run_case([WRITER, birth, alias], value="Åbo", cites=[1, 3, 2])
        self.run_case([WRITER, birth], code="missing_dependency")
        self.run_case(
            [
                WRITER,
                birth.replace("person", "she"),
                alias,
                PREFIX + "person[Mar#8] is identified.",
            ],
            value="Åbo",
            cites=[1, 3, 4, 2],
        )
        self.run_case([WRITER, birth.replace("person[Mar#8]", "She")], code="unresolved_identity")
        reverse = PREFIX + "person[Mar#8] aliases person[Mira#1]."
        self.run_case([WRITER, alias, reverse], code="cycle")
        self.run_case([WRITER, alias, reverse, birth], value="Åbo", cites=[1, 2, 4])

    def test_alternative_and_conjunction(self):
        goal = GOAL[:-1] + " or the birthplace of the author of work[Sun]?"
        self.run_case([WRITER.replace("Rain", "Sun"), BIRTH], goal, value="Åbo", cites=[1, 2])
        both = GOAL[:-1] + " and the author of work[Sun]?"
        self.run_case([WRITER, BIRTH], both, code="missing_dependency")
        self.run_case(
            [WRITER, BIRTH, PREFIX + "person[Lin] wrote work[Sun]."],
            both,
            value="Åbo and Lin",
            cites=[1, 2, 3],
        )

    def test_conjunction_requires_consumed_merge(self):
        both = GOAL[:-1] + " and the birthplace of the author of work[Sun]?"
        docs = [
            WRITER,
            BIRTH,
            PREFIX + "person[Lin] wrote work[Sun].",
            PREFIX + "person[Lin] was born in city[York].",
        ]
        self.run_case(docs, both, value="Åbo and York", cites=[1, 2, 3, 4])
        with self.r.connection(self.rid) as db:
            turns = {k: [] for k in ("binding", "entails", "conclude")}
            for seq, role, req in db.execute("SELECT seq,role,request FROM ev_turns ORDER BY seq"):
                if role in turns:
                    turns[role].append((seq, json.loads(req)["parents"]))
            self.assertEqual(len(turns["entails"]), 1)
            seq, parents = turns["entails"][0]
            self.assertEqual(parents, [turns["binding"][1][0], turns["binding"][3][0]])
            self.assertIn(seq, turns["conclude"][0][1])

        class Reject(Script):
            def reply(self, q):
                if q["role"] == "entails":
                    return "NO"
                return super().reply(q)

        self.r.native_factory = Reject
        self.run_case(docs, both, code="unverified_join")

    def test_identity_cannot_be_inferred_from_a_shared_string(self):
        docs = [
            WRITER.replace("person", "unknown"),
            BIRTH,
            PREFIX + "person[Mira#1] is identified.",
            PREFIX + "city[Mira#1] is identified.",
        ]
        self.run_case(docs, code="unresolved_type")
        self.run_case(
            [WRITER, BIRTH.replace("city", "she"), PREFIX + "city[Åbo] is identified."], code="type"
        )
        self.run_case(
            [WRITER, BIRTH], GOAL.replace("birthplace", "publisher"), code="unsupported_predicate"
        )
        self.run_case([WRITER, BIRTH], GOAL.replace("?", " and ?"), code="unsupported_predicate")

    def test_uncertain_scope_and_ambiguous_names(self):
        alias = PREFIX + "person[Mira#1] aliases person[Mar#8]."
        aliases = [alias, alias.replace("Mar#8", "May#4")]
        self.run_case([WRITER, *aliases, BIRTH.replace("Mira#1", "Mar#8")], code="ambiguous")
        self.run_case([WRITER, alias, alias], code="missing_dependency")
        self.run_case([WRITER, BIRTH, WRITER.replace("Mira#1", "Mira#2")], code="ambiguous")
        self.run_case(
            [WRITER, BIRTH, BIRTH.removeprefix(PREFIX).replace("Åbo", "Paris")],
            code="unresolved_scope",
        )
        self.run_case(
            [WRITER, BIRTH, BIRTH.removeprefix(PREFIX).replace("Mira#1", "Mira#2")],
            value="Åbo",
            cites=[1, 2],
        )

    def test_alias_objections_are_symmetric(self):
        from benchmarks import correctness_oracle as oracle

        alias = ("Mira#1", "Mar#8")
        self.assertFalse(
            oracle.compatible(
                ("Mira#1", "work", "Rain", True, "2024", "one", False),
                ("Mar#8", "work", "Rain", False, "2024", "one", False),
                [alias],
            )
        )
        for a, b in (alias, alias[::-1]):
            link = PREFIX + f"person[{a}] aliases person[{b}]."
            for denial in (
                PREFIX + "person[Mar#8] did not write work[Rain].",
                PREFIX + "person[Mar#8] was not born in city[Åbo].",
            ):
                docs = [WRITER, BIRTH, link, denial]
                for order in (docs, docs[::-1]):
                    self.run_case(order, code="disputed")
                    with self.r.connection(self.rid) as db:
                        diag = json.loads(db.execute("SELECT result FROM ev_meta").fetchone()[0])
                        witness = {order[u - 1] for u in diag["spans"]}
                        self.assertEqual(
                            witness,
                            {WRITER, denial, link} | ({BIRTH} if "born" in denial else set()),
                        )

    def test_diamond_and_parallel_edges_are_not_cycles(self):
        goal = GOAL[:-1] + " or the birthplace of person[Lin]?"
        other = BIRTH.replace("Mira#1", "Lin")

        def edge(a, b):
            return PREFIX + f"person[{a}] aliases person[{b}]."

        first = edge("Mira#1", "B")
        for edges in ([first, first], [first, edge("Mira#1", "C"), edge("B", "D"), edge("C", "D")]):
            self.run_case([WRITER, other, *edges], goal, value="Åbo", cites=[2])

    def test_ambiguous_singular_property(self):
        for extra in (
            [],
            [BIRTH.replace("Mira#1", "Lin")],
            [BIRTH.replace("Mira#1", "Lin").replace("Åbo", "Paris")],
        ):
            self.run_case(
                [WRITER, BIRTH, WRITER.replace("Mira#1", "Lin"), *extra], code="ambiguous"
            )

    def test_atomic_identifiers(self):
        for title in (
            "War and Peace",
            "Now or Never",
            "A aliases B",
            "A wrote B",
            "Chapter 7",
            "Part 2",
        ):
            self.run_case(
                [WRITER.replace("Rain", title), BIRTH],
                GOAL.replace("Rain", title),
                value="Åbo",
                cites=[1, 2],
            )
            self.run_case([WRITER, BIRTH, BIRTH.replace("Åbo", title)], code="disputed")

    def test_declared_endpoints_are_separate_premises(self):
        docs = [
            PREFIX + "person[Mira#1] is identified.",
            PREFIX + "work[Rain] is identified.",
            PREFIX + "unknown[Mira#1] wrote unknown[Rain].",
            BIRTH,
        ]
        self.run_case(docs, value="Åbo", cites=[2, 1, 3, 4])
        with self.r.connection(self.rid) as db:
            turns = [
                (i, json.loads(q))
                for i, q in db.execute(
                    "SELECT seq,request FROM ev_turns WHERE role='binding' ORDER BY seq"
                )
            ]
            self.assertEqual([q["sources"] for _, q in turns], [[2], [1], [3], [4]])
            q = turns[2][1]
            self.assertEqual(q["parents"], [turns[0][0], turns[1][0]])
            self.assertIn("Checked object: work[Rain] in Atlas/2024/E2", q["text"])
            self.assertIn("Checked subject: person[Mira#1] in Atlas/2024/E2", q["text"])
            self.assertNotIn("Checked connector:", q["text"])
            self.assertIn("Checked connector: person[Mira#1]", turns[3][1]["text"])

    def test_capacity_is_final_and_not_an_absence(self):
        class Full(Script):
            def prepare(self, text, limit):
                if "Checked connector: person[Mira#1]" in text:
                    raise ValueError("Request exceeds context")
                return super().prepare(text, limit)

        self.r.native_factory = Full
        self.rid = self.r.stage(
            [("a", io.BytesIO(WRITER.encode())), ("b", io.BytesIO(BIRTH.encode()))],
            goal=GOAL,
            worker="native",
            operation="evidence",
            context=1024,
            max_calls=100,
        )["id"]
        self.r.start(self.rid)
        view = self.r.wait(self.rid)
        self.assertEqual(view["status"], "unresolved", view["error"])
        self.assertEqual(view["diagnostic"]["code"], "capacity")
        self.assertEqual(ledger.replay(self.r, self.rid)["status"], "unresolved")
        with self.r.connection(self.rid) as db:
            self.assertEqual(
                db.execute("SELECT count(*) FROM ev_turns WHERE role='binding'").fetchone()[0], 1
            )
            self.assertEqual(db.execute("SELECT count(*) FROM ev_results").fetchone()[0], 0)
            cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
            db.execute("UPDATE ev_obligations SET revision='other' WHERE kind='capacity'")
            with self.assertRaisesRegex(ValueError, "ev_obligations"):
                ledger.closure(db, cfg, view["diagnostic"])
            db.rollback()

    def test_terminal_undecided(self):
        class Decline(Script):
            def reply(self, q):
                return value if q["role"] == role else super().reply(q)

        self.r.native_factory = Decline
        for role, value, code in (
            ("conclude", "York", "indeterminate"),
            ("conclude", "UNKNOWN", "indeterminate"),
            ("rival", "UNCLEAR", "unverified_objection"),
            ("rival", "MULTIPLE", "unverified_objection"),
            ("review", "NO", "unverified_conclusion"),
            ("review", "UNCLEAR", "unverified_conclusion"),
        ):
            self.run_case([WRITER, BIRTH], code=code)

    def test_same_reader_rejects_stale_negative_and_wrong_chain(self):
        from benchmarks import correctness_oracle as oracle

        self.run_case([WRITER], code="missing_dependency")
        previous = self.rid
        stale = self.r.view(previous)["diagnostic"]
        with self.r.connection(previous) as db:
            old = db.execute(
                "SELECT revision FROM ev_obligations WHERE id=?", (stale["dependency"],)
            ).fetchone()[0]
        self.run_case([WRITER, BIRTH], value="Åbo", cites=[1, 2])
        with self.r.connection(self.rid) as db:
            cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
            self.assertFalse(
                db.execute("SELECT 1 FROM ev_obligations WHERE revision=?", (old,)).fetchone()
            )
            with self.assertRaisesRegex(ValueError, "typed outcome"):
                ledger.closure(db, cfg, stale)
            wanted = [("Mira#1", "wrote", "Rain"), ("Mira#1", "born", "Åbo")]
            actual = json.loads(db.execute("SELECT sources FROM ev_decisions").fetchone()[0])
            annotations = {1: wanted[0], 2: wanted[1]}
            self.assertTrue(oracle.witness(annotations, wanted, actual))
            self.assertFalse(oracle.witness(annotations, wanted, actual[1:]))
        self.assertEqual(ledger.replay(self.r, previous)["status"], "unresolved")

    def test_alias_across_alternatives(self):
        goal = PREFIX + "What is the author of work[Rain] or the author of work[Sun]?"
        alias = PREFIX + "person[Mira#1] aliases person[Mar#8]."
        alt = PREFIX + "person[Mar#8] wrote work[Sun]."
        self.run_case([WRITER, alt, alias], goal, value="Mira#1", cites=[1])
        self.run_case(
            [WRITER, alias, alias.replace("Mar#8", "Lin")],
            PREFIX + "What is the author of work[Rain]?",
            code="ambiguous",
        )

    def test_declaration_needed_twice_in_dispute(self):
        docs = [
            PREFIX + "person[Mira#1] is identified.",
            WRITER.replace("person", "unknown"),
            BIRTH.replace("person", "unknown"),
            PREFIX + "unknown[Mira#1] was not born in city[Turku].",
            PREFIX + "city[Åbo] aliases city[Turku].",
        ]
        self.run_case(docs, code="disputed")
        self.assertEqual(set(self.r.view(self.rid)["diagnostic"]["spans"]), set(range(1, 6)))

    def test_open_scope_compatibility(self):
        rival = BIRTH.removeprefix(PREFIX).replace("was born", "was not born")
        self.run_case([WRITER, BIRTH, rival.replace("Åbo", "York")], value="Åbo", cites=[1, 2])
        self.run_case([WRITER, BIRTH, BIRTH.removeprefix(PREFIX)], value="Åbo", cites=[1, 2])
        self.run_case([WRITER, BIRTH, rival], code="unresolved_scope")
        self.run_case(
            [
                WRITER,
                BIRTH,
                rival.replace("Åbo", "Turku"),
                PREFIX + "city[Åbo] aliases city[Turku].",
            ],
            code="unresolved_scope",
        )
        self.run_case([WRITER, BIRTH, BIRTH.replace("Åbo", "York").rstrip(".")], code="disputed")

    def test_unscoped_alias_can_change_an_objection(self):
        other = PREFIX + "person[Mira#1] was not born in city[Turku]."
        alias = "city[Åbo] aliases city[Turku]."
        self.run_case([WRITER, BIRTH, other, alias], code="unresolved_scope")
        self.run_case(
            [WRITER, BIRTH, other, alias.replace("Åbo", "York")], value="Åbo", cites=[1, 2]
        )
        self.run_case(
            [
                WRITER,
                BIRTH,
                other.replace("Mira#1", "Mar#8").replace("Turku", "Åbo"),
                "person[Mar#8] aliases person[Mira#1].",
            ],
            code="unresolved_scope",
        )

    def test_negative_does_not_break_a_cycle(self):
        links = [
            PREFIX + "person[Mira#1] aliases person[Mar#8].",
            PREFIX + "person[Mar#8] aliases person[Mira#1].",
        ]
        other = PREFIX + "person[Mira#1] was not born in city[York]."
        self.run_case([WRITER, *links, other], code="cycle")
        self.assertTrue({1, 2, 3} <= set(self.r.view(self.rid)["diagnostic"]["spans"]))
        self.run_case(
            [WRITER, *links, other, BIRTH.replace("Mira#1", "Lin")],
            GOAL[:-1] + " or the birthplace of person[Lin]?",
            code="cycle",
        )
        self.run_case([WRITER, *links, other, BIRTH], value="Åbo", cites=[1, 5])

        extra = [
            WRITER,
            *links,
            other,
            BIRTH.replace("Mira#1", "Lin"),
            PREFIX + "city[York] was born in person[Mira#1].",
        ]
        for docs in (extra, extra[::-1]):
            with self.subTest(reversed_edge=docs):
                self.run_case(docs, GOAL[:-1] + " or the birthplace of person[Lin]?", code="cycle")

    def test_root_type_and_typed_intermediate(self):
        goal = PREFIX + "What is the birthplace of unknown[Mira#1]?"
        declaration = PREFIX + "person[Mira#1] is identified."
        self.run_case([declaration, BIRTH], goal, value="Åbo", cites=[1, 2])
        self.run_case([BIRTH], goal, code="unresolved_type")
        self.run_case(
            [declaration, declaration.replace("person", "city"), BIRTH],
            goal,
            code="unresolved_type",
        )
        goal = PREFIX + "What is the director of the work of person[Mira#1]?"
        self.run_case(
            [
                WRITER.replace("Rain", "Find Me"),
                PREFIX + "work[Find Me] was directed by person[Lin].",
            ],
            goal,
            value="Lin",
            cites=[1, 2],
        )

    def test_split_originals_are_still_challenged(self):
        self.run_case([WRITER, BIRTH, "z" * 1800], value="Åbo", cites=[1, 2])
        self.run_case(
            [WRITER, BIRTH, PREFIX + "person[Mira#1] was born in city[York]" + "x" * 1800],
            code="incomplete",
        )

    def test_ambiguous_unqualified_declarations(self):
        docs = [
            WRITER.replace("person", "unknown"),
            BIRTH,
            PREFIX + "person[Mira#1] is identified.",
        ]
        rival = "city[Mira#1] is identified."
        self.run_case([*docs, rival], code="unresolved_scope")
        for other in (
            rival.replace("city", "person"),
            rival.replace("#1", "#2"),
            PREFIX.replace("E2", "E1") + rival,
        ):
            self.run_case([*docs, other], value="Åbo", cites=[3, 1, 2])
        self.run_case([*docs[:2], rival.replace("city", "person")], code="unresolved_type")

    def test_alias_of_irrelevant_negative_object(self):
        denial = PREFIX + "person[Mira#1] was not born in city[York]."
        alias = PREFIX + "city[York] aliases city[A]."
        self.run_case(
            [WRITER, BIRTH, denial, alias, alias.replace("[A]", "[B]")], value="Åbo", cites=[1, 2]
        )
        self.run_case(
            [WRITER, BIRTH, denial, alias, alias.replace("[A]", "[Åbo]")], code="ambiguous"
        )

    def test_typed_terminal_and_abstention_are_distinct(self):
        goal = PREFIX + "What is the work of person[Mira#1]?"
        for name in ("Find Me", "NONE", "UNKNOWN", "The Story of Us"):
            self.run_case([WRITER.replace("Rain", name)], goal, value=name, cites=[1])

        class No(Script):
            def reply(self, q):
                if q["role"] == "conclude":
                    return "UNKNOWN"
                return super().reply(q)

        self.r.native_factory = No
        self.run_case([WRITER.replace("Rain", "UNKNOWN")], goal, code="indeterminate")

    def test_partial_identity_cannot_prove_distinct_or_unique(self):
        link = "person[Mira#1] aliases person[Mar#8]."
        fork = link.replace("Mar#8", "May#4")
        city = "city[Åbo] aliases city[Turku]."
        rival = BIRTH.replace("Åbo", "Turku")
        for reverse in (False, True):

            def order(docs):
                return docs[::-1] if reverse else docs

            self.run_case(
                order([WRITER, PREFIX + link, BIRTH.replace("Mira#1", "Mar#8"), fork]),
                code="unresolved_scope",
            )
            self.run_case(order([WRITER, BIRTH, rival, city]), code="unresolved_scope")
            self.run_case(
                order([WRITER, BIRTH, rival, PREFIX + city]),
                value="Turku",
                cites=[4, 2] if reverse else [1, 3],
            )
            self.run_case(order([WRITER, BIRTH, rival]), code="disputed")
            goal = PREFIX + "What is the author of work[Rain] or the author of work[Sun]?"
            for label in (PREFIX, ""):
                self.run_case(
                    order([WRITER, label + "person[Lin] did not write work[Sun]."]),
                    goal,
                    value="Mira#1",
                    cites=[2 if reverse else 1],
                )

    def test_nonmonotone_alias_vote_and_new_challenge(self):
        class Hesitate(Script):
            checks = 0

            def reply(self, q):
                if q["role"] == "binding" and q["sources"] == [4]:
                    self.checks += 1
                    if self.checks == 2:
                        return vote
                if q["role"] == "fallback" and q["sources"] == [3] and vote == "FOUND":
                    return vote
                return super().reply(q)

        self.r.native_factory = Hesitate
        docs = [WRITER, BIRTH, BIRTH.replace("Åbo", "Turku")]
        for vote in ("NO", "UNCLEAR"):
            self.run_case(
                [*docs, PREFIX + "city[Åbo] aliases city[Turku]."], code="unverified_binding"
            )
        vote = "FOUND"
        self.run_case(docs, code="unverified_objection")

    def test_incoming_optional_alias_into_a_diamond(self):
        def edge(a, b):
            return PREFIX + f"person[{a}] aliases person[{b}]."

        edges = [edge("Mira#1", "B"), edge("Mira#1", "C"), edge("B", "D"), edge("C", "D")]
        self.run_case(
            [WRITER, BIRTH, *edges, "person[X] aliases person[Mira#1]."], value="Åbo", cites=[1, 2]
        )

    def test_unresolved_type_on_a_negative_branch(self):
        goal = PREFIX + "What is the author of work[Rain] or the author of work[Sun]?"
        denial = PREFIX + "unknown[Lin] did not write work[Sun]."
        self.run_case([WRITER, denial], goal, value="Mira#1", cites=[1])
        self.run_case([WRITER, denial.replace("Sun", "Rain")], goal, value="Mira#1", cites=[1])
        self.run_case(
            [WRITER, denial.replace("Sun", "Rain").replace("Lin", "Mira#1")],
            goal,
            code="unresolved_type",
        )

    def test_unknown_alias_both_endpoints(self):
        docs = [
            WRITER,
            BIRTH,
            PREFIX + "person[Mira#1] is identified.",
            PREFIX + "person[Mar#8] is identified.",
            PREFIX + "unknown[Mira#1] aliases unknown[Mar#8].",
            PREFIX + "person[Mar#8] was born in city[York].",
        ]
        self.run_case(docs, code="disputed")
        self.assertEqual(set(self.r.view(self.rid)["diagnostic"]["spans"]), set(range(1, 7)))
        with self.r.connection(self.rid) as db:
            checks = [
                (i, json.loads(q))
                for i, q in db.execute(
                    "SELECT seq,request FROM ev_turns WHERE role='binding' ORDER BY seq"
                )
            ]
            alias = next(q for i, q in checks if q["sources"] == [5])
            self.assertEqual(
                [q["sources"][0] for i, q in checks if i in alias["parents"]], [1, 3, 4]
            )
        self.run_case(docs[:3] + docs[4:], code="unresolved_type")
        self.run_case([*docs[:4], docs[4].removeprefix(PREFIX), docs[5]], code="unresolved_scope")

    def test_missing_scope_and_references(self):
        self.run_case([WRITER, BIRTH, "She was not born in city[Åbo]."], code="unresolved_scope")
        self.run_case([WRITER, BIRTH, "She was not born in city[York]."], value="Åbo", cites=[1, 2])
        goal = PREFIX + "What is the author of work[Rain]?"
        for name, blocked in (("Lin", False), ("Mira#1", True)):
            docs = [WRITER, f"unknown[{name}] did not write work[Rain]."]
            if blocked:
                self.run_case(docs, goal, code="unresolved_scope")
            else:
                self.run_case(docs, goal, value="Mira#1", cites=[1])
        self.run_case(
            [
                WRITER,
                PREFIX + "person[Mira#1] aliases person[Lin].",
                "unknown[Lin] did not write work[Rain].",
            ],
            goal,
            code="unresolved_scope",
        )

    def test_unrelated_alias_with_shared_label(self):
        for kind in ("city", "unknown"):
            for pair in (
                (kind + "[York]", "unknown[Mira#1]"),
                ("unknown[Mira#1]", kind + "[York]"),
            ):
                docs = [
                    WRITER,
                    BIRTH,
                    PREFIX + "city[Mira#1] is identified.",
                    PREFIX + " aliases ".join(pair) + ".",
                ]
                self.run_case(docs, value="Åbo", cites=[1, 2])
                self.run_case(docs[::-1], value="Åbo", cites=[4, 3])

    def test_measure_before_ambiguous_identity(self):
        goal = PREFIX + "What is the height of person[Mira#1]?"
        height = PREFIX + "person[Mira#1] has height 1.70 m."
        denial = "unknown[Mira#1] does not have height 180 cm."
        for prefix in (PREFIX, ""):
            self.run_case([height, prefix + denial], goal, value="170 cm", cites=[1])
            self.run_case(
                [height, prefix + denial.replace("180", "170")],
                goal,
                code="unresolved_type" if prefix else "unresolved_scope",
            )
        self.run_case(
            [
                height,
                PREFIX + denial.replace("180", "170"),
                PREFIX + "person[Mira#1] is identified.",
            ],
            goal,
            code="disputed",
        )

    def test_scoped_pronoun_checks_compatibility_without_admission(self):
        goal = PREFIX + "What is the birthplace of person[M]?"
        known = PREFIX + "person[M] was born in city[A]."
        same = PREFIX + "She was born in city[A]."
        other = same.replace("city[A]", "city[B]")
        for reverse in (False, True):

            def ordered(pair):
                return pair[::-1] if reverse else pair

            self.run_case(ordered([known, same]), goal, value="A", cites=[2 if reverse else 1])
            with self.r.connection(self.rid) as db:
                self.assertTrue(
                    db.execute("SELECT 1 FROM ev_candidates WHERE subject='She'").fetchone()
                )
                self.assertEqual(
                    db.execute("SELECT count(*) FROM ev_turns WHERE role='binding'").fetchone()[0],
                    1,
                )
            self.run_case(ordered([known, other]), goal, code="unresolved_identity")
            self.run_case(
                ordered([known.replace("[M]", "[L]"), same]), goal, code="unresolved_identity"
            )
            self.run_case(
                ordered([known, same.replace("was born", "was not born")]),
                goal,
                code="unresolved_identity",
            )
            self.run_case(
                ordered([known, other.replace("was born", "was not born")]),
                goal,
                value="A",
                cites=[2 if reverse else 1],
            )

    def test_unresolved_pronoun_cannot_overrule_live_conflict(self):
        goal = PREFIX + "What is the birthplace of person[M]?"
        fact = PREFIX + "person[M] was born in city[A]."
        denial = PREFIX + "person[M] was not born in city[A]."
        raw = "She was not born in city[A]."
        for unresolved in (
            [PREFIX + raw],
            [PREFIX + raw, raw],
            [PREFIX + "unknown[M] was not born in city[A]."],
        ):
            for reverse in (False, True):

                def order(rows):
                    return rows[::-1] if reverse else rows

                with self.subTest(unresolved=unresolved, reverse=reverse):
                    docs = order([fact, denial, *unresolved])
                    self.run_case(docs, goal, code="disputed")
                    spans = self.r.view(self.rid)["diagnostic"]["spans"]
                    self.assertEqual({docs[u - 1] for u in spans}, {fact, denial})
                    self.run_case(
                        order([fact, *unresolved]),
                        goal,
                        code="unresolved_type"
                        if "unknown" in unresolved[0]
                        else "unresolved_identity",
                    )

    def test_pronoun_compatibility_needs_live_object_proof(self):
        class Votes(Script):
            count = 0

            def reply(self, q):
                if q["role"] == "binding" and "city[A] is identified." in q["text"]:
                    self.count += 1
                    if self.count == fail:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Votes
        goal = PREFIX + "What is the birthplace of person[M]?"
        fact = PREFIX + "person[M] was born in city[A]."
        pronoun = PREFIX + "She was born in unknown[A]."
        declaration = PREFIX + "city[A] is identified."
        for reverse in (False, True):

            def order(docs):
                return docs[::-1] if reverse else docs

            with self.subTest(reverse=reverse):
                docs = order([fact, pronoun, declaration])
                fail = 0
                self.run_case(docs, goal, value="A", cites=[docs.index(fact) + 1])
                with self.r.connection(self.rid) as db:
                    self.assertEqual(
                        sorted(
                            json.loads(q)["sources"]
                            for (q,) in db.execute(
                                "SELECT request FROM ev_turns WHERE role='binding'"
                            )
                        ),
                        [[1], [3]],
                    )
                self.run_case(order([fact, pronoun]), goal, code="unresolved_identity")
                self.run_case(
                    order([fact, pronoun.replace("was born", "was not born"), declaration]),
                    goal,
                    code="unresolved_identity",
                )
                fail = 2
                self.run_case(
                    docs + [PREFIX + "city[A] belongs to country[X]."],
                    goal[:-1] + " and the country of unknown[A]?",
                    code="unverified_binding",
                )

    def test_missing_scope_quantity_pronouns(self):
        goal = PREFIX + "What is the height of person[Mira#1]?"
        height = PREFIX + "person[Mira#1] has height 1.70 m."
        self.run_case([height, "She does not have height 170 cm."], goal, code="unresolved_scope")
        self.run_case([height, "She does not have height 180 cm."], goal, value="170 cm", cites=[1])

    def test_repeat_check_reopens_only_affected_disputes(self):
        class Challenge(Script):
            attempts = 0

            def reply(self, q):
                if q["role"] == "binding" and q["sources"] == [2]:
                    self.attempts += 1
                    if self.attempts == 2:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Challenge
        goal = (
            PREFIX
            + "What is the birthplace of person[Mira#1] and the country of the birthplace of person[Mira#1]?"
        )
        docs = [BIRTH, BIRTH.replace("Åbo", "York")]
        self.run_case(docs, goal, code="unverified_binding")
        self.run_case(
            docs + [d.replace("Mira#1", "Lin") for d in docs],
            goal[:-1] + " and the birthplace of person[Lin]?",
            code="disputed",
        )
        self.assertEqual(set(self.r.view(self.rid)["diagnostic"]["spans"]), {3, 4})

    def test_independent_pair_survives_within_same_field(self):
        class Challenge(Script):
            checks = 0

            def reply(self, q):
                if q["role"] == "binding" and q["sources"] == [1]:
                    self.checks += 1
                    if self.checks == 2:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Challenge
        goal = PREFIX + "What is the birthplace of person[Mira#1] and the country of unknown[A]?"
        docs = [
            PREFIX + "city[A] is identified.",
            BIRTH.replace("city[Åbo]", "unknown[A]"),
            BIRTH.replace("Åbo", "Paris"),
            BIRTH.replace("Åbo", "York"),
        ]
        self.run_case(docs, goal, code="disputed")
        self.assertEqual(set(self.r.view(self.rid)["diagnostic"]["spans"]), {3, 4})

    def test_unresolved_alias_with_bare_pronoun(self):
        goal = PREFIX + "What is the author of work[Rain]?"
        denial = PREFIX + "person[Lin] did not write work[Rain]."
        for edge in ("She aliases person[Lin].", "person[Lin] aliases She."):
            self.run_case([WRITER, PREFIX + edge, denial], goal, code="unresolved_scope")
            self.run_case(
                [WRITER, PREFIX + edge, denial.replace("Lin", "Jack")],
                goal,
                value="Mira#1",
                cites=[1],
            )

    def test_unchecked_alias_never_proves_distinctness(self):
        class Unclear(Script):
            def reply(self, q):
                if q["role"] == "binding" and " aliases " in q["text"]:
                    return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Unclear
        records = [
            WRITER,
            BIRTH,
            BIRTH.replace("Åbo", "Turku"),
            PREFIX + "city[Åbo] aliases city[Turku].",
        ]
        for docs in (records, records[::-1]):
            self.run_case(docs, code="unverified_binding")
            self.run_case([*docs, BIRTH.replace("Åbo", "Paris")], code="disputed")
            self.assertIn(5, self.r.view(self.rid)["diagnostic"]["spans"])

    def test_optional_pronoun_fork_and_independent_conflicts(self):
        self.run_case(
            [
                WRITER,
                BIRTH,
                PREFIX + "She aliases person[Lin].",
                PREFIX + "She aliases person[Mar].",
            ],
            code="unresolved_scope",
        )
        self.run_case(
            [
                WRITER,
                BIRTH,
                PREFIX + "person[Mira#1] aliases person[Lin].",
                PREFIX + "She aliases person[Mar].",
            ],
            code="unresolved_scope",
        )
        self.run_case(
            [
                WRITER,
                BIRTH,
                BIRTH.replace("Åbo", "Paris"),
                BIRTH.replace("Åbo", "York"),
                "city[Åbo] aliases city[Paris].",
            ],
            code="disputed",
        )
        self.assertIn(4, self.r.view(self.rid)["diagnostic"]["spans"])

    def test_checked_opposition_independent_of_display_name(self):
        class Half(Script):
            def reply(self, q):
                if q["role"] == "binding":
                    if (
                        "city[A] aliases city[B]" in q["text"]
                        and "Checked connector: city[B]" in q["text"]
                    ):
                        return "UNCLEAR"
                    if withhold and "city[B] aliases city[C]" in q["text"]:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Half
        facts = [
            PREFIX + fact
            for fact in (
                "person[M] was born in city[A].",
                "person[M] was born in city[B].",
                "person[M] was not born in city[C].",
                "city[A] aliases city[B].",
                "city[B] aliases city[C].",
            )
        ]
        goal = PREFIX + "What is the birthplace of person[M]?"
        for docs in (facts, facts[::-1]):
            for withhold in (False, True):
                with self.subTest(docs=docs, withhold=withhold):
                    self.run_case(docs, goal, code="unverified_binding" if withhold else "disputed")
                    if not withhold:
                        spans = self.r.view(self.rid)["diagnostic"]["spans"]
                        self.assertEqual(
                            {docs[u - 1] for u in spans}, {facts[1], facts[2], facts[4]}
                        )

    def test_independent_original_survives_intermediate_spelling(self):
        class Half(Script):
            votes = 0

            def reply(self, q):
                if q["role"] == "binding":
                    text = q["text"]
                    if " aliases " in text and "Checked connector: person[B]" in text:
                        return "UNCLEAR"
                    if "person[A] wrote" in text:
                        self.votes += 1
                        if self.votes == 2:
                            return "UNCLEAR"
                    if withhold and "person[B] wrote" in text:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Half
        facts = [
            PREFIX + fact
            for fact in (
                "person[A] wrote work[Rain].",
                "person[B] wrote work[Rain].",
                "person[A] aliases person[B].",
                "person[B] was born in city[X].",
                "person[B] was not born in city[X].",
            )
        ]
        goal = (
            PREFIX
            + "What is the birthplace of the author of work[Rain] and the author of work[Rain]?"
        )
        for docs in (facts, facts[::-1]):
            for withhold in (False, True):
                with self.subTest(docs=docs, withhold=withhold):
                    self.run_case(docs, goal, code="unverified_binding" if withhold else "disputed")
                    if not withhold:
                        spans = self.r.view(self.rid)["diagnostic"]["spans"]
                        self.assertEqual(
                            {docs[u - 1] for u in spans}, {facts[1], facts[3], facts[4]}
                        )

    def test_raw_dispute_when_alias_not_reestablished(self):
        class Half(Script):
            def reply(self, q):
                if (
                    q["role"] == "binding"
                    and " aliases " in q["text"]
                    and "Checked connector: city[B]" in q["text"]
                ):
                    return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Half
        first = BIRTH.replace("Åbo", "A")
        second = BIRTH.replace("Åbo", "B")
        self.run_case(
            [
                first,
                second,
                second.replace("was born", "was not born"),
                PREFIX + "city[A] aliases city[B].",
            ],
            PREFIX + "What is the birthplace of person[Mira#1]?",
            code="disputed",
        )
        self.assertEqual(set(self.r.view(self.rid)["diagnostic"]["spans"]), {2, 3})

    def test_joint_assignments_in_both_directions(self):
        goal = PREFIX + "What is the author of work[Rain]?"
        first = PREFIX + "She aliases person[X]."
        second = PREFIX + "person[X] aliases They."
        denial = PREFIX + "person[Lin] did not write work[Rain]."
        for reverse in (False, True):

            def order(docs):
                return docs[::-1] if reverse else docs

            self.run_case(
                order([WRITER, denial, first]), goal, value="Mira#1", cites=[3 if reverse else 1]
            )
            self.run_case(order([WRITER, denial, first, second]), goal, code="unresolved_scope")
            docs = [
                WRITER,
                PREFIX + "person[Lin] is identified.",
                PREFIX + "person[Mar] is identified.",
                PREFIX + "person[Mira#1] aliases She.",
            ]
            self.run_case(order(docs), goal, value="Mira#1", cites=[4 if reverse else 1])
            self.run_case(
                order(docs + [PREFIX + "person[Mira#1] aliases They."]),
                goal,
                code="unresolved_scope",
            )

    def test_occurrence_specific_declaration_vote(self):
        class RejectOne(Script):
            def reply(self, q):
                if q["role"] == "binding" and q["sources"] == [uid]:
                    return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = RejectOne
        docs = [PREFIX + "city[A] is identified."] * 2 + [
            BIRTH.replace("city[Åbo]", "unknown[A]"),
            BIRTH.replace("Åbo", "Paris"),
        ]
        for uid in (1, 2):
            self.run_case(
                docs, PREFIX + "What is the birthplace of person[Mira#1]?", code="disputed"
            )
            self.assertEqual(set(self.r.view(self.rid)["diagnostic"]["spans"]), {3 - uid, 3, 4})
            self.run_case(
                docs[:3],
                PREFIX + "What is the birthplace of person[Mira#1]?",
                value="A",
                cites=[3 - uid, 3],
            )

    def test_distinct_consumed_paths_to_same_field(self):
        class Split(Script):
            def reply(self, q):
                if q["role"] == "binding":
                    if " born " in q["text"]:
                        if not hasattr(self, "first_parent"):
                            self.first_parent = q["parents"]
                        first = q["parents"] == self.first_parent
                        if (
                            first != ("city[Åbo]" in q["text"] and "not born" not in q["text"])
                        ) or (remove and not first):
                            return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Split
        for rival in (BIRTH.replace("Åbo", "York"), BIRTH.replace("was born", "was not born")):
            records = [WRITER, WRITER, BIRTH, rival]
            for docs in (records, records[::-1]):
                for remove in (False, True):
                    with self.subTest(docs=docs, remove=remove):
                        self.run_case(docs, code="unverified_binding" if remove else "disputed")
                        if not remove:
                            self.assertEqual(
                                set(self.r.view(self.rid)["diagnostic"]["spans"]), {1, 2, 3, 4}
                            )

            another = WRITER.replace("Rain", "Sun")
            for op in (" or ", " and "):
                goal = GOAL[:-1] + op + "the birthplace of the author of work[Sun]?"
                remove = False
                with self.subTest(op=op, rival=rival):
                    self.run_case([WRITER, another, BIRTH, rival], goal, code="disputed")
                    self.assertEqual(
                        set(self.r.view(self.rid)["diagnostic"]["spans"]), {1, 2, 3, 4}
                    )

    def test_late_positive_reopens_deferred_denial(self):
        class Split(Script):
            def reply(self, q):
                if q["role"] == "binding" and " born " in q["text"]:
                    if not hasattr(self, "first_parent"):
                        self.first_parent = q["parents"]
                    rain = (q["parents"] == self.first_parent) == rain_first
                    denial = "not born" in q["text"]
                    if denial != (rain == deny_rain) or (denial and remove):
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Split
        facts = [
            WRITER,
            WRITER.replace("Rain", "Sun"),
            BIRTH,
            BIRTH.replace("was born", "was not born"),
        ]
        for op in (" or ", " and "):
            for rain_first in (False, True):
                clauses = [
                    "the birthplace of the author of work[" + name + "]" for name in ("Rain", "Sun")
                ]
                goal = PREFIX + "What is " + op.join(clauses if rain_first else clauses[::-1]) + "?"
                for deny_rain in (False, True):
                    for remove in (False, True):
                        with self.subTest(
                            op=op, rain_first=rain_first, deny_rain=deny_rain, remove=remove
                        ):
                            self.run_case(
                                facts, goal, code="unverified_binding" if remove else "disputed"
                            )
                            if not remove:
                                diag = self.r.view(self.rid)["diagnostic"]
                                self.assertEqual(set(diag["spans"]), {1, 2, 3, 4})
                                with self.r.connection(self.rid) as db:
                                    turns = {
                                        i: json.loads(q)
                                        for i, q in db.execute(
                                            "SELECT seq, request FROM ev_turns WHERE role='binding'"
                                        )
                                        if i in diag["checks"]
                                    }
                                    negative = next(
                                        q for q in turns.values() if q["sources"] == [4]
                                    )
                                    self.assertEqual(
                                        [turns[p]["sources"] for p in negative["parents"]],
                                        [[1 if deny_rain else 2]],
                                    )

    def test_same_statement_subject_under_different_query_aliases(self):
        class Split(Script):
            def reply(self, q):
                if q["role"] == "binding":
                    if q["sources"] == [1] and remove:
                        return "UNCLEAR"
                    if q["sources"] in ([2], [3]) and (bool(q["parents"]) != (q["sources"] == [2])):
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Split
        for second in ("was born in city[Y].", "was not born in city[X]."):
            facts = [
                PREFIX + "person[A] aliases person[B].",
                PREFIX + "person[B] was born in city[X].",
                PREFIX + "person[B] " + second,
            ]
            for order in ("AB", "BA"):
                goal = (
                    PREFIX
                    + "What is "
                    + " and ".join("the birthplace of person[" + n + "]" for n in order)
                    + "?"
                )
                for remove in (False, True):
                    with self.subTest(second=second, order=order, remove=remove):
                        self.run_case(
                            facts, goal, code="unverified_binding" if remove else "disputed"
                        )
                        if not remove:
                            diag = self.r.view(self.rid)["diagnostic"]
                            self.assertEqual(set(diag["spans"]), {1, 2, 3})

    def test_independently_checked_alias_bridges_direct_statements(self):
        class Split(Script):
            def reply(self, q):
                if q["role"] == "binding":
                    if " aliases " in q["text"] and remove:
                        return "UNCLEAR"
                    if " born " in q["text"] and q["parents"]:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Split
        for second in ("was born in city[Y].", "was not born in city[X]."):
            for links in (
                ["person[A] aliases person[B]."],
                ["person[A] aliases person[C].", "person[C] aliases person[B]."],
            ):
                facts = [
                    PREFIX + x
                    for x in [*links, "person[A] was born in city[X].", "person[B] " + second]
                ]
                for order in ("AB", "BA"):
                    goal = (
                        PREFIX
                        + "What is "
                        + " and ".join("the birthplace of person[" + n + "]" for n in order)
                        + "?"
                    )
                    for remove in (False, True):
                        with self.subTest(second=second, order=order, remove=remove, links=links):
                            self.run_case(
                                facts, goal, code="unverified_binding" if remove else "disputed"
                            )
                            if not remove:
                                diag = self.r.view(self.rid)["diagnostic"]
                                self.assertEqual(set(diag["spans"]), set(range(1, len(facts) + 1)))

    def test_late_bridge_reopens_other_properties(self):
        class Late(Script):
            def reply(self, q):
                if (
                    q["role"] == "binding"
                    and " aliases " in q["text"]
                    and (remove or not q["parents"])
                ):
                    return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Late
        for second in ("was born in city[Y].", "was not born in city[X]."):
            facts = [
                PREFIX + "person[A] aliases person[B].",
                PREFIX + "person[A] was born in city[X].",
                PREFIX + "person[B] " + second,
                PREFIX + "person[C] has parent person[A].",
            ]
            a, b, c = (
                "the birthplace of person[A]",
                "the birthplace of person[B]",
                "the parent of person[C]",
            )
            for order in ((a, b, c), (c, a, b), (b, a, c), (a, c), (c, a)):
                goal = PREFIX + "What is " + " and ".join(order) + "?"
                for remove in (False, True):
                    with self.subTest(second=second, order=order, remove=remove):
                        self.run_case(
                            facts, goal, code="unverified_binding" if remove else "disputed"
                        )
                        if not remove:
                            diag = self.r.view(self.rid)["diagnostic"]
                            self.assertEqual(set(diag["spans"]), {1, 2, 3, 4})

                            if len(order) == 2:
                                with self.r.connection(self.rid) as db:
                                    turns = {
                                        i: json.loads(q)
                                        for i, q in db.execute(
                                            "SELECT seq, request FROM ev_turns WHERE role='binding'"
                                        )
                                        if i in diag["checks"]
                                    }
                                    rival = next(q for q in turns.values() if q["sources"] == [3])
                                    self.assertEqual(
                                        [turns[p]["sources"] for p in rival["parents"]], [[1]]
                                    )

    def test_late_bridge_resumes_remaining_path(self):
        class Late(Script):
            def reply(self, q):
                if q["role"] == "binding" and " aliases " in q["text"] and not q["parents"]:
                    return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Late
        facts = [
            PREFIX + stmt
            for stmt in (
                "person[A] aliases person[B].",
                "person[B] has parent person[D].",
                "person[C] has parent person[A].",
                "person[D] was born in city[X].",
                "person[D] was born in city[Y].",
            )
        ]
        clauses = ["the birthplace of the parent of person[A]", "the parent of person[C]"]
        for order in (clauses, clauses[::-1]):
            for extra in (False, True):
                with self.subTest(order=order, extra=extra):
                    docs = facts + ([PREFIX + "person[A] has parent person[E]."] if extra else [])
                    self.run_case(
                        docs,
                        PREFIX + "What is " + " and ".join(order) + "?",
                        code="ambiguous" if extra else "disputed",
                    )
                    diag = self.r.view(self.rid)["diagnostic"]
                    self.assertEqual(set(diag["spans"]), {1, 2, 3, 6} if extra else {1, 2, 3, 4, 5})
                    with self.r.connection(self.rid) as db:
                        turns = {
                            i: json.loads(q)
                            for i, q in db.execute(
                                "SELECT seq,request FROM ev_turns WHERE role='binding'"
                            )
                            if i in diag["checks"]
                        }
                        for child, parent in [(2, 1), (1, 3)] + ([] if extra else [(4, 2), (5, 2)]):
                            q = next(q for q in turns.values() if q["sources"] == [child])
                            self.assertEqual(
                                [turns[p]["sources"] for p in q["parents"]], [[parent]]
                            )

    def test_provisional_dispute_does_not_hide_downstream_conflict(self):
        class Withdraw(Script):
            votes = 0

            def reply(self, q):
                if q["role"] == "binding" and q["sources"] == [3]:
                    self.votes += 1
                    if self.votes == 2:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Withdraw
        facts = [
            PREFIX + stmt
            for stmt in (
                "person[A] has parent person[C].",
                "person[A] does not have parent unknown[C].",
                "person[C] is identified.",
                "person[C] was born in city[X].",
                "person[C] was born in city[Y].",
                "person[C] has height 170 cm.",
            )
        ]
        clauses = ["the birthplace of the parent of person[A]", "the height of unknown[C]"]
        for order in (clauses, clauses[::-1]):
            with self.subTest(order=order):
                self.run_case(
                    facts, PREFIX + "What is " + " and ".join(order) + "?", code="disputed"
                )
                diag = self.r.view(self.rid)["diagnostic"]
                self.assertEqual(set(diag["spans"]), {1, 4, 5})
                with self.r.connection(self.rid) as db:
                    turns = {
                        i: json.loads(q)
                        for i, q in db.execute(
                            "SELECT seq,request FROM ev_turns WHERE role='binding'"
                        )
                        if i in diag["checks"]
                    }
                    for child in (4, 5):
                        q = next(q for q in turns.values() if q["sources"] == [child])
                        self.assertEqual([turns[p]["sources"] for p in q["parents"]], [[1]])

    def test_pending_rival_consumes_each_available_bridge(self):
        class Late(Script):
            rival = 0

            def reply(self, q):
                if q["role"] == "binding":
                    if " aliases " in q["text"] and not q["parents"]:
                        return "UNCLEAR"
                    if "person[B] was born" in q["text"]:
                        self.rival += 1
                        if self.rival != accepted:
                            return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Late
        facts = [PREFIX + "person[A] aliases person[B]."] * 2 + [
            PREFIX + stmt
            for stmt in (
                "person[A] was born in city[X].",
                "person[B] was born in city[Y].",
                "person[C] has parent person[A].",
            )
        ]
        clauses = ["the birthplace of person[A]", "the parent of person[C]"]
        for order in (clauses, clauses[::-1]):
            for accepted in (2, 1, None):
                with self.subTest(order=order, accepted=accepted):
                    self.run_case(
                        facts,
                        PREFIX + "What is " + " and ".join(order) + "?",
                        code="disputed" if accepted else "unverified_binding",
                    )
                    with self.r.connection(self.rid) as db:
                        turns = {
                            i: json.loads(q)
                            for i, q in db.execute(
                                "SELECT seq,request FROM ev_turns WHERE role='binding' ORDER BY seq"
                            )
                        }
                        rivals = [q for q in turns.values() if q["sources"] == [4]]
                        self.assertEqual(
                            [[turns[p]["sources"] for p in q["parents"]] for q in rivals],
                            [[[1]], [[2]]],
                        )
                    if accepted:
                        self.assertEqual(
                            set(self.r.view(self.rid)["diagnostic"]["spans"]), {accepted, 3, 4, 5}
                        )

        class LocalFirst(Late):
            def reply(self, q):
                if q["role"] == "binding" and " aliases " in q["text"]:
                    return "YES" if (q["sources"] == [2]) == bool(q["parents"]) else "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = LocalFirst
        for order in (clauses, clauses[::-1]):
            for accepted in (2, None):
                with self.subTest(local=True, order=order, accepted=accepted):
                    self.run_case(
                        facts,
                        PREFIX + "What is " + " and ".join(order) + "?",
                        code="disputed" if accepted else "unverified_binding",
                    )
                    with self.r.connection(self.rid) as db:
                        turns = {
                            i: json.loads(q)
                            for i, q in db.execute(
                                "SELECT seq,request FROM ev_turns WHERE role='binding' ORDER BY seq"
                            )
                        }
                        rivals = [q for q in turns.values() if q["sources"] == [4]]
                        self.assertEqual(
                            [[turns[p]["sources"] for p in q["parents"]] for q in rivals],
                            [[[1]], [[2]]],
                        )
                    if accepted:
                        self.assertEqual(
                            set(self.r.view(self.rid)["diagnostic"]["spans"]), {2, 3, 4, 5}
                        )

    def test_ambiguity_requires_two_live_proofs(self):
        class Withdraw(Script):
            votes = 0

            def reply(self, q):
                if q["role"] == "binding" and q["sources"] == [3]:
                    self.votes += 1
                    if self.votes == 2:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Withdraw
        facts = [
            PREFIX + stmt
            for stmt in (
                "person[A] wrote work[Rain].",
                "unknown[B] wrote work[Rain].",
                "person[B] is identified.",
                "person[B] has height 170 cm.",
            )
        ]
        clauses = ["the author of work[Rain]", "the height of unknown[B]"]
        for order in (clauses, clauses[::-1]):
            for third in (False, True):
                with self.subTest(order=order, third=third):
                    docs = facts + ([PREFIX + "person[C] wrote work[Rain]."] if third else [])
                    self.run_case(
                        docs,
                        PREFIX + "What is " + " and ".join(order) + "?",
                        code="ambiguous" if third else "unverified_binding",
                    )
                    if third:
                        self.assertEqual(set(self.r.view(self.rid)["diagnostic"]["spans"]), {1, 5})

    def test_declared_inverse_opposition(self):
        class Split(Script):
            def reply(self, q):
                if q["role"] == "binding":
                    if q["sources"] == [2] and q["parents"]:
                        return "UNCLEAR"
                    if q["sources"] == [3] and (remove or not q["parents"]):
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Split
        facts = [
            PREFIX + stmt
            for stmt in (
                "work[Rain] is identified.",
                "person[A] wrote work[Rain].",
                "person[A] did not write work[Rain].",
            )
        ]
        clauses = ["the work of person[A]", "the author of unknown[Rain]"]
        for order in (clauses, clauses[::-1]):
            for remove in (False, True):
                with self.subTest(order=order, remove=remove):
                    self.run_case(
                        facts,
                        PREFIX + "What is " + " and ".join(order) + "?",
                        code="unverified_binding" if remove else "disputed",
                    )
                    if not remove:
                        self.assertEqual(
                            set(self.r.view(self.rid)["diagnostic"]["spans"]), {1, 2, 3}
                        )

    def test_alias_fork_needs_two_live_branches(self):
        class Withdraw(Script):
            votes = 0

            def reply(self, q):
                if q["role"] == "binding" and q["sources"] == [3]:
                    self.votes += 1
                    if withdraw and self.votes == 2:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Withdraw
        facts = [
            PREFIX + stmt
            for stmt in (
                "person[A] aliases person[B].",
                "person[A] aliases unknown[C].",
                "person[C] is identified.",
                "person[A] was born in city[X].",
                "person[C] has height 170 cm.",
            )
        ]
        clauses = ["the birthplace of person[A]", "the height of unknown[C]"]
        for order in (clauses, clauses[::-1]):
            for withdraw, extra in ((False, False), (True, False), (True, True)):
                with self.subTest(order=order, withdraw=withdraw, extra=extra):
                    docs = facts + ([PREFIX + "person[A] aliases person[D]."] if extra else [])
                    self.run_case(
                        docs,
                        PREFIX + "What is " + " and ".join(order) + "?",
                        code="unverified_binding" if withdraw and not extra else "ambiguous",
                    )
                    if not withdraw or extra:
                        self.assertEqual(
                            set(self.r.view(self.rid)["diagnostic"]["spans"]),
                            {1, 6} if extra else {1, 2, 3},
                        )

    def test_unchecked_alias_is_not_terminal_evidence(self):
        class Vote(Script):
            def reply(self, q):
                if (
                    q["role"] == "binding"
                    and "person[B] aliases person[C]" in q["text"]
                    and outcome == "unverified_binding"
                ):
                    return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Vote
        goal = PREFIX + "What is the birthplace of person[A]?"
        facts = [
            PREFIX + stmt
            for stmt in (
                "person[A] aliases person[B].",
                "person[A] aliases person[C].",
                "person[A] was born in city[X].",
            )
        ]
        link = "person[B] aliases person[C]."
        for outcome in ("ambiguous", "unverified_binding", "unresolved_scope", None):
            records = facts + (
                []
                if outcome == "ambiguous"
                else [link if outcome == "unresolved_scope" else PREFIX + link]
            )
            for docs in (records, records[::-1]):
                with self.subTest(outcome=outcome, docs=docs):
                    self.run_case(
                        docs, goal, code=outcome, value="X", cites=[docs.index(facts[-1]) + 1]
                    )

    def test_late_alias_changes_terminal_status(self):
        class Late(Script):
            def reply(self, q):
                if (
                    q["role"] == "binding"
                    and "person[B] aliases person[C]" in q["text"]
                    and q["parents"]
                ):
                    return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Late
        facts = [
            PREFIX + stmt
            for stmt in (
                "person[A] aliases person[B].",
                "person[A] aliases person[C].",
                "person[A] was born in city[X].",
                "person[B] has height 170 cm.",
            )
        ]
        clauses = ["the birthplace of person[A]", "the height of person[B]"]
        for order in (clauses, clauses[::-1]):
            for bridge in (False, True):
                with self.subTest(order=order, bridge=bridge):
                    self.run_case(
                        facts + ([PREFIX + "person[B] aliases person[C]."] if bridge else []),
                        PREFIX + "What is " + " and ".join(order) + "?",
                        code="unverified_binding" if bridge else "ambiguous",
                    )
                    if not bridge:
                        self.assertEqual(set(self.r.view(self.rid)["diagnostic"]["spans"]), {1, 2})

    def test_dispute_consumes_each_alternative_declaration(self):
        class Withdraw(Script):
            def reply(self, q):
                if q["role"] == "binding" and q["sources"][0] in votes:
                    uid = q["sources"][0]
                    votes[uid] += 1
                    if votes[uid] == 2:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Withdraw
        goal = PREFIX + "What is the birthplace of person[M]?"
        facts = [PREFIX + "city[A] is identified."] * 2 + [
            PREFIX + "person[M] was born in unknown[A].",
            PREFIX + "person[M] was not born in unknown[A].",
        ]
        for unreliable in ((1,), (2,), (1, 2)):
            with self.subTest(unreliable=unreliable):
                votes = dict.fromkeys(unreliable, 0)
                self.run_case(
                    facts, goal, code="disputed" if len(unreliable) == 1 else "unverified_binding"
                )
                if len(unreliable) == 1:
                    reliable = 3 - unreliable[0]
                    diag = self.r.view(self.rid)["diagnostic"]
                    self.assertEqual(set(diag["spans"]), {reliable, 3, 4})
                    with self.r.connection(self.rid) as db:
                        turns = {
                            seq: json.loads(request)
                            for seq, request in db.execute(
                                "SELECT seq,request FROM ev_turns WHERE role='binding'"
                            )
                            if seq in diag["checks"]
                        }
                        for uid in (3, 4):
                            call = next(q for q in turns.values() if q["sources"] == [uid])
                            self.assertEqual(
                                [turns[t]["sources"] for t in call["parents"]], [[reliable]]
                            )

    def test_publication_and_missing_prefix_recheck(self):
        class Withdraw(Script):
            checks = 0

            def reply(self, q):
                if q["role"] == "binding" and q["sources"] == [uid]:
                    self.checks += 1
                    if self.checks == 2:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Withdraw
        docs = [PREFIX + "person[Mira#1] is identified."] * 2 + [
            WRITER.replace("person", "unknown"),
            BIRTH.replace("person", "unknown"),
        ]
        for uid in (1, 2):
            for goal in (GOAL, GOAL.replace("the birthplace", "the country of the birthplace")):
                with self.subTest(goal=goal, uid=uid):
                    self.run_case(docs, goal, code="unverified_binding")
                    with self.r.connection(self.rid) as db:
                        self.assertTrue(
                            db.execute(
                                "SELECT 1 FROM ev_obligations WHERE kind='reopened'"
                            ).fetchone()
                        )
                        self.assertFalse(
                            db.execute("SELECT 1 FROM ev_turns WHERE role='conclude'").fetchone()
                        )

    def test_recheck_every_missing_alternative(self):
        class Withdraw(Script):
            checks = 0

            def reply(self, q):
                if q["role"] == "binding" and q["sources"] == [uid]:
                    self.checks += 1
                    if self.checks == 2:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Withdraw
        records = [PREFIX + "person[M] is identified."] * 2 + [
            PREFIX + "unknown[M] wrote work[Rain].",
            PREFIX + "person[M] has height 170 cm.",
        ]
        rain = "the birthplace of the author of work[Rain]"
        other = "the birthplace of person[L]"
        uid = 1
        for choice in ([rain, other], [other, rain]):
            goal = PREFIX + "What is " + " or ".join(choice) + " and the height of unknown[M]?"
            for docs in (records + [PREFIX + "person[L] was born in city[A]."], records):
                with self.subTest(choice=choice, count=len(docs)):
                    self.run_case(docs, goal, code="unverified_binding")
                    with self.r.connection(self.rid) as db:
                        self.assertTrue(
                            db.execute(
                                "SELECT 1 FROM ev_obligations WHERE kind='reopened'"
                            ).fetchone()
                        )
                        self.assertFalse(
                            db.execute("SELECT 1 FROM ev_turns WHERE role='conclude'").fetchone()
                        )

        goal = PREFIX + "What is " + rain + " or " + other + " and the height of unknown[M]?"
        extra = records + [
            PREFIX + "person[L] was born in city[A].",
            PREFIX + "city[A] was born in person[M].",
        ]
        for docs in (extra, extra[::-1]):
            uid = docs.index(records[0]) + 1
            with self.subTest(reversal=docs):
                self.run_case(docs, goal, code="unverified_binding")

    def test_parallel_alias_preserves_independent_dispute(self):
        class Withdraw(Script):
            checks = 0

            def reply(self, q):
                if q["role"] == "binding" and q["sources"] == [1]:
                    self.checks += 1
                    if self.checks == 2:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Withdraw
        goal = PREFIX + "What is the birthplace of person[M] and the height of unknown[Y]?"
        aliases = [
            PREFIX + "person[M] aliases unknown[Y].",
            PREFIX + "person[M] aliases person[Y].",
        ]
        for links in (aliases, aliases[::-1]):
            for extra in ([], [PREFIX + "person[Y] aliases person[Z]."]):
                with self.subTest(links=links, extra=extra):
                    name = "Z" if extra else "Y"
                    docs = (
                        [PREFIX + "person[Y] is identified."] * 2
                        + links
                        + [
                            PREFIX + "person[M] was born in city[A].",
                            PREFIX + f"person[{name}] was born in city[B].",
                            PREFIX + "person[Y] has height 170 cm.",
                            *extra,
                        ]
                    )
                    self.run_case(docs, goal, code="disputed")
                    spans = self.r.view(self.rid)["diagnostic"]["spans"]
                    self.assertEqual(
                        set(spans), {docs.index(aliases[1]) + 1, 5, 6} | ({8} if extra else set())
                    )

    def test_single_assignment_must_match_both_endpoints(self):
        goal = PREFIX + "What is the parent of person[M]?"
        common = [
            PREFIX + "person[M] has parent person[A].",
            PREFIX + "person[X] does not have parent person[Y].",
        ]
        edge = PREFIX + "She aliases They."
        self.run_case([*common, edge], goal, value="A", cites=[1])
        self.run_case([*common, edge, edge], goal, code="unresolved_scope")

    def test_recheck_equivalence_used_for_uniqueness(self):
        class Third(Script):
            checks = 0

            def reply(self, q):
                if q["role"] == "binding" and q["sources"] == [1]:
                    self.checks += 1
                    if self.checks == 3:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Third
        docs = [PREFIX + "city[B] is identified."] * 2 + [
            BIRTH.replace("Åbo", "A"),
            BIRTH.replace("Åbo", "B"),
            PREFIX + "city[A] aliases unknown[B].",
            PREFIX + "city[B] belongs to country[C].",
        ]
        goal = PREFIX + "What is the birthplace of person[Mira#1] and the country of unknown[B]?"
        self.run_case(docs, goal, code="unverified_binding")

    def test_wildcard_has_one_type_per_occurrence(self):
        goal = PREFIX + "What is the birthplace of person[M]?"
        edge = PREFIX + "It aliases They."
        facts = [
            PREFIX + "person[M] was born in city[A].",
            PREFIX + "person[X] was not born in city[B].",
        ]
        for reverse in (False, True):
            single = [*facts, edge]
            double = [*single, edge]
            self.run_case(
                single[::-1] if reverse else single, goal, value="A", cites=[3 if reverse else 1]
            )
            self.run_case(double[::-1] if reverse else double, goal, code="unresolved_scope")

    def test_exclusion_requires_live_declaration(self):
        goal = PREFIX + "What is the birthplace of person[M]?"
        facts = [
            PREFIX + "person[M] was born in city[A].",
            PREFIX + "person[M] was born in city[B].",
            PREFIX + "unknown[A] aliases city[B].",
            PREFIX + "person[A] is identified.",
        ]
        for reverse in (False, True):
            docs = facts[::-1] if reverse else facts
            uid = 1 if reverse else 4

            class Check(Script):
                fail = 0
                count = 0

                def reply(self, q):
                    if q["role"] == "binding" and q["sources"] == [uid]:
                        self.count += 1
                        if self.count == self.fail:
                            return "UNCLEAR"
                    return super().reply(q)

            self.r.native_factory = Check
            self.run_case(docs, goal, code="disputed")
            expected = {1, 3, 4} if reverse else {1, 2, 4}
            self.assertEqual(set(self.r.view(self.rid)["diagnostic"]["spans"]), expected)
            Check.fail = 1
            self.run_case(docs, goal, code="unverified_binding")
            Check.fail = 2
            self.run_case(
                docs, goal[:-1] + " and the birthplace of unknown[A]?", code="unverified_binding"
            )

    def test_competing_declaration_on_exclusion(self):
        goal = PREFIX + "What is the birthplace of person[M]?"
        facts = [
            PREFIX + "person[M] was born in city[A].",
            PREFIX + "person[M] was born in city[B].",
            PREFIX + "unknown[A] aliases city[B].",
            PREFIX + "person[A] is identified.",
            "city[A] is identified.",
        ]
        for docs in (facts, facts[::-1]):
            self.run_case(docs, goal, code="unresolved_scope")

    def test_unrelated_exclusion_never_invalidates_publication(self):
        class Check(Script):
            count = 0

            def reply(self, q):
                if q["role"] == "binding" and "work[X] is identified." in q["text"]:
                    self.count += 1
                    if self.count == 2:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Check
        goal = PREFIX + "What is the birthplace of person[M]?"
        facts = [
            PREFIX + "person[M] was born in city[A].",
            PREFIX + "unknown[X] aliases unknown[Y].",
            PREFIX + "work[X] is identified.",
        ]
        for docs in (facts, facts[::-1]):
            self.run_case(docs, goal, value="A", cites=[docs.index(facts[0]) + 1])
            with self.r.connection(self.rid) as db:
                self.assertEqual(
                    db.execute("SELECT count(*) FROM ev_turns WHERE role='binding'").fetchone()[0],
                    1,
                )

    def test_exclusion_across_unvisited_middle(self):
        goal = PREFIX + "What is the birthplace of person[M]?"
        facts = [
            PREFIX + "person[M] was born in city[A].",
            PREFIX + "person[M] was born in city[B].",
            PREFIX + "unknown[A] aliases city[X].",
            PREFIX + "city[X] aliases city[Y].",
            PREFIX + "unknown[B] aliases city[Y].",
            PREFIX + "person[A] is identified.",
            PREFIX + "work[B] is identified.",
        ]
        self.run_case(facts, goal, code="disputed")
        spans = self.r.view(self.rid)["diagnostic"]["spans"]
        self.assertIn(set(spans), ({1, 2, 6}, {1, 2, 7}))

    def test_live_exclusion_replaces_withdrawn_cut(self):
        class Withdraw(Script):
            def reply(self, q):
                if q["role"] == "binding" and q["sources"][0] in affected:
                    uid = q["sources"][0]
                    affected[uid] += 1
                    if affected[uid] == 2:
                        return "UNCLEAR"
                return super().reply(q)

        self.r.native_factory = Withdraw
        facts = [
            PREFIX + fact
            for fact in (
                "person[M] was born in city[A].",
                "person[M] was born in city[B].",
                "unknown[A] aliases city[X].",
                "unknown[B] aliases city[X].",
                "person[A] is identified.",
                "person[B] is identified.",
                "person[B] has height 170 cm.",
                "person[A] has height 180 cm.",
            )
        ]
        for docs in (facts, facts[::-1]):
            for removed in ((5,), (4,), (4, 5)):
                with self.subTest(docs=docs, removed=removed):
                    affected = {docs.index(facts[i]) + 1: 0 for i in removed}
                    goal = (
                        PREFIX
                        + "What is the birthplace of person[M] and the height of unknown[B] and the height of unknown[A]?"
                    )
                    self.run_case(
                        docs, goal, code="unverified_binding" if len(removed) == 2 else "disputed"
                    )
                    if len(removed) == 1:
                        spans = self.r.view(self.rid)["diagnostic"]["spans"]
                        self.assertEqual(
                            {docs[u - 1] for u in spans},
                            {facts[0], facts[1], facts[9 - removed[0]]},
                        )

    def test_unqualified_alias_has_one_type_per_occurrence(self):
        goal = PREFIX + "What is the birthplace of person[M]?"
        edge = "unknown[M] aliases unknown[X]."
        facts = [
            PREFIX + "person[M] was born in city[M].",
            PREFIX + "person[X] was not born in city[X].",
        ]
        for reverse in (False, True):
            single = [*facts, edge]
            double = [*single, edge]
            self.run_case(
                single[::-1] if reverse else single, goal, value="M", cites=[3 if reverse else 1]
            )
            self.run_case(double[::-1] if reverse else double, goal, code="unresolved_scope")

    def test_stop_pricing_after_proven_over_budget(self):
        from myrmia import relations

        goal = PREFIX + "What is the birthplace of person[M]?"
        docs = [PREFIX + "person[M] aliases person[Y]."] * 3 + [
            PREFIX + "person[Y] was born in city[B]."
        ]
        self.run_case(docs, goal, value="B", cites=[1, 4])
        with self.r.connection(self.rid) as db:
            cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
            choice = relations.select(db, cfg)
            price = relations.required_calls(db, cfg, choice, lambda: None)
            self.assertGreater(price, 6)
            self.assertEqual(
                relations.required_calls(db, dict(cfg, max_calls=2), choice, lambda: None), 3
            )
            self.assertEqual(relations.required_calls(db, cfg, choice, lambda: None), price)

    def test_negative_at_an_intermediate_hop(self):
        rival = PREFIX + "person[Mira#1] did not write work[Rain]."
        for order in ([WRITER, rival, BIRTH], [rival, WRITER, BIRTH]):
            self.run_case(order, code="disputed")
            with self.r.connection(self.rid) as db:
                diag = json.loads(db.execute("SELECT result FROM ev_meta").fetchone()[0])
                self.assertEqual(set(diag["spans"]), {1, 2})
        self.run_case([WRITER, rival.replace("Mira#1", "Mira#2"), BIRTH], value="Åbo", cites=[1, 3])

    def test_changed_source_requires_new_negative_lookup(self):
        self.run_case([WRITER], code="missing_dependency")
        self.run_case([WRITER, BIRTH], value="Åbo", cites=[1, 2])
        self.run_case([WRITER, BIRTH.replace("Åbo", "Lima")], value="Lima", cites=[1, 2])

    def test_posting_loss_and_stale_index(self):
        for replacement in ([], [800, 2, 2]):
            with patch.object(occurrences, "postings", return_value=iter(replacement)):
                self.run_case([WRITER, BIRTH], value="Åbo", cites=[1, 2])
            self.assertEqual(ledger.replay(self.r, self.rid)["status"], "complete")

    def test_replay_reconstructs_the_original_binding(self):
        self.run_case([WRITER, BIRTH], value="Åbo", cites=[1, 2])
        with self.r.connection(self.rid) as db:
            cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
            for sql in (
                "UPDATE ev_candidates SET predicate='height' WHERE unit=2",
                "UPDATE ev_candidates SET scope='other' WHERE unit=2",
                "UPDATE ev_candidates SET producer='other'",
                "DELETE FROM ev_occurrences WHERE unit=1",
                "UPDATE ev_candidates SET subject='city[Mira#1]' WHERE unit=1",
            ):
                db.execute(sql)
                with self.assertRaisesRegex(ValueError, "occurrence|candidate"):
                    occurrences.index(db, cfg, verify=True)
                db.rollback()
            db.execute("UPDATE ev_revisions SET parents='[]' WHERE parents<>'[]'")
            with self.assertRaisesRegex(ValueError, "ev_revisions"):
                ledger.closure(db, cfg, None)
            db.rollback()
            db.execute(
                "UPDATE ev_turns SET request=json_set(request,'$.parents',json('[]')) WHERE role='binding' AND seq=(SELECT max(seq) FROM ev_turns WHERE role='binding')"
            )
            with self.assertRaisesRegex(ValueError, "inference input"):
                ledger.closure(db, cfg, None)


class Ordinary(Checks, unittest.TestCase):
    scheduler = "ordinary"
    prose = [[1, 6, 2], [3, 4, 5], [7]]
    first = [5, 3, 2]


class Linked(Checks, unittest.TestCase):
    scheduler = "linked"
    prose = [[1, 2, 4], [6, 3, 5], [7]]
    first = [5, 2, 3]


class OptionalAliases(unittest.TestCase):
    def test_all_three_name_graphs(self):
        from collections import defaultdict
        from itertools import permutations, product
        from myrmia.bindings import possible_fork

        def oracle(root, required, optional):
            for present in product((False, True), repeat=len(optional)):
                arcs = required + tuple(edge for edge, take in zip(optional, present) if take)
                group = {root}
                while True:
                    previous = len(group)
                    for a, b in arcs:
                        if group.intersection((a, b)):
                            group.update((a, b))
                    if len(group) == previous:
                        break
                if len(group - {a for a, b in arcs}) > 1:
                    return True
            return False

        edges = list(permutations("ABC", 2))
        for labels in product((0, 1, 2), repeat=len(edges)):
            req = tuple(e for e, label in zip(edges, labels) if label == 1)
            opt = tuple(e for e, label in zip(edges, labels) if label == 2)
            adjacency = defaultdict(set)
            for a, b in req + opt:
                adjacency[a].add(b)
            terminals = set("ABC") - {a for a, b in req}
            for root in "ABC":
                expected = oracle(root, req, opt)
                self.assertEqual(
                    possible_fork(root, adjacency, terminals), expected, (root, req, opt)
                )

    def test_joint_assignment_oracle(self):
        from itertools import product
        from myrmia.bindings import alias_options

        names = set("ABC")

        def options(a, b):
            return [None] + [
                (i, j) for i in ([a] if a else names) for j in ([b] if b else names) if i != j
            ]

        def oracle(root, fixed, maybe, slots):
            possible = set()
            fork = False
            for assignment in product([None, *maybe], *(options(*pair) for pair in slots)):
                edges = fixed | {e for e in assignment if e}
                group = {root}
                for _ in names:
                    for a, b in edges:
                        if a in group or b in group:
                            group.update((a, b))
                possible.update(group)
                fork |= len(group - {a for a, b in edges}) > 1
            return possible, fork

        patterns = [(None, x) for x in "ABC"] + [(x, None) for x in "ABC"] + [(None, None)]
        for slots in product(patterns, repeat=2):
            for fixed, maybe in ((set(), set()), ({("A", "B")}, set()), (set(), {("B", "C")})):
                for root in "ABC":
                    self.assertEqual(
                        alias_options(root, fixed, maybe, slots, names),
                        oracle(root, fixed, maybe, slots),
                        (root, fixed, maybe, slots),
                    )
