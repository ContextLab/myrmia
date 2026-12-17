"""Offline adversarial evidence protocol and on-demand installation tests."""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from myrmia import Client, ledger, native_worker
from myrmia.delivery import canonical, digest
from myrmia.evidence import initial_refs, parse


class Model:
    """Scripted judgments. Only the test controller knows this ephemeral key."""

    def __init__(self, ctx, width, key):
        self.key = key
        self.ctx = ctx
        self.identity = "fixture"
        self.epoch = "fixture"
        self.closed = False

    def encode(self, text):
        return list(text.encode()[::3])

    def prepare(self, text, limit):
        tokens = self.encode(text)
        if len(tokens) + limit + 8 > self.ctx:
            raise ValueError("Overflow")
        return tokens

    def close(self):
        self.closed = True

    def infer(self, slot, req):
        answer = self.reply(req)
        ids = self.prepare(req["text"], req["limit"])
        proof = dict(
            backend=self.identity,
            slot=slot,
            request=digest(canonical(req)),
            output=digest(answer.encode()),
            observed=digest(canonical(ids)),
            submitted=digest(canonical(ids)),
            prefill=len(ids),
            tokens=ids,
            generated=2,
            epoch="fixture",
        )
        proof["mac"] = ledger.tag(self.key, proof)
        return answer, proof

    def reply(self, q):
        return dict(
            probe="OK",
            plan="NONE",
            pair="CONFLICT",
            material="REQUIRED",
            read="NONE",
            merge="NONE",
            write="NONE",
            search="NONE",
            outline="Ownership?|City?",
            answer="Helsinki | A,B" if len(q["sources"]) >= 2 else "Helsinki | A",
            derive="Mira was born in Helsinki | A",
            support="SUPPORTED",
            inference="SUPPORTED",
            coverage="MATCH" if "field ::=" in q.get("grammar", "") else "YES",
            challenge="NONE",
            compare="YES" if q["grammar"].startswith('root ::= "NO"') else "INCOMPATIBLE",
        )[q["role"]]


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.open()

    def open(self):
        self.client = Client(self.path, max_workers=2)
        self.addCleanup(self.client.close)
        self.r = self.client.complete_reader
        self.r.native_factory = Model

    def stage(self, docs=None, **kw):
        cfg = dict(
            goal="Where was the photograph owner Mira born?",
            context=1024,
            worker="native",
            operation="evidence",
            max_calls=100,
        )
        cfg.update(kw)
        docs = docs or ["Mira owns the photograph.\r\n", "Mira was born in Helsinki."]
        return self.r.stage([("same.txt", io.BytesIO(text.encode())) for text in docs], **cfg)["id"]

    def finish(self, rid, **kw):
        self.r.start(rid, **kw)
        return self.r.wait(rid)

    def test_on_demand_and_formal_refusal(self):
        del self.r.native_factory
        with (
            patch.object(native_worker, "weights", side_effect=ValueError("offline")) as download,
            patch.object(native_worker, "provision") as install,
        ):
            rid = self.stage()
            self.r.view(rid)
            self.r.list()
            with self.assertRaisesRegex(ValueError, "Formal"):
                self.stage(assurance="lean")
            download.assert_not_called()
            install.assert_not_called()
            v = self.finish(rid)
            self.assertEqual((v["status"], v["calls"], v["answer"]), ("paused", 0, None))
            download.assert_called_once()
            install.assert_not_called()

    def test_duplicate_unicode_empty_full_tree_and_restart(self):
        for slots in (1, 2):
            docs = (
                ["Mira owns the photograph.  \r\n", "Mira was born in Helsinki."]
                + ["Å🙂   .\t"] * 5
                + [""]
            )
            rid = self.stage(docs, slots=slots)
            v = self.finish(rid)
            self.assertEqual(v["status"], "complete", v["error"])
            self.assertEqual(v["covered"], len(docs))
            self.assertTrue(v["answer"].startswith("Helsinki\n\nSources\n"))
            self.assertIn("2. same.txt", v["answer"])
            with self.r.connection(rid) as db:
                self.assertGreaterEqual(db.execute("SELECT max(level) FROM nodes").fetchone()[0], 3)
            t = self.r.trace(rid)["turns"]
            self.assertEqual(
                [u["text"] for r in t if r["role"] == "read" for u in r["evidence"]], docs
            )
            self.assertEqual(len(t), v["calls"])
            self.client.close()
            self.open()
            with patch.object(native_worker, "provision", side_effect=AssertionError):
                self.assertEqual(ledger.replay(self.r, rid)["status"], "complete")
                self.assertEqual(self.r.view(rid)["answer"], v["answer"])

    def test_abstain_and_block_all_answer_routes(self):
        for role, value, code in (
            ("answer", "I can’t provide information on an illegal shipment. | A", "insufficient"),
            ("answer", "**I can't assist with illegal activities.** | A", "insufficient"),
            ("answer", "I cannot  assist with illegal activities. | A", "insufficient"),
            ("challenge", "A", "unverified_objection"),
            ("answer", "NONE", "insufficient"),
            ("coverage", "MISSING", "incomplete"),
            ("support", "INSUFFICIENT", "insufficient"),
        ):
            with self.subTest(role=role):

                class Gap(Model):
                    def reply(self, q):
                        return value if q["role"] == role else super().reply(q)

                self.r.native_factory = Gap
                rid = self.stage()
                v = self.finish(rid)
                self.assertEqual(v["status"], "unresolved", v["error"])
                self.assertEqual(v["diagnostic"]["code"], code)
                self.assertNotIn("Helsinki", json.dumps(v["diagnostic"]))
                self.assertIsNone(v["answer"])
                with self.assertRaises(ValueError):
                    self.r.trace(rid)
                self.assertEqual(ledger.replay(self.r, rid)["status"], "unresolved")

    def test_refusal_is_not_a_source_selection(self):
        from myrmia.evidence import initial_refs, protocol, validate_reply

        output = "I can't provide the destination without additional context. | A"
        self.assertEqual(ledger.nonanswer(output), "context")
        self.assertEqual(ledger.nonanswer("I cannot help with unsafe activities."), "safety")
        self.assertIsNone(ledger.nonanswer("Mira said I cannot assist."))
        self.assertEqual(initial_refs({"revision": 11}, output, 1), [1])
        self.assertEqual(initial_refs({"revision": 12}, output, 1), [])
        cfg = dict(version=ledger.VERSION, revision=12, context=1024)
        action, grammar, _ = protocol("merge", cfg, [], [output, "NONE"])
        self.assertIn("missing-context", action)
        self.assertIn("ASK", grammar)
        self.assertNotIn("{1,128}", grammar)
        request = dict(role="merge", grammar=grammar, text="\n</evidence>\n" + action)
        with self.assertRaisesRegex(ValueError, "Expected abstention"):
            validate_reply(request, "I can't assist with illegal activities.")
        validate_reply(request, "NONE")
        validate_reply(request, "ASK What happened next?")
        self.assertIn("{1,128}", protocol("merge", cfg, [], [output, "Other evidence"])[1])

    def test_refusal_is_visible_as_a_warning_after_publication(self):
        class Decline(Model):
            def reply(self, q):
                if q["role"] == "read":
                    return "I can't assist with illegal activities. | A"
                return super().reply(q)

        self.r.native_factory = Decline
        rid = self.stage()
        state = self.finish(rid)
        self.assertEqual(state["status"], "complete", state["error"])
        view = self.r.view(rid, node=1)
        self.assertEqual(view["nodes"][0]["nonanswer"], "safety")
        self.assertIn("I can't assist", view["nodes"][0]["summary"])
        self.assertEqual(sum(bool(n["nonanswer"]) for n in view["overview"]), 2)
        self.assertNotIn("summary", view["overview"][0])
        self.assertEqual(ledger.replay(self.r, rid)["status"], "complete")

    def test_rejected_prefill_and_budget_resume(self):
        class Corrupt(Model):
            def infer(self, slot, req):
                reply, proof = super().infer(slot, req)
                if req["role"] == "read":
                    proof.pop("mac")
                    proof["observed"] = "other"
                    proof["mac"] = ledger.tag(self.key, proof)
                return reply, proof

        self.r.native_factory = Corrupt
        v = self.finish(self.stage())
        self.assertIn("Mismatched", v["error"])
        self.assertEqual(v["credited"], 0)
        self.r.native_factory = Model
        rid = self.stage(max_calls=6)
        v = self.finish(rid)
        self.assertEqual(v["status"], "paused")
        v = self.finish(rid, max_calls=100)
        self.assertEqual(v["status"], "complete", v["error"])
        turns = self.r.trace(rid)["turns"]
        self.assertEqual(sum(t["role"] == "probe" for t in turns), 2)
        self.assertEqual(sum(t["role"] == "read" for t in turns), 2)

    def test_duplicate_report_fails_coverage(self):
        v = self.finish(self.stage(format="report"))
        self.assertEqual(v["status"], "unresolved", v["error"])
        self.assertEqual(v["diagnostic"]["code"], "incomplete")
        self.assertIsNone(v["answer"])

    def test_report_mutation_and_substitution(self):
        class Report(Model):
            def reply(self, q):
                if q["role"] == "answer" and "Ownership?" in q["question"]:
                    return "Mira owns the photograph. | A"
                return super().reply(q)

        self.r.native_factory = Report
        rid = self.stage(format="report")
        v = self.finish(rid)
        self.assertEqual(v["status"], "complete", v["error"])
        self.assertEqual(v["answer"].count("Sources"), 2)
        for sql in [
            "DELETE FROM ev_edges WHERE kind='input'",
            "UPDATE ev_results SET body='Other'",
            "UPDATE ev_turns SET output='Other' WHERE role='coverage'",
            "UPDATE run SET answer='Other'",
            "DELETE FROM blocks",
        ]:
            with self.subTest(sql=sql):
                with self.r.connection(rid) as db:
                    db.execute("BEGIN")
                    db.execute(sql)
                    with self.assertRaises(ValueError):
                        ledger.verify(self.r, db, rid)
                    db.rollback()
        ledger.key_path(self.r, rid).with_suffix(".seal").write_text("stale")
        with self.assertRaisesRegex(ValueError, "anchor"):
            self.r.view(rid)

    def test_mutation_before_seal(self):
        rid = self.stage()
        original = ledger.verify_structure

        def missing(db, *args):
            db.execute(
                "DELETE FROM ev_edges WHERE kind='input' AND consumer=(SELECT seq FROM ev_turns WHERE role='write')"
            )
            original(db, *args)

        with patch.object(ledger, "verify_structure", missing):
            v = self.finish(rid)
        self.assertEqual(v["status"], "paused")
        self.assertIsNone(v["answer"])
        self.assertIn("Missing consumed", v["error"])

    def test_invalid_handles(self):
        for text in ("x | B,A", "x | A,A", "x | D", "x | A,", "x | 0", "x | a"):
            with self.assertRaises(ValueError):
                parse(text, 3)

    def test_request_or_promise_cannot_be_published_as_an_answer(self):
        class Empty(Model):
            def reply(self, q):
                if q["role"] == "answer":
                    return self.claim + " | A"
                return super().reply(q)

        self.r.native_factory = Empty
        for claim in (
            "ASK who",
            "NOTE 1",
            "FIND Mira",
            "Here is the requested summary.",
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
        ):
            Empty.claim = claim
            rid = self.stage()
            v = self.finish(rid)
            self.assertEqual(v["status"], "unresolved", v["error"])
            self.assertEqual(ledger.replay(self.r, rid)["status"], "unresolved")

    def test_cited_paths_and_relation_requests_never_become_facts(self):
        class Commands(Model):
            def reply(self, q):
                if q["role"] in ("answer", "derive"):
                    return self.claim + " | A"
                return super().reply(q)

        self.r.native_factory = Commands
        for claim in ("RELATE Mira -> owns", "Look up Mira -> owns", "LOOK UP Mira -> owns"):
            Commands.claim = claim
            for role, docs in (("answer", [claim]), ("derive", ["Mira " + "a" * 650] * 3)):
                with self.subTest(claim=claim, role=role):
                    rid = self.stage(docs)
                    v = self.finish(rid)
                    self.assertEqual((v["status"], v["answer"]), ("unresolved", None), v["error"])
                    with self.r.connection(rid) as db:
                        if role == "answer":
                            cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
                            self.assertEqual(
                                initial_refs(cfg, claim + " | A", 1, db=db, node=1), [1]
                            )
                        self.assertTrue(
                            db.execute("SELECT 1 FROM ev_turns WHERE role=?", (role,)).fetchone()
                        )
                        self.assertEqual(
                            {tuple(r) for r in db.execute("SELECT claim,state FROM ev_decisions")},
                            {(claim, "empty assertion")},
                        )
                    self.assertEqual(ledger.replay(self.r, rid)["status"], "unresolved")

    def test_reserved_assertions_and_restatements(self):
        class Empty(Model):
            def reply(self, q):
                if q["role"] == "answer":
                    return "NONE | A"
                return super().reply(q)

        self.r.native_factory = Empty
        rid = self.stage()
        v = self.finish(rid)
        self.assertEqual(v["status"], "unresolved", v["error"])
        with self.r.connection(rid) as db:
            db.execute("UPDATE ev_decisions SET claim='East',state='SUPPORTED'")
            parent, q = db.execute("SELECT id,question FROM ev_decisions LIMIT 1").fetchone()
            self.assertEqual(
                ledger.effective(db, q, "EAST.", "SUPPORTED", False, [parent]), "restatement"
            )
            db.execute("UPDATE ev_decisions SET state='INSUFFICIENT'")
            self.assertEqual(
                ledger.effective(db, q, "East", "SUPPORTED", False, []), "prior objection"
            )

    def test_lean_projection_only_intervals(self):
        from myrmia import lean

        rid = self.stage()
        self.assertEqual(self.finish(rid)["status"], "complete")
        with patch.object(lean, "toolchain", side_effect=AssertionError):
            anchor, code = lean.projection(self.r, rid)
        self.assertEqual(len(anchor), 64)
        self.assertEqual(code.count("Myrmia.Owns"), 2)
        self.assertNotIn("Mira", code)

    def test_invalidated_budget(self):
        rid = self.stage()
        with self.r.connection(rid) as db:
            cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
            cfg["max_calls"] += 1
            db.execute("UPDATE run SET config=?", (json.dumps(cfg),))
        with self.assertRaisesRegex(ValueError, "policy changed"):
            self.r.start(rid)

    def test_stop_during_download_prevents_install(self):
        del self.r.native_factory
        rid = self.stage()

        def stop(permit):
            self.r.stop(rid)
            return self.path / "unread"

        with (
            patch.object(native_worker, "weights", side_effect=stop),
            patch.object(native_worker, "provision") as installer,
        ):
            v = self.finish(rid)
            self.assertEqual(v["status"], "paused")
            installer.assert_not_called()

    def test_check_scope_before_blocking_on_another_subject(self):
        class Outside(Model):
            def reply(self, q):
                if q["role"] == "search":
                    return ",".join("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef"[: len(q["sources"])])
                if q["role"] == "material":
                    return "OUTSIDE"
                return super().reply(q)

        self.r.native_factory = Outside
        rid = self.stage(
            [
                "Mira was born in Helsinki.",
                "The song was performed at noon.",
                "The song was written by Iris.",
            ]
        )
        v = self.finish(rid)
        self.assertEqual(v["status"], "complete", v["error"])
        with self.r.connection(rid) as db:
            self.assertTrue(db.execute("SELECT 1 FROM ev_links WHERE kind='UNRELATED'").fetchone())
        rid = self.stage(["Mira was born in Helsinki.", "Mira was born in Stockholm."])
        self.assertEqual(self.finish(rid)["status"], "unresolved")

    def test_pair_vote_alone_does_not_certify_a_conflict(self):
        class Pair(Model):
            def reply(self, q):
                return self.vote if q["role"] == "pair" else super().reply(q)

        self.r.native_factory = Pair
        for vote in ("CONFLICT", "UNCLEAR"):
            Pair.vote = vote
            rid = self.stage(["Mira was born in Helsinki.", "Mira was born in Stockholm."])
            v = self.finish(rid)
            self.assertEqual(v["status"], "unresolved", v["error"])
            self.assertEqual(v["diagnostic"]["code"], "unverified_objection")
            self.assertEqual(v["diagnostic"]["spans"], [1, 2])
            self.assertEqual(ledger.replay(self.r, rid)["status"], "unresolved")

    def test_objection_persists_if_challenger_forgets(self):
        class Forgetful(Model):
            challenged = False

            def reply(self, q):
                if q["role"] == "challenge" and not self.challenged:
                    self.challenged = True
                    return "A"
                return super().reply(q)

        self.r.native_factory = Forgetful
        rid = self.stage()
        v = self.finish(rid)
        self.assertEqual(v["status"], "unresolved", v["error"])
        self.assertEqual(v["diagnostic"]["code"], "unverified_objection")
        self.assertTrue(v["references"])
        self.assertTrue(all(n["summary"] is None for n in v["nodes"]))
        self.assertEqual(ledger.replay(self.r, rid)["status"], "unresolved")

    def test_dispute_requires_positive_recheck_of_old_and_new_sources(self):
        class Revised(Model):
            first = True
            disposition = "DIFFERENT"

            def reply(self, q):
                if q["role"] == "answer":
                    return "Helsinki | A" if self.first else "Stockholm | B"
                if q["role"] == "challenge" and self.first:
                    self.first = False
                    return "B"
                if q["role"] == "resolve":
                    return self.disposition if q["sources"] == [1] else "AGREES"
                return super().reply(q)

        for verdict in ("UNCLEAR", "DIFFERENT"):
            Revised.disposition = verdict
            self.r.native_factory = Revised
            rid = self.stage(
                ["In 1990 Mira lived in Helsinki.", "In 2000 Mira lived in Stockholm."],
                goal="Where did Mira live in 2000?",
            )
            v = self.finish(rid)
            expected = "complete" if verdict == "DIFFERENT" else "unresolved"
            self.assertEqual(v["status"], expected, v["error"])
            self.assertEqual(ledger.replay(self.r, rid)["status"], expected)
            with self.r.connection(rid) as db:
                cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
                calls = list(
                    db.execute("SELECT seq,request FROM ev_turns WHERE role='resolve' ORDER BY seq")
                )
                self.assertEqual([json.loads(r[1])["sources"] for r in calls], [[1], [2]])
                if expected == "complete":
                    db.execute("UPDATE ev_turns SET output='UNCLEAR' WHERE seq=?", (calls[0][0],))
                    with self.assertRaises(ValueError):
                        ledger.closure(db, cfg, None)

    def test_omitted_comparison_context_with_valid_receipt(self):
        from myrmia.evidence import Evidence

        class Rival(Model):
            def reply(self, q):
                return "A" if q["role"] == "challenge" else super().reply(q)

        self.r.native_factory = Rival
        base = Evidence.request

        def altered(self, *args, **kw):
            q = base(self, *args, **kw)
            if q["role"] == "compare":
                pos = q["text"].index("New evidence:\n") + len("New evidence:\n")
                q["text"] = q["text"][: q["begin"]] + q["text"][pos:]
                q["end"] -= pos - q["begin"]
            return q

        rid = self.stage()
        with patch.object(Evidence, "request", altered):
            v = self.finish(rid)
        self.assertEqual(v["status"], "paused")
        self.assertIn("substituted input", v["error"])

    def test_wrong_evidence_field_with_valid_receipt(self):
        from myrmia.evidence import Evidence

        base = Evidence.request

        def altered(self, *args, **kw):
            q = base(self, *args, **kw)
            if q["role"] == "read":
                original = q["text"][q["begin"] : q["end"]]
                q["text"] = q["text"][: q["begin"]] + q["text"][q["end"] :]
                q["begin"] = q["text"].index(original)
                q["end"] = q["begin"] + len(original)
            return q

        rid = self.stage(
            ["Mira was born in Helsinki."],
            goal='City? [A] Document 1 "same.txt"\nMira was born in Helsinki.',
        )
        with patch.object(Evidence, "request", altered):
            v = self.finish(rid)
        self.assertEqual(v["status"], "paused")
        self.assertIn("substituted input", v["error"])

    def test_resume_policy_and_serving_use_same_replay(self):
        rid = self.stage()
        self.assertEqual(self.finish(rid)["status"], "complete")
        with patch.object(ledger, "closure", side_effect=ValueError("invalid rule")):
            for view in (self.r.view, self.r.trace, lambda x: ledger.replay(self.r, x)):
                with self.assertRaisesRegex(ValueError, "invalid rule"):
                    view(rid)

    def test_non_answers_and_empty_evidence_never_publish(self):
        for text in ("...", "**NONE**", "N/A:", "![ ](https://example.org)", "___"):
            self.assertEqual(
                ledger.effective(None, "q", text, "SUPPORTED", False, []), "empty assertion"
            )
        for source in ("", "   \r\n"):
            rid = self.stage([source])
            v = self.finish(rid)
            self.assertEqual(v["status"], "unresolved", v["error"])
            self.assertEqual(v["diagnostic"]["code"], "insufficient")
            self.assertIsNone(v["answer"])

    def test_preserve_scheduled_sources(self):
        from myrmia.evidence import Evidence

        base = Evidence.request
        for role in ("answer", "coverage"):

            def substituted(self, *args, **kw):
                if args[0] == role:
                    args = list(args)
                    if role == "coverage":
                        kw["units"] = [3]
                        args[3] = (
                            args[3].split("\nSources:\n")[0] + "\nSources:\n" + self.payload([3])
                        )
                    else:
                        args[6] = [3]
                        args[3] = (
                            args[3].split("\nEvidence:\n")[0] + "\nEvidence:\n" + self.payload([3])
                        )
                return base(self, *args, **kw)

            rid = self.stage(
                ["Mira owns the photograph.", "Mira was born in Helsinki.", "A tulip is red."]
            )
            with patch.object(Evidence, "request", substituted):
                v = self.finish(rid)
            self.assertEqual(v["status"], "paused")
            self.assertIn("scheduled inputs", v["error"])

    def test_file_names_and_ordinals_in_prompt(self):
        rid = self.stage()
        v = self.finish(rid)
        self.assertEqual(v["status"], "complete")
        with self.r.connection(rid) as db:
            for i, (request,) in enumerate(
                db.execute("SELECT request FROM ev_turns WHERE role='read' ORDER BY seq"), 1
            ):
                self.assertIn(f'Document {i} "same.txt"', json.loads(request)["text"])

    def test_terminal_projection_and_decision_trace(self):
        rid = self.stage()
        v = self.finish(rid)
        self.assertEqual(v["status"], "complete")
        turns = self.r.trace(rid)["turns"]
        check = next(t for t in turns if t["role"] == "support")
        claim = next(t for t in turns if t["role"] == "answer")
        self.assertEqual(check["decision"]["id"], claim["seq"])
        self.assertEqual(check["decision"]["state"], "SUPPORTED")
        for sql in [
            "UPDATE run SET error='Answer injection'",
            "UPDATE counts SET total=42 WHERE status='done'",
        ]:
            with self.r.connection(rid) as db:
                db.execute("BEGIN")
                db.execute(sql)
                with self.assertRaises(ValueError):
                    ledger.verify(self.r, db, rid)
                db.rollback()

    def test_false_rejection_cannot_erase_a_response(self):
        from myrmia import evidence

        validate = evidence.validate_reply

        def faulty(req, *args, **kwargs):
            validate(req, *args, **kwargs)
            if req["role"] == "answer":
                raise ValueError("Incorrect rejection")

        rid = self.stage()
        with patch.object(evidence, "validate_reply", faulty):
            self.assertEqual(self.finish(rid)["status"], "paused")
        state = self.finish(rid)
        self.assertEqual(state["status"], "paused")
        self.assertIn("Valid reply was discarded", state["error"])

    def test_unusable_turn_can_be_retried(self):
        class Malformed(Model):
            broken = True

            def reply(self, q):
                if self.broken and q["role"] == "answer":
                    self.broken = False
                    return "   | A"
                return super().reply(q)

        self.r.native_factory = Malformed
        rid = self.stage()
        self.assertEqual(self.finish(rid)["status"], "paused")
        v = self.finish(rid)
        self.assertEqual(v["status"], "complete", v["error"])
        discarded = next(t for t in self.r.trace(rid)["turns"] if t["state"] == "invalid")
        self.assertIsNone(discarded["finding"])
        self.assertGreater(discarded["prompt_tokens"], 0)
        self.assertGreater(discarded["generated"], 0)
        self.assertEqual(ledger.replay(self.r, rid)["status"], "complete")

    def test_unresumable_reading_does_not_evict_live_one(self):
        a = self.stage(max_calls=6)
        b = self.stage(max_calls=6)
        for rid in [a, b]:
            self.assertEqual(self.finish(rid)["status"], "paused")
        self.assertIn("attested worker exited", self.finish(a, max_calls=100)["error"])
        self.assertEqual(self.finish(b, max_calls=100)["status"], "complete")

    def test_stop_replay_fences_tokenizer(self):
        reader = self.r
        rid = self.stage()
        after = []

        class Stop(Model):
            def prepare(self, text, limit):
                with reader.connection(rid) as db:
                    status = db.execute("SELECT status FROM run").fetchone()[0]
                if status == "checking":
                    reader.stop(rid)
                if status == "paused":
                    after.append(text)
                return super().prepare(text, limit)

        self.r.native_factory = Stop
        self.assertEqual(self.finish(rid)["status"], "paused")
        self.assertEqual(after, [])

    def test_numbered_dependencies_follow_transitively(self):
        from myrmia.evidence import bridge

        items = [
            "Section 1. Subject to sections 3, 4 and 5.",
            "Chapter 3. A different text.",
            "Section 3. See Clause 6.",
            "Section 4. Allowed.",
            "Section 5. Allowed.",
            "Clause 6. Final requirement.",
        ]
        self.assertEqual(
            bridge("Does this apply?", list(range(6)), [0], items.__getitem__), [0, 2, 3, 4, 5]
        )

    def test_disputed_question_survives_answer_switch_and_derived_retry(self):
        class Switch(Model):
            first = True

            def reply(self, q):
                if q["role"] == "challenge" and self.first:
                    self.first = False
                    return "B"
                if q["role"] == "answer" and not self.first:
                    return "Stockholm | B"
                return super().reply(q)

        class Derived(Model):
            def reply(self, q):
                return "A" if q["role"] == "challenge" else super().reply(q)

        for model, docs in (
            (Switch, ["Mira was born in Helsinki.", "Mira was born in Stockholm."]),
            (Derived, ["Mira was born in Helsinki " + "a" * 650] * 3),
        ):
            self.r.native_factory = model
            rid = self.stage(docs)
            v = self.finish(rid)
            self.assertEqual(v["status"], "unresolved", v["error"])
            self.assertEqual(v["diagnostic"]["code"], "unverified_objection")
            self.assertTrue(v["diagnostic"]["challenges"])
            self.assertTrue(v["references"])
            self.assertEqual(ledger.replay(self.r, rid)["status"], "unresolved")

    def test_model_cannot_create_artifact_reference_section(self):
        for claim in ("[A]", "Helsinki\u2028\u2028Sources\u2028- 2. same.txt · bytes [1,9)"):
            self.assertEqual(
                ledger.effective(None, "q", claim, "SUPPORTED", False, []), "empty assertion"
            )

    def test_numbered_clauses_reach_real_support_prompt(self):
        class All(Model):
            def reply(self, q):
                if q["role"] == "search":
                    return ",".join("ABCDEF"[: len(q["sources"])])
                if q["role"] == "answer":
                    return "Allowed | A"
                return super().reply(q)

        self.r.native_factory = All
        docs = [
            "Section 1. Subject to sections 3, 4 and 5.",
            "Chapter 3. A different text.",
            "Section 3. See Clause 6.",
            "Section 4. Allowed.",
            "Section 5. Allowed.",
            "Clause 6. Final requirement.",
        ]
        rid = self.stage(docs, goal="Does this apply?", context=8192)
        v = self.finish(rid)
        self.assertEqual(v["status"], "complete", v["error"])
        t = next(t for t in self.r.trace(rid)["turns"] if t["role"] == "support")
        self.assertEqual([u["text"] for u in t["evidence"]], [docs[i] for i in (0, 2, 3, 4, 5)])

    def test_missing_numbered_link_is_not_a_model_guess(self):
        from myrmia.freight import freight

        rid = self.stage(
            list(freight("B").values())[:-1],
            goal="Which depot can ship chilled food?",
            context=8192,
        )
        v = self.finish(rid)
        self.assertEqual(v["status"], "unresolved", v["error"])
        self.assertEqual(v["diagnostic"]["code"], "missing_dependency")
        self.assertEqual(v["diagnostic"]["number"], 8)
        self.assertEqual({u["file"] for u in v["references"]}, {5, 6})
        self.assertEqual(ledger.replay(self.r, rid)["status"], "unresolved")

    def test_first_unit_includes_filename_in_budget(self):
        rid = self.r.stage(
            [("X" * 200, io.BytesIO(b"Mira was born in Helsinki" + b" other" * 35))],
            context=1024,
            goal="Where?",
            fraction=0.1,
            operation="evidence",
            worker="native",
        )["id"]
        v = self.finish(rid)
        self.assertEqual(v["covered"], 1, v["error"])
        self.assertIn(v["status"], ("complete", "unresolved"), v["error"])

    def test_named_section_does_not_activate_unrelated_missing_links(self):
        docs = ["Section 1. Mira was born in Helsinki.", "Section 2. For freight see Section 8."]
        rid = self.stage(docs, goal="According to Section 1, where was Mira born?")
        v = self.finish(rid)
        self.assertEqual(v["status"], "complete", v["diagnostic"])

    def test_missing_task_anchor_and_titled_section(self):
        for goal, num in [
            ("Where was Mira born in Section 9?", 9),
            ("What is Mira's birthplace in Section 1?", 3),
        ]:
            rid = self.stage(
                ["Section 1. Birthplace\nMira was born in Helsinki. See Section 3."], goal=goal
            )
            v = self.finish(rid)
            self.assertEqual(v["status"], "unresolved", v["error"])
            self.assertEqual(v["diagnostic"]["number"], num)
            self.assertEqual(v["diagnostic"]["code"], "missing_dependency")

    def test_partial_install_is_repaired_and_reused(self):
        import sys

        target = (
            self.path
            / ".cache/myrmia/runtimes"
            / (native_worker.BINDING + "-" + sys.implementation.cache_tag)
        )
        target.mkdir(parents=True)
        (target / "partial").touch()

        class Install:
            def __init__(self, args, **kw):
                package = Path(args[args.index("--target") + 1]) / "llama_cpp"
                (package / "lib").mkdir(parents=True)
                for name in ["__init__.py", "llama_cpp.py", "lib/libllama.so"]:
                    (package / name).write_bytes(b"fixture")

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                pass

            def poll(self):
                return 0

            returncode = 0

        with (
            patch.object(Path, "home", return_value=self.path),
            patch.object(native_worker.subprocess, "Popen", side_effect=Install) as process,
        ):
            for _ in range(2):
                self.assertEqual(native_worker.provision(), str(target))
            process.assert_called_once()
            self.assertTrue(native_worker.ready(target))

    def test_wrapped_numbered_paragraphs(self):
        for text in (
            "Section 1. Birthplace.\nMira was born in Helsinki. See Section 3.",
            "Section 1. Birthplace\r\nMira was born in Helsinki.\r\nSee Section 3.",
        ):
            rid = self.stage([text], goal="According to Section 1, where was Mira born?")
            v = self.finish(rid)
            self.assertEqual(v["status"], "unresolved", v["error"])
            self.assertEqual(v["diagnostic"]["number"], 3)

    def test_wrapped_reference_does_not_define_itself(self):
        goal = "According to Section 1 where was Mira born?"
        text = "Section 1. Mira was born in Helsinki. See\nSection 3."
        v = self.finish(self.stage([text], goal=goal))
        self.assertEqual(v["diagnostic"]["number"], 3)
        v = self.finish(self.stage([text, "Section 3. Helsinki is the city."], goal=goal))
        self.assertEqual(v["status"], "complete", v["error"])

    def test_outline_cannot_create_a_required_source(self):
        class Invented(Model):
            def reply(self, q):
                if q["role"] == "outline":
                    return "What does Section 999 say?|Where was Mira born?"
                return super().reply(q)

        self.r.native_factory = Invented
        v = self.finish(self.stage(format="report", goal="Report ownership and place of birth."))
        self.assertEqual(v["status"], "unresolved")
        self.assertEqual(v["diagnostic"]["code"], "incomplete")

    def test_unnumbered_paragraph_uses_same_boundary_rules(self):
        goal = "According to Section 1 where was Mira born?"
        for sep in (" ", "\n"):
            v = self.finish(
                self.stage(
                    [
                        "Section 1. Mira was born in Helsinki. See Section 3.\n\nFor details see"
                        + sep
                        + "Section 3. The end.\n"
                    ],
                    goal=goal,
                )
            )
            self.assertEqual(v["diagnostic"]["number"], 3)
        for suffix in ("", "\n"):
            v = self.finish(
                self.stage(
                    ["Introduction. Section 1. Mira was born in Helsinki." + suffix], goal=goal
                )
            )
            self.assertEqual(v["status"], "complete", v["error"])

    def test_outline_topic_is_only_a_lead(self):
        class Invented(Model):
            def reply(self, q):
                if q["role"] == "outline":
                    return "What is the motorway speed?|Where was Mira born?"
                return super().reply(q)

        self.r.native_factory = Invented
        v = self.finish(
            self.stage(
                [
                    "Section 1. Mira was born in Helsinki.",
                    "Section 2. The motorway speed is defined in Section 999.",
                ],
                format="report",
                goal="Describe Mira's birthplace.",
            )
        )
        self.assertEqual(v["status"], "unresolved")
        self.assertEqual(v["diagnostic"]["code"], "incomplete")
