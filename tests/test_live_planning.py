"""No-network rehearsals and negative controls for the planning allocation study."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks import queued_trial as trial
from benchmarks.long_papers import grade, live, observe, study
from myrmia.workers import openai_compat as adapter
from tests.test_models import reply
from tests.test_tree_planning import DRAFT


def simulate(
    case,
    arm,
    *,
    cap=False,
    fail=False,
    window=262144,
    root_answers=None,
    question="What is the count for Blue?",
    plan=study.ALLOCATION,
):
    source = study.qasper.Packet(
        question + "\n\n" + study.qasper.CONTRACT,
        "[E1] Blue 15 units.\n" * 2600,
        {},
        set(),
    )

    sent = 0
    scripted = iter(root_answers or [])

    def post(url, payload, **kwargs):
        nonlocal sent
        sent += 1
        messages = payload["messages"]
        if fail and sent == 2:
            raise TimeoutError("fake")
        prompt = messages[0]["content"]
        text = '{"answer":"15","evidence":["E1"]}'
        if "subtasks" in prompt:
            text = (
                DRAFT if not cap else 'MYRMIA {"read":0,"offset":' + str(len(messages) * 100) + "}"
            )
        elif "Summarize this passage" in prompt or "Merge ordered summaries" in prompt:
            text = "Blue 15 units [E1]."
        elif root_answers is not None:
            text = next(scripted)
        elif "acceptance checker" in prompt.lower():
            text = 'PASS "15" "E1"'
        value = reply(text)
        value["choices"][0]["message"]["role"] = "assistant"
        return dict(
            value,
            model=trial.MODEL,
            usage={"prompt_tokens": 120, "completion_tokens": 10, "total_tokens": 130},
        )

    ps = {"models": [{"name": trial.MODEL, "context_length": window, "digest": trial.DIGEST}]}
    with (
        patch.dict(os.environ, HOME=str(case / "home")),
        patch("myrmia.documents._get_json", return_value=ps),
        patch.object(adapter, "_get_json", return_value=ps),
        patch.object(adapter, "_post_json", side_effect=post),
    ):
        observe.collect(source, arm, case, wire=live.Accounting(), plan=plan)
    raw = (case / "capture.json").read_bytes()
    data = json.loads(raw)
    if root_answers is None:
        assert data["answer"]
    assert data["input"] == data["calls"] * 120
    trial.save(case / "input.json", {"prompt": source.prompt, "text": source.text})
    trial.save(case / "closed.json", {"digest": trial.digest(raw)})
    assert data == grade.validate(case, trial.digest(raw), arm, source)
    return source, data


class LivePlanning(TestCase):
    def test_planner_limit(self):
        with TemporaryDirectory() as tmp:
            cases = []
            for arm in "AP":
                case = Path(tmp) / arm
                case.mkdir()
                packet, data = simulate(case, arm, cap=True)
                trace = data["trace"]
                self.assertFalse(trace["balance"]["discrepancies"])
                self.assertEqual(trace["balance"]["uncommitted"], 2 if arm == "P" else 0)
                with self.assertRaises(AssertionError):
                    grade.validate(
                        case,
                        trial.digest((case / "capture.json").read_bytes()),
                        "A" if arm == "P" else "P",
                        packet,
                    )
                cases.append(trace["balance"]["planning"])
            self.assertEqual(cases[0] - cases[1], 2)

    def test_closure(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            case = root / "0-P"
            case.mkdir()
            for key in ("start", "input", "capture", "worker-start", "before", "after"):
                trial.save(case / (key + ".json"), {"idle_lanes": [".0"]})
            (case / "capture.json").write_text('{"trace":{"events":[]}}')
            files = live.closure_files(case)
            trial.save(case / "closed.json", {"files": files, "digest": files["capture.json"]})
            seal = trial.digest((case / "closed.json").read_bytes())
            terminal = {"closures": {"0-P": seal}, "captures": {"0-P": files["capture.json"]}}
            with patch.object(live.gate, "validate"), patch.object(trial, "loaded"):
                live.validate_closures(root, terminal)
                (case / "before.json").write_text('{"changed":true}')
                with self.assertRaises(AssertionError):
                    live.validate_closures(root, terminal)

    def test_first_transport_failure(self):
        for arm in "AP":
            with TemporaryDirectory() as tmp:
                case = Path(tmp)
                with self.assertRaises(AssertionError):
                    simulate(case, arm, cap=True, fail=True)
                row = json.loads((case / "failure.json").read_bytes())
                self.assertEqual(row["phase"], "dispatch uncertain")
                self.assertEqual(row["error"], "TimeoutError")
                self.assertEqual(row["started"], 2)
                self.assertEqual(len(row["known"]), 1)
                self.assertFalse((case / "capture.json").exists())

    def test_metadata_failure(self):
        with TemporaryDirectory() as tmp:
            case = Path(tmp)
            with self.assertRaises(AssertionError):
                simulate(case, "P", window=4096)
            row = json.loads((case / "failure.json").read_bytes())
            self.assertEqual(row["phase"], "metadata")
            self.assertEqual(row["started"], 0)
            with self.assertRaises(AssertionError):
                live.validate_windows(
                    {"events": [{"kind": "window", "data": {"source": "fallback", "window": 4096}}]}
                )

    def test_outer_timeout_blocks_subsequent_send(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(live.admission, "transmit", side_effect=TimeoutError("watchdog")) as send,
        ):
            case = Path(tmp)
            with self.assertRaises(AssertionError):
                simulate(case, "A")
            row = json.loads((case / "failure.json").read_bytes())
            self.assertEqual(row["phase"], "transport")
            self.assertEqual(row["error"], "TimeoutError")
            send.assert_called_once()

    def test_secondary_lane(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, HOME=tmp):
            root = Path(tmp)
            [primary] = live.lanes(root)
            extra = primary.with_suffix(".1")
            with live.Pool(extra).reserve(), self.assertRaises(ValueError), live.service_lanes():
                self.fail("Locked lane")
            extra.write_bytes(b"unresolved")
            with self.assertRaises(ValueError), live.service_lanes():
                self.fail("Unresolved lease")
            extra.write_bytes(b"")
            with live.service_lanes() as locked:
                self.assertEqual(live.check_lanes(locked, root), [".0", ".1"])
                primary.with_suffix(".2").touch()
                with self.assertRaises(AssertionError):
                    live.check_lanes(locked, root)

    def test_stopped_grading(self):
        from dataclasses import replace

        from benchmarks.long_papers import run

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = replace(study.ALLOCATION, series=root)
            sample = root / "sample"
            sample.mkdir()
            packet, _ = simulate(sample, "P", cap=True)
            item = {"order": "PAD", "paper": "test", "question": "q"}
            frozen = {"assigned": [item], "revision": "test", "packages": {}}
            trial.save(root / "freeze.json", frozen)

            def fake(case, *_):
                trial.save(case / "worker-start.json", {})
                if case.name == "0-A":
                    raise TimeoutError()
                for name in ("before", "after"):
                    trial.save(case / (name + ".json"), {"idle_lanes": [".0"]})
                (case / "capture.json").write_bytes((sample / "capture.json").read_bytes())
                return 1

            with (
                patch.object(study, "ALLOCATION", plan),
                patch.object(study, "tasks", return_value=[(item, packet)]),
                patch.object(study, "packages", return_value={}),
                patch.object(study, "manifest", return_value=frozen),
                patch.object(run.intent, "clean"),
                patch.object(run, "resources", return_value={"active": True}),
                patch.object(run, "measure", side_effect=fake),
                patch.object(run, "progress"),
                patch.object(live.gate, "validate"),
                patch.object(trial, "loaded"),
                patch.object(
                    grade.short, "verified", return_value='{"test":{"qas":[{"question_id":"q"}]}}'
                ),
                patch.object(grade.short_grade, "evaluator"),
                patch.object(
                    grade.short, "scores", return_value={"full": {"missing": False}}
                ) as score,
            ):
                with self.assertRaises(TimeoutError):
                    run.sweep(plan, frozen)
                result, packets = grade.score(root, plan)
                self.assertFalse(result["complete"])
                self.assertEqual([k for k, _ in packets], ["0-P"])
                score.assert_called_once()
                self.assertEqual(result["summary"]["A"]["quarantined"], 1)
                self.assertEqual(result["summary"]["D"]["unattempted"], 1)
                self.assertNotIn("A-P", result["summary"])

    def test_partial(self):
        self.assertIs(study.protocol(["--allocation"]), study.ALLOCATION)
        self.assertEqual(study.ALLOCATION.offset, 12)
        self.assertEqual(len(set(study.ALLOCATION.orders)), 6)
        self.assertTrue(all(set(k) == set("APD") for k in study.ALLOCATION.orders))
        coverage = grade.coverage([{k: {"status": "unattempted"} for k in "APD"}], "APD")
        self.assertEqual(set(coverage), set("APD"))

    def test_usage_on_failure(self):
        packet = study.qasper.Packet("question", "text", {}, set())
        with (
            TemporaryDirectory() as tmp,
            patch.object(
                adapter,
                "_post_json",
                return_value={
                    "model": "unexpected",
                    "usage": {"completion_tokens": 17, "untrusted": "exclude"},
                },
            ),
        ):
            case = Path(tmp)
            with self.assertRaises(AssertionError):
                observe.collect(packet, "D", case, wire=live.Accounting())
            self.assertFalse((case / "capture.json").exists())
            self.assertEqual(
                json.loads((case / "failure.json").read_bytes())["known"],
                [{"completion_tokens": 17}],
            )


if __name__ == "__main__":
    import myrmia

    assert Path(myrmia.__file__).resolve().parents[1] == Path.cwd().parent / "packages" / "A"
    simulate(Path.cwd(), os.environ["PAPER_ARM"])
