"""One optional review continuation. The original answer and review rules stay fixed."""

import json
import re
from urllib.parse import urlsplit

from . import answer_checks, documents, resources, review_history

INSTRUCTION = (
    "\nReview again from the supplied evidence. Evaluate independently against the original request. "
    "Check missing items, exceptions, corrections and unsupported claims before deciding. "
    "If any issue remains, FAIL with a specific fix. Otherwise follow the original approval format. "
    "Copy short continuous quotes proving the answer, preserving Markdown exactly. "
    "Quote the body, never just headings. Do not call tools."
)


def quotes(text):
    """Accept only plain approvals with complete JSON strings, no other judgments."""
    rest = text.strip()
    if not rest.startswith("PASS "):
        return []
    rest = rest[4:]
    result = []
    while rest:
        if not rest.startswith(" "):
            return []
        rest = rest.lstrip(" ")
        if not rest.startswith('"'):
            return []
        try:
            value, end = json.JSONDecoder().raw_decode(rest)
        except ValueError:
            return []
        if not value.strip():
            return []
        result.append(value)
        rest = rest[end:]
    return result


def prepare(session, task, worker, review, body, rules, meta, judge):
    """Offer only a first, local, plain-text review. Offers reserve nothing."""
    if (
        session.request["origin"] != "ask"
        or session.request["options"].get("has_project")
        or task["parent_id"]
        or task.get("reply_name") != "response.txt"
        or task.get("paged")
        or task.get("page_plan")
        or task.get("expected")
        or worker["kind"] != "openai"
        or worker.get("provider")
        or urlsplit(resources.endpoint(worker)).hostname not in ("localhost", "127.0.0.1", "::1")
        or meta.get("prior_reviews")
        or meta.get("arithmetic")
        or rules.get("scope")
    ):
        return
    scope, failed, _ = review_history.history(session, task)
    if failed or any(
        a["kind"] == "verify" and a["started_at"] and a["id"] != review
        for a in session.store.list_attempts(task_id=task["id"])
    ):
        return
    minimum = 2 if documents.needs_quotes(task) else 1

    def offer(reply, call):
        values = quotes(reply)
        if len(values) != minimum or all(q in body for q in values):
            return None
        passed, reason = judge(task, review, body, reply)
        if passed is not None or not reason.startswith("Review quoted text absent from the output"):
            return None
        store = session.store
        rid = task["run_id"]
        with store._lock:
            if not store.can_fund(rid, store.unfunded_calls(rid) + 1):
                return {}
        return dict(
            previous_call=call,
            answer_sha256=review_history.fingerprint(body),
            inputs=scope,
            minimum=minimum,
        )

    meta["review_offer"] = offer


def binding(store, task, review):
    with store._lock:
        rows = store._conn.execute(
            "SELECT detail FROM events WHERE run_id=? AND task_id=? AND type='review_round'",
            (task["run_id"], task["id"]),
        ).fetchall()
    for row in rows:
        data = json.loads(row[0])
        if data["attempt"] == review:
            return data


def validate(session, task, entry, body, reply):
    """Run identically after a restart. A heading is not substantive evidence."""
    if (
        entry["answer_sha256"] != review_history.fingerprint(body)
        or entry["inputs"] != review_history.history(session, task)[0]
    ):
        return "Review inputs changed. Recheck the current answer."
    if not reply.strip().upper().startswith("PASS"):
        return None
    values = quotes(reply)
    lines = body.strip().splitlines()

    def heading(i):
        line = lines[i].strip().lstrip(">").strip()
        if re.match(r"#{1,6}\s", line):
            return True
        if len(lines) > 1 and (line.endswith(":") or re.fullmatch(r"(\*{1,3}|_{1,3}).+\1", line)):
            return True
        if i + 1 >= len(lines):
            return False
        below = lines[i + 1].strip().lstrip(">").strip()
        if re.fullmatch(r"=+|-+", below):
            return True
        return "|" in below and all(
            re.fullmatch(r":?-+:?", cell.strip()) for cell in below.strip("|").split("|")
        )

    def evidence(quote):
        for i, line in enumerate(lines):
            if heading(i):
                continue
            if answer_checks.substantive(quote, line) and re.search(
                r"(?<!\w)" + re.escape(quote) + r"(?!\w)", line
            ):
                return True
        return False

    if len(set(values)) < entry["minimum"] or not all(map(evidence, values)):
        return "Review lacked exact evidence from the answer body."
