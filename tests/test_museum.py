"""Synthetic controller measurement tests without a native model or study data."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from benchmarks import checked_handoff, museum_chain, museum_prompts
from myrmia import Client
from myrmia.delivery import canonical
from tests.test_core_reader import Local


class Museum(unittest.TestCase):
    def setUp(self):
        # Isolate this legacy unit test from the production study launcher.
        from tests.study_fixtures import archived_functions, MUSEUM

        archived_functions(self, MUSEUM)

    def test_scratchpad_counts_are_distinct_from_node_counts(self):
        import sqlite3

        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        # Wording classification also reads the fixture's reader revision.
        db.execute("CREATE TABLE run(config TEXT)")
        db.execute("INSERT INTO run VALUES (?)", (json.dumps({"revision": 21}),))
        db.execute("CREATE TABLE ev_turns(seq INTEGER PRIMARY KEY,role,state,output,node)")
        db.executemany(
            "INSERT INTO ev_turns(role,state,output) VALUES (?,?,?)",
            [
                ("merge", "accepted", "ASK other records"),
                ("respond", "accepted", "I can't help with this."),
                ("respond", "invalid", "I can't help with this."),
                ("continue", "accepted", "NONE"),
                ("continue", "accepted", "I can help you with that."),
            ],
        )
        self.assertEqual(list(museum_chain.tree_audit(db)), ["merge"])
        stats = museum_chain.exchange_audit(db)
        self.assertEqual(stats["merge"]["requests"], 1)
        self.assertEqual(stats["respond"]["flagged"], 1)
        self.assertEqual(stats["continue"]["abstentions"], 1)
        self.assertEqual(stats["continue"]["preambles"], 1)

    def test_wording_comparison_only_changes_question(self):
        goal = "Trace the museum shipment through the records."
        head = "Task: " + goal + "\nRecord:\n"
        body = "An original containing the words museum shipment."
        q = dict(
            question=goal,
            text=head + body + "\nAnswer now.",
            begin=len(head),
            end=len(head + body),
            grammar="original",
            limit=170,
            sources=[1],
        )
        variants = dict(museum_prompts.variants(q))
        self.assertEqual(variants["original"], q)
        self.assertEqual(
            variants["neutral"]["text"],
            q["text"].replace("museum shipment", "sequence of mappings", 1),
        )
        self.assertEqual(set(variants), {"original", "neutral", "local"})
        for variant in variants.values():
            self.assertEqual(variant["text"][variant["begin"] : variant["end"]], body)
            self.assertEqual(variant["text"][variant["end"] :], "\nAnswer now.")
            for k in ("grammar", "limit", "sources"):
                self.assertEqual(variant[k], q[k])

    def test_measurement_requires_unchanged_dispatch_and_ledger(self):
        docs, goal = checked_handoff.example()
        data = dict(
            question=goal, documents={"base": [(f"{i}.txt", doc) for i, doc in enumerate(docs)]}
        )
        manifest = dict(backend={}, cpu_threads=4)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            with Client(folder / "state", max_workers=1) as client:
                reader = client.complete_reader
                reader.native_factory = Local
                with patch.object(museum_chain, "backend", return_value={}):
                    museum_chain.dispatch(reader, folder, manifest, "base", data)
            with (
                Client(folder / "state", max_workers=1) as client,
                patch.object(museum_chain, "verify_backend"),
                patch.object(museum_chain, "grade", return_value={}),
            ):

                def score():
                    return museum_chain.score(
                        client.complete_reader, folder, manifest, "base", data
                    )

                self.assertTrue(score()["passed"])
                with patch.object(museum_chain, "grade", side_effect=ValueError("Wrong path")):
                    wrong = score()
                    self.assertFalse(wrong["passed"])
                    self.assertEqual(wrong["exchanges"]["read"]["total"], 4)
                path = folder / "base-usage.json"
                record = json.loads(path.read_bytes())
                for change in (
                    {"seconds": -12},
                    {"usage": {**record["usage"], "seconds": 9.9}},
                    {"receipt": "forged"},
                ):
                    path.write_bytes(canonical(dict(record, **change)))
                    self.assertFalse(score()["passed"])
                path.write_bytes(canonical(record))
                with client.complete_reader.connection(score()["id"]) as db:
                    db.execute("""UPDATE ev_turns SET proof=json_set(proof,'$.generated',999999)
                                WHERE role='advance'""")
                result = score()
                self.assertFalse(result["passed"])
                self.assertNotIn("output_tokens", result)
                dispatch = folder / "base-dispatch.json"
                dispatch.write_bytes(canonical(dict(json.loads(dispatch.read_bytes()), started=42)))
                self.assertFalse(score()["passed"])
