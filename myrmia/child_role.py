"""Experimental text handoff for automatic planner parts. Disabled for ordinary intake."""

from . import ollama_review

VERSION = 0
ROLE = (
    "This child contributes text to the parent. The parent handles final delivery subject "
    "to the user's instructions and permissions. A planner request to save a final output "
    "or check it exists describes the parent's job. No file is created by this child. "
    "Preserve the required content, source checks and any actual consent requirements. "
)
WRITE = ROLE + (
    "Return only your part's text. Do not claim a save or ask for permission merely to "
    "hand text to the parent. Use available commands only when necessary."
)
REVIEW = ROLE + (
    "Check this contribution's content and format. Do not require proof of final delivery. "
    "Reject unsupported claims of action. Use the requested verdict format."
)


def assignment(worker, sole, parts, page):
    if VERSION == 1 and parts and not page and sole and eligible(worker):
        return {"child_role": 1}
    return {}


def eligible(worker):
    return ollama_review.eligible(worker) and worker.get("reasoning") == "auto"


def instruction(session, worker, role, owner):
    if role["task"] == owner or role["kind"] not in {"solve", "repair", "integrate", "verify"}:
        return None
    if (
        session.request["origin"] != "ask"
        or not session.request["options"].get("sole_model")
        or not eligible(worker)
    ):
        return None
    assignments = session.events("assignment")
    if len(assignments) != 1 or assignments[0]["data"].get("child_role") != 1:
        return None
    task = session.store.get_task(role["task"])
    if (
        task["parent_id"] != owner
        or task["reply_name"] != "response.txt"
        or any(
            task.get(k) for k in ("paged", "context_window", "document", "check_cmd", "expected")
        )
    ):
        return None
    fields = assignments[0]["data"]["fields"]
    for i, part in enumerate(fields["subtasks"], 1):
        if (
            task["id"] == f"{task['run_id']}:part-{i}"
            and task["goal"] == part["goal"]
            and task["check_spec"] == part["check"]
        ):
            return REVIEW if role["kind"] == "verify" else WRITE
    return None


def fit(outgoing, text, window, limit):
    """Use spare context only after the ordinary request has been finalized."""
    from .workers.openai_compat import _request_bytes

    messages = outgoing["messages"]
    if outgoing.get("tools") or any(m["role"] == "system" for m in messages):
        return outgoing, dict(version=1, included=False, reason="unsupported")
    candidate = [dict(role="system", content=text), *messages]
    if _request_bytes(candidate, outgoing) + 144 + limit > window:
        return outgoing, dict(version=1, included=False, reason="context")
    return dict(outgoing, messages=candidate), dict(version=1, included=True)
