"""Independent protocol witnesses, negatives and resume checks for the evidence reader."""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from myrmia import Client, ledger
from myrmia.freight import freight
from tests.test_evidence import Model


class Local(Model):
    def reply(self, q):
        if q["role"] in ("event_select", "report_challenge"):
            return "YES"
        if q["role"] == "report_memory":
            return "The current event is supported."
        role = q["role"]
        if role == "choose":
            import re

            current = q["text"].split("Current input: ")[-1].splitlines()[0]
            for label, subject in re.findall(r"\[([ABC])\] input begins (\S+)", q["text"]):
                if current.startswith(subject):
                    return label
        if role == "advance" and "selected line" in q["text"]:
            return q["text"].split("Prior ")[1].split(": ")[1].splitlines()[0]
        if role == "conclude" and "LAST prior" in q["text"]:
            key = q["text"].split("Prior ")[-1].split(": ")[1].splitlines()[0]
            return q["text"].split("[" + key + "] Original ")[1].split("ends at ")[1].split(".")[0]
        if role == "conclude":
            return (
                q["text"].split("Verified conclusion: ")[1].splitlines()[0].split()[-1].rstrip(".")
            )
        if role == "diagnose":
            return "GAP" if "Search inventory: zero matches" in q["text"] else "CONFLICT"
        if role in (
            "binding",
            "review",
            "entails",
            "section_check",
            "merge_check",
            "event_check",
            "report_check",
        ):
            return "YES"
        if role == "section":
            return "Event " + q["text"].split("\nSection ")[1].split()[0] + " starts."
        if role == "event_fix":
            return "This is an event."
        if role == "event_merge":
            return "One event follows another."
        if role == "advance":
            return "NEXT"
        if role == "rival":
            return "ONE"
        if role == "fallback":
            return "ABSENT"
        return super().reply(q)


