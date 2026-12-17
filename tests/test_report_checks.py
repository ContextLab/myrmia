"""Independent witnesses for the bounded, source-checked report path."""

import io
import json
import tempfile
import unittest

from unittest.mock import patch

from myrmia import Client, formal, ledger
from tests.test_core_reader import Local


class Reporter(Local):
    def reply(self, req):
        role = req["role"]
        if role == "read":
            return "Event " + str(req["node"]) + " starts. | A"
        if role == "event_select":
            return "NO" if "Event 2 starts." in req["text"].split("Prior ")[-1] else "YES"
        if role == "section":
            first = "\nSection 1 of " in req["text"]
            return "Event 1 starts." if first else "Event 3 starts."
        return super().reply(req)


class ReportChecks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        client = Client(folder.name)
        self.addCleanup(client.close)
        self.reader = client.complete_reader

    def stage(self, model=Reporter, count=4, sections=2, context=8192):
        self.reader.native_factory = model
        self.rid = self.reader.stage(
            [(f"{i}.txt", io.BytesIO(f"Event {i} starts.".encode())) for i in range(1, count + 1)],
            goal="Write one paragraph per section explaining the events in order.",
            worker="native",
            operation="evidence",
            format="report",
            sections=sections,
            context=context,
            max_calls=500,
        )["id"]
        self.reader.start(self.rid)
        return self.reader.wait(self.rid)

    def test_quote_only_read_cannot_issue_a_request(self):
        class Quote(Reporter):
            def reply(self, req):
                if req["role"] == "read" and req["node"] == 1:
                    return self.command
                if req["role"] in ("plan", "respond", "continue"):
                    return "NONE"
                return super().reply(req)

        for command in ("ASK What happened first?", "FIND Event", "NOTE 1"):
            Quote.command = command
            state = self.stage(Quote)
            self.assertEqual(state["status"], "paused", state["error"])
            self.assertIn("does not permit requests", state["error"])
            with self.reader.connection(self.rid) as db:
                self.assertFalse(
                    db.execute("SELECT 1 FROM ev_turns WHERE role='respond'").fetchone()
                )
                self.assertFalse(db.execute("SELECT 1 FROM pad").fetchone())

    def test_short_section_abstention_is_a_replayable_diagnostic(self):
        class Abstain(Reporter):
            def reply(self, req):
                return "NONE" if req["role"] == "section" else super().reply(req)

        state = self.stage(Abstain, count=2)
        self.assertEqual(state["status"], "unresolved", state["error"])
        self.assertEqual(state["diagnostic"]["code"], "incomplete")
        self.assertEqual(ledger.replay(self.reader, self.rid)["status"], "unresolved")

    def test_local_read_rejects_format_promises_before_independent_check(self):
        from myrmia import reports

        cfg = {"revision": 13, "goal": "Tell the whole story in two pages.", "sections": 2}
        original = "Mira left. " * 20
        task = reports.passage_task(cfg, [original])
        self.assertIn(cfg["goal"], task)
        self.assertIn("single passage", task)
        self.assertEqual(reports.passage_task(dict(cfg, revision=12), [original]), cfg["goal"])
        self.assertEqual(reports.passage_task(cfg, ["Mira left."]), cfg["goal"])
        for reply in (
            "Here’s the requested summary for section 1.",
            "- Here is the requested summary for section 1.",
            "Sure, I will write the summary of section 2.",
            "I'm happy to write section 3 for you.",
            "Here is a short paragraph for book 1.",
            "Here is the 60-word summary for the first book.",
            "Here are the summaries of the ordered events in under 45 words.",
            "I'll write a two-page report.",
            "I'd be happy to help with the report.",
            "I can help with the task.",
        ):
            self.assertTrue(reports.needs_repair(cfg, reply + " | A", original))
            self.assertFalse(reports.usable_prose(reply, synthesis=cfg))
            self.assertFalse(reports.needs_repair(cfg, reply + " | A", reply))
            self.assertFalse(reports.needs_repair(dict(cfg, revision=12), reply + " | A", original))
        self.assertFalse(reports.needs_repair(cfg, "Mira left. | A", original))

    def test_cited_placeholder_and_repair_cannot_be_credited_as_events(self):
        from myrmia import reports

        class Empty(Local):
            def reply(self, req):
                if req["role"] == "read":
                    return self.note + " | A"
                if req["role"] == "event_fix":
                    return self.note
                return super().reply(req)

        for value in ("A NONE", "A I can't assist with illegal activities."):
            Empty.note = value
            self.assertFalse(reports.usable_prose(value, synthesis=dict(revision=15)))
            self.assertFalse(reports.needs_repair(dict(revision=15), value + " | A", value))
            self.reader.native_factory = Empty
            rid = self.reader.stage(
                [(str(i), io.BytesIO((f"Event {i} starts. " * 18).encode())) for i in (1, 2)],
                goal="Summarize the events.",
                worker="native",
                operation="evidence",
                format="report",
                sections=2,
                context=4096,
                max_calls=100,
            )["id"]
            self.reader.start(rid)
            view = self.reader.wait(rid)
            self.assertEqual(view["status"], "unresolved", view["error"])
            self.assertEqual(ledger.replay(self.reader, rid)["status"], "unresolved")
            with self.reader.connection(rid) as db:
                self.assertFalse(
                    db.execute("SELECT 1 FROM ev_turns WHERE role='event_check'").fetchone()
                )

    def test_promise_cannot_receive_credit_even_when_model_votes_yes(self):
        class Promise(Local):
            def reply(self, req):
                if req["role"] == "read":
                    return "Here’s the requested summary for section 1. | A"
                if req["role"] == "event_fix":
                    return "NONE"
                return super().reply(req)

        state = self.stage(Promise, count=2)
        self.assertEqual(state["status"], "unresolved", state["error"])
        self.assertEqual(ledger.replay(self.reader, self.rid)["status"], "unresolved")
        with self.reader.connection(self.rid) as db:
            self.assertFalse(
                db.execute("SELECT 1 FROM ev_turns WHERE role='event_check'").fetchone()
            )

    def test_first_person_quote_in_a_multi_source_section(self):
        docs = [f"I will provide food to family {i}." for i in range(1, 5)]

        class Quote(Local):
            def reply(self, req):
                if req["role"] == "read":
                    return docs[req["node"] - 1] + " | A"
                if req["role"] == "section":
                    return docs[0] if "Section 1 of" in req["text"] else docs[2]
                if req["role"] == "event_select":
                    return "YES" if any(req["text"].count(t) == 2 for t in docs) else "NO"
                return super().reply(req)

        self.reader.native_factory = Quote
        rid = self.reader.stage(
            [(f"{i}.txt", io.BytesIO(t.encode())) for i, t in enumerate(docs)],
            goal="Quote one promise per section.",
            worker="native",
            operation="evidence",
            format="report",
            sections=2,
            context=8192,
            max_calls=100,
        )["id"]
        self.reader.start(rid)
        view = self.reader.wait(rid)
        self.assertEqual(view["status"], "complete", view["error"])
        self.assertEqual(ledger.replay(self.reader, rid)["status"], "complete")

    def test_fan_in_accounts_for_the_full_task_and_local_wrapper(self):
        class Bytes(Local):
            def encode(self, text):
                return list(text.encode())

            def reply(self, req):
                if req["role"] == "read":
                    return "A fact. " * 19 + " | A"
                return super().reply(req)

        class Short(Local):
            def reply(self, req):
                if req["role"] == "read":
                    return f"Event {req['node']} starts. | A"
                return super().reply(req)

        for goal, count, context, worker in (
            ('"My question"\n' * 450, 2, 4096, Local),
            ("Tell me why. " * 300, 48, 8192, Bytes),
            ("Tell me why. " * 300, 46, 8192, Bytes),
            ("Explain.", 2, 1536, Bytes),
            ("Explain. " * 180, 2, 1024, Short),
        ):
            self.reader.native_factory = worker
            size = {4096: 4500, 1536: 540}.get(context, 200)
            rid = self.reader.stage(
                [
                    (
                        f"{i}.txt",
                        io.BytesIO(
                            b"a" * size if context != 1024 else f"Event {i + 1} starts.".encode()
                        ),
                    )
                    for i in range(count)
                ],
                goal=goal,
                worker="native",
                operation="evidence",
                format="report",
                sections=2,
                context=context,
                max_calls=500,
            )["id"]
            self.reader.start(rid)
            view = self.reader.wait(rid)
            self.assertEqual(view["status"], "complete", view["error"])
            self.assertEqual(ledger.replay(self.reader, rid)["status"], "complete")

    def test_abstaining_repair_produces_incomplete_diagnostic(self):
        class NoEvent(Reporter):
            def reply(self, req):
                if req["role"] in ("read", "event_fix"):
                    return "NONE"
                return super().reply(req)

        state = self.stage(NoEvent)
        self.assertEqual(state["status"], "unresolved", state["error"])
        self.assertEqual(state["diagnostic"]["code"], "incomplete")
        self.assertEqual(ledger.replay(self.reader, self.rid)["status"], "unresolved")

    def test_placeholder_is_not_positive_support(self):
        for failed in ("read", "event_merge"):

            class Empty(Reporter):
                def reply(self, req):
                    if failed == "read" and req["role"] in ("read", "event_fix"):
                        return "NONE | A" if req["role"] == "read" else "No evidence."
                    if req["role"] == failed:
                        return "Unknown."
                    return super().reply(req)

            state = self.stage(Empty, count=8, context=1024)
            self.assertEqual(state["status"], "unresolved", state["error"])
            self.assertEqual(ledger.replay(self.reader, self.rid)["status"], "unresolved")

    def test_request_or_abstention_cannot_become_report_prose(self):
        for role, output in (
            ("section", "ASK what starts?"),
            ("event_merge", "FIND missing"),
            ("event_merge", "**Sources**"),
            ("event_merge", "NONE"),
            ("event_merge", "I can't assist with illegal activities."),
            ("event_merge", "Here are the summaries of the ordered events."),
            ("section", "Here is the requested two-page summary."),
            ("report_memory", "I can't provide the answer without additional information."),
            ("report_memory", "NOTE 3"),
        ):

            class Command(Reporter):
                def reply(self, req):
                    if req["role"] == role:
                        return output
                    return super().reply(req)

            state = self.stage(Command, count=8, context=1024)
            self.assertEqual(state["status"], "unresolved", state["error"])
            self.assertEqual(ledger.replay(self.reader, self.rid)["status"], "unresolved")

    def test_rejected_event_must_change_before_recheck(self):
        for fix, status in [("EVENT 1 starts!", "unresolved"), ("Event 1 begins.", "complete")]:

            class Repair(Reporter):
                first = True

                def reply(self, req):
                    if req["role"] == "event_check" and self.first:
                        self.first = False
                        return "NO"
                    if req["role"] == "event_fix":
                        return fix
                    return super().reply(req)

            state = self.stage(Repair)
            self.assertEqual(state["status"], status, state["error"])
            self.assertEqual(ledger.replay(self.reader, self.rid)["status"], status)

    def test_changed_json_payloads_blocked_before_and_after_seal(self):
        from myrmia import evidence_views

        class Abstain(Reporter):
            def reply(self, req):
                return "NONE" if req["role"] == "section" else super().reply(req)

        for model, kind in ((Reporter, "manifest"), (Abstain, "diagnostic")):

            def substituted():
                return patch.object(evidence_views, "_" + kind, lambda *a: iter([b"{}"]))

            with substituted():
                state = self.stage(model)
                self.assertIn("Changed evidence download", state["error"])
            state = self.stage(model)
            self.assertIn(state["status"], ("complete", "unresolved"))
            sent = []
            with substituted(), self.assertRaisesRegex(ValueError, "Changed evidence download"):
                evidence_views.download(
                    self.reader, self.rid, kind, lambda *args: sent.append(args), sent.append
                )
            self.assertFalse(sent)
            for renderer, target in [("_wrapped", kind)] + (
                [("_markdown", "markdown")] if kind == "manifest" else []
            ):
                with (
                    patch.object(evidence_views, renderer, lambda *args: iter([b"forged"])),
                    self.assertRaisesRegex(ValueError, "Changed download bytes"),
                ):
                    evidence_views.download(
                        self.reader, self.rid, target, lambda *args: sent.append(args), sent.append
                    )
                self.assertFalse(sent)

    def test_inline_html_is_escaped_in_markdown_and_independent_digest(self):
        from myrmia.delivery import digest

        class Literal(Reporter):
            def reply(self, req):
                if req["role"] == "section" and "Section 1 of" in req["text"]:
                    return '~~~ Mira left. <img src="https://example.invalid/track" alt="x">'
                return super().reply(req)

        state = self.stage(Literal)
        self.assertEqual(state["status"], "complete", state["error"])
        with self.reader.connection(self.rid) as db:
            output = ledger.render(db)
            self.assertNotIn("~~~", output)
            self.assertNotIn("<img", output)
            self.assertIn("&lt;img", output)
            self.assertEqual(formal.rendered(db), digest(output.encode()))

    def test_substituted_renderer_blocked_before_download(self):
        from myrmia import evidence_views

        state = self.stage()
        self.assertEqual(state["status"], "complete", state["error"])
        sent = []
        with patch.object(ledger, "render_pages", lambda db: iter(["forged"])):
            for kind in ("markdown", "manifest"):
                with self.assertRaisesRegex(ValueError, "Changed report rendering"):
                    evidence_views.download(
                        self.reader, self.rid, kind, lambda *args: sent.append(args), sent.append
                    )
        self.assertEqual(sent, [])

    def test_large_single_document_can_fit_in_one_window_and_need_two_sections(self):
        class Wide(Local):
            def encode(self, text):
                return list(text.encode()[::5])

        self.reader.native_factory = Wide
        data = b"Mira left. " * 1500
        plan = self.reader.stage(
            [("story.txt", io.BytesIO(data))],
            goal="Tell the story.",
            worker="native",
            operation="evidence",
            format="report",
            context=8192,
            max_calls=100,
        )
        self.assertEqual(plan["sections"], 2)
        self.assertEqual(plan["min_calls"], 19)
        self.reader.start(plan["id"])
        result = self.reader.wait(plan["id"])
        self.assertEqual(result["credited"], len(data))
        self.assertEqual(result["status"], "complete", result["error"])
        self.assertEqual(ledger.replay(self.reader, plan["id"])["status"], "complete")

    def test_writer_keeps_all_notes_when_they_fit_with_repair_reserve(self):
        state = self.stage(Local, count=48, sections=2, context=8192)
        self.assertEqual(state["status"], "complete", state["error"])
        with self.reader.connection(self.rid) as db:
            self.assertFalse(
                db.execute("SELECT 1 FROM ev_turns WHERE role='event_merge'").fetchone()
            )
            parents = [
                json.loads(r[0])["parents"][2:]
                for r in db.execute(
                    "SELECT request FROM ev_turns WHERE role='section' ORDER BY seq"
                )
            ]
            self.assertEqual([len(p) for p in parents], [24, 24])
            self.assertEqual(len(set(parents[0] + parents[1])), 48)
        self.assertEqual(ledger.replay(self.reader, self.rid)["status"], "complete")

    def test_chapter_merges_precede_book_writing(self):
        class Chapter(Local):
            def reply(self, q):
                if q["role"] == "read":
                    return f"Event {q['node']} starts. | A"
                return super().reply(q)

        self.reader.native_factory = Chapter
        story = (
            "Chapter 1\n" + "Mira searched for the key. " * 660 + "\nChapter 2\nMira found it."
        ).encode()
        rid = self.reader.stage(
            [("First.txt", io.BytesIO(story)), ("Second.txt", io.BytesIO(b"Iris left."))],
            goal="Summarize each story.",
            worker="native",
            operation="evidence",
            format="report",
            sections=2,
            context=8192,
            max_calls=100,
        )["id"]
        self.reader.start(rid)
        result = self.reader.wait(rid)
        self.assertEqual(result["status"], "complete", result["error"])
        with self.reader.connection(rid) as db:
            merge = json.loads(
                db.execute(
                    "SELECT request FROM ev_turns WHERE role='event_merge' ORDER BY seq LIMIT 1"
                ).fetchone()[0]
            )
            self.assertIn("same chapter", merge["text"])
            self.assertEqual(merge["parents"], [1, 2])
            self.assertNotIn("Event 3 starts.", merge["text"])
        self.assertEqual(ledger.replay(self.reader, rid)["status"], "complete")

    def test_selected_premises_and_exhaustive_inspection(self):
        state = self.stage()
        self.assertEqual(state["status"], "complete", state["error"])
        with self.reader.connection(self.rid) as db:
            claims = list(db.execute("SELECT * FROM ev_decisions ORDER BY id"))
            self.assertEqual([json.loads(r["sources"]) for r in claims], [[1], [3, 4]])
            inputs = [
                json.loads(r[0])
                for r in db.execute(
                    "SELECT request FROM ev_turns WHERE role='section_check' ORDER BY seq"
                )
            ]
            self.assertNotIn("Event 2 starts.", inputs[0]["text"])
            self.assertIn("Event 1 starts.", inputs[0]["text"])
            scans = [
                json.loads(r[0])
                for r in db.execute(
                    "SELECT request FROM ev_turns WHERE role='report_challenge' ORDER BY seq"
                )
            ]
            self.assertEqual([q["sources"] for q in scans], [[1], [2], [3], [4]])
            self.assertTrue(all("Is the paragraph compatible" in q["text"] for q in scans))
            self.assertTrue(all("NO for a contradiction" in q["text"] for q in scans))
            self.assertIn("Event 2 starts.", scans[1]["text"])
            self.assertEqual(
                [q["parents"] for q in scans], [[claim["id"]] for claim in claims for _ in range(2)]
            )
            cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
            for mutation in (
                "DELETE FROM ev_turns WHERE role='report_challenge'",
                "UPDATE ev_turns SET output='YES' WHERE role='event_select'",
                "UPDATE ev_decisions SET sources='[1, 2]' WHERE sources='[1]'",
                "UPDATE ev_turns SET output='NO' WHERE role='report_check'",
            ):
                with self.subTest(mutation=mutation):
                    db.execute("SAVEPOINT before_seal")
                    self.assertTrue(db.execute(mutation).rowcount)
                    with self.assertRaises(ValueError):
                        ledger.closure(db, cfg, None)
                    db.execute("ROLLBACK TO before_seal")
                    db.execute("RELEASE before_seal")

    def test_exact_quote_still_requires_independent_checks(self):
        from myrmia import reports

        class Quote(Reporter):
            def reply(self, req):
                if req["role"] == "event_select":
                    return "YES"
                if req["role"] == "section" and "Section 2 of" in req["text"]:
                    return "Event 2 starts."
                return super().reply(req)

        state = self.stage(Quote, count=2)
        self.assertEqual(state["status"], "complete", state["error"])
        with self.reader.connection(self.rid) as db:
            checks = list(db.execute("SELECT request FROM ev_turns WHERE role='section_check'"))
            self.assertEqual(len(checks), 2)
            for row in checks:
                self.assertIn(reports.QUOTE_CHECK[0], json.loads(row[0])["text"])
            cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
            with self.assertRaises(ValueError):
                ledger.closure(db, dict(cfg, revision=10), None)
        self.assertEqual(ledger.replay(self.reader, self.rid)["status"], "complete")
        for failed in ("section_check", "report_challenge", "review", "report_check"):

            class Reject(Quote):
                def reply(self, req):
                    return "UNCLEAR" if req["role"] == failed else super().reply(req)

            with self.subTest(failed=failed):
                state = self.stage(Reject, count=2)
                self.assertEqual(state["status"], "unresolved", state["error"])
                self.assertIsNone(state["answer"])
                self.assertEqual(ledger.replay(self.reader, self.rid)["status"], "unresolved")

    def test_no_support_or_failed_review_blocks_output(self):
        for failed in ("event_select", "section_check", "report_challenge", "report_check"):

            class Reject(Reporter):
                def reply(self, req):
                    if req["role"] == failed and (
                        failed != "report_challenge" or req["sources"] == [2]
                    ):
                        return "NO"
                    return super().reply(req)

            with self.subTest(failed=failed):
                state = self.stage(Reject)
                self.assertEqual(state["status"], "unresolved", state["error"])
                self.assertIsNone(state["answer"])
                self.assertEqual(state["diagnostic"]["code"], "incomplete")

    def test_writer_cannot_add_its_own_reference(self):
        class Inject(Reporter):
            def reply(self, req):
                if req["role"] == "section":
                    return "Event 1 starts [not a real citation]."
                return super().reply(req)

        state = self.stage(Inject)
        self.assertEqual(state["status"], "unresolved", state["error"])
        self.assertIsNone(state["answer"])

    def test_formal_projection_rebuilds_reduced_selection(self):
        state = self.stage(Reporter, count=6, context=1024)
        self.assertEqual(state["status"], "complete", state["error"])
        with self.reader.connection(self.rid) as db:
            cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
            record = dict(
                property="closure",
                anchor=db.execute("SELECT seal FROM ev_meta").fetchone()[0],
                candidate=formal.commitment(db, None, None),
            )
            value = formal.project(db, cfg, record)
            first = value[0][3][0]
            self.assertEqual(first[-1], [1, 3])
            self.assertEqual(value[4][0][1], [1, 2, 3])
            db.execute("UPDATE ev_turns SET output='NO' WHERE role='report_challenge'")
            with self.assertRaises(ValueError):
                formal.project(db, cfg, record)

    def test_challenge_reserves_title_before_splitting(self):
        class Verbose(Local):
            def reply(self, q):
                if q["role"] == "read":
                    return f"Event {q['node']} marked a change of course for the travelers. | A"
                if q["role"] == "section":
                    return (
                        f"Event {q['seq']} led to action. " + "They reached the destination. " * 13
                    )
                return super().reply(q)

        self.reader.native_factory = Verbose
        rid = self.reader.stage(
            [(str(i) + "A" * 500, io.BytesIO(b"x" * 14100)) for i in range(2)],
            goal="Summarize each.",
            worker="native",
            operation="evidence",
            format="report",
            sections=2,
            context=8192,
            max_calls=100,
        )["id"]
        self.reader.start(rid)
        state = self.reader.wait(rid)
        self.assertEqual(state["status"], "complete", state["error"])
        self.assertEqual(state["credited"], 28200)

    def test_title_budget_and_review_preserve_attribution(self):
        class Long(Local):
            def reply(self, q):
                if q["role"] == "section":
                    return f"Event {q['seq']} " + "begins. " * 40
                return super().reply(q)

        self.reader.native_factory = Long
        title = "a" * 1000
        self.rid = self.reader.stage(
            [(f"{i}{title}.txt", io.BytesIO(f"Event {i} begins.".encode())) for i in range(14)],
            goal="Summarize each.",
            worker="native",
            operation="evidence",
            format="report",
            sections=14,
            context=8192,
            max_calls=300,
        )["id"]
        self.reader.start(self.rid)
        state = self.reader.wait(self.rid)
        self.assertEqual(state["status"], "complete", state["error"])
        with self.reader.connection(self.rid) as db:
            for role in [
                "event_check",
                "section_check",
                "report_check",
                "report_challenge",
                "report_memory",
            ]:
                rows = list(db.execute("SELECT request FROM ev_turns WHERE role=?", (role,)))
                self.assertTrue(rows)
                for row in rows:
                    self.assertIn(title, json.loads(row[0])["text"])

    def test_final_coverage_uses_all_fourteen_paragraphs(self):
        state = self.stage(Local, 14, 14)
        self.assertEqual(state["status"], "complete", state["error"])
        with self.reader.connection(self.rid) as db:
            review = json.loads(
                db.execute(
                    "SELECT request FROM ev_turns WHERE role='report_check' ORDER BY seq DESC LIMIT 1"
                ).fetchone()[0]
            )
            required = list(db.execute("SELECT decision,body FROM ev_results ORDER BY id"))
            self.assertEqual(review["parents"], [r[0] for r in required])
            for _, text in required:
                self.assertIn(text, review["text"])
            self.assertIn(state["goal"], review["text"])
            self.assertIn("all sections together fulfill the whole request", review["text"])
            self.assertIn("14 of 14 required sections", review["text"])
            first = json.loads(
                db.execute(
                    "SELECT request FROM ev_turns WHERE role='report_check' ORDER BY seq LIMIT 1"
                ).fetchone()[0]
            )
            self.assertIn("Review sections 1 through 1 only.", first["text"])
            self.assertIn("submitted subjects only", first["text"])
            self.assertNotIn("of 14 required", first["text"])
            self.assertIn(state["goal"], first["text"])
            self.assertNotIn("submitted subjects only", review["text"])
            from myrmia import reports

            for revision in (14, 15):
                old = reports.coverage_review(dict(revision=revision, sections=14), 1)
                self.assertIn("Later sections are not due yet", old[0])
            old_final = reports.coverage_review(dict(revision=16, sections=14), 14)
            self.assertIn("complete report fulfill the entire task", old_final[0])

    def test_small_context_uses_checked_content_history(self):
        state = self.stage(Local, 6, 6, 1024)
        self.assertEqual(state["status"], "complete", state["error"])
        with self.reader.connection(self.rid) as db:
            memory = []
            seen = []
            for seq, role, req in db.execute(
                """SELECT seq,role,request FROM ev_turns WHERE role IN
                ('report_check','report_memory','section') ORDER BY seq"""
            ):
                if role == "section":
                    seen.append(seq)
                    continue
                if role == "report_memory":
                    self.assertEqual(json.loads(req)["parents"], memory + seen[:-1])
                    memory = [seq]
                    seen = seen[-1:]
                else:
                    self.assertEqual(json.loads(req)["parents"], memory + seen)
            self.assertTrue(memory)
            cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
            db.execute("UPDATE ev_turns SET output='Changed summary' WHERE role='report_memory'")
            with self.assertRaises(ValueError):
                ledger.closure(db, cfg, None)
