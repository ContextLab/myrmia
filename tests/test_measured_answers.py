"""Synthetic end-to-end tests only. The scripted worker deliberately votes too generously."""

import io
import json
import tempfile
import unittest
from pathlib import Path


from myrmia import Client, ledger
from tests.test_evidence import Model


class Measurements(unittest.TestCase):
    def read(
        self,
        task,
        sources,
        answer,
        *,
        publish=False,
        cite="A",
        support="SUPPORTED",
        fields="MATCH",
        select_all=False,
    ):
        seen = []

        class Script(Model):
            def reply(self, q):
                seen.append(q)
                if select_all and q["role"] in ("search", "answer"):
                    from myrmia.evidence import LABELS

                    refs = ",".join(LABELS[: len(q["sources"])])
                    if q["role"] == "search":
                        return refs
                else:
                    refs = cite
                if q["role"] == "answer":
                    return (answer(q) if callable(answer) else answer) + " | " + refs
                if q["role"] == "search" and callable(answer):
                    return "A"
                if q["role"] == "support":
                    return support(q) if callable(support) else support
                if q["role"] == "coverage":
                    return fields
                return super().reply(q)

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        client = Client(Path(folder.name), max_workers=1)
        self.addCleanup(client.close)
        reader = client.complete_reader
        reader.native_factory = Script
        rid = reader.stage(
            [(str(i), io.BytesIO(s.encode())) for i, s in enumerate(sources)],
            goal=task,
            operation="evidence",
            worker="native",
            context=1024,
            slots=1,
            max_calls=48,
        )["id"]
        reader.start(rid)
        view = reader.wait(rid)
        expected = "complete" if publish else "unresolved"
        self.assertEqual(view["status"], expected, view["error"])
        self.assertEqual(ledger.replay(reader, rid)["status"], expected)
        if publish:
            if not callable(answer):
                self.assertEqual(view["answer"].splitlines()[0], answer)
        else:
            self.assertIsNone(view["answer"])
        return reader, rid, seen

    def test_unit_and_exact_quantity_required(self):
        task = "Return the exact answer.\nQuestion: How long did the talk last?"
        source = ["The talk lasted eleven minutes."]
        for answer in (
            "11",
            "eleven",
            "eleven hours",
            "12 minutes",
            "one minute",
        ):
            with self.subTest(answer=answer):
                self.read(task, source, answer)
        self.read(task, source, "11 minutes", publish=True)
        self.read(task, source, "11 min", publish=True)
        self.read(task, ["The talk lasted 11 minutes."], "eleven minutes", publish=True)
        r, rid, seen = self.read(task, source, "eleven minutes", publish=True)
        writer = next(q for q in seen if q["role"] == "answer")
        self.assertIn("unit", writer["text"])
        self.assertNotIn("eleven", writer["text"][: writer["begin"]])
        with r.connection(rid) as db:
            row = db.execute(
                "select id,revision,status from ev_obligations where kind='measurement'"
            ).fetchone()
            self.assertEqual(row["status"], "bound")
            db.execute("update ev_obligations set revision=? where id=?", ("0" * 64, row["id"]))
            cfg = json.loads(db.execute("select config from run").fetchone()[0])
            from myrmia.inquiry import history

            with self.assertRaisesRegex(ValueError, "history"):
                history(db, cfg, verify=True)
        with self.assertRaises(ValueError):
            ledger.replay(r, rid)

    def test_exact_value_spelling_and_precision(self):
        """For value questions, change the notation, then change one fact."""
        duration = "Return the exact answer.\nQuestion: How long did it last?"
        for question, source, equivalent, different in (
            (duration, "It lasted 0011.000 minutes.", "eleven minutes", "1.100 minutes"),
            (duration, "It lasted eleven minutes.", "011.0 min", "11.000000000000000001 min"),
            (duration, "It lasted twenty-one minutes.", "021.00 minutes", "20 minutes"),
            (duration, "It lasted 11.004 minutes.", "11.0040 minutes", "11 minutes"),
            (duration, "It lasted .50 minutes.", "0.5 minutes", "5 minutes"),
            ("How far did it travel?", "It traveled two metres.", "2 meters", "2 millimeters"),
            ("How much did it weigh?", "It weighed 5 mg.", "005.00 mg", "5 Mg"),
        ):
            with self.subTest(source=source):
                self.read(question, [source], equivalent, publish=True)
                self.read(question, [source], different)
        quoted = "How long did it last? Use a direct quote."
        self.read(quoted, ["It lasted 0011.000 minutes."], "0011.000 minutes", publish=True)
        self.read(quoted, ["It lasted 0011.000 minutes."], "11 minutes")

    def test_equal_quantities_keep_distinct_originals(self):
        from myrmia import measurements
        from myrmia.delivery import digest

        task = dict(goal="How long did it last?", revision=25, format="answer")
        req = measurements.requests(task)[0]
        prefix = "The matinée lasted "
        for uid, raw in enumerate(("eleven minutes", "011.00 min", "11 minutes"), start=1):
            with self.subTest(raw=raw):
                text = prefix + raw + "."
                offset = uid * 701
                passage = measurements.Passage(uid, 9, offset, text, "", "", False, False)
                witness = measurements.binding(req, "11 minutes", [passage])
                self.assertEqual(witness["status"], "bound")
                self.assertEqual(witness["amount"], "660")
                self.assertEqual(witness["source"], uid)
                self.assertEqual(witness["file"], 9)
                start = offset + len(prefix.encode())
                self.assertEqual(witness["start"], start)
                self.assertEqual(witness["end"], start + len(raw.encode()))
                self.assertEqual(witness["digest"], digest(raw.encode()))

    def test_exact_conversions_and_explicit_units(self):
        for task, source, answer, ok in [
            ("How long did it take in seconds?", "It took eleven minutes.", "660 seconds", True),
            ("How many seconds did the walk take?", "The walk took 1.25 minutes.", "75", True),
            ("How long did it take in seconds?", "It took eleven minutes.", "11 seconds", False),
            (
                "How long did it take in seconds?",
                "It took eleven minutes.",
                "eleven minutes",
                False,
            ),
            ("How long did it take?", "It took eleven minutes.", "11 minutes", True),
            ("How far did it travel in meters?", "It traveled 1.02 km.", "1020 m", True),
            ("How far did it travel in meters?", "It traveled 1.02 kg.", "1020 m", False),
            ("What is the mass in grams?", "The mass is 1.4 kilograms.", "1400", True),
            ("What is the mass in grams?", "The mass is 1.4 kilograms.", "1401", False),
            ("What percentage was used?", "The ratio used was 1:4.", "25%", True),
            ("What percentage is the ratio 1:4?", "The ratio was 1:2.", "50%", False),
            ("What percentage is the ratio 1:4?", "The ratio was 1:4.", "25%", True),
            ("What percentage was used?", "The ratio used was 1:4.", "25", False),
            ("What is the ratio?", "The ratio was 1:4.", "1:4", True),
            ("What is the ratio?", "The ratio was 1:4.", "4:1", False),
            ("How many seats were sold?", "Eleven seats were sold.", "11", True),
            ("When was Mira born?", "Mira was born in 1980.", "1980", True),
        ]:
            with self.subTest(task=task, answer=answer):
                self.read(task, [source], answer, publish=ok)

    def test_automatic_cross_unit_answers(self):
        for question, source, answer, accepted in (
            ("How long did it last?", "It lasted eleven minutes.", "660 seconds", True),
            ("How long did it last?", "It lasted 660 seconds.", "11 min", True),
            ("How long did it last?", "It lasted eleven minutes.", "660 ms", False),
            ("How long did it last?", "It lasted eleven minutes.", "660", False),
            ("How long did it last?", "It lasted one month.", "30 days", False),
            ("How long did it last in minutes?", "It lasted 660 s.", "660 seconds", False),
            ("How long did it last in minutes?", "It lasted 660 s.", "11 minutes", True),
            (
                "How long did it last? Quote the answer.",
                "It lasted eleven minutes.",
                "660 seconds",
                False,
            ),
            (
                "How long did it last? Keep the original unit.",
                "It lasted eleven minutes.",
                "660 seconds",
                False,
            ),
            ("How far did it travel?", "It traveled 1.23 km.", "1230 meters", True),
            ("How far did it travel?", "It traveled 1.23 km.", "1230 kg", False),
            ("How much did it weigh?", "It weighed 0.015 kg.", "15000 mg", True),
            ("How much did it weigh?", "It weighed 0.015 kg.", "15000 Mg", False),
            ("What percentage was used?", "The odds were 1:4.", "25%", False),
        ):
            with self.subTest(question=question, source=source, answer=answer):
                self.read(question, [source], answer, publish=accepted)
        self.read(
            "How long did it last?",
            ["It lasted 11 min.", "It lasted 660 seconds."],
            "660 s",
            cite="A,B",
            publish=True,
        )
        self.read(
            "How long did it last?",
            ["It lasted 11 min.", "It lasted 661 seconds."],
            "660 s",
            cite="A,B",
        )

    def test_qualifiers_rivals_and_partial_matches(self):
        for text in (
            "not 11 minutes",
            "about 11 minutes",
            "at most 11 minutes",
            "1.11 minutes",
            "111 minutes",
            "11 minutes per hour",
            "11 minutes and 30 seconds",
            "one hour 11 minutes",
            "10–11 minutes",
            "between 10 & 11 minutes",
            "not quite 11 minutes",
            "not exactly 11 minutes",
            "11 minutes (est.)",
            "11 minutes or 20 minutes",
            "-11 minutes",
            "1/11 minutes",
        ):
            with self.subTest(source=text):
                self.read("How long did it last?", ["It lasted " + text + "."], "11 minutes")
        self.read(
            "How long did it last?",
            ["It lasted 11 minutes.", "It lasted 20 minutes."],
            "11 minutes",
            cite="A,B",
        )
        self.read(
            "How long did it last?",
            ["It had a bell.", "It lasted 11 minutes."],
            "11 minutes",
            cite="A",
        )
        self.read(
            "How long did it last?", ["It lasted 11 minutes."], "11 minutes", support="INSUFFICIENT"
        )
        self.read("How long did it last?", ["It lasted 11 minutes."], "11 minutes", fields="WRONG")

    def test_multi_field(self):
        for answer, ok in (
            ("Mira; eleven minutes", True),
            ("Mira; 11", False),
            ("Mira; eleven days", False),
        ):
            with self.subTest(answer=answer):
                self.read(
                    "Who spoke and how long did the talk last?",
                    ["Mira spoke for eleven minutes."],
                    answer,
                    publish=ok,
                    fields="MATCH,MATCH",
                )

    def test_numeric_clipping_and_unit_case(self):
        for task, text, answer in [
            ("How long did the program last?", ".11 minutes", "11 minutes"),
            ("How long did it take?", "1e+11 seconds", "11 seconds"),
            ("How far did it travel?", "11 m/s", "11 m"),
            ("How much did it weigh?", "11 Mg", "11 mg"),
            ("How much did it weigh?", "11 mg", "11 Mg"),
            ("What is the length?", "11 m²", "11 m"),
            ("What is the ratio?", "The doors opened at 10:30.", "10:30"),
        ]:
            with self.subTest(text=text):
                self.read(task, [text], answer)

    def test_bound_location_and_cut_quantity(self):
        import sqlite3
        from myrmia.measurements import audit
        from myrmia.delivery import digest

        cfg = dict(goal="How long did the meeting last?", revision=24, format="answer")
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""create table ev_units(id,file,start,end,hash);
            create table files(id,size);
            create table blocks(file,pos,data,hash);""")
        db.row_factory = sqlite3.Row
        for i, (left, right, ok) in enumerate(
            [
                ("Élan for ", ".", True),
                ("Élan for 1", ".", False),
                ("It lasted one hour ", ".", False),
                ("It lasted 1h ", ".", False),
                ("It lasted ", " and 30s.", False),
                ("It lasted ", " 30s.", False),
                ("Élan for about ", ".", False),
                ("Élan lasted ", " per day", False),
                ("For the first session, ", " and 2 seconds.", False),
                ("The time was ", "s", False),
            ],
            1,
        ):
            raw = b"11 minutes"
            data = left.encode() + raw + right.encode()
            db.execute("insert into files values (?,?)", (i, len(data)))
            db.execute("insert into blocks values (?,0,?,?)", (i, data, digest(data)))
            a = len(left.encode())
            db.execute(
                "insert into ev_units values (?,?,?,?,?)", (i, i, a, a + len(raw), digest(raw))
            )
            with self.subTest(left=left, right=right):
                record = audit(db, cfg, "11 minutes", [i])[0]
                self.assertEqual(record["status"] == "bound", ok)
                if ok:
                    self.assertEqual(
                        (record["start"], record["end"], record["digest"]),
                        (a, a + len(raw), digest(raw)),
                    )

    def test_field_scopes_and_explicit_output_types(self):
        for task, source, answer, ok in (
            ("What percentage was used?", "The ratio used was 1:4.", "1:4", False),
            ("What percentage was used?", "The ratio was 1:4:5.", "25%", False),
            ("What is the ratio?", "The ratio used was 1:4.", "25%", False),
            ("Give the duration in seconds.", "The broadcast lasted 11 minutes.", "11", False),
            ("Give the duration in seconds.", "The broadcast lasted 11 minutes.", "660", True),
            (
                "Return the exact answer.\nQuestion: How many minutes did the broadcast last?",
                "The broadcast lasted eleven minutes.",
                "11",
                True,
            ),
            ("How long did it last?", "It lasted 1 or 11 minutes.", "11 minutes", False),
            ("How long did it last?", "It lasted 11 minutes at most.", "11 minutes", False),
            ("How long did it last?", "It lasted 11 minutes ± 0.5.", "11 minutes", False),
        ):
            with self.subTest(task=task, answer=answer):
                self.read(task, [source], answer, publish=ok)
        task = "How long did the talk last? How many minutes were reserved for questions?"
        source = ["The talk lasted eleven minutes. Eleven minutes were reserved for questions."]
        self.read(task, source, "11; 11", fields="MATCH,MATCH")
        self.read(task, source, "eleven minutes; 11", fields="MATCH,MATCH", publish=True)

    def test_requested_scale_and_dimension(self):
        for task, source, answer, ok in (
            ("What is the mass in Mg?", "It weighs 2 kilograms.", "2000000", False),
            ("What is the mass in mg?", "It weighs 2 kilograms.", "2000000", True),
            (
                "What percentage of seats filled?",
                "The rate increased by 10 percentage points.",
                "10%",
                False,
            ),
            ("Convert the duration to seconds.", "It took eleven minutes.", "11", False),
            ("Convert the duration to seconds.", "It took eleven minutes.", "660 seconds", True),
            (
                "What is its duration converted to seconds?",
                "It took eleven minutes.",
                "eleven minutes",
                False,
            ),
            (
                "How long did the performance run?",
                "It required 11 meters of tape.",
                "11 meters",
                False,
            ),
            ("How long is the bridge?", "The bridge measures 11 meters.", "11 meters", True),
        ):
            with self.subTest(task=task, answer=answer):
                self.read(task, [source], answer, publish=ok)

    def test_scoped_target_precedence(self):
        for task, source, answer, ok in (
            (
                "Answer in seconds.\nQuestion: How long did it last?",
                "It lasted eleven minutes.",
                "eleven minutes",
                False,
            ),
            (
                "Answer in seconds.\nQuestion: How long did it last?",
                "It lasted eleven minutes.",
                "660 seconds",
                True,
            ),
            (
                "Return the exact answer.\nQuestion: How many minutes did it last?",
                "It lasted eleven minutes (660 seconds).",
                "11",
                False,
            ),
            (
                "What percentage of attempts succeeded?",
                "The odds of success were 1:4.",
                "25%",
                False,
            ),
            ("How long did it last?", "It lasted approx. 11 minutes.", "11 minutes", False),
        ):
            with self.subTest(task=task, answer=answer):
                self.read(task, [source], answer, publish=ok)
        for sep in ("; ", "\n", " and ", "? "):
            with self.subTest(sep=sep):
                task = "Who spoke" + sep + "how many minutes did it take?"
                self.read(
                    task, ["Mira spoke for eleven minutes."], "Mira; 660", fields="MATCH,MATCH"
                )

    def test_question_scope_is_shared_with_field_parser(self):
        for task in (
            "Who spoke and give the duration in minutes.",
            "Who spoke and how many minutes did it take?\nRequested fields: name, how many",
            "Who spoke?\nQuestion: Give the duration in minutes.",
        ):
            with self.subTest(task=task):
                for value, ok in (("660", False), ("11", True)):
                    self.read(
                        task,
                        ["Mira spoke for eleven minutes."],
                        "Mira; " + value,
                        fields="MATCH,MATCH",
                        publish=ok,
                    )
        self.read(
            "Requested fields: duration in minutes, distance in meters\nQuestion: What was the duration in minutes and distance in meters?",
            ["It took eleven minutes to go 1 km."],
            "11; 1000",
            fields="MATCH,MATCH",
            publish=True,
        )
        self.read(
            "How many people finished in seconds?",
            ["Three people finished in seconds."],
            "3",
            publish=True,
        )
        for task in (
            "How much time did it take?",
            "What was the time in seconds?",
            "How long did it last in minutes and seconds?",
        ):
            with self.subTest(task=task):
                self.read(task, ["It lasted eleven minutes."], "11")
        self.read(
            "How much time did it take?",
            ["It took eleven minutes."],
            "eleven minutes",
            publish=True,
        )

    def test_operator_and_expression_boundaries(self):
        for text in (
            "≤11 minutes",
            "≈11 minutes",
            "2 × 11 minutes",
            "11 minutes (± 2)",
            "11 minutes × 2",
            "2 x 11 minutes",
            "2 times 11 minutes",
            "twice 11 minutes",
            "11 minutes & a half",
            "11 minutes times 2",
            "11 minutes, give or take 2",
            "11 minutes x 2",
            "10‑11 minutes",
            "1⁄11 minutes",
            "∼11 minutes",
            "11 minutes, approx.",
            "11 minutes a day",
        ):
            with self.subTest(text=text):
                self.read("How long did it last?", ["It lasted " + text + "."], "11 minutes")
        for text in ("11 m^2", "11 m·s⁻¹", "11 m / s"):
            with self.subTest(text=text):
                self.read("How far did it go?", [text], "11 m")

    def test_compound_targets_and_clipped_denominators(self):
        from myrmia.measurements import binding, Passage, requests

        cfg = dict(goal="What percentage was used?", format="answer", revision=24)
        r = requests(cfg)[0]
        for suffix in (".5.", ":5.", ",500."):
            p = Passage(1, 1, 0, "The ratio used was 1:4", "", suffix, False, False)
            with self.subTest(suffix=suffix):
                self.assertNotEqual(binding(r, "25%", [p])["status"], "bound")
        for target in (
            "meters per second",
            "m/s",
            "m^2",
            "m²",
            "square meters",
            "meters and centimeters",
        ):
            with self.subTest(target=target):
                self.read(f"How many {target} did it travel?", ["It traveled 11 meters."], "11")
        for task, value in (
            ("Who spoke and how many seconds did the talk last? Give just the answer.", "Mira; 11"),
            (
                "What is the duration?\nQuestion: How many seconds did the program last?",
                "eleven minutes; 11",
            ),
        ):
            with self.subTest(task=task):
                self.read(task, ["Mira spoke for eleven minutes."], value, fields="MATCH,MATCH")

    def test_replay_refuses_an_optimistic_controller(self):
        from unittest.mock import patch
        from myrmia import formal, measurements

        task = "How long did it take?"
        self.assertFalse(measurements.requests(dict(goal=task, revision=23, format="answer")))
        # Even a full set of genuine scripted receipts and a valid publication
        # seal from a faulty controller must not make a bare number replayable.
        with patch.object(measurements, "supported", return_value=True):
            reader, rid, _ = self.read(task, ["It took eleven minutes."], "11", publish=True)
        with self.assertRaisesRegex(ValueError, "Invalid disposition"):
            ledger.replay(reader, rid)
        with self.assertRaises(ValueError):
            reader.view(rid)
        with reader.connection(rid) as db:
            decision = db.execute(
                "select * from ev_decisions where state='SUPPORTED' and claim='11'"
            ).fetchone()
            with self.assertRaisesRegex(ValueError, "Unbound measurement"):
                formal.vertex(db, decision)

    def test_unit_lists_and_presentation(self):
        from myrmia import answer_fields, measurements

        for command in (
            "Give the duration in minutes and seconds.",
            "What was its duration in minutes and seconds?",
        ):
            with self.subTest(command=command):
                cfg = dict(goal=command, revision=24, format="answer")
                self.assertEqual(len(answer_fields.fields(cfg)), 1)
                self.assertFalse(measurements.requests(cfg)[0].dimensions)
                self.read(command, ["It lasted eleven minutes."], "11; 999")
        for task in (
            "Return the answer in seconds.\nQuestion: How long did it last?",
            "How long did it last? Give the answer in seconds.",
            "Answer in seconds. How long did it last?",
            "How long did it last?\nReport in seconds.",
        ):
            with self.subTest(task=task):
                self.read(task, ["It lasted eleven minutes."], "660", publish=True)
                self.read(task, ["It lasted eleven minutes."], "11")
        old = dict(
            goal="Return the answer in seconds.\nQuestion: How long did it last?",
            revision=23,
            format="answer",
        )
        self.assertEqual(answer_fields.fields(old), ["Full request", "How long"])

    def test_ratio_and_punctuated_qualifiers(self):
        for source in (
            "The ratio was 1:4%.",
            "The ratio was not recorded. Broadcast at 1:04 PM.",
            "The ratio was 1:4 kg.",
            "The ratio was published at 1:04.",
            "The ratio was 1:4 PM.",
        ):
            with self.subTest(source=source):
                self.read("What percentage was used?", [source], "25%")
        for source in (
            "11 minutes, at most.",
            "11 minutes (approximately).",
            "≈ (11 minutes)",
            "11 min. per day",
        ):
            with self.subTest(source=source):
                self.read("How long did it last?", [source], "11 minutes")

    def test_output_scale_does_not_erase_a_required_field(self):
        task = (
            "How long did the talk last? Return the answer in seconds and give the speaker's name."
        )
        self.read(task, ["Mira spoke for eleven minutes."], "660", fields="MATCH,MATCH")
        self.read(
            task,
            ["Mira spoke for eleven minutes."],
            "660; Mira",
            fields="MATCH,MATCH",
            publish=True,
        )
        task = "Answer in milliseconds.\nQuestion: What was the time?"
        self.read(task, ["It took one second."], "1")
        self.read(task, ["It took one second."], "1000", publish=True)

    def test_pairwise_conversion_controls(self):
        # Independent integer ratios. With b units of a as input, the
        # exact result is a units of b. Both adjacent answers must fail.
        from itertools import product
        from myrmia.measurements import binding, Passage, requests

        families = [
            (
                "How long did it last",
                {
                    "milliseconds": 1,
                    "seconds": 1000,
                    "minutes": 60000,
                    "hours": 3600000,
                    "days": 86400000,
                    "weeks": 604800000,
                },
            ),
            ("How long did it last", {"months": 1, "years": 12}),
            (
                "How far did it travel",
                {"mm": 1, "centimeters": 10, "meters": 1000, "kilometers": 1000000},
            ),
            ("How much did it weigh", {"mg": 1, "grams": 1000, "kilograms": 1000000}),
        ]
        for stem, units in families:
            for a, b in product(units, repeat=2):
                cfg = dict(goal=f"{stem} in {b}?", format="answer", revision=24)
                r = requests(cfg)[0]
                p = Passage(1, 2, 0, f"It was {units[b]} {a}.", "", "", False, False)
                for delta in (0, -1, 1):
                    with self.subTest(source=a, target=b, delta=delta):
                        status = binding(r, str(units[a] + delta), [p])["status"]
                        self.assertEqual(status == "bound", delta == 0)
        self.read("How long did it last in days?", ["It lasted one month."], "30")
        self.read("How long did it last in seconds?", ["It lasted one year."], "31536000")

    def test_output_scales_with_coordinated_nouns_and_ordinals(self):
        task = "How long did the talk last? Return the answer in seconds and the speaker's name."
        source = ["Mira spoke for eleven minutes."]
        self.read(task, source, "660", fields="MATCH,MATCH")
        self.read(task, source, "660; Mira", fields="MATCH,MATCH", publish=True)
        task = "How long did the runner stay in second place?"
        source = ["The runner stayed in second place for eleven minutes."]
        self.read(task, source, "660")
        self.read(task, source, "eleven minutes", publish=True)
        self.read(
            "How many second place finishes?", ["Three second place finishes."], "3", publish=True
        )
        self.read(
            "How many second-place finishes did Mira have?",
            ["Mira had three second-place finishes."],
            "3",
            publish=True,
        )
        self.read(
            "How long did it run?", ["It ran for eleven minutes plus a half."], "eleven minutes"
        )
        self.read("What is the percentage point difference?", ["It grew by 11%."], "11%")

    def test_measured_dimension_cannot_be_a_unit_prefix(self):
        for text in ("11 m cubed", "11 meters squared", "11 m s⁻¹", "11 m s^-1", "11 m s-1"):
            with self.subTest(text=text):
                self.read("What was the length?", [f"It was {text}."], "11 m")

    def test_scale_instructions_are_equivalent(self):
        from myrmia import answer_fields

        for task in (
            "In seconds, how long did it last?",
            "Answer in seconds only.\nQuestion: How long did it last?",
            "Return the exact answer in seconds.\nQuestion: How long did it last?",
            "What is the duration of the talk? Give your answer in seconds.",
            "What is its duration, in seconds?",
            "What is its duration (in seconds)?",
            "Please give only a short answer in seconds.\nQuestion: How long did it last?",
        ):
            with self.subTest(task=task):
                cfg = dict(goal=task, revision=24, format="answer")
                self.assertEqual(len(answer_fields.fields(cfg)), 1)
                self.read(task, ["The talk lasted eleven minutes."], "eleven minutes")
                self.read(task, ["The talk lasted eleven minutes."], "660 seconds", publish=True)
        for task in (
            "What is its duration, in minutes and seconds?",
            "Give the duration in min. and sec.",
        ):
            with self.subTest(task=task):
                cfg = dict(goal=task, revision=24, format="answer")
                self.assertEqual(len(answer_fields.fields(cfg)), 1)
                self.read(task, ["The talk lasted eleven minutes."], "11")

    def test_explicit_conversions_bind_the_input(self):
        for task in (
            "Convert the time to seconds.",
            "Convert 11 minutes to seconds.",
            "What is eleven minutes in seconds?",
            "Convert the time from minutes into seconds.",
            "How many seconds are in eleven minutes?",
        ):
            with self.subTest(task=task):
                self.read(task, ["The time was eleven minutes."], "11")
                self.read(task, ["The time was eleven minutes."], "660", publish=True)
        self.read("Convert 11 minutes to seconds.", ["It lasted twelve minutes."], "720")
        self.read("What is a length of 11 km in meters?", ["It was 12 km."], "12000")
        self.read("What is a length of 11 km in meters?", ["It was 11 km."], "11000", publish=True)
        self.read(
            "Convert 11 minutes and 1 second to seconds.", ["It lasted eleven minutes."], "660"
        )
        self.read("Convert minutes to seconds.", ["It lasted eleven minutes."], "660", publish=True)
        self.read("How long did the age group perform?", ["It lasted eleven minutes."], "11")
        self.read("Convert the time from minutes to seconds.", ["It took 660 seconds."], "660")
        for task in (
            "What percentage point increase was reported?",
            "What is the difference in percentage points?",
        ):
            with self.subTest(task=task):
                self.read(task, ["It grew by 11%."], "11%")

    def test_abbreviation_context(self):
        from myrmia.measurements import binding, Passage, requests

        cfg = dict(goal="How long did it last?", revision=24, format="answer")
        for left, right in (
            ("1 hr. ", "."),
            ("", ". and 30 sec."),
            ("", "./day."),
            ("", ". approx."),
            ("", ". ± 2."),
        ):
            with self.subTest(left=left, right=right):
                p = Passage(1, 1, 0, "11 min", left, right, False, False)
                self.assertNotEqual(binding(requests(cfg)[0], "11 minutes", [p])["status"], "bound")
                self.read(cfg["goal"], ["It lasted " + left + "11 min" + right], "11 minutes")
        self.read(cfg["goal"], ["It lasted 11 min."], "11 minutes", publish=True)

    def test_measures_in_the_subject_are_not_output_fields(self):
        for task, text, answer in (
            (
                "Who measured the floor in square meters?",
                "Mira measured the floor in square meters.",
                "Mira",
            ),
            ("How many teams reported area in m²?", "Three teams reported area in m².", "3"),
            ("Which age group won?", "The seniors won.", "seniors"),
        ):
            with self.subTest(task=task):
                self.read(task, [text], answer, publish=True)

    def test_literal_conversion_operands(self):
        for task in (
            "How many seconds are there in eleven minutes?",
            "How many seconds is eleven minutes?",
            "What is 11 min. in sec.?",
            "How many seconds equal eleven minutes?",
            "How many seconds are equivalent to eleven minutes?",
            "What is exactly 11 minutes in seconds?",
            "Return the exact answer.\nQuestion: How many seconds are in exactly 11 minutes?",
            "How many seconds does 11 minutes equal?",
            "How many seconds will eleven minutes equal?",
            "How many seconds are in a duration of eleven minutes?",
            "What is a duration of 11 minutes in seconds?",
            "Express 11 minutes in seconds.",
            "Convert 11 min. into seconds.",
        ):
            with self.subTest(task=task):
                self.read(task, ["The time was twelve minutes."], "720")
                self.read(task, ["The time was eleven minutes."], "660", publish=True)
        for task in (
            "How many seconds are in 1 hour 11 minutes?",
            "How many seconds is -11 minutes?",
            "What is 11 min./day in seconds?",
        ):
            with self.subTest(task=task):
                self.read(task, ["The time was eleven minutes."], "660")

    def test_preposition_before_measurement(self):
        for task, answer in (
            ("For how long did it run?", "eleven minutes"),
            ("For how many seconds did it run?", "660"),
        ):
            with self.subTest(task=task):
                self.read(task, ["It ran for eleven minutes."], "11")
                self.read(task, ["It ran for eleven minutes."], answer, publish=True)
        self.read(
            "Who spoke and for how long?",
            ["Mira spoke for eleven minutes."],
            "Mira; 11",
            fields="MATCH,MATCH",
        )
        self.read(
            "For how many people was there food?",
            ["There was food for three people."],
            "3",
            publish=True,
        )

    def test_numeric_separators_and_punctuated_bounds(self):
        task = "How long did it last?"
        for text in (
            "a maximum of 11 minutes",
            "a minimum of 11 minutes",
            "11 minutes max.",
            "approximately: 11 minutes",
            "1’011 minutes",
            "1'011 minutes",
            "1ʼ011 minutes",
        ):
            with self.subTest(text=text):
                self.read(task, ["It lasted " + text + "."], "11 minutes")
        self.read(task, ["Duration: 11 minutes."], "11 minutes", publish=True)

    def test_incidental_numbers_and_parenthesized_scales(self):
        self.read(
            "How many seconds did episode 1 last?",
            ["Episode 1 lasted eleven minutes."],
            "660",
            publish=True,
        )
        self.read(
            "How many second-place finishes did Mira have in 2024?",
            ["Mira had three second-place finishes in 2024."],
            "3",
            publish=True,
        )
        for task in ("What is the duration (seconds)?", "What is the duration [s]?"):
            with self.subTest(task=task):
                self.read(task, ["It lasted eleven minutes."], "eleven minutes")
                self.read(task, ["It lasted eleven minutes."], "660", publish=True)

    def test_indefinite_and_qualified_neighbors(self):
        self.read(
            "Return the exact answer.\nQuestion: How long did it last?",
            ["It lasted eleven minutes, give or take 2."],
            "eleven minutes",
        )
        for text in (
            "an estimated eleven minutes",
            "eleven minutes, roughly",
            "eleven minutes to an hour",
            "an hour eleven minutes",
            "eleven minutes and ½",
            "eleven minutes and a quarter",
        ):
            with self.subTest(text=text):
                self.read("How long did it last?", ["It lasted " + text + "."], "eleven minutes")

    def test_qualified_unit_groups_and_multiword_heads(self):
        from myrmia import answer_fields

        for task in (
            "Give its duration (minutes and seconds).",
            "Give the duration in minutes and in seconds.",
            "What is its duration [min, sec]?",
            "Give its duration (in minutes and seconds).",
        ):
            with self.subTest(task=task):
                cfg = dict(goal=task, revision=24, format="answer")
                self.assertEqual(len(answer_fields.fields(cfg)), 1)
                self.read(task, ["It lasted eleven minutes."], "eleven minutes; 999")
                self.read(task, ["It lasted eleven minutes."], "eleven minutes")
        for task in ("What running time was listed?", "What elapsed time did the timer display?"):
            with self.subTest(task=task):
                self.read(task, ["The listed time was eleven minutes."], "11")
                self.read(
                    task, ["The listed time was eleven minutes."], "eleven minutes", publish=True
                )

    def test_conversion_in_second_field(self):
        from myrmia import answer_fields

        for sep in ("? ", " and ", "; "):
            task = "Who spoke" + sep + "Convert 11 minutes to seconds."
            with self.subTest(task=task):
                src = ["Mira spoke for eleven minutes."]
                self.read(task, src, "Mira", fields="MATCH,MATCH")
                self.read(task, src, "Mira; 660", fields="MATCH,MATCH", publish=True)
        old = dict(goal="Who spoke? Convert 11 minutes to seconds.", format="answer", revision=23)
        self.assertEqual(answer_fields.fields(old), ["Who"])

    def test_coordinated_numerical_conversions(self):
        from myrmia import answer_fields

        for task in ("What are 11 minutes in seconds?", "What were 11 minutes in seconds?"):
            with self.subTest(task=task):
                self.read(task, ["Mira spoke for twelve minutes."], "720")
                self.read(task, ["Mira spoke for eleven minutes."], "660", publish=True)
        task = "What is 11 minutes in seconds and the speaker’s name?"
        self.read(task, ["Mira spoke for twelve minutes."], "720; Mira", fields="MATCH,MATCH")
        self.read(
            task,
            ["Mira spoke for eleven minutes."],
            "660; Mira",
            fields="MATCH,MATCH",
            publish=True,
        )
        for task in (
            "What is 11 minutes in seconds and milliseconds?",
            "What is 1 hour and 11 minutes in seconds?",
            "How long did it last? Report in seconds and in minutes.",
        ):
            with self.subTest(task=task):
                cfg = dict(goal=task, revision=24, format="answer")
                self.assertEqual(len(answer_fields.fields(cfg)), 1)
                self.read(task, ["Mira spoke for twelve minutes."], "720")

    def test_leading_decimal_and_subject_length(self):
        for task in ("Convert .11 minutes to seconds.", "How many seconds are in .11 minutes?"):
            with self.subTest(task=task):
                self.read(task, ["It lasted eleven minutes."], "660")
                self.read(task, ["It lasted 0.11 minutes."], "6.6", publish=True)
        for task in (
            "How many seconds did it take to run 100 m?",
            "How many seconds does it take to run 100 meters?",
            "What was the duration of the 100 m race in seconds?",
        ):
            with self.subTest(task=task):
                src = ["Mira ran 100 m in 11 seconds."]
                self.read(task, src, "11", publish=True)
                self.read(task, src, "100")

    def test_indefinite_conversion_and_qualified_limits(self):
        self.read("How many seconds are in a minute?", ["It lasted eleven minutes."], "660")
        self.read("How many seconds does a minute contain?", ["It lasted eleven minutes."], "660")
        self.read(
            "Return the exact answer.\nQuestion: What was the run time?",
            ["The run time was eleven minutes."],
            "11",
        )
        self.read("Convert an hour into minutes.", ["It lasted eleven minutes."], "11")
        for qualifier in ("at the most", "at the least", "at a minimum", "at a maximum"):
            with self.subTest(qualifier=qualifier):
                self.read(
                    "Return the exact answer.\nQuestion: How long did it last?",
                    [f"It lasted eleven minutes {qualifier}."],
                    "eleven minutes",
                )

    def test_inline_and_unsupported_inputs(self):
        for task in (
            "Return the exact answer. How long did it run?",
            "Return the exact answer. Question: How long did it run?",
            "Give the exact answer: How long did it run?",
        ):
            with self.subTest(task=task):
                self.read(task, ["It ran for eleven minutes."], "11")
                self.read(task, ["It ran for eleven minutes."], "eleven minutes", publish=True)
        for text in ("an 11-minute interval", "a quarter hour"):
            with self.subTest(text=text):
                self.read(f"How many seconds are in {text}?", ["It ran for twelve minutes."], "720")
        self.read("How long did it last?", ["It lasted 11 minutes at best."], "11 minutes")

    def test_polite_second_directive_and_unsupported_operand(self):
        from myrmia import answer_fields

        src = ["Mira spoke for twelve minutes."]
        for command in (
            "Please convert 11 minutes to seconds.",
            "Please give the duration in seconds.",
        ):
            with self.subTest(command=command):
                task = "Who spoke? " + command
                self.read(task, src, "Mira", fields="MATCH,MATCH")
                self.read(
                    task,
                    ["Mira spoke for eleven minutes."],
                    "Mira; 660",
                    fields="MATCH,MATCH",
                    publish=True,
                )
                self.assertEqual(
                    answer_fields.fields(dict(goal=task, revision=23, format="answer")), ["Who"]
                )
        for task in (
            "Convert the 11-minute interval into seconds.",
            "Express a quarter hour in seconds.",
            "What is a quarter hour in seconds?",
        ):
            with self.subTest(task=task):
                self.read(task, src, "720")

    def test_length_with_explicit_time_scale(self):
        task = "What is the length of the recording in seconds?"
        self.read(task, ["The recording lasted eleven minutes."], "660 seconds", publish=True)
        self.read(task, ["It lasted eleven minutes."], "660 seconds")
        self.read(task, ["It stretched 660 meters."], "660")
        self.read(task, ["It lasted eleven minutes."], "11")
        task = "What is the length of the recording tape in meters?"
        self.read(task, ["The tape measured 11 meters."], "11 meters", publish=True)
        self.read(task, ["It lasted 11 seconds."], "11")

    def test_cross_dimension_literal_lengths(self):
        source = ["The recording lasted eleven minutes. The tape measured 2 meters."]
        self.read("What is the length of 11 km in seconds?", source, "660")
        self.read("How many seconds does a length of 11 km equal?", source, "660")
        self.read("How many meters does a duration of 11 minutes equal?", source, "2")
        self.read("What is the length of 11 km measured in seconds?", source, "660")
        self.read("How long is the recording in seconds?", source, "660", publish=True)
        self.read("How long is the tape in meters?", source, "2", publish=True)
        self.read("What is the length of 11 minutes in meters?", source, "2")
        task = (
            "What is the length of the recording in seconds and the length of the tape in meters?"
        )
        self.read(task, source, "660; 2", publish=True, fields="MATCH,MATCH")
        self.read(task, source, "2; 660", fields="MATCH,MATCH")

    def test_shared_property_separate_scales(self):
        from myrmia import measurements

        src = ["The recording lasted eleven minutes. The tape measured 2 meters."]
        for task in (
            "What is the length of the recording in seconds and of the tape in meters?",
            "What are the lengths of the recording in seconds and of the tape in meters?",
            "What are the lengths of the recording in seconds and the tape in meters?",
            "Give the recording's length in seconds and the tape's in meters.",
        ):
            with self.subTest(task=task):
                cfg = dict(goal=task, revision=24, format="answer")
                self.assertEqual(
                    [r.target for r in measurements.requests(cfg).values()], ["s", "m"]
                )
                self.read(task, src, "660; 999 seconds", fields="MATCH,MATCH")
                self.read(task, src, "660; 2", fields="MATCH,MATCH", publish=True)

        task = "What are the lengths of the tape in meters and the recording in seconds?"
        self.read(task, src, "2; 999 meters", fields="MATCH,MATCH")
        self.read(task, src, "2; 660", fields="MATCH,MATCH", publish=True)

    def test_respectively_is_not_an_extra_field(self):
        from myrmia import answer_fields

        src = ["The recording lasted eleven minutes. The tape measured 2 meters."]
        stem = "What are the lengths of the recording in seconds and the tape in meters"
        for ending in (", respectively?", " respectively?", ", respectively."):
            task = stem + ending
            with self.subTest(task=task):
                self.read(task, src, "660; 2", fields="MATCH,MATCH", publish=True)
                self.read(task, src, "2; 660", fields="MATCH,MATCH")
                self.read(task, src, "660", fields="MATCH,MATCH")
        previous = dict(goal=stem + ", respectively?", format="answer", revision=23)
        self.assertEqual(answer_fields.fields(previous)[-1], "respectively")

    def test_order_marker_after_introductory_scale(self):
        from myrmia import answer_fields, measurements

        for suffix in ("?", ", respectively?"):
            task = "In seconds, what are the durations of the run and the walk" + suffix
            cfg = dict(goal=task, format="answer", revision=24)
            self.assertEqual(len(answer_fields.fields(cfg)), 2)
            self.assertEqual([r.target for r in measurements.requests(cfg).values()], ["s", "s"])
            src = ["The run and the walk both lasted eleven minutes."]
            self.read(task, src, "660; 660", fields="MATCH,MATCH", publish=True)
            self.read(task, src, "660; 999", fields="MATCH,MATCH")

        for names, value in (
            ("title and duration", "Dawn; 660"),
            ("duration and title", "660; Dawn"),
        ):
            task = f"In seconds, what are the recording’s {names}, respectively?"
            src = ["The recording Dawn lasted eleven minutes."]
            self.read(task, src, value, fields="MATCH,MATCH", publish=True)
            self.read(task, src, "Dawn; 11 minutes; 660", fields="MATCH,MATCH")
            self.read(task, src, value.replace("660", "11"), fields="MATCH,MATCH")

    def test_declared_scoped_order_marker(self):
        from myrmia import answer_fields, measurements

        src = ["The recording Dawn lasted eleven minutes."]
        for task in (
            *(
                "Requested fields: title, duration\nQuestion: In seconds, what are the recording’s title and duration"
                + suffix
                for suffix in (
                    ", respectively?",
                    ", respectively.",
                    " respectively?",
                    " respectively.",
                    ".",
                    "?",
                )
            ),
            "Requested fields: title, duration\nQuestion: What are the recording’s title and duration in seconds?",
            "Requested fields: title, duration in seconds\nQuestion: What are the recording’s title and duration?",
        ):
            with self.subTest(task=task):
                cfg = dict(goal=task, revision=24, format="answer")
                self.assertEqual(len(answer_fields.fields(cfg)), 2)
                self.assertEqual(measurements.requests(cfg)[1].target, "s")
                self.read(task, src, "Dawn; 660", fields="MATCH,MATCH", publish=True)
                self.read(task, src, "Dawn; 660; 11 minutes", fields="MATCH,MATCH")
        cfg = dict(
            goal="Requested fields: title, duration in minutes\nQuestion: What are the recording’s title and duration in seconds?",
            revision=24,
            format="answer",
        )
        self.assertEqual([r.target for r in measurements.requests(cfg).values()], ["s", "min"])

    def test_explicit_quote_and_revision_compatibility(self):
        from myrmia import answer_fields, measurements

        source = ["It lasted eleven minutes."]
        question = "\nQuestion: How long did it last?"
        for header in (
            "Return the answer verbatim.",
            "Use the exact wording.",
            "Quote the source word for word.",
            "Quote the exact answer.",
            "Return exactly as written.",
            "Answer verbatim.",
            "Copy the exact answer.",
            "Use the exact wording from the source.",
            "Answer with the exact wording.",
            "Answer with the source wording verbatim.",
            "Answer the question verbatim.",
        ):
            with self.subTest(header=header):
                self.read(header + question, source, "11 minutes")
                self.read(header + question, source, "eleven minutes", publish=True)
        for task in (
            "Return the exact answer.\nQuestion: Quote directly from the source. How long did it last?",
            "Return the exact answer.\nQuestion: How long did it last? Quote directly from the source.",
            "Return the exact answer.\nQuestion: How long did it last? Quote from the source.",
            "Return the exact answer.\nQuestion: Use a direct quote. How long did it last?",
            "Return the exact answer.\nQuestion: How long did it last? Use a direct quote.",
            "Return the exact answer.\nQuestion: Quote the source exactly. How long did it last?",
            "Return the exact answer.\nQuestion: Use the source’s exact words. How long did it last?",
            "How long did it last? Use a direct quote. Answer exactly.",
            "Give a brief answer. Use a direct quote. How long did it last?",
            "How long did it last? Quote the exact duration.",
            "How long did it last? Return the answer verbatim.",
            "How long did it last? Give the exact wording.",
            "Quote the duration verbatim.",
            "Quote its duration.",
            "Copy the duration.",
            "Return the exact answer.\nQuestion: Quote the duration.",
            "How long did it last? Quote the text.",
            "How long did it last? Use the original wording.",
            "How long did it last? Answer verbatim from the source.",
            "Give your answer verbatim. How long did it last?",
            "What is the exact wording of the duration?",
            "What was the duration? Quote it.",
            "Return the exact answer.\nQuestion: How long did it last? Quote your answer.",
            "Answer verbatim. How long did it last?",
            "Answer with the exact wording. How long did it last?",
            "Answer the question verbatim. How long did it last?",
            "Return the exact answer.\nQuestion: Answer verbatim. How long did it last?",
            "Return the answer verbatim. How long did it last?",
        ):
            with self.subTest(task=task):
                self.read(task, source, "11")
                self.read(task, source, "11 minutes")
                self.read(task, source, "eleven minutes", publish=True)
        previous = dict(goal="Return the exact answer." + question, format="answer", revision=24)
        self.assertIn("Copy each complete measurement exactly", answer_fields.instruction(previous))
        p = measurements.Passage(1, 1, 0, source[0], "", "", False, False)
        for rev, expected in ((24, "missing measurement"), (25, "bound")):
            req = measurements.requests(dict(previous, revision=rev))[0]
            self.assertEqual(measurements.binding(req, "11 minutes", [p])["status"], expected)

    def test_question_labels_do_not_change_measurement_policy(self):
        from myrmia import measurements

        for label in (
            "",
            "Question: ",
            "Return the exact answer.\nQuestion: ",
            "question:\n",
            "Return the exact answer.\nQuestion:\n",
            "Answer exactly. Question:\n",
            "Return the exact answer. ",
            "Return the exact answer.\nQuestion: \n\t",
        ):
            for cue, literal in (
                ("Use a direct quote.", True),
                ("Quote the source exactly.", True),
                ("Do not quote directly.", False),
                ("Answer exactly.", False),
            ):
                for body in (cue + " How long did it last?", "How long did it last? " + cue):
                    task = label + body
                    with self.subTest(task=task):
                        cfg = dict(goal=task, revision=25, format="answer")
                        reqs = measurements.requests(cfg)
                        self.assertEqual(list(reqs), [0])
                        self.assertEqual(reqs[0].verbatim, literal)
                        self.assertIsNone(measurements.proposed(reqs[0], "11"))
        for cue, literal in (("Answer exactly.", False), ("Quote the source exactly.", True)):
            task = cue + " Question: How long did it last?"
            req = measurements.requests(dict(goal=task, revision=25, format="answer"))[0]
            self.assertEqual(req.verbatim, literal)
            self.assertIsNone(measurements.proposed(req, "11"))
        for cue in ("Use a direct quote.", "Quote the source exactly."):
            task = "Question: " + cue + " How long did it last?"
            src = ["It lasted eleven minutes."]
            self.read(task, src, "11")
            self.read(task, src, "11 minutes")
            self.read(task, src, "eleven minutes", publish=True)

    def test_stacked_presentation_instructions(self):
        from itertools import product
        from myrmia import measurements

        headers = (
            "Give a brief answer. ",
            "Return the exact answer.\nQuestion:\n",
            "Return the exact value. ",
            "",
        )
        cues = ("Use a direct quote.", "Answer exactly.", "Quote the source exactly.")
        footers = (" Answer exactly.", " Return the exact answer.", "")
        for header, cue, footer in product(headers, cues, footers):
            for body in (cue + " How long did it last?", "How long did it last? " + cue):
                task = header + body + footer
                with self.subTest(task=task):
                    reqs = measurements.requests(dict(goal=task, revision=25, format="answer"))
                    self.assertEqual(list(reqs), [0])
                    self.assertEqual(reqs[0].verbatim, cue != "Answer exactly.")
                    self.assertIsNone(measurements.proposed(reqs[0], "11"))

    def test_quoted_measurement_with_standalone_scale(self):
        from itertools import permutations
        from myrmia import measurements

        src = ["It lasted eleven minutes."]
        for clauses in permutations(
            ("How long did it last?", "Use a direct quote.", "Answer in minutes.")
        ):
            task = " ".join(clauses)
            with self.subTest(task=task):
                reqs = measurements.requests(dict(goal=task, revision=25, format="answer"))
                self.assertEqual(list(reqs), [0])
                self.assertEqual(reqs[0].target, "min")
                self.assertTrue(reqs[0].verbatim)
                self.read(task, src, "11")
                self.read(task, src, "11 minutes")
                self.read(task, src, "eleven minutes", publish=True)
        self.read("Answer in minutes. How long did it last?", src, "11", publish=True)

    def test_quotation_scope(self):
        src = ["The recording Dawn lasted eleven minutes."]
        self.read(
            "Give the title verbatim and the duration.",
            src,
            "Dawn; 11 minutes",
            fields="MATCH,MATCH",
            publish=True,
        )
        self.read(
            "How long did it last? Do not quote the source verbatim.",
            src,
            "11 minutes",
            publish=True,
        )
        self.read("Give the exact wording of the duration.", src, "11 minutes")
        self.read("Give the exact wording of the duration.", src, "eleven minutes", publish=True)
        self.read(
            "How long did the Verbatim show last?",
            ["The Verbatim show lasted eleven minutes."],
            "11 minutes",
            publish=True,
        )

        self.read("Do not quote the title, give the duration.", src, "11")
        self.read("Do not quote the title, give the duration.", src, "11 minutes", publish=True)
        self.read(
            "How long did it last? Do not quote the source and give the name of the speaker.",
            ["Mira spoke for eleven minutes."],
            "11 minutes",
            fields="MATCH,MATCH",
        )

        self.read("How long did it last? Do not answer verbatim.", src, "11 minutes", publish=True)
        self.read("Do not answer verbatim. How long did it last?", src, "11 minutes", publish=True)
        self.read("Do not answer verbatim. How long did it last?", src, "11")
        for task in (
            "Return the exact answer.\nQuestion: Answer exactly. How long did it last?",
            "Return the exact answer.\nQuestion:\nReturn the exact value. How long did it last?",
            "Do not quote. How long did it last?",
            "Return the exact answer.\nQuestion: Do not quote directly from the source. How long did it last?",
            "Do not quote. Give the duration.",
            "Do not copy. How long did it last?",
            "Return the exact answer.\nQuestion: Do not quote the duration. How long did it last?",
            "Return the exact answer.\nQuestion: Do not quote directly. How long did it last?",
            "Return the exact answer.\nQuestion: Do not quote. How long did it last?",
            "Return the exact answer.\nQuestion: Do not answer verbatim. How long did it last?",
        ):
            with self.subTest(task=task):
                self.read(task, src, "11")
                self.read(task, src, "11 minutes", publish=True)
        self.read("What exact duration was reported?", src, "11")
        self.read("What exact duration was reported?", src, "11 minutes", publish=True)

    def test_shared_quote_directive(self):
        src = ["It lasted eleven minutes. The distance was two meters."]
        for task in (
            "Quote the duration and distance.",
            "Give the exact wording of the duration and the distance.",
        ):
            with self.subTest(task=task):
                self.read(task, src, "eleven minutes; 2 meters", fields="MATCH,MATCH")
                self.read(
                    task, src, "eleven minutes; two meters", fields="MATCH,MATCH", publish=True
                )
        self.read(
            "Give the duration and distance. Answer verbatim.",
            src,
            "11 minutes; two meters",
            fields="MATCH,MATCH",
        )
        self.read(
            "Give the duration and distance. Answer verbatim.",
            src,
            "eleven minutes; two meters",
            fields="MATCH,MATCH",
            publish=True,
        )
        self.read(
            "Quote the duration and give the distance.",
            src,
            "eleven minutes; 2 meters",
            fields="MATCH,MATCH",
            publish=True,
        )

    def test_source_chain_through_final_review(self):
        # The fixed, already public development case with scripted replies.
        # This checks counterfactual outputs, never model performance.
        from benchmarks import prose_check
        from myrmia import formal
        from myrmia.delivery import canonical, digest

        fixture, oracle = prose_check.inputs("ordinary/radio")
        for candidate in ("11", "11 minutes", "eleven minutes"):
            receipts = []
            attempted = []

            class Script(Model):
                def encode(self, text):
                    return list(text.encode()[::4])

                def infer(self, slot, req):
                    answer, proof = super().infer(slot, req)
                    receipts.append(digest(canonical([req, proof])))
                    return answer, proof

                def reply(self, q):
                    if q["role"] in ("read", "search", "answer"):
                        indices = [n for n, uid in enumerate(q["sources"]) if uid in (14, 2, 29)]
                        labels = ",".join(chr(65 + n) for n in indices)
                        if q["role"] == "search":
                            return labels or "NONE"
                        if q["role"] == "read":
                            return "Relevant record | " + labels if labels else "NONE"
                        if len(indices) != 3:
                            return "NONE"
                        attempted.append(candidate)
                        return candidate + " | " + labels
                    if q["role"] == "derive":
                        return "NONE"
                    return super().reply(q)

            with (
                self.subTest(candidate=candidate),
                tempfile.TemporaryDirectory() as tmp,
                Client(Path(tmp), max_workers=1) as c,
            ):
                reader = c.complete_reader
                reader.native_factory = Script
                rid = reader.stage(
                    [(n, io.BytesIO(t.encode())) for n, t in fixture["files"]],
                    goal=fixture["task"],
                    operation="evidence",
                    worker="native",
                    slots=1,
                    context=1024,
                    fraction=0.6,
                    max_calls=64,
                )["id"]
                reader.start(rid)
                view = reader.wait(rid)
                self.assertTrue(attempted, view["error"])
                record = prose_check.observe(reader, rid, view, fixture, oracle, receipts)
                self.assertTrue(
                    record["checks"]["receipts"] and record["checks"]["replay"], view["error"]
                )
                self.assertTrue(record["checks"]["original_and_merges"])
                with reader.connection(rid) as db:
                    result = db.execute(
                        "select * from ev_decisions where claim=? order by id limit 1", (candidate,)
                    ).fetchone()
                    if candidate in ("11 minutes", "eleven minutes"):
                        # The frozen external oracle is literal. A valid answer
                        # can miss both of its text comparisons.
                        self.assertEqual(view["answer"].splitlines()[0], candidate)
                        self.assertEqual(
                            {name for name, ok in record["checks"].items() if not ok},
                            set() if candidate == oracle["answer"] else {"claim", "display"},
                        )
                        from myrmia.measurements import audit

                        cfg = json.loads(db.execute("select config from run").fetchone()[0])
                        witness = audit(db, cfg, candidate, json.loads(result["sources"]))[0]
                        self.assertEqual(
                            (
                                witness["source"],
                                witness["start"],
                                witness["end"],
                                witness["amount"],
                            ),
                            (29, 239, 253, "660"),
                        )
                        self.assertEqual(witness["digest"], digest(b"eleven minutes"))
                        self.assertTrue(formal.vertex(db, result)[2])
                        self.assertEqual(result["state"], "SUPPORTED")
                    else:
                        self.assertEqual(view["status"], "unresolved")
                        self.assertIsNone(view["answer"])
                        self.assertEqual(result["state"], "unbound measurement")
                        with self.assertRaisesRegex(ValueError, "Unbound measurement"):
                            formal.vertex(db, result)
