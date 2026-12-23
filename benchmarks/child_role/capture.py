"""Scripted isolation of matched text-only child sends, without inference."""

import json
from functools import partial
import os
from tempfile import TemporaryDirectory
from myrmia import Client
from pathlib import Path
from unittest.mock import patch

from myrmia import child_role
from tests.test_models import reply
from tests.test_ollama_review import LocalWorker
from benchmarks import paired_recovery, queued_trial as trial
from benchmarks.single_return import report as single
from benchmarks.work_order.run import read

ROOT = Path("plans/allocation/child-role")
rows = paired_recovery.rows


def historical():
    """Recount owner suggestions and actual sends from the two closed archives."""
    totals = []
    with_hint = []
    conflicts = []
    for data in (
        paired_recovery.record(),
        single.record((single.ROOT / "walkthrough.html").read_text()),
    ):
        counts = [0] * 5
        for key, row in data["rows"].items():
            trace = row["trace"]
            counts = [
                n + len(rows(trace, k))
                for n, k in zip(
                    counts[:4], ["send", "draft", "discarded_suggestion", "owner_suggestion"]
                )
            ] + [
                counts[-1]
                + sum(x.get("reason") == "independent_text" for x in rows(trace, "owner_context"))
            ]
            for s in rows(trace, "send"):
                if "Tentative planner suggestions only" in str(s["payload"]):
                    with_hint.append([key, s["role"]["kind"]])
            for a in rows(trace, "assignment"):
                parts = a["fields"].get("subtasks")
                if not parts:
                    continue
                assert len(parts) == 2 and all(
                    "save" in p["goal"].lower() and "exists" in p["check"] for p in parts
                )
                children = []
                for s in rows(trace, "send"):
                    task = s["role"].get("task", "").split(":")[-1]
                    if task.startswith("part-"):
                        assert s["role"]["kind"] == "solve" and not s["payload"].get("tools")
                        part = parts[int(task[-1]) - 1]
                        assert all(
                            v in s["payload"]["messages"][0]["content"] for v in part.values()
                        )
                        children.append(task)
                conflicts.append((key, children))
        totals.append(counts)
    assert totals == [[46, 16, 4, 12, 14], [25, 8, 8, 0, 0]], totals
    assert sorted(with_hint) == [[k, kind] for k in ("FC1", "MC1") for kind in ("solve", "verify")]
    assert dict(conflicts) == dict(MO4=["part-1"] * 2, FO4=["part-1"] * 2 + ["part-2"] * 2)


def scripted(text):
    return dict(reply(text), model=trial.MODEL)


def draft(case):
    return dict(
        title="Two contributions",
        instructions="Combine the two contributions.",
        check="Check each part against the request.",
        subtasks=[dict(goal=p["goal"], check=p["check"]) for p in case["parts"]],
    )


def fixture(case, variant, sample, observed=None):
    """Track raw requests at transport. Evaluate any recorded verdict separately."""
    # The scripted transport expects serial callbacks. Never take the live
    # account's model lease while replaying these disconnected requests.
    with (
        TemporaryDirectory() as home,
        patch.dict(os.environ, HOME=home, MYRMIA_STATE=home + "/state"),
    ):
        return _fixture(case, variant, sample, observed)


def _fixture(case, variant, sample, observed):
    f = LocalWorker()
    with patch("tests.test_ollama_review.Client", partial(Client, max_workers=1)):
        f.setUp()
    try:
        f.client.configure_worker(f.worker, reasoning="auto")
        controller = f.client._controller
        original = controller._review_result
        parsed = {}

        def evaluate(task, slot, bodies, text):
            if observed is not None and task["parent_id"]:
                i = int(task["id"].split(":part-")[1])
                key = case["id"] + str(i) + sample + variant
                assert bodies.strip() == case["parts"][i - 1][sample] and key not in parsed
                parsed[key] = list(original(task, slot, bodies, observed[key]["reply"]))
            return original(task, slot, bodies, text)

        answers = [json.dumps(draft(case))]
        for part in case["parts"]:
            answers.extend([part[sample], "PASS"])
        answers.extend(["Combined text.", "PASS"])
        f.post.side_effect = [scripted(v) for v in answers]
        with (
            patch.object(child_role, "VERSION", int(variant == "B")),
            patch.object(controller, "_review_result", side_effect=evaluate),
        ):
            run = f.client.submit_prompt(
                case["goal"], worker=f.worker, sole_model=True, max_calls=16, plan=True
            ).wait(10)
        t = run.submission_trace()
        assert run.status == "completed" and not t["balance"]["discrepancies"], (
            case["id"],
            variant,
            sample,
            run.status,
            t["run"].get("error"),
            [s["role"]["kind"] for s in rows(t, "send")],
            t["balance"]["discrepancies"],
        )
        assert not rows(t, "requested_files") and not rows(t, "file_set")
        [assignment] = rows(t, "assignment")
        assert assignment["fields"]["subtasks"] == draft(case)["subtasks"]
        assert assignment.get("child_role", 0) == int(variant == "B")
        sends = rows(t, "send")
        assert len(sends) == f.post.call_count == 7
        assert [s["role"]["kind"] for s in sends] == [
            "draft",
            "solve",
            "verify",
            "solve",
            "verify",
            "integrate",
            "verify",
        ]
        calls = {}
        for j, s in enumerate(sends):
            body = s["payload"]
            assert f.post.call_args_list[j].args[1] == body
            if j not in (1, 2, 3, 4):
                assert "child_role" not in s
                continue
            i = (j - 1) // 2
            assert s["role"]["task"].endswith(f":part-{i + 1}")
            key = case["id"] + str(i + 1) + ("solve" if j % 2 else sample) + variant
            assert s.get("child_role") == (
                dict(version=1, included=True) if variant == "B" else None
            )
            assert (
                body["model"] == trial.MODEL
                and body["temperature"] == 0.2
                and body["reasoning_effort"] == "none"
            )
            assert body["max_tokens"] == (4096 if j % 2 else 1024) and not body.get("tools")
            content = body["messages"][-1]["content"]
            assert all(v in content for v in (case["goal"], *draft(case)["subtasks"][i].values()))
            if not j % 2:
                assert case["parts"][i][sample] in content
            calls[key] = body
        return calls, parsed
    finally:
        f.doCleanups()


def cases():
    return read(ROOT / "requests.json")


def collect(observed=None):
    calls, parsed = {}, {}
    for case in cases():
        for sample in ("good", "bad"):
            for arm in "AB":
                bodies, verdicts = fixture(case, arm, sample, observed)
                for k, b in bodies.items():
                    assert calls.setdefault(k, b) == b
                parsed.update(verdicts)
    result = {}
    for i, base in enumerate(dict.fromkeys(k[:-1] for k in calls)):
        a, b = calls[base + "A"], calls[base + "B"]
        instruction = child_role.WRITE if base.endswith("solve") else child_role.REVIEW
        assert b == dict(a, messages=[dict(role="system", content=instruction), *a["messages"]])
        for arm in "BA" if i % 2 else "AB":
            result[base + arm] = calls[base + arm]
    assert len(result) == 24
    if observed is not None:
        assert len(parsed) == 16
    return result, parsed
