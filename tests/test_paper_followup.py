"""Offline checks for the fresh long-paper cohort and interrupted scoring."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks import queued_trial as trial
from benchmarks.long_papers import grade, study
from tests.test_long_papers import rehearsal


class PaperFollowup(TestCase):
    def test_selection(self):
        self.assertIs(study.protocol([]), study.ORIGINAL)
        self.assertIs(study.protocol(["--followup"]), study.FOLLOWUP)
        with self.assertRaises(SystemExit):
            study.protocol(["--follow-up"])
        self.assertNotEqual(study.FOLLOWUP.series, study.SERIES)
        train = {str(i): {"qas": [{"question_id": str(i), "question": "test"}]} for i in range(68)}
        packet = study.qasper.Packet("test", "a" * 50000, {}, set())
        with (
            patch.object(study.qasper, "rank", side_effect=int),
            patch.object(study.qasper, "render", return_value=packet),
            patch.object(
                study.short, "assignment", return_value=[({"paper": p}, None) for p in ("13", "15")]
            ),
        ):
            original = [x for x, _ in study.papers(train)]
            followup = [x for x, _ in study.papers(train, study.FOLLOWUP)]
        self.assertEqual([x["paper"] for x in original], ["12", "14", "16", "17", "18", "19"])
        self.assertEqual([x["paper"] for x in followup], [str(i) for i in range(20, 26)])
        self.assertEqual([x["order"] for x in followup], ["DAB", "ABD", "BDA", "DBA", "BAD", "ADB"])
        for block in (followup[:3], followup[3:]):
            for i in range(3):
                self.assertEqual({x["order"][i] for x in block}, set("ABD"))

    def test_partial(self):
        plan = study.FOLLOWUP
        tasks = [
            ({"order": order, "paper": str(i), "question": "selected"}, None)
            for i, order in enumerate(plan.orders)
        ]
        manifest = {"revision": "test", "assigned": [item for item, _ in tasks]}
        chosen = {"question_id": "selected"}
        train = {"0": {"qas": [chosen, {"question_id": "unused", "answers": ["sentinel"]}]}}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            trial.save(root / "freeze.json", dict(manifest, packages={}))
            trial.save(root / "stop.json", {"captures": {"0-D": "d"}, "case": "0-A"})
            direct, _ = rehearsal("D", root)
            self.assertEqual(direct["reported_model"], trial.MODEL)
            with (
                patch.object(grade.intent, "clean"),
                patch.object(study, "manifest", return_value=manifest),
                patch.object(study, "tasks", return_value=tasks),
                patch.object(study, "packages", return_value={}),
                patch.object(grade.short_grade, "evaluator"),
                patch.object(grade.short, "verified", return_value=json.dumps(train)),
                patch.object(grade, "validate", return_value=direct),
                patch.object(
                    grade.short, "scores", return_value={"full": {"missing": True}}
                ) as score,
                patch.object(grade.short, "paired", side_effect=AssertionError),
            ):
                result, envelopes = grade.score(root, plan)
                self.assertEqual(score.call_count, 1)
                self.assertEqual(score.call_args.args[3]["qas"], [chosen])
                self.assertEqual(envelopes, [])
                self.assertFalse(result["complete"])
                self.assertEqual(set(result["summary"]), set("ABD"))
                self.assertEqual(result["summary"]["D"]["closed"], 1)
                self.assertEqual(result["rows"][0]["A"], {"status": "quarantined"})
                self.assertEqual(result["rows"][0]["B"], {"status": "unattempted"})
                direct["reported_model"] = "other"
                with self.assertRaises(AssertionError):
                    grade.score(root, plan)
                trial.save(root / "finished.json", {})
                with self.assertRaises(AssertionError):
                    grade.score(root, plan)

    def test_once_only_child(self):
        from benchmarks.long_papers import observe

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "0-D"
            folder.mkdir()
            item = {
                "order": "DAB",
                "prompt": study.short.hashed("prompt"),
                "rendered": study.short.hashed("paper"),
                "direct": study.short.hashed("prompt\n\npaper"),
            }
            trial.save(root / "freeze.json", {"assigned": [item]})
            trial.save(folder / "before.json", {})
            body = folder / "input.json"
            trial.save(body, {"prompt": "wrong", "text": "paper"})
            with self.assertRaises(AssertionError):
                observe.claim(root, folder, 0, "D")
            body.write_text(json.dumps({"prompt": "prompt", "text": "paper"}))
            self.assertEqual(observe.claim(root, folder, 0, "D").prompt, "prompt")
            with self.assertRaises(FileExistsError):
                observe.claim(root, folder, 0, "D")
            trial.save(root / "stop.json", {})
            with self.assertRaises(AssertionError):
                observe.claim(root, folder, 0, "D")

    def test_observer_failure_keeps_first_error(self):
        from benchmarks.long_papers import run

        with (
            patch.object(run, "invoke", side_effect=TimeoutError("first")),
            patch.object(run, "resources", side_effect=[{}, ValueError("second")]) as check,
            self.assertRaisesRegex(TimeoutError, "first"),
        ):
            run.measure("case", "packages", "D", 0, study.FOLLOWUP)
        self.assertEqual([c.args[1] for c in check.call_args_list], ["before", "after"])

    def test_stop_has_exact_prefix(self):
        from dataclasses import replace

        from benchmarks.long_papers import run

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = replace(study.FOLLOWUP, series=root)
            packet = study.qasper.Packet("prompt", "paper", {}, set())
            item = {"order": "DAB"}
            (root / "0-A").mkdir()  # fail setup of the second case

            def fake(case, *_):
                trial.save(case / "capture.json", {"calls": 1})
                return 0.1

            with (
                patch.object(study, "tasks", return_value=[(item, packet)]),
                patch.object(study, "packages", return_value={}),
                patch.object(run.intent, "clean"),
                patch.object(run, "resources", return_value={"active": True}),
                patch.object(run, "measure", side_effect=fake),
                patch("builtins.print", side_effect=BrokenPipeError()),
                self.assertRaises(FileExistsError),
            ):
                run.sweep(plan, {"assigned": [item], "revision": "test", "packages": {}})
            stop = json.loads((root / "stop.json").read_bytes())
            self.assertEqual(stop["case"], "0-A")
            self.assertFalse(stop["claimed"])
            self.assertEqual(list(stop["captures"]), ["0-D"])

    def test_ambiguous_envelopes_halt_the_observer(self):
        from benchmarks import short_observe
        from benchmarks.long_papers.observe import Wire
        from tests.test_models import reply

        for at, fields, rejects in (
            ("raw", {"reasoning": "example"}, True),
            ("choice", {"thinking": "example"}, True),
            ("choice", {"finish_reason": None}, True),
            ("choice", {"finish_reason": "unknown"}, True),
            ("choice", {"finish_reason": "tool_calls"}, True),
            ("message", {"content": None}, True),
            ("message", {"content": " "}, True),
            ("message", {"content": None, "refusal": "declined"}, False),
            ("choice", {"finish_reason": "length"}, False),
        ):
            raw = reply("ok")
            raw.update(
                model=trial.MODEL,
                usage={"prompt_tokens": 20, "completion_tokens": 1, "total_tokens": 21},
            )
            choice = raw["choices"][0]
            choice["message"]["role"] = "assistant"
            {"raw": raw, "choice": choice, "message": choice["message"]}[at].update(fields)
            wire = Wire()
            wire.post = lambda *args, raw=raw, **kwargs: raw
            args = (trial.ENDPOINT + "/chat/completions", short_observe.direct_payload("hello"))
            if rejects:
                with self.assertRaisesRegex(ValueError, "Ambiguous"):
                    wire(*args)
                self.assertTrue(wire.failed)
                with self.assertRaisesRegex(ValueError, "Earlier observation failed"):
                    wire(*args)
            else:
                self.assertIs(wire(*args), raw)
                self.assertTrue(wire.flags[0])
