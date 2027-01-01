"""No real model calls. Check bytes, allowed reads and the history a user gets."""

import io
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from myrmia import ContentReader, ContentTree
from myrmia.content_access import Range
from myrmia.content_claims import ClaimNavigator, _check, _finding, _questions, _write
from myrmia.content_evidence import _ranked, _windows, excerpts, locate, visible
from myrmia.content_reader import _IncompleteReply
from myrmia.content_window import _rank
from myrmia.content_work import Job
from tests.test_content_reader import output


OLD = "Bring the file on Friday."
NEW = "Bring it on Saturday instead."
POINT = dict(
    question="Which date applies?", alternatives="Friday or Saturday", search="Saturday instead"
)
FINDING = dict(finding="Saturday.", quotes=[dict(entry=2, quote=NEW)])


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.tree = ContentTree(":memory:", page_bytes=33)
        self.addCleanup(self.tree.close)
        self.raw = ("é" * 1000 + "\n[Line q] " + NEW + " café aaaaa.").encode()
        for _ in range(2):
            self.root = self.tree.append("file", "f", self.raw.decode())
        key = self.tree.source(self.root, 1).key
        self.r = Range(2, key, 0, len(self.raw), "file", "f")

    def test_occurrence_bounds_and_scope(self):
        pieces = visible(self.tree, self.root, [replace(self.r, ordinal=1), self.r])
        hit = locate(pieces, 2, NEW)
        q = hit["ref"]
        self.assertEqual(q["ordinal"], 2)
        self.assertEqual(self.raw[q["start"] : q["end"]], NEW.encode())
        self.assertIn("[Line q]", hit["before"])
        for i, s in [
            (True, NEW),
            (3, NEW),
            (1, "aaaa"),
            (2, "cafe"),
            (2, "Café"),
            (2, NEW.lower()),
            (2, ""),
        ]:
            with self.assertRaises(ValueError):
                locate(pieces, i, s)
        for r in [
            replace(self.r, ordinal=True),
            replace(self.r, ordinal=0),
            replace(self.r, ordinal=3),
            replace(self.r, start=False),
            replace(self.r, end=1),
            replace(self.r, key=self.root),
            replace(self.r, start=-1),
            replace(self.r, name="other"),
            replace(self.r, end=self.r.end + 1),
        ]:
            with self.assertRaises(ValueError):
                visible(self.tree, self.root, [r])
        with self.assertRaises(ValueError):
            visible(self.tree, self.root, iter([self.r, self.r]))

    def test_clipping_keeps_utf8_and_only_visible_neighbors(self):
        text = "🚲" * 522 + "123" + NEW + "🛶" * 233
        self.tree.append("file", "notes", "前" + text + "後")
        key = self.tree.root
        f = self.tree.source(key, 2)
        ref = Range(3, f.key, 3, f.size - 3, "file", "notes")
        prior = visible(self.tree, key, [ref])
        found = excerpts(None, key, prior, ["Saturday"], lambda p: p, lambda p: True)
        self.assertEqual(found, prior)
        hit = locate(found, 3, NEW)
        self.assertEqual(hit["before"], "🚲" * 35 + "123")
        self.assertEqual(hit["after"], "🛶" * 20)
        for omitted in ["前", "後"]:
            with self.assertRaises(ValueError):
                locate(found, 3, omitted)

    def test_distinct_spans_and_wrong_quote_reject_entire_finding(self):
        at = self.raw.index(NEW.encode())
        a, b = replace(self.r, end=at), replace(self.r, start=at + len(NEW))
        pieces = visible(self.tree, self.root, [a, b])
        with self.assertRaises(ValueError):
            locate(pieces, 2, "q]  café")
        quotes = [dict(entry=2, quote="café"), dict(entry=2, quote=NEW)]
        with self.assertRaises(ValueError):
            _finding(json.dumps(dict(finding="claim", quotes=quotes)), pieces)
        self.assertIsNone(_finding('{"finding":"Uncertain","quotes":[]}', pieces))
        for raw in [
            '{"finding":"bad","finding":"maybe","quotes":[]}',
            "null",
            '{"quotes":null,"finding":"?"}',
        ]:
            with self.assertRaises(ValueError):
                _finding(raw, pieces)

    def test_scope_before_ranking_and_later_updates(self):
        prior = visible(self.tree, self.root, [replace(self.r, end=2000)])
        self.tree.append("prompt", "user", "Saturday instead. Newer.")

        def search(tree):
            return excerpts(
                tree,
                self.root,
                prior,
                ["Saturday instead", "é"],
                lambda pieces: pieces,
                lambda _: True,
            )

        with patch.object(self.tree, "read", side_effect=AssertionError):
            results = search(None)
        self.assertEqual(results, prior)
        found = search(self.tree)
        self.assertIn(NEW.encode(), b"".join(b for _, b in found))
        for r, raw in found:
            self.assertLessEqual(r.ordinal, 2)
            self.assertEqual(raw, self.raw[r.start : r.end])

    def test_narrow_top_hit_before_selecting_a_short_irrelevant_tail(self):
        text = "filler " * 280 + "evidence Fri. " + "old " * 1060
        root = self.tree.append("file", "record", text)
        node = self.tree.source(root, 2)
        ref = Range(3, node.key, 0, node.size, node.kind, node.name)
        for tree, end in [(None, node.size), (self.tree, 150)]:
            prior = visible(self.tree, root, [replace(ref, end=end)])
            found = excerpts(
                tree,
                root,
                prior,
                ["evidence Fri"],
                lambda pieces: pieces,
                lambda pieces: sum(len(raw) for _, raw in pieces) <= 890,
            )
            self.assertEqual(locate(found, 3, "evidence Fri.")["ref"]["start"], 1960)

    def test_invalid_plans(self):
        for v in [None, {}, [POINT] * 7, [dict(POINT, question="")], [dict(POINT, extra=1)]]:
            with self.assertRaises(ValueError):
                _questions(json.dumps(v))

    def test_history_is_evidence_of_what_was_said(self):
        for kind, label, words in (
            ("prompt", "User", "blue door"),
            ("response", "Assistant", "blue door"),
            ("file", "blue door", "appendix"),
        ):
            self.tree.append(kind, label, words)
        full = self.tree.root
        refs = [
            Range(i, node.key, 0, node.size, node.kind, node.name)
            for i, node in enumerate(self.tree.sources(full), 1)
        ]
        prior = visible(self.tree, full, refs)
        order = _ranked(lambda: _windows(prior), ["blue door"])[0]
        ordinary = list(_rank(self.tree, full, "blue door", 16, width=960))
        self.assertEqual([r.ordinal for r in order], [r.ordinal for r in ordinary])
        self.assertEqual([r.ordinal for r in order[:3]], [3, 5, 4])
        for scope in (None, self.tree):
            parts = excerpts(scope, full, prior, ["blue door"], lambda p: p, lambda p: True)
            job = Job("What did the assistant say?")
            self.assertIn("only what the assistant", _check(job, POINT, parts))
            quote = locate(parts, 4, "door")
            msg = _write(job, "red door", [("Color?", dict(finding="blue", evidence=[quote]))])
            self.assertIn("only what the assistant", msg)
            self.assertIn('"kind": "response"', msg)
            self.assertIn('"interpretation": null', msg)
            self.assertIn('"start": 5, "end_exclusive": 9', msg)

    def test_name_abbreviation_survives_ranking_and_composition(self):
        name = "猫" * 85 + "unseen"
        ref = replace(self.r, name=name)
        self.assertNotIn("unseen", ref.label())
        prior = [(ref, self.raw), (replace(self.r, ordinal=3), self.raw)]
        ranks = _ranked(lambda: iter((r, raw.decode()) for r, raw in prior), ["unseen"])
        self.assertEqual(ranks[0][0].ordinal, 3)
        note = _finding(json.dumps(FINDING), prior)
        self.assertNotIn("unseen", _write(Job("Day?"), "Friday", [("Day?", note)]))

    def test_preserves_nearby_line_labels_within_displayed_range(self):
        lead = "[Record J84] " + "A detail. " * 15
        original = ("earlier\n" + lead + NEW).encode()
        r = replace(self.r, end=len(original))
        self.assertEqual(locate([(r, original)], 2, NEW)["before"], lead)
        clipped = [(replace(r, start=22), original[22:])]
        self.assertNotIn("J84", locate(clipped, 2, NEW)["before"])


