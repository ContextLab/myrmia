"""Offline exercise of the live collection path, including real label accounting."""

import os
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks.long_papers import grade, live, passage_trial, run, study
from benchmarks import queued_trial as trial
from tests.test_live_planning import simulate
from myrmia.store import Store
from tests.test_paragraph_delivery import ANSWER, BODY, EXTRA


def exercise(folder, arm, answers=None, body=BODY, **options):
    packet = study.qasper.Packet

    def supplied(prompt, _, *args):
        return packet(prompt, body, *args)

    with patch.object(study.qasper, "Packet", side_effect=supplied):
        source, data = simulate(
            folder, arm, root_answers=answers, plan=study.PASSAGE_TRIAL, **options
        )
    return source, data, passage_trial.audit(data, source, arm)


GOOD = ["bad", ANSWER, 'PASS "15" "A17"']


class PassageTrial(TestCase):
    def test_rehearse(self):
        for arm in "ALD":
            with self.subTest(arm=arm), TemporaryDirectory() as tmp:
                _, data, result = exercise(Path(tmp), arm, GOOD if arm != "D" else None)
                if arm == "D":
                    self.assertFalse(result)
                    continue
                self.assertEqual(data["answer"], ANSWER)
                calls = result["opportunities"]
                self.assertEqual(len(calls), 3 if arm == "L" else 0)
                self.assertTrue(all(c["sent"] and c["entries"] == 1 for c in calls))

    def test_no_verdict_or_association(self):
        with TemporaryDirectory() as tmp:
            _, data, result = exercise(
                Path(tmp), "L", [ANSWER, "unsure"], BODY.replace("[A17]", "")
            )
            self.assertFalse(data["returned"])
            offers = result["opportunities"]
            self.assertTrue(offers)
            self.assertTrue(all(o["reason"] == "no matching labels" for o in offers))

    def test_verified_omissions_and_read(self):
        with TemporaryDirectory() as tmp:
            _, _, result = exercise(Path(tmp), "L", ['MYRMIA {"read":0,"offset":0}', *GOOD])
            self.assertEqual(
                [r["role"] for r in result["opportunities"]],
                ["integrate", "integrate", "repair", "verify"],
            )

    def test_heading_in_writer_reply(self):
        for arm in ("A", "L"):
            with self.subTest(arm=arm), TemporaryDirectory() as tmp:
                _, _, result = exercise(
                    Path(tmp),
                    arm,
                    ["Here is the answer" + EXTRA, "FAIL answer", *GOOD[1:]],
                    question="How many Blue labels (count) did the paper mention?",
                )
                self.assertTrue(result["prior_headings"])
                self.assertEqual(bool(result["opportunities"]), arm == "L")
        payload = dict(messages=[dict(content=EXTRA)])
        with self.assertRaises(AssertionError):
            passage_trial.copies(payload, [EXTRA.replace("A17", "A18")])

    def test_complete_and_interrupted_grading(self):
        self.assertIs(study.protocol(["--passage-trial"]), study.PASSAGE_TRIAL)
        self.assertEqual(study.PASSAGE_TRIAL.offset, 24)
        self.assertEqual(len(set(study.PASSAGE_TRIAL.orders)), 6)
        self.assertTrue(all(set(order) == set("LAD") for order in study.PASSAGE_TRIAL.orders))
        with TemporaryDirectory() as tmp:
            saved = Path(tmp)
            for arm in "LAD":
                (saved / arm).mkdir()
                packet, _, _ = exercise(saved / arm, arm, GOOD if arm != "D" else None)
            for stopped in (True, False):
                with self.subTest(stopped=stopped), TemporaryDirectory() as place:
                    self.score_fixture(saved, Path(place), packet, stopped)

    def score_fixture(self, saved, root, packet, stopped):
        plan = replace(study.PASSAGE_TRIAL, series=root)
        item = dict(order="LAD", paper="test", question="q")
        frozen = dict(assigned=[item], revision="test", packages={})
        trial.save(root / "freeze.json", frozen)

        def transport(case, packages, arm, *args):
            trial.save(case / "worker-start.json", {})
            if stopped and arm == "A":
                raise TimeoutError()
            for name in ("before", "after"):
                trial.save(case / (name + ".json"), {"idle_lanes": [".0"]})
            (case / "capture.json").write_bytes((saved / arm / "capture.json").read_bytes())
            return 1

        with (
            patch.object(study, "PASSAGE_TRIAL", plan),
            patch.object(study, "tasks", return_value=[(item, packet)]),
            patch.object(study, "packages", return_value={}),
            patch.object(study, "manifest", return_value=frozen),
            patch.object(run.intent, "clean"),
            patch.object(run, "resources", return_value={"active": True}),
            patch.object(run, "measure", side_effect=transport),
            patch.object(run, "progress"),
            patch.object(live.gate, "validate"),
            patch.object(trial, "loaded"),
            patch.object(
                grade.short, "verified", return_value='{"test":{"qas":[{"question_id":"q"}]}}'
            ),
            patch.object(grade.short_grade, "evaluator"),
            patch.object(
                grade.short,
                "scores",
                return_value={
                    "full": {"missing": False, "evidence": 0},
                    "text": {"answer": 0, "evidence": 0},
                },
            ) as score,
        ):
            if stopped:
                with self.assertRaises(TimeoutError):
                    run.sweep(plan, frozen)
            else:
                run.sweep(plan, frozen)
            result, packets = grade.score(root, plan)
            self.assertEqual(result["complete"], not stopped)
            self.assertEqual(len(packets), 1 if stopped else 3)
            self.assertEqual(score.call_count, len(packets))
            self.assertEqual(len(result["rows"][0]["L"]["labels"]["opportunities"]), 3)
            if stopped:
                self.assertEqual(result["summary"]["A"]["quarantined"], 1)
                self.assertEqual(result["summary"]["D"]["unattempted"], 1)
                self.assertEqual(set(result["summary"]), set("LAD"))
            else:
                self.assertEqual(set(result["summary"]), {"A", "L", "D", "L-A", "L-D", "A-D"})

    def test_refused_continuation_is_not_exposure(self):
        with TemporaryDirectory() as tmp, patch.object(Store, "next_round", return_value=False):
            source, data, record = exercise(Path(tmp), "L", ['MYRMIA {"read":0,"offset":0}', *GOOD])
        self.assertEqual(
            record["unsent"], [dict(role="integrate", reason="Tool loop stopped by run limits")]
        )
        self.assertEqual(len(record["opportunities"]), len(data["fits"]) - 1)
        del next(f for f in data["fits"] if "stop" in f)["stop"]
        with self.assertRaises(AssertionError):
            passage_trial.audit(data, source, "L")

    def test_wrong_arm_and_unmatched_deliveries(self):
        with TemporaryDirectory() as tmp:
            source, data, _ = exercise(Path(tmp), "L", GOOD)
        with self.assertRaises(AssertionError):
            passage_trial.audit(data, source, "A")
        for key in ("before", "after", "window", "info"):
            broken = deepcopy(data)
            broken["fits"][0][key] = None
            with self.subTest(key=key), self.assertRaises((AssertionError, ValueError)):
                passage_trial.audit(broken, source, "L")
        for change in ("missing", "moved", "bad_id", "trim", "duplicate"):
            broken = deepcopy(data)
            sends = [e["data"] for e in broken["trace"]["events"] if e["kind"] == "send"]
            writer = sends[-3]
            first = writer["payload"]["messages"][0]
            if change == "missing":
                del writer["paragraph_labels"]
            elif change == "moved":
                sends[0]["paragraph_labels"] = writer.pop("paragraph_labels")
            elif change == "bad_id":
                first["content"] = first["content"].replace("→ [A17]", "→ [A19]")
                broken["fits"][0]["after"] = passage_trial.digest(writer["payload"])
            elif change == "trim":
                writer["payload"]["max_tokens"] -= 1
                broken["fits"][0]["after"] = passage_trial.digest(writer["payload"])
            else:
                broken["fits"].append(broken["fits"][0])
            with self.subTest(change=change), self.assertRaises((AssertionError, ValueError)):
                passage_trial.audit(broken, source, "L")


if __name__ == "__main__":
    import myrmia

    assert Path(myrmia.__file__).resolve().parents[1] == Path.cwd().parent / "packages" / "A"
    arm = os.environ["PAPER_ARM"]
    _, data, result = exercise(Path.cwd(), arm, GOOD if arm != "D" else None)
    assert bool(result.get("opportunities")) == (arm == "L")
    assert data["answer"]
    print(arm, "isolated delivery rehearsal passed")
