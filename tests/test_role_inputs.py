"""Verify prompt treatments and independent packets on invented sources."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks.long_papers import role_inputs as r


def fixture():
    base = {
        "model": r.trial.MODEL,
        "temperature": 0.2,
        "reasoning_effort": "none",
        "stream": False,
        "max_tokens": 512,
        "messages": [{"role": "user", "content": "Review saved text."}],
    }
    packet = {"question": "Which month?", "paper": "March.\nApríl.\n"}
    return {"packet": packet, "requests": r.requests(base, packet["paper"]), "body": "March"}


class Inputs(TestCase):
    def test_only_planned_changes(self):
        item = fixture()
        variants = item["requests"]
        base = variants["C"]
        [message] = base["messages"]
        system = {"role": "system", "content": r.SYSTEM}
        self.assertEqual(variants["S"], dict(base, messages=[system, message]))
        text = r.PREFIX + item["packet"]["paper"] + r.END + message["content"]
        self.assertEqual(variants["F"], dict(base, messages=[system, dict(message, content=text)]))
        self.assertNotIn("paper", r.packet(item, False))
        self.assertEqual(r.packet(item, True)["paper"], item["packet"]["paper"])
        for change in ({"model": "other"}, {"temperature": 0.4}, {"max_tokens": 513}):
            with self.assertRaises(AssertionError):
                r.requests({**base, **change}, "a")
        with self.assertRaises(AssertionError):
            r.requests(base, "π" * 132000)

    def test_independent_levels_and_third_vote(self):
        with TemporaryDirectory() as tmp, patch.object(r, "PRIVATE", Path(tmp)):
            data = {"one": fixture()}
            with self.assertRaises(FileNotFoundError):
                r.candidate_votes(data, "full", prepare=True)
            r.candidate_votes(data, "visible", prepare=True)
            folder = Path(tmp) / "visible"
            for i, opinion in enumerate(["supported", "uncertain", "defect"]):
                if i == 2:
                    with self.assertRaises(FileNotFoundError):
                        r.seal("visible", data, create=True)
                r.trial.save(
                    folder / str(i) / "votes.json",
                    [{"index": 0, "reason": "judgment", "format": True, "content": opinion}],
                )
            judgments = {
                "one": {"target": "uncertain", "reason": "disjoint evidence", "agree": [1]}
            }
            votes = r.candidate_votes(data, "visible")
            with self.assertRaises(AssertionError):
                r.resolve(votes, {"one": {"target": "PASS", "reason": "wrong", "agree": [0, 1]}})
            r.trial.save(folder / "adjudication.json", judgments)
            self.assertEqual(r.seal("visible", data, create=True), {"one": "uncertain"})
            r.candidate_votes(data, "full", prepare=True)
            with self.assertRaises(FileExistsError):
                r.candidate_votes(data, "full", prepare=True)
            data["one"]["body"] = "changed"
            with self.assertRaises(AssertionError):
                r.seal("visible", data)
            data["one"] = fixture()
            path = folder / "1" / "votes.json"
            path.write_text(path.read_text().replace("judgment", "other"))
            with self.assertRaises(AssertionError):
                r.seal("visible", data)

    def test_saved_version_belongs_to_writer(self):
        name = "versions/w/response.txt"
        data = {"drafts": {name: "first", "versions/b/response.txt": "other"}}
        previous = {"role": {"attempt": "w"}, "content": "first"}
        check = {"files": [name], "attempt": "w"}
        r.saved(data, previous, check)
        with self.assertRaises(AssertionError):
            r.saved(data, previous, dict(check, files=["versions/b/response.txt"]))
        with self.assertRaises(AssertionError):
            r.saved(data, dict(previous, content="other"), check)

    def test_moved_keys_and_packets_cannot_reassign_votes(self):
        import json

        with TemporaryDirectory() as tmp, patch.object(r, "PRIVATE", Path(tmp)):
            data = {"one": fixture(), "two": dict(fixture(), body="June")}
            r.candidate_votes(data, "visible", prepare=True)
            folder = Path(tmp) / "visible"
            for path in (folder / "0-key.json", folder / "0/cases.json"):
                path.write_text(json.dumps(r.load(path)[::-1]))
            with self.assertRaises(AssertionError):
                r.candidate_votes(data, "visible")
