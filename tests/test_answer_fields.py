"""Through the ordinary evidence reader, including receipt replay and adverse votes."""

import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client, ledger
from myrmia.evidence import Evidence
from tests.test_evidence import Model


class FieldChecks(unittest.TestCase):
    def run_case(self, goal, value, votes, *, state="unresolved", support="SUPPORTED"):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        client = Client(Path(folder.name), max_workers=1)
        self.addCleanup(client.close)
        reader = client.complete_reader
        seen = []

        class Review(Model):
            def reply(self, q):
                if q["role"] == "answer":
                    return value + " | A"
                if q["role"] == "support":
                    return support
                if q["role"] == "coverage":
                    seen.append(q)
                    return votes
                return super().reply(q)

        reader.native_factory = Review
        rid = reader.stage(
            [("notes.txt", io.BytesIO(b"Mira was born in Helsinki in 1980. Jo was born in Lima."))],
            worker="native",
            goal=goal,
            operation="evidence",
            slots=1,
            context=1024,
            max_calls=32,
        )["id"]
        reader.start(rid)
        view = reader.wait(rid)
        self.assertEqual(view["status"], state, view["error"])
        if state != "paused":
            self.assertEqual(ledger.replay(reader, rid)["status"], state)
        if state == "complete":
            self.assertEqual(view["answer"].splitlines()[0], value)
        else:
            self.assertIsNone(view["answer"])
            self.assertNotIn(value, json.dumps(view.get("diagnostic")))
        with reader.connection(rid) as db:
            obligations = [
                tuple(r)
                for r in db.execute(
                    "select question,status from ev_obligations where kind='field' order by id"
                )
            ]
        return view, seen, obligations, reader, rid

    def test_bare_value_and_scope(self):
        goal = "Where was Mira born?"
        _, seen, fields, _, _ = self.run_case(goal, "Helsinki", "MATCH", state="complete")
        self.assertEqual(len(seen), 1)
        self.assertIn("Helsinki", seen[0]["text"])
        self.assertIn(goal, seen[0]["text"])
        self.assertEqual(fields, [("Where", "MATCH")])
        for status in ["WRONG", "UNCLEAR", "MISSING"]:
            v, _, _, _, _ = self.run_case(goal, "Lima", status)
            self.assertEqual(v["diagnostic"]["fields"], [{"index": 1, "reason": status}])

    def test_multi_field_controls(self):
        for goal in [
            "Where and when was Mira born?",
            "Where was Mira born? When was Mira born?",
            "What are Mira's birthplace and birth year?",
        ]:
            with self.subTest(goal=goal):
                v, seen, fields, _, _ = self.run_case(goal, "Helsinki", "MATCH,MATCH")
                self.assertEqual(v["diagnostic"]["fields"], [{"index": 2, "reason": "MISSING"}])
                self.assertEqual([x[1] for x in fields], ["MATCH", "MISSING"])
                self.assertEqual(len(seen), 1)
                self.run_case(goal, "Helsinki; 1980", "MATCH,MATCH", state="complete")
                for missing in ["unknown", "N/A", "NONE", "ASK Which year?"]:
                    self.run_case(goal, "Helsinki; " + missing, "MATCH,MATCH")
                v, _, _, _, _ = self.run_case(goal, "Helsinki; 1981", "MATCH,UNSUPPORTED")
                self.assertEqual(v["diagnostic"]["fields"], [{"index": 2, "reason": "UNSUPPORTED"}])
                _, seen, _, _, _ = self.run_case(
                    goal, "Helsinki; 1981", "MATCH,MATCH", support="INSUFFICIENT"
                )
                self.assertFalse(seen)

    def test_bad_shape_and_changed_mapping_fail(self):
        for reply in ("YES", "MATCH", "MATCH,MATCH,MATCH", "MATCH,ASK", "MATCH,"):
            v, _, _, _, _ = self.run_case(
                "Where and when was Mira born?", "Helsinki; 1980", reply, state="paused"
            )
            self.assertIn("field", v["error"].lower())
        _, _, _, reader, rid = self.run_case(
            "Where and when was Mira born?", "Helsinki; 1980", "MATCH,MATCH", state="complete"
        )
        with reader.connection(rid) as db:
            db.execute("update ev_obligations set status='WRONG' where kind='field'")
        with self.assertRaises(ValueError):
            reader.view(rid)

    def test_receipted_different_value_cannot_publish(self):
        original = Evidence.request

        def changed(self, *args, **kw):
            if args[0] == "coverage":
                args = list(args)
                args[3] = args[3].replace("Helsinki", "Lima", 1)
            return original(self, *args, **kw)

        with patch.object(Evidence, "request", changed):
            v, *_ = self.run_case("Where was Mira born?", "Helsinki", "MATCH", state="paused")
        self.assertIn("substituted", v["error"])

    def test_explicit_headers_and_coordinated_objects(self):
        for goal in (
            "Requested fields: birthplace and year\nQuestion: Where was Mira born?",
            "What city and year was Mira born in?",
            "What is Mira’s year of birth and birthplace?",
            "Requested fields: year\nQuestion: Where was Mira born?",
            "Requested fields: city, year",
            "What is Mira's city and year of birth?",
            "Give the city of birth and the year of birth.",
            "Give the city of birth and year of birth.",
            "According to the notes, give the city and year of Mira's birth.",
            "When was Mira born, and in which city?",
            "Give the year.\nQuestion: Where was Mira born?",
        ):
            with self.subTest(goal=goal):
                _, _, entries, _, _ = self.run_case(goal, "Helsinki", "MATCH,MATCH")
                self.assertEqual([r[1] for r in entries], ["MATCH", "MISSING"])
        self.run_case(
            "According to the notes, where was Mira born?", "Helsinki", "MATCH", state="complete"
        )

    def test_surplus_values_and_labelled_abstentions(self):
        self.run_case("Where was Mira born?", "Helsinki; 1981", "MATCH")
        for text in (
            "year unknown",
            "MISSING",
            "Year: TBD",
            "I don't know",
            "year not stated",
            "Date unavailable",
            "Year: UNSUPPORTED",
            "I’m not sure",
            "Year: unknown",
            "year not provided",
            "no answer",
            "Year: N/A",
            "year: **unknown**",
            "Year: ASK which year?",
        ):
            with self.subTest(text=text):
                self.run_case("Where and when was Mira born?", "Helsinki; " + text, "MATCH,MATCH")

    def test_comparison_inputs_and_rev22_compatibility(self):
        from myrmia import answer_fields

        for task in (
            "Which came first, A or B?",
            "Which of A and B is bigger?",
            "Which person wrote A and B?",
        ):
            cfg = dict(goal=task, format="answer", revision=23)
            self.assertEqual(len(answer_fields.fields(cfg)), 1)
            cfg["revision"] = 22
            self.assertEqual(answer_fields.review_goal(cfg, task), task)
            self.assertTrue(answer_fields.approved(None, cfg, "YES"))
            self.assertFalse(answer_fields.approved(None, cfg, "NO"))

    def test_presentation_is_not_a_second_field(self):
        for header in (
            "Give only a short answer.",
            "Return just the name.",
            "Provide a concise response.",
            "Return only the bare value.",
        ):
            self.run_case(
                header + "\nQuestion: Where was Mira born?", "Helsinki", "MATCH", state="complete"
            )

    def test_subject_coordination_and_scoped_lists(self):
        self.run_case(
            "Which mill did the weaver and the dyer choose?",
            "North Mill",
            "MATCH",
            state="complete",
        )
        for goal, answer, votes in (
            ("In which city and year was Mira born?", "Helsinki", "MATCH,MATCH"),
            (
                "Give Mira's birthplace, year of birth, and nationality.",
                "Helsinki; 1980",
                "MATCH,MATCH,MATCH",
            ),
            ("In what country and city did Mira live?", "Helsinki", "MATCH,MATCH"),
        ):
            with self.subTest(task=goal):
                v, *_ = self.run_case(goal, answer, votes)
                self.assertEqual(v["diagnostic"]["fields"][0]["reason"], "MISSING")

    def test_unfilled_label_and_qualified_nonanswers(self):
        for v in (
            "Year —",
            "Year -",
            "Year: not stated in the notes",
            "not available from this document",
            "Year: Unknown (see paper)",
        ):
            with self.subTest(value=v):
                self.run_case("Where and when was Mira born?", "Helsinki; " + v, "MATCH,MATCH")

    def test_declared_order_matches_the_writer_and_review(self):
        task = "Requested fields: year\nQuestion: Where and when was Mira born?"
        _, seen, entries, reader, rid = self.run_case(
            task, "Helsinki; 1980", "MATCH,MATCH", state="complete"
        )
        self.assertEqual(entries, [("Where", "MATCH"), ("year", "MATCH")])
        self.assertIn("Field 1 (Where) — response: Helsinki", seen[0]["text"])
        self.assertIn("Field 2 (year) — response: 1980", seen[0]["text"])
        with reader.connection(rid) as db:
            writer = json.loads(
                db.execute("select request from ev_turns where role='answer'").fetchone()[0]
            )
        self.assertIn('["Where", "year"]', writer["text"])

    def test_declared_fields_anywhere_in_request(self):
        for task in (
            "Requested fields: city\nWhen was Mira born?",
            "When was Mira born?\nRequested fields: city",
        ):
            with self.subTest(task=task):
                _, _, entries, _, _ = self.run_case(task, "1980", "MATCH,MATCH")
                self.assertEqual(entries, [("When", "MATCH"), ("city", "MISSING")])
        _, _, entries, _, _ = self.run_case(
            "Requested fields: city\nQuestion: When was Mira born?\nRequested fields: nationality",
            "1980; Helsinki",
            "MATCH,MATCH,MATCH",
        )
        self.assertEqual(
            entries, [("When", "MATCH"), ("city", "MATCH"), ("nationality", "MISSING")]
        )
        self.run_case(
            "Where and when was Mira born?",
            "Helsinki; Year: N/A (not in the source)",
            "MATCH,MATCH",
        )

    def test_field_declarations_restate_the_question(self):
        for task in (
            "Requested fields: city, year.\nQuestion: What city and year was Mira born in?",
            "Requested fields: birthplace, birth year\nQuestion: What are Mira's birthplace and birth year?",
            "Requested fields: city, year\nQuestion: In which city and in what year was Mira born?",
        ):
            with self.subTest(task=task):
                self.run_case(task, "Helsinki; 1980", "MATCH,MATCH", state="complete")
        self.run_case(
            "Requested fields: Jo's birthplace\nQuestion: What is Mira's birthplace?",
            "Helsinki",
            "MATCH,MATCH",
        )

    def test_marker_before_explanation(self):
        for value in (
            "Year: N/A — no source",
            "Year: Unknown — no source",
            "Year: not stated explicitly",
        ):
            with self.subTest(value=value):
                self.run_case("Where and when was Mira born?", "Helsinki; " + value, "MATCH,MATCH")

    def test_nouns_that_are_also_directives_and_literal_titles(self):
        for task in (
            "Give Mira's city, state, and year of birth.",
            "What are Mira's city, state, and year of birth?",
            "What are Mira's birthplace, birth year, and name?",
        ):
            with self.subTest(task=task):
                _, _, entries, _, _ = self.run_case(task, "Helsinki; 1980", "MATCH,MATCH,MATCH")
                self.assertEqual([e[1] for e in entries], ["MATCH", "MATCH", "MISSING"])
        self.run_case("What is the title?", "The Missing Link", "MATCH", state="complete")

    def test_initials_and_name_containing_a_marker(self):
        for name in ("N. A. Smith", "Missing Creek Mill", "Missing Link"):
            with self.subTest(name=name):
                self.run_case("Who wrote the book?", name, "MATCH", state="complete")

    def test_repeated_multiword_object_and_trailing_format(self):
        for task in (
            "Requested fields: birth year\nQuestion: What was Mira’s birth year?",
            "Requested fields: birth year\nQuestion: What is the birth year of Mira?",
            "When was Mira born? Give only a short answer.",
            "When was Mira born?\nReturn just the value.",
        ):
            with self.subTest(task=task):
                self.run_case(task, "1980", "MATCH", state="complete")
        self.run_case("When was Mira born? Give her birthplace.", "1980", "MATCH,MATCH")

    def test_empty_value_with_explanation(self):
        for value in (
            "Year: — (not in text)",
            "Year: ? (see notes)",
            "Year: Unknown, no source",
            "Year: (not specified)",
        ):
            with self.subTest(value=value):
                self.run_case("Where and when was Mira born?", "Helsinki; " + value, "MATCH,MATCH")
        self.run_case("When was Mira born?", "(1980)", "MATCH", state="complete")
