"""No downloads or models. Set MYRMIA_TEST_LEAN=1 to run installed Lean 4.24.0."""

from contextlib import nullcontext
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from myrmia import Client, formal, formal_export, lean, ledger
from tests.test_evidence import Model


class Script(Model):
    def reply(self, q):
        kind = q["role"]
        if kind == "choose":
            return "A" if "Current input: ALFA" in q["text"] else "B"
        if kind == "advance" and "First prior: selected line." in q["text"]:
            return q["text"].split("\nPrior ")[1].split(": ")[1].splitlines()[0]
        if kind == "diagnose":
            return (
                "CONFLICT" if "Search inventory: two incompatible matches." in q["text"] else "GAP"
            )
        if kind == "answer" and "Ownership?" in q["question"]:
            return "Mira owns the photograph. | A"
        return {
            "binding": "YES",
            "advance": "NEXT",
            "fallback": "ABSENT",
            "conclude": "West",
            "entails": "YES",
            "review": "YES",
            "rival": "ONE",
        }.get(kind) or super().reply(q)


class Narrative(Script):
    def reply(self, q):
        if q["role"] in ("event_select", "report_challenge"):
            return "YES"
        if q["role"] == "report_memory":
            return "The current event is supported."
        role = q["role"]
        if role == "read":
            return "A supported note. | A"
        if role == "section":
            return f"This is event {q['seq']}."
        if role in ("event_check", "merge_check", "section_check", "report_check", "review"):
            return "YES"
        if role == "event_merge":
            return "Two supported events."
        return super().reply(q)


class Partial(Narrative):
    """Discard the first draft and omit every third event from subsequent drafts."""

    def reply(self, q):
        if q["role"] == "section":
            self.drafts = getattr(self, "drafts", 0) + 1
            self.selection = 0
        if q["role"] == "event_select":
            self.selection += 1
            return "NO" if self.drafts == 1 or self.selection == 3 else "YES"
        return super().reply(q)


