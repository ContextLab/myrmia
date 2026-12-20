"""Compare the two readers on fixed replies, off the live path. No model service."""

import json
from pathlib import Path
import sys
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from myrmia import DocumentOptions, PromptError, answer_checks, planning
from tests.test_answer_checks import LinkedChat, v3_contract
from tests.test_models import reply
from observe import read


def trial(case, row, version):
    fixture = LinkedChat()
    fixture.setUp()
    try:
        model = row["setup"]["model"]
        calls = row["calls"]
        worker = fixture.client.add_worker(model, endpoint="http://127.0.0.1:18623/v1")
        fixture.post.side_effect = [
            dict(reply(c["reply"], finish=c["finish"]), model=model) for c in calls
        ]
        # Recreate the study's prompts, before independent final writing.
        original = answer_checks.contract
        historical = v3_contract(original) if version == 3 else original

        def contract(*args):
            rules = historical(*args)
            rules.pop("delivery", None)
            return rules

        with (
            patch.object(answer_checks, "contract", contract),
            patch.object(planning, "TEXT_GUIDANCE", ""),
        ):
            try:
                text = fixture.client.ask(
                    case["prompt"],
                    files=case["files"] or None,
                    worker=worker,
                    sole_model=True,
                    documents=DocumentOptions(context=32768),
                )
                result = "returned"
            except PromptError as exc:
                text = str(exc).partition(" — ")[2]
                result = "question" if text.startswith("Decision required: ") else "error"
        run = fixture.client.run(fixture.client.submissions()[0]["run_id"])
        trace = run.submission_trace()["events"]
        sends = [e["data"] for e in trace if e["kind"] == "send"]
        seq = [d["role"]["kind"] for d in sends]
        for d, call in zip(sends, calls):
            # Task 02's scratchpad note names the temporary mock worker.
            payload = json.dumps(d["payload"], sort_keys=True)
            if case["id"] == 2:
                payload = payload.replace(worker, row["args"]["worker"])
            assert payload == json.dumps(call["payload"], sort_keys=True)
        incoming = [e["data"]["content"] for e in trace if e["kind"] == "receive"]
        assert seq == [c["role"] for c in calls][: len(seq)]
        assert incoming == [c["reply"] for c in calls][: len(seq)] and len(incoming) == len(seq)
        checks = [e["detail"]["verdict"] for e in run.events() if e["type"] == "check"]
        if version == (3 if row["setup"]["group"].endswith("reference") else 4):
            assert len(seq) == len(calls)
            assert checks == [c["check"]["verdict"] for c in calls if c.get("check")]
            if result != "returned":
                assert text == row["first"]["message"].partition(" — ")[2]
            assert row["first"]["status"] == ("returned" if result == "returned" else "exception")
            if result == "returned":
                assert text == row["first"]["text"]
        return dict(checks=checks, outcome=result, calls=len(seq))
    finally:
        fixture.doCleanups()


def replay(data):
    for case in data["cases"]:
        for arm, run in case["runs"].items():
            if not any(
                e["kind"] == "run / review_contract"
                and e["data"].get("answer_checks", {}).get("scope")
                for e in run["events"]
            ):
                continue
            a, b = (trial(case, run, v) for v in (3, 4))
            yield case["id"], arm, a, b


if __name__ == "__main__":
    for i, arm, a, b in replay(
        read(
            Path(__file__).resolve().parents[2]
            / "plans/allocation/twenty-results/observations.json"
        )
    ):
        print(i, arm, a, b if a != b else "same")
