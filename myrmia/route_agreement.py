"""Experimental recovery of unresolved outputs after a normal planning call."""

import json

from . import allocation, child_role, destination, project
from .route_directions import evidence

VERSION = 0


def intake(options, directory, paths):
    if (
        VERSION == 1
        and options.get("queue_only")
        and options.get("sole_model")
        and options.get("plan")
        and options.get("format") == "auto"
        and directory is None
        and not paths
        and not any(
            options.get(k)
            for k in (
                "confirm_delivery",
                "allow_cloud",
                "check",
                "shared_pool",
                "documents",
                "page_data",
                "router",
                "protect_tree_recheck",
                "preserve_recheck",
                "project_tokenizer",
            )
        )
    ):
        return dict(route_agreement=1)
    return {}


def _whole(session, message):
    if not session.files:
        return True
    try:
        data = json.loads(message.rsplit("\n", 1)[-1])
        samples = data["samples"]
        return (
            data["next"] is None
            and data["count"] == len(session.files) == len(samples)
            and all(
                any(
                    s["id"] == f["id"]
                    and s["start"] == 0
                    and s["next"] is None
                    and s["text"].encode() == project.read(session.root, f)
                    for s in samples
                )
                for f in session.files
            )
        )
    except (KeyError, ValueError, TypeError, AttributeError):
        return False


def _proposal(session, events):
    """Recompute only from records available before assignment."""
    by_kind = {}
    for event in events:
        by_kind.setdefault(event["kind"], []).append(event)
    if any(
        k in by_kind
        for k in (
            "requested_files",
            "file_set",
            "additional_edits",
            "external_router",
            "not_sent",
            "route_bound",
            "assignment",
            "write_required",
            "owner_suggestion",
            "discarded_plan",
            "route_abstained",
            "source_selection",
        )
    ):
        return None
    keys = ("selected", "requirements", "send", "receive", "draft")
    if any(len(by_kind.get(k, [])) != 1 for k in keys):
        return None
    records = [by_kind[k][0] for k in keys]
    if records != sorted(records, key=lambda e: e["id"]):
        return None
    selection, contract, sent, reply, plan = (r["data"] for r in records)
    draft = plan["fields"]
    if (
        not draft
        or draft.get("subtasks")
        or contract["qualification"] != "unresolved"
        or any(contract.get(k) for k in ("filename", "outputs", "edit_targets", "unreadable"))
    ):
        return None
    role = sent["role"]
    payload = sent["payload"]
    messages = payload.get("messages", [])
    goal = session.request["goal"]
    if (
        not selection["sole_model"]
        or selection["reasoning"] != "auto"
        or not sent.get("call")
        or reply.get("call") != sent["call"]
        or reply.get("role") != role
        or role.get("kind") != "draft"
        or role.get("worker") != selection["worker"]
        or any(
            v != selection["model"]
            for v in (role.get("model"), payload.get("model"), reply.get("model"))
        )
        or reply.get("identity") != "match"
        or reply.get("complete_plan") is not True
        or reply.get("finish") != "stop"
        or reply.get("native_finish") not in (None, "stop")
        or reply.get("tools")
        or [m.get("role") for m in messages] != ["system", "user"]
        or not isinstance(reply.get("content"), str)
        or not destination.raw_plan(reply["content"], draft)
    ):
        return None
    message = messages[-1].get("content")
    if (
        not isinstance(message, str)
        or not (message.startswith(goal + "\n\n") if session.files else message == goal)
        or not _whole(session, message)
    ):
        return None
    spans = evidence(goal, [f["path"] for f in session.originals], draft)
    if spans:
        return dict(
            version=1,
            previous=records[1]["id"],
            call=sent["call"],
            evidence=spans,
            filenames=list(spans),
        )
    return None


def consider(session, worker, draft, readers):
    if session.request["options"].get("route_agreement") != 1:
        return None
    [entry] = session.events("requirements")
    if entry["data"]["qualification"] != "unresolved":
        return None
    if not child_role.eligible(worker):
        reason = "Worker outside the experimental setting"
    elif readers or not allocation.supplied(session):
        reason = "Source documents require separate processing"
    elif not draft or draft.get("subtasks") or not session.events("draft")[-1]["data"]["fields"]:
        reason = "No single direct plan"
    else:
        if result := _proposal(session, session.events()):
            return result
        reason = "Incomplete planning evidence or missing agreement on output directions"
    session.event("route_abstained", version=1, reason=reason)
    return None


