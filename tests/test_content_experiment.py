"""Audit the recorded comparison and general jobs without invoking a provider."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.content.jobs import CASES
from examples.content.replay import EXPERIMENT, restore
from examples.content.serve import challenge, passages, read_run
from myrmia import ContentTree


class ExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.path = Path(tmp.name) / "experiment"
        restore(cls.path, EXPERIMENT)

    def test_unedited_user_requests_and_model_calls(self):
        for name, (_, prompts) in CASES.items():
            events = read_run(self.path, name)
            with ContentTree(self.path / (name + ".db")) as tree:
                self.assertEqual(
                    [
                        tree.read(s.key).decode()
                        for s in tree.sources(tree.root)
                        if s.kind == "prompt"
                    ],
                    prompts,
                )
            calls = [e for e in events if "reply" in e]
            self.assertEqual(len(calls), len(prompts))
            for goal, event in zip(prompts, calls, strict=True):
                self.assertIn(goal, event["prompt"])
                self.assertNotIn("format", event["reply"]["request"])
                self.assertNotIn("passage numbers", event["prompt"])
                self.assertEqual(
                    event["reply"]["request"]["messages"],
                    [dict(role="user", content=event["prompt"])],
                )

    def test_both_readers_saw_every_byte_and_same_tasks(self):
        study = challenge(self.path)["comparison"]
        self.assertEqual(len(study), 2)
        with ContentTree(self.path / "oz.db") as tree:
            for e in study:
                notes = read_run(self.path, e["notes"])
                passages_run = read_run(self.path, e["passages"])
                self.assertEqual(notes[0]["question"], passages_run[0]["question"])
                self.assertEqual(notes[0]["root"], passages_run[0]["root"])
                self.assertEqual(
                    notes[-2]["prompt"].split("\n\n")[0],
                    passages_run[-2]["prompt"].split("\n\n")[0],
                )
                for run in (notes, passages_run):
                    self.assertEqual(run[-1]["text"], run[-2]["reply"]["text"].strip())
                    for event in run:
                        if "reply" in event:
                            r = event["reply"]
                            self.assertEqual(
                                r["request"]["messages"],
                                [dict(role="user", content=event["prompt"])],
                            )
                            self.assertEqual(r["model"], notes[-2]["reply"]["model"])
                            self.assertLessEqual(
                                r["input_tokens"] + event["limit"], event["window"]
                            )
                            self.assertLessEqual(r["output_tokens"], event["limit"])
                            self.assertIn(run[0]["question"], event["prompt"])
                original = tree.read(tree.root)
                self.assertEqual(
                    b"".join(
                        tree.read(x["key"])
                        for x in notes
                        if x["action"] == "survey" and not x.get("error")
                    ),
                    original,
                )
                offered = [
                    p for x in passages_run if x.get("stage") == "locate" for p in x["offered"]
                ]
                self.assertEqual(
                    b"".join(tree.read(p["key"], p["start"], p["end"]) for p in offered), original
                )
                for item in e["items"]:
                    self.assertIn(item["question"], notes[0]["question"])
                    for q in item["evidence"]:
                        src = tree.source(tree.root, {1: 0, 3: 1}[q["book"]])
                        self.assertIn(
                            q["text"],
                            tree.read(src.key)
                            .decode()
                            .split(f"Chapter {q['chapter']}\n")[1]
                            .split("\nChapter ")[0],
                        )

    def test_all_displays_and_final_words_come_from_selected_text(self):
        for e in challenge(self.path)["comparison"]:
            run = read_run(self.path, e["passages"])
            kept = []
            for step, event in enumerate(run):
                if event["action"] == "selected":
                    texts = passages(self.path, e["passages"], step)
                    self.assertTrue(all(s in run[step - 1]["prompt"] for s in texts))
                    if event["stage"] == "narrow":
                        self.assertTrue(all(r in kept for r in event["offered"]))
                    for n in event["kept"]:
                        kept.append(event["offered"][n - 1])
            step = e["resolve"] - 1
            self.assertEqual(run[step]["action"], "resolve")
            refs = run[step]["refs"]
            self.assertTrue(all(r in kept for r in refs))
            texts = passages(self.path, e["passages"], step)
            rendered = "".join(
                f"\n[{i}] {r['source']} [{r['path']} @ {r['start']}]\n{s}\n"
                for i, (r, s) in enumerate(zip(refs, texts, strict=True), 1)
            )
            self.assertEqual(run[-2]["prompt"].split("\n\n", 1)[1], rendered[1:])
