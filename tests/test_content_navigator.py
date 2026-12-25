"""Deterministic checks of reading, provenance and unsupported suggestions."""

import json
import unittest

from myrmia import ContentReader, ContentTree
from myrmia.content_navigator import ContentNavigator, _matches, _groups
from myrmia.content_access import spans
from myrmia.content_window import _rank, _join
from tests.test_content_reader import output


class NavigationTests(unittest.TestCase):
    def setUp(self):
        self.tree = ContentTree(":memory:", page_bytes=58)
        self.addCleanup(self.tree.close)
        self.events = []
        self.reader = ContentReader(
            self.tree, self.respond, profile="stub", window=8192, record=self.events.append
        )
        self.worker = ContentNavigator(self.reader)
        self.needle = "The replacement will arrive\non Wednesday."
        self.quoted = "the replacement will arrive on Wednesday"

    def respond(self, prompt, *_):
        if "End of material. Find" in prompt:
            return output(
                json.dumps(
                    [
                        dict(strength="direct", quote=self.quoted, relation="imaginary detail"),
                        dict(strength="related", quote="invented sentence", relation="fake"),
                    ]
                )
            )
        if "Compare these fallible" in prompt:
            return output(
                json.dumps(
                    [
                        dict(clue=1, reason="only a guess", search="morning delivery"),
                        dict(clue=99, reason="bad", search="ghost"),
                    ]
                )
            )
        return output("done")

    def test_words_across_utf8_pages_keep_duplicate_ordinal(self):
        for _ in range(2):
            self.tree.append("file", "a", "🌻" * 13 + self.needle)
        matches = list(_matches(list(spans(self.tree, self.tree.root, 200, 10)), self.quoted))
        self.assertEqual([r.ordinal for r in matches], [1, 2])
        self.assertEqual(matches[0].key, matches[1].key)
        for r in matches:
            self.assertEqual(self.tree.read(r.key, r.start, r.end).decode(), self.needle[:-1])

    def test_overlapping_scan_all_occurrences_and_exact_originals(self):
        for _ in range(2):
            self.tree.append("file", "a", "🌻" * 3000 + self.needle + " 📕" * 1000)
        self.tree.append("tool", "updates", "The morning delivery was canceled.")
        self.worker.turn("What changed?")
        coverage = {}
        for e in self.events:
            if e["action"] != "ranges" or not e["path"].startswith("read"):
                continue
            for r in e["ranges"]:
                self.assertLessEqual(r["start"], coverage.get(r["ordinal"], 0))
                coverage[r["ordinal"]] = r["end"]
        self.assertEqual(
            coverage, {i: s.size for i, s in enumerate(self.tree.sources(self.tree.snapshot(3)), 1)}
        )
        prompt = next(e["prompt"] for e in self.events if e["action"] == "work")
        self.assertIn(self.needle, prompt)
        self.assertIn("morning delivery", prompt)
        self.assertNotIn("imaginary detail", prompt)
        self.assertNotIn("invented sentence", prompt)
        self.assertNotIn("only a guess", prompt)
        self.assertTrue(any(e["action"] == "connect" for e in self.events))
        self.assertTrue(any(e["action"] == "anchor" and not e["matches"] for e in self.events))
        self.assertFalse(
            any(link["via"] == "ghost" for e in self.events for link in e.get("links", []))
        )
        self.assertTrue(
            all(len(e["prompt"].encode()) + 2656 <= 8192 for e in self.events if "prompt" in e)
        )

    def test_without_usable_clues_ordinary_originals_remain_available(self):
        self.tree.append("file", "a", "🌻" * 2800 + " morning delivery was canceled")
        self.reader.complete = lambda *_: output("malformed")
        self.worker.turn("What happened to the morning delivery?")
        self.assertTrue(any(e["action"] == "invalid" for e in self.events))
        self.assertIn(
            "morning delivery was canceled",
            next(e["prompt"] for e in self.events if e["action"] == "work"),
        )

    def test_new_search_requires_text_match_even_in_prompt(self):
        key = self.tree.append("prompt", "Rivers", "Empty search")
        self.assertEqual(list(_rank(self.tree, key, "Rivers", 5, require_match=True)), [])
        self.assertEqual(len(list(_rank(self.tree, key, "empty", 5, require_match=True))), 1)

    def test_recovered_instructions_are_original_and_locatable(self):
        request = (
            "Write a note.\n\n"
            + "α " * 1150
            + "Repeat. Repeat. Use only Friday. "
            + "β " * 1550
            + "\n\nKeep it short."
        )

        def read(prompt, *_):
            if prompt.startswith("Decide who"):
                return output('{"author":"sender"}')
            return output(
                json.dumps(
                    [
                        dict(category="request", quote=q)
                        for q in ("Use only Friday.", "Fabricated.", "Repeat.")
                    ]
                )
            )

        self.reader.complete = read
        self.worker.turn(request)
        event = next(e for e in self.events if e["action"] == "task")
        self.assertIn("Use only Friday.", event["text"])
        self.assertNotIn("Fabricated", event["text"])
        self.assertNotIn("Repeat.", event["text"])
        self.assertTrue(event["text"].endswith("Keep it short."))
        self.assertEqual(len(event["slices"]), 3)
        for r in event["slices"]:
            self.assertIn(request.encode()[r["start"] : r["end"]].decode(), event["text"])

    def test_tables_need_real_links_and_no_mixed_history(self):
        for i in range(2):
            rows = "Code | Name\n" + "".join(f"X{n} | Section {i} item {n}\n" for n in range(180))
            self.tree.append("file", "index", rows)
        self.worker.turn("Look up X109.")
        self.assertIn("linked_rows", [e["action"] for e in self.events])
        self.assertFalse(any(e["action"] == "gather" for e in self.events))
        self.events.clear()
        self.worker.turn("Look up X109 again.")
        self.assertNotIn("linked_rows", [e["action"] for e in self.events])
        self.assertIn("gather", [e["action"] for e in self.events])

    def test_unlinked_tables_read_prose_and_check(self):
        for i in range(2):
            self.tree.append("file", "index", "label | description\n" * 300)
        self.worker.turn("Which item was withdrawn?")
        self.assertIn("gather", [e["action"] for e in self.events])
        self.assertIn("checklist", [e["action"] for e in self.events])

    def test_default_window_keeps_room_for_reading(self):
        self.reader.window = 4096
        self.tree.append("file", "doc", "a normal file " * 1500)
        ContentNavigator(self.reader).turn("Where?")
        self.assertTrue(any(e["action"] == "gather" for e in self.events))
        self.assertTrue(
            all(
                len(e["prompt"].encode()) + e["limit"] + 256 <= 4096
                for e in self.events
                if "prompt" in e
            )
        )

    def test_overlapping_ranges_report_each_occurrence_only_once(self):
        self.tree.append("file", "x", "a" * 21380 + " " + self.needle + " b" * 200)
        worker = ContentNavigator(self.reader, lambda x: len(x.encode()) // 6)
        worker._scan(self.tree.root, "Find the detail")
        matching = [e for e in self.events if e["action"] == "anchor" and e["matches"]]
        self.assertEqual(len(matching), 1)
        self.assertEqual(len(matching[0]["matches"]), 1)

    def test_direct_path(self):
        self.worker.turn("hello")
        self.assertEqual([e["action"] for e in self.events if "prompt" in e], ["work"])
        self.assertEqual(self.tree.read(self.tree.root), b"hellodone")

    def test_short_entries_packed_under_budget(self):
        for _ in range(45):
            self.tree.append("prompt", "User", "🌻" * 16)
        groups = list(_groups(self.tree, self.tree.root, "header", lambda s: len(s.encode()), 2500))
        self.assertEqual(sum(len(b) for b in groups), 45)
        self.assertGreater(len(groups), 1)
        for b in groups:
            self.assertLessEqual(
                len(("header" + "".join(r.label() + t for r, t in b)).encode()), 2500
            )

    def test_multiline_edges_reach_both_readers(self):
        self.reader.window = 16384
        question = "Which appointment moved?"
        condition = "Include the new time."
        request = (
            "The schedule has changed.\n\n"
            + question
            + "\n\n"
            + self.needle
            + "🌍" * 5000
            + "\n\n"
            + condition
            + "\n\nThank you."
        )
        ContentNavigator(self.reader).turn(request)
        for kind in ("gather", "connect", "work"):
            prompts = [e["prompt"] for e in self.events if e["action"] == kind]
            self.assertTrue(prompts, kind)
            for prompt in prompts:
                self.assertIn(question, prompt)
                self.assertIn(condition, prompt)

    def test_edges_cannot_displace_a_middle_correction(self):
        self.reader.window = 4096
        correction = "The corrected address is " + "z" * 530

        def read(prompt, *_):
            if prompt.startswith("Decide who"):
                return output('{"author":"sender"}')
            return output(
                json.dumps([dict(category="request", quote=correction)])
                if "End of part." in prompt
                else "[]"
            )

        self.reader.complete = read
        for i, sep in enumerate(("\n\n", "\r\n\r\n", "\n \t\n")):
            request = "First." + sep + "a" * 2700 + correction + "b" * 2300 + sep + "Last."
            self.tree.append("prompt", "User", request)
            worker = ContentNavigator(self.reader)
            job, _ = worker._recover(request, self.tree.source(self.tree.root, i))
            self.assertIn(correction, job.goal)
            self.assertIn("First.", job.goal)
            self.assertTrue(job.goal.endswith("Last."))
            refs = self.events[-1]["slices"]
            self.assertLessEqual(sum(v["end"] - v["start"] for v in refs), worker.room // 4)

    def test_small_window_paste_preserves_middle_clue(self):
        for window in (4096, 8192):
            with self.subTest(window=window), ContentTree(":memory:") as tree:
                records = []
                date = "The revised date is Wednesday"

                def complete(prompt, *_):
                    if "End of material." in prompt and date in prompt:
                        return output(
                            json.dumps(
                                [dict(quote=date, relation="new schedule", strength="direct")]
                            )
                        )
                    return output("[]")

                reader = ContentReader(
                    tree, complete, profile="stub", window=window, record=records.append
                )
                worker = ContentNavigator(reader)
                worker.turn(
                    "What is the revised date?\n\n"
                    + "a " * 7000
                    + date
                    + " b" * 7000
                    + "\n\nGive the date."
                )
                msg = next(e["prompt"] for e in records if e["action"] == "work")
                self.assertIn(date, msg)
                self.assertTrue(
                    all(
                        len(e["prompt"].encode()) + 256 + e["limit"] <= window
                        for e in records
                        if "prompt" in e
                    )
                )

    def test_long_display_labels_keep_complete_sources_and_ordinals(self):
        names = ["🌍" * 95 + suffix for suffix in "AB"] + ["\u200b" * 75]
        text = "Details of the order. " * 245
        for name in names:
            self.tree.append("file", name, text)
        self.reader.window = 3656
        worker = ContentNavigator(self.reader)
        worker.turn("Which orders changed?")
        seen = {}
        for e in self.events:
            if "prompt" in e:
                self.assertLessEqual(len(e["prompt"].encode()), worker.room)
            if e["action"] == "gather":
                self.assertIn("…", e["prompt"])
            if e["action"] == "ranges" and e["path"].startswith("read"):
                for r in e["ranges"]:
                    n = r["ordinal"]
                    self.assertEqual(r["name"], names[n - 1])
                    self.assertLessEqual(r["start"], seen.get(n, 0))
                    seen[n] = max(r["end"], seen.get(n, 0))
        self.assertEqual(seen, {i: len(text) for i in (1, 2, 3)})
        for i, name in enumerate(names):
            src = self.tree.source(self.tree.root, i)
            self.assertEqual((src.name, self.tree.read(src.key)), (name, text.encode()))

    def test_large_comparison_note_does_not_hide_direct_evidence_or_renumber(self):
        first, second = "今夜は雨です", "明日は晴れ"
        for mixed in (False, True):
            with self.subTest(mixed=mixed), ContentTree(":memory:") as tree:
                events = []
                tree.append("file", "weather", first + " " + second + " More." * 600)
                notes = [dict(quote=first, strength="direct", relation="🌎" * 350)]
                if mixed:
                    notes.append(dict(quote=second, strength="direct", relation="forecast"))

                def respond(prompt, *_):
                    if "End of material." in prompt and first in prompt:
                        return output(json.dumps(notes))
                    return output("[]")

                reader = ContentReader(
                    tree, respond, profile="stub", window=3656, record=events.append
                )
                worker = ContentNavigator(reader)
                worker.turn(("What happens to the weather? " * 30)[:590])
                self.assertEqual([e["clue"] for e in events if e["action"] == "skip_clue"], [1])
                calls = [e["prompt"] for e in events if e["action"] == "connect"]
                self.assertEqual(len(calls), int(mixed))
                if mixed:
                    self.assertIn("Clue 2 ", calls[0])
                    self.assertNotIn("Clue 1 ", calls[0])
                msg = next(e["prompt"] for e in events if e["action"] == "work")
                self.assertIn(first, msg)
                self.assertNotIn("🌎", msg)

    def test_measured_edges_finish_the_request_without_inventing_a_boundary(self):
        self.reader.window = 4096
        self.reader.complete = lambda *_: output("[]")
        worker = ContentNavigator(self.reader, lambda s: (len(s.encode()) + 2) // 3)
        first = "What moved?\r\n\r\n" + "Give both versions. " * 12 + "Use a table."
        last = "Keep the names. " * 14 + "\n\nThanks."
        request = first + "\r\n\r\n" + "🌏" * 4000 + "\n\n" + last
        worker.turn(request)
        for stage in ("gather", "work"):
            prompts = [e["prompt"] for e in self.events if e["action"] == stage]
            self.assertTrue(prompts)
            for prompt in prompts:
                self.assertIn(first, prompt)
                self.assertIn(last, prompt)
                self.assertLessEqual(worker.count(prompt), worker.room)

    def test_finish_paragraphs_preserves_selection_and_checklist_room(self):
        from myrmia.content_access import Range
        from myrmia.content_navigator import _paragraph

        self.reader.window = 4096
        worker = ContentNavigator(self.reader)
        first = "前文\r\n\r\n"
        body = "Folio 12. A 🪻 grew near the station."
        text = first + body + "\n\n" + "x" * 5000
        key = self.tree.append("file", "Note", text)
        src = self.tree.source(key, 0)
        start = len((first + "Folio 12. ").encode())
        end = start + len("A 🪻 grew".encode())
        ref = Range(1, src.key, start, end, "file", "Note")
        self.assertIsNone(_paragraph(self.tree, Range(1, src.key, 2600, 2650, "file", "Note")))

        def combine(ranges):
            return "m" * 2150 + "".join(
                self.tree.read(r.key, r.start, r.end).decode() for r in ranges
            )

        links = []
        done, msg = worker._finish_ranges([ref], combine([ref]), combine, links)
        self.assertEqual(msg, "m" * 2150 + body)
        self.assertEqual(len(links), 2)
        self.assertLessEqual(worker.count(msg), worker.room)
        self.assertEqual(done, [_paragraph(self.tree, ref)])
        for count in (50, worker.room - len("A 🪻 grew".encode())):

            def render(ranges):
                return "m" * count + combine(ranges)[2150:]

            self.assertEqual(
                worker._finish_ranges([ref], render([ref]), render, []), ([ref], render([ref]))
            )

    def test_paragraph_boundary_can_straddle_either_cut(self):
        from myrmia.content_access import Range
        from myrmia.content_navigator import _paragraph

        for i, sep in enumerate(("\n\n", "\r\n\r\n", "\r\n \t\r\n", "\n\n\n")):
            key = self.tree.append("file", "Note", "before" + sep + "focus" + sep + "after")
            src = self.tree.source(key, i)
            for offset in range(len(sep) + 1):
                start = len("before") + offset
                end = len("before" + sep + "focus") + offset
                ref = Range(i + 1, src.key, start, end, "file", "Note")
                self.assertEqual(_paragraph(self.tree, ref), ref)

    def test_source_words_are_available_without_becoming_instructions(self):
        sender = "Change my booking to Friday, please."
        manual = "Enter the old date on the form."
        other = "The note might be obsolete."
        request = (
            "Check this.\n\n"
            + "x " * 1800
            + sender
            + "\n"
            + manual
            + "\n"
            + other
            + " z" * 1800
            + "\n\nThanks."
        )
        self.reader.window = 4096

        def read(prompt, *_):
            if prompt.startswith("Decide who"):
                author = (
                    "sender"
                    if f"⟦{sender}⟧" in prompt
                    else "source"
                    if f"⟦{manual}⟧" in prompt
                    else "unclear"
                )
                return output(json.dumps(dict(author=author)))
            if "Part to classify" in prompt:
                return output(
                    json.dumps([dict(category="request", quote=q) for q in (sender, manual, other)])
                )
            return output("[]")

        self.reader.complete = read
        ContentNavigator(self.reader).turn(request)
        goal = next(e["text"] for e in self.events if e["action"] == "task")
        self.assertIn(sender, goal)
        self.assertNotIn(manual, goal)
        self.assertNotIn(other, goal)
        self.assertTrue(any(manual in e["prompt"] for e in self.events if e["action"] == "gather"))
        self.assertTrue(any(e["action"] == "author" for e in self.events))
        self.assertEqual(self.tree.read(self.tree.snapshot(1)).decode(), request)

    def test_comparison_priority_before_position_with_finite_space(self):
        from unittest.mock import patch
        from myrmia.content_work import Job

        for sentence in ["never use x != 1", "always use x == 1", "never use x != 1"]:
            root = self.tree.append("file", "memo", "x " * 250 + sentence + " y" * 250)
        # The relaxed matcher finds all three. Each distinct occurrence must
        # reopen its own original punctuation and surrounding condition.
        refs = list(_matches(list(spans(self.tree, root, 1400, 20)), "use x 1"))
        self.assertEqual(len(refs), 3)
        self.assertEqual(refs[0].key, refs[-1].key)

        def render(r):
            return r.label() + self.tree.read(r.key, r.start, r.end).decode()

        def choose(order, strengths):
            def compare(*_):
                return output(json.dumps([dict(clue=i, search=str(i), reason="") for i in order]))

            self.reader.complete = compare
            clues = {r: (strength, "") for r, strength in zip(refs, strengths, strict=True)}
            chosen = []
            with (
                patch.object(self.worker, "_scan", return_value=(clues, {})),
                patch("myrmia.content_navigator._rank", wraps=_rank) as search,
            ):
                self.worker._select(Job("Which condition?"), root, chosen, render, 500)
            queries = [c.args[2] for c in search.call_args_list if c.kwargs.get("require_match")]
            self.assertEqual(queries, [str(i) for i in sorted(order, reverse=True)])
            self.assertLessEqual(sum(len(render(r).encode()) for r in _join(chosen)), 500)
            return chosen[0]

        for order in ([1, 2, 3], [2, 3, 1], [3, 2, 1]):
            first = choose(order, ["direct"] * 3)
            self.assertEqual(first.ordinal, order[0])
            condition = "always use x == 1" if order[0] == 2 else "never use x != 1"
            self.assertIn(condition, render(first))
        self.assertEqual(choose([3], ["direct", "related", "related"]).ordinal, 1)
        self.assertEqual(choose([], ["direct"] * 3).ordinal, 3)

    def test_separate_nonshrinking_comparisons_are_not_a_global_ranking(self):
        import re
        from unittest.mock import patch
        from myrmia.content_work import Job

        for i in range(15):
            root = self.tree.append("file", str(i), "a change in the new edition")
        clues = {r: ("direct", "details " * 31) for r, _ in spans(self.tree, root, 128, 10)}

        def select_all(prompt, *_):
            numbers = re.findall(r"^Clue (\d+) ", prompt, re.M)
            return output(json.dumps([dict(clue=int(i), search="", reason="") for i in numbers]))

        self.reader.complete = select_all
        self.worker.room = 1200
        selected = self.worker._connect(root, "What changed?", clues)
        self.assertEqual(set(selected), set(clues))
        self.assertGreater(sum(e["action"] == "connect" for e in self.events), 1)
        self.assertEqual({v["rank"] for v in selected.values()}, {0})
        chosen = []
        with patch.object(self.worker, "_scan", return_value=(clues, {})):
            self.worker._select(Job("What changed?"), root, chosen, lambda r: r.label(), 500)
        self.assertEqual(chosen[0].ordinal, 15)

        # A single overlong list from an adapter without schema enforcement
        # stays bounded. Unselected originals remain available as reading clues.
        self.worker.room = 5500
        brief = dict.fromkeys(clues, ("direct", ""))
        results = self.worker._connect(root, "What changed?", brief)
        self.assertEqual([r.ordinal for r in results], list(range(1, 13)))
        self.assertEqual(len(brief), 15)

    def test_retry_order_only_for_a_failed_direct_comparison(self):
        from myrmia.content_navigator import comparison_header, priority_header

        for note in ["first day", "second day"]:
            root = self.tree.append("file", "days", note)
        refs = [r for r, _ in spans(self.tree, root, 150, 20)]
        for bad in (
            "   ",
            "[]",
            "{}",
            "[",
            '[{"clue":true,"search":"","reason":""}]',
            '[{"clue":0,"search":"","reason":""}]',
        ):
            for strength in ("related", "direct"):
                self.events.clear()
                texts = iter([bad, '[{"clue":false},{"clue":2},{"clue":2},{"clue":5}]'])
                self.reader.complete = lambda *_: output(next(texts))
                order = self.worker._connect(root, "When?", dict.fromkeys(refs, (strength, "")))
                retry = strength == "direct" and not bad.strip()
                self.assertEqual(list(order), refs[1:] if retry else [])
                calls = [e for e in self.events if "reply" in e]
                self.assertEqual(len(calls), 2 if retry else 1)
                if len(calls) == 2:
                    self.assertEqual(calls[1]["action"], "prioritize")
                    self.assertEqual(
                        calls[0]["prompt"].removeprefix(comparison_header("When?")),
                        calls[1]["prompt"].removeprefix(priority_header("When?")),
                    )
        self.events.clear()
        self.reader.complete = lambda *_: output('[{"clue":1,"reason":"useful","search":"day"}]')
        chosen = self.worker._connect(root, "When?", dict.fromkeys(refs, ("direct", "")))
        self.assertEqual(list(chosen), refs[:1])
        self.assertEqual([e["action"] for e in self.events], ["connect"])

    def test_truncated_rankings_are_never_used_and_do_not_end_the_turn(self):
        self.tree.append("file", "weather", "On Friday the rain finally stopped. " + "sun " * 3500)
        self.reader.window = 4096
        clue = dict(
            quote="On Friday the rain finally stopped", relation="Weather", strength="direct"
        )

        def respond(prompt, limit, window):
            if "End of material" in prompt:
                return output(json.dumps([clue]))
            if "Compare these fallible" in prompt or "Rank the most useful" in prompt:
                return output(
                    '[{"clue":1,"reason":"wrong","search":"discard"}]',
                    stop="length",
                    inputs=2600,
                    used=limit,
                )
            return output("Finished.")

        self.reader.complete = respond
        self.assertEqual(ContentNavigator(self.reader).turn("When did it rain?"), "Finished.")
        for action in ("connect", "prioritize"):
            calls = [e for e in self.events if e["action"] == action]
            self.assertEqual([e["limit"] for e in calls], [512, 1024])
            self.assertEqual(calls[0]["prompt"], calls[1]["prompt"])
            self.assertTrue(all(e.get("error") for e in calls))
        chosen = next(
            e for e in self.events if e.get("path") == "answer" and e["action"] == "ranges"
        )
        self.assertFalse(
            any(link["via"] in ("selected clue", "discard") for link in chosen["links"])
        )
        self.assertIn(
            clue["quote"], next(e["prompt"] for e in self.events if e["action"] == "work")
        )

    def test_ranking_recovery_never_hides_other_errors(self):
        self.reader.complete = lambda *_: output("[]", inputs=8192)
        with self.assertRaisesRegex(ValueError, "Over-budget"):
            self.reader._call("connect", None, "compare", "input", 500)
        self.reader.complete = lambda *_: output("[]", stop="length")
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.reader._call("work", None, "1", "input", 1400)

        def unavailable(*_):
            raise OSError("unavailable")

        self.reader.complete = unavailable
        with self.assertRaisesRegex(OSError, "unavailable"):
            self.reader._call("prioritize", None, "compare", "input", 500)

    def test_compact_ranking_keeps_global_numbers_in_later_batches(self):
        import re

        for i in range(12):
            root = self.tree.append("file", str(i), "a prediction for tomorrow")
        clues = {r: ("direct", "details " * 31) for r, _ in spans(self.tree, root, 128, 10)}
        offered = []

        class Batches:
            def structured(self, prompt, limit, window, schema):
                ids = [int(n) for n in re.findall(r"^Clue (\d+) ", prompt, re.M)]
                if "Compare these fallible" in prompt:
                    return output(" ")
                offered.append((ids, schema["items"]["properties"]["clue"]["enum"]))
                return output(json.dumps([dict(clue=i) for i in ids]))

        self.reader.complete = Batches()
        self.worker.room = 1200
        result = self.worker._connect(root, "What changed?", clues)
        self.assertGreater(len(offered), 1)
        self.assertEqual(set(result), set(clues))
        self.assertEqual([i for _, ids in offered for i in ids], list(range(1, 13)))
        for ids, allowed in offered:
            self.assertEqual(ids, allowed)
