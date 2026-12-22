"""Independent cohort mechanics on unrelated synthetic cases. No service."""

from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from benchmarks import name_holdout as study


class Independent(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        hashes = {}
        self.keys = {}
        self.replies = {}
        for prefix in "ab":
            rows = []
            for i in range(1, 21):
                key = f"{prefix}{i:02}"
                goal = f"Desk {key}. "
                if i == 1:
                    rows.append(dict(id=key, goal=goal + "What time is lunch?", inputs=[]))
                    self.keys[key] = []
                    continue
                outputs = [] if i <= 10 else ["Seat Plan.md"] if i <= 15 else ["x.txt", "y.txt"]
                names = outputs or ["queue.csv"]
                action = "Please call the files " if outputs else "How would I describe "
                goal += action + " and ".join(f'"{n}"' for n in names)
                rows.append(dict(id=key, goal=goal, inputs=[]))
                self.keys[key] = outputs
                reply = {f"m{j}": n if outputs else "NONE" for j, n in enumerate(names)}
                self.replies[key] = dict(reply=json.dumps(reply), finish="stop")
            raw = json.dumps(rows).encode()
            (self.root / f"{prefix}.json").write_bytes(raw)
            hashes[prefix] = study.trial.digest(raw)
        self.hashes = hashes
        self.rows = study.questions(self.root, hashes)

    def results(self):
        return study.evaluate(self.rows, self.replies, self.keys)

    def test_schedule(self):
        self.assertEqual(
            [r["id"] for r in self.rows[:6]], ["a01", "b01", "b02", "a02", "a03", "b03"]
        )
        calls = study.schedule(self.rows)
        self.assertEqual(len(calls), 38)
        self.assertEqual(list(calls)[:4], ["b02", "a02", "a03", "b03"])
        for row in self.rows:
            if row["id"] in calls:
                self.assertEqual(calls[row["id"]], study.roles.payload(row, "B"))
        report = self.results()
        self.assertEqual(
            Counter(r["results"]["B"]["state"] for r in report), {"mechanical": 2, "decided": 38}
        )
        self.assertTrue(study.advances(report, resolved=True))
        self.assertFalse(study.advances(report, resolved=False))

    def test_key_collisions(self):
        groups = {
            prefix: [
                dict(id=k, outputs=v, why="clear")
                for k, v in self.keys.items()
                if k.startswith(prefix)
            ]
            for prefix in "ab"
        }
        self.assertEqual(study.check_keys(self.rows, groups), self.keys)
        with patch.dict(groups["a"][10], id="a12"), self.assertRaisesRegex(ValueError, "key IDs"):
            study.check_keys(self.rows, groups)
        row = next(r for r in self.rows if r["id"] == "a11")
        row["inputs"] = ["seat plan.MD"]
        with self.assertRaises(ValueError):
            study.check_keys(self.rows, groups)

    def test_mixed_abstention_and_extra(self):
        self.replies["b12"]["reply"] = '{"m0":"UNSURE","m1":"x.md"}'
        r = self.results()
        self.assertFalse(study.advances(r, resolved=True))

    def test_incomplete_or_stopped(self):
        del self.replies["b02"]
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.results()
        with (
            patch.object(study, "registration", side_effect=AssertionError),
            self.assertRaisesRegex(ValueError, "Stopped"),
        ):
            study.grade(self.root)

    def test_negative_control(self):
        self.replies["a02"]["reply"] = '{"m0":"UNSURE"}'
        self.assertFalse(study.advances(self.results(), resolved=True))

    def test_input_drift(self):
        (self.root / "b.json").write_bytes(b"[]")
        with self.assertRaisesRegex(ValueError, "Question bytes"):
            study.questions(self.root, self.hashes)

    def test_no_baseline_gain(self):
        r = self.results()
        for x in r:
            x["results"]["current"]["exact"] = True
        self.assertFalse(study.advances(r, resolved=True))

    def test_author_threshold(self):
        for k in ["a11", "a12", "a13"]:
            self.replies[k]["reply"] = '{"m0":"NONE"}'
        r = self.results()
        for x in r:
            x["results"]["current"]["exact"] = False
        self.assertFalse(study.advances(r, resolved=True))
