"""Build the first-call comparison offline. Only 'run' contacts local inference."""

import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from myrmia import Client, DeliveryQuestion, project, shared_pool
from . import name_trial as runner
from .name_trial import intent, require, service, trial
from .paired_recovery import rows

ROOT = Path(__file__).resolve().parents[1] / "plans/allocation/verifier"
CASES = ROOT / "cases.json"
ORDER = ("ABC", "BCA", "CAB", "CBA", "ACB", "BAC")
PLAN = dict(
    title="Assignment",
    instructions="Follow the original request.",
    check="Meet the request above.",
    subtasks=[],
)
LEGACY = (
    "Recompute from evidence. FAIL with a fix for errors, omissions or conflicts between "
    "steps, tables and conclusions. If ambiguity changes the result, FAIL unless the "
    "answer gives alternatives or asks. Otherwise quote output as JSON strings, e.g. "
    'PASS "exact excerpt". No array or commentary.'
)
CONTRACT = (
    "End of submitted file. Recompute independently. Check every requirement, number, "
    "exception and claim against all applicable evidence. Reject errors, omissions, "
    "conflicts and unsupported additions. If ambiguity changes the result, reject unless "
    "the submission gives alternatives or asks. Reply with one JSON object only. Use "
    'exactly two string fields "action" and "detail". Choose one action:\n'
    "fail — give a specific correction in detail.\n"
    "needs_test — say which required interaction lacks evidence in detail.\n"
    "command — put one complete MYRMIA command in detail to request more data.\n"
    "pass — only for a fully correct file. In detail quote a short exact excerpt from "
    "one line of the file body, excluding the path heading. No commentary."
)
FORMAT = dict(
    type="json_schema",
    json_schema=dict(
        name="review",
        strict=True,
        schema=dict(
            type="object",
            properties=dict(
                action=dict(type="string", enum=["pass", "fail", "needs_test", "command"]),
                detail=dict(type="string"),
            ),
            required=["action", "detail"],
            additionalProperties=False,
        ),
    ),
)


def fixture(prompt, path, files, body):
    """Capture public entry through first review. No model or production service state."""
    require(all(re.fullmatch(r"[a-z]+\.(?:txt|md)", p) for p in [path, *files]), "Fixture path")
    with (
        TemporaryDirectory() as tmp,
        patch.dict(os.environ, HOME=tmp, MYRMIA_STATE=tmp, MYRMIA_OPENJEV="off"),
        patch("myrmia.documents._get_json", return_value={}),
        patch("myrmia.workers.openai_compat._post_json") as post,
        Client(Path(tmp) / "state", max_workers=1, repair_limit=0) as client,
    ):
        folder = Path(tmp) / "sources"
        folder.mkdir()
        for name, text in files.items():
            (folder / name).write_text(text)
        worker = client.add_worker(trial.MODEL, endpoint=trial.ENDPOINT)
        try:
            client.submit_prompt(
                prompt,
                project=folder if files else None,
                worker=worker,
                sole_model=True,
                confirm_delivery=True,
                max_calls=16,
                deadline="10m",
            )
        except DeliveryQuestion as pause:
            ids = pause.submission_id, pause.question["id"]
            question = pause.question["question"]
        else:
            raise ValueError("Missing caller decision")
        post.assert_not_called()
        replies = [
            dict(
                model=trial.MODEL,
                choices=[dict(message=dict(content=text, tool_calls=None), finish_reason="stop")],
            )
            for text in (json.dumps(PLAN), body, "NEEDS_TEST")
        ]
        post.side_effect = replies
        run = client.respond_delivery(*ids, [path]).wait(15)
        trace = run.submission_trace()
        calls = rows(trace, "send")
        require(
            run.status == "failed"
            and "Manual interaction" in trace["run"]["error"]
            and [e["role"]["kind"] for e in calls] == ["draft", "solve", "verify"]
            and post.call_count == 3
            and trace["request"]["goal"] == prompt,
            "Unexpected scripted workflow",
        )
        return dict(
            question=question,
            selection=[path],
            steps=[
                dict(role=e["role"]["kind"], payload=e["payload"], receipt=r)
                for e, r in zip(calls, replies, strict=True)
            ],
        )


def change(text, old, new):
    require(text.count(old) == 1, "Unexpected message boundary")
    return text.replace(old, new)


def revised(text, files):
    text = change(text, "reply NEEDS_TEST.", 'use action "needs_test".')
    text = change(text, "\n" + LEGACY + "\n\n", "\n" + CONTRACT + "\n\n")
    if files:
        return change(
            text,
            project.SHORT,
            project.SHORT.replace(
                "Reply only MYRMIA",
                "For action command use the MYRMIA prefix with one object, as in MYRMIA",
            ),
        )
    return change(text, project.NOTES, project.NOTES.split(" Reply only")[0])


