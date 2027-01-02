"""Small deterministic checks for experimental ways to finish a reading."""

from dataclasses import replace
from io import BytesIO
import json
import unittest

from myrmia import ContentTree, ContentReader
from myrmia.content_access import Range
from myrmia.content_collected import CollectedNavigator, _ordered, _edges, _message, _pack, _lost
from myrmia.content_verified import QuoteNavigator, _finding, QUESTIONS, FINDING
from myrmia.content_work import Job
from myrmia.content_reader import _IncompleteReply
from tests.test_content_reader import output

POINT = dict(question="Which day?", alternatives="Friday or Saturday", search="Schedule")
CHANGE = "Saturday instead"


class Pieces(unittest.TestCase):
    def setUp(self):
        self.tree = ContentTree(":memory:", page_bytes=33)
        self.addCleanup(self.tree.close)
        self.data = ("café" * 18 + " −7°C about x>=19. " + "aaa").encode()
        for _ in range(2):
            self.key = self.tree.append("prompt", "txt", self.data.decode())
        node = self.tree.source(self.key, 0)
        self.ref = Range(1, node.key, 0, len(self.data), "prompt", "txt")
        self.other = replace(self.ref, ordinal=2)

    def part(self, text):
        at = self.data.index(text.encode())
        return replace(self.ref, start=at, end=at + len(text.encode()))

    def test_next_to_multibyte_sign_and_comparison(self):
        def expand(r):
            p = _edges(self.tree, r)
            return self.data[p.start : p.end].decode()

        self.assertEqual(expand(self.part("7")), "−7°")
        self.assertEqual(expand(self.part("19")), ">=19.")
        self.assertEqual(expand(self.ref), self.data.decode())

    def test_order_and_gaps(self):
        a, b = self.part("7"), self.part("19")
        text = _message(Job("Calculate."), self.tree, self.key, [a, b, self.other])
        self.assertIn("[1 prompt 'txt']\n…\n7\n…\n19\n…\n\n[2 prompt 'txt']", text)
        self.assertEqual(text.count(self.data.decode()), 1)
        self.assertEqual(
            _ordered([self.ref, self.other], [self.other, b, a]), [self.other, self.ref]
        )
        with self.assertRaises(ValueError):
            _ordered([self.ref], [self.other])

    def test_reject_different_occurrence_or_overlapping_repeat(self):
        p = [(self.ref, self.data)]
        for quotes, pieces in [
            (["7", "19"], p + [(self.other, self.data)]),
            (["7", "aa"], p),
            (["7", ""], p),
            (["7", "19", "x", "aaa"], p),
            ([{"entry": 1, "quote": "7"}], p),
            (["7", "7X"], p),
            (["719"], [(self.part("7"), b"7"), (self.part("19"), b"19")]),
        ]:
            with self.subTest(quotes=quotes), self.assertRaises(ValueError):
                _finding(json.dumps(dict(finding="yes", quotes=quotes)), pieces)
        self.assertIsNone(_finding('{"finding":"unknown","quotes":[]}', p))
        result = _finding('{"finding":"yes","quotes":["−7","19"]}', [(self.other, self.data)])
        self.assertEqual([i["ref"]["ordinal"] for i in result["evidence"]], [2, 2])
        self.assertEqual(result["evidence"][0]["ref"]["start"], self.data.index("−7".encode()))

    def test_lost_ranges_are_exact_and_occurrence_specific(self):
        retained = [
            replace(self.ref, start=2, end=3),
            replace(self.ref, start=6, end=8),
            self.other,
        ]
        self.assertEqual(
            [(p.ordinal, p.start, p.end) for p in _lost([self.ref, self.other], retained)],
            [(1, 0, 2), (1, 3, 6), (1, 8, self.ref.end)],
        )

    def test_skip_oversized_then_add_later(self):
        first = replace(self.ref, end=51)
        later = self.part("7")
        new = replace(self.other, end=8)

        def fits(rows):
            return sum(r.end - r.start for r in rows) <= 52

        self.assertEqual(_pack([first, later], [new], fits), ([later, new], [False, True], None))
        self.assertEqual(_pack([first], [self.other], fits), ([first], [], "direct overflow"))
        self.assertEqual(_pack([self.ref], [new], fits), ([self.ref], [], "ordinary overflow"))
        self.assertEqual(_pack([later], [later], fits), ([later], [], None))


class Provider:
    def __init__(self, structured):
        self.structured = structured

    def __call__(self, prompt, limit, window):
        return self.structured(prompt, limit, window, None)


