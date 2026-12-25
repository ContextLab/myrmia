"""Verify the shipped evidence offline. Do not run inference or modify live feedback."""

import re
import shutil
import tempfile
import unittest
from pathlib import Path

from examples.content.oz import books
from examples.content.replay import restore
from examples.content.serve import answer_review, at_node, catalogue, challenge, explain, read_run
from myrmia import ContentLookup, ContentTree


class RecordedWalks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name) / "replay"
        restore(cls.folder)

    def test_restore_is_separate_from_visitor_data(self):
        with self.assertRaises(FileExistsError):
            restore(self.folder)
        self.assertFalse((self.folder / "feedback.sqlite").exists())
        self.assertTrue(catalogue(self.folder))
        ready = read_run(self.folder, "oz-index")[-1]
        root = at_node(self.folder, "oz-survey", ready["root"])
        self.assertTrue(root["summary"])
        self.assertEqual([n["name"] for n in root["children"]], list(books()))

    def test_walk_saved_guides_to_original_pages(self):
        index = read_run(self.folder, "oz-index")
        # The first book was indexed alone, then reused as the left child.
        events = read_run(self.folder, "book-index") + index
        saved = {e["key"]: e for e in events if e["action"] == "save"}
        profile = saved[index[-1]["root"]]["profile"]
        originals = [text.encode() for text in books().values()]
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "index.db"
            shutil.copyfile(self.folder / "oz.db", db)
            with ContentTree(db) as tree:
                for e in saved.values():
                    tree.remember(e["key"], e["profile"], e["text"])
            with ContentTree(db) as tree:
                lookup = ContentLookup(tree, index[-1]["root"], profile)
                todo = [("1", index[-1]["root"])]
                seen = set()
                recovered = [bytearray() for _ in originals]
                while todo:
                    path, key = todo.pop()
                    result = lookup("branch", path=path)
                    (item,) = result["items"]
                    guide = item["summary"]
                    while result["next"]:
                        result = lookup(**result["next"])
                        guide += result["items"][0]["summary"]
                    self.assertEqual(guide, saved[key]["text"])
                    seen.add(key)
                    children = tree.node(key).children
                    self.assertEqual(item["children"], len(children))
                    for i in range(item["children"], 0, -1):
                        todo.append((f"{path}.{i}", children[i - 1]))
                    if item["kind"] == "page":
                        command = dict(action="page", path=path)
                        while command:
                            result = lookup(**command)
                            part = result["items"][0]
                            buf = recovered[part["first_source"] - 1]
                            self.assertEqual(len(buf), part["text_start"])
                            buf.extend(part["text"].encode())
                            self.assertEqual(len(buf), part["text_end"])
                            command = result["next"]
                self.assertEqual(seen, set(saved))
                self.assertEqual(recovered, originals)

    def test_both_conditions_send_the_same_questions_and_complete_books(self):
        survey = read_run(self.folder, "oz-survey")
        direct = read_run(self.folder, "oz-direct")
        index = read_run(self.folder, "oz-index")
        self.assertLess(index[-1]["recorded"], min(survey[0]["recorded"], direct[0]["recorded"]))
        q = survey[0]["question"]
        self.assertEqual(q, direct[0]["question"])
        self.assertEqual(survey[0]["root"], direct[0]["root"])
        for run in (survey, direct):
            self.assertEqual(run[-1]["action"], "result")
            self.assertEqual(run[-1]["text"], run[-2]["reply"]["text"])
            for e in run:
                if "reply" not in e:
                    continue
                r = e["reply"]
                self.assertEqual(r["model"], direct[1]["reply"]["model"])
                self.assertEqual(r["request"]["messages"], [dict(role="user", content=e["prompt"])])
                self.assertLessEqual(r["input_tokens"] + e["limit"], e["window"])
                self.assertLessEqual(r["output_tokens"], e["limit"])
                self.assertIn(q, e["prompt"])
        originals = books()
        full = "\n\n".join(k + "\n" + v for k, v in originals.items())
        self.assertEqual(direct[1]["prompt"], q + "\n\n" + full)
        self.assertGreater(direct[1]["reply"]["input_tokens"], 90000)
        parts = []
        with ContentTree(self.folder / "oz.db") as tree:
            for e in survey:
                if e["action"] == "survey" and not e.get("error"):
                    part = tree.read(e["key"]).decode()
                    self.assertIn("<source>\n" + part + "\n</source>", e["prompt"])
                    parts.append(part)
        self.assertEqual("".join(parts), "".join(originals.values()))

    def test_question_sources_and_independent_reader(self):
        survey = read_run(self.folder, "oz-survey")
        self.assertEqual(len(challenge(self.folder)["scores"]), 4)
        chapters = {
            int(name[:2]): re.split(r"(?m)^Chapter \d+\n", text) for name, text in books().items()
        }
        for item in challenge(self.folder)["items"]:
            self.assertIn(item["question"], survey[0]["question"])
            for key in (item, item["independent"]):
                self.assertEqual({a["book"] for a in key["evidence"]}, {1, 3})
                for a in key["evidence"]:
                    self.assertIn(a["text"], chapters[a["book"]][a["chapter"]])
                    if a.get("step") is not None:
                        self.assertIn(a["text"], survey[a["step"]]["prompt"])

    def test_explainer_receives_final_notes_and_marks_omissions_on_oversized_steps(self):
        seen = []

        def capture(prompt, limit, window):
            self.assertLessEqual(len(prompt.encode()) + limit, window)
            seen.append(prompt)
            return dict(finish="stop", text="test")

        for run in ("oz-survey", "oz-direct"):
            event = read_run(self.folder, run)[-2]
            explain(event, "Who jumped?", capture, answer_review(self.folder))
            self.assertIn("AFTER the experiment", seen[-1])
            self.assertNotIn("AFTER the experiment", event["prompt"])
        self.assertIn("The private is on the iron giant's arm", seen[0])
        self.assertNotIn("[middle omitted]", seen[0])
        self.assertIn("[middle omitted]", seen[1])

    def test_reviewer_does_not_apply_recorded_scores_to_other_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            for name in ("oz-survey.jsonl", "oz-direct.jsonl"):
                data = (self.folder / name).read_bytes()
                if name == "oz-direct.jsonl":
                    data = data.replace(b"Question 1", b"First question")
                (path / name).write_bytes(data)
            self.assertFalse(answer_review(path))


