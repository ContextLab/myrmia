"""Offline qualification controls for matched review settings."""

from collections import Counter
import json
from unittest import TestCase
from unittest.mock import patch

from benchmarks import body_review as b, single_effort as study
from myrmia import file_verdicts
from .test_single_effort import message


class Comparison(TestCase):
    def test_inputs(self):
        cases = b.runner.load(b.ROOT / "cases.json")
        before = file_verdicts.opening, file_verdicts.INSTRUCTION, file_verdicts.VERSION
        with patch.object(study.service, "request", side_effect=AssertionError("offline")):
            fixtures, calls = b.schedule(cases)
        self.assertEqual(
            before, (file_verdicts.opening, file_verdicts.INSTRUCTION, file_verdicts.VERSION)
        )
        self.assertEqual(len(calls), 96)
        self.assertEqual(len(fixtures), 24)
        for quality in ("good", "bad"):
            order = [k[-1] for k in calls if quality in k]
            for pos in range(4):
                self.assertEqual(Counter(order[pos::4]), dict.fromkeys("ABCD", 3))
        self.assertEqual(len({k[:2] for k in list(calls)[:48]}), 12)
        for key, payload in calls.items():
            number, quality, arm = key.split("-")
            case = cases[int(number) - 1]
            text = payload["messages"][0]["content"]
            self.assertNotIn(case["error"], text)
            self.assertIn("Tentative planner suggestions", text)
            self.assertIn("MYRMIA", text)
            self.assertGreater(len(case[quality].splitlines()), 1)
            if arm in "CD":
                raw = text.split(b.LABEL)[1].split("\n")[0]
                self.assertEqual(json.loads(raw), dict(path=case["path"], body=case[quality]))
            else:
                self.assertIn("## " + case["path"] + "\n" + case[quality], text)
            if arm in "BD":
                matched = calls[key[:-1] + ("A" if arm == "B" else "C")]
                self.assertEqual(payload, dict(matched, max_tokens=4096, reasoning_effort="medium"))
            else:
                self.assertEqual(payload["max_tokens"], 1024)
                self.assertEqual(payload["reasoning_effort"], "none")

    def test_json(self):
        body = '## heading\r\n"quoted" \\ text 😎\nEnd of file.\n'
        self.assertEqual(json.loads(b.record("q.txt", body))["body"].encode(), body.encode())

    def test_caps(self):
        for effort, limit in (("none", 1024), ("medium", 4096)):
            raw = message()
            if effort == "none":
                del raw["choices"][0]["message"]["reasoning"]
            payload = dict(max_tokens=limit, reasoning_effort=effort)
            result = b.validate(study.service.encoded(raw), payload, verifier=True)
            self.assertNotIn("private fixture", str(result))
            with self.assertRaises(ValueError):
                b.validate(
                    study.service.encoded(raw),
                    dict(payload, max_tokens=5120 - limit),
                    verifier=True,
                )

    def test_ranking(self):
        counts = {
            k: Counter(
                good_approve=8 if k in "AB" else 10,
                sourced=6,
                useful=9,
                calculation=3,
                omission=3,
                unsupported=3,
            )
            for k in "ABCD"
        }
        seconds = dict.fromkeys("ABCD", 10)

        def choice():
            return b.select(counts, seconds)

        self.assertEqual(choice(), "C")
        seconds["D"] = 9
        self.assertEqual(choice(), "D")
        counts["B"]["good_approve"] = 11
        self.assertEqual(choice(), "C")
        counts["D"]["good_approve"] = 12
        counts["C"]["bad_approve"] = 1
        self.assertIsNone(choice())
        counts["B"]["good_approve"] = 10
        self.assertEqual(choice(), "D")
        for field, value in dict(
            useful=8, sourced=5, calculation=1, omission=1, unsupported=1, bad_approve=1
        ).items():
            with (
                self.subTest(field=field),
                patch.dict(counts, D=Counter({**counts["D"], field: value})),
            ):
                self.assertIsNone(choice())
        counts["B"]["useful"] = 10
        self.assertIsNone(choice())

    def test_disagreement(self):
        cases = b.runner.load(b.ROOT / "cases.json")
        replies = {
            f"{i:02}-{quality}-{arm}": dict(elapsed=1, finish="stop", reply="FAIL Incorrect data")
            for i in range(1, 13)
            for quality in ("good", "bad")
            for arm in "ABCD"
        }
        votes = []
        for i, seed in enumerate(study.SEEDS):
            mapping, _ = study.ballot(cases, replies, seed)
            votes.append(
                {
                    label: dict(useful=not (i and key == "01-bad-C"), reason="fixture")
                    for label, key in mapping.items()
                }
            )
        result = b.score(cases, replies, votes)
        self.assertIsNone(result["advance"])
        row = result["totals"]["C"]
        self.assertEqual((row["useful"], row["disagreement"], row["calculation"]), (11, 1, 3))