_ORIGIN = "original directions with matching planner evidence"


def _effective(contract, names):
    return dict(
        contract,
        output="named file",
        outputs=["named file"],
        filename=None if allocation.grouped(names) else names[0],
        qualification="output form only",
        kind_of_request="artifact",
        reviewed_text_only=False,
        verification="job-specific check",
        source=_ORIGIN,
    )


def _targets(names):
    return dict(version=1, filenames=names, in_place=False, outputs=["named file"], edit_targets=[])


def bind(session, result, worker):
    [selected] = session.events("selected")
    expected = selected["data"]
    if (
        not worker["enabled"]
        or not child_role.eligible(worker)
        or worker["id"] != expected["worker"]
        or worker["kind"] != expected["adapter"]
        or any(
            worker.get(k) != expected[k]
            for k in ("reasoning", "endpoint", "provider", "model", "est_cost_per_call")
        )
    ):
        raise ValueError("The selected delivery worker changed")
    if _proposal(session, session.events()) != result:
        raise ValueError("Delivery scope changed after planning")
    [entry] = session.events("requirements")
    names = result["filenames"]
    session.event("route_bound", **result)
    session.event("requested_files", **_targets(names))
    if allocation.grouped(names):
        allocation.select_group(session, worker, documents=bool(session.files))
        session.event("write_required", reason="grouped file delivery requires a continuation")
    session.event("requirements", **_effective(entry["data"], names))


def verify(session, task, meta):
    matches = session.events("route_bound")
    contracts = session.events("requirements")
    if not matches and not any(e["data"].get("source") == _ORIGIN for e in contracts):
        return
    error = "Changed delivery route after planning"
    if (
        len(matches) != 1
        or len(contracts) != 2
        or session.request["options"].get("route_agreement") != 1
        or session.events("owner_suggestion")
    ):
        raise ValueError(error)
    [entry] = matches
    history = session.events()
    before = [e for e in history if e["id"] < entry["id"]]
    result = _proposal(session, before)
    if not result or entry["data"] != result:
        raise ValueError(error)
    names = result["filenames"]
    grouped = allocation.grouped(names)
    direct = None if grouped else names[0]
    expected = [
        ("route_bound", result),
        ("requested_files", _targets(names)),
    ]
    if grouped:
        expected.extend(
            [
                ("file_set", dict(version=1, filenames=names)),
                ("write_required", dict(reason="grouped file delivery requires a continuation")),
            ]
        )
    expected.append(("requirements", _effective(contracts[0]["data"], names)))
    kinds = {k for k, _ in expected} | {"file_set", "write_required"}
    assignments = session.events("assignment")
    if len(assignments) != 1:
        raise ValueError(error)
    assignment = assignments[0]
    events = [e for e in history if e["id"] >= entry["id"] and e["kind"] in kinds]
    fields = assignment["data"]["fields"]
    goal = session.request["goal"].strip()
    if (
        [(e["kind"], e["data"]) for e in events] != expected
        or events[-1]["id"] >= assignment["id"]
        or fields.get("subtasks")
        or fields.get("instructions")
        or fields["worker"] != session.events("selected")[0]["data"]["worker"]
        or task["worker_id"] != fields["worker"]
        or task["goal"] != goal
        or fields["check"].strip() != goal
        or task["check_spec"] != goal
        or task["parent_id"] is not None
        or task["run_id"] != session.row["run_id"]
        or allocation.targets(session) != names
        or task["reply_name"] != direct
        or meta is not None
        and (
            meta.get("direct") != direct
            or meta.get("file_set") != (names if grouped else None)
            or bool(meta.get("write_required")) != grouped
        )
    ):
        raise ValueError(error)


def check_publication(session, root, history):
    """Retain the historical results, but never present a stale assignment as current."""
    for item in history:
        if item["current"]:
            try:
                verify(session, root, None)
            except (KeyError, ValueError, TypeError, OSError, IndexError):
                item.update(current=False, intact=False, fulfillment="partial")
