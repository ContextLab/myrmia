"""Explain a terminal Client failure without interpreting embedded model prose."""

import re

PROJECT_STOP = "Stopped after two failed project operations"
VERIFIER_STOP = "Verifier stopped after two failed project operations"
READER_NO_OFFER = "No follow-up was allocated to this document reader"
READER_SPENT = "This document reader used its local follow-up allowance"
READER_POOL = "The shared pool has no optional call for this document reader"
READER_HINTS = {
    READER_NO_OFFER: "Check the calls needed by other tasks and outstanding lookup offers.",
    READER_SPENT: "Check the reader’s earlier operation. A local allowance can end while the run still has calls.",
    READER_POOL: "Check the shared balance after reservations and required work.",
}


def failed_operation(result):
    return "error" in result or bool(result.get("unsupported")) or result.get("shared") is False


HINTS = {
    "protocol": "Inspect the last reply and correction. Use one command alone or finish in the assigned format.",
    "retrieval": "Check the file selection, range and search terms against the evidence already returned.",
    "resource": "Inspect the call balance, reservations, context window and deadline at the last send.",
    "provider": "Check the provider receipt, service availability and selected model.",
    "verification": "Compare the candidate with the checking criteria and the verifier’s exact evidence.",
    "unknown": "Inspect the task history and the last response in the submission trace.",
}


def category(reason):
    """Match harness-generated prefixes at a cause boundary, never inside quoted evidence."""
    if reason.startswith(
        (
            "Review quoted text absent",
            "Review lacked ",
            "Unclear approval.",
            "Invalid approval.",
            "verifier verdict unclear:",
            "Acceptance check failed after ",
            "Review inputs changed.",
            "Reviewed answer changed",
        )
    ):
        return "verification"
    cause = reason.removeprefix("verifier failed: ").removeprefix("repeated worker failure: ")
    if cause in READER_HINTS:
        return "resource"
    if cause.startswith(
        (
            PROJECT_STOP,
            VERIFIER_STOP,
            "Reply protocol failed after correction",
            "No summary text.",
            "Invalid review continuation",
            "Incomplete model turn",
            "The model returned no text",
        )
    ):
        return "protocol"
    if cause.startswith(("Lookup made no progress", "Required source ranges did not fit")):
        return "retrieval"
    if cause.startswith(
        (
            "No remaining calls for a retry",
            "No spare project calls",
            "Insufficient optional calls",
            "Tool loop stopped by run limits",
            "Project page limit",
            "No planning calls",
            "Deadline exceeded",
            "controller timeout",
            "Project context cannot fit",
            "Remaining worker window",
            "Generation reached ",
            "Active context shrank",
            "Output exceeds the available review context",
            "Condense the summary to ",
        )
    ):
        return "resource"
    if re.match(r"HTTP \d{3}\b", cause) or cause.startswith(
        (
            "Missing or unexpected response model ID",
            "Cloud request interrupted",
            "Interrupted transport",
            "TimeoutError:",
            "ConnectionError:",
            "ConnectionRefusedError:",
            "URLError:",
            "OSError:",
            "RemoteDisconnected:",
            "malformed response:",
            "LM Studio reported a compute error.",
            "Local server returned inline reasoning.",
            "Provider response contained credential material.",
            "The provider filtered",
        )
    ):
        return "provider"
    return "unknown"


def explain(reason, tasks):
    """Use final task states only if the run actually reports their combined errors."""
    failed = [t for t in tasks if t["status"] != "done"]
    errors = [t.get("error") or t["status"] for t in failed]
    task_id = None
    if reason == ". ".join(dict.fromkeys(errors)):
        causes = [
            (t["id"], error)
            for t, error in zip(failed, errors)
            if error != "A dependency did not finish"
            and not error.startswith("Required document work stopped at ")
        ]
        if len(causes) == 1:
            task_id, reason = causes[0]
        elif len(causes) > 1:
            return "unknown", None, HINTS["unknown"]
    kind = category(reason)
    hint = READER_HINTS.get(reason, HINTS[kind])
    if reason.removeprefix("verifier failed: ") == "No spare project calls":
        hint = "Check this agent’s lookup allowance and the run’s uncommitted balance separately."
    return kind, task_id, hint
