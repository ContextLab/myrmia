"""Use deterministic workers to verify what actually enters and leaves every call."""

import io
import json
import unittest
from unittest.mock import patch

from myrmia import ContentReader, ContentTree, LocalChat


def output(text, stop="stop", inputs=64, used=10):
    return dict(text=text, finish=stop, input_tokens=inputs, output_tokens=used)


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.tree = ContentTree(":memory:", page_bytes=32)
        self.addCleanup(self.tree.close)
        self.log = []

    def reader(self, replies, **kw):
        answers = iter(replies)

        def complete(prompt, limit, window):
            value = next(answers)
            return output(value) if isinstance(value, str) else value

        return ContentReader(self.tree, complete, profile="test", record=self.log.append, **kw)

    def test_question_blind_guides_choose_and_reuse(self):
        self.tree.append("file", "note", "original left")
        key = self.tree.append("file", "note", "original right")
        reader = self.reader(["L", "R", "overview", "[2]", "a note", "the answer"])
        reader.index(key)
        self.assertTrue(all("unseen" not in e.get("prompt", "") for e in self.log))
        self.assertEqual(reader.ask(key, "unseen?"), "the answer")
        select = next(e for e in self.log if e["action"] == "choose")
        self.assertIn("file note — R", select["prompt"])
        reads = [e["prompt"] for e in self.log if e["action"] == "read"]
        self.assertEqual(len(reads), 1)
        self.assertIn("original right", reads[0])
        self.assertEqual(self.reader([]).index(key), "overview")
        self.assertEqual(self.log[-1]["action"], "reuse")

    def test_invalid_selection_and_truncation_preserve_all_options(self):
        self.tree.append("file", "a", "text A")
        root = self.tree.append("tool", "b", "text B")
        self.reader(["a", "b", "both"]).index(root)
        for selection in (
            " ",
            "bad",
            "[]",
            "[0]",
            "[8]",
            "[true]",
            "[1,2.0]",
            output("[2]", "length"),
        ):
            self.log.clear()
            self.reader([selection, "a", "b", "both", "result"]).ask(root, "What?")
            opens = [e["key"] for e in self.log if e["action"] == "open"]
            self.assertEqual([self.tree.read(k) for k in opens], [b"text A", b"text B"])

    def test_miss_reopens_omitted_original(self):
        self.tree.append("file", "one", "Earlier")
        root = self.tree.append("file", "two", "Later update")
        reader = self.reader(
            ["guide", "guide", "root", "[1]", "NONE", "MORE", "earlier", "new", "both", "updated"]
        )
        self.assertEqual(reader.ask(root, "What changed?"), "updated")
        actions = [e["action"] for e in self.log]
        self.assertEqual(actions.count("rescan"), 1)
        self.assertEqual(
            [e["path"] for e in self.log if e["action"] == "read"], ["1.1.1", "1.1.1", "1.2.1"]
        )

    def test_empty_root_merge_reopens_skipped_file_even_after_confident_answer(self):
        for name in ("A", "B", "C"):
            root = self.tree.append("file", name, name)
        reader = self.reader(
            [
                "A",
                "B",
                "C",
                "all",
                "[1,2]",
                "a",
                "b",
                "none.",
                "guess",
                "NONE",
                "NONE",
                "evidence",
                "recovered",
            ]
        )
        self.assertEqual(reader.ask(root, "Where?"), "recovered")
        self.assertEqual([e["path"] for e in self.log if e["action"] == "read"][-1], "1.3.1")

    def test_full_scan_even_if_summaries_are_wrong(self):
        root = self.tree.append("prompt", "prompt", "actual evidence")
        self.reader(["wrong"]).index(root)
        self.log.clear()
        self.assertEqual(self.reader(["right", "right"]).ask(root, "Where?", every=True), "right")
        self.assertFalse(any("wrong" in e.get("prompt", "") for e in self.log))

    def test_incomplete_guide_is_not_saved_and_retry_uses_measured_room(self):
        with ContentTree(":memory:", page_bytes=3200) as tree:
            k = tree.append("file", "name", "a" * 3200)
            replies = iter([output("X", "length", 800, 160), output("real")])
            reader = ContentReader(
                tree, lambda *_: next(replies), profile="m", record=self.log.append
            )
            self.assertEqual(reader.index(k), "file name — real")
            attempts = [e for e in self.log if "reply" in e]
            self.assertEqual([e["limit"] for e in attempts], [160, 320])
            self.assertIn("error", attempts[0])
            self.assertEqual(attempts[0]["prompt"], attempts[1]["prompt"])
            self.assertNotIn("X", [e.get("text") for e in self.log])

    def test_budget_error_is_recorded_before_publication(self):
        k = self.tree.append("tool", "sample", "sample")
        reader = self.reader([output("found", inputs=4000)])
        with self.assertRaisesRegex(ValueError, "budget"):
            reader.index(k)
        self.assertIsNone(self.tree.summary(k, reader.profile))
        self.assertIn("error", self.log[-1])
        with self.assertRaisesRegex(ValueError, "fit"):
            reader.answer(k, "a", "x" * 4096)

    def test_long_prompt_extraction_failure_recovers_and_persists(self):
        prompt = "p" * 320 + "\nWhat happened?"

        def complete(prompt, limit, window):
            self.assertLessEqual(len(prompt.encode()) + limit + 256, window)
            if "Opening:" in prompt:
                self.assertIn("What happened?", prompt)
                return output("What happened?")
            if prompt.startswith("Answer the question"):
                return output("answer")
            if prompt.startswith("Extract facts") and "ppppp" in prompt:
                return output("found")
            if prompt.startswith("Combine relevant"):
                return output("found")
            return output("NONE")

        reader = ContentReader(
            self.tree, complete, profile="m", record=self.log.append, window=1200
        )
        self.assertEqual(reader.turn(prompt), "answer")
        actions = [e["action"] for e in self.log]
        self.assertEqual(actions.count("boundaries"), 1)
        self.assertEqual(actions.count("extract"), actions.count("read"))
        self.assertIn("merge", actions)
        self.assertEqual(
            [self.tree.read(s.key) for s in self.tree.sources(self.tree.root)],
            [prompt.encode(), b"answer"],
        )

    def test_large_source_on_smaller_window_is_repartitioned(self):
        with ContentTree(":memory:", page_bytes=12000) as tree:
            root = tree.append("file", "data", "text 三" * 3800)

            def complete(prompt, limit, window):
                self.assertLessEqual(len(prompt.encode()) + limit + 256, window)
                return output("short")

            reader = ContentReader(tree, complete, profile="m", record=self.log.append, window=1400)
            reader.index(root)
            reader.ask(root, "What?", every=True)
            for page in [n for n in tree.walk(root) if n.kind == "page"]:
                seen = set()
                for e in self.log:
                    if e["action"] == "open" and e["key"] == page.key:
                        seen.update(range(e["start"], e["end"]))
                self.assertEqual(seen, set(range(page.size)))

    def test_quotation_checks_cross_page_boundaries(self):
        self.tree.append("file", "a", "." * 30 + "dots are here")
        key = self.tree.append("file", "b", "text")
        self.assertEqual(
            self.tree.check_quotes(key, '“dots are here” or "missing" or "text"'),
            [
                dict(text="dots are here", source=0, offset=30),
                dict(text="missing", source=None, offset=None),
                dict(text="text", source=1, offset=0),
            ],
        )

    def test_turn_uses_prior_history_and_keeps_failed_request(self):
        k = self.tree.append("tool", "tool", "original data")
        reader = self.reader(["note", "answer"])
        reader.turn("Question?", every=True)
        self.assertEqual(self.tree.node(self.tree.root).count, 3)
        self.assertEqual(next(e for e in self.log if e["action"] == "question")["key"], k)
        reader = self.reader([output("", stop="error")])
        with self.assertRaises(ValueError):
            reader.turn("failed?", every=True)
        self.assertEqual(self.tree.node(self.tree.root).count, 4)
        self.assertEqual(self.tree.read(self.tree.source(self.tree.root, 3).key), b"failed?")

    def test_local_adapter_preserves_actual_payload_and_counts(self):
        reply = dict(
            model="local",
            message=dict(content="[2]"),
            prompt_eval_count=32,
            eval_count=3,
            done_reason="stop",
        )
        with patch(
            "myrmia.content_reader.urlopen", return_value=io.BytesIO(json.dumps(reply).encode())
        ) as post:
            result = LocalChat("local").select("read", 96, 4096)
        req = post.call_args.args[0]
        self.assertEqual(json.loads(req.data), result["request"])
        self.assertEqual(result["request"]["format"]["type"], "array")
        self.assertFalse(result["request"]["truncate"])
        self.assertEqual(result["input_tokens"], 32)

    def test_reopen_retrieves_adjacent_words_without_rewriting_quotes(self):
        k = self.tree.append("file", "note", "行 Lost reason. long phrase in text")
        leaf = next(n for n in self.tree.walk(k) if n.kind == "page")
        reading = dict(
            action="read", key=leaf.key, path="1.1.1", reply=output("lost REASON long phrase")
        )
        reader = self.reader(["fixed"])
        self.assertEqual(reader.recheck(k, "why", "wrong", [reading]), "fixed")
        self.assertIn("Lost reason.", self.log[-1]["prompt"])
        self.assertEqual(reader.recheck(k, "why", "wrong", [reading], match_words=False), "wrong")
        with self.assertRaises(ValueError):
            reader.recheck(k, "why", "wrong", [dict(reading, key=k)])

    def test_survey_visits_both_originals_without_hidden_selection(self):
        with ContentTree(":memory:", page_bytes=3000) as tree:
            texts = ["chapter one\n" * 2300, "第二章\n" * 3200]
            for i, text in enumerate(texts):
                root = tree.append("file", str(i), text)

            def model(prompt, limit, window):
                self.assertLessEqual(len(prompt.encode()) + limit + 256, window)
                return output("evidence")

            reader = ContentReader(
                tree, model, profile="test", record=self.log.append, window=16384
            )
            reader.survey(root, "What connects these?")
            calls = [e for e in self.log if e["action"] == "survey"]
            self.assertEqual("".join(tree.read(e["key"]).decode() for e in calls), "".join(texts))
            self.assertLess(len(calls), sum(node.kind == "page" for node in tree.walk(root)))
            self.assertEqual(self.log[-2]["action"], "synthesize")
            for e in calls:
                self.assertIn(tree.read(e["key"]).decode(), e["prompt"])

    def test_oversized_read_guides_do_not_discard_sibling_material(self):
        with ContentTree(":memory:", page_bytes=10) as tree:
            key = tree.append("file", "doc", "a" * 10 + "b" * 10)

            def model(prompt, limit, window):
                return output(
                    "evidence" * 67 if "Factual" in prompt or "<source>" in prompt else "short"
                )

            reader = ContentReader(tree, model, profile="test", window=1600, record=self.log.append)
            reader.index(key)
            self.assertTrue(any(e["action"] == "shorten" for e in self.log))
            self.assertTrue(tree.summary(key, reader.profile))
