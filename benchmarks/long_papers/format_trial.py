"""Reconcile local format checks with actual root calls and public delivery."""

import json
from collections import defaultdict

from myrmia import document_format, file_sets

from .study import trial


def _body(send):
    return "\n".join(
        m["content"] for m in send["payload"]["messages"] if isinstance(m.get("content"), str)
    )


def verify(data, goal):
    """Return only case-local numbers, booleans and categories. No model grading."""
    trace = data["trace"]
    rule = document_format.recognize(goal)
    assert trace["request"]["goal"] == goal
    assert trace["request"]["options"].get("document_format") == rule
    root = (trace["run"] or {}).get("root_task_id")
    # Public task summaries omit the context window. For this study, a
    # published summary tree feeding a reviewed plain reply establishes scope.
    tasks = trace.get("tasks", [])
    task = next((t for t in tasks if t["id"] == root), None)
    applies = bool(
        rule
        and task
        and task.get("check_spec")
        and task.get("reply_name") == "response.txt"
        and any(t.get("document") for t in tasks)
    )
    events = trace["events"]
    cancelled = {e["data"]["call"] for e in events if e["kind"] == "not_sent"}
    sends = [
        e["data"] for e in events if e["kind"] == "send" and e["data"]["call"] not in cancelled
    ]
    replies = {e["data"]["call"]: e["data"] for e in events if e["kind"] == "receive"}
    assert len(sends) == len(replies) == data["calls"]
    balance = trace["balance"]
    assert not balance["held"] and not balance["discrepancies"]
    assert balance["dispatched"] == len(sends) and balance["uncommitted"] == 16 - len(sends)
    assert not any(e["kind"] == "response" for e in events)
    calls = defaultdict(list)
    writers = {}
    for i, send in enumerate(sends, 1):
        role = send["role"]
        reply = replies[send["call"]]
        assert reply["role"] == role and reply["model"] == send["payload"]["model"] == trial.MODEL
        if not root or role.get("task") != root:
            continue
        attempt = role["attempt"]
        calls[attempt].append(i)
        if role["kind"] in ("integrate", "repair", "solve"):
            writers[attempt] = role["kind"]
    ledger = defaultdict(list)
    for event in trace["run_events"]:
        if (
            root
            and event["task_id"] == root
            and event["type"]
            in ("reserve", "release", "charge", "check", "artifact_version", "artifact_published")
        ):
            detail = json.loads(event["detail"])
            ledger[event["type"], detail.get("attempt")].append((event["id"], detail))
    result = {"recognized": bool(rule), "remaining": balance["uncommitted"], "writers": []}
    attempts = list(writers)
    scope = None
    repairs = 0
    for index, attempt in enumerate(attempts):
        first, last = calls[attempt][0], calls[attempt][-1]
        repairs += int(writers[attempt] == "repair")
        send = sends[last - 1]
        reply = replies[send["call"]]
        slot = attempt + "-review"
        reviews = calls[slot]
        row = {
            "calls": calls[attempt],
            "reviews": reviews,
            "repair": writers[attempt] == "repair",
            "goal_in_first": goal in _body(sends[first - 1]),
            "candidate": False,
            "local": False,
            "published": bool(ledger["artifact_published", attempt]),
        }
        result["writers"].append(row)
        versions = ledger["artifact_version", attempt]
        checks = ledger["check", attempt]
        if not versions:
            assert not any(c.get("local_format") for _, c in checks)
            continue
        [(version_id, version)] = versions
        bound = version.get("document_format")
        if applies:
            assert bound
        if not bound:
            assert not any(c.get("local_format") for _, c in checks)
            row.update(candidate=True, checked_route=False)
            if checks:
                row["verdict"] = checks[-1][1]["verdict"]
            continue
        assert rule and bound["rule"] == rule and bound["review"] == slot
        if scope is None:
            scope = bound["inputs"]
        assert scope == bound["inputs"]
        assert version["files"] == [f"versions/{attempt}/response.txt"]
        draft = data["drafts"][version["files"][0]]
        assert draft == reply["content"] and version["complete"]
        assert version["manifest"] == [file_sets.identity(document_format.NAME, draft.encode())]
        problem = document_format.problem(rule, draft)
        row.update(candidate=True, checked_route=True, conforms=not problem)
        if not checks:
            assert not ledger["artifact_published", attempt]
            row["verdict"] = "no check"
            continue
        [(check_id, check)] = checks
        assert version_id < check_id and check["files"] == version["files"]
        row["verdict"] = check["verdict"]
        if check.get("local_format"):
            assert problem and check["evidence"] == "Local JSON check failed. " + problem
            assert (
                not reviews
                and not ledger["charge", slot]
                and not ledger["artifact_published", attempt]
            )
            assert (
                check["draft_call"] == send["call"]
                and check["passed"] is False
                and check["verdict"] == "FAIL"
            )
            [(reserve_id, reservation)] = ledger["reserve", slot]
            [(release_id, released)] = ledger["release", slot]
            assert (
                reservation["kind"] == "verify" and reserve_id < version_id < release_id < check_id
            )
            assert reservation["needs_call"] and reservation["balance"]["held"] == 2
            [(charge_id, charged)] = ledger["charge", attempt]
            assert reserve_id < charge_id < version_id
            assert charged["balance"]["held"] == 1 and released["balance"]["held"] == 0
            assert released["balance"]["uncommitted"] == charged["balance"]["uncommitted"] + 1
            spare = released["balance"]["uncommitted"]
            assert spare == 16 - last
            row.update(
                local=True,
                reason="keys" if "Missing required" in problem else "shape",
                after_release=spare,
                pair_fits=spare >= 2,
                within_repair_limit=repairs < 2,
            )
            if index + 1 < len(attempts):
                next_id = attempts[index + 1]
                n = calls[next_id][0]
                correction = sends[n - 1]
                [(next_reserve, _)] = ledger["reserve", next_id]
                assert n > last and check_id < next_reserve
                parts = [
                    e["data"]
                    for e in events
                    if e["kind"] == "format_context" and e["data"]["role"] == correction["role"]
                ]
                message = next(
                    (
                        m["content"]
                        for m in correction["payload"]["messages"]
                        if m["role"] == "user"
                    ),
                    "",
                )
                text = message.partition(
                    "Local format feedback (check against the original evidence):\n"
                )[2]
                row.update(
                    next_writer=n,
                    feedback=check["evidence"] in text,
                    failed_draft=json.dumps(draft, ensure_ascii=False) in text,
                    retained=[r["part"] for r in parts if r.get("included")],
                    omitted=[
                        r.get("part", r.get("omitted")) for r in parts if not r.get("included")
                    ],
                )
            continue
        assert not problem or not reviews
        for i in reviews:
            assert i > last and "\nANSWER:\n" + draft + "\n" in _body(sends[i - 1])
        if published := ledger["artifact_published", attempt]:
            [(publication_id, record)] = published
            assert publication_id > check_id and reviews and check["verdict"] == "PASS"
            assert check["passed"] and not problem
            assert record["manifest"] == version["manifest"] and record["complete"]
            assert data["delivered"] == [draft] and data["returned"] == draft
            row["published"] = True
    for a, b in zip(result["writers"], result["writers"][1:]):
        if a["local"]:
            a["corrected"] = bool(
                a["goal_in_first"]
                and b["goal_in_first"]
                and a["feedback"]
                and b["repair"]
                and b.get("conforms")
            )
            a["corrected_and_returned"] = a["corrected"] and b["published"]
    return result
