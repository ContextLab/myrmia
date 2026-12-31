"""Measure assignment and routing only. Run from a checkout or source archive."""

import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from benchmarks.field_return.freeze import cases
from myrmia import Client, destination, diagnostics
from myrmia.routing import Router
from tests.test_attachment_order import ASK
from tests.test_models import reply

STUDY = Path("plans/allocation/attachment-intent")
SCHEDULE = {
    "timetable.txt": "Saturday 07:00, 17:00, 20:00.",
    "bulletin.txt": "From May 9, Saturday service runs at 06:45, 17:00, 20:30.",
}
SHIFTS = {
    "shifts.txt": "Front desk opens at 09:00. Assign Jo to reception.",
    "changes.txt": "Correction: open at 09:30. Jo now staffs the lab. Eli covers reception.",
}


def load(path):
    return json.loads(path.read_text())


def requests(cohort):
    if cohort == "development":
        for group in ("riders", "controls", "followups"):
            for i, row in enumerate(load(STUDY / (group + ".json")), 1):
                if isinstance(row, str):
                    row = {"goal": row, "expected": None}
                yield group + str(i), row["goal"], SCHEDULE, row["expected"]
        for i, row in enumerate(load(STUDY.parent / "operator-return" / "wording.json"), 1):
            yield "practice" + str(i), row["goal"], SHIFTS, row["expected"]
        for row, name in zip(cases()[1:3], ["rehearsal.txt", "pickup.txt"], strict=True):
            yield name, row["prompt"], row["inputs"], name
    else:
        packet = load(STUDY / (cohort + ".json"))
        for i, row in enumerate(packet["requests"], 1):
            yield cohort + str(i), row["goal"], packet["files"], row["expected"]


class Callback(Exception):
    """Stop immediately when the public router callback is reached."""


def observe(goal, files, *, route=False, check=None):
    router = Mock(spec=Router)
    router.decide.side_effect = Callback
    with (
        TemporaryDirectory() as root,
        patch.dict(os.environ, {"HOME": root}),
        patch.object(
            destination, "attachment_order", wraps=destination.attachment_order
        ) as predicate,
        patch(
            "myrmia.documents._get_json",
            return_value={"model_alias": "mock", "default_generation_settings": {"n_ctx": 32768}},
        ),
        patch(
            "myrmia.workers.openai_compat._post_json", return_value=dict(reply(ASK), model="mock")
        ) as post,
        Client(root, repair_limit=0) as client,
    ):
        worker = client.add_worker("mock", endpoint="http://127.0.0.1:18543/v1")
        options = {"router": router} if route else {"worker": worker, "sole_model": True}
        try:
            run = client.submit_prompt(goal, files=files, plan=False, check=check, **options)
        except Callback:
            assert route and not post.called
            return True
        except ValueError:
            assert not post.called
            if route:
                return False
            root_name = None
        else:
            assert not route
            run.wait(10)
            trace = run.submission_trace()
            root_name = next(
                task["reply_name"]
                for task in trace["tasks"]
                if task["id"] == trace["run"]["root_task_id"]
            )
            assert not run.artifacts()
        [submission] = client.submissions()
        trace = client.trace(submission["id"])
        assert trace["request"]["goal"] == goal
        balance = trace["balance"]
        assert not balance["held"] and not balance["discrepancies"]
        assert balance["dispatched"] == post.call_count
        names = [e["data"]["filenames"] for e in trace["events"] if e["kind"] == "requested_files"]
        assert len(names) <= 1
        received = [e["data"] for e in trace["events"] if e["kind"] == "receive"]
        assert len(received) == post.call_count
        if root_name is None:
            assert trace["status"] == "stopped" and not trace["run"]
            outcome = "stopped"
        else:
            assert received and all(
                r.get("identity") == "match" and r.get("content") == ASK for r in received
            )
            assert trace["run"]["status"] == "failed"
            if any(e["kind"] == "question" for e in trace["events"]):
                outcome = "question"
            else:
                assert trace["run"]["error"].endswith(diagnostics.READER_SPENT)
                assert sum(t.get("error") == diagnostics.READER_SPENT for t in trace["tasks"]) == 1
                assert any(
                    e["kind"] == "workspace"
                    and e["data"]["result"].get("error") == "Send a single workspace operation"
                    for e in trace["events"]
                )
                outcome = "reader rejected question"
        return {
            "outcome": outcome,
            "names": names[0] if names else [],
            "predicate": predicate.called,
            "root": root_name,
            "sends": post.call_count,
        }


def measure(cohort):
    results = {}
    if cohort == "review":
        packet = load(STUDY / "review.json")
        entries = (
            (key, r["goal"], packet["files"][r["files"]], r["expected"], r["check"])
            for key, r in packet["requests"].items()
        )
    else:
        entries = ((*entry, None) for entry in requests(cohort))
    for key, goal, files, expected, check in entries:
        row = observe(goal, files, check=check)
        row.update(callback=observe(goal, files, route=True, check=check), expected=expected)
        results[key] = row
    return results


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    print(json.dumps(measure(sys.argv[1]), indent=2))
