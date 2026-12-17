"""Offline controls for revision 28. Workers deliberately violate the requested grammar."""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmarks import prose_check
from myrmia import Client, evidence_views, formal, inquiry, ledger, measurements
from myrmia.evidence import LABELS, protocol
from tests.test_evidence import Model


class Repair(unittest.TestCase):
    def run_reader(self, fixture, reply, *, slots=1, calls=64):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        client = Client(Path(tmp.name), max_workers=slots)
        self.addCleanup(client.close)
        reader = client.complete_reader
        seen = []

        class Script(Model):
            def encode(self, text):
                return list(text.encode()[::4])

            def reply(self, q):
                seen.append(q)
                return reply(q) or super().reply(q)

        reader.native_factory = Script
        reader._correctness_scheduler = fixture.get("scheduler", "ordinary")
        rid = reader.stage(
            [(n, io.BytesIO(t.encode())) for n, t in fixture["files"]],
            goal=fixture["task"],
            worker="native",
            operation="evidence",
            slots=slots,
            context=1024,
            fraction=0.6,
            max_calls=calls,
        )["id"]
        reader.start(rid)
        v = reader.wait(rid)
        if v["status"] != "paused":
            self.assertEqual(ledger.replay(reader, rid)["status"], v["status"])
        return reader, rid, v, seen

    def test_writer_grammar(self):
        for revision in (27, 28):
            for goal, count in (
                ("How long did the broadcast last?", 1),
                ("Where was Mira born?", 1),
                ("Give the title and duration.", 2),
                ("Where and when was Mira born?", 2),
            ):
                cfg = dict(revision=revision, format="answer", context=1024, goal=goal)
                original = protocol("answer", cfg, ["x", "y"], ["root"])
                derived = protocol("answer", cfg, [], ["root", "a", "b"])
                self.assertEqual(original, derived)
                action, grammar, _ = original
                root = grammar.splitlines()[0]
                if revision == 28:
                    self.assertEqual(root.count("value"), count)
                    self.assertEqual("semicolon" in action, count > 1)
                    self.assertIn('"NONE"', root)
                else:
                    self.assertIn("{1,144}", root)
                self.assertNotIn(
                    "value", protocol("derive", cfg, ["x", "y"], [])[1].splitlines()[0]
                )

    def radio(self, first, *, vote="SUPPORTED", second="eleven minutes", omit=(), calls=64):
        fixture, _ = prose_check.inputs("ordinary/radio")
        writers = []

        def reply(q):
            role = q["role"]
            ids = q["sources"]

            def refs(wanted):
                return ",".join(LABELS[i] for i, u in enumerate(ids) if u in wanted)

            if role == "search":
                return refs([14, 2, 29]) or "NONE"
            if role == "derive":
                return "NONE"
            if role == "answer":
                writers.append(q)
                if not ids:
                    return "NONE"
                if len(writers) == 1:
                    return first + " | " + refs([14, 19])
                if second == "NONE":
                    return second
                wanted = {14, 2, 29} - set(omit)
                if not wanted.issubset(ids):
                    return "NONE"
                return second + " | " + refs(wanted)
            if role == "support" and len(writers) == 1:
                return vote

        return self.run_reader(fixture, reply, calls=calls)

    def test_same_originals_all_links_and_private_download(self):
        for bad in ("unexpected; 11 minutes; extra", "11 minutes"):
            reader, rid, v, seen = self.radio(bad)
            self.assertEqual(v["status"], "complete", v["error"])
            self.assertEqual(v["answer"].splitlines()[0], "eleven minutes")
            a, b = [q for q in seen if q["role"] == "answer"]
            self.assertEqual(b["seq"], a["seq"] + 2)
            self.assertEqual(a["sources"], b["sources"])
            self.assertEqual(a["parents"], b["parents"])
            self.assertEqual(a["text"][a["begin"] : a["end"]], b["text"][b["begin"] : b["end"]])
            self.assertNotEqual(a["question"], b["question"])
            self.assertNotIn("unexpected", b["text"])
            self.assertFalse(any(q["role"] == "derive" for q in seen))
            self.assertEqual(
                {u for q in seen if q["role"] == "challenge" for u in q["sources"]},
                set(range(1, 31)),
            )
            out = io.BytesIO()
            evidence_views.download(reader, rid, "markdown", lambda *args: None, out.write)
            self.assertEqual(out.getvalue(), v["answer"].encode())
            self.assertNotIn("unexpected", json.dumps(reader.trace(rid, limit=100)))
            with reader.connection(rid) as db:
                row = db.execute("select * from ev_decisions where id=?", (b["seq"],)).fetchone()
                ids = json.loads(row["sources"])
                self.assertEqual(set(ids), {14, 2, 29})
                cfg = json.loads(db.execute("select config from run").fetchone()[0])
                self.assertTrue(formal.vertex(db, row)[2])
                bound = measurements.audit(db, cfg, row["claim"], ids)[0]
                self.assertEqual([v["source"] for v in bound["scope"]["path"]], [14, 2, 29])

    def test_missing_link_does_not_get_free_citation(self):
        for omitted in ([14], [2], [29]):
            reader, rid, v, seen = self.radio("11 minutes", omit=omitted)
            self.assertEqual(v["status"], "unresolved", v["error"])
            self.assertIsNone(v["answer"])
            self.assertFalse(any(q["role"] == "coverage" for q in seen))
            with self.assertRaises(ValueError):
                reader.trace(rid)

    def test_adverse_judgment_no_repair(self):
        _, _, v, seen = self.radio("unexpected; 11 minutes; extra", vote="CONTRADICTED")
        self.assertEqual(v["status"], "unresolved", v["error"])
        self.assertTrue(
            all(
                q["question"] == seen_answer["question"]
                for seen_answer in seen
                if seen_answer["role"] == "answer"
                for q in seen
                if q["role"] == "answer"
            )
        )

    def test_unchanged_page_only_once(self):
        for bad in ("NONE", "11", "invalid; 11 minutes"):
            _, _, v, seen = self.radio("11", second=bad)
            self.assertEqual(v["status"], "unresolved", v["error"])
            writers = [q for q in seen if q["role"] == "answer"]
            self.assertGreaterEqual(len(writers), 2)
            self.assertEqual(sum(q["question"] != writers[0]["question"] for q in writers), 1)

    def test_linked_repair_keeps_scope_and_source_policy(self):
        from myrmia.answer_fields import REPAIR

        for question, second, ok in (
            ("How long might the concert have lasted?", "Possibly 540 seconds", True),
            ("How long might the concert have lasted?", "540 seconds", False),
            ("What duration was suggested?", "9 minutes was suggested", True),
            ("What duration was suggested?", "Possibly 9 minutes", False),
            ("How long did the concert last?", "nine minutes", False),
        ):
            fixture = dict(
                task=question,
                files=[("a", "The concert may have lasted nine minutes.")],
                scheduler="linked",
            )

            def reply(q):
                if q["role"] == "answer":
                    return (second if q["question"].endswith(REPAIR) else "9") + " | A"

            _, _, v, seen = self.run_reader(fixture, reply)
            self.assertEqual(v["status"], "complete" if ok else "unresolved", v["error"])
            self.assertEqual(sum(q["role"] == "answer" for q in seen), 2)
            if ok:
                self.assertEqual(v["answer"].splitlines()[0], second)

    def test_distinct_names_disconnected_links_and_permutations(self):
        from itertools import permutations

        task = "How long did the recording of the feature selected for the festival of Blue Hollow last?"
        cfg = dict(goal=task, revision=28, format="answer")
        req = measurements.requests(cfg)[0]
        first = "Blue Hollow hosted the Silver Coast festival."
        middle = "The entry for Silver Coast was called Night Wind."
        last = "The recording of Night Wind lasted nine minutes."
        for texts, ok in [
            ([first, middle, last], True),
            *[
                ([first, middle.replace("Night", a), last.replace("Night", b)], True)
                for a, b in (
                    ("Café", "Cafe\u0301"),
                    ("Cafe\u0301", "Café"),
                    ("Cafe\u0301", "Cafe\u0301"),
                )
            ],
            *[
                ([first, middle.replace("called", word), last], False)
                for word in (
                    "re-called",
                    "mis-titled",
                    "un-named",
                    "recalled",
                    "re‐called",
                    "un_named",
                )
            ],
            *[
                ([first, middle.replace("called", word), last], True)
                for word in ("titled", "named", "CALLED")
            ],
            (
                [
                    first.replace("Silver Coast", "O’Malley Coast"),
                    middle.replace("Silver Coast", "O’Malley Coast"),
                    last,
                ],
                True,
            ),
            *[
                ([first, middle, last.replace("Night Wind", "Night" + space + "Wind")], True)
                for space in ("  ", "\r", "\r\n  ", "\t", "\u00a0", "\u2003")
            ],
            ([first, middle, last.replace("Night Wind", "Night\nWind")], True),
            ([first, middle.replace("Night Wind", "Night\nWind"), last], True),
            ([first, middle.replace("called Night Wind", "called   Night  Wind"), last], True),
            ([first.replace("Silver Coast", "Silver\nCoast"), middle, last], True),
            (["New\n" + first, middle, last], False),
            *[
                ([first.replace("Silver Coast", name), middle, last], False)
                for name in (
                    "Silver Coast of the\nSea",
                    "Lost Tales of the Silver Coast",
                    "Echoes of the Silver Coast",
                    "Silver Coast v2",
                    "Silver Coast number 2",
                    "Silver Coast book III",
                    "Silver Coast series two",
                    "Silver Coast season Two",
                    "North‑Silver Coast",
                    "North‐Silver Coast",
                    "North ‑ Silver Coast",
                    "O’Silver Coast",
                    "OʼSilver Coast",
                    "Žilina Silver Coast",
                    "Łódź Silver Coast",
                    "Cafe\u0301 Silver Coast",
                    "Βόλος Silver Coast",
                    "Silver Coast no. 2",
                    "Silver Coast no.2",
                    "Silver Coast no.II",
                    "Silver Coast episode #2",
                    "Silver Coast season no. 2",
                    "Silver Coast episode No. 2",
                    "Silver Coast season Number 2",
                    "Silver Coast episode Number Two",
                    "Silver Coast season No. II",
                    "Silver Coast episode S2",
                    "Silver Coast episode #Ⅱ",
                    "Silver Coast iii",
                    "Silver Coast two",
                    "Silver Coast II",
                    "Silver Coast 2nd",
                )
            ],
            ([first.replace("Silver Coast", "The Silver Coast"), middle, last], False),
            ([first, middle.replace("Silver Coast", "Silver East"), last], False),
            ([first, middle.replace("Night Wind", "Night Windfall"), last], False),
            ([first, middle.replace("Night Wind", "Night Wind 2"), last], False),
            *[
                ([first, middle.replace("Night Wind", "Night Wind" + suffix), last], False)
                for suffix in (", Part II", ", III", ", volume 2", ", v2", ", 2")
            ],
            ([first.replace("Silver Coast", "Silver Coast, Part II"), middle, last], False),
            ([first, middle.replace("Night Wind", "Night Wind of the Sea"), last], False),
            ([first.replace("Silver Coast", "Silver Coast 2"), middle, last], False),
            ([first, middle, last, last.replace("Night Wind", "South Bend")], False),
            (
                [
                    first,
                    middle,
                    last,
                    middle.replace("Night Wind", "Green Fog"),
                    last.replace("Night Wind", "Green Fog"),
                ],
                False,
            ),
            (
                [
                    first,
                    "Blue Hollow hosted the Spring Rose forum.",
                    "Spring Rose hosted the Bay Trail festival.",
                    "The entry for Silver Coast and Bay Trail was called Night Wind.",
                    last,
                ],
                False,
            ),
            ([first, middle, middle, last], False),
            ([first, first, middle, last], False),
            ([middle, last], False),
            (["Blue Hollow hosted Night Wind.", middle, last], False),
        ]:
            ps = [
                measurements.Passage(i, i, 0, t, "", "", False, False)
                for i, t in enumerate(texts, 1)
            ]
            for values in permutations(ps):
                binding = measurements.binding(req, "540 seconds", values)
                self.assertEqual(binding["status"] == "bound", ok, texts)
                if ok:
                    self.assertEqual([s["source"] for s in binding["scope"]["path"]], [1, 2, 3])
                    raw = texts[-1].encode()
                    self.assertEqual(raw[binding["start"] : binding["end"]], b"nine minutes")
                    from myrmia.delivery import digest

                    a, b = binding["scope"]["span"]
                    self.assertEqual(binding["scope"]["digest"], digest(raw[a:b]))
        altered = measurements.requests(
            dict(cfg, goal=task.replace("Blue Hollow", "Blue  Hollow"))
        )[0]
        originals = [
            measurements.Passage(i, i, 0, t, "", "", False, False)
            for i, t in enumerate((first, middle, last), 1)
        ]
        self.assertEqual(measurements.binding(altered, "540 seconds", originals)["status"], "bound")
        for clipped in (
            measurements.Passage(1, 1, 300, first, " " * 256, "", True, False),
            measurements.Passage(1, 1, 0, first.split(" festival")[0], "", " " * 256, False, True),
        ):
            remaining = [
                measurements.Passage(i, i, 0, t, "", "", False, False)
                for i, t in enumerate([middle, last], 2)
            ]
            self.assertNotEqual(
                measurements.binding(req, "540 seconds", [clipped, *remaining])["status"], "bound"
            )
        for suffix in (" 2", " of the Sea", " number 2", ", III", " and Green Valley 2"):
            altered = measurements.requests(
                dict(cfg, goal=task.replace("Blue Hollow", "Blue Hollow" + suffix))
            )[0]
            originals = [
                measurements.Passage(i, i, 0, t, "", "", False, False)
                for i, t in enumerate((first, middle, last), 1)
            ]
            self.assertNotEqual(
                measurements.binding(altered, "540 seconds", originals)["status"], "bound"
            )
        for original in ([first, middle, last], [last, first, middle]):
            answers = iter(("12 minutes | A", "540 seconds | A,B,C"))

            def reply(q):
                if q["role"] == "search":
                    return "A,B,C"
                if q["role"] == "answer":
                    return next(answers)

            _, _, v, seen = self.run_reader(
                dict(task=task, files=list(zip("abc", original))), reply
            )
            self.assertEqual(v["status"], "complete", v["error"])
            self.assertEqual(v["answer"].splitlines()[0], "540 seconds")

    def test_excess_leading_gap_is_not_abstention(self):
        proposals = iter(("NONE; Helsinki", "Helsinki"))

        def reply(q):
            if q["role"] == "answer":
                return next(proposals) + " | A"

        _, _, v, seen = self.run_reader(
            dict(task="Where was Mira born?", files=[("a", "Mira was born in Helsinki.")]), reply
        )
        self.assertEqual(v["status"], "complete", v["error"])
        self.assertEqual(sum(q["role"] == "answer" for q in seen), 2)
        self.assertEqual(v["answer"].splitlines()[0], "Helsinki")

    def test_multiple_leading_gaps_trigger_one_repair(self):
        proposals = iter(("NONE; NONE; Wednesday", "Helsinki; 1980; Wednesday"))

        def reply(q):
            if q["role"] == "answer":
                return next(proposals) + " | A"
            if q["role"] == "coverage":
                return "MATCH,MATCH,MATCH"

        _, _, v, seen = self.run_reader(
            dict(
                task="Give the city and year and day of birth.",
                files=[("a", "Mira was born in Helsinki in 1980 on Wednesday.")],
            ),
            reply,
        )
        self.assertEqual(v["status"], "complete", v["error"])
        self.assertEqual(sum(q["role"] == "answer" for q in seen), 2)
        self.assertEqual(v["answer"].splitlines()[0], "Helsinki; 1980; Wednesday")

    def test_missing_first_slot_is_not_a_whole_turn_abstention(self):
        for first in ("NONE; 1980", "**NONE**; 1980", "unknown; 1980"):
            proposals = iter((first, "Helsinki; 1980"))

            def reply(q):
                if q["role"] == "answer":
                    return next(proposals) + " | A"
                if q["role"] == "coverage":
                    return "MATCH,MATCH"

            _, _, v, seen = self.run_reader(
                dict(
                    task="Where and when was Mira born?",
                    files=[("a", "Mira was born in Helsinki in 1980.")],
                ),
                reply,
            )
            self.assertEqual(v["status"], "complete", v["error"])
            self.assertEqual(sum(q["role"] == "answer" for q in seen), 2)
            self.assertEqual(v["answer"].splitlines()[0], "Helsinki; 1980")

    def test_subset_partial_repair_cannot_end_search(self):
        task = "Where and when was Mira born?"
        docs = ["Mira was born in Helsinki.", "The event was in 1980.", "No report.", "Blue."]
        fixture = dict(task=task, files=list(zip("abcd", docs)))

        def reply(q):
            if q["role"] == "answer":
                if 2 in q["sources"]:
                    return "Helsinki; 1980 | A,B"
                return gap + " | A"
            if q["role"] == "coverage":
                return "MATCH,MATCH"
            if q["role"] == "search":
                return "A,B"

        for gap in ("Helsinki", "Helsinki; -", "Helsinki; unknown"):
            with patch.object(inquiry, "rank", return_value=[1]):
                _, _, view, seen = self.run_reader(fixture, reply)
            self.assertEqual(view["status"], "complete", view["error"])
            writers = [q["sources"] for q in seen if q["role"] == "answer"]
            self.assertEqual(writers[:2], [[1], [1]])
            self.assertIn(2, writers[-1])

    def test_explicit_values_with_punctuation(self):
        from myrmia import answer_fields

        for task, value in (
            ("Give the city and year of birth.", "Helsinki; Year of birth is given as 1980"),
            ("Give the city and code.", "Helsinki; Code AB_"),
            ("Give the city and code.", "Helsinki; Code AB___"),
            ("Give the city and code.", "Helsinki; AB___"),
            ("Give the city and code.", "Helsinki; Code A_B"),
        ):
            cfg = dict(goal=task, format="answer", revision=28)
            self.assertTrue(answer_fields.layout(cfg, value), value)
            self.assertIsNone(answer_fields.check(cfg, value, "MATCH,MATCH"))

    def test_entire_qualified_label_cannot_hide_a_missing_answer(self):
        fixture = dict(
            task="Give the city and year of birth.", files=[("a", "Mira was born in Helsinki.")]
        )
        for missing in (
            "Year of birth (?)",
            "Year of birth ___",
            "Year of birth is ___",
            "insufficient information",
            "Insufficient evidence to determine the year",
            "Year: not enough data",
            "Year of birth is T.B.D.",
            "Year of birth is T.B.D. (T.B.D.)",
            "T.B.D. (pending)",
            "T.B.D.（pending）",
            "Year of birth is unknown（pending）",
            "Year of birth is insufficient (pending)",
            "Year of birth is insufficient，pending",
            "T.B.D. / T.B.A.",
            "Year is T. B. A.",
            "T B D Year",
            "T.B.D.",
            "Year of birth is",
            "Year of birth was",
            "Year of birth is given as ___",
            "Year of birth is given as…",
            "Year of birth is given as...",
            "Year of birth is given as___",
            "Year of birth is given as(?)",
            "Year of birth is given as ()",
            "T.B.D. / pending",
            "Year of birth is given as …",
            "Year of birth is given as ...",
            "Year of birth is listed as (?)",
            "Year is (?)",
            "Year of birth was (not enough information)",
            "Year of birth: insufficient",
            "Year of birth（？）",
        ):

            def reply(q):
                if q["role"] == "answer":
                    return "Helsinki; " + missing + " | A"
                if q["role"] == "coverage":
                    return "MATCH,MATCH"

            _, _, view, _ = self.run_reader(fixture, reply)
            self.assertEqual(view["status"], "unresolved", view["error"])
            self.assertEqual(view["diagnostic"]["fields"], [{"index": 2, "reason": "MISSING"}])

    def test_empty_label_is_not_a_value_in_coordinated_or_qualified_requests(self):
        from myrmia import answer_fields

        for task, label in [
            ("Give the city and year of birth.", "Year"),
            ("Give the first city and second year.", "Year"),
            ("Give the first city and the second city.", "City"),
            ("Give the year of birth.", "Year"),
            ("Where and when was Mira born?", "Year"),
            ("What are Mira's birthplace and birth year?", "Year"),
        ]:
            cfg = dict(goal=task, format="answer", revision=28)
            count = len(answer_fields.fields(cfg))
            votes = ",".join(["MATCH"] * count)
            for gap in (
                label + " --",
                label + " (?)",
                label + "：",
                "unknown " + label,
                label + " -?",
            ):
                claim = "; ".join(["Helsinki"] * (count - 1) + [gap])
                self.assertFalse(answer_fields.layout(cfg, claim), (task, gap))
                self.assertEqual(answer_fields.evaluate(cfg, claim, votes)[-1][-1], "MISSING")

            def reply(q):
                if q["role"] == "answer":
                    return claim + " | A"
                if q["role"] == "coverage":
                    return votes

            _, _, v, _ = self.run_reader(
                dict(task=task, files=[("a", "Mira was born in Helsinki.")]), reply
            )
            self.assertEqual(v["status"], "unresolved", v["error"])

    def test_malformed_retained_for_diagnostic_only(self):
        fixture = dict(
            task="Where and when was Mira born?", files=[("a", "Mira was born in Helsinki.")]
        )
        for value in (
            "Helsinki",
            "Helsinki;   ",
            "Helsinki; -",
            "Helsinki; unknown",
            "NONE; 1980",
            "Helsinki; Year --",
            "Helsinki; unknown year of birth",
            "Helsinki; Year of birth was (not enough information)",
            "Helsinki; Year-",
            "Helsinki; Year：",
            "Helsinki; Year -?",
            "Helsinki; Year (?)",
            "Helsinki; (?) Year",
            "Helsinki; ___ Year",
            "Helsinki; — Year",
            "Helsinki; -- Year",
            "Helsinki; Year (not enough information)",
            "Helsinki; Year insufficient",
            "Helsinki; N.A. Year",
            "Helsinki; N A Year",
            "Helsinki; \u3164",
            "Helsinki; \u115f",
            "Helsinki; \uffa0",
            "Helsinki; Year **not enough information**",
            "Helsinki; 1980; extra",
        ):

            def reply(q):
                if q["role"] == "answer":
                    return value + " | A"
                if q["role"] == "coverage":
                    return "MATCH,MATCH"

            reader, rid, v, seen = self.run_reader(fixture, reply)
            self.assertEqual(v["status"], "unresolved", v["error"])
            self.assertEqual(v["diagnostic"]["code"], "incomplete")
            self.assertEqual(sum(q["role"] == "answer" for q in seen), 2)
            self.assertIsNone(v["answer"])
            with self.assertRaises(ValueError):
                reader.trace(rid)
            with reader.connection(rid) as db:
                d = db.execute("select * from ev_decisions where state='SUPPORTED'").fetchone()
                with self.assertRaisesRegex(ValueError, "field layout"):
                    formal.vertex(db, d)

    def test_repair_cannot_bypass_limits_or_duplicate_a_call(self):
        reader, rid, v, seen = self.radio("11", calls=33)
        self.assertEqual(v["status"], "paused", v["error"])
        self.assertIn("calls", v["error"])
        self.assertEqual(sum(q["role"] == "answer" for q in seen), 1)
        self.assertIsNone(v["answer"])
        self.assertNotIn("finding", json.dumps(evidence_views.page(reader, rid, "calls")))
        reader.start(rid, max_calls=64)
        v = reader.wait(rid)
        self.assertEqual(v["status"], "complete", v["error"])
        self.assertEqual(ledger.replay(reader, rid)["calls"], v["calls"])
        self.assertEqual(sum(q["role"] == "answer" for q in seen), 2)
        self.assertEqual(sum(q["role"] == "probe" for q in seen), 2)

    def test_repair_version_and_replay_bind_both_writers(self):
        reader, rid, v, seen = self.radio("invalid; 11 minutes; extra")
        self.assertEqual(v["status"], "complete", v["error"])
        a, b = [q for q in seen if q["role"] == "answer"]
        with reader.connection(rid) as db:
            cfg = json.loads(db.execute("select config from run").fetchone()[0])
            d = db.execute("select * from ev_decisions where id=?", (b["seq"],)).fetchone()

            def reject(sql, params):
                db.execute("savepoint mutation")
                db.execute(sql, params)
                try:
                    with self.assertRaises(ValueError):
                        formal.vertex(db, d)
                    with self.assertRaises(ValueError):
                        inquiry.history(db, cfg, verify=True)
                finally:
                    db.execute("rollback to mutation")
                    db.execute("release mutation")

            for seq in (a["seq"], b["seq"]):
                reject("update ev_turns set output='wrong | A' where seq=?", (seq,))
                reject(
                    "update ev_turns set request=json_set(request,'$.grammar','wrong') where seq=?",
                    (seq + 1,),
                )
                reject(
                    "update ev_turns set request=json_set(request,'$.sources',json('[]')) where seq=?",
                    (seq + 1,),
                )
                reject("update ev_decisions set question='wrong' where id=?", (seq,))
                reject("update ev_decisions set claim='wrong' where id=?", (seq,))
            reject("update ev_turns set output='INSUFFICIENT' where seq=?", (a["seq"] + 1,))
            reject(
                "update ev_turns set request=? where seq=?",
                (json.dumps(dict(b, sources=b["sources"][::-1])), b["seq"]),
            )
            db.execute(
                "update ev_obligations set revision='changed' where kind='measurement' and turn=?",
                (b["seq"] + 1,),
            )
            with self.assertRaises(ValueError):
                formal.vertex(db, d)
        with self.assertRaises(ValueError):
            ledger.replay(reader, rid)

    def test_strict_subset_fold_must_reopen_remaining_originals(self):
        # A failed fold contributes no coverage to the attempt that follows.
        from myrmia.evidence import Evidence

        docs = ["Birth site Helsinki.", "A book.", "Year 1980.", "A note."]
        fixture = dict(task="Where and when was Mira born?", files=list(zip("abcd", docs)))

        def reply(q):
            if q["role"] == "search":
                return "A,B"
            if q["role"] == "derive":
                if 3 in q["sources"]:
                    return "The year was 1980 | A"
                if 1 in q["sources"]:
                    return "The city was Helsinki | A"
                return "NONE"
            if q["role"] == "answer":
                if len(q["parents"]) == 3:
                    return "Helsinki; 1980 | A,B"
                return "Helsinki | A"
            if q["role"] == "coverage":
                return "MATCH,MATCH"

        # Make originals require separate pages while summaries still fit.
        original = Evidence.pages

        def split(self, items, render, budget):
            if render == self.payload and budget == 333:
                for item in items:
                    yield [item]
            else:
                yield from original(self, items, render, budget)

        with (
            patch.object(inquiry, "rank", return_value=[1]),
            patch.object(Evidence, "pages", split),
            patch.object(Evidence, "proposal_budget", return_value=333),
        ):
            reader, rid, v, seen = self.run_reader(fixture, reply, calls=100)
        self.assertEqual(v["status"], "complete", v["error"])
        self.assertEqual(v["answer"].splitlines()[0], "Helsinki; 1980")
        writers = [q for q in seen if q["role"] == "answer"]
        self.assertEqual([len(q["parents"]) for q in writers], [1, 1, 2, 3])
        with reader.connection(rid) as db:
            self.assertFalse(ledger.exhaustive_writer(db, writers[-2]["seq"]))
            self.assertTrue(ledger.exhaustive_writer(db, writers[-1]["seq"]))

    def test_ranked_only_original_survives_expansion(self):
        docs = ["Location Helsinki.", "A book.", "Birth year 1980.", "A note."]
        fixture = dict(task="Where and when was Mira born?", files=list(zip("abcd", docs)))

        def reply(q):
            if q["role"] == "search":
                return "A,B"
            if q["role"] == "answer":
                if 1 in q["sources"] and 3 in q["sources"]:
                    return "Helsinki; 1980 | A,C"
                return "Helsinki | A"
            if q["role"] == "coverage":
                return "MATCH,MATCH"

        with patch.object(inquiry, "rank", return_value=[3]):
            reader, rid, v, seen = self.run_reader(fixture, reply, slots=2)
        self.assertEqual(v["status"], "complete", v["error"])
        self.assertEqual(
            [q["sources"] for q in seen if q["role"] == "answer"], [[3], [3], [1, 2, 3]]
        )

    def test_oversized_repair_uses_full_fold_before_first_writer(self):
        from myrmia.evidence import Evidence
        from myrmia.answer_fields import REPAIR

        original = Evidence.prepare

        def limited(engine, text, limit):
            if REPAIR in text:
                raise ValueError("Overflow")
            return original(engine, text, limit)

        def reply(q):
            if q["role"] == "answer":
                return "Helsinki | A"
            if q["role"] == "derive":
                return "Mira was born in Helsinki | A"
            if q["role"] == "search":
                return "A,B"

        fixture = dict(
            task="Where was Mira born?",
            files=[("a", "Mira was born in Helsinki."), ("b", "Mira's birthplace is Helsinki.")],
        )
        with patch.object(Evidence, "prepare", limited):
            _, _, v, seen = self.run_reader(fixture, reply)
        self.assertEqual(v["status"], "complete", v["error"])
        self.assertEqual([q["sources"] for q in seen if q["role"] == "derive"], [[1], [2]])
        self.assertEqual([q["sources"] for q in seen if q["role"] == "answer"], [[]])

    def test_resume_after_repair_writer_commit_reprices_support(self):
        from myrmia.answer_fields import REPAIR
        from myrmia.evidence import Evidence

        step = Evidence.batch_jobs

        def after_commit(engine, requests, seq=None):
            result = step(engine, requests, seq)
            if requests[0]["question"].endswith(REPAIR):
                raise OSError("simulated outage after accepted repair")
            return result

        with patch.object(Evidence, "batch_jobs", after_commit):
            reader, rid, v, seen = self.radio("11", calls=34)
        self.assertEqual(v["status"], "paused", v["error"])
        self.assertIn("simulated outage", v["error"])
        self.assertEqual(v["calls"], 29)
        reader.start(rid)
        v = reader.wait(rid)
        self.assertEqual(v["status"], "paused")
        self.assertEqual(v["calls"], 30)  # Only the mandatory restart probe fits.
        self.assertEqual(sum(q["role"] == "support" for q in seen), 1)
        reader.start(rid, max_calls=36)
        v = reader.wait(rid)
        self.assertEqual(v["status"], "complete", v["error"])
        self.assertEqual(ledger.replay(reader, rid)["calls"], 36)
        self.assertEqual(sum(q["role"] == "answer" for q in seen), 2)
        self.assertEqual(sum(q["role"] == "support" for q in seen), 2)

    def test_objection_survives_field_delimiter_spelling(self):
        docs = ["Mira was born in Helsinki in 1980.", "Other.", "Speech.", "Blue."]
        for task, first, next_value in [
            *(
                ("Where and when was Mira born?", "Helsinki;1980", v)
                for v in (
                    "Helsinki; 1980",
                    "Helsinki; 1980.",
                    'Helsinki; "1980"',
                    "**Helsinki**; 1980",
                    "Helsinki; 01980",
                    "Helsinki; 1980.00",
                )
            ),
            ("Where and when was Mira born?", "Helsinki; 1980;", "Helsinki; 1980"),
            ("Where was Mira born?", "Helsinki;", "Helsinki"),
            ("Where was the artist with code ABC born?", "Helsinki", "HELSINKI"),
            ("Give the city for code ABC.", "Helsinki", "HELSINKI"),
            ("Give the city assigned to code ABC.", "Helsinki", "HELSINKI"),
            ("Give the city whose code is ABC.", "Helsinki", "HELSINKI"),
            ("Give the year corresponding to code ABC.", "1980", "01980"),
            ("Give the city and code.", "Helsinki;ABX", "HELSINKI;ABX"),
            ("Give the year and code.", "1980;ABX", "01980;ABX"),
            ("Give the year and code.", "1980;ABX", "1980.00;ABX"),
            *(
                ("Where was Mira born?", "Helsinki", v)
                for v in (
                    "- Helsinki",
                    "Answer: Helsinki",
                    "**Hel**sinki",
                    "Ｈｅｌｓｉｎｋｉ",
                    "H e l s i n k i",
                )
            ),
            ("Where and when was Mira born?", "São Paulo;1980", "SÃO PAULO;1980"),
            ("Where and when was Mira born?", "St. Louis;1980", "ST. LOUIS;1980"),
            ("Where and when was Mira born?", "Helsinki;1980", "Helsinki;Year: 1980"),
        ]:
            proposals = []

            def reply(q):
                if q["role"] == "search":
                    return "A,B"
                if q["role"] == "answer":
                    proposals.append(q)
                    return (first if len(proposals) == 1 else next_value) + " | A"
                if q["role"] == "support":
                    return "CONTRADICTED" if len(proposals) == 1 else "SUPPORTED"
                if q["role"] == "coverage":
                    return "MATCH,MATCH" if ";" in next_value else "MATCH"

            with patch.object(inquiry, "rank", return_value=[1]):
                reader, rid, v, seen = self.run_reader(
                    dict(task=task, files=list(zip("abcd", docs))), reply
                )
            self.assertEqual(v["status"], "unresolved", v["error"])
            self.assertGreaterEqual(len(proposals), 2)
            with reader.connection(rid) as db:
                states = [r[0] for r in db.execute("select state from ev_decisions order by id")]
                self.assertEqual(states[:2], ["CONTRADICTED", "prior objection"])

    def test_fallback_writer_prices_the_field_list(self):
        task = (
            "Give "
            + ", ".join("the archival code " + str(i) for i in range(14))
            + " and the final code."
        )
        files = [("a", "The archival code 0 is Helsinki. " + "a" * 445)] + [
            (s, s * 481) for s in "bcd"
        ]

        def reply(q):
            if q["role"] == "search":
                return ",".join(LABELS[: len(q["sources"])])
            if q["role"] == "answer":
                return "Helsinki | A"
            if q["role"] == "derive":
                return "NONE"

        _, _, v, seen = self.run_reader(dict(task=task, files=files), reply)
        self.assertEqual(v["status"], "unresolved", v["error"])
        self.assertEqual(
            {u for q in seen if q["role"] == "derive" for u in q["sources"]}, {1, 2, 3, 4}
        )

    def test_coverage_prices_optional_background_after_repair(self):
        n = 24
        task = (
            "Give "
            + ", ".join("the archival code " + str(i) for i in range(n - 1))
            + " and the final code."
        )
        files = [("a", "The archival code 0 is Helsinki. " + "a" * 740)]
        attempts = iter(("Helsinki", ";".join(["AA"] * n)))

        def reply(q):
            if q["role"] == "answer":
                return next(attempts) + " | A"
            if q["role"] == "coverage":
                return ",".join(["MATCH"] * n)

        _, _, v, seen = self.run_reader(dict(task=task, files=files), reply)
        self.assertEqual(v["status"], "complete", v["error"])
        review = next(q for q in seen if q["role"] == "coverage")
        self.assertEqual(review["sources"], [])
        self.assertEqual(review["text"].count("— response: AA"), n)
        self.assertEqual([q["sources"] for q in seen if q["role"] == "support"], [[1], [1]])

    def test_compact_review_of_many_fields(self):
        for n in (40, 48, 53):
            task = (
                "Give " + ", ".join("code " + str(i) for i in range(n - 1)) + " and the final code."
            )
            code = "A" if n == 53 else "AA"
            attempts = iter(("X" * 144, ";".join([code] * n)))

            def reply(q):
                if q["role"] == "answer":
                    return next(attempts) + " | A"
                if q["role"] == "coverage":
                    return ",".join(["MATCH"] * n)

            _, _, v, seen = self.run_reader(
                dict(task=task, files=[("a", f"All codes are {code}.")]), reply
            )
            self.assertEqual(v["status"], "complete", v["error"])
            review = next(q for q in seen if q["role"] == "coverage")
            self.assertEqual(review["text"].count(": " + code), n)
            self.assertIn("final code", review["text"][review["begin"] : review["end"]])

    def test_recognizable_replacements_preserve_literal_distinctions(self):
        for task, before, after in [
            ("Where was Mira born?", "Paris", "Helsinki"),
            ("When was Mira born?", "1979", "1980"),
            ("What is the code?", "007", "7"),
            ("What is the code?", "R-10", "R.10"),
            ("What is the code?", "abc", "ABC"),
            ("Give the code of the speaker.", "abc", "ABC"),
            ("What is the second code?", "007", "7"),
            ("Give the first code and the second code.", "007;ABC", "7;ABC"),
            ("Give the first code and the second code.", "007;ABC", "007;abc"),
            ("Give the city and code.", "Helsinki;ABX", "Helsinki;abx"),
        ]:
            proposals = iter((before, after))
            support = iter(("CONTRADICTED", "SUPPORTED"))

            def reply(q):
                if q["role"] == "search":
                    return "A,B"
                if q["role"] == "answer":
                    return next(proposals) + " | A"
                if q["role"] == "support":
                    return next(support)
                if q["role"] == "coverage" and ";" in after:
                    return "MATCH,MATCH"

            docs = [
                "Mira was born in Helsinki in 1980. Code " + after + ".",
                "Other.",
                "Speech.",
                "Blue.",
            ]
            with patch.object(inquiry, "rank", return_value=[1]):
                _, _, v, _ = self.run_reader(dict(task=task, files=list(zip("abcd", docs))), reply)
            self.assertEqual(v["status"], "complete", (task, v["error"]))
            self.assertEqual(v["answer"].splitlines()[0], after)

    def test_too_many_fields_stops_before_answer_search(self):
        task = "Give " + ", ".join("code " + str(i) for i in range(72)) + " and the final code."
        _, _, v, seen = self.run_reader(
            dict(task=task, files=[("a", "All codes are A.")]), lambda q: None
        )
        self.assertEqual(v["status"], "paused")
        self.assertIn("144-character", v["error"])
        self.assertFalse(
            {"answer", "search", "challenge", "coverage"}.intersection(q["role"] for q in seen)
        )

    def test_impossible_review_stops_before_answer_search(self):
        n = 70
        task = "Give " + ", ".join("code " + str(i) for i in range(n - 1)) + " and the final code."
        _, _, v, seen = self.run_reader(
            dict(task=task, files=[("a", "All codes are A.")]), lambda q: None
        )
        self.assertEqual(v["status"], "paused")
        self.assertIn("Field review exceeds capacity", v["error"])
        self.assertFalse(
            {"answer", "search", "challenge", "coverage"}.intersection(q["role"] for q in seen)
        )

    def test_scripted_repair_matches_independent_radio_oracle(self):
        from myrmia.delivery import canonical, digest

        receipts = []
        infer = Model.infer

        def record(worker, slot, req):
            answer, proof = infer(worker, slot, req)
            receipts.append(digest(canonical([req, proof])))
            return answer, proof

        with patch.object(Model, "infer", record):
            reader, rid, view, seen = self.radio("unexpected; 11 minutes; extra")
        audit = prose_check.observe(
            reader, rid, view, *prose_check.inputs("ordinary/radio"), receipts
        )
        self.assertEqual(sum(audit["credited"]), 5448)
        self.assertEqual(audit["depth"], 4)
        self.assertEqual(len(audit["checks"]), 10)
        self.assertTrue(all(audit["checks"].values()), audit["checks"])

    def test_cosmetic_retry_cannot_reopen_challenge(self):
        for second in ("Helsinki", "**Helsinki**", "- Helsinki"):
            answers = iter(("Helsinki", second))
            challenges = iter(("B", "NONE"))

            def reply(q):
                if q["role"] == "search":
                    return "A,B"
                if q["role"] == "answer":
                    return next(answers) + " | A"
                if q["role"] == "challenge":
                    return next(challenges)
                if q["role"] == "resolve":
                    return "AGREES" if q["sources"] == [1] else "DIFFERENT"

            _, _, v, seen = self.run_reader(
                dict(
                    task="Where was Mira born?",
                    files=[("a", "Mira was born in Helsinki."), ("b", "Other text.")],
                ),
                reply,
            )
            self.assertEqual(v["status"], "unresolved", v["error"])
            self.assertEqual(sum(q["role"] == "answer" for q in seen), 2)
            self.assertFalse(any(q["role"] == "resolve" for q in seen))