class MixedConversations(unittest.TestCase):
    def test_every_report_link_matches_its_own_turn(self):
        from examples.content.audit_relationships import evaluate
        from examples.content.relationships import cases, combined
        from examples.content.replay import COMBINED
        from examples.content.serve import original

        existing = {c["id"] for c in cases()}
        tasks = {combined(name)["id"] for name in ("combined", "combined2")}
        self.assertEqual(tasks, {"combined", "combined2"})
        self.assertTrue(existing.isdisjoint(tasks))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "archive"
            restore(folder, COMBINED)
            reports = evaluate(folder)
            challenge_data = challenge(folder)
            walks = {r["name"]: read_run(folder, r["name"]) for r in catalogue(folder)}
            self.assertEqual(set(reports), set(walks))
            self.assertEqual(set(challenge_data["recordings"]), set(walks))
            self.assertEqual(len(walks), 6)
            self.assertEqual(len(challenge_data["relationships"]), 4)
            seen = set()
            for item in challenge_data["relationships"]:
                main = item["attempts"][0]["name"]
                for a in item["attempts"]:
                    run = a["name"]
                    events = walks[run]
                    case = combined(run.split("-")[1])
                    request = events[a["request"] - 1]
                    turn = int(
                        a["request"]
                        > next(i for i, e in enumerate(events, 1) if e["action"] == "resume")
                    )
                    seen.add((run, turn))
                    expected = [case["request"], *case["more"]][turn]
                    self.assertEqual(original(folder, run, request), expected)
                    self.assertEqual(events[a["final"] - 1]["reply"]["text"], a["answer"])
                    self.assertEqual(reports[run]["turns"][turn]["calls"], a["calls"])
                    self.assertTrue(a["request"] < a["final"])
                    if a.get("selected"):
                        selection = events[a["selected"] - 1]
                        self.assertEqual(
                            (selection["action"], selection["path"]), ("ranges", "answer")
                        )
                        self.assertTrue(a["request"] < a["selected"] < a["final"])
                for ev in item["evidence"]:
                    source = walks[main][ev["source"] - 1]
                    self.assertIn(ev["text"], original(folder, main, source))
                    if ev.get("read"):
                        self.assertIn(ev["text"], walks[main][ev["read"] - 1]["prompt"])
                for link in item["path"]:
                    self.assertTrue(1 <= link["step"] <= len(walks[link.get("run", main)]))
            self.assertEqual(len(seen), 12)
