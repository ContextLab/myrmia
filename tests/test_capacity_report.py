"""Check packet blinding, publication credit and display using simulated observations."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from benchmarks.long_papers import capacity_report as report
from tests.test_capacity_trial import ANSWER, PACKET, cap, fake

ITEM = dict(paper="paper", question="q", order=cap.ORDER)
RESULTS = {"A": ({}, ANSWER), "W": ({}, ANSWER), "P": ({}, "broken"), "D": ({}, None)}


def review(packet, decision):
    return dict(
        packet=cap.smoke.digest(packet),
        decisions={k: dict(decision=decision, why="Reviewed") for k in packet["replies"]},
    )


def rehearsal(folder):
    with fake(folder), patch.object(cap, "inputs", return_value=(ITEM, PACKET)):
        cap.execute(folder, dict(ITEM, commit="fake"), PACKET)
        manifest, source, results = cap.replay(folder)
    scores = {k: dict(full=dict(missing=0), malformed=False) for k in results}
    html = report.reading(folder, source, results, scores)
    page = folder / "reader.html"
    page.write_text(html)
    return page, report.summarize(folder, manifest, results, scores, source.text)


class Grading(TestCase):
    def test_votes(self):
        packet = report.packet_for(ITEM, PACKET, RESULTS)
        self.assertEqual(sorted(packet), ["paper", "prompt", "replies"])
        self.assertEqual(list(packet["replies"].values()), [ANSWER])
        a = review(packet, "supported")
        b = review(packet, "uncertain")
        votes = report.verify_votes(packet, [a, b])
        self.assertEqual(list(votes.values()), [["supported", "uncertain"]])
        for bad in (
            [a],
            [a, dict(b, packet="unknown")],
            [a, dict(b, decisions={})],
            [a, review(packet, "maybe")],
        ):
            with self.assertRaises(ValueError):
                report.verify_votes(packet, bad)
        empty = report.packet_for(ITEM, PACKET, {"A": ({}, None)})
        self.assertEqual(report.verify_votes(empty, []), {})

    def test_scoring(self):
        packet = report.packet_for(ITEM, PACKET, RESULTS)
        train = {"paper": dict(qas=[dict(question_id="q"), dict(question_id="other")])}

        def expected(papers, mode):
            self.assertEqual(papers["paper"]["qas"], [dict(question_id="q")])
            return {"q": [dict(type="extractive", evidence=["Blue 15 units."])]}

        native = SimpleNamespace(
            get_answers_and_evidence=expected,
            evaluate=lambda refs, pred: {
                "Answer F1": bool(pred),
                "Evidence F1": bool(pred),
                "Missing predictions": int(not pred),
            },
        )
        with (
            patch.object(report.short, "verified", return_value=json.dumps(train)),
            patch.object(report.short_grade, "evaluator", return_value=native),
        ):
            for other in ("supported", "uncertain", "unsupported"):
                votes = report.verify_votes(
                    packet, [review(packet, "supported"), review(packet, other)]
                )
                result = report.scores(ITEM, PACKET, RESULTS, votes)
                self.assertEqual(result["A"]["supported"], other == "supported")
                self.assertEqual(result["A"], result["W"])
                self.assertEqual(result["P"]["full"]["missing"], 1)
                self.assertTrue(result["P"]["malformed"])
                self.assertFalse(result["D"]["malformed"])
                self.assertFalse(result["D"]["supported"])

    def test_rehearsal(self):
        with TemporaryDirectory() as tmp:
            page, totals = rehearsal(Path(tmp))
            records = report.report.record(page.read_text())
            self.assertEqual(len(records), 5)
            for arm, result in totals["arms"].items():
                if arm == "D":
                    continue
                self.assertEqual(result["calls"], len(records["0-" + arm]["data"]["steps"]))
                self.assertEqual(result["process"]["writer_inputs"], 1)

    def test_pending_and_stopped(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with fake(root, note=True) as server:
                cap.run_arm(server, root / "W", PACKET, "W")
            data = cap.read(root / "W" / "capture.json")
            report.followup.prepare(data, PACKET)
            events = [step["changes"]["Shared storage"] for step in data["steps"]]
            self.assertIn("Note pending", events[1][0])
            self.assertEqual(events[2], ["Shared a note · Blue 15"])
            (root / "failure.json").write_text(json.dumps(dict(opened=["A", "W"], attempted=["A"])))
            arms = report.summarize(root, ITEM, {}, {}, PACKET.text)["arms"]
            self.assertEqual(arms["W"], dict(state="preflight stop"))
            self.assertEqual(arms["A"], dict(state="interrupted"))
            self.assertEqual(arms["S"], dict(state="unstarted"))
