"""Offline verification of a restarted conversation. No Ollama required."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from examples.content.audit_relationships import audit
from examples.content.relationships import run
from tests.test_content_reader import output


class OfflineChat:
    def __init__(self, model, timeout):
        self.model = model

    def structured(self, prompt, limit, window, schema):
        result = self(prompt, limit, window, "[]")
        result["request"]["format"] = schema
        return result

    def __call__(self, prompt, limit, window, text="Finished."):
        r = output(text, inputs=len(prompt.encode()) + 23)
        r.update(
            model=self.model,
            request=dict(
                model=self.model,
                think=False,
                truncate=False,
                stream=False,
                messages=[dict(role="user", content=prompt)],
                options=dict(num_ctx=window, num_predict=limit, temperature=0, seed=7),
            ),
        )
        return r


class AuditTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.case = dict(
            id="gallery", sources=[["file", "intro", "Words " * 3500]], request="How many?"
        )
        self.name = "relate-gallery"
        with (
            patch("examples.content.relationships.LocalChat", OfflineChat),
            redirect_stdout(io.StringIO()),
        ):
            self.assertTrue(run(self.folder, self.case, lambda s: len(s.encode()), "relate"))
        self.log = self.folder / (self.name + ".jsonl")

    def audit(self):
        return audit(self.folder, self.name, self.case)

    def change(self, action, mutation):
        events = list(map(json.loads, self.log.read_text().splitlines()))
        mutation(next(e for e in events if e["action"] == action))
        self.log.write_text("".join(json.dumps(e) + "\n" for e in events))

    def test_resume(self):
        first, later = self.audit()["turns"]
        self.assertEqual(first["read_bytes"], 21000)
        self.assertEqual(later["read_bytes"], 21000 + len("How many?Finished."))

    def test_unicode_separators_in_recorded_prompts(self):
        from examples.content.serve import read_run

        case = dict(id="middle", sources=[], request="First\u2028second\u0085third\u2029last")
        with (
            patch("examples.content.relationships.LocalChat", OfflineChat),
            redirect_stdout(io.StringIO()),
        ):
            self.assertTrue(run(self.folder, case, lambda s: len(s.encode()), "relate"))
        self.assertTrue(audit(self.folder, "relate-middle", case)["finished"])
        events = read_run(self.folder, "relate-middle")
        answer = next(e for e in events if e["action"] == "work")
        self.assertIn(case["request"], answer["prompt"])

    def test_answer_without_reply(self):
        events = list(map(json.loads, self.log.read_text().splitlines()))
        i = next(i for i, e in enumerate(events) if e["action"] == "work")
        events.insert(i, dict(action="work", limit=512))
        self.log.write_text("".join(json.dumps(e) + "\n" for e in events))
        with self.assertRaisesRegex(ValueError, "Missing answer reply"):
            self.audit()

    def test_same_writer_allowance(self):
        for window in (4096, 6144, 8192, 9600):
            case = dict(id="pair" + str(window), sources=[], request="What changes?", window=window)
            for mode in ("relate", "single"):
                with (
                    self.subTest(window=window, mode=mode),
                    patch("examples.content.relationships.LocalChat", OfflineChat),
                    redirect_stdout(io.StringIO()),
                ):
                    name = mode + "-" + case["id"]
                    self.assertTrue(run(self.folder, case, lambda s: len(s.encode()), mode))
                    self.assertTrue(audit(self.folder, name, case)["finished"])
                    log = self.folder / (name + ".jsonl")
                    events = list(map(json.loads, log.read_text().splitlines()))
                    answer = next(e for e in events if e["action"] == "work")
                    self.assertEqual(answer["limit"], 512 if window == 4096 else 1200)
                    answer["reply"]["request"]["options"]["num_predict"] = answer["limit"] = 480
                    log.write_text("".join(json.dumps(e) + "\n" for e in events))
                    with self.assertRaisesRegex(ValueError, "Unexpected answer retry"):
                        audit(self.folder, name, case)

    def test_wrong_restart(self):
        self.change("resume", lambda e: e.update(root="missing"))
        with self.assertRaisesRegex(ValueError, "Restart"):
            self.audit()

    def test_extra_text(self):
        def change(e):
            e["prompt"] += "added"
            e["reply"]["request"]["messages"][0]["content"] = e["prompt"]

        self.change("work", change)
        with self.assertRaisesRegex(ValueError, "Changed final"):
            self.audit()

    def test_reading_checks_the_entire_message(self):
        def change(e):
            e["prompt"] += " More text"
            e["reply"]["request"]["messages"][0]["content"] = e["prompt"]

        self.change("gather", change)
        with self.assertRaisesRegex(ValueError, "Changed reading prompt"):
            self.audit()

    def test_gap(self):
        self.change("ranges", lambda e: e.update(ranges=[]))
        with self.assertRaisesRegex(ValueError, "Gap|coverage|Changed reading prompt"):
            self.audit()


class WholeChat(OfflineChat):
    support = 1

    def structured(self, prompt, limit, window, schema):
        text = "[]"
        if "complete user request in the answer field" in prompt:
            text = json.dumps(
                dict(
                    answer="Reviewed.",
                    support=[dict(source=self.support, quote="Words Words Words")],
                )
            )
        r = self(prompt, limit, window, text)
        r["request"]["format"] = schema
        return r


class HistoryTests(unittest.TestCase):
    def exercise(self, source):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name)
        c = dict(
            id="journal",
            sources=[],
            request="Words " * 900,
            more=["Words " * 2650 + "What changed?", "Why?"],
        )
        name = "backed-journal"
        with (
            patch.object(WholeChat, "support", source),
            patch("examples.content.relationships.LocalChat", WholeChat),
            redirect_stdout(io.StringIO()),
        ):
            self.assertTrue(run(path, c, lambda text: len(text.encode()), "backed"))
            self.assertTrue(run(path, c, lambda text: len(text.encode()), "single"))
        for n in [name, "single-journal"]:
            self.assertEqual(len(audit(path, n, c)["turns"]), 3)
        log = path / (name + ".jsonl")
        rows = list(map(json.loads, log.read_text().splitlines()))
        return path, c, name, rows

    def test_check_complete_task(self):
        path, c, name, rows = self.exercise(3)
        self.assertEqual(
            [r["text"] for r in rows if r["action"] == "result"],
            ["Finished.", "Reviewed.", "Reviewed."],
        )
        next(r for r in rows if r["action"] == "citations")["locations"][0]["matches"][0][
            "start"
        ] += 1
        (path / (name + ".jsonl")).write_text("".join(json.dumps(r) + "\n" for r in rows))
        with self.assertRaisesRegex(ValueError, "Changed verification"):
            audit(path, name, c)

    def test_unverified_preserves_draft(self):
        *_, rows = self.exercise(2)
        self.assertEqual([r["text"] for r in rows if r["action"] == "result"], ["Finished."] * 3)
        self.assertEqual(sum(r["action"] == "unverified" for r in rows), 2)

    def test_full_input_allows_two_length_retries_at_small_setting(self):
        class Limited(OfflineChat):
            def __call__(self, prompt, limit, window, text="Finished."):
                result = super().__call__(prompt, limit, window, text)
                if limit < 2048:
                    result.update(finish="length", output_tokens=limit)
                return result

        with (
            TemporaryDirectory() as folder,
            patch("examples.content.relationships.LocalChat", Limited),
            redirect_stdout(io.StringIO()),
        ):
            c = dict(id="retries", request="Can I continue?", sources=[], window=4096)
            self.assertTrue(run(Path(folder), c, lambda s: len(s.encode()), "single"))
            report = audit(Path(folder), "single-retries", c)
            self.assertEqual(report["turns"][0]["calls"], 3)


class AuthorTests(unittest.TestCase):
    def test_original_and_speaker_prompt_both_verified(self):
        class Speaker(OfflineChat):
            def structured(self, prompt, limit, window, schema):
                if "Part to classify" in prompt:
                    text = '[{"category":"request","quote":"Please use the new method."}]'
                elif prompt.startswith("Decide who"):
                    text = '{"author":"sender"}'
                else:
                    text = "[]"
                result = self(prompt, limit, window, text)
                result["request"]["format"] = schema
                return result

        case = dict(
            id="changing",
            request="a " * 2400 + "Please use the new method." + " b" * 2100,
            sources=[],
            window=4096,
        )
        with (
            TemporaryDirectory() as tmp,
            patch("examples.content.relationships.LocalChat", Speaker),
            redirect_stdout(io.StringIO()),
        ):
            folder = Path(tmp)
            name = "relate-changing"
            self.assertTrue(run(folder, case, lambda s: len(s.encode()), "relate"))
            self.assertTrue(audit(folder, name, case)["finished"])
            log = folder / (name + ".jsonl")
            events = list(map(json.loads, log.read_text().splitlines()))
            author = next(e for e in events if e["action"] == "author")
            author["prompt"] += "Extra advice"
            author["reply"]["request"]["messages"][0]["content"] = author["prompt"]
            log.write_text("".join(json.dumps(e) + "\n" for e in events))
            with self.assertRaisesRegex(ValueError, "Changed authorship check"):
                audit(folder, name, case)


class StreamAuditTests(unittest.TestCase):
    def test_short_request_with_oversized_files_and_retried_answer(self):
        class Retry(WholeChat):
            def __call__(self, prompt, limit, window, text="Finished."):
                result = super().__call__(prompt, limit, window, text)
                if prompt.startswith("User goal\n") and limit == 512:
                    result["finish"] = "length"
                return result

        case = dict(
            id="files",
            sources=[["file", "a", "shared notes " * 900]],
            request="What changed?",
            window=4096,
            stream=True,
        )
        with (
            TemporaryDirectory() as tmp,
            patch("examples.content.relationships.LocalChat", Retry),
            redirect_stdout(io.StringIO()),
        ):
            folder = Path(tmp)
            self.assertTrue(run(folder, case, lambda s: len(s.encode()), "relate"))
            name = "relate-files"
            log = folder / (name + ".jsonl")
            rows = list(map(json.loads, log.read_text().splitlines()))
            self.assertNotIn("task", [r["action"] for r in rows])
            self.assertTrue(audit(folder, name, case)["finished"])
            first, _ = [e for e in rows if e["action"] == "work"]
            first.pop("error")
            first["reply"]["finish"] = "stop"
            log.write_text("".join(json.dumps(e) + "\n" for e in rows))
            with self.assertRaisesRegex(ValueError, "Unexpected answer retry"):
                audit(folder, name, case)
            first["prompt"] += " Extra instructions."
            first["reply"]["request"]["messages"][0]["content"] = first["prompt"]
            log.write_text("".join(json.dumps(e) + "\n" for e in rows))
            with self.assertRaisesRegex(ValueError, "Changed final prompt"):
                audit(folder, name, case)

    def test_recovery_requires_every_original_section_and_valid_slices(self):
        class Retry(WholeChat):
            def structured(self, prompt, limit, window, schema):
                result = super().structured(prompt, limit, window, schema)
                if "category" in schema["items"]["properties"] and limit == 512:
                    result["finish"] = "length"
                return result

        case = dict(
            id="long", sources=[], request="Please summarize.\n\n" + "words " * 950, window=4096
        )
        with (
            TemporaryDirectory() as tmp,
            patch("examples.content.relationships.LocalChat", Retry),
            redirect_stdout(io.StringIO()),
        ):
            folder = Path(tmp)
            self.assertTrue(run(folder, case, lambda s: len(s.encode()), "relate"))
            name = "relate-long"
            self.assertTrue(audit(folder, name, case)["finished"])
            log = folder / (name + ".jsonl")
            original = log.read_text()
            for defect in (
                "section",
                "reply",
                "key",
                "slice",
                "task",
                "retry",
                "repeat",
                "kind",
                "name",
            ):
                rows = list(map(json.loads, original.splitlines()))
                a, b, *_ = [i for i, e in enumerate(rows) if e["action"] == "open"]
                task = next(e for e in rows if e["action"] == "task")
                self.assertEqual([e["limit"] for e in rows[a + 1 : b]], [512, 1024])
                if defect == "section":
                    del rows[a:b]
                elif defect == "retry":
                    del rows[a + 1]
                elif defect == "repeat":
                    rows.insert(a + 1, rows[a + 1])
                elif defect in ("kind", "name"):
                    task["slices"][0][defect] = "other"
                elif defect == "reply":
                    del rows[b - 1]
                elif defect == "key":
                    task["key"] = "wrong"
                elif defect == "slice":
                    task["slices"][-1]["end"] += 1
                else:
                    rows.remove(task)
                log.write_text("".join(json.dumps(e) + "\n" for e in rows))
                with self.subTest(defect=defect), self.assertRaises(ValueError):
                    audit(folder, name, case)

    def test_only_first_navigator_message_is_streamed(self):
        case = dict(
            id="stream",
            sources=[["file", "a", "shared notes " * 900]],
            request="Draft a summary.\n\n" + "Words " * 1400,
            more=["What changed?"],
            window=4096,
            stream=True,
        )
        with (
            TemporaryDirectory() as tmp,
            patch("examples.content.relationships.LocalChat", WholeChat),
            redirect_stdout(io.StringIO()),
        ):
            folder = Path(tmp)
            for mode in ("relate", "single"):
                self.assertTrue(run(folder, case, lambda s: len(s.encode()), mode))
                name = mode + "-stream"
                report = audit(folder, name, case)
                self.assertTrue(report["finished"])
                self.assertEqual(len(report["turns"]), 2)
                log = folder / (name + ".jsonl")
                rows = list(map(json.loads, log.read_text().splitlines()))
                prompts = [e for e in rows if e["action"] == "append" and e["kind"] == "prompt"]
                self.assertEqual(
                    [e.get("streamed", False) for e in prompts], [mode == "relate", False]
                )
                for e in prompts:
                    original = log.read_bytes()
                    e["streamed"] = not e.get("streamed")
                    log.write_text("".join(json.dumps(row) + "\n" for row in rows))
                    with self.assertRaisesRegex(ValueError, "Wrong streaming turn"):
                        audit(folder, name, case)
                    e["streamed"] = not e["streamed"]
                    log.write_bytes(original)


class RankingAuditTests(unittest.TestCase):
    def test_compact_comparison_has_the_same_exact_clues(self):
        class Ranking(OfflineChat):
            def structured(self, prompt, limit, window, schema):
                text = "[]"
                if "End of material." in prompt and "the last day in July" in prompt:
                    text = json.dumps(
                        [dict(quote="the last day in July", relation="date", strength="direct")]
                    )
                if "Compare these fallible" in prompt:
                    text = " "
                if "Rank the most useful clues" in prompt:
                    text = '[{"clue":1}]'
                result = self(prompt, limit, window, text)
                result["request"]["format"] = schema
                return result

        case = dict(
            id="rank",
            request="When?",
            sources=[["file", "a", "the last day in July. " + "words " * 4000]],
        )
        with (
            TemporaryDirectory() as tmp,
            patch("examples.content.relationships.LocalChat", Ranking),
            redirect_stdout(io.StringIO()),
        ):
            folder = Path(tmp)
            self.assertTrue(run(folder, case, lambda s: len(s.encode()), "relate"))
            name = "relate-rank"
            self.assertTrue(audit(folder, name, case)["finished"])
            log = folder / (name + ".jsonl")
            data = log.read_text()
            for field in ("format", "messages"):
                rows = list(map(json.loads, data.splitlines()))
                rank = next(e for e in rows if e["action"] == "prioritize")
                request = rank["reply"]["request"]
                if field == "format":
                    request[field]["maxItems"] = 16
                else:
                    rank["prompt"] += "extra"
                    request[field][0]["content"] = rank["prompt"]
                log.write_text("".join(json.dumps(e) + "\n" for e in rows))
                with self.assertRaisesRegex(ValueError, "Changed ranking fallback"):
                    audit(folder, name, case)


class RecoveryChat(OfflineChat):
    """Exhaust the first request part, the first reading and the checklist."""

    correction = "Use the café’s revised opening time."
    failed = None

    def cut(self, result, limit):
        result.update(text="discarded draft", finish="length", output_tokens=limit)
        return result

    def structured(self, prompt, limit, window, schema):
        from myrmia.content_navigator import INSTRUCTIONS, VERDICT, SCAN

        result = super().structured(prompt, limit, window, schema)
        result["request"]["format"] = schema
        if schema == INSTRUCTIONS:
            if self.failed is None:
                self.failed = prompt
            if prompt == self.failed:
                return self.cut(result, limit)
            part = prompt.split("Part to classify\n")[1].split("\nEnd of part")[0]
            direction = self.correction in part
            result["text"] = json.dumps(
                [
                    dict(
                        category="request" if direction else "material",
                        quote=self.correction if direction else "",
                    )
                ]
            )
        elif schema == VERDICT:
            result["text"] = '{"author":"sender"}'
        elif schema == SCAN and "bytes 0.." in prompt:
            return self.cut(result, limit)
        return result

    def __call__(self, prompt, limit, window, text="Finished."):
        result = super().__call__(prompt, limit, window, text)
        if "Preparation only." in prompt:
            return self.cut(result, limit)
        return result


class RecoveryTests(unittest.TestCase):
    def exercise(self, case, chat=RecoveryChat, *, finished=True):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name)
        name = "relate-" + case["id"]
        with (
            patch("examples.content.relationships.LocalChat", chat),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(run(path, case, lambda s: len(s.encode()), "relate"), finished)
        log = path / (name + ".jsonl")
        rows = list(map(json.loads, log.read_text().splitlines()))

        def check(events):
            log.write_text("".join(json.dumps(e) + "\n" for e in events))
            return audit(path, name, case)

        return rows, check

    def paste(self):
        return dict(
            id="paste",
            sources=[],
            window=9600,
            stream=True,
            request="🙂 " * 360 + RecoveryChat.correction + " Opening times " * 1600,
        )

    def test_split_and_skip_keep_originals(self):
        case = self.paste()
        rows, check = self.exercise(case)
        first = check(rows)["turns"][0]
        self.assertEqual(first["split_requests"], 1)
        self.assertEqual(first["skipped_suggestions"], 1)
        self.assertTrue(first["skipped"])
        self.assertEqual(first["read_bytes"], len(case["request"].encode()))
        task = next(e for e in rows if e["action"] == "task")
        a, b = task["confirmed"][0]
        self.assertEqual(case["request"].encode()[a:b].decode(), RecoveryChat.correction)
        self.assertIn(RecoveryChat.correction, task["text"])
        writer = next(e["prompt"] for e in rows if e["action"] == "work")
        self.assertIn(RecoveryChat.correction, writer)
        self.assertNotIn("discarded draft", writer)
        for action in (
            "split_request",
            "skip_suggestions",
            "skip_notes",
            "extract",
            "gather",
            "checklist",
        ):
            with self.subTest(action=action):
                missing = rows.copy()
                del missing[next(i for i, e in enumerate(rows) if e["action"] == action)]
                with self.assertRaises(ValueError):
                    check(missing)
        split = next(i for i, e in enumerate(rows) if e["action"] == "split_request")
        bad = rows.copy()
        bad[split + 1] = dict(bad[split + 1], end=bad[split + 1]["end"] - 5)
        with self.assertRaisesRegex(ValueError, "reread interval"):
            check(bad)
        i = next(i for i, e in enumerate(rows) if e["action"] == "skip_suggestions")
        with self.assertRaisesRegex(ValueError, "completed reader"):
            check(rows[: i + 1] + [dict(rows[i], action="anchor")] + rows[i + 1 :])
        end = next(i for i, e in enumerate(rows) if e["action"] == "gather" and not e.get("error"))
        with self.assertRaisesRegex(ValueError, "completed reader"):
            check(rows[: end + 1] + [dict(rows[end], action="anchor")] + rows[end + 1 :])

    def test_negative_child_verdict_still_requires_completed_check(self):
        from myrmia.content_navigator import VERDICT

        class Negative(RecoveryChat):
            def structured(self, prompt, limit, window, schema):
                result = super().structured(prompt, limit, window, schema)
                if schema == VERDICT:
                    result["text"] = '{"author":"source"}'
                    if limit == 64:
                        return self.cut(result, limit)
                return result

        rows, check = self.exercise(self.paste(), Negative)
        self.assertTrue(check(rows)["finished"])
        i = next(i for i, e in enumerate(rows) if e["action"] == "proposed")
        self.assertEqual([e["limit"] for e in rows[i + 1 : i + 3]], [64, 128])
        with self.assertRaises(ValueError):
            check(rows[:i] + rows[i + 3 :])
        for j in (i + 1, i + 2):
            with self.assertRaises(ValueError):
                check(rows[:j] + rows[j + 1 :])
        rows[i + 2]["reply"]["finish"] = "length"
        with self.assertRaisesRegex(ValueError, "helper outcome"):
            check(rows)

    def test_child_and_author_failures_are_not_skips(self):
        from myrmia.content_navigator import INSTRUCTIONS, VERDICT

        for role in (INSTRUCTIONS, VERDICT):
            for malformed in (
                None,
                '[{"category":"material","quote":""},{}]',
                '[{"category":"request","quote":"lost","category":"material","quote":""}]'
                if role == INSTRUCTIONS
                else '{"author":"sender","author":"source"}',
            ):

                class Broken(RecoveryChat):
                    def structured(self, prompt, limit, window, schema):
                        result = super().structured(prompt, limit, window, schema)
                        if schema == role and self.failed != prompt:
                            if malformed:
                                result["text"] = malformed
                            else:
                                return self.cut(result, limit)
                        return result

                with self.subTest(role=role, malformed=malformed):
                    rows, _ = self.exercise(self.paste(), Broken, finished=False)
                    self.assertEqual(sum(e["action"] == "split_request" for e in rows), 1)
                    self.assertEqual(rows[-1]["action"], "failure")
                    self.assertFalse(any(e["action"] == "work" for e in rows))

    def test_blank_and_bad_helper_responses(self):
        case = dict(
            id="simple",
            sources=[("file", "input", "Details " * 2400)],
            request="What changed?",
            window=9600,
        )
        for change in (
            dict(text="  "),
            dict(text=None),
            dict(finish="unknown"),
            dict(input_tokens=-1),
            dict(output_tokens=True),
            dict(input_tokens=9600),
            dict(output_tokens=9999),
        ):

            class Blank(OfflineChat):
                def structured(self, prompt, limit, window, schema):
                    result = super().structured(prompt, limit, window, schema)
                    result.update(change)
                    return result

            blank = change.get("text") == "  "
            with self.subTest(change=change):
                rows, check = self.exercise(case, Blank, finished=blank)
                if blank:
                    report = check(rows)["turns"][0]
                    self.assertGreater(report["skipped_suggestions"], 0)
                else:
                    self.assertFalse(any(e["action"] == "skip_suggestions" for e in rows))

    def test_labels_can_exceed_room_without_any_readable_text(self):
        for name in ("short", "名字" * 600):
            for size in (2, 1600):
                entries = [("binary", name, b"\xfe\xff"), ("file", name, "")]
                case = dict(id="labels", sources=entries, request="Q" * size, window=4096)
                rows, check = self.exercise(case, OfflineChat)
                self.assertEqual(check(rows)["turns"][0]["calls"], 1)
                prompt = next(e["prompt"] for e in rows if e["action"] == "work")
                self.assertIn(case["request"], prompt)
                if name == "short":
                    self.assertIn("(binary, contents unavailable)", prompt)
                else:
                    self.assertIn("Empty text entries (1). Unavailable binary inputs (1)", prompt)
                    self.assertNotIn(name, prompt)
                    bad = [dict(e, empty=2) if e["action"] == "no_text" else e for e in rows]
                    with self.assertRaisesRegex(ValueError, "Incorrect unavailable sources"):
                        check(bad)