class Turns(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.tree = ContentTree(":memory:", page_bytes=64)
        self.addCleanup(self.tree.close)
        self.reader = ContentReader(
            self.tree, self.reply, profile="stub", window=4096, record=self.events.append
        )
        self.nav = ClaimNavigator(self.reader)
        self.plan = json.dumps([POINT])
        self.note = json.dumps(FINDING)
        self.cut = None
        self.written = 0

    def reply(self, message, limit, window):
        size = len(message.encode()) + 23
        self.assertLessEqual(size + limit, window)
        if "Preparation only." in message:
            text = "Check time."
        elif message.startswith("Plan evidence"):
            self.assertIn('"alternatives":"...","search":"..."', message)
            text = self.plan
        elif message.startswith("Check one point"):
            self.assertIn('"quotes":[{"entry":1,"quote":"..."}]', message)
            text = self.note
        elif "tentative answer and checks" in message:
            text = "Saturday"
        elif message.startswith("User goal"):
            self.written += 1
            text = "Friday" if self.written == 1 or self.cut == "Friday" else "Maybe Friday."
        elif "category" in message:
            text = '[{"category":"material","quote":""}]'
        else:
            text = "[]"
        if text == self.cut:
            return output("partial", "length", inputs=size, used=limit)
        return output(text, inputs=size)

    def long(self):
        self.tree.append("file", "first", OLD + " Background." * 400)
        self.tree.append("prompt", "User", "[Line 27] " + NEW)

    def events_for(self, action):
        return [e for e in self.events if e["action"] == action]

    def test_direct(self):
        self.assertEqual(self.nav.turn("Day?"), "Friday")
        self.assertFalse(self.events_for("plan"))

    def test_inconsistent_counts_and_changed_provider_even_on_retry(self):
        model = ClaimNavigator(self.reader, count=len)
        for reply in [
            output("[]", inputs=3400),
            output("[]", inputs=1),
            dict(output("[]"), model="unexpected"),
        ]:
            with patch.object(
                self.reader, "complete", side_effect=[output("partial", "length"), reply]
            ):
                with self.assertRaisesRegex(ValueError, "Inconsistent"):
                    model._ask("questions", "id", "plan", "hi")
        self.assertEqual([e["limit"] for e in self.events_for("questions")], [512, 1024] * 3)
        self.assertEqual(self.events_for("questions")[-1]["rejected"]["model"], "unexpected")
        self.assertEqual((model.room, model.limit), (2816, 512))

    def test_surrogate_escaped_filename(self):
        name = b"bad\xff.txt".decode(errors="surrogateescape")
        self.tree.append("file", "first", OLD)
        self.tree.append("file", name, NEW)
        self.nav.turn("Day?")
        self.assertEqual(len([e for e in self.events if "reply" in e]), 1)
        self.assertIn(json.dumps(name), self.events_for("work")[0]["prompt"])
        self.tree.append("file", "background", " Background." * 400)
        self.assertEqual(self.nav.turn("Bring the file on Friday or Saturday?"), "Saturday")
        message = self.events_for("compose")[-1]["prompt"]
        payload = json.loads(message.encode().split(b"\n")[-2])
        self.assertEqual(payload["checks"][0]["excerpts"][0]["name"], name)

    def test_file_and_correction(self):
        self.long()
        self.assertEqual(self.nav.turn("Bring the file on Friday or Saturday?"), "Saturday")
        self.assertEqual(
            self.events_for("work")[-1]["prompt"], self.events_for("alternate")[0]["prompt"]
        )
        self.assertEqual(self.events_for("finding")[0]["status"], "located")
        final = self.events_for("compose")[0]["prompt"]
        self.assertIn("[Line 27]", final)
        self.assertIn(NEW, final)
        refs = list(self.tree.sources(self.tree.root))
        self.assertEqual(len(refs), 4)
        self.assertEqual(self.tree.read(refs[-1].key), b"Saturday")
        self.assertFalse(self.events_for("delivery")[0]["fallback"])
        self.assertFalse(hasattr(self.nav, "_draft_prompt"))

    def test_two_files_prior_reply_and_correction_after_reopening(self):
        with TemporaryDirectory() as folder:
            db = Path(folder) / "history.db"
            with ContentTree(db, page_bytes=64) as tree:
                tree.append("file", "plan", " Background." * 400 + OLD)
                tree.append("file", "list", "Bring the blue folder.")
                tree.append("prompt", "User", OLD)
                tree.append("response", "Assistant", "I will bring it on Friday.")
                old_root = tree.append("prompt", "User", NEW)
            self.note = json.dumps(dict(finding="Saturday", quotes=[dict(entry=5, quote=NEW)]))
            with ContentTree(db) as tree:
                reader = ContentReader(
                    tree, self.reply, profile="stub", window=4096, record=self.events.append
                )
                answer = ClaimNavigator(reader).turn("Bring the file on Friday or Saturday?")
                self.assertEqual(answer, "Saturday")
                self.assertEqual(tree.snapshot(5), old_root)
            with ContentTree(db) as tree:
                entries = list(tree.sources(tree.root))
                self.assertEqual(len(entries), 7)
                self.assertEqual(tree.read(entries[3].key), b"I will bring it on Friday.")
                self.assertEqual(tree.read(entries[-1].key), b"Saturday")
                self.assertEqual(self.events_for("finding")[0]["status"], "located")

    def test_restricted_check_does_not_see_correction_beyond_excerpt(self):
        self.long()
        key = self.tree.snapshot(2)
        first = self.tree.source(key, 0)
        ref = Range(1, first.key, 0, len(OLD), first.kind, first.name)
        nav = ClaimNavigator(self.reader, reopen=False)
        got = nav._deliver(key, "User goal\n" + OLD, Job("Which day?"), [], [ref])
        self.assertEqual(got, "Friday")
        prompt = self.events_for("investigate")[0]["prompt"]
        self.assertIn(OLD, prompt)
        self.assertNotIn(NEW, prompt)
        self.assertEqual(self.events_for("finding")[0]["status"], "invalid")

    def test_empty_second_draft_and_broken_transport(self):
        self.long()

        def respond(message, *args):
            if message.startswith("User goal") and self.written:
                return output(" ")
            if message.startswith("Check one point"):
                raise OSError("service unavailable")
            return self.reply(message, *args)

        with patch.object(self.reader, "complete", respond):
            with self.assertRaisesRegex(OSError, "service unavailable"):
                self.nav.turn("Which day?")
        self.assertEqual(self.events_for("plan")[0]["drafts"], 1)
        self.assertEqual([e["kind"] for e in self.events_for("append")], ["prompt"])

    def test_same_prompt_even_with_checklist(self):
        self.long()
        key = self.tree.snapshot(2)
        node = self.tree.source(key, 1)
        ref = Range(2, node.key, 0, node.size, node.kind, node.name)
        self.nav._deliver(key, "User goal\nWhich day?", Job("Which day?"), [], [ref])
        prompt = self.events_for("alternate")[0]["prompt"]
        self.assertEqual(prompt, self.events_for("work")[-1]["prompt"])
        self.assertIn("Check time.", prompt)

    def test_bad_quote_keeps_first(self):
        self.long()
        self.note = json.dumps(dict(finding="Saturday", quotes=[dict(entry=1, quote=NEW)]))
        self.assertEqual(self.nav.turn("Which day?"), "Friday")
        self.assertEqual(self.events_for("finding")[0]["status"], "invalid")
        self.assertFalse(self.events_for("compose"))

    def test_failure_of_first_draft_never_appends_answer(self):
        self.long()
        self.cut = "Friday"
        with self.assertRaises(_IncompleteReply):
            self.nav.turn("Which day?")
        self.assertEqual([e["kind"] for e in self.events_for("append")], ["prompt"])
        self.assertFalse(hasattr(self.nav, "_draft_prompt"))

    def test_truncated_composition(self):
        self.long()
        self.cut = "Saturday"
        self.assertEqual(self.nav.turn("Bring the file on Friday or Saturday?"), "Friday")
        self.assertEqual([e["limit"] for e in self.events_for("compose")], [512, 1024, 2048])
        self.assertTrue(self.events_for("delivery")[0]["fallback"])

    def test_empty_and_oversized_questions(self):
        self.long()
        self.plan = "[]"
        self.assertEqual(self.nav.turn("Which day?"), "Friday")
        self.written = 0
        self.plan = json.dumps([dict(POINT, question="x" * 2900)])
        self.assertEqual(self.nav.turn("What about now?"), "Friday")
        self.assertEqual(self.events_for("finding")[0]["status"], "no excerpts")

    def test_stream_and_restart(self):
        self.plan = "invalid"
        raw = ("What day?\n\n" + "électricité\n" * 3000).encode()
        self.assertEqual(self.nav.turn_stream(io.BytesIO(raw)), "Friday")
        src = self.tree.source(self.tree.root, 0)
        self.assertEqual(self.tree.read(src.key), raw)
        self.assertTrue(self.events_for("delivery")[0]["fallback"])


if __name__ == "__main__":
    unittest.main()