class Turns(unittest.TestCase):
    def setUp(self):
        self.tree = ContentTree(":memory:", page_bytes=80)
        self.addCleanup(self.tree.close)
        self.tree.append("file", "schedule", "Friday. " + "Past notes. " * 480)
        self.tree.append("prompt", "User", "Schedule: " + CHANGE + ".")
        self.events = []
        self.reader = ContentReader(
            self.tree,
            Provider(self.structured),
            profile="stub",
            window=4096,
            record=self.events.append,
        )
        self.plan = [POINT]
        self.quotes = [CHANGE]
        self.cut = False

    def structured(self, prompt, limit, window, schema):
        n = len(prompt.encode()) + 23
        self.assertLessEqual(n + limit, window)
        if schema == QUESTIONS:
            self.assertIn("one to six", prompt)
            self.assertEqual(schema["minItems"], 1)
            text = json.dumps(self.plan)
        elif schema == FINDING:
            text = json.dumps(dict(finding="Saturday", quotes=self.quotes))
        elif schema is not None:
            if "strength" in str(schema) and CHANGE in prompt:
                text = json.dumps([dict(quote=CHANGE, relation="Schedule", strength="direct")])
            else:
                text = "[]"
        elif "tentative answer and checks" in prompt:
            self.assertIn('"entry": 2', prompt)
            text = "Saturday."
        elif "Ordered excerpts" in prompt:
            self.assertNotIn("tentative", prompt)
            if self.cut:
                return output("partial", "length", inputs=n, used=limit)
            text = "New answer."
        else:
            text = "Friday."
        return output(text, inputs=n)

    def rows(self, action):
        return [e for e in self.events if e["action"] == action]

    def test_collect_uses_first_scan_and_latest_text(self):
        nav = CollectedNavigator(self.reader)
        self.assertEqual(nav.turn_stream(BytesIO(b"Which day?")), "New answer.")
        self.assertTrue(self.rows("collect")[0]["direct"])
        self.assertIn(CHANGE, self.rows("work")[-1]["prompt"])
        self.assertEqual(len(self.rows("work")), 1)
        self.assertFalse(self.rows("alternate"))
        self.assertFalse(hasattr(nav, "_chosen"))
        self.assertEqual([e["kind"] for e in self.rows("append")], ["prompt", "response"])

    def test_control_never_exposes_drafts(self):
        CollectedNavigator(self.reader, include_direct=False).turn("When?")
        self.assertFalse(self.rows("collect")[0]["direct"])
        final = [e for e in self.rows("ranges") if e["path"] in ("answer", "collected")]
        self.assertEqual(final[0]["ranges"], final[1]["ranges"])
        self.assertFalse(self.rows("checklist"))

    def test_cutoff_preserves_request_alone(self):
        self.cut = True
        with self.assertRaises(_IncompleteReply):
            CollectedNavigator(self.reader).turn("When?")
        self.assertGreater(len(self.rows("work")), 1)
        self.assertEqual([e["kind"] for e in self.rows("append")], ["prompt"])

    def test_whole_check_posts_only_final_answer(self):
        self.assertEqual(QuoteNavigator(self.reader).turn("Which day?"), "Saturday.")
        self.assertEqual(len(self.rows("append")), 2)
        self.assertFalse(self.rows("delivery")[0]["fallback"])
        self.assertEqual(self.rows("finding")[0]["result"]["evidence"][0]["ref"]["ordinal"], 2)

    def test_invalid_plan_keeps_first(self):
        self.plan = []
        self.assertEqual(QuoteNavigator(self.reader).turn("Which day?"), "Friday.")
        self.assertEqual(self.rows("skip_check")[-1]["reason"], "invalid questions")
        self.assertFalse(self.rows("investigate"))

    def test_restricted_rejects_bad_quote(self):
        self.quotes.append("not in text")
        self.assertEqual(QuoteNavigator(self.reader, reopen=False).turn("Which day?"), "Friday.")
        self.assertEqual(self.rows("finding")[0]["status"], "invalid")
        self.assertFalse(self.rows("compose"))

    def test_correction_only_in_pinned_tree(self):
        key = self.tree.root
        self.tree.append("prompt", "User", "Future change")
        source = self.tree.source(key, 0)
        seen = Range(1, source.key, 0, 7, source.kind, source.name)
        for reopen, expected in [(False, "Friday."), (True, "Saturday.")]:
            worker = QuoteNavigator(self.reader, reopen=reopen)
            result = worker._deliver(key, "User goal\nFriday.", Job("Which day?"), [], [seen])
            self.assertEqual(result, expected)
            inquiry = self.rows("investigate")[-1]["prompt"]
            self.assertEqual(CHANGE in inquiry, reopen)
            self.assertNotIn("Future change", inquiry)

    def test_writer_rejects_invalid_receipt(self):
        for change in [dict(model="wrong"), dict(input_tokens=1), dict(input_tokens=3450)]:

            def invalid(prompt, limit, window, schema):
                result = self.structured(prompt, limit, window, schema)
                if "Ordered excerpts" in prompt:
                    result.update(change)
                return result

            self.reader.complete = Provider(invalid)
            with self.assertRaisesRegex(ValueError, "Inconsistent model"):
                CollectedNavigator(self.reader, lambda s: len(s.encode())).turn("Which day?")
            self.assertNotIn("response", [e["kind"] for e in self.rows("append")])

    def test_direct_match_survives_when_selection_drops_it(self):
        payload = "Early clue. " + "quiet " * 290 + "Late clue. " + "quiet " * 290
        seen = []
        for direct in [False, True]:
            with ContentTree(":memory:", page_bytes=80) as tree:
                for i in range(5):
                    tree.append("file", f"source {i}", payload.replace("Early", f"Early {i}"))

                def answer(prompt, limit, window, schema):
                    if schema and "strength" in str(schema):
                        matches = [f"Early {j} clue" for j in range(5)] + ["Late clue"]
                        rows = [
                            dict(quote=m, relation="timing", strength="direct")
                            for m in matches
                            if m in prompt
                        ]
                        return output(json.dumps(rows), inputs=len(prompt.encode()) + 23)
                    return self.structured(prompt, limit, window, schema)

                reader = ContentReader(
                    tree, Provider(answer), profile="stub", window=4096, record=self.events.append
                )
                CollectedNavigator(reader, include_direct=direct).turn("Give the sequence.")
                seen.append(self.rows("work")[-1]["prompt"])
        self.assertNotIn("Early 0 clue", seen[0])
        self.assertIn("Early 0 clue", seen[1])
