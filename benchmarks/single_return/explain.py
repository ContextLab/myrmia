"""Build factual call labels only for the observed protocol shapes in this study."""

import json
from pathlib import PurePosixPath
from types import SimpleNamespace
from myrmia.single_review import assignment_policy, destination
from benchmarks.fixed_report import exposure
from benchmarks.paired_recovery import rows
from benchmarks.single_return.gate import terminal
from benchmarks.queued_trial import digest


def logical(name):
    prefix, attempt, path = name.split("/", 2)
    assert prefix == "artifacts" and attempt.startswith("att-")
    return path


def describe(row, task, level):
    t = row["trace"]
    assert t["request"]["goal"] == task["prompt"]
    assert row["count"] == terminal(t, row["usage"], row["worker"], level)
    assert (
        json.loads(row["trace_text"]) == t
        and digest(row["trace_text"].encode()) == row["first_sha"]
    )
    assert {p: f["body"] for p, f in row["originals"].items()} == task["files"]
    for name in ("originals", "versions", "files"):
        for f in row[name].values():
            assert digest(f["body"].encode()) == f["sha256"]
    originals = {f["id"]: task["files"][f["path"]].encode() for f in t["files"]}
    assert len(originals) == len(task["files"]) and all(
        digest(originals[f["id"]]) == f["sha256"] for f in t["files"]
    )
    pub = t["result_manifest"]["publication"]
    assert list(row["files"]) == (pub["files"] if pub and pub["current"] else [])
    paths = [logical(k) for k in row["files"]]
    assert len(paths) <= 1
    sends = rows(t, "send")
    assert not rows(t, "malformed") and not rows(t, "not_sent")
    assert len(sends) == row["count"] == len(row["exposure"])
    assert not any(
        s.get("generation", {}).get("policy") == "ollama-single-review-v1"
        for s in sends
        if s.get("generation")
    )
    assert all(s["payload"]["reasoning_effort"] == "none" for s in sends)
    assert not rows(t, "single_review") and not rows(t, "single_dispatch")
    session = SimpleNamespace(
        request=t["request"],
        files=t["files"],
        events=lambda kind: [e for e in t["events"] if e["kind"] == kind],
    )
    eligible = destination(session)
    binding = None
    if sends:
        [plan] = rows(t, "draft")
        [assigned] = rows(t, "assignment")
        [selected] = rows(t, "selected")
        expected = assignment_policy(session, selected, assigned["fields"])
        assert assigned == dict(fields=assigned["fields"], **expected)
        binding = expected.get("single_file")
        assert (
            plan["fields"]["subtasks"] == assigned["fields"]["subtasks"] == []
            and len(t["tasks"]) == 1
        )
        assert all(not s["payload"].get("tools") for s in sends)
    assert len(rows(t, "receive")) == len(sends)
    reviews = [s for s in sends if s["role"]["kind"] == "verify"]
    policy = "Ordinary review · no medium request" if reviews else "No review call"
    if not sends:
        policy = "Stopped before any model call"
    if binding:
        policy = "Medium review assigned for " + eligible + ". No candidate reached review."
    steps = []
    for i, send in enumerate(sends):
        messages = send["payload"]["messages"]
        role = send["role"]
        kind = role["kind"]
        assert kind in ("draft", "solve", "verify")
        [reply] = [r for r in rows(t, "receive") if r["call"] == send["call"]]
        assert reply["role"] == role
        answer = reply["content"]
        ranges = exposure(messages, originals, {})
        assert ranges == row["exposure"][i]
        assert {
            f[0] for f in ranges["ranges"] if f[1] == 0 and f[2] == len(originals[f[0]])
        } == set(originals)
        text = "\n".join(m["content"] for m in messages[: 2 if kind == "draft" else 1])
        assert '{"note":' in text and '{"notes":' in text
        commands = ["share or read notes"]
        if originals:
            assert all(k in text for k in ('{"read":', '{"list":', '{"outline":', '"find"'))
            commands.append("list, read, find or outline project files")
        if kind == "solve":
            assert '{"question":' in text and '"permission"' in text and '"change"' in text
            commands.append("ask for clarification, permission or a change")
        storage = "No shared operation linked to this call."
        nodes = "No child tasks or handoff recorded."
        artifacts = "No file recorded for this response."
        changes = ""
        work = [x for x in rows(t, "workspace") if x["role"] == role and x["command"] == answer]
        question = [x for x in rows(t, "question") if x["call"] == send["call"]]
        feedback = None
        if len(messages) > 2:
            assert (
                i
                and messages[-2]["role"] == "assistant"
                and messages[-2]["content"] == rows(t, "receive")[i - 1]["content"]
            )
            feedback = messages[-1]["content"]
        next_note = ""
        if kind == "draft":
            assert i == 0
            artifacts = "Myrmia recorded a plan and assigned one root task."
            nodes = "The planner proposed no subtasks. No separate split rationale was recorded."
            proposal, actual = plan["fields"], assigned["fields"]
            assert proposal["title"] == actual["title"] and actual["instructions"] == ""
            assert actual["check"] == task["prompt"]
            prompt = sends[i + 1]["payload"]["messages"][0]["content"]
            assert all(proposal[k] and proposal[k] not in prompt for k in ("instructions", "check"))
            [discard] = rows(t, "discarded_suggestion")
            changes = (
                "Myrmia kept the title, cleared the proposed instructions and replaced the proposed check with the original request. "
                "The recorded reason was “" + discard["reason"] + "”."
            )
            next_note = "Neither proposed text appears verbatim in the worker’s prompt."
        elif work:
            [operation] = work
            result = operation["result"]
            if "error" in result:
                storage = "Command rejected · " + result["error"]
                changes = "Myrmia treated the reply as a workspace command. No successful write was recorded."
            else:
                assert result == {"shared": True} and any(
                    n["note"] == json.loads(answer.removeprefix("MYRMIA "))["note"]
                    for n in rows(t, "note")
                )
                storage = "A tentative note was shared."
                changes = "Myrmia recorded the note. The receipt confirms storage only."
            storage += " Matched by role and exact command, without a call ID."
            if i + 1 < len(sends):
                follow = sends[i + 1]["payload"]["messages"]
                assert (
                    follow[-2]["content"] == answer
                    and json.dumps(result, separators=(",", ":")) in follow[-1]["content"]
                )
                next_note = "The next prompt contains this reply and the workspace result."
            else:
                assert t["run"]["status"] == "failed"
                next_note = t["run"]["error"] + ". There was no further model call."
        elif question:
            assert len(question) == 1 and i == len(sends) - 1 and not row["files"]
            changes = "Myrmia saved a question. No caller response followed."
            next_note = "The task was blocked. No file was published."
        elif kind == "solve":
            [name] = row["versions"]
            assert role["attempt"] == name.split("/")[1]
            assert row["versions"][name]["body"].strip() == answer.strip()
            artifacts = "Saved a candidate named " + PurePosixPath(name).name + "."
            changes = "The next call received the candidate for verification."
            assert sends[i + 1]["role"]["kind"] == "verify"
            assert answer.strip() in sends[i + 1]["payload"]["messages"][0]["content"]
        else:
            assert kind == "verify" and i == len(sends) - 1
            [check] = [json.loads(e["detail"]) for e in t["run_events"] if e["type"] == "check"]
            assert check["passed"] and check["verdict"] == "PASS" and check["evidence"] == answer
            [version] = check["files"]
            [name] = row["files"]
            assert version == "versions/" + check["attempt"] + "/" + paths[0]
            assert (
                row["versions"][version] == row["files"][name]
                and role["attempt"] == check["attempt"] + "-review"
            )
            assert (
                answer.startswith('PASS "')
                and answer.endswith('"')
                and answer[6:-1] in row["files"][name]["body"]
            )
            artifacts = "Published " + paths[0] + ". Requested " + task["path"] + "."
            changes = "Myrmia accepted PASS. The quote occurs in the published content."
        assert changes
        [context] = [c for c in rows(t, "context") if c["role"] == role]
        source = rows(t, "window")[0]["source"] if kind == "draft" else "role record"
        steps.append(
            dict(
                context=f"{context['window']:,} tokens · {source}",
                commands=" · ".join(commands),
                feedback=feedback,
                next=next_note,
                changes={
                    "Shared storage": storage,
                    "Other nodes": nodes,
                    "Artifacts and records": artifacts,
                    "Controller": changes,
                },
            )
        )
    return dict(
        steps=steps,
        eligible=eligible,
        binding=binding,
        treatment=policy,
        seconds=row["entry"]["end"] - row["entry"]["start"],
        path=paths[0] if paths else None,
    )
