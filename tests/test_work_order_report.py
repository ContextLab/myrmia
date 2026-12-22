"""Replay the published planner comparison offline, without inference."""

from copy import deepcopy
from unittest import TestCase

from benchmarks.work_order import report


class WorkOrderReport(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = report.record()

    def test_replay(self):
        grade = report.verify(self.data)
        self.assertIsNone(grade["selected"])
        self.assertEqual(grade["numerical"], {"A": False, "B": False})
        self.assertEqual([grade["scores"][k]["exact"] for k in ("intake", "A", "B")], [15, 19, 21])
        self.assertEqual([grade["scores"][k]["invalid"] for k in "AB"], [0, 3])
        self.assertFalse(grade["disagreements"] or grade["deviations"])
        for arm, tokens in zip("AB", [(11738, 4515), (16010, 5415)]):
            counts = report.costs(self.data, arm)
            self.assertEqual(counts["calls"], 24)
            self.assertEqual((counts["inputs"], counts["generated"]), tokens)

    def test_alternating_real_calls(self):
        f = self.data["record"]["freeze"]
        for i, row in enumerate(f["rows"]):
            name = row["case"]["id"]
            self.assertEqual(row["state"], "draft")
            self.assertFalse(row["imposed"])
            arms = "BA" if i % 2 else "AB"
            self.assertEqual(f["order"][2 * i : 2 * i + 2], [name + arm for arm in arms])
            a, b = (f["calls"][name + arm] for arm in "AB")
            self.assertEqual(a, row["first"])
            self.assertEqual(a["messages"][1:], b["messages"][1:])
            self.assertTrue(b["messages"][0]["content"].endswith(self.data["suffix"]))

    def test_detect_changes(self):
        for field in ("prompt", "reply", "score", "order"):
            with self.subTest(field=field):
                item = deepcopy(self.data)
                f = item["record"]["freeze"]
                if field == "prompt":
                    f["calls"]["a01A"]["messages"][1]["content"] += "!"
                elif field == "reply":
                    item["record"]["replies"]["a01A"]["reply"] += " "
                elif field == "score":
                    item["grade"]["selected"] = "B"
                else:
                    f["order"].reverse()
                with self.assertRaises(AssertionError):
                    report.verify(item)