class Formal(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        client = Client(self.path)
        self.addCleanup(client.close)
        self.r = client.complete_reader
        self.r.native_factory = Script

    def run_case(
        self, docs, fmt="answer", goal="Starting at ALFA, what is its destination?", **options
    ):
        rid = self.r.stage(
            [("same.txt", io.BytesIO(t.encode())) for t in docs],
            worker="native",
            goal=goal,
            context=options.pop("context", 1024),
            operation="evidence",
            format=fmt,
            **options,
        )["id"]
        self.r.start(rid)
        return rid, self.r.wait(rid)

    def test_offline_pin_no_fallback(self):
        with patch.object(lean, "toolchain", side_effect=AssertionError):
            for name in formal.ASSURANCES:
                self.assertEqual(formal.pin(name, "answer")["assurance"], name)
            with self.assertRaisesRegex(ValueError, "Formal"):
                formal.pin("kernel", "answer")
            _, view = self.run_case(
                ["ALFA -> BETA", "BETA ends at West."], assurance="delivery-kernel"
            )
            self.assertEqual(view["status"], "paused")
            self.assertIsNone(view["answer"])
            self.assertIn("native worker", view["error"])

    def test_replay_export_is_bound_and_private(self):
        rid, view = self.run_case(["ALFA -> BETA", "BETA ends at West."])
        self.assertEqual(view["status"], "complete", view["error"])
        path = self.path / "reading.jsonl"
        info = formal.export(self.r, rid, path)
        self.assertNotIn(ledger.secret(self.r, rid).hex().encode(), path.read_bytes())
        self.assertEqual(formal.verify_export(self.r, rid, path)["journal"], info["journal"])
        other, _ = self.run_case(["ALFA -> BETA", "BETA ends at West."])
        with self.assertRaisesRegex(ValueError, "swapped"):
            formal.verify_export(self.r, other, path)
        with self.assertRaises(FileExistsError):
            formal.export(self.r, rid, path)
        with path.open("ab") as file:
            file.write(b"\n")
        with self.assertRaisesRegex(ValueError, "altered"):
            formal.verify_export(self.r, rid, path)

    def test_replay_rejects_extraneous_state(self):
        rid, state = self.run_case(["ALFA -> BETA", "BETA ends at West."])
        self.assertEqual(state["status"], "complete")
        with self.r.connection(rid) as db:
            for sql in (
                "INSERT INTO run(config) VALUES('extra')",
                "INSERT INTO ev_meta(input,authorization) VALUES('extra','FAKE')",
                "INSERT INTO blocks VALUES(99,0,'unused',X'4142')",
                "UPDATE ev_verification SET result=' '||result",
            ):
                db.execute("SAVEPOINT change")
                db.execute(sql)
                with self.assertRaises(ValueError):
                    ledger.verify(self.r, db, rid)
                db.execute("ROLLBACK TO change")
            db.execute("UPDATE blocks SET rowid=rowid+10 WHERE file=0")
            ledger.verify(self.r, db, rid)
            self.assertIn("journal", ledger.verification(db))

    def test_digest_matches_report_stream_across_checkpoints(self):
        self.r.native_factory = Narrative
        rid, view = self.run_case(
            [f"Event {i} happened." for i in range(6)],
            "report",
            "Write two sections covering all events.",
            sections=2,
        )
        self.assertEqual(view["status"], "complete", view["error"])
        self.assertIsNone(view["answer"])
        value = self.projection(rid, "closure")
        self.assertEqual(value[0][1], [1, 2])
        self.assertEqual(len(value[4]), 2)
        self.assertGreater(len(value[3]), 8)
        if os.environ.get("MYRMIA_TEST_LEAN"):
            lean.verify_specialization("closure", "kernel", value, install=False)
        with self.r.connection(rid) as db:
            self.assertEqual(formal.rendered(db), formal.commitment(db, None, None))
            db.execute("DELETE FROM ev_sections WHERE id=2")
            with self.assertRaisesRegex(ValueError, "Incomplete report"):
                formal.inventory(db, {"sections": 2})

    def test_declined_event_needs_a_funded_repair_and_a_new_proposal(self):
        class Decline(Narrative):
            def reply(self, q):
                if q["role"] == "read":
                    return "I can't assist with illegal activities. | A"
                if q["role"] == "event_fix":
                    return "A supported event."
                return super().reply(q)

        self.r.native_factory = Decline
        docs = ["Mira left. " * 15, "Iris left. " * 15]
        rid, view = self.run_case(
            docs, "report", "Summarize the events.", sections=2, max_calls=19, context=8192
        )
        self.assertEqual(view["status"], "paused", view["error"])
        self.assertEqual(view["calls"], 5)
        rid, view = self.run_case(
            docs, "report", "Summarize the events.", sections=2, max_calls=21, context=8192
        )
        self.assertEqual(view["status"], "complete", view["error"])
        value = self.projection(rid, "closure")
        self.assertEqual(value[1], value[2])
        if os.environ.get("MYRMIA_TEST_LEAN"):
            lean.verify_specialization("closure", "kernel", value, install=False)

    def test_checked_subset_after_empty_selection(self):
        self.r.native_factory = Partial
        rid, view = self.run_case(
            [f"Event {i} happened." for i in range(8)],
            "report",
            "Write two sections covering all events.",
            sections=2,
        )
        self.assertEqual(view["status"], "complete", view["error"])
        value = self.projection(rid, "closure")
        self.assertEqual([a[-1] for a in value[0][3]], [[1, 2, 4], [5, 6, 8]])
        self.assertEqual([c[1] for c in value[4]], [[1, 2, 3, 4], [5, 6, 7, 8]])
        if os.environ.get("MYRMIA_TEST_LEAN"):
            lean.verify_specialization("closure", "kernel", value, install=False)
        with self.r.connection(rid) as db:
            cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
            db.execute("SAVEPOINT selection")
            db.execute("UPDATE ev_turns SET output='NO' WHERE role='event_select'")
            with self.assertRaisesRegex(ValueError, "Unselected report evidence"):
                formal.report_support(db, cfg, value[0])
            db.execute("ROLLBACK TO selection")
            db.execute("UPDATE ev_turns SET output='NO' WHERE role='report_challenge'")
            with self.assertRaisesRegex(ValueError, "Unresolved report challenge"):
                formal.report_support(db, cfg, value[0])
            db.execute("ROLLBACK TO selection")
            db.execute("DELETE FROM ev_turns WHERE role='report_memory'")
            with self.assertRaisesRegex(ValueError, "Incomplete report scope"):
                formal.report_support(db, cfg, value[0])

    def choice_example(self):
        class Choice(Script):
            def reply(self, req):
                return "Alpha" if req["role"] == "conclude" else super().reply(req)

        self.r.native_factory = Choice
        rules = ["Alpha requires type red.", "Beta requires type blue."]
        goal = "Which of Alpha or Beta will accept Mira based on type?"
        return rules, goal

    def test_eligibility_checks_requested_attribute(self):
        rules, goal = self.choice_example()
        rid, state = self.run_case(
            rules + ["Mira has type red."], goal=goal.replace("type?", "size?")
        )
        self.assertEqual(state["status"], "unresolved", state["error"])
        self.assertEqual(state["diagnostic"]["code"], "indeterminate")

    def test_private_eligibility_dependencies(self):
        rules, goal = self.choice_example()
        for name, expected in (("Alpha", "unresolved"), ("Beta", "complete")):
            annotated = [
                f"Part {n}. "
                + rule
                + (f" {name} also requires Part 3." if rule.startswith(name) else "")
                for n, rule in enumerate(rules, 1)
            ]
            rid, state = self.run_case(annotated + ["Mira has type red."], goal=goal)
            self.assertEqual(state["status"], expected, state["error"])
            if expected == "complete":
                self.assertTrue(state["answer"].startswith("Alpha"))
                self.projection(rid, "closure")
            else:
                self.assertEqual(state["diagnostic"]["number"], 3)
                self.projection(rid, "diagnostic")
        rid, state = self.run_case(
            rules + ["Part 3. Beta requires Part 4.", "Mira has type red."], goal=goal
        )
        self.assertEqual(state["status"], "complete", state["error"])
        self.projection(rid, "closure")
        _, state = self.run_case(
            [
                "Part 1. Alpha requires type red. Alpha also requires Part 3.",
                rules[1],
                "Mira has type red.",
            ],
            goal=goal.replace("type?", "size?"),
        )
        self.assertEqual(state["diagnostic"]["code"], "indeterminate")
        rid, state = self.run_case(
            [
                "Part 1. Alpha requires type red.",
                "Part 2. Beta requires type Alpha. Beta also requires Part 3.",
                "Mira has type red.",
            ],
            goal=goal,
        )
        self.assertEqual(state["status"], "complete", state["error"])
        self.projection(rid, "closure")

    def test_shared_eligibility_sources(self):
        rules, goal = self.choice_example()
        for together in (False, True):
            for candidate in ("Alpha", "Beta"):
                for status in ([], ["Part 3. Denied."]):
                    statements = [*rules, candidate + " requires Part 3."]
                    if together:
                        statements = [" ".join(statements)]
                    rid, state = self.run_case(
                        statements + ["Mira has type red."] + status, goal=goal
                    )
                    if candidate == "Beta":
                        self.assertEqual(state["status"], "complete", state["error"])
                        self.projection(rid, "closure")
                    elif status:
                        self.assertEqual(state["diagnostic"]["code"], "indeterminate")
                    else:
                        self.assertEqual(state["diagnostic"]["number"], 3)
                        self.projection(rid, "diagnostic")

    def test_wrapped_eligibility_conditions(self):
        rules, goal = self.choice_example()
        for wrapped in (
            "x" * 838 + ".\nAlpha requires Part\n3.",
            "Alpha requires Part\n" + " " * 870 + "3.",
            "x" * 853 + ".\nAlpha\nrequires Part 3.",
        ):
            for name in ("Alpha", "Beta"):
                rid, state = self.run_case(
                    rules + ["Mira has type red.", wrapped.replace("Alpha", name)], goal=goal
                )
                if name == "Beta":
                    self.assertEqual(state["status"], "complete", state["error"])
                    self.projection(rid, "closure")
                else:
                    self.assertEqual(state["diagnostic"]["number"], 3)
                    self.projection(rid, "diagnostic")

    def test_separate_applicant_prerequisite(self):
        rules, goal = self.choice_example()
        for name in ("Mira", "Mira Chen"):
            for together in (False, True):
                facts = [f"{name} has type red.", f"{name} requires Part 3."]
                if together:
                    facts = [" ".join(facts)]
                rid, state = self.run_case(rules + facts, goal=goal.replace("Mira", name))
                self.assertEqual(state["diagnostic"]["number"], 3)
                self.projection(rid, "diagnostic")
        rid, state = self.run_case(
            rules + ["Mira has type red.", "Other Mira requires Part 3."], goal=goal
        )
        self.assertEqual(state["status"], "complete", state["error"])
        self.projection(rid, "closure")

    def test_cyclic_eligibility_conditions(self):
        rules, goal = self.choice_example()
        _, state = self.run_case(
            rules
            + [
                "Mira has type red.",
                "Alpha requires Part 3.",
                "Part 3. Requires Part 4.",
                "Part 4. Requires Part 3.",
            ],
            goal=goal,
        )
        self.assertEqual(state["status"], "unresolved", state["error"])
        self.assertEqual(state["diagnostic"]["code"], "indeterminate")

    def test_eligibility_checks_complete_subject_and_conjunction(self):
        rules, goal = self.choice_example()
        for extra in ([], ["Gamma requires size M.", "Mira has size M."]):
            rid, state = self.run_case(
                rules + ["Mira has type red."] + extra,
                goal="Which of Alpha, Beta or Gamma will accept Mira?",
            )
            self.assertEqual(state["status"], "unresolved", state["error"])
            self.assertEqual(state["diagnostic"]["code"], "indeterminate")
        _, state = self.run_case(["Mega " + rules[0], rules[1], "Mira has type red."], goal=goal)
        self.assertEqual(state["status"], "unresolved", state["error"])
        for target in ("Beta", "Mira and Anne", "Mira or Anne"):
            _, state = self.run_case(
                rules + ["Beta has type red.", "Mira has type red.", "Anne has type red."],
                goal=goal.replace("Mira", target),
            )
            self.assertEqual(state["status"], "unresolved", state["error"])
            self.assertEqual(state["diagnostic"]["code"], "indeterminate")
        for target in ("Mira", "Chen"):
            rid, state = self.run_case(
                rules + [target + " has type red."], goal=goal.replace("Mira", "Mira Chen")
            )
            self.assertEqual(state["status"], "unresolved", state["error"])
            self.assertEqual(state["diagnostic"]["code"], "missing_dependency")
        for extra, expected in (
            (["Ira has type blue."], "missing_dependency"),
            (["Alpha has type red."], "missing_dependency"),
            (["Mira has type red.", "Ira has type blue."], "Alpha"),
            (["Mira has type red.", "Mira has not type blue."], "Alpha"),
            (["Mira has type red.", "Mira has not type red."], "disputed"),
            (["Mira has type red.", "Alpha requires type blue."], "indeterminate"),
            (["Mira has type red.", "Alpha requires size small."], "indeterminate"),
        ):
            with self.subTest(extra=extra):
                rid, state = self.run_case(rules + extra, goal=goal)
                if expected == "Alpha":
                    self.assertEqual(state["status"], "complete", state["error"])
                    self.assertTrue(state["answer"].startswith("Alpha"))
                    self.projection(rid, "closure")
                else:
                    self.assertEqual(state["status"], "unresolved", state["error"])
                    self.assertEqual(state["diagnostic"]["code"], expected)
                    if expected != "indeterminate":
                        self.projection(rid, "diagnostic")

    def test_typed_path_preserves_dotted_key_and_mandatory_scope(self):
        docs = ["ALFA.2 ends at West.", "ALFA ends at East."]
        goal = "Starting at ALFA.2, what is its destination?"
        rid, state = self.run_case(docs, goal=goal)
        self.assertEqual(state["status"], "complete", state["error"])
        self.assertTrue(state["answer"].startswith("West"))
        self.projection(rid, "closure")
        for extra in ([], ["Part 77. See Part 78."]):
            rid, state = self.run_case(docs + extra, goal="According to Part 77, " + goal)
            self.assertEqual(state["status"], "unresolved", state["error"])
            self.assertEqual(state["diagnostic"]["number"], 77 + len(extra))
            self.assertEqual(ledger.replay(self.r, rid)["status"], "unresolved")
            if extra:
                self.projection(rid, "diagnostic")

    def test_mid_line_cuts_are_not_key_or_value_boundaries(self):
        class Western(Script):
            def reply(self, req):
                return "Western" if req["role"] == "conclude" else super().reply(req)

        self.r.native_factory = Western
        for spaces in (844, 859):
            rid, state = self.run_case(
                ["ALFA maps to BETA.", " " * spaces + "BETA ends at Western."]
            )
            self.assertEqual(state["status"], "complete", state["error"])
            self.assertEqual(state["answer"].splitlines()[0], "Western")
            self.projection(rid, "closure")
        rid, state = self.run_case(["ALFA maps to BETA.", "x" * 861 + "BETA ends at Western."])
        self.assertEqual(state["status"], "unresolved", state["error"])
        self.assertEqual(state["diagnostic"]["code"], "incomplete")
        self.assertEqual(ledger.replay(self.r, rid)["status"], "unresolved")

    def test_typed_path_does_not_depend_on_other_destinations(self):
        rid, state = self.run_case(
            ["ALFA ends at West.", "Part 17. For ZETA's destination see Part 18."]
        )
        self.assertEqual(state["status"], "complete", state["error"])
        self.projection(rid, "closure")

    def test_numbered_paragraph_survives_physical_cuts(self):
        goal = "According to Part 77, starting at ALFA, what is its destination?"
        for count, ending in [
            (836, ". See Part\n78."),
            (844, ".\nSee Part 78."),
            (836, ". See\nPart 78."),
            (836, ". See\nPart 78. The end."),
            (0, "See Part\n" + " " * 870 + "78."),
        ]:
            rid, state = self.run_case(
                ["ALFA ends at West.", "Part 77. " + "x" * count + ending], goal=goal
            )
            self.assertEqual(state["status"], "unresolved", state["error"])
            self.assertEqual(state["diagnostic"]["number"], 78)
            self.assertEqual(ledger.replay(self.r, rid)["status"], "unresolved")
            self.projection(rid, "diagnostic")

    def test_distinct_conflict_review_and_exact_browser_label(self):
        rid, state = self.run_case(
            ["ALFA maps to BETA.", "ALFA maps to GAMMA.", "ALFA maps to GAMMA."]
        )
        self.assertEqual(state["status"], "unresolved", state["error"])
        self.assertIn(1, state["diagnostic"]["spans"][-2:])
        self.projection(rid, "diagnostic")
        rid, state = self.run_case(["ALFA ends at West.\nSee Part 9007199254740993."])
        self.assertEqual(state["section_decimal"], "9007199254740993")
        self.projection(rid, "diagnostic")

    def test_list_spanning_multiple_units(self):
        for padding in (0, 853, 2000):
            rid, state = self.run_case(
                [
                    "ALFA ends at West.",
                    "Part 77. See Parts 78,\n79," + " " * padding + "\nand 80.",
                    "Part 78. Approved.",
                    "Part 79. Approved.",
                ],
                goal="According to Part 77, starting at ALFA, what is its destination?",
            )
            self.assertEqual(state["status"], "unresolved", state["error"])
            self.assertEqual(state["diagnostic"]["number"], 80)
            self.projection(rid, "diagnostic")

    def test_heading_split_across_physical_units(self):
        for separator in ("\n", "\r\n", "\n" + " " * 900):
            rid, state = self.run_case(
                [
                    "ALFA ends at West.",
                    "Part 77. See Part 78.",
                    "Part" + separator + "78. Approved. " + "x" * 839 + ".",
                ],
                goal="According to Part 77, starting at ALFA, what is its destination?",
            )
            self.assertEqual(state["status"], "complete", state["error"])
            self.projection(rid, "closure")

    def test_blank_line_split_across_physical_units(self):
        for count in (846, 847, 848):
            rid, state = self.run_case(
                ["ALFA ends at West.", "Part 77. " + "x" * count + ".\n\nSee Part 78."],
                goal="According to Part 77, starting at ALFA, what is its destination?",
            )
            self.assertEqual(state["status"], "complete", state["error"])
            self.projection(rid, "closure")

    def test_unnumbered_paragraph_survives_physical_cuts(self):
        for lines in (
            ["ALFA ends at West.", "x" * 830 + ".", "See Part 78."],
            ["See Part 78.", "x" * 830 + ".", "ALFA ends at West."],
        ):
            rid, state = self.run_case(["\n".join(lines)])
            self.assertEqual(state["status"], "unresolved", state["error"])
            self.assertEqual(state["diagnostic"]["number"], 78)
            self.assertEqual(ledger.replay(self.r, rid)["status"], "unresolved")
            self.projection(rid, "diagnostic")

    def test_transitive_path_activates_its_own_references(self):
        rid, state = self.run_case(
            ["ALFA maps to BETA.", "Part 17.\nBETA ends at West.\nSee Part 18."]
        )
        self.assertEqual(state["status"], "unresolved", state["error"])
        self.assertEqual(state["diagnostic"]["number"], 18)
        self.assertEqual(state["diagnostic"]["spans"], [2])
        self.projection(rid, "diagnostic")

    def test_numbered_links_share_the_displayed_numeric_identity(self):
        from myrmia.evidence import heading, references

        for left, right in (("078", "78"), ("78", "078"), ("٠٧٨", "78")):
            self.assertEqual(
                references("See Part " + left), {heading("Part " + right + ". Approved.")}
            )
            rid, state = self.run_case(
                [
                    "ALFA ends at West.",
                    "Part 77. See Part " + left + ".",
                    "Part " + right + ". Approved.",
                ],
                goal="According to Part 77, starting at ALFA, what is its destination?",
            )
            self.assertEqual(state["status"], "complete", state["error"])
            self.projection(rid, "closure")

    def test_local_names_preserve_exact_identity_and_ignore_line_order(self):
        from myrmia.relations import local_keys

        keys = ["a" * 100 + c for c in ("x", "X", "y")]
        for collision in (False, True):
            with self.subTest(collision=collision):
                with (
                    patch("myrmia.relations.digest", return_value="same")
                    if collision
                    else nullcontext()
                ):
                    names = local_keys(keys)
                    self.assertEqual(names, local_keys(reversed(keys)))
                    self.assertEqual(len(set(names.values())), len(keys))

    def test_advance_is_invariant_to_global_turn_numbers(self):
        texts, parents = [], []
        for count in (0, 6):
            rid, view = self.run_case(
                ["ALFA -> BETA", "ALEX -> ELLA", "ELLA ends at East.", "BETA ends at West."]
                + ["Nothing changes here."] * count
            )
            self.assertEqual(view["status"], "complete", view["error"])
            with self.r.connection(rid) as db:
                (raw,) = db.execute(
                    "SELECT request FROM ev_turns WHERE role='advance' ORDER BY seq LIMIT 1"
                ).fetchone()
                request = json.loads(raw)
                parents.append(request["parents"])
                texts.append(request["text"])
        self.assertNotEqual(*parents)
        self.assertEqual(*texts)
        self.assertIn("\nPrior 1: A\nPrior 2: YES", texts[0])

    def test_declined_handoff_cannot_be_retried_as_malformed(self):
        class Decline(Script):
            declined = False

            def reply(self, q):
                if q["role"] == "advance" and not Decline.declined:
                    Decline.declined = True
                    return "REJECT"
                return super().reply(q)

        self.r.native_factory = Decline
        rid, state = self.run_case(
            ["ALFA -> BETA", "ALEX -> ELLA", "ELLA ends at East.", "BETA ends at West."]
        )
        self.assertEqual(state["status"], "paused")
        self.assertIn("declined", state["error"])
        self.r.start(rid)
        after = self.r.wait(rid)
        self.assertEqual(after["status"], "paused")
        self.assertEqual(after["calls"], state["calls"] + 1)  # New epoch probe only.
        self.assertIn("declined", after["error"])
        self.assertIsNone(after["answer"])
        with self.r.connection(rid) as db:
            self.assertEqual(
                [
                    tuple(r)
                    for r in db.execute("SELECT state,output FROM ev_turns WHERE role='advance'")
                ],
                [("accepted", "REJECT")],
            )

    def test_local_relation_selection_is_bound(self):
        rid, view = self.run_case(
            ["ALFA -> BETA", "ALEX -> ELLA", "ELLA ends at East.", "BETA ends at West."],
        )
        self.assertEqual(view["status"], "complete", view["error"])
        proof = self.projection(rid, "closure")
        self.assertEqual(proof[0][3][0][-1], [1, 4])
        if os.environ.get("MYRMIA_TEST_LEAN"):
            lean.verify_specialization("closure", "kernel", proof, install=False)
        with self.r.connection(rid) as db:
            db.execute("UPDATE ev_turns SET output='A' WHERE role='advance' AND output='B'")
            with self.assertRaisesRegex(ValueError, "relation advance"):
                formal.typed_checks(db)

    def test_stale_generation_in_inner_journal(self):
        rid, view = self.run_case(["ALFA -> BETA", "BETA ends at West."])
        self.assertEqual(view["status"], "complete", view["error"])
        with self.r.connection(rid) as db:
            cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
            key = ledger.secret(self.r, rid)
            answer = view["answer"]
            db.execute("UPDATE ev_authorizations SET stamp=stamp+1")
            # Seal this inconsistent materialized state to get past the outer MAC.
            seal = ledger.outcome_tag(db, key, "complete", answer, None)
            with self.assertRaisesRegex(ValueError, "authorization"):
                with formal_export.frozen(db, cfg, seal, answer, None, key):
                    self.fail("Stale authorization accepted")

    def test_terminal_reply_must_match_grammar_literally(self):
        from myrmia.evidence import validate_reply
        from myrmia.relations import DRAFT

        req = dict(role="conclude", grammar='root ::= "West" | "East" | "UNKNOWN"')
        for value in ("West", "East", "UNKNOWN"):
            validate_reply(req, value)
        for value in (" West ", "west", "Saturn"):
            with self.assertRaisesRegex(ValueError, "Unlisted terminal"):
                validate_reply(req, value)
        validate_reply(dict(req, grammar=DRAFT), " Free response ")

    def test_terminal_writer_must_pick_from_distinct_sources_or_abstain(self):
        class Writer(Script):
            def reply(self, req):
                if req["role"] == "conclude":
                    self.grammar = req["grammar"]
                    return Writer.answer
                return super().reply(req)

        self.r.native_factory = Writer
        for reply, expected in (
            ("West", "complete"),
            # Revision 22+ records a permitted but unsupported alternative
            # as an indeterminate decision. Unlisted values remain malformed.
            ("East", "unresolved"),
            ("North", "paused"),
            ("UNKNOWN", "unresolved"),
        ):
            Writer.answer = reply
            rid, state = self.run_case(["ALFA ends at West.", "BETA ends at East."])
            self.assertEqual(state["status"], expected, state["error"])
            with self.r.connection(rid) as db:
                req = json.loads(
                    db.execute("SELECT request FROM ev_turns WHERE role='conclude'").fetchone()[0]
                )
                self.assertEqual(req["grammar"], 'root ::= "East" | "UNKNOWN" | "West"')
                if expected != "complete":
                    self.assertIsNone(state["answer"])
                    self.assertFalse(
                        db.execute("SELECT 1 FROM ev_turns WHERE role='review'").fetchone()
                    )
            if expected == "unresolved":
                self.assertEqual(state["diagnostic"]["code"], "indeterminate")
            if expected != "paused":
                self.assertEqual(ledger.replay(self.r, rid)["status"], expected)

    def test_unknown_is_not_a_typed_answer(self):
        class Unknown(Script):
            def reply(self, req):
                return "UNKNOWN" if req["role"] == "conclude" else super().reply(req)

        self.r.native_factory = Unknown
        rid, state = self.run_case(["ALFA ends at UNKNOWN."])
        self.assertEqual(state["status"], "unresolved", state["error"])
        self.assertEqual(ledger.replay(self.r, rid)["status"], "unresolved")

    def test_no_formatting_only_payload(self):
        for body in (
            "**Sources**",
            "## Header",
            "[ref]",
            "![alt](photo.png)",
            "—",
            "<hr>",
            "<!-- hidden -->",
            "Section 2",
            "bytes [1, 30)",
            "1.",
            "1) **Sources**",
            "> 4. [ref]",
        ):
            self.assertEqual(formal.payload_words(body), [], body)
        self.assertEqual(formal.payload_words("**Paris** [1]"), ["Paris"])
        self.assertEqual(formal.payload_words("1999"), ["1999"])
        self.assertEqual(formal.payload_words("3.14"), ["3", "14"])

    def test_no_code_or_ambiguous_reply(self):
        for bad in ("x", "sorry", 2**256, -1, {}):
            with self.assertRaises(ValueError):
                lean.literal(bad)
        for bad in ("x | A,A", "x | A ", "x | A\n", "x | B,A", "x | C"):
            with self.assertRaises(ValueError):
                formal.claim(bad, [1, 2])
        self.assertEqual(formal.claim("x | A,B", [9, 3]), ("x", [9, 3]))
        for raw in ('{"i":1,"i":2}', "{}junk", "[NaN]"):
            with self.assertRaises(ValueError):
                formal.strict(raw)
        for bad in ("", "'Myrmia.soundFile' depends on axioms: [sorryAx]"):
            with self.assertRaises(ValueError):
                lean.audit(bad, ("soundFile",))

    def projection(self, rid, prop):
        with self.r.connection(rid) as db:
            cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
            seal, diag = db.execute("SELECT seal,result FROM ev_meta").fetchone()
            answer = db.execute("SELECT answer FROM run").fetchone()[0]
            candidate = formal.commitment(db, answer, diag)
            formal_export.paged(db, ledger.secret(self.r, rid), seal, candidate)
            record = dict(property=prop, anchor=seal, candidate=candidate)
            return formal.project(db, cfg, record, diag)

    def test_comparison_gaps_and_disjoint_intervals(self):
        for docs, goal, code in (
            (["Iris weighs 1 kg."], "Which is heavier: Mira or Iris?", "missing_dependency"),
            (
                ["Iris weighs 1 kg.", "Mira weighs 1 g.", "Iris weighs 2 g."],
                "Which is heavier: Mira or Iris?",
                "disputed",
            ),
            (
                [
                    "Iris was born in 1999.",
                    "Mira was born in 2000.",
                    "Iris was born on 2000-05-11.",
                ],
                "Who was born first, Mira or Iris?",
                "disputed",
            ),
        ):
            rid, state = self.run_case(docs, goal=goal)
            self.assertEqual(state["status"], "unresolved", state["error"])
            self.assertEqual(state["diagnostic"]["code"], code)
            value = self.projection(rid, "diagnostic")
            self.assertEqual(value[-1], value[-2])
            self.assertEqual(bool(value[8]), code == "disputed")
            if os.environ.get("MYRMIA_TEST_LEAN"):
                lean.verify_specialization("diagnostic", "kernel", value, install=False)

    def test_diagnostic_injection_before_seal(self):
        rid, view = self.run_case(["ALFA -> BETA", "unused"])
        self.assertEqual(view["status"], "unresolved", view["error"])
        with self.r.connection(rid) as db:
            for field in ("title", "answer", "attachment", "dependency"):
                with self.assertRaises(ValueError):
                    formal.project_diagnostic(
                        db, {}, {}, dict(view["diagnostic"], **{field: "The destination is West"})
                    )

    def test_live_path_excludes_the_irrelevant_alternative(self):
        originals = ["ALFA -> BETA", "ALEX -> ELLA"]
        for tail, code, spans in [
            ([], "missing_dependency", [1]),
            (["BETA ends at West.", "BETA ends at North."], "disputed", [1, 3, 4]),
        ]:
            rid, view = self.run_case(originals + tail)
            self.assertEqual(view["status"], "unresolved", view["error"])
            self.assertEqual(view["diagnostic"]["code"], code)
            self.assertEqual(view["diagnostic"]["spans"], spans)
            value = self.projection(rid, "diagnostic")
            if os.environ.get("MYRMIA_TEST_LEAN"):
                lean.verify_specialization("diagnostic", "kernel", value, install=False)
            with self.r.connection(rid) as db:
                # The competitor has its own genuine gap, but it is not a live dependency.
                cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
                db.execute("UPDATE ev_turns SET output='B' WHERE role='choose'")
                with self.assertRaisesRegex(ValueError, "Unendorsed local choice"):
                    formal.project_diagnostic(db, cfg, {}, view["diagnostic"])

    def test_untrusted_preseal_handoff(self):
        rid, view = self.run_case(["ALFA -> BETA", "BETA ends at West.", ""])
        self.assertEqual(view["status"], "complete", view["error"])
        self.projection(rid, "closure")
        with self.r.connection(rid) as db:
            db.execute("UPDATE ev_edges SET pos=999 WHERE consumer=1 AND kind='source'")
            with self.assertRaisesRegex(ValueError, "slot"):
                formal.frame(db, db.execute("SELECT * FROM nodes WHERE id=1").fetchone(), [])

    @unittest.skipUnless(os.environ.get("MYRMIA_TEST_LEAN"), "Opt-in offline kernel checks")
    def test_installed_lean(self):
        cases = [
            (
                ["ALFA -> BETA", "BETA ends at West.", ""],
                "answer",
                "Starting at ALFA, what is its destination?",
            ),
            (["ALFA -> BETA"], "answer", "Starting at ALFA, what is its destination?"),
            (
                ["ALFA -> BETA", "ALFA -> GAMMA"],
                "answer",
                "Starting at ALFA, what is its destination?",
            ),
            (
                ["Mira owns the photograph.", "Mira was born in Helsinki."],
                "report",
                "Where was the owner born?",
            ),
        ]
        for docs, fmt, goal in cases:
            rid, view = self.run_case(docs, fmt, goal)
            self.assertIn(view["status"], ("complete", "unresolved"), view["error"])
            for prop in ["diagnostic"] if view["diagnostic"] else ["delivery", "closure"]:
                value = self.projection(rid, prop)
                for mode in formal.MODES:
                    result = lean.verify_specialization(prop, mode, value, install=False)
                    self.assertEqual(len(result["proof"]), 64)
                if fmt == "report":
                    self.assertNotEqual(prop, "diagnostic")


class LeanFailures(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("MYRMIA_TEST_LEAN"), "Opt-in negative kernel checks")
    def test_fresh_structural_defects(self):
        """Bypass integrity checks intentionally to test the inner specifications."""
        import subprocess

        history = (
            3,
            [1, 3],
            9,
            [
                (1, 0, 1, 1, False, [], [], 0),
                (2, 1, 1, 1, True, [1], [1], 1),
                (3, 1, 3, 3, True, [2], [2], 2),
                *((n + 1, 3, 3, 3, True, [n], [n], n) for n in range(3, 9)),
            ],
        )
        frames = [
            (3, False, [1, 2], [1, 2], [4, 4], [4, 4], [(0, 1), (1, 2)]),
            (1, True, [1], [1], [5], [5], [(0, 1)]),
            (2, True, [2], [2], [5], [5], [(0, 1)]),
        ]
        journal = (
            91,
            3,
            3,
            8,
            8,
            [(0, 0), (1, 2)],
            [(0, 0, [(0, 0)], [1]), (1, 2, [(0, 2)], [2])],
            3,
            frames,
            [3, 1, 2],
            history,
        )
        assertion = (4, 1, 3, 8, 8, 1, [2])
        answer = (journal, [1], [4], [assertion])
        support = (
            answer,
            [4],
            [4],
            [(4, 5, True, [2], [2], [], [], [2])],
            [(4, [1, 2], [8], [8])],
            [4],
            True,
            False,
            [],
            [],
        )
        blocker = (1, 1, 7, [2], [5])
        diag = (journal, [1], [], [], 3, [1, 2], [7], [], [], [5], blocker, blocker)

        def put(record, index, value):
            data = list(record)
            data[index] = value
            return tuple(data)

        def broken_tree(frame):
            return put(answer, 0, put(journal, 8, [frame, *frames[1:]]))

        # A complete local tree can still be wrong if it omits an entire owned subtree.
        orphan = put(journal, 8, [(3, False, [1], [1], [4], [4], [(0, 1)]), frames[1]])
        orphan = put(orphan, 9, [3, 1])
        late = put(history, 3, [*history[3][:2], (3, 1, 3, 1, True, [2], [2], 2), *history[3][3:]])
        repeated_frames = [
            put(put(frames[0], 2, [1, 1]), 3, [1, 1]),
            frames[1],
            put(frames[2], 0, 1),
        ]
        repeated = put(put(journal, 8, repeated_frames), 9, [3, 1, 1])
        single = put(blocker, 0, 2)
        empty = put(put(blocker, 3, []), 4, [])
        missing = put(blocker, 4, [99])
        duplicate = put(history, 3, [*history[3][:-1], put(history[3][-1], 7, 2)])
        invalid = {
            "delivery": [
                put(answer, 0, orphan),
                put(answer, 0, repeated),
                put(answer, 0, put(journal, 10, (1, [1], 0, []))),
                put(answer, 0, put(journal, 10, duplicate)),
                put(put(answer, 2, [99]), 3, [put(assertion, 0, 99)]),
                put(answer, 0, put(journal, 10, late)),
                put(answer, 0, put(journal, 4, 9)),
                broken_tree(put(frames[0], 6, [(0, 1), (0, 1)])),
                broken_tree(put(frames[0], 5, [4, 9])),
                broken_tree(put(frames[0], 3, [2, 1])),
                put(answer, 1, [1, 2]),
                put(answer, 3, []),
                put(answer, 3, [put(assertion, 5, 0)]),
                put(answer, 3, [put(assertion, 2, 2)]),
            ],
            "closure": [
                put(support, 1, [4, 6]),
                put(put(support, 1, []), 2, []),
                put(
                    support,
                    3,
                    [
                        (1, 2, True, [1], [1], [], [], [1]),
                        (4, 5, True, [], [], [1], [1], [2]),
                    ],
                ),
                put(support, 3, [put(support[3][0], 1, 99)]),
                put(support, 4, [(4, [1, 2], [99], [99])]),
                put(support, 3, [put(support[3][0], 2, False)]),
                put(support, 3, [put(support[3][0], 5, [9])]),
                put(support, 4, [(4, [1, 2], [8], [])]),
                put(support, 4, [(4, [1], [], [])]),
                put(support, 6, False),
                put(support, 8, [4]),
                put(support, 9, [4]),
            ],
            "diagnostic": [
                put(diag, 1, [2]),
                put(put(put(diag, 8, [5]), 10, single), 11, single),
                put(put(put(diag, 9, []), 10, empty), 11, empty),
                put(put(put(diag, 9, [99]), 10, missing), 11, missing),
                put(diag, 2, [1]),
                put(diag, 3, [7]),
                put(diag, 6, []),
                put(diag, 7, [7]),
                put(diag, 11, put(blocker, 2, 6)),
            ],
        }
        code = Path(lean.__file__).with_name("Ownership.lean").read_text() + "\nopen Myrmia\n"
        for prop, good in (("delivery", answer), ("closure", support), ("diagnostic", diag)):
            for ok, data in [(True, good)] + [(False, bad) for bad in invalid[prop]]:
                kind, _, checker, _ = lean.THEOREMS[prop]
                code += f"example : {checker} ({lean.literal(data)} : {kind}) = {lean.literal(ok)} := by decide +kernel\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Test.lean"
            path.write_text(code)
            result = subprocess.run(
                lean.toolchain(install=False) + ["-DwarningAsError=true", str(path)],
                capture_output=True,
                text=True,
                timeout=60,
                cwd=tmp,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
