"""Rehearse review collection with no network and no private material."""

import json
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks.long_papers import role_trial as rt
from tests.test_role_inputs import fixture


def reading():
    return {
        "idle_lanes": [".0"],
        "version": {"version": "0.40.25"},
        "memory": 60,
        "connected": 0,
        "unresolved": False,
        "disk": 25 * 2**30,
        "installed": {"digest": rt.trial.DIGEST},
        "active": [{"name": rt.trial.MODEL, "context_length": 262144, "digest": rt.trial.DIGEST}],
    }


def simulate(folder, *, fail=False, finish="stop", total=49):
    keys = [
        *rt.inputs.ORIGINALS,
        *(f"control-{i}-{value}" for i in range(4) for value in ("good", "bad")),
    ]
    data = {
        k: dict(
            fixture(),
            capture="archive",
            history=None,
            task={"source_notes": "source", "check_spec": "One and two"},
        )
        for k in keys
    }
    answers = {k: "PASS" if k.endswith("-good") else "FAIL" for k in keys}
    for level in ("visible", "full"):
        rt.trial.save(folder / (level + ".json"), answers)
    with (
        patch.object(rt.inputs, "seal", return_value=answers),
        patch.object(rt.inputs, "PRIVATE", folder),
    ):
        frozen = rt.manifest(data, "offline")

    def resources(path, name, **kw):
        assert kw["locked"] == {".0"}
        info = reading()
        rt.trial.save(path / (name + ".json"), info)
        if fail and name == "after":
            raise RuntimeError("interrupted")
        return info

    def post(url, payload, timeout):
        assert timeout == 180 and url == rt.trial.ENDPOINT + "/chat/completions"
        assert payload["model"] == rt.trial.MODEL
        return {
            "model": rt.trial.MODEL,
            "usage": {"prompt_tokens": 41, "completion_tokens": 8, "total_tokens": total},
            "choices": [
                {
                    **({"finish_reason": finish} if finish is not None else {}),
                    "message": {"role": "assistant", "content": "FAIL Correct the month."},
                }
            ],
        }

    with (
        patch.object(rt.review_trial, "resources", side_effect=resources),
        patch("benchmarks.short_observe.compat._post_json", side_effect=post) as mocked,
        patch.object(rt.review_trial, "progress"),
        patch.object(rt.intent, "clean"),
        patch.object(rt.live, "service_lanes", return_value=nullcontext({".0"})),
        patch.object(rt, "PROOF", folder / "proof.json"),
        patch.object(rt, "SERIES", folder / "series"),
    ):
        rt.collect(data, frozen)
        assert mocked.call_count == 51
        with TestCase().assertRaises(AssertionError):
            rt.collect(data, frozen)
    return data, frozen


class RoleTrial(TestCase):
    def test_complete(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            study = folder / "series"
            data, frozen = simulate(folder)
            self.assertEqual(rt.proof(study), rt.load(folder / "proof.json"))
            terminal, records = rt.verify(study, frozen, data)
            self.assertEqual(len(terminal["captures"]), 51)
            self.assertEqual(list(records)[:3], ["0-A-C", "0-A-S", "0-A-F"])
            self.assertEqual(len(rt.packets(records, True)), 17)
            short = rt.packets(records, False)
            self.assertEqual(len(short), 34)
            self.assertTrue(all("paper" not in p for p in short.values()))
            self.assertTrue(all(v[2]["verdict"] == "FAIL" for v in records.values()))
            extra = study / "extra.txt"
            extra.write_text("non-json")
            self.assertNotEqual(rt.proof(study), rt.load(folder / "proof.json"))
            extra.unlink()
            claim = study / "0-A-S/claim.json"
            claim.write_text(json.dumps({"payload": "changed"}))
            self.assertNotEqual(rt.proof(study), rt.load(folder / "proof.json"))
            with self.assertRaises(AssertionError):
                rt.verify(study, frozen, data)

    def test_unclosed_receipt(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                simulate(root, fail=True)
            study = root / "series"
            self.assertEqual(rt.proof(study), rt.load(root / "proof.json"))
            self.assertEqual(rt.load(study / "stop.json")["captures"], {})
            self.assertTrue((study / "0-A-C/capture.json").is_file())
            self.assertFalse((study / "0-A-S").exists())

    def test_control_uncertainty(self):
        self.assertEqual(
            rt.targets("control-0-good", "uncertain", "PASS"),
            {"C": "uncertain", "S": "uncertain", "F": "PASS"},
        )
        self.assertEqual(set(rt.targets("control-0-good", "PASS", "FAIL").values()), {"uncertain"})
        self.assertEqual(rt.targets("0-A", "PASS", "FAIL")["S"], "uncertain")

    def test_line_number_does_not_supply_the_paragraph_id(self):
        row = {
            "packet": {"paper": "Header\n[E32] First. Last.\n[E10] Statement. End."},
            "task": {
                "source_notes": "paper.txt:1 Header\npaper.txt:2 Last.\npaper.txt:2 [E32] First.\npaper.txt:3 End."
            },
        }
        self.assertEqual(
            rt.excerpt_access(row),
            {"passages": 4, "labeled": 3, "missing_here": 2, "missing_throughout": 1},
        )

    def test_invalid_envelope_keeps_only_validated_cost(self):
        from benchmarks.long_papers.review_grade import stopped_usage

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(ValueError, "Ambiguous response envelope"):
                simulate(root, finish="bogus")
            study = root / "series"
            terminal = rt.load(study / "stop.json")
            receipt = stopped_usage(study, terminal)
            self.assertEqual((receipt["input"], receipt["generated"]), (41, 8))
            self.assertFalse((study / "0-A-C/capture.json").exists())
            self.assertNotIn("month", (study / "0-A-C/usage.json").read_text())
            self.assertFalse(terminal["captures"])

    def test_missing_finish_and_unknown_costs(self):
        for total in (49, 50):
            with TemporaryDirectory() as tmp:
                root = Path(tmp)
                with self.assertRaises((AssertionError, KeyError)):
                    simulate(root, finish=None, total=total)
                case = root / "series/0-A-C"
                self.assertFalse((case / "capture.json").exists())
                self.assertEqual((case / "usage.json").exists(), total == 49)

    def test_issue_with_model_or_cache(self):
        usage = {
            "prompt_tokens": 24,
            "completion_tokens": 5,
            "total_tokens": 29,
            "prompt_tokens_details": {"cached_tokens": 25},
        }
        counts = rt.review_trial.numeric_usage
        self.assertIsNone(counts({"model": "different", "usage": usage}, 512))
        self.assertIsNone(counts({"model": rt.trial.MODEL, "usage": usage}, 512)["cached"])

    def test_conflicting_reasoning_keeps_only_consistent_totals(self):
        usage = {
            "prompt_tokens": 41,
            "completion_tokens": 8,
            "total_tokens": 49,
            "reasoning_tokens": 3,
            "completion_tokens_details": {"reasoning_tokens": 0},
        }
        raw = {"model": rt.trial.MODEL, "usage": usage}
        self.assertEqual(
            rt.review_trial.numeric_usage(raw, 512),
            {"input": 41, "generated": 8, "usd": 0, "cached": None, "reasoning": None},
        )
        usage["completion_tokens_details"]["reasoning_tokens"] = 3
        self.assertEqual(rt.review_trial.numeric_usage(raw, 512)["reasoning"], 3)