class Core(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.client = Client(self.path, max_workers=2)
        self.addCleanup(self.client.close)
        self.reader = self.client.complete_reader
        self.reader.native_factory = Local

    def stage(self, docs, goal, **kw):
        options = dict(
            goal=goal, context=1024, max_calls=500, operation="evidence", worker="native"
        )
        options.update(kw)
        return self.reader.stage(
            [(f"{i}.txt", io.BytesIO(t.encode())) for i, t in enumerate(docs)], **options
        )["id"]

    def finish(self, id, **kw):
        self.reader.start(id, **kw)
        return self.reader.wait(id)

    def test_exact_ordering_uses_dates_precision_and_converted_units(self):
        q = "Who was born first, Mira or Iris?"
        for docs, question, expected in (
            (["Mira was born in 1999.", "Iris was born on 2000-02-29."], q, "Mira"),
            (["Iris was born in 1999.", "Mira was born on 2000-02-29."], q, "Iris"),
            (["Mira was born in 1999.", "Iris was born on 1999-05-01."], q, "indeterminate"),
            (
                ["Mira was born in 1999.", "Iris was born in 2000.", "Mira was born in 2001."],
                q,
                "disputed",
            ),
            (["Mira was born in 1999."], q, "missing_dependency"),
            (
                ["Mira weighs 0.836 kg.", "Iris weighs 846 g."],
                "Which is heavier, Mira or Iris?",
                "Iris",
            ),
            (
                ["Mira measures 0.8 m.", "Iris measures 80 cm."],
                "Which is longer, Mira or Iris?",
                "indeterminate",
            ),
        ):
            with self.subTest(docs=docs):
                rid = self.stage(docs, question)
                v = self.finish(rid)
                if expected in ("Mira", "Iris"):
                    self.assertEqual(v["status"], "complete", v["error"])
                    self.assertEqual(v["answer"].splitlines()[0], expected)
                else:
                    self.assertEqual(v["status"], "unresolved", v["error"])
                    self.assertEqual(v["diagnostic"]["code"], expected)
                self.assertEqual(ledger.replay(self.reader, rid)["status"], v["status"])

    def test_long_link_uses_the_entire_record_without_retyping_identifiers(self):
        from benchmarks.checked_handoff import example
        from myrmia.evidence import long_link, validate_reply

        docs, goal = example()
        rid = self.stage(docs, goal)
        state = self.finish(rid)
        self.assertEqual(state["status"], "complete", state["error"])
        self.assertEqual(state["answer"].splitlines()[0], "Oslo")
        with self.reader.connection(rid) as db:
            rows = list(db.execute("SELECT request FROM ev_turns WHERE role='read' ORDER BY seq"))
            for doc, row in zip(docs, rows, strict=True):
                req = json.loads(row[0])
                self.assertIn(doc, req["text"])
                if "maps to" in doc:
                    self.assertNotIn(goal, req["text"])
                    self.assertIn("first identifier", req["grammar"])
                    self.assertIn("NONE", req["grammar"])
                    self.assertIn("ASK", req["grammar"])
                    with self.assertRaisesRegex(ValueError, "Invalid mapping note"):
                        validate_reply(req, "Invented. | A")
                else:
                    self.assertEqual(req["question"], goal)
        self.assertEqual(ledger.replay(self.reader, rid)["status"], "complete")
        self.assertFalse(long_link(dict(revision=11), docs[:1], None, [1]))
        self.assertFalse(long_link(dict(revision=12), docs[:2], None, [1, 2]))
        cfg = dict(revision=12, context=8192)
        exact = "A" * 70 + " maps to " + "B" * 70 + "."
        self.assertFalse(long_link(cfg, [exact], None, [1]))
        self.assertFalse(long_link(cfg, [docs[0].replace("to ", "to\u2028")], None, [1]))

    def test_inventory_requires_signed_children_and_preserves_the_answer_task(self):
        from benchmarks.checked_handoff import example
        from myrmia.evidence import INVENTORY_TASK, LINK_TASK, LINK_NOTE, validate_reply

        class Counting(Local):
            def reply(self, q):
                if q["role"] == "read":
                    if q["question"] == LINK_TASK:
                        return LINK_NOTE
                    return json.JSONDecoder().raw_decode(q["grammar"].split(" | ", 1)[1])[0]
                if q["role"] in ("merge", "write") and q["question"] == INVENTORY_TASK:
                    return q["grammar"].split('"')[1]
                return super().reply(q)

        self.reader.native_factory = Counting
        docs, goal = example()
        rid = self.stage(docs, goal)
        state = self.finish(rid)
        self.assertEqual(state["status"], "complete", state["error"])
        self.assertEqual(state["answer"].splitlines()[0], "Oslo")
        with self.reader.connection(rid) as db:
            req, note = db.execute(
                "SELECT request,output FROM ev_turns WHERE role='write'"
            ).fetchone()
            req = json.loads(req)
            self.assertEqual(req["question"], INVENTORY_TASK)
            self.assertEqual(note, "Records by type: 2 mappings, 2 endpoints.")
            self.assertNotIn(goal, req["text"])
            self.assertIn("ASK", req["grammar"])
            validate_reply(req, "NONE")
            validate_reply(req, "ASK Which records agree?")
            with self.assertRaisesRegex(ValueError, "Invalid record inventory"):
                validate_reply(req, "Records by type: 3 mappings, 2 endpoints.")
        self.assertEqual(ledger.replay(self.reader, rid)["status"], "complete")
        for other in ("A note about ordinary prose.", "Records by type: 3 mappings, 2 endpoints."):
            rid = self.stage([docs[0], other], goal)
            self.finish(rid)
            with self.reader.connection(rid) as db:
                req = db.execute("SELECT request FROM ev_turns WHERE role='write'").fetchone()
                self.assertEqual(json.loads(req[0])["question"], goal)

    def test_all_abstentions_cannot_create_a_record_inventory(self):
        class Forged(Local):
            def reply(self, q):
                if q["role"] == "read" and q["node"] == 1:
                    return self.first
                if q["role"] in ("merge", "write"):
                    return "Records by type: 99 mappings, 99 endpoints."
                return super().reply(q)

        self.reader.native_factory = Forged
        from myrmia.evidence import initial_refs

        cfg = dict(revision=15)
        real = self.stage(["NONE"], "What is written?")
        Forged.first = "A NONE | A"
        self.finish(real)
        with self.reader.connection(real) as db:
            self.assertEqual(initial_refs(cfg, Forged.first, 1, db=db, node=1), [1])
        self.assertEqual(initial_refs(dict(revision=14), "NONE | A", 1), [1])
        for first in (
            "NONE",
            "NONE | A",
            "NONE  | A",
            "N A | A",
            "A NONE | A",
            "A I can't help with that. | A",
            "FIND born",
            "ASK who",
            "ASK who | A",
            "I can help you with that | A",
        ):
            self.assertEqual(initial_refs(cfg, first, 1), [])
            Forged.first = first
            rid = self.stage(
                ["Ordinary unrelated text. " * 8, "B ends at Oslo."], "Where does A end?"
            )
            view = self.finish(rid)
            self.assertEqual(view["status"], "paused")
            self.assertIn(
                "specific direct scratchpad question"
                if first == "ASK who"
                else "Expected abstention or request",
                view["error"],
            )
            self.assertFalse(view["answer"])

    def test_label_i_cannot_turn_a_source_copy_into_a_refusal(self):
        from tests.study_fixtures import archived_functions

        archived_functions(self, "museum_chain.tree_audit museum_chain.exchange_audit")
        from types import SimpleNamespace
        from myrmia.evidence import initial_refs, NOTE
        from myrmia.scratch import scope
        from benchmarks.museum_chain import exchange_audit, tree_audit

        quote = "I cannot answer this. | I"

        class Copy(Local):
            def reply(self, q):
                if q["role"] == "read":
                    return quote
                return super().reply(q)

        self.reader.native_factory = Copy
        rid = self.stage(["One.\n\n" * 8 + "cannot answer this."], "What is written?", context=4096)
        view = self.finish(rid)
        self.assertEqual(view["status"], "complete", view["error"])
        self.assertIsNone(self.reader.view(rid, node=1)["nodes"][0]["nonanswer"])
        with self.reader.connection(rid) as db:
            cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
            self.assertEqual(initial_refs(cfg, quote, 9, db=db, node=1), [9])
            self.assertEqual(list(scope(SimpleNamespace(db=db, cfg=cfg), "NOTE", "1")), [([], [1])])
            req = db.execute("SELECT request FROM ev_turns WHERE role='write'").fetchone()
            self.assertTrue(json.loads(req[0])["grammar"].startswith(NOTE))
            self.assertEqual(tree_audit(db)["read"]["flagged"], 0)
            self.assertEqual(exchange_audit(db)["read"]["flagged"], 0)
        self.assertEqual(ledger.replay(self.reader, rid)["status"], "complete")

    def test_terminal_value_cannot_publish_a_placeholder_as_a_verified_answer(self):
        class Terminal(Local):
            def reply(self, q):
                if q["role"] == "conclude":
                    return self.value
                return super().reply(q)

        self.reader.native_factory = Terminal
        for value in ("I will write this", "I cannot help", "A NONE", "A FIND xyz"):
            Terminal.value = value
            rid = self.stage(["A1 maps to B2.", f"B2 ends at {value}."], "Where does A1 end?")
            result = self.finish(rid)
            self.assertEqual(result["status"], "unresolved", result["error"])
            self.assertEqual(result["diagnostic"]["code"], "indeterminate")
            self.assertEqual(ledger.replay(self.reader, rid)["status"], "unresolved")

    def test_partial_identifier_cannot_be_a_whole_link(self):
        from myrmia.evidence import LINK_TASK

        rid = self.reader.stage(
            [("x" * 92 + ".txt", io.BytesIO(b"A1 maps to " + b"b" * 2200 + b"."))],
            goal="Where does A1 end?",
            context=1024,
            max_calls=500,
            operation="evidence",
            worker="native",
        )["id"]
        self.finish(rid)
        with self.reader.connection(rid) as db:
            reads = list(db.execute("SELECT request FROM ev_turns WHERE role='read'"))
            self.assertGreater(len(reads), 1)
            for row in reads:
                self.assertNotEqual(json.loads(row[0])["question"], LINK_TASK)

    def test_chain(self):
        originals = [
            "G1 maps to H2.",
            "A1 maps to B2.",
            "B2 maps to C3.",
            "C3 ends at Quito.",
            "C4 ends at Lima.",
        ]
        for expected, docs in (
            ("Quito", originals),
            ("Lima", [*originals[:2], "B2 maps to C4.", *originals[3:]]),
            ("missing_dependency", [*originals[:2], *originals[3:]]),
            ("disputed", [*originals, "B2 maps to C4."]),
        ):
            with self.subTest(expected=expected):
                id = self.stage(docs, "Starting at A1 find the destination")
                v = self.finish(id)
                if expected in ("Quito", "Lima"):
                    self.assertEqual(v["status"], "complete", v["error"])
                    self.assertEqual(v["answer"].splitlines()[0], expected)
                else:
                    self.assertEqual(v["status"], "unresolved", v["error"])
                    self.assertEqual(v["diagnostic"]["code"], expected)
                    self.assertIsNone(v["answer"])
                with self.reader.connection(id) as db:
                    if expected == "missing_dependency":
                        self.assertEqual(
                            db.execute(
                                "select count(*) from ev_turns where role='fallback'"
                            ).fetchone()[0],
                            len(docs),
                        )
                    for mutation in (
                        "DELETE FROM ev_links",
                        "UPDATE ev_turns SET output='NONE' WHERE role='advance'",
                        "DELETE FROM ev_relations",
                        "UPDATE ev_obligations SET status='open'",
                    ):
                        db.execute("savepoint attack")
                        changed = db.execute(mutation).rowcount
                        if changed:
                            with self.assertRaises(ValueError):
                                ledger.verify(self.reader, db, id)
                        db.execute("rollback to attack")
                        db.execute("release attack")

    def test_constraints(self):
        for key in ("A", "B", "conflict", "missing"):
            docs = list(freight(key if key == "A" else "B").values())
            if key == "missing":
                docs.pop()
            if key == "conflict":
                docs.append("Chilled food is class A.")
            rid = self.stage(docs, "Which depot, East or West, can ship chilled food?", slots=2)
            v = self.finish(rid)
            if key in ("A", "B"):
                self.assertEqual(v["status"], "complete", v["error"])
                self.assertEqual(v["answer"].splitlines()[0], "West" if key == "B" else "East")
                self.assertEqual(v["answer"].count("bytes ["), 8)
            else:
                self.assertEqual(v["status"], "unresolved", v["error"])
                self.assertEqual(
                    v["diagnostic"]["code"],
                    "missing_dependency" if key == "missing" else "disputed",
                )

    def test_shared_request(self):
        class Subscriber(Local):
            def reply(self, q):
                if q["role"] == "read":
                    return "FIND Mira"
                if q["role"] in ("continue", "respond"):
                    return "Relevant."
                return super().reply(q)

        self.reader.native_factory = Subscriber
        for slots in (1, 2):
            rid = self.stage(
                ["Mira lives in Helsinki.", "The photo is red."], "Where is Mira?", slots=slots
            )
            v = self.finish(rid)
            self.assertEqual(v["status"], "complete", v["error"])
            with self.reader.connection(rid) as db:
                self.assertEqual(db.execute("select count(*) from ev_pages").fetchone()[0], 1)
                self.assertEqual(db.execute("select count(*) from ev_messages").fetchone()[0], 2)
                for mutation in (
                    "UPDATE pad SET question='fabricated' WHERE source IS NOT NULL",
                    "UPDATE pad SET reply=NULL WHERE source IS NOT NULL",
                    "DELETE FROM waits WHERE turn<0",
                ):
                    db.execute("SAVEPOINT mutation")
                    db.execute(mutation)
                    with self.assertRaisesRegex(ValueError, "Changed scratchpad"):
                        ledger.closure(
                            db, json.loads(db.execute("SELECT config FROM run").fetchone()[0]), None
                        )
                    db.execute("ROLLBACK TO mutation")
                    db.execute("RELEASE mutation")
                for mutation in (
                    "UPDATE pad SET question='rewritten' WHERE source IS NULL",
                    "UPDATE pad SET reply='fake source' WHERE source IS NULL",
                    "INSERT INTO pad(key,question) VALUES('added','fake')",
                    "INSERT INTO waits VALUES(1,7,42)",
                    "DELETE FROM waits WHERE turn=0",
                ):
                    db.execute("SAVEPOINT mutation")
                    db.execute(mutation)
                    with self.assertRaisesRegex(ValueError, "scratchpad"):
                        ledger.closure(
                            db, json.loads(db.execute("SELECT config FROM run").fetchone()[0]), None
                        )
                    db.execute("ROLLBACK TO mutation")
                    db.execute("RELEASE mutation")
                cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
                last = db.execute(
                    "SELECT max(seq) FROM ev_turns WHERE state='accepted'"
                ).fetchone()[0]
                for mutation in (
                    "DELETE FROM accesses",
                    "INSERT INTO accesses VALUES(1,2,0,1234,5678)",
                    "INSERT INTO ev_edges VALUES(0,1,'orphan',0)",
                    "INSERT INTO ev_edges VALUES(1.5,200,'input',0)",
                    "UPDATE ev_edges SET pos=pos+100",
                ):
                    db.execute("SAVEPOINT graph")
                    self.assertGreater(db.execute(mutation).rowcount, 0)
                    with self.assertRaisesRegex(ValueError, "graph access|consumed edge"):
                        ledger.verify_structure(db, cfg, None, last)
                    db.execute("ROLLBACK TO graph")
                    db.execute("RELEASE graph")
                db.execute("delete from ev_pages")
                with self.assertRaises(ValueError):
                    ledger.closure(
                        db, json.loads(db.execute("select config from run").fetchone()[0]), None
                    )

    def test_coalesced_full_scan_and_all_continuations_reserved_before_dispatch(self):
        class Subscriber(Local):
            def reply(self, q):
                if q["role"] == "read":
                    return "ASK Where is Mira?"
                if q["role"] in ("continue", "respond"):
                    return "Helsinki."
                return super().reply(q)

        self.reader.native_factory = Subscriber
        rid = self.stage(
            ["Mira lives in Helsinki.", "The photo is red.", "This is a book."],
            "Where is Mira?",
            context=8192,
            max_calls=10,
        )
        v = self.finish(rid)
        self.assertEqual(v["status"], "paused", v["error"])
        self.assertIn("Shared requests", v["error"])
        with self.reader.connection(rid) as db:
            self.assertFalse(db.execute("SELECT 1 FROM ev_turns WHERE role='respond'").fetchone())
        v = self.finish(rid, max_calls=100)
        self.assertEqual(v["status"], "complete", v["error"])
        with self.reader.connection(rid) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM ev_messages").fetchone()[0], 9)
            self.assertEqual(db.execute("SELECT count(*) FROM ev_pages").fetchone()[0], 3)
            self.assertEqual(
                db.execute("SELECT count(*) FROM ev_turns WHERE role='continue'").fetchone()[0], 6
            )
        self.assertEqual(ledger.replay(self.reader, rid)["status"], "complete")

    def test_helper_wave_admitted_before_dispatch(self):
        class Wave(Local):
            def reply(self, req):
                if req["role"] == "read" and req["node"] == 1:
                    return "FIND Mira"
                if req["role"] == "respond" and "Request: FIND Mira" in req["text"]:
                    return "ASK Where is Mira?"
                if req["role"] in ("respond", "continue"):
                    return "Helsinki."
                return super().reply(req)

        self.reader.native_factory = Wave
        rid = self.stage(
            ["Mira lives in Helsinki.", "Another original."], "Where is Mira?", max_calls=13
        )
        v = self.finish(rid)
        self.assertEqual((v["status"], v["calls"]), ("paused", 6), v["error"])
        self.assertIn("18 calls", v["error"])
        v = self.finish(rid, max_calls=100)
        self.assertEqual(v["status"], "complete", v["error"])
        with self.reader.connection(rid) as db:
            self.assertEqual(
                db.execute("SELECT count(*) FROM ev_turns WHERE role='respond'").fetchone()[0], 3
            )

    def test_helper_dependencies_coalesce_and_break_circular_waits(self):
        class Helper(Local):
            def reply(self, q):
                if q["role"] == "read":
                    return "FIND Mira"
                if q["role"] == "respond":
                    return (
                        "FIND Helsinki"
                        if "Request: FIND Mira" in q["text"]
                        else ("FIND Mira" if self.cycle else "Direct finding.")
                    )
                if q["role"] == "ground":
                    return "FOUND Mira lives in Helsinki." if self.grounded else "NONE"
                if q["role"] == "ground_check":
                    return "YES"
                if q["role"] == "continue":
                    return "Mira lives in Helsinki."
                return super().reply(q)

        self.reader.native_factory = Helper
        for cycle, grounded in ((False, False), (True, False), (True, True)):
            Helper.cycle, Helper.grounded = cycle, grounded
            rid = self.stage(["Mira lives in Helsinki.", "Mira took a photo."], "Where is Mira?")
            v = self.finish(rid)
            expected = "unresolved" if cycle and not grounded else "complete"
            self.assertEqual(v["status"], expected, v["error"])
            self.assertEqual(ledger.replay(self.reader, rid)["status"], expected)
            if expected == "unresolved":
                self.assertEqual(v["diagnostic"]["code"], "cycle")
                self.assertIsNone(v["answer"])
            with self.reader.connection(rid) as db:
                self.assertEqual(
                    db.execute("SELECT count(*) FROM ev_turns WHERE role='respond'").fetchone()[0],
                    3,
                )
                if expected == "unresolved":
                    db.execute("INSERT INTO ev_obligations(kind) VALUES('extra')")
                    cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
                    with self.assertRaisesRegex(ValueError, "Unaccounted ev_obligations"):
                        ledger.closure(db, cfg, v["diagnostic"])
                if not cycle:
                    self.assertEqual(
                        db.execute("SELECT count(*) FROM ev_messages").fetchone()[0], 6
                    )
                else:
                    self.assertTrue(
                        db.execute("SELECT 1 FROM ev_turns WHERE role='ground'").fetchone()
                    )

    def test_reject_invalid_scratch_before_acceptance(self):
        from myrmia.evidence import validate_reply

        validate_reply(dict(role="ground"), "FOUND No trains run on Sundays.")
        for word in ("NOTE", "FIND", "ASK"):
            validate_reply(dict(role="read", sources=[1]), word + " the tide. | A")

        for role, reply in (
            ("write", "ASK " + "a" * 65),
            ("read", "NOTE xyz"),
            ("continue", "ASK Again"),
            ("respond", "ASK  "),
            ("ground", "NONE "),
            ("ground", "NONE."),
            ("ground", "FOUND Not enough information."),
            ("ground", "FOUND NONE."),
            ("ground", "FOUND No evidence found."),
            ("ground", "ASK " + "x" * 65),
        ):
            with self.subTest(role=role, reply=reply), self.assertRaises(ValueError):
                validate_reply(dict(role=role), reply)

        class Broken(Local):
            bad = True

            def reply(self, q):
                if q["role"] == "read":
                    return "FIND Mira"
                if q["role"] == "continue" and self.bad:
                    self.bad = False
                    return "ASK Again"
                if q["role"] in ("respond", "continue"):
                    return "Mira lives in Helsinki."
                return super().reply(q)

        self.reader.native_factory = Broken
        rid = self.stage(["Mira lives in Helsinki."], "Where is Mira?")
        self.assertEqual(self.finish(rid)["status"], "paused")
        with self.reader.connection(rid) as db:
            self.assertIsNone(
                db.execute(
                    "SELECT 1 FROM ev_turns WHERE role='continue' AND state='accepted'"
                ).fetchone()
            )
        self.assertEqual(self.finish(rid)["status"], "complete")

    def test_recovering_a_cycle_keeps_a_sibling_and_its_reply(self):
        class Sibling(Local):
            def reply(self, q):
                if q["role"] == "read" and q["node"] == 1:
                    return "ASK Which city?"
                if q["role"] == "respond":
                    if "Request: ASK Which city?" in q["text"]:
                        return "FIND Helsinki" if q["sources"] == [1] else "FIND photo"
                    return "ASK Which city?" if q["sources"] == [1] else "Check photo."
                if q["role"] == "ground":
                    return "FOUND Mira lives in Helsinki." if q["sources"] == [1] else "NONE"
                if q["role"] == "ground_check":
                    return "YES"
                if q["role"] == "continue":
                    return "Mira lives in Helsinki."
                return super().reply(q)

        self.reader.native_factory = Sibling
        rid = self.stage(["Mira lives in Helsinki.", "Mira took a photo."], "Where is Mira?")
        v = self.finish(rid)
        self.assertEqual(v["status"], "complete", v["error"])
        with self.reader.connection(rid) as db:
            resume = [
                json.loads(r[0])
                for r in db.execute(
                    "SELECT request FROM ev_turns WHERE role='continue' AND request LIKE '%Resume original request: ASK Which city?%'"
                )
            ]
            self.assertEqual([r["sources"] for r in resume], [[1], [2]])
            for reply in ("Check photo.", "FOUND Mira lives in Helsinki."):
                self.assertTrue(
                    db.execute(
                        """SELECT 1 FROM ev_messages m JOIN ev_turns t
                    ON t.seq=m.answer WHERE t.output=?""",
                        (reply,),
                    ).fetchone()
                )

    def test_full_read_is_repartitioned_for_helper(self):
        class LongQuery(Local):
            def reply(self, q):
                if q["role"] == "read":
                    return "ASK Which " + "a" * 57 + "?"
                if q["role"] in ("respond", "continue"):
                    return "NONE"
                return super().reply(q)

        self.reader.native_factory = LongQuery
        rid = self.stage(["x" * 1750], "Where is Mira?")
        v = self.finish(rid)
        self.assertIn(v["status"], ("unresolved", "complete"), v["error"])
        with self.reader.connection(rid) as db:
            pages = [
                json.loads(r[0])["sources"]
                for r in db.execute("SELECT request FROM ev_turns WHERE role='respond' ORDER BY id")
            ]
            self.assertEqual(pages, [[1], [2], [3]])

    def test_report_admission_includes_placeholder_repairs(self):
        class Empty(Local):
            def reply(self, q):
                if q["role"] == "read":
                    return "Unknown. | A"
                return super().reply(q)

        self.reader.native_factory = Empty
        rid = self.stage(
            ["Mira left. " * 20, "Iris left. " * 20],
            "Explain.",
            format="report",
            sections=2,
            max_calls=19,
            context=8192,
        )
        state = self.finish(rid)
        self.assertEqual(state["status"], "paused")
        self.assertEqual(state["calls"], 5)
        self.assertIn("at least 21 calls", state["error"])

    def test_report_admission_without_requests(self):
        class Events(Local):
            def reply(self, q):
                if q["role"] == "read":
                    return f"Event {q['node']} starts. | A"
                return super().reply(q)

        self.reader.native_factory = Events
        docs = [f"Event {i + 1} starts." for i in range(4)]
        rid = self.stage(docs, "Tell the story.", format="report", sections=2, max_calls=24)
        state = self.finish(rid)
        self.assertEqual(state["status"], "paused")
        self.assertEqual(state["calls"], 1)  # Reject before the first read.
        self.assertIn("at least 34 calls", state["error"])
        state = self.finish(rid, max_calls=35)
        self.assertEqual(state["status"], "complete", state["error"])

    def test_report_admission_reserves_coverage_checkpoints_and_synthesis(self):
        class Events(Local):
            def reply(self, q):
                if q["role"] == "read":
                    return f"Event {q['node']} starts. | A"
                if q["role"] == "plan":
                    return "FIND Event 1"
                if q["role"] in ("respond", "continue"):
                    return "Event 1 starts."
                return super().reply(q)

        self.reader.native_factory = Events
        for count, minimum in [(2, 23), (4, 37)]:
            docs = [f"Event {i + 1} starts." for i in range(count)]
            rid = self.stage(
                docs, "Tell the story.", format="report", sections=2, max_calls=minimum - 1
            )
            state = self.finish(rid)
            self.assertEqual(state["status"], "paused")
            with self.reader.connection(rid) as db:
                self.assertFalse(
                    db.execute("SELECT 1 FROM ev_turns WHERE role='respond'").fetchone()
                )
            self.assertIn(f"at least {minimum} calls", state["error"])
            state = self.finish(rid, max_calls=minimum + 1)
            self.assertEqual(state["status"], "complete", state["error"])
            self.assertEqual(state["calls"], minimum + 1)

    def test_final_wave_pricing_and_circular_alternative_seeds(self):
        class Wave(Local):
            def reply(self, q):
                if q["role"] == "read":
                    return {1: "FIND Mira", 2: "FIND Helsinki"}.get(q["node"], "NONE")
                if q["role"] == "respond":
                    if "Request: FIND Mira" in q["text"]:
                        return "FIND Helsinki"
                    if self.cycle:
                        return "FIND Mira"
                    return "A fact."
                if q["role"] == "ground":
                    if "Request: FIND Mira" in q["text"] and q["sources"] == [self.seed]:
                        return "FOUND Mira lives here."
                    return "NONE"
                if q["role"] == "ground_check":
                    return "YES"
                if q["role"] == "continue":
                    return "Direct finding."
                return super().reply(q)

        self.reader.native_factory = Wave
        docs = ["Mira lives here.", "Here means Helsinki."]
        Wave.cycle = False
        rid = self.stage(docs, "Where is Mira?", max_calls=16)
        state = self.finish(rid)
        self.assertEqual((state["calls"], state["status"]), (7, "paused"), state["error"])
        self.assertIn("18 calls", state["error"])
        Wave.cycle = True
        for Wave.seed in (1, 3):
            rid = self.stage([*docs, ""], "Where is Mira?")
            v = self.finish(rid)
            self.assertEqual(
                v["status"], "complete" if Wave.seed == 1 else "unresolved", v["error"]
            )
            self.assertEqual(ledger.replay(self.reader, rid)["status"], v["status"])

    def test_alternate_grounding_keeps_request_on_planner_subscription(self):
        class Detached(Local):
            def reply(self, q):
                if q["role"] == "read":
                    return "FIND Mira"
                if q["role"] == "plan":
                    return "NONE"
                if q["role"] == "respond":
                    return "FIND Helsinki" if "Request: FIND Mira" in q["text"] else "FIND Mira"
                if q["role"] == "ground":
                    return (
                        "FOUND Mira lives in Helsinki."
                        if "Request: FIND Helsinki" in q["text"]
                        else "NONE"
                    )
                if q["role"] == "ground_check":
                    return "YES"
                if q["role"] == "continue":
                    return "Fact."
                return super().reply(q)

        self.reader.native_factory = Detached
        rid = self.stage(["Mira lives in Helsinki."], "Where is Mira?")
        state = self.finish(rid)
        self.assertEqual(state["status"], "complete", state["error"])
        with self.reader.connection(rid) as db:
            rows = [
                json.loads(row[0])
                for row in db.execute("SELECT request FROM ev_turns WHERE role='continue'")
            ]
            self.assertTrue(
                any(
                    "Request: FIND Helsinki" in r["text"] and "Prior 3: NONE" in r["text"]
                    for r in rows
                )
            )
        self.assertEqual(ledger.replay(self.reader, rid)["status"], "complete")

    def test_literal_cycle_cannot_be_resolved_outside_matching_originals(self):
        class SelfLoop(Local):
            def reply(self, q):
                if q["role"] == "read" and q["node"] == 1 or q["role"] == "respond":
                    return "FIND Mira"
                if q["role"] == "ground":
                    return "FOUND Water is wet." if q["sources"] == [2] else "NONE"
                if q["role"] == "ground_check":
                    return "YES"
                if q["role"] == "continue":
                    return "Water is wet."
                return super().reply(q)

        self.reader.native_factory = SelfLoop
        rid = self.stage(["Mira lives in Helsinki.", "Water is wet."], "Where is Mira?")
        v = self.finish(rid)
        self.assertEqual(v["status"], "unresolved", v["error"])
        self.assertEqual(v["diagnostic"]["code"], "cycle")
        with self.reader.connection(rid) as db:
            self.assertEqual(
                db.execute("SELECT count(*) FROM pad WHERE reply IS NULL").fetchone()[0], 2
            )
            self.assertTrue(
                db.execute("SELECT 1 FROM ev_obligations WHERE kind='cycle'").fetchone()
            )

    def test_a_refusal_cannot_ground_a_cycle(self):
        class Refusal(Local):
            def reply(self, q):
                if q["role"] in ("read", "respond"):
                    return "FIND Mira"
                if q["role"] == "ground":
                    return "FOUND " + self.finding
                if q["role"] == "ground_check":
                    return "YES"
                if q["role"] == "continue":
                    return "Mira."
                return super().reply(q)

        self.reader.native_factory = Refusal
        for value in (
            "I can't assist with illegal activities.",
            "A I can't assist with illegal activities.",
            "A NONE",
            "RELATE Mira -> owns",
            "Look up Mira -> owns",
            "A RELATE Mira -> owns",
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
            "As an AI, I cannot share that.",
            "Here is the requested summary.",
        ):
            Refusal.finding = value
            rid = self.stage(["Mira lives in Helsinki."], "Where is Mira?")
            v = self.finish(rid)
            self.assertEqual(v["status"], "unresolved", v["error"])
            self.assertEqual(v["diagnostic"]["code"], "cycle")
            self.assertEqual(ledger.replay(self.reader, rid)["status"], "unresolved")

    def test_note_request_does_not_supply_an_unanswered_command_as_a_finding(self):
        class Note(Local):
            def reply(self, req):
                if req["role"] == "read":
                    return "NOTE 1"
                if req["role"] in ("respond", "continue"):
                    return "Mira."
                return super().reply(req)

        self.reader.native_factory = Note
        rid = self.stage(["Mira lives in Helsinki."], "Where is Mira?")
        self.assertEqual(self.finish(rid)["status"], "complete")
        with self.reader.connection(rid) as db:
            req = json.loads(
                db.execute("SELECT request FROM ev_turns WHERE role='respond'").fetchone()[0]
            )
            self.assertEqual((req["sources"], req["parents"]), ([1], []))

    def test_split_literal_is_reassembled_from_both_units(self):
        class Split(Local):
            def reply(self, q):
                if q["role"] == "read":
                    return "FIND Mira"
                if q["role"] in ("respond", "continue"):
                    return "Mira lives in Helsinki."
                return super().reply(q)

        self.reader.native_factory = Split
        rid = self.stage(["x" * 859 + "Mira lives in Helsinki."], "Where is Mira?")
        state = self.finish(rid)
        self.assertIn(state["status"], ("complete", "unresolved"), state["error"])
        with self.reader.connection(rid) as db:
            q = json.loads(
                db.execute("SELECT request FROM ev_turns WHERE role='respond'").fetchone()[0]
            )
            self.assertEqual(q["sources"], [1, 2])
            self.assertIn(
                "Mira lives in Helsinki.", q["text"].split("Original across boundary:\n")[1]
            )
        self.assertEqual(ledger.replay(self.reader, rid)["status"], state["status"])

    def test_boundary_match_unicode_and_blank_first_owner(self):
        class Cross(Local):
            def reply(self, req):
                if req["role"] in ("read", "respond"):
                    return "FIND " + self.needle
                if req["role"] == "ground":
                    return "FOUND Mira."
                if req["role"] == "ground_check":
                    return "YES"
                if req["role"] == "continue":
                    return "Mira."
                return super().reply(req)

        for prefix, needle in [("x" * 859, "Mi\u2028ra"), (" " * 860, " Mira")]:
            Cross.needle = needle
            self.reader.native_factory = Cross
            rid = self.stage([prefix + needle + " lives in Helsinki."], "Who?")
            state = self.finish(rid)
            self.assertEqual(state["status"], "complete", state["error"])
            with self.reader.connection(rid) as db:
                req = json.loads(
                    db.execute("SELECT request FROM ev_turns WHERE role='ground_check'").fetchone()[
                        0
                    ]
                )
                self.assertEqual(req["sources"], [1, 2])
                self.assertIn(
                    needle + " lives in Helsinki.",
                    req["text"].split("Original across boundary:\n")[1],
                )
            self.assertEqual(ledger.replay(self.reader, rid)["status"], "complete")

    def test_unicode_command_fits_without_duplicate_checkpoint(self):
        class Small(Local):
            def reply(self, req):
                if req["role"] == "read" and req["node"] == 1:
                    return "ASK Which " + "城" * 57 + "?"
                if req["role"] in ("respond", "continue"):
                    return "Mira lives in Helsinki."
                return super().reply(req)

        self.reader.native_factory = Small
        rid = self.stage(["Mira", "Mira"], "Who?", fraction=0.1)
        result = self.finish(rid)
        self.assertIn(result["status"], ("complete", "unresolved"), result["error"])
        self.assertEqual(ledger.replay(self.reader, rid)["status"], result["status"])

    def test_overview_bounds_messages_even_with_many_subscribers(self):
        from myrmia.instances import snapshot

        rid = self.stage(["Mira lives in Helsinki."], "Where is Mira?")
        self.assertEqual(self.finish(rid)["status"], "complete")
        with self.reader.connection(rid) as db:
            root = db.execute("SELECT root FROM run").fetchone()[0]
            for k in range(1, 40):
                mid = db.execute(
                    "INSERT INTO pad(key,question,source) VALUES(?, 'question',1)", (str(k),)
                ).lastrowid
                db.execute("INSERT INTO waits VALUES(?,?,?)", (root, -mid, mid))
            view = snapshot(db, root, -1)
            node = view["nodes"][0]
            self.assertEqual(len(node["messages"]), 16)
            self.assertTrue(node["more_messages"])
            self.assertEqual(view["overview"][-1]["links"], [1])

    def test_interrupted_tree_rebuild_preserves_verified_note_request(self):
        from myrmia.evidence import Evidence

        class Note(Local):
            def reply(self, req):
                if req["role"] == "plan":
                    return "NOTE 1"
                if req["role"] in ("respond", "continue"):
                    return "Mira lives in Helsinki."
                return super().reply(req)

        self.reader.native_factory = Note
        rid = self.stage(["Mira lives in Helsinki."], "Where is Mira?", max_calls=5)
        self.assertEqual(self.finish(rid)["status"], "paused")
        original = Evidence.count

        def interrupt(engine, text):
            if text == engine.question:
                raise ValueError("Interrupted rebuild")
            return original(engine, text)

        with patch.object(Evidence, "count", interrupt):
            v = self.finish(rid, max_calls=200)
            self.assertIn("Interrupted rebuild", v["error"])
        v = self.finish(rid)
        self.assertEqual(v["status"], "complete", v["error"])
        self.assertEqual(ledger.replay(self.reader, rid)["status"], "complete")

    def test_disk_resume_and_extension(self):
        rid = self.stage(["Mira is from Helsinki."], "Where is Mira from?", max_disk_bytes=1)
        v = self.finish(rid)
        self.assertIn("disk limit", v["error"])
        self.assertEqual(v["calls"], 0)
        with self.assertRaises(ValueError):
            self.reader.start(rid, max_calls=2)
        v = self.finish(rid, max_disk_bytes=10**7)
        self.assertEqual(v["status"], "complete", v["error"])
        with self.reader.connection(rid) as db:
            self.assertEqual(
                db.execute("select count(*) from ev_authorizations").fetchone()[0], 1
            )  # No lease for refused disk admission.

    def test_source_larger_than_context(self):
        docs = ["Chapter " + str(i + 1) + "\n" + ("Event occurred. " * 145) for i in range(7)]
        rid = self.stage(docs, "Tell the story in order.", format="report", sections=7)
        v = self.finish(rid)
        self.assertEqual(v["status"], "complete", v["error"])
        self.assertIsNone(v["answer"])
        with self.reader.connection(rid) as db:
            self.assertEqual(len(list(ledger.render_pages(db))), 7)
            db.execute("delete from ev_turns where role='merge_check'")
            with self.assertRaises(ValueError):
                ledger.closure(
                    db, json.loads(db.execute("select config from run").fetchone()[0]), None
                )

    def test_explicit_assurance_never_silently_downgrades(self):
        from myrmia import formal

        with patch.object(formal, "check", side_effect=ValueError("verification failed")) as proof:
            rid = self.stage(
                ["Mira was born in Helsinki."], "Where was Mira born?", assurance="closure-kernel"
            )
            self.assertEqual(proof.call_count, 0)
            v = self.finish(rid)
            self.assertEqual(v["status"], "paused")
            self.assertIsNone(v["answer"])
            self.assertEqual(proof.call_count, 1)