def variants(row, body, payload):
    [message] = payload["messages"]
    text = message["content"]
    require(
        payload
        == dict(
            model=trial.MODEL,
            messages=[dict(role="user", content=text)],
            temperature=0.2,
            stream=False,
            max_tokens=1024,
            reasoning_effort="none",
        ),
        "Settings changed",
    )
    require(
        "GOAL: " + row["prompt"] + "\n\n\nACCEPTANCE CRITERION:" in text
        and "\n" + json.dumps([row["path"]]) + "\nYou are an acceptance checker." in text,
        "Lost goal or selection",
    )
    marker = f"\nOUTPUT:\n## {row['path']}\n{body}\n"
    common = change(text, marker, "\n<draft>\n")
    files = row["files"]
    if files:
        directory = json.loads(text.split(project.SHORT + "\n")[1].splitlines()[0])
        expected = [[i, p, len(files[p].encode()), "text"] for i, p in enumerate(sorted(files))]
        require(
            directory["files"] == expected
            and directory["count"] == 2
            and directory["next"] is None
            and sorted(directory["samples"], key=lambda x: x["id"])
            == [dict(id=i, start=0, text=files[p], next=None) for i, p, _, _ in expected],
            "Incomplete evidence",
        )
    other = revised(text, files)
    require(
        marker in other and row["prompt"] in other and "NEEDS_TEST" not in other, "Changed data"
    )
    b = dict(payload, messages=[dict(role="user", content=other)])
    return common, dict(A=payload, B=b, C=dict(b, response_format=FORMAT))


def schedule(cases):
    calls, fixtures, common = {}, {}, {}
    positions = dict(correct=0, wrong=0)
    for cycle in range(2):
        for n, row in enumerate(cases, 1):
            version = "correct" if (n + cycle) % 2 else "wrong"
            key = f"{n:02}-{version}"
            body = row[version]
            setup = fixture(row["prompt"], row["path"], row["files"], body)
            fixtures[key] = setup
            masked, batch = variants(row, body, setup["steps"][-1]["payload"])
            require(common.setdefault(n, masked) == masked, "Mismatched pair")
            for arm in ORDER[positions[version] % len(ORDER)]:
                calls[key + "-" + arm] = batch[arm]
            positions[version] += 1
    return fixtures, calls


def registration():
    require(__debug__, "Enable Python assertions")
    head = trial.command("git", "rev-parse", "HEAD")
    intent.clean(head)
    cases = json.loads(CASES.read_text())
    require(len(cases) == 14 and all(r["correct"] != r["wrong"] for r in cases), "Case set")
    fixtures, calls = schedule(cases)
    require(
        len(calls) == 84
        and all(len(service.encoded(c)) + 4096 + 1024 < 262144 for c in calls.values()),
        "Study limit",
    )
    return dict(
        head=head,
        python=sys.version,
        seconds=1800,
        timeout=30,
        model=trial.MODEL,
        digest=trial.DIGEST,
        endpoint=trial.ENDPOINT,
        version="0.40.25",
        window=262144,
        cases=cases,
        fixtures=fixtures,
        calls=calls,
        order=list(calls),
    )


def audited(out, votes=None):
    from . import verifier_grade as score

    data, replies = runner.verified(out, register=registration, verifier=True)
    cases = data["cases"]
    if votes is None:
        return score.ballots(cases, score.decisions(cases, replies))[1]
    return score.grade(cases, replies, votes)


def main(action, out, *sheets):
    require(__debug__, "Enable Python assertions")
    os.umask(0o077)
    if action == "freeze":
        data = registration()
        out.mkdir(mode=0o700)
        trial.save(out / "freeze.json", data)
    elif action == "run":
        runner.run(out, register=registration, verifier=True)
    elif action in ("ballots", "grade"):
        require(
            len(sheets) == (2 if action == "grade" else 0),
            "Supply two grade sheets only when grading",
        )
        if sheets:
            require(not Path(sheets[0]).samefile(sheets[1]), "Use separate grade sheets")
        print(
            json.dumps(
                audited(
                    out,
                    [
                        json.loads(Path(s).read_text(), object_pairs_hook=shared_pool.unique)
                        for s in sheets
                    ]
                    or None,
                ),
                indent=2,
                ensure_ascii=False,
            )
        )
    elif action == "verify":
        _, replies = runner.verified(out, register=registration, verifier=True)
        print(len(replies), "verified calls")
    else:
        raise ValueError("Expected freeze, run, verify, ballots or grade")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]), *sys.argv[3:])
