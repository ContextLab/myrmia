"""Synthetic end-to-end controls with independent, deliberately optimistic model votes."""

from itertools import permutations, product
import io
import json
import unittest

from myrmia import measurements, evidence_views, formal, ledger
from tests import test_measured_answers

SOURCE = "The broadcast might have lasted eleven minutes."
ACTUAL = "How long did the broadcast last?"
OPEN = "How long might the broadcast have lasted?"
HISTORY = "What duration was suggested?"


class ScopeReader(unittest.TestCase):
    read = test_measured_answers.Measurements.read

    def test_answers_preserve_scope_under_standalone_delivery(self):
        for question in (ACTUAL, OPEN, HISTORY):
            for answer in ("11 minutes", "Possibly 11 minutes", "11 minutes was suggested"):
                ok = (question, answer) in (
                    (OPEN, "Possibly 11 minutes"),
                    (HISTORY, "11 minutes was suggested"),
                )
                with self.subTest(q=question, a=answer):
                    reader, rid, _ = self.read(question, [SOURCE], answer, publish=ok)
                    if not ok:
                        with self.assertRaises(ValueError):
                            evidence_views.download(
                                reader, rid, "markdown", lambda *a: None, lambda b: None
                            )
                        continue
                    out = io.BytesIO()
                    evidence_views.download(reader, rid, "markdown", lambda *a: None, out.write)
                    self.assertEqual(out.getvalue().decode(), reader.view(rid)["answer"])
                    with reader.connection(rid) as db:
                        cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
                        row = db.execute(
                            "SELECT * FROM ev_decisions WHERE state='SUPPORTED'"
                        ).fetchone()
                        self.assertTrue(formal.vertex(db, row)[2])
                        witness = measurements.audit(db, cfg, answer, json.loads(row["sources"]))[0]
                        self.assertEqual(
                            witness["scope"]["mode"], "open" if question == OPEN else "suggested"
                        )
                        self.assertEqual(
                            witness["scope"]["span"], [0, len(SOURCE.rstrip(".").encode())]
                        )
                        db.execute(
                            "UPDATE ev_obligations SET revision=? WHERE kind='measurement'",
                            ("0" * 64,),
                        )
                        with self.assertRaisesRegex(ValueError, "Changed field receipt"):
                            formal.vertex(db, row)
                    with self.assertRaises(ValueError):
                        ledger.replay(reader, rid)

    def test_operator_strength_and_unit_transformations(self):
        for verb, (answer, ok) in product(
            ("may have lasted", "might have lasted", "possibly lasted"),
            (
                ("Possibly 660 seconds", True),
                ("660 seconds", False),
                ("Possibly 660 ms", False),
                ("Possibly 660", False),
            ),
        ):
            with self.subTest(verb=verb, answer=answer):
                self.read(
                    "How long might the broadcast have lasted in seconds?",
                    [f"The broadcast {verb} eleven minutes."],
                    answer,
                    publish=ok,
                )
        self.read(
            "What duration was suggested, in seconds?",
            [SOURCE],
            "660 seconds was suggested",
            publish=True,
        )
        self.read(
            "How long might the broadcast have lasted? Answer verbatim.",
            [SOURCE],
            "Possibly 11 minutes",
        )
        self.read(
            "How long might the broadcast have lasted in minutes? Return digits only.",
            [SOURCE],
            "Possibly 11 minutes",
        )
        self.read(OPEN, ["The broadcast lasted eleven minutes."], "Possibly 11 minutes")
        self.read(HISTORY, ["The broadcast lasted eleven minutes."], "11 minutes was suggested")
        self.read(ACTUAL, ["The broadcast lasted eleven minutes."], "11 minutes", publish=True)

    def test_actual_suggested_open_and_uncited_correction(self):
        docs = ("A might have lasted eleven minutes.", "A lasted 12 minutes.")
        for order in permutations(docs):
            both = "A,B"
            possible = "A" if order == docs else "B"
            for question, answer, cite, ok in [
                ("How long did A last?", "12 minutes", both, True),
                ("How long did A last?", "11 minutes", possible, False),
                ("What possible duration was given for A?", "11 minutes was suggested", both, True),
                ("What possible duration was given for A?", "11 minutes", possible, False),
                ("What possible duration was given for A?", "Possibly 11 minutes", possible, False),
                ("How long might A have lasted?", "Possibly 11 minutes", possible, False),
                ("How long might A have lasted?", "Possibly 11 minutes", both, False),
                ("Which duration is still possible for A?", "Possibly 11 minutes", possible, False),
                ("How long did A last?", "12 minutes", possible, False),
            ]:
                with self.subTest(order=order, q=question, a=answer, cite=cite):
                    self.read(question, order, answer, cite=cite, publish=ok)
        two = ["A might have lasted eleven minutes.", "A may have lasted twelve minutes."]
        for v in (11, 12):
            self.read(
                "Give one possible duration for A.",
                two,
                f"{v} minutes was suggested",
                cite="A,B",
                publish=True,
            )
        self.read("Which durations were suggested?", two, "11 minutes was suggested")

    def test_subject_assignment_is_independent_of_value_and_order(self):
        for docs in permutations(("A lasted eleven minutes.", "B lasted 12 minutes.")):
            for q in (
                "How long did A last and how long did B last?",
                "Give the duration of A and the duration of B.",
            ):
                for candidate, ok in (
                    ("660 s; 12 minutes", True),
                    ("12 min; 11 min", False),
                    ("11 min; 11 min", False),
                ):
                    with self.subTest(docs=docs, q=q, candidate=candidate):
                        self.read(q, docs, candidate, publish=ok, cite="A,B", fields="MATCH,MATCH")
        self.read(
            "How long did A last?",
            ["A lasted 11 minutes. B might have lasted 12 minutes."],
            "11 minutes",
            publish=True,
        )
        self.read(
            "How long did A last?", ["A lasted 11 minutes.", "A lasted 12 minutes."], "11 minutes"
        )
        self.read("How long did A last?", ["B lasted 11 minutes."], "11 minutes")
        self.read("How long did A last?", ["It lasted 11 minutes."], "11 minutes")
        self.read(
            "Give the title and possible duration of A.",
            ["The title is Dawn. A might have lasted eleven minutes."],
            "Dawn; 11 minutes was suggested",
            fields="MATCH,MATCH",
            publish=True,
        )
        self.read(
            "What is the duration code?", ["The duration code is 0009."], "0009", publish=True
        )

    def test_ambiguous_or_unsupported_scope_fails_closed(self):
        for src in (
            "Mira said the broadcast might have lasted eleven minutes.",
            "If confirmed, the broadcast lasted eleven minutes.",
            "The broadcast might not have lasted eleven minutes.",
            "The broadcast lasted eleven minutes, possibly.",
            "The broadcast might have lasted about eleven minutes.",
        ):
            for q, answer in ((ACTUAL, "11 minutes"), (OPEN, "Possibly 11 minutes")):
                with self.subTest(src=src, q=q):
                    self.read(q, [src], answer)
        self.read(
            "How long did May run?", ["May ran for eleven minutes."], "11 minutes", publish=True
        )
        self.read(
            ACTUAL, ["In May, the broadcast lasted eleven minutes."], "11 minutes", publish=True
        )
        for q in (
            "How long might A and B both have lasted?",
            "How long might A have lasted? How long might B have lasted?",
        ):
            multiple = q.count("?") == 2
            self.read(
                q,
                ["A might have lasted eleven minutes. B might have lasted eleven minutes."],
                "; ".join(["Possibly 11 minutes"] * (2 if multiple else 1)),
                fields="MATCH,MATCH" if multiple else "MATCH",
            )

    def test_clipping_legacy_and_retry(self):
        old = dict(goal=ACTUAL, revision=26, format="answer")
        cut = measurements.Passage(
            1, 1, 19, "have lasted eleven minutes.", "The broadcast might ", "", False, False
        )
        for revision, accepted in ((26, True), (27, False)):
            req = measurements.requests(dict(old, revision=revision))[0]
            self.assertEqual(
                measurements.binding(req, "11 minutes", [cut])["status"] == "bound", accepted
            )
        key = ledger.decision_keys(dict(old, goal=OPEN, revision=27))
        self.assertEqual(key("Possibly 11 minutes"), key("possibly 660 seconds"))
        self.assertNotEqual(key("Possibly 11 minutes"), key("11 minutes"))

    def test_rejected_draft_stays_private_after_successful_retry(self):
        attempts = iter(["011.000 minutes", "Possibly 660 seconds"])
        reader, rid, _ = self.read(
            OPEN, [SOURCE, "News at noon."], lambda q: next(attempts), publish=True
        )
        self.assertEqual(reader.view(rid)["answer"].splitlines()[0], "Possibly 660 seconds")
        pages = [reader.trace(rid), reader.view(rid)]
        for kind in ("decisions", "dissent", "issues", "calls"):
            page = evidence_views.page(reader, rid, kind)
            pages.append(page)
            if kind in ("decisions", "calls"):
                for item in page["items"]:
                    pages.append(evidence_views.page(reader, rid, kind[:-1], key=item["id"]))
        self.assertNotIn("011.000", json.dumps(pages))
        self.assertIn("unbound measurement", json.dumps(pages))

    def test_complete_heads_and_subjects(self):
        for question in (
            "What total duration was suggested for A?",
            "What potential elapsed time was given for A?",
            "What possible elapsed time was given for A?",
            "What amount of time did A take?",
        ):
            with self.subTest(q=question):
                self.read(question, ["A might have lasted eleven minutes."], "11 minutes")
        self.read(
            "What is the name and what total duration was suggested for A?",
            ["The name is Dawn. A might have lasted 11 minutes."],
            "Dawn; 11 minutes",
            fields="MATCH,MATCH",
        )
        for question in (
            "How many minutes did A last?",
            "Give A's duration.",
            "What was A’s duration?",
            "How much time did A take?",
        ):
            with self.subTest(q=question):
                self.read(question, ["B lasted 11 minutes."], "11 minutes")
                self.read(question, ["A lasted 11 minutes."], "11 minutes", publish=True)
        for question in (
            "How long did A and B last?",
            "Give the duration of A and B.",
            "How long did A or B last?",
        ):
            self.read(question, ["A lasted 11 minutes."], "11 minutes")
        for question in (
            "How many minutes might A have lasted?",
            "How much time might A have taken?",
        ):
            self.read(question, ["B might have lasted 11 minutes."], "11 minutes was suggested")
            self.read(
                question, ["A might have lasted 11 minutes."], "Possibly 11 minutes", publish=True
            )
        for instruction in ("Answer with only a number.", "Answer with just the number."):
            self.read(OPEN + " " + instruction, [SOURCE], "Possibly 11 minutes")

    def test_no_implicit_factual_reading(self):
        for src in (
            "A lasted 11 minutes?",
            "A lasted 11 minutes according to Mira.",
            "A lasted 11 minutes on average.",
            "A weighed 11 minutes.",
            "A was 11 minutes late.",
            "A took 11 minutes to set up.",
        ):
            with self.subTest(src=src):
                self.read("How long did A last?", [src], "11 minutes")
        for src in (
            "The broadcast didn't last",
            "The broadcast couldn't have lasted",
            "It is false that the broadcast lasted",
            "Mira thought the broadcast lasted",
            "The broadcast appears to have lasted",
        ):
            with self.subTest(src=src):
                self.read(ACTUAL, [src + " 11 minutes."], "11 minutes")

    def test_inventory_does_not_ignore_unparsed_or_split_rivals(self):
        for amount in ("an hour", "½ hour", "one hundred minutes", "12½ minutes", "12\n\nminutes"):
            for mode, question, answer in [
                ("lasted", "How long did A last?", "11 minutes"),
                ("might have lasted", "How long might A have lasted?", "Possibly 11 minutes"),
            ]:
                with self.subTest(amount=amount, mode=mode):
                    self.read(question, [f"A {mode} 11 minutes.", f"A lasted {amount}."], answer)
        for question in (
            "Which duration is still possible for A?",
            "What duration remains possible for A?",
        ):
            self.read(
                question,
                ["A might have lasted 11 minutes.", "A might have lasted 12 minutes."],
                "Possibly 11 minutes",
            )

    def test_contract_does_not_drop_a_predicate_or_qualifier(self):
        for q in (
            "What was suggested for the duration of A?",
            "What number of minutes did A last?",
        ):
            self.read(q, ["A might have lasted 11 minutes."], "11 minutes")
        for q, text in [
            ("How long has A lasted?", "B lasted 11 minutes."),
            ("How long did A last?", "A spoke for 11 minutes."),
            ("How long did A not last?", "A lasted 11 minutes."),
        ]:
            self.read(q, [text], "11 minutes")
        for q in (
            "How long might A have spoken?",
            "How long might A have lasted? Only give the number.",
        ):
            self.read(q, ["A might have lasted 11 minutes."], "Possibly 11 minutes")
        for modifier in (
            "almost",
            "nearly",
            "presumably",
            "purportedly",
            "rarely",
            "usually",
            "hardly",
        ):
            self.read(ACTUAL, [f"The broadcast {modifier} lasted 11 minutes."], "11 minutes")
        for amount in ("an hour", "½ hour", "12½ minutes", "twelve and a half minutes"):
            self.read(
                ACTUAL,
                ["The broadcast lasted eleven minutes.", f"The broadcast lasted {amount}."],
                "11 minutes",
                cite="A,B",
            )
        for other in ("Running time of A was 00:12:00 (hh:mm:ss).", "A did not last that long."):
            self.read(
                "How long might A have lasted?",
                ["A might have lasted eleven minutes.", other],
                "Possibly 11 minutes",
            )
        key = ledger.decision_keys(dict(goal=OPEN, revision=27, format="answer"))
        for original in (
            "Possibly  11 minutes",
            "Possibly 11 minutes.",
            "Possibly 11 min.",
            "Perhaps 11 minutes",
        ):
            self.assertEqual(key(original), key("Possibly 660 seconds"))

    def test_prior_objection_survives_rewording_and_conversion(self):
        for first in (
            "Possibly  11 minutes",
            "Possibly 11 minutes.",
            "Possibly 11 min.",
            "Perhaps 11 minutes",
        ):
            answers = iter((first, "Possibly 660 seconds"))
            support = iter(("CONTRADICTED", "SUPPORTED"))
            with self.subTest(first=first):
                reader, rid, _ = self.read(
                    OPEN,
                    [SOURCE, "News at noon."],
                    lambda q: next(answers),
                    support=lambda q: next(support),
                )
                with reader.connection(rid) as db:
                    self.assertEqual(
                        [
                            row[0]
                            for row in db.execute("select state from ev_decisions order by id")
                        ],
                        ["CONTRADICTED", "prior objection"],
                    )

    def test_event_contract_requires_known_action_and_subject(self):
        for q in (
            "How long did event A last?",
            "What was the duration of event A?",
            "How long did “A” last?",
            "For A, how long did it last?",
        ):
            self.read(q, ["B lasted 11 minutes."], "11 minutes")
        for q in ("How long did A stay in second place?", "How long did A swim?"):
            self.read(q, ["A lasted 11 minutes."], "11 minutes")
        self.read(
            "How long did A stay in second place?",
            ["A stayed in second place for 11 minutes."],
            "11 minutes",
            publish=True,
        )
        self.read(
            "How long might A have stayed in second place?",
            ["A might have lasted 11 minutes."],
            "Possibly 11 minutes",
        )
        for other in (
            "Correction: A was 00:12:00 (hh:mm:ss).",
            "Correction: A was shorter than that.",
        ):
            self.read(
                "How long might A have lasted?",
                ["A might have lasted 11 minutes.", other],
                "Possibly 11 minutes",
            )
            self.read("How long did A last?", ["A lasted 11 minutes.", other], "11 minutes")
        self.read(
            "What duration was suggested for A?",
            ["A might have lasted 11 minutes.", "Correction: A lasted 12 minutes."],
            "11 minutes was suggested",
            publish=True,
        )

    def test_corrected_and_duplicate_event_labels(self):
        self.read(
            "How long did A last and how long did A last?",
            ["A lasted 11 minutes."],
            "11 minutes; 11 minutes",
            fields="MATCH,MATCH",
        )
        for q in ("How long may A last?", "What duration was proposed for A?"):
            self.read(q, ["A lasted 11 minutes."], "11 minutes")
        self.read(
            "What possible duration was given for event A?",
            ["B might have lasted 11 minutes."],
            "11 minutes was suggested",
        )
        self.read(
            "How long did event A last?",
            ["A lasted 11 minutes.", "A lasted 12 minutes."],
            "11 minutes",
        )
        for activity, verb, denial in (
            ("spoken", "spoke for", "speak for"),
            ("run", "ran for", "run for"),
            ("taken", "took", "take"),
        ):
            q = f"How long might A have {activity}?"
            suggestion = f"A possibly {verb} 11 minutes."
            self.read(q, [suggestion], "Possibly 11 minutes", publish=True)
            self.read(q, [suggestion, f"A did not {denial} that long."], "Possibly 11 minutes")
        self.read(
            "How long might A have lasted?",
            ["A might have lasted 11 minutes.", "Length of time for A: 00:12:00 (hh:mm:ss)."],
            "Possibly 11 minutes",
        )

    def test_subjects_and_units_have_distinct_roles(self):
        self.read(ACTUAL, ["The recording lasted 11 minutes."], "11 minutes")
        for name in ("S", "H", "A2"):
            self.read(
                f"How long did {name} last?",
                [f"{name} lasted 11 minutes."],
                "11 minutes",
                publish=True,
            )

    def test_named_actions_and_continuations(self):
        for q, text in (
            ("How long did May run?", "May spoke for 11 minutes."),
            ("How long did May speak?", "Mira spoke for 11 minutes."),
            (ACTUAL, "Mira spoke for 11 minutes."),
            ("How long did A last?", "A lasted 11 minutes; or maybe not."),
        ):
            with self.subTest(q=q):
                self.read(q, [text], "11 minutes")
        q = "What duration was suggested for the broadcast?"
        self.read(q, ["The recording might have lasted 11 minutes."], "11 minutes was suggested")
        self.read(q, [SOURCE], "11 minutes was suggested", publish=True)
        self.read(
            "How long did May speak?", ["May spoke for 11 minutes."], "11 minutes", publish=True
        )

    def test_retry_veto_survives_unrecognized_framing(self):
        for q, first, last in (
            (HISTORY, "11 min. was suggested", "660 seconds was suggested"),
            (HISTORY, "11 minutes were suggested", "660 seconds was suggested"),
            (HISTORY, "11 minutes was proposed", "660 seconds was suggested"),
            (OPEN, "Possibly 11 minutes!", "Possibly 660 seconds"),
        ):
            answers = iter((first, last))
            support = iter(("CONTRADICTED", "SUPPORTED"))
            with self.subTest(first=first):
                reader, rid, _ = self.read(
                    q,
                    [SOURCE, "News at noon."],
                    lambda q: next(answers),
                    support=lambda q: next(support),
                )
                with reader.connection(rid) as db:
                    self.assertEqual(
                        db.execute(
                            "select state from ev_decisions order by id desc limit 1"
                        ).fetchone()[0],
                        "prior objection",
                    )

    def test_direct_role_and_operator_boundaries(self):
        for tail in ("possibly", "unless the clock was wrong"):
            self.read("How long did A last?", [f"A lasted 11 minutes; {tail}."], "11 minutes")
        self.read(
            "How long did A last?",
            ["A lasted 11 minutes; B possibly lasted 12 minutes."],
            "11 minutes",
            publish=True,
        )
        self.read("How long will A last?", ["A lasted 11 minutes."], "11 minutes")
        self.read(
            "What possible duration was given for A’s speech?",
            ["A might have lasted 11 minutes."],
            "11 minutes was suggested",
        )
        self.read(
            "What was the possible duration of the broadcast?",
            ["Mira possibly spoke for 11 minutes."],
            "11 minutes was suggested",
        )
        self.read(ACTUAL, ["The broadcast stayed in second place for 11 minutes."], "11 minutes")
        self.read(
            "What duration was suggested for Mira?",
            ["Lena might have lasted 11 minutes."],
            "11 minutes was suggested",
        )

    def test_unclassified_attempt_stays_private(self):
        attempts = iter(("011.000 minutes", "Dawn"))
        reader, rid, _ = self.read(
            "What is the title?",
            ["The title of the broadcast is Dawn.", "News at noon."],
            lambda q: next(attempts),
            publish=True,
        )
        self.assertEqual(reader.view(rid)["answer"].splitlines()[0], "Dawn")
        for page in (
            reader.trace(rid),
            evidence_views.page(reader, rid, "decisions"),
            evidence_views.page(reader, rid, "dissent"),
        ):
            self.assertNotIn("011.000", json.dumps(page))

    def test_inventory_cross_product(self):
        """Change exactly one of owner, attribution, order, scale or amount.

        An independent truth table supplies expectations. Credited evidence
        stays fixed as the complete challenge stream changes around it.
        """

        def passage(i, text):
            return measurements.Passage(i, i, 0, text, "", "", False, False)

        cases = accepted = 0
        for label in ("A", "H", "B9"):
            for question, operator, answer, historical in [
                ("How long did {} last?", "", "11 minutes", False),
                ("How long might {} have lasted?", "possibly ", "Possibly 11 minutes", False),
                (
                    "What duration was suggested for {}?",
                    "possibly ",
                    "11 minutes was suggested",
                    True,
                ),
            ]:
                cfg = dict(goal=question.format(label), revision=27, format="answer")
                req = measurements.requests(cfg)[0]
                original = passage(1, f"{label} {operator}lasted eleven minutes.")
                for same, modal, flipped, correct, (scale, unit) in product(
                    (True, False),
                    (True, False),
                    (True, False),
                    (True, False),
                    ((1, "minutes"), (60, "seconds")),
                ):
                    other = label if same else "Z"
                    verb = "might have lasted" if modal else "lasted"
                    rival = passage(2, f"{other} {verb} {(11 if correct else 12) * scale} {unit}.")
                    inventory = (rival, original) if flipped else (original, rival)
                    result = measurements.binding(
                        req, answer, [original], inventory=lambda: iter(inventory)
                    )
                    ok = historical or not same or modal or correct
                    self.assertEqual(result["status"] == "bound", ok, (cfg, rival, result))
                    if ok:
                        self.assertEqual(result["source"], 1)
                    cases += 1
                    accepted += ok
        self.assertEqual((cases, accepted), (288, 264))

    def test_fractional_objections_and_unclassified_contradiction(self):
        for question, first, last in (
            (OPEN, "Possibly .5 minutes", "Possibly 30 seconds"),
            (HISTORY, ".5 minutes was suggested", "30 seconds was suggested"),
            (ACTUAL, ".5 minutes", "30 seconds"),
        ):
            attempts = iter((first, last))
            votes = iter(("CONTRADICTED", "SUPPORTED"))
            src = (
                "The broadcast "
                + ("" if question == ACTUAL else "might have ")
                + "lasted .5 minutes."
            )
            reader, rid, _ = self.read(
                question,
                [src, "News at noon."],
                lambda q: next(attempts),
                support=lambda q: next(votes),
            )
            with reader.connection(rid) as db:
                self.assertEqual(
                    db.execute(
                        "select state from ev_decisions order by id desc limit 1"
                    ).fetchone()[0],
                    "prior objection",
                )
        attempts = iter(("011.000 minutes", "Dawn"))
        votes = iter(("CONTRADICTED", "SUPPORTED"))
        reader, rid, _ = self.read(
            "What is the title?",
            ["The title of the broadcast is Dawn.", "News at noon."],
            lambda q: next(attempts),
            support=lambda q: next(votes),
            publish=True,
        )
        for page in (reader.trace(rid), evidence_views.page(reader, rid, "dissent")):
            self.assertNotIn("011.000", json.dumps(page))

    def test_named_fields_keep_their_roles(self):
        self.read(
            "How long did May run and what was the title?",
            ["May spoke for 11 minutes. The title was Dawn."],
            "11 minutes; Dawn",
            fields="MATCH,MATCH",
        )
        self.read(
            "What is the name and how long did the broadcast last?",
            ["The name is Dawn. Mira spoke for 11 minutes."],
            "Dawn; 11 minutes",
            fields="MATCH,MATCH",
        )
        for q in (
            "What possible length of time was given for Mira?",
            "What was Mira’s suggested duration?",
        ):
            self.read(q, ["Lena might have lasted 11 minutes."], "11 minutes was suggested")
            self.read(
                q, ["Mira might have lasted 11 minutes."], "11 minutes was suggested", publish=True
            )
        self.read(
            "What was the running time of the broadcast?",
            ["The recording lasted 11 minutes."],
            "11 minutes",
        )
        self.read(
            "What duration was given for A as a possibility?",
            ["A lasted 11 minutes."],
            "11 minutes",
        )
        self.read(
            "What duration was suggested for May?",
            ["May might have lasted 11 minutes."],
            "11 minutes was suggested",
            publish=True,
        )

    def test_retraction_and_frame_bindings(self):
        for question, source, answer, denial in [
            (
                "How long might A have lasted?",
                "A might have lasted 11 minutes.",
                "Possibly 11 minutes",
                "That possibility has been ruled out.",
            ),
            (
                "How long did A last?",
                "A lasted 11 minutes.",
                "11 minutes",
                "That value is incorrect.",
            ),
            (
                "How long did A last?",
                "A lasted 11 minutes.",
                "11 minutes",
                "It was shorter than that.",
            ),
        ]:
            for docs in ([source + " " + denial], [source, denial]):
                self.read(question, docs, answer)
            self.read(question, [source, "B lasted an hour."], answer, publish=True)
        self.read(
            "What duration was suggested for A in May?",
            ["In May, A might have lasted 11 minutes."],
            "Possibly 11 minutes",
        )
        self.read(
            "What were the title of A and its possible duration?",
            ["The title of A was Dawn. B might have lasted 11 minutes."],
            "Dawn; 11 minutes was suggested",
            fields="MATCH,MATCH",
        )
        for candidate in ("11", "11 minutes."):
            self.read(
                "Which of A's durations was suggested?",
                ["A might have lasted 11 minutes."],
                candidate,
            )

    def test_complete_action_frames(self):
        for question in (
            "How long did the broadcast actually last?",
            "How long did Mira actually run?",
            "How long did May swim?",
            "How long did the radio broadcast last?",
        ):
            self.read(question, ["Lena spoke for 11 minutes."], "11 minutes")
        self.read(
            "How long did the original broadcast last?",
            ["The recording lasted 11 minutes."],
            "11 minutes",
        )
        self.read(
            "What duration was suggested for the original broadcast?",
            ["The recording possibly lasted 11 minutes."],
            "11 minutes was suggested",
        )
        self.read("How long did Mira run?", ["He ran for 11 minutes."], "11 minutes")
        self.read("How long did Mira and A last?", ["A lasted 11 minutes."], "11 minutes")
        self.read(
            "How long did Mira actually run?",
            ["Mira ran for 11 minutes."],
            "11 minutes",
            publish=True,
        )
        self.read(
            "How long did the original broadcast last?",
            ["The original broadcast lasted 11 minutes."],
            "11 minutes",
            publish=True,
        )
        q = "How long did A last in minutes? Answer with digits only."
        self.read(q, ["A lasted 11 minutes."], "11 minutes")
        self.read(q, ["A lasted 11 minutes."], "11", publish=True)
        for other in (
            "B lasted 12 minutes, as did A.",
            "B lasted 12 minutes, and A lasted even longer.",
        ):
            self.read(
                "How long might A have lasted?",
                ["A possibly lasted 11 minutes.", other],
                "Possibly 11 minutes",
            )
            self.read("How long did A last?", ["A lasted 11 minutes.", other], "11 minutes")

    def test_pronouns_and_participles(self):
        self.read("How long did it stay in second place?", ["It lasted 11 minutes."], "11 minutes")
        self.read("How many minutes did she speak?", ["May ran for 11 minutes."], "11 minutes")
        for q, src in [
            ("How long might May have run?", "May might have run for 11 minutes."),
            ("How long could A have spoken?", "A might have spoken for 11 minutes."),
            ("How long might A have taken?", "A might have taken 11 minutes."),
        ]:
            self.read(q, [src], "Possibly 11 minutes", publish=True)

    def test_duplicate_alias_and_unparsed_retries(self):
        for q, first, last in (
            (OPEN, "Possibly 11 minutes (660 seconds)", "Possibly 660 seconds"),
            (HISTORY, "11 minutes (660 s) was suggested", "660 seconds was suggested"),
        ):
            answers = iter((first, last))
            votes = iter(("CONTRADICTED", "SUPPORTED"))
            reader, rid, _ = self.read(
                q, [SOURCE, "News at noon."], lambda q: next(answers), support=lambda q: next(votes)
            )
            with reader.connection(rid) as db:
                self.assertEqual(
                    db.execute(
                        "select state from ev_decisions order by id desc limit 1"
                    ).fetchone()[0],
                    "prior objection",
                )
        attempts = iter(("011.000 minutes were suggested", "Dawn"))
        votes = iter(("CONTRADICTED", "SUPPORTED"))
        reader, rid, _ = self.read(
            "What is the title?",
            ["The title is Dawn.", "News at noon."],
            lambda q: next(attempts),
            support=lambda q: next(votes),
            publish=True,
        )
        for page in (
            reader.trace(rid),
            evidence_views.page(reader, rid, "decisions"),
            evidence_views.page(reader, rid, "dissent"),
        ):
            self.assertNotIn("011.000", json.dumps(page))

    def test_pronouns_and_retractions(self):
        self.read("How long did she speak?", ["He spoke for 11 minutes."], "11 minutes")
        self.read(
            "How many seconds did it last?",
            ["It stayed in second place for 11 minutes."],
            "660 seconds",
        )
        for tail in ("The earlier suggestion was ruled out.", "Ruled out."):
            self.read(
                "How long might A have lasted?",
                ["A might have lasted 11 minutes. " + tail],
                "Possibly 11 minutes",
            )

    def test_possessive_and_unverified_attribution(self):
        for q in (
            "What was the broadcast's suggested duration?",
            "What was the broadcast’s suggested duration?",
        ):
            self.read(q, ["The recording possibly lasted 11 minutes."], "11 minutes was suggested")
            self.read(q, [SOURCE], "11 minutes was suggested", publish=True)
        self.read(
            "What was the broadcast's duration?", ["The recording lasted 11 minutes."], "11 minutes"
        )
        self.read(
            "What was the title and the broadcast’s suggested duration?",
            ["The title was Dawn. The recording possibly lasted 11 minutes."],
            "Dawn; 11 minutes was suggested",
            fields="MATCH,MATCH",
        )
        for q in (
            "What duration did Mira suggest for A?",
            "What duration was suggested by Mira for A?",
        ):
            self.read(q, ["A possibly lasted 11 minutes."], "11 minutes was suggested")

    def test_digits_only_preserves_unit_objection(self):
        for first in ("Minutes: 11", "11 (minutes)", "Seconds: 660", "660 [seconds]"):
            answers = iter((first, "11"))
            votes = iter(("CONTRADICTED", "SUPPORTED"))
            reader, rid, _ = self.read(
                "How long did A last in minutes? Answer with digits only.",
                ["A lasted 11 minutes.", "News at noon."],
                lambda q: next(answers),
                support=lambda q: next(votes),
            )
            with reader.connection(rid) as db:
                self.assertEqual(
                    db.execute(
                        "select state from ev_decisions order by id desc limit 1"
                    ).fetchone()[0],
                    "prior objection",
                )

    def test_local_label_is_not_a_complete_subject_proof(self):
        src = ["In May, A lasted 11 minutes."]
        for q in (
            "How long did Mira say A lasted?",
            "How long, according to Mira, did A last?",
            "Which duration is Mira suggesting for A?",
            "What was the duration given as a suggestion for A?",
            "What was the suggestion for the duration of A?",
            "What was the duration of A in June?",
            "For A, how long did Mira run?",
            "How long did the recording of A last?",
            "How long was the broadcast?",
            "How long was Mira running?",
        ):
            with self.subTest(q=q):
                self.read(q, src, "11 minutes")
        for q in (
            "What was Mira's suggested duration for A?",
            "What duration was suggested for Mira's talk?",
        ):
            self.read(q, ["A might have lasted 11 minutes."], "11 minutes was suggested")
        for denial in (
            "The evidence rules out the earlier suggestion.",
            "The original suggestion is now impossible.",
        ):
            self.read(
                "How long might A have lasted?",
                ["A might have lasted 11 minutes.", denial],
                "Possibly 11 minutes",
            )

    def test_formatted_quantity_retries(self):
        for q, first, last in [
            (OPEN, "Possibly 11 **minutes**", "Possibly 660 seconds"),
            (OPEN, "Possibly minutes: 11", "Possibly 660 seconds"),
            (HISTORY, "minutes: 11 was suggested", "660 seconds was suggested"),
            (OPEN, "Possibly 11-minutes", "Possibly 660 seconds"),
            (OPEN, "Possibly 11 minutes; 660 seconds", "Possibly 660 seconds"),
        ]:
            answers = iter((first, last))
            votes = iter(("CONTRADICTED", "SUPPORTED"))
            with self.subTest(first=first):
                reader, rid, _ = self.read(
                    q,
                    [SOURCE, "News at noon."],
                    lambda q: next(answers),
                    support=lambda q: next(votes),
                )
                with reader.connection(rid) as db:
                    self.assertEqual(
                        db.execute(
                            "select state from ev_decisions order by id desc limit 1"
                        ).fetchone()[0],
                        "prior objection",
                    )

    def test_action_cross_product(self):
        """Independently vary actor, action, modality on each side, and value."""
        actions = [
            ("run", "run", "ran for"),
            ("speak", "spoken", "spoke for"),
            ("stay in second place", "stayed in second place", "stayed in second place for"),
        ]
        cases = accepted = 0
        for who, target, possible in product(("A", "E2", "May", "Mira"), actions, (False, True)):
            query = (
                f"How long might {who} have {target[1]}?"
                if possible
                else f"How long did {who} {target[0]}?"
            )
            req = measurements.requests(dict(goal=query, format="answer", revision=27))[0]
            for owner, action, source_mode, answer_mode, n in product(
                (who, "Z"), actions, (False, True), (False, True), (660, 720)
            ):
                text = f"{owner} {'possibly ' if source_mode else ''}{action[2]} 11 minutes."
                passage = measurements.Passage(1, 1, 0, text, "", "", False, False)
                value = ("Possibly " if answer_mode else "") + f"{n} seconds"
                result = measurements.binding(
                    req, value, [passage], inventory=lambda: iter([passage])
                )
                ok = (
                    owner == who
                    and action == target
                    and possible == source_mode == answer_mode
                    and n == 660
                )
                self.assertEqual(result["status"] == "bound", ok, (query, text, value))
                cases += 1
                accepted += ok
        self.assertEqual((cases, accepted), (1152, 24))

    def test_period_and_shared_scope(self):
        src = ["In May, the broadcast lasted 11 minutes."]
        self.read("What was the duration of the broadcast in June?", src, "11 minutes")
        self.read("What was the duration of the broadcast in May?", src, "11 minutes", publish=True)
        self.read(
            "What duration was suggested for the broadcast in June?",
            ["In May, the broadcast might have lasted 11 minutes."],
            "11 minutes was suggested",
        )
        for q in ("As suggested by Mira, how long did A last?", "In June, how long did A last?"):
            self.read(q, ["In May, A lasted 11 minutes."], "11 minutes")
        for q, answer, modal in [
            ("What was A's title and possible duration?", "Dawn; 11 minutes was suggested", True),
            ("What was A's title and duration?", "Dawn; 11 minutes", False),
            ("Give the possible duration and title of A.", "11 minutes was suggested; Dawn", True),
        ]:
            for name in ("A", "B"):
                with self.subTest(q=q, name=name):
                    self.read(
                        q,
                        [
                            f"The title of A was Dawn. {name} {'possibly ' if modal else ''}lasted 11 minutes."
                        ],
                        answer,
                        publish=name == "A",
                        fields="MATCH,MATCH",
                    )
        self.read(
            "What title and duration were suggested for A?",
            ["The title of A is Dawn. B lasted 11 minutes."],
            "Dawn; 11 minutes",
            fields="MATCH,MATCH",
        )

    def test_case_and_backward_reference(self):
        for modifier in ("almost", "nearly", "rarely"):
            src = f"The Broadcast {modifier} lasted 11 minutes."
            self.read(ACTUAL, [src.upper()], "11 minutes")
            self.read("How long did it last?", [src], "11 minutes")
        self.read(ACTUAL, ["The recording is old. It lasted 11 minutes."], "11 minutes")
        for tail in ("No longer possible.", "The record excludes it."):
            self.read(OPEN, [SOURCE, tail], "Possibly 11 minutes")
        for first in ("Perhaps minutes: 11", "Possibly (min.) 11"):
            answers = iter((first, "Possibly 660 seconds"))
            votes = iter(("CONTRADICTED", "SUPPORTED"))
            self.read(
                OPEN,
                [SOURCE, "News at noon."],
                lambda q: next(answers),
                support=lambda q: next(votes),
            )

    def test_shared_named_modifiers(self):
        for q in (
            "What title and possible duration were given for the broadcast?",
            "Give the title of the broadcast and its possible duration.",
            "Give the title of the broadcast and possible duration.",
        ):
            for name in ("broadcast", "recording"):
                with self.subTest(q=q, name=name):
                    self.read(
                        q,
                        [
                            f"The title of the broadcast was Dawn. The {name} might have lasted 11 minutes."
                        ],
                        "Dawn; 11 minutes was suggested",
                        fields="MATCH,MATCH",
                        publish=name == "broadcast",
                    )
        self.read(
            "As a possibility, how long did A last?", ["In May, A lasted 11 minutes."], "11 minutes"
        )

    def test_speaker_must_supply_the_requested_action(self):
        for obj in ("it", "the talk", "the speech"):
            q = f"Who spoke and how long did {obj} last?"
            for text, ok in [
                ("Mira spoke for 11 minutes.", True),
                ("Mira spoke. Lena stayed in second place for 11 minutes.", False),
                ("Mira spoke. Lena spoke for 11 minutes.", False),
            ]:
                with self.subTest(q=q, text=text):
                    self.read(q, [text], "Mira; 660 seconds", fields="MATCH,MATCH", publish=ok)
        self.read(
            "Who spoke and how long did it stay in second place?",
            ["Mira spoke for 11 minutes."],
            "Mira; 660 seconds",
            fields="MATCH,MATCH",
        )
        self.read(
            "What was the broadcast duration in seconds?",
            ["Mira ran for 11 minutes."],
            "660 seconds",
        )
        self.read(
            "What was the broadcast duration in seconds?",
            ["The broadcast lasted 11 minutes."],
            "660 seconds",
            publish=True,
        )
        self.read(
            "Give the title and possible broadcast duration in seconds.",
            ["The title is Dawn. Mira possibly ran for 11 minutes."],
            "Dawn; 660 seconds was suggested",
            fields="MATCH,MATCH",
        )

    def test_retry_tokens_are_independent_of_formatting(self):
        for q, src, first, last in [
            (OPEN, SOURCE, "Possibly 11 (in minutes)", "Possibly 660 seconds"),
            (OPEN, SOURCE, "Minutes: 11, possibly", "Possibly 660 seconds"),
            (OPEN, SOURCE, "Possibly 11\u200bminutes", "Possibly 660 seconds"),
            (HISTORY, SOURCE, "11 (in minutes) was suggested", "660 seconds was suggested"),
            (ACTUAL, "The broadcast lasted 11 minutes.", "11 (in minutes)", "660 seconds"),
        ]:
            answers = iter((first, last))
            votes = iter(("CONTRADICTED", "SUPPORTED"))
            with self.subTest(first=first):
                self.read(
                    q,
                    [src, "News at noon."],
                    lambda q: next(answers),
                    support=lambda q: next(votes),
                )

    def test_dated_label_unit_collisions(self):
        for name in ("H", "S"):
            for prefix in ("In May, ", "Correction: In May, "):
                self.read(
                    f"How long did {name} last?",
                    [prefix + name + " lasted 11 minutes."],
                    "11 minutes",
                    publish=True,
                )
                self.read(
                    f"How long might {name} have lasted?",
                    [prefix + name + " possibly lasted 11 minutes."],
                    "Possibly 11 minutes",
                    publish=True,
                )
                self.read(
                    "How long did A last?",
                    ["A lasted 11 minutes.", prefix + name + " lasted 12 minutes."],
                    "11 minutes",
                    publish=True,
                )

    def test_similar_units_do_not_merge_properties(self):
        for want, source in product(("height", "depth", "width"), repeat=2):
            for text in (f"{source.title()}: 10 meters.", f"The {source} was 10 meters."):
                with self.subTest(q=want, text=text):
                    self.read(f"What was the {want}?", [text], "1000 cm", publish=want == source)
        self.read(
            "What was the length of the western bridge and the length of the eastern bridge?",
            ["The bridge measured 10 meters."],
            "10 meters; 10 meters",
            fields="MATCH,MATCH",
        )
        for obj in ("bridge", "crate"):
            self.read(
                "Give the mass and width of the bridge.",
                [f"The {obj} weighed 10 kilograms. The width of the bridge was 3 meters."],
                "10000 g; 3 meters",
                fields="MATCH,MATCH",
                publish=obj == "bridge",
            )
        for obj in ("broadcast", "recording"):
            text = f"The code of the broadcast was Dawn. The {obj} might have lasted 11 minutes."
            for q, v in [
                (
                    "Give the code of the broadcast and its possible duration.",
                    "Dawn; 660 seconds was suggested",
                ),
                (
                    "Give the possible duration and code of the broadcast.",
                    "660 seconds was suggested; Dawn",
                ),
            ]:
                self.read(q, [text], v, fields="MATCH,MATCH", publish=obj == "broadcast")

    def test_fullwidth_retry_veto_only(self):
        for first in (
            "Possibly １１ minutes",
            "Possibly 11 ｍｉｎｕｔｅｓ",
            "Possibly 1\u200b1 minutes",
            *(f"Possibly 11 m{c}inutes" for c in "\u200b\u00ad\u2060\ufeff\ufe0f"),
        ):
            self.read(OPEN, [SOURCE], first)
            answers = iter((first, "Possibly 660 seconds"))
            votes = iter(("CONTRADICTED", "SUPPORTED"))
            self.read(
                OPEN,
                [SOURCE, "News at noon."],
                lambda q: next(answers),
                support=lambda q: next(votes),
            )

    def test_grouped_retry_never_drops_a_leading_digit(self):
        source = "The broadcast might have lasted 21 minutes."
        for separator in (",", " ", "\u202f", "’"):
            first = "Possibly 1" + separator + "260 seconds"
            answers = iter((first, "Possibly 21 minutes"))
            votes = iter(("CONTRADICTED", "SUPPORTED"))
            self.read(
                OPEN,
                [source, "News at noon."],
                lambda q: next(answers),
                support=lambda q: next(votes),
            )
        self.read(OPEN, [SOURCE, "The event did not occur."], "Possibly 11 minutes")

    def test_modal_mass_and_possessive_properties(self):
        for name in ("A", "D4", "May", "the broadcast"):
            with self.subTest(name=name):
                q = f"How much might {name} have weighed?"
                src = [f"{name} might have weighed 2.25 kilograms."]
                self.read(q, src, "2250 grams")
                self.read(q, src, "Possibly 2250 grams", publish=True)
                self.read(
                    f"How much did {name} weigh?",
                    [f"{name} weighed 2.25 kilograms."],
                    "2250 grams",
                    publish=True,
                )
        for q, src, value in [
            ("What is the label's width?", "The label's width was 2 meters.", "200 cm"),
            ("What was the label’s height?", "The height of the label was 2 meters.", "200 cm"),
            ("Give the label's mass in grams.", "The label weighed 2 kg.", "2000"),
            (
                "What was the title's possible duration?",
                "The title possibly lasted 11 minutes.",
                "11 minutes was suggested",
            ),
        ]:
            with self.subTest(q=q):
                self.read(q, [src], value, publish=True)
                self.read(q, [src], "999")
        self.read("What was the width label?", ["The width label was 0009."], "0009", publish=True)

    def test_property_dimension_and_negative_subject(self):
        for attribute in ("mass", "height", "weight", "depth", "width", "distance"):
            self.read(
                "What was the duration of A?", [f"The {attribute} of A was 2 hours."], "120 minutes"
            )
        self.read(
            "What was the duration of A?", ["Duration of A: 2 hours."], "120 minutes", publish=True
        )
        for text in (
            "No broadcast occurred.",
            "No broadcast aired.",
            "No broadcast ever occurred.",
        ):
            self.read(OPEN, [SOURCE, text], "Possibly 11 minutes")

    def test_length_axis_and_possessive_strength(self):
        self.read("How long is the bridge?", ["The width of the bridge was 2 meters."], "200 cm")
        self.read("How long was A?", ["The height of A was 2 meters."], "200 cm")
        self.read(
            "How long is the bridge?",
            ["The length of the bridge was 2 meters."],
            "200 cm",
            publish=True,
        )
        for qualifier in ("tentative", "proposed", "suggested", "possible", "potential"):
            q = f"What was Mira’s {qualifier} duration?"
            self.read(q, ["Z might have lasted 11 minutes."], "660 seconds was suggested")
            self.read(
                q, ["Mira might have lasted 11 minutes."], "660 seconds was suggested", publish=True
            )

    def test_modal_copulas_and_numeric_only_format(self):
        for word, prop in (
            ("wide", "width"),
            ("high", "height"),
            ("deep", "depth"),
            ("far", "distance"),
        ):
            self.read(
                f"How {word} was A?", [f"The {prop} of A was 2 meters."], "200 cm", publish=True
            )
            for modal in ("might", "may", "could"):
                q = f"How {word} {modal} the crate have been?"
                with self.subTest(q=q):
                    self.read(q, [f"The {prop} of Z was 2 meters."], "200 cm")
                    self.read(
                        q,
                        [f"The {prop} of the crate might have been 2 meters."],
                        "Possibly 200 cm",
                        publish=True,
                    )
        q = "What distance may Mira have traveled?"
        self.read(q, ["Mira traveled 2 meters."], "200 cm")
        self.read(q, ["Mira may have traveled 2 meters."], "Possibly 200 cm", publish=True)
        self.read("How heavy may Mira have been?", ["Z weighed 2 kg."], "2000 g")
        for direction in (
            "Answer with just a number.",
            "Only a number.",
            "Answer with the number only.",
        ):
            q = "How long did A last in seconds? " + direction
            self.read(q, ["A lasted eleven minutes."], "660 seconds")
            self.read(q, ["A lasted eleven minutes."], "660", publish=True)
            self.read(q, ["A lasted 0.11 minutes."], "6.6", publish=True)

    def test_standalone_format_and_embedded_labels(self):
        for instruction in (
            "Omit units.",
            "Answer without units.",
            "Reply with a single number.",
            "Answer with numerals only.",
            "Answer with digits alone.",
            "Bare number.",
            "Use a bare number.",
            "Do not include the units.",
        ):
            q = f"How long did A last in seconds? {instruction}"
            with self.subTest(q=q):
                self.read(q, ["A lasted eleven minutes."], "660 seconds")
                self.read(q, ["A lasted eleven minutes."], "660", publish=True)
        for name in ("H", "S", "M", "G"):
            for text in (
                f"Duration of {name}: 11 minutes.",
                f"The duration of {name} was 11 minutes.",
            ):
                self.read(f"What was the duration of {name}?", [text], "660 seconds", publish=True)

    def test_unattached_verdict_fragments_are_unresolved(self):
        for verdict in (
            "Disproved",
            "Disproven",
            "False",
            "Wrong",
            "Falsified",
            "Debunked",
            "Rejected",
        ):
            self.read(
                "How long might A have lasted?",
                [f"A might have lasted 11 minutes. {verdict}."],
                "Possibly 11 minutes",
            )

    def test_unit_directive_focus(self):
        for phrase in (
            "Use seconds only.",
            "Only use seconds.",
            "Use seconds for the answer.",
            "Use seconds, not minutes.",
            "Use only seconds.",
            "Seconds only.",
            "Use the unit seconds.",
            "Return the answer in seconds only.",
        ):
            q = f"How long did A last? {phrase}"
            with self.subTest(q=q):
                self.read(q, ["A lasted 11 minutes."], "11 minutes")
                self.read(q, ["A lasted 11 minutes."], "660 seconds", publish=True)
        cfg = dict(goal="How long did A last? Seconds only.", revision=26, format="answer")
        self.assertFalse(measurements.requests(cfg)[0].target)

    def test_copula_shared_and_compact_subject(self):
        for q in (
            "What broadcast duration was suggested?",
            "What possible broadcast duration was given?",
        ):
            self.read(q, ["Mira might have run for eleven minutes."], "660 seconds was suggested")
            self.read(q, [SOURCE], "660 seconds was suggested", publish=True)
        self.read(
            "How many seconds was the broadcast?", ["Mira ran for 11 minutes."], "660 seconds"
        )
        self.read("How many grams was the crate?", ["Mira weighed 2 kg."], "2000 grams")
        for order in permutations(
            ("The width of A was 2 meters.", "The height of A was 3 meters.")
        ):
            q = "What was the width and height of A?"
            self.read(q, order, "200 cm; 300 cm", fields="MATCH,MATCH", cite="A,B", publish=True)
            self.read(q, order, "300 cm; 200 cm", fields="MATCH,MATCH", cite="A,B")

    def test_standalone_unit_and_number_forms(self):
        for phrase in ("Numeric-only.", "Digits-only.", "Answer numerically."):
            self.read(
                "How long did A last in seconds? " + phrase, ["A lasted 11 minutes."], "660 seconds"
            )
        for phrase in ("Unit: seconds.", "Write your answer using seconds."):
            q = "How long did A last? " + phrase
            self.read(q, ["A lasted 11 minutes."], "11 minutes")
            self.read(q, ["A lasted 11 minutes."], "660 seconds", publish=True)

    def test_possessive_unit_and_counted_modal(self):
        for name in ("A", "Mira", "the broadcast"):
            for apostrophe in ("'", "’"):
                q = f"What was {name}{apostrophe}s duration?"
                self.read(
                    q,
                    [f"{name}{apostrophe}s duration was 11 minutes."],
                    "660 seconds",
                    publish=True,
                )
        self.read(
            "How long did A last?", ["Duration of A: 11 minutes."], "660 seconds", publish=True
        )
        for unit, who, action, source, value in [
            ("seconds", "A", "lasted", "11 minutes", "660 seconds"),
            ("grams", "A", "weighed", "2 kg", "2000 grams"),
            ("seconds", "May", "run", "11 minutes", "660 seconds"),
        ]:
            for operator in ("may", "might"):
                q = f"What number of {unit} {operator} {who} have {action}?"
                observed = "ran for" if action == "run" else action
                with self.subTest(q=q):
                    self.read(q, [f"{who} {observed} {source}."], value)
                    self.read(
                        q,
                        [f"{who} possibly {observed} {source}."],
                        "Possibly " + value,
                        publish=True,
                    )
        self.read(
            "How long did A last? Use seconds as the unit.", ["A lasted 11 minutes."], "11 minutes"
        )
        self.read(
            "How long did A last in seconds? Reply with the numeric part only.",
            ["A lasted 11 minutes."],
            "660 seconds",
        )

    def test_complete_complements_and_activity(self):
        for q in (
            "What was the distance traveled by Mira?",
            "What was the distance Mira traveled?",
        ):
            self.read(q, ["Lena traveled 2 meters."], "200 cm")
            self.read(q, ["Mira traveled 2 meters."], "200 cm", publish=True)
        q = "How many seconds did it take to run 100 m?"
        for source in ("Lena spoke for 11 minutes.", "Lena ran 200 m in 11 minutes."):
            self.read(q, [source], "660 seconds")
        self.read(q, ["Lena ran 0.1 km in 11 minutes."], "660 seconds", publish=True)
        self.read(
            "How long did A last and what was the duration of A?",
            ["A lasted 11 minutes."],
            "660 seconds; 11 minutes",
            fields="MATCH,MATCH",
        )
        for q, s, v in [
            ("What width was the crate?", "The width of the box was 2 meters.", "200 cm"),
            ("What weight was Mira?", "Lena weighed 2 kg.", "2000 grams"),
            ("What was the label width?", "The label was 2 meters.", "900 cm"),
            ("What was the title duration?", "The title lasted 11 minutes.", "999 min"),
            ("How long did the talk last?", "The talk OFTEN lasted 2 hours.", "120 minutes"),
            ("How long did the talk last?", "The talk SOMETIMES lasted 2 hours.", "120 minutes"),
        ]:
            with self.subTest(q=q):
                self.read(q, [s], v)

    def test_bare_numeric_retry_formatting(self):
        for first in ("**660**", "(660)", "`660`", "[660]"):
            answers = iter((first, "660"))
            votes = iter(("CONTRADICTED", "SUPPORTED"))
            self.read(
                "How long did A last in seconds? Digits only.",
                ["A lasted 11 min.", "News at noon."],
                lambda q: next(answers),
                support=lambda q: next(votes),
            )

    def test_unsupported_activity_never_defaults_to_elapsed_time(self):
        for q in (
            "How many seconds did it swim?",
            "How long did it sleep?",
            "What amount of time did Mira swim?",
            "What duration did May swim for?",
            "What was the duration Mira ran?",
            "How long did the broadcast of the morning news last?",
        ):
            with self.subTest(q=q):
                self.read(q, ["Lena spoke for 11 minutes."], "660 seconds")

    def test_explicit_format_recipients_and_qualifications(self):
        for phrase in ("Numeric output only.", "Answer solely with a number.", "Answer as digits."):
            q = "How long did A last in seconds? " + phrase
            with self.subTest(q=q):
                self.read(q, ["A lasted 11 minutes."], "660 seconds")
                self.read(q, ["A lasted 11 minutes."], "660", publish=True)
        self.read(
            "How long did A last? Use seconds, not sec.", ["A lasted 11 minutes."], "660 seconds"
        )
        self.read(
            "What duration was suggested to Mira?",
            ["Lena possibly spoke for 11 minutes."],
            "11 minutes was suggested",
        )
        self.read("How long did A last?", ["A lasted 11 minutes. Only an estimate."], "11 minutes")

    def test_destination_cross_product(self):
        # Neither the focus marker's position nor a change in dimension
        # may erase a standalone destination. Both outputs are equal in
        # magnitude, so only the presentation constraint separates them.
        count = 0
        for verb, focus, place, (unit, q, s, n, original) in product(
            ("Use", "Answer in", "Return the answer in", "Provide the answer in"),
            ("only", "just", "exclusively", "solely"),
            range(3),
            (
                (
                    "seconds",
                    "How long did A last?",
                    "A lasted eleven minutes.",
                    "660",
                    "11 minutes",
                ),
                ("grams", "How much did A weigh?", "A weighed 2 kilograms.", "2000", "2 kg"),
                (
                    "centimeters",
                    "How far did A travel?",
                    "A traveled two meters.",
                    "200",
                    "2 meters",
                ),
            ),
        ):
            parts = [verb, unit]
            parts.insert(place, focus)
            query = q + " " + " ".join(parts) + "."
            req = measurements.requests(dict(goal=query, format="answer", revision=27))[0]
            p = measurements.Passage(1, 1, 0, s, "", "", False, False)
            for value, expected in ((n + " " + unit, True), (original, False)):
                result = measurements.binding(req, value, [p], inventory=lambda: iter([p]))
                self.assertEqual(result["status"] == "bound", expected, (query, value, result))
                count += 1
        self.assertEqual(count, 288)

    def test_direct_passive_and_event_reference(self):
        for subject in ("A", "B2", "Mira"):
            for role in (f"traveled by {subject}", f"{subject} travelled"):
                q = f"What was the distance {role}?"
                self.read(q, [f"{subject} traveled 25 cm."], "0.25 meters", publish=True)
                self.read(q, ["Z traveled 25 cm."], "0.25 meters")
        for docs in permutations(("D4 possibly lasted 11 minutes.", "The event was cancelled.")):
            self.read("How long might event D4 have lasted?", list(docs), "Possibly 660 seconds")
        q = "How long did the broadcast last in seconds? Use an integer only."
        self.read(q, ["The broadcast lasted 11 minutes."], "660 seconds")
        self.read(q, ["The broadcast lasted 11 minutes."], "660", publish=True)
        self.read(q, ["The broadcast lasted 0.11 minutes."], "6.6")

    def test_unsupported_numeric_syntax_can_only_veto(self):
        key = ledger.decision_keys(dict(goal=OPEN, format="answer", revision=27))
        for form in ("11 m**in**utes", "11 MIN", "11/60 hours", "6.6e2 seconds", "22 / 2 minutes"):
            first = "Possibly " + form
            with self.subTest(first=first):
                self.assertEqual(key(first), key("Possibly 660 seconds"))
                self.read(OPEN, [SOURCE], first)
                attempts = iter((first, "Possibly 660 seconds"))
                votes = iter(("CONTRADICTED", "SUPPORTED"))
                self.read(
                    OPEN,
                    [SOURCE, "News at noon."],
                    lambda q: next(attempts),
                    support=lambda q: next(votes),
                )
        for form in ("11/0 hours", "11/61 hours", "6.6e3 seconds", "6.6e9999999 seconds"):
            self.assertNotEqual(key("Possibly " + form), key("Possibly 660 seconds"))

    def test_title_shaped_modifiers_and_integer_formats(self):
        for direction in (
            "Use only decimal digits.",
            "Integer only.",
            "Only an integer.",
            "Answer with a whole number.",
        ):
            q = "How long did A last in seconds? " + direction
            self.read(q, ["A lasted 11 minutes."], "660 seconds")
            self.read(q, ["A lasted 11 minutes."], "660", publish=True)
            self.read(q, ["A lasted .11 minutes."], "6.6")
        for modifier in ("AT MOST", "At Least", "OFTEN", "Sometimes"):
            doc = f"The broadcast {modifier} lasted 900 seconds."
            for q in ("How long did it last?", "What was the duration?"):
                self.read(q, [doc], "15 min")
            self.read(
                "Give the title and the duration.", [doc], "Dawn; 15 min", fields="MATCH,MATCH"
            )

    def test_property_requires_consumed_actor_and_activity(self):
        for clause, text, answer in [
            ("distance measured by Mira", "Z traveled 2 meters.", "200 cm"),
            ("distance Mira ran", "Z traveled 2 meters.", "200 cm"),
            ("distance covered by Mira", "Z traveled 2 meters.", "200 cm"),
            ("duration recorded by Mira", "Z lasted 2 minutes.", "120 seconds"),
            ("width assigned to Mira", "The width of Z was 2 meters.", "200 cm"),
            ("mass Mira gave", "Z weighed 2 kg.", "2000 g"),
        ]:
            self.read(f"What was the {clause}?", [text], answer)

    def test_precision_constraints_are_conjunctive(self):
        for direction in (
            "No units. Digits only.",
            "Digits only. No units.",
            "Omit all units.",
            "Do not append any units.",
            "Output: digits.",
            "Use whole seconds only.",
        ):
            q = "How long did A last in seconds? " + direction
            self.read(q, ["A lasted .11 minutes."], "6.6 seconds")
            if "digits" in direction.lower():
                self.read(q, ["A lasted .11 minutes."], "6.6")
                self.read(q, ["A lasted 11 minutes."], "660", publish=True)

    def test_retry_preserves_complete_numeric_tokens(self):
        key = ledger.decision_keys(dict(goal=OPEN, format="answer", revision=27))
        for number, frame in product(
            ("11/60 hours", "6.6e2 seconds"),
            ("Perhaps {}", "Possibly ({})", "Possibly [{}]", "Possibly **{}**"),
        ):
            first = frame.format(number)
            self.assertEqual(key(first), key("Possibly 660 seconds"), first)
            attempts = iter((first, "Possibly 660 seconds"))
            votes = iter(("CONTRADICTED", "SUPPORTED"))
            self.read(
                OPEN,
                [SOURCE, "News at noon."],
                lambda q: next(attempts),
                support=lambda q: next(votes),
            )
        for value in ("-11 minutes", "−11 minutes", "-6.6e2 seconds", "-11/60 hours"):
            self.assertNotEqual(key("Possibly (" + value + ")"), key("Possibly 660 seconds"))

    def test_display_preserves_instrument(self):
        for q in (
            "What duration did the clock show?",
            "What elapsed time did the clock indicate?",
            "What duration did Mira display?",
            "What elapsed time did the timer display?",
        ):
            self.read(q, ["Z lasted eleven minutes."], "660 seconds")
            self.read(q, ["The recording lasted eleven minutes."], "660 seconds")
        self.read(
            "What elapsed time did the timer display?",
            ["The listed time was eleven minutes."],
            "660 seconds",
            publish=True,
        )

    def test_repeated_retry_tokens_cross_product(self):
        forms = (
            "11 minutes",
            "011.0 min",
            "11.0 / 60 h",
            "11⁄60 hours",
            "11/60 h",
            "660 seconds",
            "6.6E+02 s",
            "6.600e+002 seconds",
            "11 minute(s)",
            "11 MIN",
            "eleven minutes",
            "１１ minutes",
            "660000 ms",
            "660.00 s",
            "0.011e3 minutes",
            "11 m**in**utes",
            "1/60 hours",
        )
        for goal, fmt in [(OPEN, "Possibly {}"), (ACTUAL, "{}"), (HISTORY, "{} was suggested")]:
            key = ledger.decision_keys(dict(goal=goal, format="answer", revision=27))
            target = key(fmt.format("660 seconds"))
            for a, b in product(forms, repeat=2):
                retry = fmt.format(f"{a} ({b})")
                expected = "1/60 hours" not in (a, b)
                self.assertEqual(key(retry) == target, expected, retry)
        for first in (
            "It's possibly 11 minutes",
            "The broadcast’s possible duration was 11 minutes",
            "Possibly 11 minutes (11/60 h)",
            "Possibly 6.6E+02 s (11 minutes)",
            "Possibly 11 minute(s)",
            "Possibly 6.600e+002 seconds",
            "Possibly 11⁄60 hours",
            "Possibly 11.0 / 60 h",
            "Possibly <quantity unavailable>",
            "Possibly 6.6 × 10² seconds",
            "Possibly 6.60⋅10² seconds",
            "Possibly 11 60ths of an hour",
            "Possibly 12 minutes",
        ):
            attempts = iter((first, "Possibly 660 seconds"))
            votes = iter(("CONTRADICTED", "SUPPORTED"))
            with self.subTest(first=first):
                self.read(
                    OPEN,
                    [SOURCE, "News at noon."],
                    lambda q: next(attempts),
                    support=lambda q: next(votes),
                    publish=first == "Possibly 12 minutes",
                )

    def test_elliptical_verdict_after_full_stop(self):
        for tail in (
            "Entirely false.",
            "Totally wrong.",
            "Actually false.",
            "Definitely untrue.",
            "Completely rejected.",
            "At best.",
            "Or less.",
            "Or more.",
            "Or so.",
            "False.",
            "Supposedly.",
            "Give or take.",
            "Just kidding.",
            "An obvious lie.",
            "Just a guess.",
            "An outright lie.",
            "A deliberately fictional example for a lecture.",
        ):
            with self.subTest(tail=tail):
                self.read(ACTUAL, ["The broadcast lasted 11 minutes. " + tail], "11 minutes")
                self.read(
                    "How long might A have lasted?",
                    ["A might have lasted 11 minutes. " + tail],
                    "Possibly 11 minutes",
                )

    def test_unbound_subject_constraint(self):
        for tail in ("before editing", "in early May", "in Paris", "in inches"):
            self.read(
                f"What was the broadcast’s duration {tail}?",
                ["The broadcast lasted 11 minutes."],
                "11 minutes",
            )
        for tail in ("early May", "Paris", "inches", "the studio", "2017"):
            self.read(
                f"What duration was suggested for the broadcast in {tail}?",
                [SOURCE],
                "11 minutes was suggested",
            )
        self.read(
            "What duration was suggested for the broadcast in seconds?",
            [SOURCE],
            "660 seconds was suggested",
            publish=True,
        )

    def test_changed_commitment_survives_alias_formatting(self):
        for value in (
            "11 minutes",
            "(11 minutes)",
            "11/60 hours",
            "6.60e2 seconds",
            "11 minutes (660 s)",
        ):
            for q, first, last in (
                (HISTORY, "Possibly " + value, "660 seconds was suggested"),
                (OPEN, value + " was suggested", "Possibly 660 seconds"),
            ):
                attempts = iter((first, last))
                votes = iter(("CONTRADICTED", "SUPPORTED"))
                self.read(
                    q,
                    [SOURCE, "News at noon."],
                    lambda q: next(attempts),
                    support=lambda q: next(votes),
                    publish=True,
                )

    def test_unresolved_prefix_and_unmeasured_other_label(self):
        for prefix in ("The next sentence is false.", "Pure speculation."):
            self.read(ACTUAL, [prefix + " The broadcast lasted 11 minutes."], "11 minutes")
        for who in ("A", "B", "B2"):
            self.read(
                "How long did A last?",
                [f"A lasted 11 minutes. {who} was right that this is false."],
                "11 minutes",
            )
            self.read(
                "How long might A have lasted?",
                [f"A possibly lasted 11 minutes. {who} was right that this is false."],
                "Possibly 11 minutes",
            )
        for stem in ("How long was the broadcast", "What duration was the broadcast"):
            for place in ("London", "Paris", "inches"):
                self.read(f"{stem} in {place}?", ["The broadcast lasted 11 minutes."], "11 minutes")

    def test_compact_coordinated_head(self):
        for name, modifier in product(("Name", "Title", "Code"), ("", "possible ")):
            q = f"{name} and {modifier}duration of A?"
            docs = [f"The {name.lower()} of A was Dawn. A might have lasted 11 minutes."]
            self.assertEqual(
                list(measurements.requests(dict(goal=q, format="answer", revision=27))), [1]
            )
            for first in ("Dawn", "Dawn, 11 minutes", "Dawn; 11 minutes"):
                self.read(q, docs, first, fields="MATCH,MATCH")
            if modifier:
                self.read(
                    q, docs, "Dawn; 11 minutes was suggested", fields="MATCH,MATCH", publish=True
                )

    def test_unparsed_insufficient_requires_more_evidence(self):
        for first in (
            "Possibly eleven (11) minutes",
            "Possibly 11 (eleven) minutes",
            "Possibly 6.6 × 10² seconds",
            "Possibly 11 60ths of an hour",
        ):
            attempts = iter((first, "Possibly 660 seconds"))
            votes = iter(("INSUFFICIENT", "SUPPORTED"))
            self.read(
                OPEN,
                [SOURCE, "News at noon."],
                lambda q: next(attempts),
                support=lambda q: next(votes),
            )
        attempts = iter(("(Possibly 11 minutes)", "660 seconds was suggested"))
        votes = iter(("CONTRADICTED", "SUPPORTED"))
        self.read(
            HISTORY,
            [SOURCE, "News at noon."],
            lambda q: next(attempts),
            support=lambda q: next(votes),
            publish=True,
        )

    def test_counted_relative_clauses_and_interrogative_lists(self):
        src = ["The name of A was Dawn. A might have lasted 11 minutes."]
        for prefix in ("What", "Which"):
            q = f"{prefix} name and possible duration of A?"
            self.read(q, src, "Dawn", fields="MATCH,MATCH")
            self.read(q, src, "Dawn; 11 minutes was suggested", fields="MATCH,MATCH", publish=True)
        for prefix in ("", "Report the ", "Give the ", "State the "):
            for phrase in ("minutes A might have lasted", "minutes A lasted", "seconds A lasted"):
                q = prefix + "number of " + phrase + ". Return digits only."
                for value in ("11", "999"):
                    self.read(q, src, value)
            self.read(
                prefix + "number of seconds A lasted.",
                ["A lasted 11 minutes."],
                "660",
                publish=True,
            )

    def test_unassigned_measured_head_stays_blocked(self):
        for q in (
            "Summarize the number of seconds A lasted.",
            "Name plus duration of A?",
            "Name and number of minutes A lasted?",
            "Who spoke and duration?",
            "Name and time taken?",
        ):
            self.assertTrue(measurements.requests(dict(goal=q, format="answer", revision=27)), q)
            self.read(q, ["The name of A was Dawn. A might have lasted 11 minutes."], "999")

    def test_retry_must_prove_a_changed_value(self):
        for q, doc, first, last, fields in (
            (
                "Give the title and possible duration of A.",
                "The title is Dawn. A might have lasted eleven minutes.",
                "Dawn; 11 minutes was suggested; 660 seconds was suggested",
                "Dawn; 660 seconds was suggested",
                "MATCH,MATCH",
            ),
            (
                "How long did A last and how long did B last?",
                "A lasted 11 minutes. B lasted 12 minutes.",
                "11 minutes; 12 minutes; 720 seconds",
                "660 seconds; 720 seconds",
                "MATCH,MATCH",
            ),
            (OPEN, SOURCE, "Possibly 0.011 thousand minutes", "Possibly 660 seconds", "MATCH"),
        ):
            attempts = iter((first, last))
            votes = iter(("CONTRADICTED", "SUPPORTED"))
            self.read(
                q,
                [doc, "News at noon."],
                lambda q: next(attempts),
                support=lambda q: next(votes),
                fields=fields,
            )

    def test_time_taken_and_outcome_status(self):
        src = ["The name of A was Dawn. A might have taken 11 minutes."]
        for q in (
            "What was the time taken by A?",
            "What time did A take?",
            "What time was taken by A?",
        ):
            self.read(q, src, "999")
        for q in (
            "Give the name and time taken by A.",
            "What were the name and time taken by A?",
            "Name and time taken by A?",
            "Give the name, time taken by A.",
        ):
            for value in ("999", "11"):
                self.read(q, src, "Dawn; " + value, fields="MATCH,MATCH")
        reader, rid, _ = self.read(OPEN, [SOURCE], "Possibly 11 minutes", publish=True)
        with reader.connection(rid) as db:
            db.execute("UPDATE run SET status='unresolved'")
        for action in (
            lambda: ledger.replay(reader, rid),
            lambda: reader.view(rid),
            lambda: evidence_views.page(reader, rid, "calls"),
        ):
            with self.assertRaises(ValueError):
                action()

    def test_unassigned_units_with_and_without_actors(self):
        doc = ["The title is Dawn. A might have lasted 11 minutes."]
        for q in (
            "What were the elapsed seconds for A?",
            "What were the seconds elapsed?",
            "What were the total minutes?",
        ):
            self.read(q, doc, "999")
        for field in (
            "elapsed seconds for A",
            "time that A lasted",
            "total time for A",
            "minutes A took",
        ):
            self.read(f"Give the title and {field}.", doc, "Dawn; 999", fields="MATCH,MATCH")

    def test_projection_binds_question_to_independent_check(self):
        reader, rid, _ = self.read(OPEN, [SOURCE], "Possibly 660 seconds", publish=True)
        with reader.connection(rid) as db:
            db.execute("UPDATE ev_decisions SET question=?", (ACTUAL,))
            row = db.execute("select * from ev_decisions where state='SUPPORTED'").fetchone()
            with self.assertRaisesRegex(ValueError, "Changed decision question"):
                formal.vertex(db, row)
        with self.assertRaises(ValueError):
            ledger.replay(reader, rid)

    def test_unassigned_numerals_require_a_role(self):
        docs = ["The title is Dawn. A might have taken 11 minutes to complete the race."]
        for tail in (
            "time to complete the race",
            "time from start to finish for A",
            "time consumed by A",
            "time to completion for A",
            "time on task for A",
            "time A ran for",
            "time for which A ran",
            "period A lasted",
            "span of the race",
        ):
            self.read(f"What was the {tail}?", docs, "999")
            self.read(f"Give the title and {tail}.", docs, "Dawn; 999", fields="MATCH,MATCH")
        self.read(
            "What is the code?", ["The code was 009. A lasted 11 minutes."], "009", publish=True
        )

    def test_projection_rebuilds_writer_scope(self):
        for sql in (
            "UPDATE ev_obligations SET question='How long did A last?' WHERE kind='answer'",
            "UPDATE ev_turns SET request=json_set(request, '$.question','How long did A last?') WHERE role='answer'",
        ):
            reader, rid, _ = self.read(OPEN, [SOURCE], "Possibly 660 seconds", publish=True)
            with reader.connection(rid) as db:
                db.execute(sql)
                row = db.execute("select * from ev_decisions where state='SUPPORTED'").fetchone()
                with self.assertRaises(ValueError):
                    formal.vertex(db, row)
            with self.assertRaises(ValueError):
                ledger.replay(reader, rid)

    def test_qualified_header_constraints(self):
        for directive in (
            "Output the value alone.",
            "Do not qualify the answer.",
            "Respond with one word.",
        ):
            for question in (directive + "\nQuestion: " + OPEN, OPEN + " " + directive):
                self.read(question, [SOURCE], "Possibly 660 seconds")
        self.read(
            "Format: Markdown\nQuestion: " + OPEN, [SOURCE], "Possibly 660 seconds", publish=True
        )

    def test_direction_verbs_and_prepositions(self):
        for verb, preposition, (q, unit, scale) in product(
            (
                "Answer",
                "Respond",
                "Reply",
                "Give",
                "Report",
                "Use",
                "Express",
                "Return",
                "Output",
                "Write",
                "Show",
                "Provide",
            ),
            ("in", "as", "using", "with"),
            (
                ("How long did A last?", "milliseconds", "ms"),
                ("How much did A weigh?", "grams", "g"),
                ("How far did A travel?", "meters", "m"),
            ),
        ):
            task = f"{q} {verb} {preposition} {unit}."
            reqs = measurements.requests(dict(goal=task, format="answer", revision=27))
            self.assertEqual([req.target for req in reqs.values()], [scale], task)
        self.read(
            "How long did A last? Answer as milliseconds.", ["A lasted 14 min."], "840 seconds"
        )
        self.read(
            "How long did A last? Answer as milliseconds.",
            ["A lasted 14 min."],
            "840000 ms",
            publish=True,
        )

    def test_header_variants_and_negative_destinations(self):
        for sep in ("\nquestion: ", " Question: ", "\nQUESTION: ", "\nQuestion:\n"):
            q = "Do not qualify the answer." + sep + "How long might A have lasted?"
            self.read(q, ["A possibly lasted four minutes."], "Possibly 4 minutes")
        q = "How long did A last?"
        for prefix in (
            "Do not use minutes.",
            "Do not answer in minutes.",
            "Avoid minutes.",
            "Do not give it in minutes.",
            "Do not show the duration in minutes.",
            "Do not state the answer in minutes.",
            "Do not use hours or minutes.",
            "Never give the result in minutes.",
        ):
            for question in (q + " " + prefix, prefix + "\nQuestion: " + q):
                self.read(question, ["A lasted four minutes."], "4 minutes")
        self.read(
            q + " Do not use minutes.", ["A lasted four minutes."], "240 seconds", publish=True
        )

    def test_mixed_historical_retry_and_unit_pronouns(self):
        for first in (
            "Possibly 11 minutes was the suggestion",
            "Possibly 11 minutes, the source suggested",
            "Suggested: Possibly 11 minutes",
        ):
            attempts = iter((first, "660 seconds was suggested"))
            votes = iter(("CONTRADICTED", "SUPPORTED"))
            self.read(
                HISTORY,
                [SOURCE, "News at noon."],
                lambda q: next(attempts),
                support=lambda q: next(votes),
            )
        for verb, pronoun in product(("Give", "State", "Express"), ("it", "this", "that")):
            q = f"How long did J7 last? {verb} {pronoun} in seconds."
            self.read(q, ["J7 lasted 9 minutes."], "540 seconds", publish=True)
            self.read(q, ["J7 lasted 9 minutes."], "9 minutes; 540 seconds", fields="MATCH,MATCH")

    def test_mixed_claim_retry(self):
        for (goal, src, first, last), vote in product(
            (
                (
                    ACTUAL,
                    "The broadcast lasted 11 minutes.",
                    "Possibly 11 minutes? No. Definitely 11 minutes.",
                    "660 seconds",
                ),
                (
                    ACTUAL,
                    "The broadcast lasted 11 minutes.",
                    "Possibly 11 minutes was suggested, but it lasted 11 minutes.",
                    "660 seconds",
                ),
                (
                    HISTORY,
                    SOURCE,
                    "Possibly 11 minutes, the source suggested",
                    "660 seconds was suggested",
                ),
            ),
            ("INSUFFICIENT", "CONTRADICTED"),
        ):
            attempts = iter((first, last))
            votes = iter((vote, "SUPPORTED"))
            self.read(
                goal,
                [src, "News at noon."],
                lambda q: next(attempts),
                support=lambda q: next(votes),
            )

    def test_named_factual_inventory(self):
        for subject in ("the broadcast", "May", "Mira"):
            q = f"How long did {subject} last?"
            value = f"{subject} lasted 9 minutes."
            for order in permutations((value, f"Correction: {subject} lasted 10 minutes.")):
                self.read(q, list(order), "540 seconds", cite="A" if order[0] == value else "B")
            for other in (
                "The recording lasted 10 minutes.",
                f"{subject} lasted 540 seconds.",
                f"{subject} possibly lasted 10 minutes.",
            ):
                self.read(q, [value, other], "540 seconds", publish=True)

    def test_named_inventory_spacing_and_speakers(self):
        for prefix, gap in product(("The", "The original"), ("  ", "\t", "\n", "\u00a0")):
            self.read(
                f"How long did {prefix} broadcast last?",
                [
                    f"{prefix} broadcast lasted 4 minutes.",
                    f"Correction: {prefix}{gap}broadcast lasted 5 minutes.",
                ],
                "240 seconds",
            )
        for subject in ("it", "the speech"):
            q = f"Who spoke and how long did {subject} last?"
            for owner in ("Mira", "Lena"):
                self.read(
                    q,
                    ["Mira spoke for 4 minutes.", f"Correction: {owner} spoke for 5 minutes."],
                    "Mira; 240 seconds",
                    fields="MATCH,MATCH",
                    publish=False,
                )

    def test_bare_alias_changes_strength(self):
        for prior, vote, (goal, answer) in product(
            ("11/60 h", "0.011E+03 min", "11 min. (660 s)"),
            ("INSUFFICIENT", "CONTRADICTED"),
            ((OPEN, "Possibly 660 seconds"), (HISTORY, "660 seconds was suggested")),
        ):
            attempts = iter((prior, answer))
            votes = iter((vote, "SUPPORTED"))
            self.read(
                goal,
                [SOURCE, "News at noon."],
                lambda q: next(attempts),
                support=lambda q: next(votes),
                publish=True,
            )

    def test_speaker_assignment_cannot_depend_on_source_order(self):
        q = "Who spoke and how long did it last?"
        for a, b in permutations(("May", "Mira")):
            for doc in (
                [f"{a} spoke for 8 minutes. {b} spoke for 8 minutes."],
                [f"{a} spoke for 8 minutes.", f"{b} spoke for 8 minutes."],
            ):
                self.read(q, doc, f"{a}; 480 seconds", fields="MATCH,MATCH")
        for actor, verb in product(("Mira", "May", "A"), ("ran for", "stayed in second place for")):
            self.read(
                f"How long did {actor} speak?",
                [f"{actor} spoke for 8 minutes.", f"{actor} {verb} 9 minutes."],
                "480 seconds",
                publish=True,
            )

    def test_independent_properties_of_a_local_actor(self):
        for actor in ("A", "B2", "H"):
            for action, past in (("last", "lasted"), ("speak", "spoke for")):
                docs = [f"{actor} {past} 11 minutes.", f"{actor} weighed 3 kilograms."]
                q = f"How long did {actor} {action}"
                self.read(q + "?", docs, "660 s", publish=True)
                self.read(
                    q + f" and how much did {actor} weigh?",
                    docs,
                    "660 s; 3000 g",
                    cite="A,B",
                    fields="MATCH,MATCH",
                    publish=True,
                )
                self.read(q + "?", [docs[0], f"{actor} lasted 3 kilograms."], "660 s")

    def test_pair_of_local_measurements_in_one_passage(self):
        for who in ("A", "Q4"):
            for q in (
                f"Give the mass and width of {who}.",
                f"What were the mass and width of {who}?",
                f"Give the mass of {who} and the width of {who}.",
            ):
                self.read(
                    q,
                    [f"{who} weighed 3 kilograms. The width of {who} was 2 meters."],
                    "3000 g; 200 cm",
                    fields="MATCH,MATCH",
                    publish=True,
                )

    def test_uncited_named_retractions_and_other_properties(self):
        for who in ("the broadcast", "Mira"):
            for tail in (
                "Correction: it lasted 12 minutes.",
                "That value is incorrect.",
                "Correction: 12 minutes.",
                f"{who} never happened.",
            ):
                self.read(
                    f"How long did {who} last?", [f"{who} lasted 11 minutes.", tail], "11 minutes"
                )
        src = "A lasted 4 minutes."
        for tail in ("The mass of B might have been 3 kg.", "Correction: The mass of B was 3 kg."):
            for docs, cite in (([src + " " + tail], "A"), ([src, tail], "A"), ([tail, src], "B")):
                self.read("How long did A last?", docs, "240 s", cite=cite, publish=True)

    def test_time_activities_disjoint_from_length(self):
        for (verb, statement), other in product(
            (("speak", "spoke for"), ("stay in second place", "stayed in second place for")),
            ("A traveled 2 m.", "The length of A was 2 m."),
        ):
            self.read(
                f"How long did A {verb}?",
                [f"A {statement} 11 minutes.", other],
                "660 seconds",
                publish=True,
            )

    def test_actor_precedes_axis_requirement(self):
        for axis, actor, verb in product(
            ("width", "height", "depth", "length"), ("A", "B"), ("traveled", "travelled")
        ):
            docs = [f"The {axis} of A was 8 meters.", f"{actor} {verb} 9 meters."]
            self.read(f"What was the {axis} of A?", docs, "800 cm", publish=True)
            self.read(f"What was the {axis} of A?", docs[::-1], "800 cm", publish=True, cite="A,B")

    def test_event_activity_and_distinct_repeated_retry(self):
        for goal, src, rival in (
            ("How long did A speak?", "A spoke for 8 minutes.", "A lasted 9 minutes."),
            ("How long did A last?", "A lasted 8 minutes.", "A spoke for 9 minutes."),
            ("What was the length of A?", "The length of A was 8 meters.", "A traveled 9 meters."),
        ):
            self.read(
                goal, [src, rival], "800 cm" if "meters" in src else "480 seconds", publish=True
            )
        for (q, frame), vote in product(
            ((ACTUAL, "{}"), (OPEN, "Possibly {}"), (HISTORY, "{} was suggested")),
            ("CONTRADICTED", "INSUFFICIENT"),
        ):
            src = "The broadcast " + ("" if q == ACTUAL else "possibly ") + "lasted 8 minutes."
            attempts = iter((frame.format("9 min (540 seconds)"), frame.format("480 seconds")))
            votes = iter((vote, "SUPPORTED"))
            self.read(
                q,
                [src, "News at noon."],
                lambda q: next(attempts),
                support=lambda q: next(votes),
                publish=True,
            )

    def test_negative_vote_survives_nonassertion_filters(self):
        for first, vote in product(
            ("Note: Possibly 11 minutes", "Sorry, possibly 11 minutes", "[Possibly 11 minutes]"),
            ("CONTRADICTED", "INSUFFICIENT"),
        ):
            attempts = iter((first, "Possibly 660 seconds"))
            votes = iter((vote, "SUPPORTED"))
            reader, rid, _ = self.read(
                OPEN,
                [SOURCE, "News at noon."],
                lambda q: next(attempts),
                support=lambda q: next(votes),
            )
            with reader.connection(rid) as db:
                self.assertEqual(
                    [r[0] for r in db.execute("select state from ev_decisions order by id")],
                    [vote, "prior objection"],
                )

    def test_direct_names_and_labels_in_separate_statements(self):
        for actor, other in permutations(("Mira", "May", "A"), 2):
            for maybe, cite in product((False, True), ("A", "A,B")):
                q = (
                    f"How long might {actor} have spoken?"
                    if maybe
                    else f"How long did {actor} speak?"
                )
                src = f"{actor} " + ("possibly " if maybe else "") + "spoke for 8 minutes."
                answer = ("Possibly " if maybe else "") + "480 seconds"
                self.read(
                    q, [src, f"{other} spoke for 9 minutes."], answer, cite=cite, publish=True
                )
                if maybe and cite == "A":
                    self.read(q, [src, "She spoke for 9 minutes."], answer)

    def test_unresolved_pronoun_cannot_ground_named_subject(self):
        for subject, (verb, past) in product(
            ("the broadcast", "the recording", "the speech"),
            (("last", "lasted"), ("run", "ran for")),
        ):
            self.read(f"How long did {subject} {verb}?", [f"It {past} 11 minutes."], "660 seconds")
        text = "It lasted eleven minutes."
        for q, value in (
            ("Return the exact answer.\nQuestion: How many minutes did the broadcast last?", "11"),
            ("What is the length of the recording in seconds?", "660 seconds"),
        ):
            self.read(q, [text], value)
            req = measurements.requests(dict(goal=q, format="answer", revision=26))[0]
            source = measurements.Passage(1, 1, 0, text, "", "", False, False)
            self.assertEqual(measurements.binding(req, value, [source])["status"], "bound")

    def test_named_complement_cannot_be_replaced_by_another_title(self):
        for head in ("speech", "broadcast", "recording"):
            q = f"How long did the {head} of Mira last?"
            self.read(q, [f"The {head} of Lena lasted 7 minutes."], "420 seconds")
            self.read(q, [f"The {head} of Mira lasted 7 minutes."], "420 seconds", publish=True)
        self.read(
            "How long did the broadcast of the feature selected for the festival last?",
            ["The broadcast of Dawn lasted 7 minutes."],
            "420 seconds",
        )

    def test_explicit_factual_correction(self):
        src = "J7 might have lasted 8 minutes."
        correction = "Correction: J7 actually lasted 10 minutes."
        for docs in ([src, correction], [correction, src], [src + " " + correction]):
            cite = "A,B" if len(docs) == 2 else "A"
            self.read(
                "What possible duration was given for J7?",
                docs,
                "480 seconds was suggested",
                cite=cite,
                publish=True,
            )
            self.read("How long might J7 have lasted?", docs, "Possibly 480 seconds", cite=cite)
            self.read("How long did J7 last?", docs, "600 seconds", cite=cite, publish=True)

    def test_open_named_complement(self):
        for actor in ("Mira", "Lena"):
            self.read(
                "How long might the speech of Mira have lasted?",
                [f"The speech of {actor} might have lasted 7 minutes."],
                "Possibly 420 seconds",
                publish=actor == "Mira",
            )

    def test_explicit_complement_inventory(self):
        for phrase in ("speech of Mira", "broadcast of Lena"):
            for order in permutations(
                (f"The {phrase} lasted 7 minutes.", f"The {phrase} lasted 8 minutes.")
            ):
                q = f"How long did the {phrase} last?"
                self.read(q, list(order), "420 seconds", cite="A" if "7" in order[0] else "B")

    def test_named_may_complement_and_modal(self):
        for head in ("speech", "recording", "broadcast"):
            subject = f"the {head} of May"
            q = f"How long did {subject} last?"
            self.read(q, [f"The {head} of May lasted 13 minutes."], "780 seconds", publish=True)
            for modal in ("might", "may"):
                src = [f"The {head} of May {modal} have lasted 13 minutes."]
                self.read(
                    f"How long might {subject} have lasted?",
                    src,
                    "Possibly 780 seconds",
                    publish=True,
                )
                self.read(q, src, "780 seconds")

    def test_unrelated_correction_with_named_subject(self):
        for subject, maybe in product(("the broadcast", "May", "Mira", "J7"), (False, True)):
            q = (
                f"How long might {subject} have lasted?"
                if maybe
                else f"How long did {subject} last?"
            )
            value = ("Possibly " if maybe else "") + "480 seconds"
            src = subject + (" might have" if maybe else "") + " lasted 8 minutes."
            for prefix in ("", "Correction: "):
                self.read(q, [src, prefix + "The width of B was 9 meters."], value, publish=True)

    def test_named_running_is_not_generic_endurance(self):
        for name in ("Mira", "May", "K3"):
            src = [f"{name} ran for 14 minutes."]
            self.read(f"How long did {name} last?", src, "840 seconds")
            self.read(f"How long did {name} run?", src, "840 seconds", publish=True)
            self.read(
                f"How long might {name} have lasted?",
                [f"{name} might have run for 14 minutes."],
                "Possibly 840 seconds",
            )
        self.read(ACTUAL, ["The broadcast ran for 14 minutes."], "840 seconds", publish=True)

    def test_different_direct_works_and_joint_operands(self):
        for a, b in (
            ("the broadcast", "the recording"),
            ("the speech of Lena", "the speech of Mira"),
            ("the recording of May", "the broadcast of Lena"),
        ):
            for maybe, prefix in product((False, True), ("", "Correction: ")):
                q = f"How long might {a} have lasted?" if maybe else f"How long did {a} last?"
                src = a + (" might have" if maybe else "") + " lasted 6 minutes."
                self.read(
                    q,
                    [src, prefix + b + " lasted 9 minutes."],
                    ("Possibly " if maybe else "") + "360 seconds",
                    publish=True,
                )
        src = ["B7 might have lasted 13 minutes.", "E9 may have lasted 17 minutes."]
        for answer in ("Yes", "Possibly 780 seconds and 1020 seconds", "Possibly 13 minutes"):
            self.read(
                "Could B7 have lasted 13 minutes and E9 17 minutes together?",
                src,
                answer,
                cite="A,B",
            )

    def test_joint_quantity_premises_are_not_a_group_witness(self):
        src = ["B7 might have lasted 13 minutes.", "E9 may have lasted 17 minutes."]
        for goal in (
            "Could B7 have lasted 13 minutes and E9 have lasted 17 minutes?",
            "Could B7 and E9 have lasted 13 and 17 minutes respectively?",
            "Could B7 and E9 have lasted 13 minutes and 17 minutes together?",
        ):
            self.read(goal, src, "Possibly 780 seconds and 1020 seconds", cite="A,B")
            self.read(goal, src, "Yes", cite="A,B")

    def test_boolean_measurement_needs_entailment(self):
        for question in (
            "Did the broadcast last eleven minutes?",
            "Did the broadcast last 11 minutes?",
            "Was the broadcast 11 minutes long?",
            "Is it true the broadcast lasted eleven minutes?",
        ):
            for answer in ("Yes", "No"):
                self.read(question, [SOURCE], answer)
        self.read("Did B7 last 13 minutes?", ["B7 might have lasted 13 minutes."], "Yes")

    def test_uncited_abbreviated_work_is_not_a_distinct_subject(self):
        for work, name, prefix in product(
            ("speech", "recording", "broadcast"), ("May", "Mira"), ("", "Correction: ")
        ):
            q = f"How long did the {work} of {name} last?"
            credited = f"The {work} of {name} lasted 8 minutes."
            other = f"{prefix}The {work} lasted 10 minutes."
            for order in permutations((credited, other)):
                with self.subTest(question=q, docs=order):
                    self.read(
                        q, list(order), "480 seconds", cite="A" if order[0] == credited else "B"
                    )
            self.read(q, [credited, other], "480 seconds", cite="A,B")
            self.read(
                q,
                [credited, f"{prefix}The {work} of Lena lasted 10 minutes."],
                "480 seconds",
                publish=True,
            )

    def test_distinct_work_and_actor_in_both_roles(self):
        for q, src, answer, rivals in (
            (
                ACTUAL,
                "The broadcast lasted 11 minutes.",
                "660 seconds",
                (
                    "May spoke for 13 minutes.",
                    "Lena possibly spoke for 13 minutes.",
                    "Mira ran for 13 minutes.",
                ),
            ),
            (
                OPEN,
                SOURCE,
                "Possibly 660 seconds",
                (
                    "May spoke for 13 minutes.",
                    "Lena possibly spoke for 13 minutes.",
                    "Mira ran for 13 minutes.",
                ),
            ),
            (
                "How long did Mira speak?",
                "Mira spoke for 13 minutes.",
                "780 seconds",
                ("The broadcast of Lena lasted 11 minutes.",),
            ),
            (
                "How long might Mira have spoken?",
                "Mira possibly spoke for 13 minutes.",
                "Possibly 780 seconds",
                ("The broadcast of Lena lasted 11 minutes.",),
            ),
        ):
            for rival in rivals:
                for order in permutations((src, rival)):
                    for cite in ("A,B", "A" if order[0] == src else "B"):
                        with self.subTest(q=q, order=order, cite=cite):
                            self.read(q, list(order), answer, cite=cite, publish=True)
        for other in ("Broadcast", "It", "This", "That"):
            self.read(
                ACTUAL,
                ["The broadcast lasted 11 minutes.", f"{other} lasted 10 minutes."],
                "660 seconds",
            )

    def test_actor_work_and_abbreviation_matrix(self):
        # Each subject maps to a set of possible referents for this test.
        # A shortened description overlaps each named instance. Speech and
        # talk share referents. A person's name may also abbreviate their work.
        people = ("Lena", "Mira", "May")
        roles = {"talk": 1, "speech": 1, "recording": 2, "broadcast": 3}
        subjects = {p: {(role, p) for role in roles.values()} for p in people}
        for word, role in roles.items():
            subjects["the " + word] = {(role, None)}
            for person in people[1:]:
                subjects[f"the {word} of {person}"] = {(role, person)}

        total = accepted = 0
        for actor, maybe in product(subjects, (False, True)):
            q = f"How long might {actor} have lasted?" if maybe else f"How long did {actor} last?"
            req = measurements.requests(dict(goal=q, revision=27, format="answer"))[0]
            answer = ("Possibly " if maybe else "") + "480 seconds"
            text = actor + (" possibly" if maybe else "") + " lasted 8 minutes."
            original = measurements.Passage(1, 1, 0, text, "", "", False, False)
            # A bare capitalized word plus "lasted" could be an
            # abbreviated event. An explicit activity supplies a role.
            rivals = [(other, "lasted") for other in subjects]
            rivals.extend((person, "spoke for") for person in people)
            for (other, action), reverse, both in product(rivals, (False, True), (False, True)):
                rival = measurements.Passage(
                    2, 2, 0, f"Correction: {other} {action} 10 minutes.", "", "", False, False
                )
                inventory = [rival, original] if reverse else [original, rival]
                result = measurements.binding(
                    req,
                    answer,
                    inventory if both else [original],
                    inventory=lambda: iter(inventory),
                )
                overlaps = not subjects[actor].isdisjoint(subjects[other])
                if other in people:
                    # Explicit speaking time is separate from the same
                    # actor's generic duration. A matching work name can
                    # still refer to the speaker's contribution.
                    overlaps = action == "lasted" or actor not in people and overlaps
                if actor not in people and other not in people:
                    ((a, x),) = subjects[actor]
                    ((b, y),) = subjects[other]
                    overlaps |= a == b and (x is None or y is None)
                bound = result["status"] == "bound"
                self.assertEqual(bound, not overlaps, (q, other, reverse, both, result))
                if bound:
                    self.assertEqual(result["source"], 1)
                total += 1
                accepted += bound
        self.assertEqual((total, accepted), (2160, 1336))

    def test_companion_formatting_cannot_discharge_an_objection(self):
        goal = "Give the title and possible duration of A."
        docs = ["The title is Dawn. A might have lasted eleven minutes.", "News at noon."]
        last = "Dawn; 660 seconds was suggested"
        for title, vote in product(
            (
                "**Dawn**",
                "__Dawn__",
                "Ｄａｗｎ",
                "“Dawn”",
                "Da\u200bwn",
                "D*aw*n",
                "'Dawn'",
                "«Dawn»",
                "„Dawn“",
                "〈Dawn〉",
                "”Dawn”",
                "❝Dawn❞",
                "𝐃𝐚𝐰𝐧",
                "- Dawn",
                "<b>Dawn</b>",
                "Title: Dawn",
                "‵Dawn′",
                "Dawn\u034f",
                "D a w n",
                "D_aw_n",
                "# Dawn",
                "## Dawn",
                "• Dawn",
                "+ Dawn",
                "1. Dawn",
                "Dawn。",
                "Ｄａｗｎ｡",
                "The title is Dawn",
                "Title Dawn",
                "Dawn is the title",
            ),
            ("INSUFFICIENT", "CONTRADICTED"),
        ):
            attempts = iter((title + "; 11 minutes was suggested", last))
            votes = iter((vote, "SUPPORTED"))
            with self.subTest(title=title, vote=vote):
                reader, rid, _ = self.read(
                    goal,
                    docs,
                    lambda q: next(attempts),
                    support=lambda q: next(votes),
                    fields="MATCH,MATCH",
                )
                with reader.connection(rid) as db:
                    self.assertEqual(
                        db.execute(
                            "select state from ev_decisions order by id desc limit 1"
                        ).fetchone()[0],
                        "prior objection",
                    )
        for vote in ("INSUFFICIENT", "CONTRADICTED"):
            attempts = iter(("Dusk; 11 minutes was suggested", last))
            votes = iter((vote, "SUPPORTED"))
            self.read(
                goal,
                docs,
                lambda q: next(attempts),
                support=lambda q: next(votes),
                fields="MATCH,MATCH",
                publish=True,
            )
        for question, old in (
            (goal, "Dusk"),
            ("Give the code and possible duration of A.", "Ｄａｗｎ"),
            ("Give the code and possible duration of A.", "DAWN"),
        ):
            key = ledger.decision_keys(dict(goal=question, format="answer", revision=27))
            self.assertNotEqual(key(old + "; 11 minutes was suggested"), key(last))

    def test_correction_property_and_adverb_are_not_actor_names(self):
        for correction in (
            "Duration was",
            "Runtime was",
            "Length was",
            "Time was",
            "Total was",
            "Actually lasted",
            "Instead lasted",
            "Programme lasted",
            "Event lasted",
            "Show lasted",
        ):
            other = f"Correction: {correction} 7 minutes."
            for goal, src, answer in (
                (ACTUAL, "The broadcast lasted 11 minutes.", "660 seconds"),
                (OPEN, SOURCE, "Possibly 660 seconds"),
            ):
                with self.subTest(goal=goal, correction=correction):
                    self.read(goal, [src, other], answer)
                    self.read(goal, [other, src], answer, cite="B")
                    self.read(goal, [src, other], answer, cite="A,B")
                    self.read(goal, [src + " " + other], answer)
            self.read(HISTORY, [SOURCE, other], "660 seconds was suggested", publish=True)

    def test_bare_words_cannot_discharge_event_corrections(self):
        for word in (
            "Airing",
            "Transmission",
            "Former",
            "Latter",
            "Overall",
            "Altogether",
            "Today",
        ):
            rival = f"Correction: {word} lasted 12 minutes."
            for goal, src, answer in (
                (ACTUAL, "The broadcast lasted 11 minutes.", "660 seconds"),
                (OPEN, SOURCE, "Possibly 660 seconds"),
            ):
                with self.subTest(goal=goal, rival=rival):
                    self.read(goal, [src, rival], answer)
                    self.read(goal, [rival, src], answer, cite="B")
                    self.read(goal, [src, rival], answer, cite="A,B")
            self.read(HISTORY, [SOURCE, rival], "660 seconds was suggested", publish=True)
        self.read(
            ACTUAL,
            [
                "The broadcast lasted 11 minutes. The recording lasted 6 minutes. Correction: Former lasted 12 minutes."
            ],
            "11 minutes",
        )
        for name in ("Lily", "Emily", "Holly", "Polly", "Billy", "Sally", "Dolly", "Molly"):
            for maybe in (False, True):
                q = "How long might Nina have spoken?" if maybe else "How long did Nina speak?"
                source = "Nina " + ("possibly " if maybe else "") + "spoke for 11 minutes."
                self.read(
                    q,
                    [source, f"{name} spoke for 10 minutes."],
                    ("Possibly " if maybe else "") + "660 seconds",
                    publish=True,
                )

    def test_modifier_veto_and_explicit_speaking_roles(self):
        from myrmia import measurement_scope as scoped

        self.assertEqual(len(scoped._modifiers()), 21101)
        for name, ok in (
            ("Actually", False),
            ("Overall", False),
            ("Yesterday", False),
            ("Early", False),
            ("Actually Molly", False),
            ("She", False),
            ("Molly", True),
        ):
            rival = f"Correction: {name} spoke for 7 minutes."
            for maybe in (False, True):
                q = "How long might Nina have spoken?" if maybe else "How long did Nina speak?"
                src = "Nina " + ("possibly " if maybe else "") + "spoke for 11 minutes."
                answer = ("Possibly " if maybe else "") + "660 seconds"
                for docs, cite in (
                    ([src, rival], "A"),
                    ([rival, src], "B"),
                    ([src, rival], "A,B"),
                    ([src + " " + rival], "A"),
                ):
                    with self.subTest(q=q, name=name, cite=cite):
                        self.read(q, docs, answer, cite=cite, publish=ok)

    def test_modifier_inventory_is_required_and_digest_bound(self):
        from unittest.mock import patch
        from myrmia import measurement_scope as scoped

        self.addCleanup(scoped._modifiers.cache_clear)
        with patch.object(scoped, "files") as files:
            resource = files.return_value.joinpath.return_value
            scoped._modifiers.cache_clear()
            resource.read_bytes.return_value = b"actually\\n"
            with self.assertRaisesRegex(ValueError, "Changed WordNet"):
                scoped._modifiers()
            resource.read_bytes.side_effect = FileNotFoundError()
            with self.assertRaises(FileNotFoundError):
                scoped._modifiers()

    def test_companion_difference_needs_whole_words(self):
        cfg = dict(goal="Give the title and duration.")
        for before, after, ok in (
            ("The title is Dawn", "Dawn", False),
            ("Dawn", "Dawn is the title", False),
            ("Dawn", "D a w n", False),
            ("Ann", "Joanne", True),
            ("Dawn", "Dusk", True),
        ):
            for old, new in ((before, after), (after, before)):
                self.assertEqual(ledger._changed_companion(cfg, old, new), ok)

    def test_direct_speaker_eligibility(self):
        for name in (
            "Everyone",
            "Everybody",
            "She",
            "He",
            "It",
            "They",
            "You",
            "We",
            "I",
            "Unsurprisingly",
            "Thereupon",
            "Previously",
            "Rose",
            "Qzora",
            "The talk",
            "molly",
            "MOLLY",
            "Molly",
            "Mira",
        ):
            source = f"{name} spoke for 11 minutes."
            ok = name in ("Molly", "Mira")
            for q in (
                "Who spoke and how long did it last?",
                "Give the speaker's name and how long they spoke.",
                "Who spoke and how long did they speak?",
            ):
                with self.subTest(q=q, name=name):
                    self.read(q, [source], f"{name}; 660 seconds", fields="MATCH,MATCH", publish=ok)
        self.read(
            "How long did Qzora speak?",
            ["Qzora spoke for 11 minutes."],
            "660 seconds",
            publish=True,
        )
        self.read(
            "How long did the speech of Nina last?",
            ["The speech of Nina lasted 11 minutes.", "The speech of Everyone lasted 7 minutes."],
            "660 seconds",
        )

    def test_anonymous_rivals_and_inventory(self):
        for word in ("Everyone", "Unsurprisingly", "You", "We", "I", "Molly"):
            rival = f"Correction: {word} spoke for 7 minutes."
            for maybe in (False, True):
                q = "How long might Nina have spoken?" if maybe else "How long did Nina speak?"
                src = "Nina " + ("possibly " if maybe else "") + "spoke for 11 minutes."
                for docs, cite in (
                    ([src, rival], "A"),
                    ([rival, src], "B"),
                    ([src, rival], "A,B"),
                    ([src + " " + rival], "A"),
                ):
                    with self.subTest(q=q, word=word, cite=cite):
                        self.read(
                            q,
                            docs,
                            ("Possibly " if maybe else "") + "660 seconds",
                            cite=cite,
                            publish=word == "Molly",
                        )
        self.read(
            "How long did Nina speak?",
            ["Nina spoke for 11 minutes.", "Everyone spoke for 11 minutes."],
            "11 minutes",
        )

    def test_paired_actor_cannot_be_chosen_by_scale(self):
        q = "Who spoke and how long did the talk last?"
        duration = "The talk lasted 600 seconds."
        source = "Alice spoke for 10 minutes."
        for docs in permutations((duration, source)):
            for name in ("Alice", "Nina"):
                for cite in ("A,B", "A" if docs[0] == duration else "B"):
                    with self.subTest(docs=docs, name=name, cite=cite):
                        self.read(
                            q,
                            list(docs),
                            name + "; 600 seconds",
                            fields="MATCH,MATCH",
                            cite=cite,
                            publish=name == "Alice" and cite == "A,B",
                        )
        self.read(
            q, [source, "Bob spoke for 600 seconds."], "Alice; 600 seconds", fields="MATCH,MATCH"
        )

    def test_mixed_companion_retries(self):
        docs = [
            "The title is Dawn. The code is G05. A might have lasted eleven minutes.",
            "News at noon.",
        ]
        for reversed_fields, vote in product((False, True), ("CONTRADICTED", "INSUFFICIENT")):
            order = "code, title" if reversed_fields else "title, code"
            goal = f"Give the {order} and possible duration of A."

            def value(title, code, amount):
                pair = (code, title) if reversed_fields else (title, code)
                return "; ".join((*pair, amount + " was suggested"))

            last = value("Dawn", "G05", "660 seconds")
            for title, code, ok in (
                ("DAWN", "G05", False),
                ("D_awn", "G05", False),
                ("Dusk", "G05", True),
                ("Dawn", "g05", True),
                ("Dawn", "G5", True),
            ):
                attempts = iter((value(title, code, "11 minutes"), last))
                votes = iter((vote, "SUPPORTED"))
                with self.subTest(goal=goal, title=title, code=code, vote=vote):
                    self.read(
                        goal,
                        docs,
                        lambda q: next(attempts),
                        support=lambda q: next(votes),
                        fields="MATCH,MATCH,MATCH",
                        publish=ok,
                    )
        for old, new in (
            ("Title D awn", "Dawn"),
            ("The title is D a w n", "Dawn"),
            ("D awn is the title", "Dawn"),
            ("The title is Dawn", "The title was Dawn"),
            ("Title Dawn", "Answer Dawn"),
        ):
            for vote in ("CONTRADICTED", "INSUFFICIENT"):
                attempts = iter(
                    (old + "; 11 minutes was suggested", new + "; 660 seconds was suggested")
                )
                votes = iter((vote, "SUPPORTED"))
                self.read(
                    "Give the title and possible duration of A.",
                    docs,
                    lambda q: next(attempts),
                    support=lambda q: next(votes),
                    fields="MATCH,MATCH",
                )
        cfg = dict(goal="Give the name and duration.", format="answer", revision=27)
        for old, new in (
            ("Nina Bell", "Nina Ford"),
            ("Mary Ann", "Dr Maryann"),
            ("The answer is Vera", "Nina"),
        ):
            self.assertFalse(ledger._changed_companion(cfg, old, new))
            self.assertFalse(ledger._changed_companion(cfg, new, old))

    def test_given_names_snapshot(self):
        from unittest.mock import patch
        from myrmia import measurement_scope as scoped

        self.assertEqual(len(scoped._given_names()), 53615)
        self.addCleanup(scoped._given_names.cache_clear)
        with patch.object(scoped, "files") as files:
            scoped._given_names.cache_clear()
            resource = files.return_value.joinpath.return_value
            resource.read_bytes.return_value = b"molly"
            with self.assertRaisesRegex(ValueError, "Changed first name"):
                scoped._given_names()
            resource.read_bytes.side_effect = FileNotFoundError()
            with self.assertRaises(FileNotFoundError):
                scoped._given_names()

    def test_speaker_pair_keeps_the_requested_action(self):
        doc = ["Alice spoke for 10 minutes."]
        for action in (
            "how long did the speaker run",
            "how long did the speaker travel",
            "how long did the speaker stay in second place",
            "how long did they run",
            "how long they ran",
            "how long the speaker stayed in second place",
            "how long they travelled",
        ):
            for lead in ("Who spoke and ", "Give the speaker's name and "):
                self.read(lead + action + "?", doc, "Alice; 600 seconds", fields="MATCH,MATCH")
        for action in (
            "how long did the speaker speak",
            "how long they spoke",
            "how long did they speak",
        ):
            self.read(
                "Who spoke and " + action + "?",
                doc,
                "Alice; 600 seconds",
                fields="MATCH,MATCH",
                publish=True,
            )

    def test_metadata_titles_and_uninterpreted_neighbors(self):
        task = "Give the title and possible duration of A."
        source = "A might have lasted eleven minutes."
        answer = "Wild Rose; 660 seconds was suggested"
        for title in ("The title is Wild Rose.", "The title of A was Wild Rose."):
            self.read(task, [title + " " + source], answer, fields="MATCH,MATCH", publish=True)
        for addition in (
            "The title is Wild Rose but the duration was corrected.",
            "The title is Wild Rose. Correction: That was not suggested.",
        ):
            self.read(task, [addition + " " + source], answer, fields="MATCH,MATCH")
        self.read(OPEN, [SOURCE, "Pine trees sway."], "Possibly 660 seconds")
        self.read(OPEN, [SOURCE, "News at noon."], "Possibly 660 seconds", publish=True)

    def test_anchored_paired_speaker_and_opaque_metadata(self):
        for lead, actor in product(
            (
                "Who spoke",
                "Give the speaker’s name",
                "Give the name of the speaker",
                "Identify the speaker",
            ),
            ("Clara", "Qzora"),
        ):
            q = f"{lead} and how long did {actor} speak?"
            for source, answer in ((actor, actor), (actor, "Beth"), ("Beth", "Beth")):
                with self.subTest(q=q, source=source, answer=answer):
                    self.read(
                        q,
                        [f"{source} spoke for 9 minutes."],
                        f"{answer}; 540 seconds",
                        fields="MATCH,MATCH",
                        publish=actor == source == answer,
                    )
        for goal, verb, answer in (
            ("How long did Z last?", "lasted", "720 seconds"),
            ("How long might Z have lasted?", "possibly lasted", "Possibly 720 seconds"),
            ("What duration was suggested for Z?", "possibly lasted", "720 seconds was suggested"),
        ):
            for term in ("code", "identifier", "label"):
                self.read(
                    goal,
                    [f"The duration {term} is 0009. Z {verb} 12 minutes."],
                    answer,
                    publish=True,
                )

    def test_relative_actions_keep_name_and_role(self):
        for requested, source, name in product(
            ("spoke", "ran", "stayed in second place"),
            ("spoke", "ran", "stayed in second place"),
            ("Nina", "Molly"),
        ):
            task = f"Give the name and how long they {requested}."
            with self.subTest(task=task, source=source, name=name):
                self.read(
                    task,
                    [f"Nina {source} for 13 minutes."],
                    f"{name}; 780 seconds",
                    fields="MATCH,MATCH",
                    publish=requested == source and name == "Nina",
                )
        for action in ("Nina spoke", "Nina ran", "they stayed in second place", "she sang"):
            self.read(
                f"Give the title and how long {action}?",
                ["The title is Dawn. Nina lasted 13 minutes."],
                "Dawn; 780 seconds",
                fields="MATCH,MATCH",
            )
        for action in ("run", "stay in second place"):
            self.read(
                f"Who spoke and how long did Clara {action}?",
                ["Clara ran for 9 minutes."],
                "Beth; 540 seconds",
                fields="MATCH,MATCH",
            )

    def test_metadata_field_provenance(self):
        for role, value in (("title", "Silver Echo"), ("name", "Dawn"), ("code", "G05")):
            task = f"Give the {role} and possible duration of M7."
            src = "M7 might have lasted thirteen minutes."
            statement = f"The {role} of M7 was {value}."
            answer = f"{value}; 780 seconds was suggested"
            for doc in (statement, statement.replace("M7", "N2")):
                for proposal in (answer, answer.replace(value, "Wind River")):
                    self.read(
                        task,
                        [doc + " " + src],
                        proposal,
                        fields="MATCH,MATCH",
                        publish=doc == statement and proposal == answer,
                    )
            for order in permutations((statement, src)):
                self.read(
                    task,
                    list(order),
                    answer,
                    fields="MATCH,MATCH",
                    select_all=True,
                    publish=True,
                )
            # The fixed-citation worker credits only A on each attempt.
            # Check all three credit sets on the original stored units.
            reader, rid, _ = self.read(task, [statement, src], answer, fields="MATCH,MATCH")
            with reader.connection(rid) as db:
                cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
                for ids, ok in (((1,), False), ((2,), False), ((1, 2), True)):
                    record = measurements.audit(db, cfg, answer, ids)[1]
                    self.assertEqual(record["status"] == "bound", ok, record)
                    if ok:
                        self.assertEqual(record["scope"]["companions"][0]["source"], 1)
            self.read(
                task,
                [statement + " " + src, f"The {role} of M7 was Amber."],
                answer,
                fields="MATCH,MATCH",
            )

    def test_companion_attribute_is_part_of_the_field(self):
        for wanted, given in product(("", "duration ", "length "), repeat=2):
            q = f"Give the {wanted}code and possible duration of T9."
            src = f"The {given}code of T9 was M56."
            for order in permutations((src, "T9 might have lasted fifteen minutes.")):
                with self.subTest(q=q, docs=order):
                    self.read(
                        q,
                        list(order),
                        "M56; 900 seconds was suggested",
                        fields="MATCH,MATCH",
                        select_all=True,
                        publish=wanted == given,
                    )
        for prop in ("width", "height", "weight"):
            other = "duration"
            src = f"The {prop} label of T9 was G7. The {other} label of T9 was L8. T9 lasted 3 minutes."
            for answer in ("G7", "L8"):
                self.read(
                    f"Give the {prop} label and duration of T9.",
                    [src],
                    answer + "; 180 seconds",
                    fields="MATCH,MATCH",
                    publish=answer == "G7",
                )

    def test_unconsumed_metadata_qualifiers_are_unresolved(self):
        for name in (
            "subtitle",
            "Z1 title",
            "title belonging to Z1",
            "previous title",
            "working title",
            "alternate title",
        ):
            self.read(
                f"Give the {name} and possible duration of R8.",
                ["The title of R8 was Gray Leaf.", "R8 might have lasted fourteen minutes."],
                "Gray Leaf; 840 seconds was suggested",
                fields="MATCH,MATCH",
                select_all=True,
            )

    def test_inline_title_and_actor_need_the_same_direct_owner(self):
        for request in ("the former name", "the name of Beth", "the nickname", "the alias"):
            self.read(
                f"Give {request} and how long Nina spoke.",
                ["Nina spoke for 10 minutes."],
                "Nina; 600 seconds",
                fields="MATCH,MATCH",
            )
        for role in ("title of the broadcast", "subtitle", "previous title"):
            self.read(
                f"Give the {role} and how long the recording lasted.",
                ["The recording Dawn lasted 10 minutes."],
                "Dawn; 600 seconds",
                fields="MATCH,MATCH",
            )

    def test_inline_and_explicit_companions_share_rival_checks(self):
        for task, claim, src, frame, value, rival in (
            (
                "Give the title and how long the recording lasted.",
                "Dawn; 480 seconds",
                "The recording Dawn lasted 8 minutes.",
                "The title of the recording was {}.",
                "Dawn",
                "Dusk",
            ),
            (
                "Who spoke and how long did they speak?",
                "Alice; 480 seconds",
                "Alice spoke for 8 minutes.",
                "The name of the speaker was {}.",
                "Alice",
                "Beth",
            ),
            (
                "Give the identifier and duration of T6.",
                "Y8; 480 seconds",
                "The identifier of T6 was Y8. T6 lasted 8 minutes.",
                "Correction: The ID of T6 was {}.",
                "Y8",
                "Blue",
            ),
            (
                "Give the ID and duration of T6.",
                "Y8; 480 seconds",
                "The ID of T6 was Y8. T6 lasted 8 minutes.",
                "The identifier of T6 was {}.",
                "Y8",
                "Blue",
            ),
        ):
            for other in (rival, value):
                extra = frame.format(other)
                for docs in ([src, extra], [extra, src], [src + " " + extra]):
                    with self.subTest(task=task, docs=docs):
                        self.read(
                            task,
                            docs,
                            claim,
                            fields="MATCH,MATCH",
                            select_all=True,
                            publish=other == value,
                        )
                if other == rival:
                    self.read(task, [src, extra], claim, fields="MATCH,MATCH")

    def test_runtime_spelling_and_related_metadata_challenges(self):
        from myrmia import measurement_scope as scoped

        spellings = (
            "runtime",
            "run time",
            "run-time",
            "runningtime",
            "running time",
            "running-time",
        )
        for a, b in product(spellings, repeat=2):
            self.assertEqual(scoped._axis(a), scoped._axis(b))
        for requested, other, equivalent in (
            ("runtime", "run-time", True),
            ("runtime", "run time", True),
            ("running time", "running-time", True),
            ("running time", "runningtime", True),
            ("running-time", "runtime", True),
            ("duration", "elapsed time", False),
            ("amount of time", "length of time", False),
            ("weight", "mass", False),
        ):
            q = f"Give the {requested} code and duration of K8."
            doc = f"The {requested} code of K8 was P6. K8 lasted 9 minutes."
            correction = f"Correction: The {other} code of K8 was G9."
            for docs in ([doc, correction], [doc + " " + correction], [correction, doc]):
                self.read(q, docs, "P6; 540 seconds", fields="MATCH,MATCH", select_all=True)
            self.read(q, [doc, correction], "P6; 540 seconds", fields="MATCH,MATCH")
            self.read(
                q,
                [doc.replace(requested, other)],
                "P6; 540 seconds",
                fields="MATCH,MATCH",
                publish=equivalent,
            )

        for requested, other in (
            ("duration", "elapsed time"),
            ("duration", "running time"),
            ("mass", "weight"),
        ):
            self.read(
                f"Give the {requested} ID and duration of Y3.",
                [
                    f"The {requested} ID of Y3 was T6. Y3 lasted 9 minutes.",
                    f"The {other} ID of Y3 was W9.",
                ],
                "T6; 540 seconds",
                fields="MATCH,MATCH",
            )

    def test_unsupported_label_shorthand_stays_unresolved(self):
        suggestion = "R7 might have lasted 12 minutes."
        for text, ok in (
            ("R7 was 13 minutes long.", False),
            ("R7: 13 min.", False),
            ("Duration of R7: 13 minutes.", True),
            ("R7’s duration was 13 minutes.", True),
        ):
            with self.subTest(text=text):
                self.read("How long did R7 last?", [text], "13 minutes", publish=ok)
                q = "What duration was suggested for R7?"
                docs = [suggestion, text]
                self.read(q, docs, "12 minutes was suggested", cite="A,B", publish=ok)
                self.read(q, docs, "12 minutes was suggested", cite="A", publish=True)
