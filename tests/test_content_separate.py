"""Keep positions, roles and priorities intact across short independent readings."""

from dataclasses import asdict, replace
from io import BytesIO
import json
from unittest import TestCase

from myrmia import ContentReader, ContentTree
from myrmia.content_access import Range
from myrmia.content_reader import _IncompleteReply
from myrmia.content_separate import (
    FACTS,
    SeparateNavigator,
    _choose,
    _groups,
    _observations,
    _writing,
)
from myrmia.content_work import Job
from tests.test_content_decisions import Provider, CHANGE
from tests.test_content_reader import output


def statements(*quotes):
    return json.dumps([dict(quote=q, statement="tentative") for q in quotes])


class Positions(TestCase):
    def setUp(self):
        data = "café −7°C aaa".encode()
        self.first = Range(1, "a", 5, 5 + len(data), "file", "weather")
        self.second = replace(self.first, ordinal=2, kind="response")
        self.bank = [(self.first, data), (self.second, data.replace(b"7", b"8"))]

    def test_count_overlaps_and_repeats_outside_group(self):
        rows, status = _observations(
            statements("aa", "café", "−7°C", "−8°C"), self.bank[:1], self.bank
        )
        self.assertEqual(status, ["invalid here", "also elsewhere", "located", "invalid here"])
        self.assertEqual(
            rows,
            [
                dict(
                    ref=asdict(replace(self.first, start=11, end=18)),
                    quote="−7°C",
                    statement="tentative",
                )
            ],
        )
        self.assertEqual(
            _observations(statements("café"), self.bank, self.bank), ([], ["invalid here"])
        )

    def test_response_and_absent_text(self):
        rows, status = _observations(statements("−8°C", "aaa café"), self.bank, self.bank)
        self.assertEqual(status, ["located", "invalid here"])
        self.assertIsNone(rows[0]["statement"])
        msg = _writing(Job("Day?"), rows)
        self.assertIn("−8°C", msg)
        self.assertIn('"kind": "response"', msg)
        self.assertNotIn("tentative" + '"', msg)
        self.assertIn('"interpretation": null', msg)

    def test_invalid_text_and_schema(self):
        for text in (
            None,
            "not JSON",
            "{}",
            statements(*(["−7°C"] * 5)),
            '[{"statement":"a","quote":"a","quote":"−7°C"}]',
        ):
            rows, status = _observations(text, self.bank, self.bank)
            self.assertFalse(rows)
            self.assertTrue(status)
        for q in [[], None, False, "", " ", "\ud800"]:
            rows, status = _observations(statements(q, "−7°C"), self.bank, self.bank)
            self.assertEqual(status, ["invalid here", "located"])
            self.assertEqual(len(rows), 1)

    def test_no_crossing_gap(self):
        parts = [(replace(self.first, end=6), b"a"), (replace(self.first, start=9, end=10), b"b")]
        self.assertEqual(_observations(statements("ab"), parts, parts), ([], ["invalid here"]))

    def test_priority_and_duplicates_before_sorting(self):
        a, b = _observations(statements("−7°C", "−8°C"), self.bank, self.bank)[0]
        picked, decisions = _choose([[None, a], [b, b]], lambda rows: len(rows) == 1)
        self.assertEqual(picked, [b])
        self.assertEqual([d["status"] for d in decisions], ["included", "too large", "duplicate"])
        self.assertEqual(_choose([[b], [a]], lambda rows: True)[0], [a, b])
        self.assertEqual(_choose([[b, a]], lambda rows: b not in rows)[0], [a])

    def test_split_both_schedules_if_interleaving_overflows(self):
        bank = [(self.first, n) for n in (9, 1, 1)] + [(self.second, n) for n in (1, 9, 1)]

        def size(group):
            return sum(n for r, n in group)

        self.assertIsNone(_groups(bank, size, 8))
        separate, mixed = _groups(bank, size, 12)
        self.assertEqual(separate, [bank[:1], bank[1:3], bank[3:]])
        self.assertEqual(mixed, [bank[j::3] for j in range(3)])
        self.assertEqual(
            _groups([(self.first, 2500)], size, 2816),
            ([[(self.first, 2500)]], [[(self.first, 2500)]]),
        )


class Turns(TestCase):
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
        self.invalid = False
        self.cut = False

    def structured(self, prompt, limit, window, schema):
        n = len(prompt.encode()) + 23
        self.assertLessEqual(n + limit, window)
        if schema == FACTS:
            if limit == 512:
                return output("partial", "length", inputs=n, used=limit)
            text = statements(CHANGE) if not self.invalid and CHANGE in prompt else "[]"
        elif schema is not None:
            if "strength" in str(schema) and CHANGE in prompt:
                text = json.dumps([dict(quote=CHANGE, relation="Schedule", strength="direct")])
            else:
                text = "[]"
        elif self.cut:
            return output("partial", "length", inputs=n, used=limit)
        else:
            text = "New answer."
        return output(text, inputs=n)

    def rows(self, action):
        return [e for e in self.events if e["action"] == action]

    def test_retry_then_answer_only(self):
        worker = SeparateNavigator(self.reader)
        self.assertEqual(worker.turn_stream(BytesIO(b"Which day?")), "New answer.")
        self.assertTrue(self.rows("study_group")[0]["error"])
        self.assertEqual(self.rows("study_group")[1]["limit"], 1024)
        self.assertEqual(self.rows("combine")[0]["records"][0]["ref"]["ordinal"], 2)
        prompt = self.rows("work")[0]["prompt"]
        self.assertIn(CHANGE, prompt)
        self.assertIn('"entry": 2', prompt)
        self.assertNotIn("partial", prompt)
        self.assertEqual([e["kind"] for e in self.rows("append")], ["prompt", "response"])
        self.assertFalse(hasattr(worker, "_chosen"))

    def test_empty_records_reuse_excerpts(self):
        self.invalid = True
        SeparateNavigator(self.reader, interleaved=True).turn("Which day?")
        self.assertTrue(self.rows("combine")[0]["fallback"])
        self.assertIn("Ordered excerpts", self.rows("work")[0]["prompt"])
        self.assertIn(CHANGE, self.rows("work")[0]["prompt"])

    def test_failed_final_never_appends(self):
        self.cut = True
        with self.assertRaises(_IncompleteReply):
            SeparateNavigator(self.reader).turn("Which day?")
        self.assertEqual([e["kind"] for e in self.rows("append")], ["prompt"])
        with self.assertRaises(TypeError):
            SeparateNavigator(self.reader, interleaved=1)
