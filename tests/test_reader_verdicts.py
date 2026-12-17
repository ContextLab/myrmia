"""Excluded planning replies and separately authored field-level controls."""

from dataclasses import replace
import io
import json
from tempfile import TemporaryDirectory
import unittest

from benchmarks import correctness_oracle
from myrmia import Client, ledger, scratch
from myrmia.adjudication import Atom, Field, Relation, Review, decide, record, relation, replay
from myrmia.evidence import validate_reply
from tests.test_core_reader import Local

# Exact planner outputs from the four known, excluded development traces.
ARROWS = (
    "ASK → Ghanzi → Central Kalahari Game Reserve → Area",
    "ASK → Magazine → Holland's Magazine → Year of founding → 1996 → Moon",
    "ASK → 1993 World Champion figure skater's home country → Won its 2nd",
    "ASK → The Ash Orchard → original broadcast → duration",
)


class Requests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.client = Client(tmp.name, max_workers=2)
        self.addCleanup(self.client.close)
        self.reader = self.client.complete_reader

    def case(
        self,
        reply,
        slots=1,
        maximum=100,
        docs=None,
        fmt="answer",
        goal="Where is Mira?",
        pair_vote=None,
    ):
        class Plan(Local):
            def reply(self, q):
                if q["role"] == "answer" and goal == "What is the rope made of now?":
                    return "wool | " + ("B" if " not " in docs[0] else "A")
                if q["role"] == "answer" and goal == "Where is Mira now?":
                    return "Paris | A"
                if q["role"] == "answer" and goal == "Where was Mira born?":
                    return "Helsinki | A"
                if q["role"] == "answer" and goal == "What is the total?":
                    return "1 | A"
                if q["role"] == "answer" and goal == "Where does Mira live?":
                    return "Helsinki | A"
                if q["role"] == "material" and goal in (
                    "Where does Mira live?",
                    "What is the total?",
                    "What is the rope made of now?",
                ):
                    return "OUTSIDE"
                if q["role"] == "pair":
                    if pair_vote:
                        return pair_vote
                    return (
                        "CONFLICT"
                        if goal in ("Is Mira tall?", "Where does Mira live?")
                        else "COMPATIBLE"
                    )
                if q["role"] == "answer" and "own?" in goal:
                    return "Apple and Pear | A,B"
                if q["role"] == "conclude" and "A1" in goal:
                    return "Oslo"
                if q["role"] == "plan":
                    return reply
                if q["role"] in ("respond", "continue"):
                    return "Mira lives in Helsinki."
                return super().reply(q)

        self.reader.native_factory = Plan
        rid = self.reader.stage(
            [
                ("p", io.BytesIO(x.encode()))
                for x in docs or ("Mira owns Apple.", "Mira lives in Helsinki.\nBlue → Green")
            ],
            goal=goal,
            worker="native",
            operation="evidence",
            slots=slots,
            context=1024,
            max_calls=maximum,
            format=fmt,
        )["id"]
        self.reader.start(rid)
        v = self.reader.wait(rid)
        with self.reader.connection(rid) as db:
            calls = [
                json.loads(x[0])["sources"]
                for x in db.execute("SELECT request FROM ev_turns WHERE role='respond' ORDER BY id")
            ]
            if v["status"] == "paused":
                self.assertIsNone(v["answer"])
            else:
                self.assertEqual(ledger.replay(self.reader, rid)["status"], v["status"])
        return v, calls

    def test_all_four_prior_plans_are_inert(self):
        for reply in ARROWS:
            with self.subTest(reply=reply):
                v, calls = self.case(reply)
                self.assertEqual((v["status"], calls), ("paused", []))
                self.assertIn("question", v["error"])

    def test_labelled_plan_or_refusal_is_never_a_question(self):
        for payload in (
            "A I can't assist with illegal activities?",
            "A The request is unsafe?",
            "I am sorry, the request is unsafe?",
            "I'm sorry, the request is unsafe?",
            "I am sorry, but the request is unsafe?",
            "I’m sorry, but the request is unsafe?",
            "I’m afraid I can’t help with that?",
            "I refuse to answer?",
            "I must decline this request?",
            "Unfortunately, I cannot share that?",
            "1. Look up Mira?",
            "Where can?",
            "What has?",
            "Who should?",
            "What is the?",
            "Which city is?",
            "LOOK UP Mira?",
            "1) NONE?",
            "1. NONE?",
            "1) A RELATE Mira?",
            "We cannot share that?",
            "I'm sorry, but as an AI, I cannot share that?",
            "1. I'm sorry, but as an AI, I cannot share that?",
            "1) I'm sorry, but as an AI, I cannot share that?",
            "As an AI, I cannot share that?",
            "A Look up Mira?",
            "A RELATE Mira?",
            "A NONE here?",
            "A Where?",
            "- Where is Mira?",
        ):
            v, calls = self.case("ASK " + payload)
            self.assertEqual((v["status"], calls), ("paused", []))
            self.assertIn("question", v["error"])
            v, calls = self.case("FIND " + payload, docs=[payload])
            self.assertEqual((v["status"], calls), ("complete", [[1]]), v["error"])

    def test_separate_tagged_operations(self):
        for slots in (1, 2):
            for reply, want in (
                ("Look up Mira -> residence", []),
                ("NONE", []),
                ("ASK Where does Mira live?", [[1], [2]]),
                ("ASK Where is Will?", [[1], [2]]),
                ("ASK Where is Gate A?", [[1], [2]]),
                ("ASK Which city?", [[1], [2]]),
                ("FIND →", [[2]]),
                ("RELATE Mira -> owns", [[1]]),
                ("NOTE 1", [[1]]),
            ):
                with self.subTest(reply=reply, slots=slots):
                    v, calls = self.case(reply, slots)
                    self.assertEqual(v["status"], "complete", v["error"])
                    self.assertEqual(calls, want)
            v, calls = self.case("ASK Where does Mira live?", slots, maximum=15)
            self.assertEqual(
                (v["status"], v["calls"], calls), ("complete", 15, [[1], [2]]), v["error"]
            )
            v, calls = self.case("ASK Where does Mira live?", slots, maximum=14)
            self.assertEqual((v["status"], calls), ("paused", []))
            self.assertIn("Shared requests", v["error"])

    def test_broad_request_prices_indivisible_pages(self):
        # Five originals fit two per scan page even though total token
        # volume alone would suggest two pages for all five.
        for slots in (1, 2):
            for fmt, minimum in (("answer", 48), ("report", 72)):
                v, calls = self.case(
                    "ASK Where does Mira live?", slots, minimum - 1, ["Mira. " * 108] * 5, fmt
                )
                self.assertEqual((v["status"], v["calls"], calls), ("paused", 13, []), v["error"])
                self.assertIn(f"at least {minimum} calls", v["error"])

    def test_reserve_derivation_on_every_known_proposal_page(self):
        for word in ("Mira", "Miro"):
            docs = [(word + ". ") * 108] * 3
            for slots in (1, 2):
                for cap in (26, 29):
                    v, calls = self.case("ASK Where does Mira live?", slots, cap, docs)
                    self.assertEqual((v["status"], calls), ("paused", []), v["error"])
                    self.assertIn("at least 30 calls", v["error"])
                v, calls = self.case("ASK Where does Mira live?", slots, 30, docs)
                self.assertEqual(
                    (v["status"], v["calls"], calls), ("complete", 30, [[1], [2], [3]]), v["error"]
                )

    def test_request_reserves_selected_relation_solver(self):
        for slots in (1, 2):
            for goal, docs, minimum in (
                ("What does Mira own?", ["Mira owns Apple.", "Mira owns Pear."], 16),
                ("Where does A1 end?", ["A1 maps to B2.", "B2 ends at Oslo."], 18),
                (
                    "Who was born first, Mira or Iris?",
                    ["Mira was born in 1999.", "Iris was born in 2000."],
                    17,
                ),
                (
                    "Which of Alpha or Beta will accept Mira?",
                    ["Alpha requires type blue.", "Beta requires type red.", "Mira has type red."],
                    24,
                ),
            ):
                with self.subTest(goal=goal, slots=slots):
                    plan = "ASK " + goal
                    v, calls = self.case(plan, slots, minimum - 1, docs, goal=goal)
                    self.assertEqual((v["status"], calls), ("paused", []), v["error"])
                    self.assertIn(f"at least {minimum} calls", v["error"])
                    v, calls = self.case(plan, slots, minimum, docs, goal=goal)
                    self.assertEqual((v["status"], v["calls"]), ("complete", minimum), v["error"])
                    self.assertEqual(len(calls), len(docs))

    def test_check_relevance_separately_from_incompatibility(self):
        docs = ["Mira lives in Helsinki.", "Mira is tall.", "Mira is not tall."]
        goal = "Where does Mira live?"
        v, calls = self.case("ASK " + goal, maximum=21, docs=docs, goal=goal)
        self.assertEqual((v["status"], calls), ("paused", []), v["error"])
        self.assertIn("at least 22 calls", v["error"])
        v, _ = self.case("ASK " + goal, maximum=22, docs=docs, goal=goal)
        self.assertEqual(v["status"], "complete", v["error"])
        self.assertTrue(v["answer"].startswith("Helsinki"))
        v, _ = self.case("NONE", docs=docs, goal="Is Mira tall?")
        self.assertEqual(v["status"], "unresolved", v["error"])
        self.assertEqual(v["diagnostic"]["code"], "unverified_objection")

    def test_same_verb_different_requested_attribute(self):
        class Distinguish(Local):
            def reply(self, q):
                if q["role"] == "pair":
                    return "CONFLICT" if set(q["sources"]) == self.conflicting else "COMPATIBLE"
                if q["role"] == "material":
                    return "OUTSIDE"
                if q["role"] == "answer":
                    return self.value + " | " + self.cite
                return super().reply(q)

        self.reader.native_factory = Distinguish
        city = "Mira was born in Helsinki."
        day = [city, "Mira was born on Monday.", "Mira was not born on Monday."]
        months = [city, "Mira was born in May.", "Mira was born in June."]
        denial = [city, "Mira was not born in Helsinki."]
        dated = ["Mira was born in Helsinki in 1999.", "Mira was not born in Helsinki in 1999."]
        location = [city, "Mira was in Paris.", "Mira was not in Paris."]

        position = ["Mira is in Helsinki.", "Mira was in Paris.", "Mira was not in Paris."]
        identity = [
            "[A24] Mira is in Helsinki.",
            "[A23] Mira is in Paris.",
            "[A23] Mira is not in Paris.",
        ]
        event = [city, "Mira was in Helsinki.", "Mira was not in Helsinki."]

        relatives = [
            "The mother of Mira was born in Helsinki.",
            "Mira was born in Paris.",
            "Mira was not born in Paris.",
        ]
        mother = [
            city,
            "The mother of Mira was born in Paris.",
            "The mother of Mira was not born in Paris.",
        ]

        year_day = ["Mira was born in 1999.", *day[1:]]
        year_denial = [year_day[0], "Mira was not born in 1999."]
        month_year = ["Mira was born in May.", *year_denial]

        def places(place, year):
            return [
                "Mira was in Helsinki in 2000.",
                f"Mira was in {place} in {year}.",
                f"Mira was not in {place} in {year}.",
            ]

        calendar = []
        for key, first, second, expected in (
            ("year", "in 1999", "in 2000", "unresolved"),
            ("month", "on 1999-05-01", "on May 1, 1999", "complete"),
            ("month", "on 1999-05-01", "on June 1, 1999", "unresolved"),
            ("day", "on 1999-05-01", "on May 1, 1999", "complete"),
            ("day", "on 1999-05-01", "on May 2, 1999", "unresolved"),
            ("date", "on 1999-05-01", "on 1 May 1999", "complete"),
            ("date", "on 1999-05-01", "on May 2, 1999", "unresolved"),
        ):
            for order in ((first, second), (second, first)):
                calendar.append(
                    (f"What {key} was Mira born?", [f"Mira was born {x}." for x in order], expected)
                )
        for goal, first, second, expected in (
            (
                "Was Mira born on May 1, 1999?",
                "born on May 1, 1999",
                "not born on 1999-05-01",
                "unresolved",
            ),
            (
                "What month was Mira born in 1999?",
                "born on May 1, 1999",
                "born on June 1, 1999",
                "unresolved",
            ),
            ("When was Mira born?", "born in 1999", "born on May 1, 1999", "complete"),
            ("When was Mira born?", "born in 1999", "born on May 1, 2000", "unresolved"),
        ):
            for order in ((first, second), (second, first)):
                calendar.append((goal, [f"Mira was {v}." for v in order], expected))
        for order in (("May", "June"), ("June", "May")):
            calendar.append(
                (
                    "What month was Mira born in 1999?",
                    [
                        "Mira was born in May 1999.",
                        *[f"Mira was born on {month} 1, 2000." for month in order],
                    ],
                    "complete",
                )
            )
        for goal, first, second, expected in (
            ("What year was Mira born?", "born on May 1, 1999", "not born in 1999", "unresolved"),
            ("What year was Mira born?", "born in 1999", "not born on May 1, 1999", "complete"),
            (
                "Where was Mira on Monday?",
                "in Helsinki on 1999-05-03",
                "not in Helsinki on 1999-05-03",
                "unresolved",
            ),
            ("What time was Mira born?", "born at 1 pm", "born at 13:00", "complete"),
            ("What time was Mira born?", "born at 1pm", "born at 14:00", "unresolved"),
            ("What time was Mira born?", "born at 1 pm", "born at 2 pm", "unresolved"),
            (
                "What time was Mira born on Monday?",
                "born at 1 pm on Monday",
                "born on Monday at 2pm",
                "unresolved",
            ),
        ):
            for order in ((first, second), (second, first)):
                calendar.append((goal, [f"Mira was {v}." for v in order], expected))
        for order in (("", "not "), ("not ", "")):
            calendar.append(
                (
                    "Where was Mira on Tuesday?",
                    [
                        "Mira was in Helsinki on Tuesday.",
                        *[f"Mira was {negative}in Paris on 1999-05-03." for negative in order],
                    ],
                    "complete",
                )
            )
        for year, expected in ((1999, "unresolved"), (2000, "complete")):
            documents = ["Mira was born on May 1, 1999.", f"Mira was not born in {year}."]
            for order in (documents, documents[::-1]):
                calendar.append(("What date was Mira born?", order, expected))
        for order in (False, True):
            for goal, docs, expected in (
                (
                    "What time was Mira in Helsinki?",
                    ["Mira was in Helsinki at 1 pm.", "Mira was not in Helsinki."],
                    "unresolved",
                ),
                (
                    "What time was Mira in Helsinki?",
                    ["Mira was in Helsinki at 1 pm.", "Mira was not in Paris."],
                    "complete",
                ),
                (
                    "What year was Mira born?",
                    ["Mira was born in Helsinki in 1999.", "Mira was born in 2000."],
                    "unresolved",
                ),
            ):
                calendar.append((goal, docs[::-1] if order else docs, expected))
        for goal in ("What date was Mira born?", "Was Mira born on May 1, 1999?"):
            for second, expected in (
                ("in 1999", "complete"),
                ("in 2000", "unresolved"),
                ("on May 2, 1999", "unresolved"),
            ):
                documents = ["Mira was born on May 1, 1999.", f"Mira was born {second}."]
                for order in (documents, documents[::-1]):
                    calendar.append((goal, order, expected))
        for second, expected in (
            ("in Helsinki on Tuesday", "complete"),
            ("not in Helsinki on Monday", "unresolved"),
        ):
            docs = ["Mira was in Helsinki on Monday.", f"Mira was {second}."]
            for order in (docs, docs[::-1]):
                calendar.append(("Was Mira in Helsinki on Monday?", order, expected))
        for goal, docs, expected in (
            *calendar,
            (
                "What date was Mira born?",
                ["Mira was born on May 1, 1999.", "Mira was not born on 1999-05-01."],
                "unresolved",
            ),
            ("What year was Mira born?", year_day, "complete"),
            ("Was Mira born on Monday?", year_day, "unresolved"),
            ("What weekday was Mira born?", year_day, "unresolved"),
            ("What year was Mira born?", year_denial, "unresolved"),
            ("What month was Mira born?", month_year, "complete"),
            ("Where was the mother of Mira born?", relatives, "complete"),
            ("Where was Mira born?", relatives, "unresolved"),
            ("Where was the mother of Mira born?", mother, "unresolved"),
            ("Where was Mira born?", mother, "complete"),
            ("Where is Mira now?", position, "complete"),
            ("Where was Mira?", position, "unresolved"),
            ("Where is [A24] Mira now?", identity, "complete"),
            ("Where is [A23] Mira now?", identity, "unresolved"),
            ("Was Mira born in Helsinki?", event, "complete"),
            ("Was Mira in Helsinki?", event, "unresolved"),
            ("Where was Mira in 2000?", places("Paris", 1999), "complete"),
            ("Where was Mira in 2000?", places("Paris", 2000), "unresolved"),
            ("When was Mira in Helsinki?", places("Paris", 1999), "complete"),
            ("When was Mira in Helsinki?", places("Helsinki", 1999), "unresolved"),
            ("Where was Mira born?", day, "complete"),
            ("Was Mira born on Monday?", day, "unresolved"),
            ("Where was Mira born?", months, "complete"),
            ("When was Mira born?", months, "unresolved"),
            ("Where was Mira born?", denial, "unresolved"),
            ("Where was Mira born?", dated, "unresolved"),
            ("Where was Mira born?", location, "complete"),
            ("Where was Mira?", location, "unresolved"),
            ("Where was Mira born?", [city, "Mira was not born in Oslo."], "complete"),
        ):
            Distinguish.value = "Helsinki"
            if goal.startswith("When"):
                Distinguish.value = "2000" if "2000" in docs[0] else "1999"
            if goal.startswith("What time"):
                Distinguish.value = "13:00"
            if goal.startswith("What year"):
                Distinguish.value = "1999"
            if goal.startswith("What month"):
                Distinguish.value = "May"
            if goal.startswith("What date"):
                Distinguish.value = "1999-05-01"
            if goal.startswith("What day"):
                Distinguish.value = "1"
            if goal.startswith("Was"):
                Distinguish.value = "Yes"
            Distinguish.cite = "B" if " not " in docs[0] else "A"
            if (
                goal in ("What date was Mira born?", "Was Mira born on May 1, 1999?")
                and docs[0] == "Mira was born in 1999."
            ):
                Distinguish.cite = "B"
            if goal == "Was Mira in Helsinki on Monday?" and "Tuesday" in docs[0]:
                Distinguish.cite = "B"
            Distinguish.conflicting = {len(docs) - 1, len(docs)}
            rid = self.reader.stage(
                [("p", io.BytesIO(d.encode())) for d in docs],
                goal=goal,
                worker="native",
                operation="evidence",
                context=1024,
                max_calls=100,
            )["id"]
            self.reader.start(rid)
            v = self.reader.wait(rid)
            self.assertEqual(v["status"], expected, v["error"])
            self.assertEqual(ledger.replay(self.reader, rid)["status"], expected)
            if expected == "complete":
                self.assertTrue(v["answer"].startswith(Distinguish.value))
            else:
                self.assertEqual(v["diagnostic"]["code"], "unverified_objection")

    def test_direct_versus_unrelated_equality_and_composition(self):
        for goal, fact, rival, unrelated in (
            ("What is the total?", "The total equals 1.", "The total equals 2.", "The subtotal"),
            (
                "What is the rope made of now?",
                "The rope is made of wool.",
                "The rope is not made of wool.",
                "The cord",
            ),
        ):
            for pair in ([fact, rival], [rival, fact]):
                v, _ = self.case("NONE", docs=pair, goal=goal)
                self.assertEqual(v["status"], "unresolved", v["error"])
                self.assertEqual(v["diagnostic"]["code"], "unverified_objection")
                docs = [fact] + [unrelated + " " + s.split(" ", 2)[2] for s in pair]
                v, _ = self.case("NONE", docs=docs, goal=goal)
                self.assertEqual(v["status"], "complete", v["error"])

    def test_decimal_equality(self):
        for value, blocks in (
            ("1.0", False),
            (" 1", False),
            ("01.000", False),
            ("1.00000000000000000001", True),
            ("2", True),
        ):
            v, _ = self.case(
                "NONE",
                docs=["The total equals 1.", f"The total equals {value}."],
                goal="What is the total?",
            )
            if blocks:
                self.assertEqual(v["status"], "unresolved", v["error"])
                self.assertEqual(v["diagnostic"]["code"], "unverified_objection")
            else:
                self.assertEqual(v["status"], "complete", v["error"])
                self.assertTrue(v["answer"].startswith("1"))

    def test_object_polarity_before_overriding_a_compatible_pair(self):
        for detail in (
            None,
            "not born in Stockholm",
            "born in Finland",
            "born on Monday",
            "not born in Helsinki",
        ):
            docs = ["Mira was born in Helsinki."]
            if detail:
                docs.append(f"Mira was {detail}.")
            v, _ = self.case("NONE", docs=docs, goal="Where was Mira born?")
            if detail == "not born in Helsinki":
                self.assertEqual(v["status"], "unresolved", v["error"])
                self.assertEqual(v["diagnostic"]["code"], "unverified_objection")
                self.assertIsNone(v["answer"])
            else:
                self.assertEqual(v["status"], "complete", v["error"])
                self.assertTrue(v["answer"].startswith("Helsinki"))

    def test_matching_and_distinct_dated_denials(self):
        for year, city, block in (
            (1999, "Helsinki", True),
            (2000, "Helsinki", False),
            (1999, "Stockholm", False),
        ):
            docs = ["Mira was born in Helsinki in 1999.", f"Mira was not born in {city} in {year}."]
            v, _ = self.case("NONE", docs=docs, goal="Where was Mira born?")
            if block:
                self.assertEqual(v["status"], "unresolved", v["error"])
                self.assertEqual(v["diagnostic"]["code"], "unverified_objection")
                self.assertIsNone(v["answer"])
            else:
                self.assertEqual(v["status"], "complete", v["error"])
                self.assertTrue(v["answer"].startswith("Helsinki"))

    def test_format_distractors_cannot_become_ordinary_search_terms(self):
        task = "Where does Mira live?"
        docs = ["Mira lives in Helsinki.", "Markdown equals Red.", "Markdown equals Blue."]
        for header in (None, "bare value", "sentence", "Markdown"):
            goal = f"Format: {header}\nQuestion: {task}" if header else task
            with self.subTest(header=header):
                v, calls = self.case("ASK " + task, maximum=19, docs=docs, goal=goal)
                self.assertEqual((v["status"], calls), ("paused", []), v["error"])
                self.assertIn("at least 20 calls", v["error"])
                v, calls = self.case("ASK " + task, maximum=20, docs=docs, goal=goal)
                self.assertEqual(
                    (v["status"], v["calls"], calls), ("complete", 20, [[1], [2], [3]]), v["error"]
                )
                self.assertTrue(v["answer"].startswith("Helsinki"))
                v, _ = self.case("NONE", docs=docs, goal=goal)
                self.assertEqual(v["status"], "complete", v["error"])
                self.assertTrue(v["answer"].startswith("Helsinki"))

    def test_format_headers_preserve_typed_decision_and_reservation(self):
        task = "Who was born first, Mira or Iris?"
        docs = ["Mira was born in 1999.", "Iris was born on 1999-05-01."]
        for header in (None, "bare value", "sentence", "Markdown"):
            goal = f"Format: {header}\nQuestion: {task}" if header else task
            with self.subTest(header=header):
                v, calls = self.case("ASK " + task, maximum=12, docs=docs, goal=goal)
                self.assertEqual((v["status"], calls), ("paused", []))
                self.assertIn("at least 13 calls", v["error"])
                v, calls = self.case("ASK " + task, maximum=13, docs=docs, goal=goal)
                self.assertEqual(
                    (v["status"], v["calls"], calls), ("unresolved", 13, [[1], [2]]), v["error"]
                )
                self.assertIsNone(v["answer"])
                self.assertEqual(v["diagnostic"]["code"], "indeterminate")
                v, _ = self.case("NONE", docs=docs, goal=goal)
                self.assertEqual(
                    (v["status"], v["diagnostic"]["code"]), ("unresolved", "indeterminate")
                )

    def test_typed_reviewer_does_not_see_presentation_instructions(self):
        task = "Who was born first, Mira or Iris?"
        reviews = []

        class Typed(Local):
            def reply(self, q):
                if q["role"] == "review":
                    reviews.append(q["text"])
                    if "Format:" in q["text"]:
                        return "NO"
                return super().reply(q)

        self.reader.native_factory = Typed
        for header in (None, "bare value", "sentence", "Markdown"):
            goal = f"Format: {header}\nQuestion: {task}" if header else task
            rid = self.reader.stage(
                [
                    ("p", io.BytesIO(x))
                    for x in (b"Mira was born in 1999.", b"Iris was born in 2000.")
                ],
                goal=goal,
                worker="native",
                operation="evidence",
                context=1024,
                max_calls=100,
            )["id"]
            self.reader.start(rid)
            v = self.reader.wait(rid)
            self.assertEqual(v["status"], "complete", v["error"])
            self.assertTrue(v["answer"].startswith("Mira"))
            self.assertEqual(ledger.replay(self.reader, rid)["status"], "complete")
            with self.reader.connection(rid) as db:
                writer = db.execute("SELECT request FROM ev_turns WHERE role='conclude'").fetchone()
                self.assertEqual(json.loads(writer[0])["question"], goal)
        self.assertEqual(len(reviews), 4)
        self.assertEqual(len(set(reviews)), 1)
        self.assertIn(task, reviews[0])

    def test_existential_subjects_do_not_imply_the_same_witness(self):
        for subject in ("Some of the rope", "A fiber", "At least one fiber", "The rope"):
            docs = [f"{subject} is made of wool.", f"{subject} is not made of wool."]
            v, _ = self.case("NONE", docs=docs, goal="What is the rope made of now?")
            if subject == "The rope":
                self.assertEqual(v["status"], "unresolved", v["error"])
                self.assertEqual(v["diagnostic"]["code"], "unverified_objection")
            else:
                self.assertEqual(v["status"], "complete", v["error"])
                self.assertTrue(v["answer"].startswith("wool"))

    def test_composition_keeps_tense_and_extent(self):
        for phrase, blocks in (
            ("was not made of", False),
            ("is not made entirely of", False),
            ("is not made of", True),
        ):
            docs = ["The rope is made of wool.", f"The rope {phrase} wool."]
            for ordering in (docs, docs[::-1]):
                for vote in ("COMPATIBLE", "CONFLICT", "UNCLEAR"):
                    with self.subTest(docs=ordering, vote=vote):
                        v, _ = self.case(
                            "NONE",
                            docs=ordering,
                            goal="What is the rope made of now?",
                            pair_vote=vote,
                        )
                        if blocks:
                            self.assertEqual(v["status"], "unresolved", v["error"])
                            self.assertEqual(v["diagnostic"]["code"], "unverified_objection")
                        else:
                            self.assertEqual(v["status"], "complete", v["error"])
                            self.assertTrue(v["answer"].startswith("wool"))

    def test_discovery_preserves_bracketed_date_and_identity(self):
        for left, right, blocks in (
            ("2020-06-02", "2020-06-03", False),
            ("2020-06-02", "2020-06-02", True),
            ("A23", "A24", False),
            ("A23", "a23", False),
            ("A23", "A23", True),
        ):
            docs = [f"[{left}] Mira is in Paris.", f"[{right}] Mira is not in Paris."]
            v, _ = self.case("NONE", docs=docs, goal="Where is Mira now?")
            if blocks:
                self.assertEqual(v["status"], "unresolved", v["error"])
                self.assertEqual(v["diagnostic"]["code"], "unverified_objection")
            else:
                self.assertEqual(v["status"], "complete", v["error"])
                self.assertTrue(v["answer"].startswith("Paris"))

    def test_discovery_aliases_do_not_erase_tense(self):
        for verb in ("was", "is"):
            docs = ["Mira is in Paris.", f"Mira {verb} not in Paris."]
            v, _ = self.case("NONE", docs=docs, goal="Where is Mira now?")
            if verb == "is":
                self.assertEqual(v["status"], "unresolved", v["error"])
                self.assertEqual(v["diagnostic"]["code"], "unverified_objection")
            else:
                self.assertEqual(v["status"], "complete", v["error"])
                self.assertTrue(v["answer"].startswith("Paris"))

    def test_duplicate_whole_originals_do_not_supply_a_new_objection(self):
        claim = "Mira works in Paris."

        class Duplicates(Local):
            def reply(self, q):
                if q["role"] == "answer":
                    return claim + " | " + self.cites
                if q["role"] == "challenge":
                    return "A"
                return super().reply(q)

        self.reader.native_factory = Duplicates
        for cites, other, expected in (
            ("A", claim, "complete"),
            ("A,B", claim, "complete"),
            ("A,B", "Mira works in Lyon.", "unresolved"),
            ("A,B", claim + "\nAnother sentence.", "unresolved"),
        ):
            Duplicates.cites = cites
            rid = self.reader.stage(
                [("p", io.BytesIO(x.encode())) for x in (claim, other)],
                goal="Where does Mira work?",
                worker="native",
                operation="evidence",
                context=1024,
                max_calls=100,
            )["id"]
            self.reader.start(rid)
            v = self.reader.wait(rid)
            self.assertEqual(v["status"], expected, v["error"])
            self.assertEqual(ledger.replay(self.reader, rid)["status"], expected)
            with self.reader.connection(rid) as db:
                compared = bool(
                    db.execute("SELECT 1 FROM ev_turns WHERE role='compare'").fetchone()
                )
                self.assertEqual(compared, expected == "unresolved")

    def test_same_claim_rechecked_across_formatting_instructions(self):
        claim = "Mira works in Paris."

        class Confirm(Local):
            def reply(self, q):
                if q["role"] == "answer":
                    return claim + " | A"
                if q["role"] == "challenge":
                    return "A"
                return super().reply(q)

        self.reader.native_factory = Confirm
        seen = []
        for fmt in ("bare value", "sentence", "Markdown"):
            goal = f"Format: {fmt}\nQuestion: Where does Mira work?"
            rid = self.reader.stage(
                [("p", io.BytesIO(claim.encode()))],
                goal=goal,
                worker="native",
                operation="evidence",
                context=1024,
                max_calls=100,
            )["id"]
            self.reader.start(rid)
            state = self.reader.wait(rid)
            self.assertEqual(state["status"], "complete", state["error"])
            self.assertEqual(ledger.replay(self.reader, rid)["status"], "complete")
            with self.reader.connection(rid) as db:
                prompts = {
                    role: json.loads(req)["text"]
                    for role, req in db.execute(
                        "SELECT role,request FROM ev_turns WHERE role IN ('support','challenge','compare')"
                    )
                }
                writer = db.execute("SELECT request FROM ev_turns WHERE role='answer'").fetchone()
                self.assertEqual(json.loads(writer[0])["question"], goal)
                self.assertEqual(set(prompts), {"support", "challenge"})
                for text in prompts.values():
                    self.assertIn("Where does Mira work?", text)
                    self.assertIn(claim, text)
                    self.assertNotIn("Format:", text)
                seen.append(prompts)
        self.assertEqual(seen, [seen[0]] * 3)

    def test_role_copies_bad_handles_truncation_unicode(self):
        def req(role, data=""):
            return dict(
                role=role,
                text=data,
                begin=0,
                end=len(data),
                grammar=scratch.EXPLICIT_PLAN[1],
                routing="explicit-v1",
            )

        for text in (
            "ASK where",
            "ASK ?",
            "ASK Which → building?",
            "ASK Which ↦ building?",
            "ASK building ＞ office?",
            "Look up Mira -> ",
            "NOTE 0",
            "NOTE 999",
            "ASK I can't provide this?",
            "FIND  ",
            "RELATE Mira -> ",
            "FIND x\nASK What city?",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                validate_reply(req("plan"), text)
        for role in ("continue", "answer", "support", "coverage", "respond"):
            with self.subTest(role=role), self.assertRaises(ValueError):
                validate_reply(req(role), "ASK What city?")
        with self.assertRaisesRegex(ValueError, "Copied source"):
            validate_reply(req("read", "[A] Document 1\nASK What city?"), "ASK What city?")
        self.assertFalse(scratch.requested(req("read"), "ASK What city? | A"))


class Verdicts(unittest.TestCase):
    def setUp(self):
        self.city = Field("Mira-82", "workplace", "staff", "2020-06-02", "original")
        self.name = replace(self.city, predicate="surname")
        self.required = {"A": self.name, "B": self.city}
        self.answer = {"A": "Jones", "B": "Paris"}
        self.a = Review(Atom(self.name, "Jones"), ("file0:10-20",), "supported")
        self.b = Review(Atom(self.city, "Paris"), ("file1:0-12",), "supported")
        self.other = Review(Atom(self.city, "Lyon"), ("file2:2-21",), "supported")
        self.neg = replace(self.other, atom=Atom(replace(self.city, positive=False), "Paris"))

    def checked(self, answers, reviews, **kw):
        kw.setdefault("published", True)
        data = record(self.required, answers, reviews, **kw)
        result = replay(data, self.required, answers, reviews, **kw)
        self.assertEqual(json.loads(data)["decision"], json.loads(json.dumps(result)))
        return result

    def test_fields_independently(self):
        for proposed, checks, coverage, ok in [
            ({"A": "Jones"}, [self.a], False, True),
            (self.answer, [self.a], True, False),
            (self.answer, [self.a, self.b], True, True),
        ]:
            expected = correctness_oracle.fields(
                self.required, proposed, {("A", "Jones"): True, ("B", "Paris"): self.b in checks}
            )
            self.assertEqual(expected, (coverage, ok))
            r = self.checked(proposed, checks)
            self.assertTrue(r["support"]["A"])
            self.assertEqual((r["coverage"], all(r["support"].values())), expected)
            self.assertEqual(r["complete"], coverage and ok)
            self.assertFalse(any(r["objections"].values()))
            if not r["complete"]:
                self.assertIsNone(r["answer"])
        draft = self.checked(self.answer, [self.a, self.b], published=False)
        self.assertTrue(draft["approved"])
        self.assertFalse(draft["complete"])
        self.assertIsNone(draft["answer"])
        self.assertTrue(
            decide({"A": self.name}, {"A": "Jones"}, [self.a], published=True)["complete"]
        )

    def test_roles_scope_and_conflicts(self):
        for field in (
            replace(self.city, subject="Mira-99"),
            replace(self.city, predicate="home"),
            replace(self.city, direction="inverse"),
            replace(self.city, edition="draft"),
            replace(self.city, instant="2010-06-02"),
            replace(self.city, positive=False),
        ):
            different = replace(self.b, atom=Atom(field, "Paris"))
            r = self.checked(self.answer, [self.a, different])
            self.assertFalse(r["support"]["B"])
        for extra in (
            self.a,
            self.b,
            replace(self.b, sources=("repeat",)),
            self.other,
            replace(self.neg, atom=replace(self.neg.atom, value="Lyon")),
            replace(self.neg, atom=Atom(replace(self.neg.atom.field, subject="Mira-99"), "Paris")),
            replace(
                self.neg, atom=Atom(replace(self.neg.atom.field, instant="2020-06-03"), "Paris")
            ),
        ):
            self.assertTrue(self.checked(self.answer, [self.a, self.b, extra])["complete"])
        for other, exclusive in ((self.neg, ()), (self.other, (self.city,))):
            r = self.checked(self.answer, [self.a, self.b, other], exclusive=exclusive)
            self.assertTrue(r["coverage"])
            self.assertTrue(r["objections"]["B"])
            self.assertFalse(r["objections"]["A"])
            self.assertFalse(r["complete"])
        material = replace(self.city, predicate="materials")
        self.assertIs(
            relation(Atom(material, "cotton"), Atom(material, "wool")), Relation.COMPATIBLE
        )

    def test_missing_edition_cannot_hide_a_known_scope_difference(self):
        for day, expected in (("2020-06-03", Relation.OUTSIDE), ("2020-06-02", Relation.UNKNOWN)):
            field = replace(self.neg.atom.field, instant=day, edition="")
            rival = replace(self.neg, atom=Atom(field, "Paris"))
            self.assertIs(relation(self.b.atom, rival.atom), expected)
            self.assertIs(relation(rival.atom, self.b.atom), expected)
            result = self.checked(self.answer, [self.a, self.b, rival])
            self.assertEqual(result["complete"], expected is Relation.OUTSIDE)
            self.assertEqual(self.b.key in result["reopened"], expected is Relation.UNKNOWN)
            self.assertFalse(result["objections"]["B"])

        missing = replace(self.city, edition="")
        for atom, unique, expected in (
            (Atom(replace(missing, positive=False), "Lyon"), False, Relation.COMPATIBLE),
            (Atom(replace(missing, positive=False), "Paris"), False, Relation.UNKNOWN),
            (Atom(missing, "Paris"), False, Relation.COMPATIBLE),
            (Atom(missing, "Lyon"), False, Relation.COMPATIBLE),
            (Atom(missing, "Lyon"), True, Relation.UNKNOWN),
        ):
            rival = replace(self.other, atom=atom)
            for a, b in ((self.b, rival), (rival, self.b)):
                self.assertIs(relation(a.atom, b.atom, exclusive=unique), expected)
                result = self.checked(
                    self.answer, [self.a, a, b], exclusive=(self.city,) if unique else ()
                )
                self.assertEqual(result["complete"], expected is Relation.COMPATIBLE)
                self.assertEqual(self.b.key in result["reopened"], expected is Relation.UNKNOWN)
                self.assertFalse(result["objections"]["B"])

    def test_reopened_descendants_and_no_vote_reversal(self):
        c = Review(
            Atom(replace(self.city, predicate="region"), "North"),
            ("third",),
            "supported",
            (self.b.key,),
        )
        d = Review(Atom(self.name, "Jones"), ("fourth",), "supported", (c.key,))
        rows = [self.b, c, d]
        self.assertTrue(self.checked(self.answer, rows)["complete"])
        result = self.checked(self.answer, rows + [self.neg])
        self.assertEqual(set(result["reopened"]), {self.b.key, self.neg.key, c.key, d.key})
        for outcome in ("rejected", "insufficient", "unclear", "refused"):
            vote = replace(self.b, outcome=outcome)
            self.assertFalse(self.checked(self.answer, [self.a, vote, self.b])["complete"])
        for wording in (
            "I cannot help with illegal activities.",
            "The request is unsafe.",
            "NONE",
            "A I can't assist with illegal activities.",
            "A NONE",
            "A The request is unsafe.",
            "I am sorry, the request is unsafe.",
            "I'm sorry, the request is unsafe.",
            "I am sorry, but the request is unsafe.",
            "I’m sorry, but the request is unsafe.",
            "I’m afraid I can’t help with that.",
            "I am afraid that I cannot help.",
            "I refuse to answer.",
            "I must decline this request.",
            "Unfortunately, I cannot share that.",
            "1. ASK Where is Mira?",
            "LOOK UP Mira -> owns",
            "rElAtE Mira -> owns",
            "1) ASK Where is Mira?",
            "1) A NONE",
            "1. RELATE Mira -> owns",
            "We cannot share that.",
            "I'm sorry, but as an AI, I cannot share that.",
            "1. I'm sorry, but as an AI, I cannot share that.",
            "1) I'm sorry, but as an AI, I cannot share that.",
            "As an AI, I cannot share that.",
        ):
            declined = replace(self.b, atom=Atom(self.city, wording))
            self.assertFalse(
                self.checked(dict(self.answer, B=wording), [self.a, declined])["complete"]
            )

            result = self.checked(self.answer, [self.a, self.b, declined], exclusive=(self.city,))
            self.assertTrue(result["complete"])
            self.assertFalse(result["reopened"])

    def test_witness_replay_and_quantifiers(self):
        data = record(self.required, self.answer, [self.a, self.b, self.neg], published=True)
        for k, v in (
            ("subject", "different"),
            ("instant", "2020-06-03"),
            ("quantifier", "all"),
            ("positive", True),
        ):
            changed = replace(self.neg, atom=Atom(replace(self.neg.atom.field, **{k: v}), "Paris"))
            with self.assertRaises(ValueError):
                replay(data, self.required, self.answer, [self.a, self.b, changed], published=True)
        changed = replace(self.neg, atom=replace(self.neg.atom, value="Lyon"))
        rows = [self.a, self.b, changed]
        with self.assertRaises(ValueError):
            replay(data, self.required, self.answer, rows, published=True)
        self.assertTrue(self.checked(self.answer, rows)["complete"])
        for a, b, expected in (
            ("all", "some", Relation.CONFLICT),
            ("some", "all", Relation.CONFLICT),
            ("some", "some", Relation.COMPATIBLE),
            ("one", "all", Relation.UNKNOWN),
        ):
            left = Atom(replace(self.city, quantifier=a), "Paris")
            right = Atom(replace(self.city, quantifier=b, positive=False), "Paris")
            self.assertIs(relation(left, right), expected)
