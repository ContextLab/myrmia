"""Structural stream tests. Inner defects are freshly sealed with an ephemeral test key."""

import json
from pathlib import Path
import secrets
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from myrmia import formal_replay as replay
from myrmia.delivery import digest

CANDIDATE = digest(b"answer")


def events():
    data = b"a" * (replay.CHUNK + 1)
    for i in (1, 2, 3):
        raw = data if i != 2 else b""
        yield ["file", i, len(raw), digest(raw)]
        yield ["read", i, 0, len(raw), digest(raw)]
        yield ["data", raw[: replay.CHUNK].hex()]
        if raw:
            yield ["data", raw[replay.CHUNK :].hex()]
    yield ["merge", 4, [1, 2]]
    yield ["merge", 5, [3, 4]]
    yield ["claim", 6, [1, 2, 5]]
    yield ["claim", 7, [3, 6]]
    yield ["end", 5, 7, CANDIDATE]


class DiskReplay(unittest.TestCase):
    def setUp(self):
        self.key = secrets.token_bytes(32)
        self.snapshot = digest(b"snapshot")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.journal = self.root / "events"
        self.anchor = self.seal(self.journal, events())

    def seal(self, path, stream):
        return replay.seal(path, stream, self.key, self.snapshot, CANDIDATE)

    def test_reference_agreement_including_partial_file_checkpoint(self):
        expected = replay.reference(self.journal, self.anchor, self.key)
        self.assertTrue(expected["accepted"])
        for page in (1, 3, 7, 29):
            work = self.root / str(page)
            result = replay.replay(self.journal, self.anchor, self.key, work, page, pause=3)
            if result["paused"]:
                result = replay.replay(self.journal, self.anchor, self.key, work, page, resume=True)
            self.assertEqual({k: result[k] for k in expected}, expected)

    def test_anchored_mutations(self):
        tests = [
            (1, ["read", 1, 1, 2, digest(b"ab")], "Invalid ownership"),
            (-5, ["merge", 4, [1, 1]], "handoff"),
            (-4, ["merge", 5, [3]], "handoff"),
            (-3, ["claim", 6, [6]], "premise"),
            (-1, ["end", 5, 6, CANDIDATE], "terminal"),
            (-1, ["end", 5, 7, digest(b"other")], "terminal"),
        ]
        for n, (index, event, error) in enumerate(tests):
            source = list(events())
            source[index] = event
            path = self.root / str(n)
            anchor = self.seal(path, source)
            with self.assertRaisesRegex(ValueError, error):
                replay.reference(path, anchor, self.key)
            with self.assertRaisesRegex(ValueError, error):
                replay.replay(path, anchor, self.key, self.root / f"work{n}")

    def test_invalidation_current_and_descendants(self):
        source = list(events())
        source.insert(-1, ["invalidate", 6])
        path = self.root / "new"
        anchor = self.seal(path, source)
        for result in (
            replay.reference(path, anchor, self.key),
            replay.replay(path, anchor, self.key, self.root / "work"),
        ):
            self.assertFalse(result["accepted"])
            self.assertEqual(result["error"], "Stale support")

    def check_descendants(self, work, first=6):
        slot = json.loads((work / "checkpoint").read_bytes())["slot"]
        db = sqlite3.connect(f"file:{work / slot}?mode=ro", uri=True)
        try:
            self.assertEqual(
                db.execute("SELECT id,live FROM vertex ORDER BY id").fetchall(),
                [(i, int(i < first)) for i in range(1, 8)],
            )
        finally:
            db.close()

    def test_restart_across_invalidation(self):
        stream = list(events())
        stream.insert(-1, ["invalidate", 6])
        journal = self.root / "revoke"
        anchor = self.seal(journal, stream)
        work = self.root / "resumed"
        args = journal, anchor, self.key, work
        for idx in (len(stream) - 2, len(stream) - 1):
            result = replay.replay(*args, page=1, pause=idx, resume=work.exists())
            self.assertEqual(result, dict(paused=True, cursor=idx))
        self.check_descendants(work)
        result = replay.replay(*args, page=1, resume=True)
        self.assertFalse(result["accepted"])
        self.assertEqual(result["error"], "Stale support")

    def test_failed_checkpoint_preserves_last_durable_pair(self):
        stream = list(events())
        stream.insert(-1, ["invalidate", 6])
        journal = self.root / "revoke"
        anchor = self.seal(journal, stream)
        work = self.root / "resumed"
        args = journal, anchor, self.key, work
        replay.replay(*args, page=1, pause=len(stream) - 2)
        prior = (work / "checkpoint").read_bytes()
        with patch.object(Path, "replace", side_effect=OSError("failed rename")):
            with self.assertRaisesRegex(OSError, "failed rename"):
                replay.replay(*args, page=1, pause=len(stream) - 1, resume=True)
        self.assertEqual((work / "checkpoint").read_bytes(), prior)
        replay.replay(*args, page=1, pause=len(stream) - 1, resume=True)
        self.check_descendants(work)
        result = replay.replay(*args, page=1, resume=True)
        self.assertFalse(result["accepted"])
        self.assertEqual(result["error"], "Stale support")

    def test_interrupted_merge_invalidation(self):
        stream = list(events())
        stream.insert(-1, ["invalidate", 4])
        journal = self.root / "merged"
        anchor = self.seal(journal, stream)
        expected = replay.reference(journal, anchor, self.key)
        self.assertEqual(expected["stale"], 4)
        work = self.root / "merge-progress"
        args = journal, anchor, self.key, work
        replay.replay(*args, page=1, pause=len(stream) - 2)
        with patch.object(Path, "replace", side_effect=OSError("failed rename")):
            with self.assertRaisesRegex(OSError, "failed rename"):
                replay.replay(*args, page=1, pause=len(stream) - 1, resume=True)
        self.check_descendants(work, 8)
        replay.replay(*args, page=1, pause=len(stream) - 1, resume=True)
        self.check_descendants(work, 4)
        result = replay.replay(*args, page=1, resume=True)
        self.assertEqual({k: result[k] for k in expected}, expected)

    def test_post_seal_page_repeat_or_index_forgery(self):
        path = self.root / "work"
        args = self.journal, self.anchor, self.key, path
        replay.replay(*args, page=1, pause=3)
        with self.assertRaisesRegex(ValueError, "checkpoint"):
            replay.replay(*args, page=2, resume=True)
        checkpoint = path / "checkpoint"
        data = checkpoint.read_bytes()
        state = json.loads(data)
        state["state"]["cursor"] += 1
        checkpoint.write_text(json.dumps(state))
        with self.assertRaisesRegex(ValueError, "checkpoint"):
            replay.replay(*args, page=1, resume=True)
        checkpoint.write_bytes(data)
        original = self.journal.read_bytes()
        self.journal.write_bytes(original.replace(b"[2,", b"[1,", 1))
        with self.assertRaisesRegex(ValueError, "prefix"):
            replay.replay(*args, page=1, resume=True)
        self.journal.write_bytes(original)
        with (path / "index.db").open("ab") as f:
            f.write(b"bad")
        with self.assertRaisesRegex(ValueError, "index"):
            replay.replay(*args, page=1, resume=True)

    def test_checkpoint_cost_and_pause_survive_restart(self):
        args = self.journal, self.anchor, self.key, self.root / "work"
        policy = dict(page=1, budget=replay.Budget(seconds=10))
        now = 0
        original = replay.checksum

        def slow_index(path):
            nonlocal now
            now += 7 if not now else 6
            return original(path)

        with (
            patch.object(replay, "monotonic", lambda: now),
            patch.object(replay, "checksum", slow_index),
        ):
            self.assertTrue(replay.replay(*args, **policy, pause=2)["paused"])
            now += 1
            with self.assertRaisesRegex(ValueError, "time budget"):
                replay.replay(*args, **policy, resume=True)

    def test_final_vertex_count_is_charged(self):
        now = 0
        connect = sqlite3.connect

        def observe(*a, **kw):
            db = connect(*a, **kw)

            def delay(sql):
                nonlocal now
                if "FROM vertex WHERE live=0" in sql and "count(*)" in sql:
                    now += 11

            db.set_trace_callback(delay)
            return db

        with (
            patch.object(replay, "monotonic", side_effect=lambda: now),
            patch.object(sqlite3, "connect", observe),
        ):
            with self.assertRaisesRegex(ValueError, "time budget"):
                replay.replay(
                    self.journal,
                    self.anchor,
                    self.key,
                    self.root / "deadline",
                    budget=replay.Budget(seconds=10),
                )

    def test_wrong_anchor_and_short_budget(self):
        with self.assertRaisesRegex(ValueError, "anchor"):
            replay.replay(
                self.journal, dict(self.anchor, mode="delivery"), self.key, self.root / "bad"
            )
        for k in ("rss", "disk", "seconds"):
            with self.assertRaisesRegex(ValueError, "budget"):
                replay.replay(
                    self.journal,
                    self.anchor,
                    self.key,
                    self.root / k,
                    budget=replay.Budget(**{k: 0}),
                )
