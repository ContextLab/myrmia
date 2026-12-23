"""Rehearse the single-use request, blind reviews and failure accounting offline."""

from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks.field_return.report import record
from benchmarks.long_papers import capacity_trial as cap, photo_day
from tests.test_festival import rehearsal
from tests.test_planner_inputs import inventory

CASE = photo_day.CASE
FULL = dict(
    items=[1] * 10, citations=2, usability=1, unsupported=[], why="All instructions are cited."
)


def simulate(root, *, read_pages=False):
    with rehearsal(root, case=CASE, read_pages=read_pages):
        CASE.run(root)
    return CASE.report(root / "series")


class PhotoDay(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.root = self.folder / "photo-day"
        self.a = self.folder / "review-a.json"
        self.b = self.folder / "review-b.json"

    def test_three_routes_one_reply(self):
        info = simulate(self.root)
        with rehearsal(self.root, case=CASE), self.assertRaisesRegex(ValueError, "Attempt exists"):
            CASE.run(self.root)
        series = self.root / "series"
        self.assertEqual(info, CASE.report(series))
        with self.assertRaises(ValueError):
            replace(CASE, product="other").report(series)
        blind = cap.read(self.root / "blind.json")
        self.assertEqual(len(blind["replies"]), 1)
        html = (self.root / "walkthrough.html").read_text()
        self.assertIn("Family Photo Day exercise", html)
        self.assertNotIn("Festival desk", html)
        self.assertNotIn("grading key", html)
        self.assertEqual(set(record(html)), {"0-A", "0-D", "0-P"})
        for arm in "AP":
            trace = cap.read(series / "0" / arm / "capture.json")["trace"]
            self.assertEqual(trace["request"]["goal"], blind["prompt"])
            first = next(x["data"] for x in trace["events"] if x["kind"] == "send")
            self.assertEqual(
                inventory(first["payload"]["messages"])["samples"],
                [dict(id=0, start=0, text=blind["attachment"], next=None)],
            )
            self.assertNotIn(blind["key"], str(trace))
        direct = cap.read(series / "0/D/capture.json")["record"]["payload"]["messages"]
        self.assertEqual(
            direct, [dict(role="user", content=blind["prompt"] + "\n\n" + blind["attachment"])]
        )
        (reply,) = blind["replies"]
        vote = dict(packet=info["review"], decisions={reply: FULL})
        self.a.write_text(json.dumps(vote))
        self.b.write_text(json.dumps(vote))
        scores = photo_day.scores(info, self.folder)
        self.assertEqual(set(scores["grades"]), {reply})
        self.assertEqual(list(scores["outcomes"].values()), ["accepted"] * 3)
        (self.root / "blind.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "Changed review copy"):
            CASE.report(series)

    def test_refusal(self):
        info = simulate(self.root, read_pages=True)
        html = (self.root / "walkthrough.html").read_text()
        self.assertNotIn("Grading took place afterwards.", html)
        for name in "AP":
            arm = info["arms"][name]
            self.assertEqual(arm["state"], "closed")
            self.assertIsNone(arm["reply"])
        self.assertIn("Finish now. Final call. No more tools.", html)

    def test_setup_and_interruption(self):
        def fail(server, path, packet, arm):
            path.mkdir()
            raise ValueError("Before dispatch")

        with (
            rehearsal(self.root, case=CASE),
            patch.object(cap, "run_arm", fail),
            self.assertRaisesRegex(ValueError, "Before dispatch"),
        ):
            CASE.run(self.root)
        info = CASE.report(self.root / "series")
        self.assertEqual(info["arms"]["A"]["state"], "setup_interrupted")
        self.assertFalse((self.root / "walkthrough.html").exists())
        self.assertFalse(photo_day.scores(info, self.folder)["grades"])
        self.a.write_text("{}")
        with self.assertRaises(ValueError):
            photo_day.scores(info, self.folder)
        other = self.folder / "late"
        with (
            rehearsal(other, interrupt=True, case=CASE),
            self.assertRaisesRegex(ValueError, "Direct interrupted"),
        ):
            CASE.run(other)
        info = CASE.report(other / "series")
        self.assertEqual(
            [v["state"] for v in info["arms"].values()], ["closed", "interrupted", "unstarted"]
        )
        self.assertEqual(set(record((other / "walkthrough.html").read_text())), {"0-A"})

    def test_votes(self):
        info = dict(
            review="current",
            arms={
                "A": dict(state="closed", reply="one"),
                "D": dict(state="closed", reply="two"),
                "P": dict(state="closed", reply=None),
            },
        )
        vote = dict(packet="current", decisions=dict(one=FULL, two=FULL))
        self.a.write_text(json.dumps(vote))
        with self.assertRaises(ValueError):
            photo_day.scores(info, self.folder)
        self.b.write_text(
            json.dumps(dict(vote, decisions=dict(one=FULL, two=dict(FULL, items=[0.5] * 10))))
        )
        result = photo_day.scores(info, self.folder)
        self.assertEqual(result["outcomes"], dict(A="accepted", D="failed", P="ineligible"))
        self.assertEqual(result["grades"]["two"][1]["points"], 8)
        self.assertFalse(photo_day.grade(dict(FULL, unsupported=["Wrong address."]))["accepted"])
        for bad in [
            dict(vote, packet="stale"),
            dict(vote, decisions=dict(one=FULL)),
            dict(vote, decisions=dict(one=FULL, two=FULL, three=FULL)),
        ]:
            self.b.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                photo_day.scores(info, self.folder)
        self.b.write_text(json.dumps(vote).replace('"one":', '"one": {}, "one":'))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            photo_day.scores(info, self.folder)
        for patch_ in [
            dict(items=[True] * 10),
            dict(items=[]),
            dict(citations=3),
            dict(usability=2),
            dict(why=" "),
            dict(unsupported=[""]),
        ]:
            with self.assertRaises(ValueError):
                photo_day.grade(dict(FULL, **patch_))
