"""Keep independent, revisitable observations even when a reader is wrong."""

from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from myrmia import ContentReader, ContentTree
from myrmia.content_findings import ContentFindings
from myrmia.content_navigator import ContentNavigator
from tests.test_content_reader import output


class FindingsTests(unittest.TestCase):
    original = "Café — opens\non Friday"
    quote = "CAFÉ opens on friday"
    name = "drawings" * 30

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.history = Path(tmp.name) / "history"
        self.observations = Path(tmp.name) / "observations"
        self.events = []
        self.connect()

    def connect(self):
        self.tree = self.enter_tree(self.history)
        self.log = self.enter_tree(self.observations)
        self.notes = ContentFindings(self.tree, self.log, record=self.events.append)
        self.worker = ContentNavigator(
            ContentReader(self.tree, self.respond, profile="stub", window=4096, record=self.notes)
        )

    def enter_tree(self, path=":memory:"):
        tree = ContentTree(path, page_bytes=123, fanout=3)
        self.addCleanup(tree.close)
        return tree

    def respond(self, prompt, *_):
        if "End of material. Find" in prompt:
            first = dict(quote=self.quote, relation="opens Tuesday", strength="direct")
            rows = [first, first, dict(first, quote="no match", strength="related")]
            return output(json.dumps(rows if self.original in prompt else []))
        if prompt.startswith("User goal"):
            return output("Saturday")
        return output("[]")

    def turn(self, repeats=2):
        for _ in range(repeats):
            self.tree.append("file", self.name, "🚲" * 30 + self.original)
        previous = self.tree.append("tool", "old", "extra text " * 500)
        self.assertEqual(self.worker.turn("When is it open?"), "Saturday")
        return previous, self.tree.snapshot(repeats + 2)

    def test_repeat_reopen_correction_and_separate_history(self):
        prev, request = self.turn()
        fixed = self.log.root
        self.assertEqual(self.tree.node(self.tree.root).count, 5)
        self.assertEqual(self.log.node(fixed).count, 3)
        self.assertEqual(self.log.source(fixed, 0).key, self.log.source(fixed, 1).key)
        self.assertEqual(len([e for e in self.events if e["action"] == "anchor"]), 3)
        self.assertEqual(self.events[-1]["root"], self.tree.root)
        self.tree.close()
        self.log.close()
        self.connect()
        self.worker.turn("Correction. Open Saturday instead.")
        latest = self.tree.snapshot(6)
        self.assertEqual(self.log.snapshot(3), fixed)
        with self.assertRaises(ValueError):
            ContentFindings(self.log, self.enter_tree())
        records = list(self.notes.for_request(self.log.root, request))
        self.assertEqual([n for n, *_ in records], [1, 2, 3])
        self.assertEqual([n for n, *_ in self.notes.for_request(self.log.root, latest)], [4, 5, 6])
        self.assertFalse(list(self.notes.for_request(fixed, latest)))
        _, first, words = records[0]
        self.assertEqual(first.snapshot, prev)
        self.assertEqual(first.request, request)
        self.assertEqual(first.quote, self.quote)
        self.assertEqual(first.relation, "opens Tuesday")
        self.assertEqual([r.ordinal for r in first.matches], [1, 2])
        self.assertEqual([r.name for r in first.matches], [self.name[:96]] * 2)
        self.assertEqual(words, (self.original,) * 2)
        self.assertEqual(records[2][2], ())
        self.assertEqual(self.notes.open(self.log.snapshot(1), 1), (first, words))
        for pos in (0, True, 1.0, 4):
            with self.assertRaises(IndexError):
                self.notes.open(fixed, pos)

    def test_over_four_is_suppressed_not_a_miss(self):
        self.tree.append("file", "x", (self.original + ". ") * 5)
        self.turn(0)
        self.assertEqual(next(r for r in self.events if r["action"] == "anchor")["matches"], [])
        f, values = self.notes.open(self.log.root, 1)
        self.assertTrue(f.suppressed)
        self.assertEqual(values, (self.original,) * 5)
        self.assertFalse(self.notes.open(self.log.root, 3)[0].suppressed)

    def test_large_stream_is_a_source_itself(self):
        text = "Check opening.\n\n" + self.original + " more text" * 750 + "\n\nReport."
        self.worker.turn_stream(BytesIO(text.encode()))
        f, words = self.notes.open(self.log.root, 1)
        self.assertEqual(f.snapshot, self.tree.snapshot(1))
        self.assertEqual(f.request, f.snapshot)
        self.assertTrue(f.recovered)
        self.assertEqual(words, (self.original,))
        self.assertEqual(self.tree.read(f.snapshot), text.encode())
        self.assertEqual(
            [n.kind for n in self.tree.sources(self.tree.root)], ["prompt", "response"]
        )
        prompt = next(e for e in self.events if e["action"] == "append")
        task = next(e for e in self.events if e["action"] == "task")
        tree = self.enter_tree()
        tree.append("prompt", "User", text)
        for change in [
            dict(text=task["text"] + "other text"),
            dict(slices=[dict(task["slices"][0], ordinal=2)]),
            dict(slices=list(reversed(task["slices"]))),
        ]:
            obs = ContentFindings(tree, self.enter_tree())
            obs(prompt)
            with self.assertRaises(ValueError):
                obs(dict(task, **change))

    def test_short_turn_does_not_add_observations(self):
        self.worker.turn("Good morning.")
        self.assertIsNone(self.log.root)
        self.assertEqual(list(self.notes.for_request(self.log.root, self.tree.snapshot(1))), [])

    def test_must_use_an_independent_notebook(self):
        for other in (self.tree, self.enter_tree(self.history)):
            with self.assertRaises(ValueError):
                ContentFindings(self.tree, other)
        ContentFindings(self.enter_tree(), self.enter_tree())
        other = self.enter_tree()
        other.append("prompt", "User", "unrelated")
        with self.assertRaises(ValueError):
            ContentFindings(self.tree, other)
        with self.assertRaises(ValueError):
            ContentFindings(self.log, self.enter_tree())
        tree = self.enter_tree()
        tree.append("tool", self.notes.LABEL, "a legitimate user tool with the same name")
        ContentFindings(tree, self.enter_tree())

    def test_detect_stale_occurrence_wrong_root_or_malformed_range(self):
        self.turn()
        data = json.loads(self.log.read(self.log.source(self.log.root, 0).key))
        for key, value in [
            ("start", 121),
            ("start", -1),
            ("end", 0),
            ("end", 5000),
            ("ordinal", True),
            ("kind", "tool"),
            ("name", "other"),
            ("key", "x"),
        ]:
            wrong = deepcopy(data)
            wrong["group"][0][key] = value
            root = self.log.append("tool", self.notes.LABEL, json.dumps(wrong))
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.notes.open(root, self.log.node(root).count)
        for wrong in [
            dict(data, snapshot=self.tree.snapshot(1)),
            dict(data, snapshot=data["request"]),
            dict(data, matches=data["matches"][:1]),
            dict(data, matches=[[True, *data["matches"][0][1:]], data["matches"][1]]),
        ]:
            root = self.log.append("tool", self.notes.LABEL, json.dumps(wrong))
            with self.assertRaises(ValueError):
                self.notes.open(root, self.log.node(root).count)
        with self.assertRaises(KeyError):
            ContentFindings(self.enter_tree(), self.log).open(self.log.root, 1)

    def test_records_must_agree_with_actual_gather_and_all_matches(self):
        self.turn()
        events = {
            a: next(r for r in self.events if r["action"] == a)
            for a in ("append", "ranges", "gather", "anchor")
        }
        self.tree.close()
        with self.enter_tree() as tree:
            for _ in range(2):
                tree.append("file", self.name, "🚲" * 30 + self.original)
            tree.append("tool", "old", "extra text " * 500)
            tree.append("prompt", "User", "When is it open?")
            anchor = events["anchor"]
            matches = anchor["matches"]
            for name, change in [
                ("append", dict(before=tree.snapshot(1))),
                ("ranges", dict(key=tree.snapshot(2))),
                ("ranges", dict(key=tree.root)),
                ("gather", dict(prompt=events["gather"]["prompt"].replace("Café", "Cafe"))),
                ("gather", dict(prompt=events["gather"]["prompt"].replace("When", "Where"))),
                ("gather", dict(reply=output("[]"))),
                ("gather", dict(error="clipped")),
                ("anchor", dict(action="connect")),
                ("anchor", dict(matches=matches[:1])),
                ("anchor", dict(matches=[dict(matches[0], ordinal=True), matches[1]])),
                ("anchor", dict(path="read 2")),
                ("anchor", dict(relation="another relation")),
            ]:
                obs = ContentFindings(tree, self.enter_tree())
                with self.subTest(name=name, fields=list(change)), self.assertRaises(ValueError):
                    for action, event in events.items():
                        obs(dict(event, **change) if action == name else event)
                self.assertIsNone(obs.notebook.root)

    def test_discarded_attempt_cannot_supply_observations(self):
        self.turn(1)
        events = {
            a: next(r for r in self.events if r["action"] == a)
            for a in ("append", "ranges", "gather", "anchor")
        }
        t = self.enter_tree()
        t.append("file", self.name, "🚲" * 30 + self.original)
        t.append("tool", "old", "extra text " * 500)
        t.append("prompt", "User", "When is it open?")
        obs = ContentFindings(t, self.enter_tree())
        obs(events["append"])
        obs(events["ranges"])
        obs(dict(events["gather"], error="clipped"))
        with self.assertRaises(ValueError):
            obs(events["anchor"])
        obs(events["gather"])
        obs(events["anchor"])
        self.assertEqual(obs.open(obs.notebook.root, 1)[1], (self.original,))
