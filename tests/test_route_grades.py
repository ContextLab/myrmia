"""Exercise routing scores without using the independent input sets."""

from copy import deepcopy
import json
from unittest import TestCase

from benchmarks import assignment_report as earlier
from benchmarks import route_grades as study


class Scoring(TestCase):
    def setUp(self):
        self.records = earlier.record()
        self.votes = [dict(content=True, reason="Meets the requested checklist.") for _ in range(2)]

    def case(self, key):
        c = next(c for c in self.records["cases"] if c["id"] == key)
        d = self.records["records"][key]
        d["candidate_digests"] = d["digests"]
        return c, d

    def test_earlier_cases(self):
        for key in self.records["records"]:
            c, d = self.case(key)
            result = study.score(c, d, self.votes)
            self.assertEqual(result["passed"], self.records["scores"][key]["passed"])
            self.assertFalse(result["recovered"])
            self.assertFalse(result["unexpected"])
            if key == "theater":
                for actions in result["actions"].values():
                    self.assertCountEqual(actions, c["expected"])
            if key == "garden":
                self.assertTrue(result["content"])
                self.assertFalse(result["paths"])

    def test_alias_and_two_reviews(self):
        c, d = self.case("filename")
        payload = study.packet(c, d, "hidden")
        self.assertEqual(payload["id"], "hidden")
        self.assertEqual(
            set(payload),
            {
                "id",
                "prompt",
                "expected",
                "checks",
                "files",
                "sources",
                "questions",
                "errors",
                "missing_source",
            },
        )
        self.assertEqual(payload["files"], d["files"])
        self.votes[1]["content"] = False
        self.assertFalse(study.score(c, d, self.votes)["passed"])

    def test_unpublished_attempt(self):
        c, d = self.case("filename")
        [r, *_] = earlier.rows(d["trace"], "receive")
        r["tools"] = [
            dict(function=dict(name="write_file", arguments=json.dumps({"path": "extra.txt"})))
        ]
        result = study.score(c, d, self.votes)
        self.assertFalse(result["passed"])
        self.assertEqual(result["unexpected"], dict(attempted=["extra.txt"]))

    def test_malformed_tool_and_command(self):
        _, d = self.case("filename")
        r = earlier.rows(d["trace"], "receive")[0]
        r.update(
            tools=[dict(function=None), dict(function="write_file")],
            content='MYRMIA\n{"write":"wrong.txt"}',
        )
        self.assertEqual(list(study.writes(d["trace"])), ["<invalid write>", "wrong.txt"])

    def test_single_object_proposal(self):
        _, d = self.case("filename")
        r = earlier.rows(d["trace"], "receive")[0]
        r.update(tools=dict(function=dict(name="write_file", arguments='{"path":"bad.txt"}')))
        self.assertEqual(list(study.writes(d["trace"])), ["bad.txt"])

    def test_rejected_command_pair(self):
        c, d = self.case("theater")
        r = earlier.rows(d["trace"], "receive")[0]
        r["content"] = 'MYRMIA {"write":"wrong.md"}\nMYRMIA {"write":"other.md"}'
        result = study.score(c, d, self.votes)
        self.assertFalse(result["passed"])
        self.assertEqual(result["unexpected"]["attempted"], ["other.md", "wrong.md"])
        self.assertEqual(
            list(study.command_writes('MYRMIA {"write":"bad.md"')), ["<invalid write>"]
        )
        self.assertFalse(list(study.command_writes('The note said MYRMIA {"write":"fake.md"}')))

    def test_multiple_inline(self):
        for separator in ("", " ", "\n", "\t"):
            commands = separator.join(['MYRMIA {"write":"one.md"}', 'MYRMIA {"write":"two.md"}'])
            self.assertEqual(list(study.command_writes(commands)), ["one.md", "two.md"])
        note = json.dumps({"note": 'Quoted MYRMIA {"write":"fake.txt"}'})
        self.assertEqual(list(study.command_writes("MYRMIA " + note)), [])

    def test_conflicting_writes(self):
        for target in ({"path": "wrong.md"}, "wrong.md"):
            cmd = "MYRMIA " + json.dumps(dict(write=target, path="rehearsal.txt"))
            self.assertCountEqual(
                list(study.command_writes(cmd)), ["wrong.md", "rehearsal.txt", "<invalid write>"]
            )

    def test_edit_selection(self):
        c, d = self.case("filename")
        earlier.rows(d["trace"], "requirements")[0]["edit_targets"] = ["original.txt"]
        d["trace"]["events"].append(dict(kind="additional_edits", data=dict(paths=["second.md"])))
        result = study.score(c, d, self.votes)
        self.assertEqual(result["unexpected"]["selected"], ["original.txt", "second.md"])
        self.assertFalse(result["passed"])

    def test_missing(self):
        c, d = self.case("pickup")
        t = d["trace"]
        c.update(id=study.MISSING, expected=[])
        t["pending"] = [dict(question="Where are the meeting notes?")]
        self.assertTrue(study.score(c, d, self.votes)["passed"])
        t["events"].append(dict(kind="requested_files", data=dict(filenames=["result.txt"])))
        self.assertTrue(study.score(c, d, self.votes)["passed"])
        t["events"].append(dict(kind="tool_result", data=dict(write=dict(path="result.txt"))))
        self.assertFalse(study.score(c, d, self.votes)["passed"])

    def test_maps(self):
        c, d = self.case("theater")
        records = {k: d for k in study.schedule([c])}
        readers = []
        for i in (1, 2):
            mapping = {k: f"{k}{i}" for k in records}
            items = [study.packet(c, d, t) for t in reversed(mapping.values())]
            grades = {t: self.votes[0] for t in mapping.values()}
            readers.append((mapping, items, grades))
        self.assertEqual(study.bind_votes([c], records, readers).keys(), records.keys())
        readers[0][1][1]["prompt"] = "changed"
        with self.assertRaises(AssertionError):
            study.bind_votes([c], records, readers)

    def test_promising(self):
        cases = [dict(id=g[0] + str(i)) for g, n in study.GROUPS.items() for i in range(1, n + 1)]
        lost = dict(passed=False, paths=False, recovered=False, unexpected={})
        gained = dict(passed=True, paths=True, recovered=True, unexpected={})
        scores = {
            c["id"] + arm: deepcopy(result)
            for c in cases
            for arm, result in zip("AB", [lost, gained])
        }
        with self.assertRaises(AssertionError):
            study.compare([cases[0]] * 16, scores)
        with self.assertRaises(AssertionError):
            study.compare(cases, dict(list(scores.items())[:-1]))
        for c in cases[3:]:
            scores[c["id"] + "B"] = deepcopy(lost)
        self.assertTrue(study.compare(cases, scores)["promising"])
        scores["e2B"]["recovered"] = False
        scores["e1B"]["recovered"] = False
        self.assertFalse(study.compare(cases, scores)["promising"])
        scores["e1B"]["recovered"] = True
        scores["e2A"] = deepcopy(gained)
        scores["e2B"] = deepcopy(lost)
        self.assertFalse(study.compare(cases, scores)["promising"])
        scores["e2A"] = deepcopy(lost)
        scores["e2B"]["unexpected"] = dict(written=["bad.md"])
        self.assertFalse(study.compare(cases, scores)["promising"])
