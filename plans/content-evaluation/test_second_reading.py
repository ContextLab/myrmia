import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from myrmia import ContentTree
from second_reading import frame, missing, originals, readings, surroundings


def count(text):
    return len(text.encode())


class SecondReading(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "book.db"

    def test_order_history_unicode_and_repeat(self):
        body = "Hi 😀冷a\u0301\t!\r\n" * 80
        with ContentTree(self.path, page_bytes=5, fanout=2) as tree:
            tree.append("file", "book", body)
            tree.append("binary", "unused", b"\xff")
            tree.append("file", "book", body)
            tree.append("prompt", "empty", "")
            tree.append("response", "old", "Monday")
            root = tree.append("prompt", "later", "Tuesday instead")
            tree.append("response", "new", "exclude me")
            goal, draft = "When?", "Monday."
            limit = sum(map(count, frame(goal, draft))) + 96

            def replay(db):
                return list(readings(db, root, goal, draft, originals(db, root), count, room=limit))

            first = replay(tree)
            self.assertGreater(len(first), 5)
            restored = {}
            for msg in first:
                self.assertLessEqual(msg.tokens, limit)
                self.assertEqual(count(msg.prompt), msg.tokens)
                self.assertIn(goal, msg.prompt)
                self.assertIn(draft, msg.prompt)
                self.assertNotIn("exclude me", msg.prompt)
                for r in msg.ranges:
                    value = tree.read(r.key, r.start, r.end)
                    self.assertIn(r.label() + value.decode(), msg.prompt)
                    old = restored.get(r.ordinal, b"")
                    self.assertLessEqual(r.start, len(old))
                    self.assertGreater(r.end, len(old))
                    self.assertEqual(old[r.start :], value[: len(old) - r.start])
                    restored[r.ordinal] = old[: r.start] + value
            self.assertEqual(
                restored, {1: body.encode(), 3: body.encode(), 5: b"Monday", 6: b"Tuesday instead"}
            )
        with ContentTree(self.path) as reopened:
            self.assertEqual(first, replay(reopened))

    def test_anchors_do_not_jump_occurrences(self):
        with ContentTree(self.path, page_bytes=13) as db:
            text = "文" * 1000
            db.append("file", "name", text)
            root = db.append("file", "name", text)
            a, b = originals(db, root)
            f = replace(b, start=1200, end=1203)
            g = replace(b, start=1299, end=1302)
            seen = [a, replace(b, start=1299, end=1302)]
            self.assertEqual(list(missing(db, root, seen, [f, g, f])), [f])
            self.assertEqual(
                surroundings(db, root, [a], [g, f, g]), [replace(b, start=561, end=1941)]
            )
            self.assertEqual(surroundings(db, root, [a, b], [g, f]), [])
            for bad in [
                replace(f, start=1199),
                replace(f, name="wrong"),
                replace(f, key="other"),
                replace(f, end=9999),
                replace(f, start=True),
            ]:
                with self.assertRaises(ValueError):
                    list(missing(db, root, [a, b], [bad]))
            with self.assertRaises(ValueError):
                list(readings(db, root, "ask", "draft", [g, f], count))

    def test_room_is_for_final_message(self):
        with ContentTree(self.path) as db:
            root = db.append("prompt", "User", "a😀b")
            (r,) = originals(db, root)
            frame_size = sum(map(count, frame("goal", "draft")))

            def run(room, cost=count):
                return list(readings(db, root, "goal", "draft", [r], cost, room=room))

            for size in [frame_size - 1, frame_size, frame_size + count(r.label()) + 2]:
                with self.assertRaises(ValueError):
                    run(size)
            pages = run(frame_size + count(r.label()) + 4)
            self.assertEqual(
                [(p.ranges[0].start, p.ranges[0].end) for p in pages], [(0, 1), (1, 5), (5, 6)]
            )
            self.assertEqual(len(run(frame_size + count(r.label()) + 6)), 1)

            def odd(text):
                return count(text) + (10 if "😀b" in text else 0)

            self.assertGreater(len(run(frame_size + count(r.label()) + 6, odd)), 1)

    def test_merged_token_can_fit_when_one_character_fails(self):
        with ContentTree(self.path) as db:
            root = db.append("file", "x", "ABCD")

            def cost(text):
                return 2 if any(f"]\n{v}\n\nEnd" in text for v in ("A", "ABC", "ABCD")) else 1

            messages = list(readings(db, root, "g", "d", originals(db, root), cost, room=1))
            self.assertEqual(messages[0].ranges[0].end, 2)
            self.assertEqual(messages[-1].ranges[-1].end, 4)

    def test_long_dense_blob_reads_are_bounded(self):
        with ContentTree(self.path, page_bytes=2001) as db:
            root = db.append("file", "x", "🔥" * 32000)
            with patch.object(db, "read", wraps=db.read) as spy:
                (whole,) = originals(db, root)
                hit = replace(whole, start=320, end=127760)
                self.assertEqual(surroundings(db, root, [], [hit]), [whole])
                messages = list(readings(db, root, "g", "d", originals(db, root), count))
                self.assertTrue(
                    all(0 < end - start <= 16384 for (_, start, end), _ in spy.call_args_list)
                )
                self.assertEqual(messages[-1].ranges[-1].end, 128000)
                self.assertTrue(all(r.tokens <= 2816 for r in messages))


if __name__ == "__main__":
    unittest.main()
