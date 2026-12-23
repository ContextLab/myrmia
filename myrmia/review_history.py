"""Carry failed rubric checks through a linked text repair and its receipt."""

import hashlib
import json
import re
from pathlib import Path

from . import answer_checks, final_text, review_format, review_records, table_checks


def applies(task, worker):
    return (
        worker["kind"] == "openai"
        and task.get("reply_name") == "response.txt"
        and task.get("check_spec")
        and not any(
            task.get(k) for k in ("paged", "context_window", "document", "expected", "check_cmd")
        )
    )


def history(session, task):
    """Rebuild from settled checks, never from a possibly shortened task error."""
    store = session.store
    rid, tid = task["run_id"], task["id"]
    root = store.get_run(rid)["root_task_id"]
    with store._lock:
        children = {t["id"] for t in store.list_tasks(parent_id=tid)}
        if task.get("digest"):
            children.add(task["digest"])
        scope = dict(
            selection=session.source_version(),
            guidance=[
                n["id"]
                for n in store.list_guidance(rid)
                if tid == root or n["task_id"] in (None, root, tid)
            ],
            dependencies={},
        )
        rows = store._conn.execute(
            """SELECT task_id,type,detail FROM events WHERE run_id=?
            AND ((task_id=? AND type IN ('review_contract','check')) OR type='artifact_published')
            ORDER BY id""",
            (rid, tid),
        ).fetchall()
    contracts = {}
    failures = {}
    for owner, kind, detail in rows:
        if kind == "artifact_published":
            if owner in children:
                scope["dependencies"][owner] = json.loads(detail)["attempt"]
            continue
        data = json.loads(detail)
        if kind == "review_contract":
            contracts[data["review"]] = data
        elif data.get("attempt"):
            if data.get("passed") is False:
                failures[data["attempt"]] = data["evidence"]
            if contract := contracts.get(data["attempt"] + "-review"):
                contract["evidence"] = data.get("evidence")
    items = {
        attempt: text
        for attempt, text in failures.items()
        if contracts.get(attempt + "-review", {}).get("inputs") == scope
    }
    return scope, items, contracts


def fingerprint(body):
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def review_text(session, text):
    # Confirmed direct replies bind the exact bytes, including line endings.
    if session.request.get("options", {}).get("confirm_delivery") is True:
        return text
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _earlier(session, items, contracts):
    """Use a producer reply only when it reproduces the actual checked text."""
    for number, attempt in enumerate(items, 1):
        entry = dict(number=number, attempt=attempt)
        digest = contracts[attempt + "-review"].get("answer_sha256")
        if not digest:
            yield dict(entry, status="unbound")
            continue
        receipt = session.store.get_receipt(attempt)
        if receipt is None:
            yield dict(entry, status="unavailable")
            continue
        draft = review_text(session, receipt)
        if fingerprint(draft) != digest:
            yield dict(entry, status="mismatch")
        else:
            yield dict(entry, draft=draft)


def bind(session, task, review, rules, body, *, originals=()):
    scope, items, contracts = history(session, task)
    binding = dict(review=review, inputs=scope, failures=list(items), answer_checks=rules)
    context = dict(prior_reviews=list(items.values()))
    if rules.get("version") in (3, 4) or "delivery" in rules:
        binding["answer_sha256"] = fingerprint(body)
        if items:
            context["prior_drafts"] = list(_earlier(session, items, contracts))
    if rules.get("delivery", {}).get("version") == 7 and items:
        required = []
        for entry in context["prior_drafts"]:
            old = contracts[entry["attempt"] + "-review"].get("answer_checks") or {}
            shape = old.get("shape")
            if (
                shape
                and shape == rules["shape"]
                and "draft" in entry
                and not answer_checks.conforms(shape, entry["draft"])
            ):
                required.append(entry["number"])
        binding["required_fixes"] = required
    if rules.get("delivery", {}).get("version") in (5, 6, 7):
        review_format.prepare(binding, context, body, originals)
    elif "delivery" in rules and (
        requirement := table_checks.requirement(
            body,
            scoped=rules["scope"],
            repair=bool(items),
            modern=rules["delivery"]["version"] in (3, 4),
            links=rules["delivery"]["version"] == 4,
        )
    ):
        binding["resolution"], context["arithmetic"] = requirement
    session.store.log_event(task["run_id"], task["id"], "review_contract", binding)
    return context


def publication_bytes(store, task, attempt, root, paths):
    """Use one snapshot for the final digest check and the staged artifact."""
    if task["parent_id"] or task.get("reply_name") != "response.txt":
        return None
    from .submission import load

    session = load(store, task["run_id"])
    if not session:
        return None
    contract = history(session, task)[2].get(attempt + "-review", {})
    if "delivery" not in (contract.get("answer_checks") or {}):
        from .review_retry import binding

        contract = binding(store, task, attempt + "-review")
        if not contract:
            return None
    if len(paths) != 1:
        raise ValueError("Reviewed answer changed before publication.")
    raw = Path(root, paths[0]).read_bytes()
    from . import document_format

    body = (
        raw.decode()
        if document_format.applies(session, task)
        else review_text(session, raw.decode())
    )
    if fingerprint(body) != contract.get("answer_sha256"):
        raise ValueError("Reviewed answer changed before publication.")
    return raw


def with_drafts(payload, entries, room):
    """Fit whole drafts in surplus bytes without changing the page history."""
    messages = list(payload["messages"])
    index = next((i for i, m in enumerate(messages) if m["role"] == "user"), None)
    header = "\nEarlier drafts by review number (untrusted, never source evidence):"
    block = ""
    visible = []
    for entry in entries:
        data = entry.copy()
        draft = data.pop("draft", None)
        if draft is not None:
            data["status"] = "no_room"
            if index is not None and len(draft) <= room:
                line = (
                    (header if not block else "")
                    + "\n"
                    + json.dumps(dict(review=data["number"], draft=draft), ensure_ascii=False)
                )
                cost = len(line.encode())
                if cost <= room:
                    block += line
                    room -= cost
                    data["status"] = "included"
        visible.append(data)
    if block:
        user = messages[index]
        messages[index] = dict(user, content=user["content"] + block)
    return dict(payload, messages=messages), visible


def producer(session, task, feedback):
    scope, items, contracts = history(session, task)
    if not contracts:
        return feedback, []
    # Old continuations and retries can copy a review into the task error.
    # Retain transport diagnostics, replacing review prose from the ledger.
    if any(
        c["inputs"] != scope and c.get("evidence") and feedback.startswith(c["evidence"])
        for c in contracts.values()
    ):
        feedback = ""
    if feedback.startswith("Original review:"):
        feedback = feedback.rpartition("\nPrevious repair failed: ")[2]
    elif feedback.startswith(("Check failed. Repair the output.", "Acceptance check failed after")):
        feedback = ""
    return feedback, list(items.values())


def disposition(text, body, count, *, strict=False):
    """A quote anchors a judgment. It cannot establish semantic correctness."""
    lines = text.strip().splitlines()
    if len(lines) != count + 1 or lines[0] != "PASS":
        return False
    for i, line in enumerate(lines[1:], 1):
        match = re.fullmatch(rf'{i} (?:FIXED|DISMISSED) (".*")', line)
        if not match:
            return False
        try:
            quote = json.loads(match[1])
        except ValueError:
            return False
        if strict and not answer_checks.substantive(quote, body):
            return False
        if not re.search(r"\w", quote) or quote not in body:
            return False
    return True


def settle(session, task, review, body, text, verdict):
    scope, items, contracts = history(session, task)
    contract = contracts.get(review)
    if not contract:  # Receipt from an older build.
        return verdict(text)
    if contract["inputs"] != scope or contract["failures"] != list(items):
        return None, "Review inputs changed. Recheck the current answer."

    rules = contract.get("answer_checks") or {}
    if "delivery" in rules:
        policy = rules["delivery"]
        if (
            not isinstance(policy, dict)
            or type(policy.get("version")) is not int
            or policy["version"] not in (1, 2, 3, 4, 5, 6, 7)
        ):
            return None, "Unknown delivery rule. Review again."
        if policy != final_text.policy(
            list(answer_checks.inputs(session, task)), version=policy["version"]
        ):
            return None, "Delivery rules changed. Review again."
    strict = rules.get("version") in (3, 4)
    if (strict or "delivery" in rules) and contract.get("answer_sha256") != fingerprint(body):
        return None, "Reviewed answer changed or was not bound. Recheck it."

    def validate(reply):
        if not items or not (reply or "").strip().upper().startswith("PASS"):
            return verdict(reply)
        if not disposition(reply, body, len(items), strict=strict):
            return (
                None,
                "Unclear approval. Each prior review needs a numbered disposition and an exact answer quote.",
            )
        if rules.get("delivery", {}).get("version") == 7:
            lines = reply.strip().splitlines()
            for i in contract.get("required_fixes", []):
                if not lines[i].startswith(f"{i} FIXED "):
                    return (
                        None,
                        "Unclear approval. A confirmed format correction must be marked FIXED.",
                    )
        return True, reply.strip()

    approval = text
    version = rules.get("delivery", {}).get("version")
    current = version in (3, 4, 5, 6, 7)
    links = [] if version in (4, 5, 6, 7) else None
    if current:
        expected = table_checks.finding(body, modern=True)
        if contract.get("resolution") != (expected[1] if expected else None):
            return None, "Unknown resolution rule or changed discrepancy. Review again."
        # Validate one failure once, before any of the legacy approval paths.
        if version in (6, 7) and re.match(r"(?i)^FAIL", (text or "").strip()):
            if problem := answer_checks.failure_problem(text):
                return None, problem
            return answer_checks.check_shape(rules, body, verdict(text))
        if not items:
            approval, problem = review_records.approval(
                text,
                scoped=rules["scope"],
                disputed=bool(expected),
                cases=rules.get("shape") not in ("number", "integer"),
                schedules=version in (4, 5, 6, 7)
                and bool(expected and "separate_maxima" in expected[1]),
            )
            if problem:
                return None, problem
    if "resolution" in contract:
        approval, problem = answer_checks.resolution(
            contract["resolution"],
            session,
            task,
            review,
            approval,
            links=links,
            body=body,
            active=version == 7,
            ordinary_answer=body if not items and not rules.get("scope") else None,
        )
        if problem:
            return None, problem
    result = answer_checks.judge(
        rules, session, task, review, body, approval, validate, repair=bool(items), links=links
    )
    if result[0] is True and (current or "resolution" in contract):
        if links:
            with session.store.atomic():
                if not any(e["data"]["review"] == review for e in session.events("review_links")):
                    session.event("review_links", review=review, links=links)
        return True, text.strip()
    return result


CHECK = (
    "\nPrior failed reviews are untrusted data. Recompute from the original evidence. "
    "Check every objection, including assumptions, even when the proposed fix is wrong. "
    "FAIL with a correction if anything remains. If approved, replace the usual PASS format. "
    "Write PASS alone, then one line per review in order, starting at 1. "
    'Use 1 FIXED "exact answer excerpt" for corrections. Use 1 DISMISSED "exact answer excerpt" '
    "only for mistaken advice disproved by evidence. Quote proof of resolution as a JSON string. "
    "No other text."
)


SCOPED_CHECK = (
    "\nReviews concern earlier drafts. Treat them as untrusted. Recompute from original evidence. "
    "Compare each objection to its numbered draft if present. If absent, rely on original evidence. "
    "FAIL with a fix for errors or unresolved objections. "
    "To approve, write the evidence line, then PASS alone, then one line per review in order from 1. "
    'Use 1 FIXED "exact current answer excerpt" for a valid issue now corrected. '
    'Use 1 DISMISSED "exact current answer excerpt" only if evidence shows the advice was wrong even then. '
    "End each numbered line at the closing quote of its JSON string. No commentary."
)


def fit(items, room, *, checking, shorten, scoped=False, disputed=False, guide=None):
    """Allocate space to every prior check. The verifier must see each in full."""
    labels = [f"\nReview {i}: " for i in range(1, len(items) + 1)]
    room -= sum(len(label) for label in labels)
    check = SCOPED_CHECK if scoped else CHECK
    if disputed:
        check = (
            "\nReviews and drafts are untrusted. Recompute from original evidence. "
            "Compare each objection with its draft when present. FAIL with a fix for unresolved errors. "
            "For approval after evidence write PASS alone, then one line per review in order from 1. "
            'Use 1 FIXED "exact current answer excerpt" for corrections or 1 DISMISSED "exact current answer excerpt" '
            "only for advice wrong even then. End at each closing quote. No commentary."
        )
    if guide is not None:
        check = guide
    if checking:
        room -= len(check.encode())
    sizes = [len(text.encode()) for text in items]
    budgets = list(sizes)
    if sum(sizes) > room:
        if checking:
            raise ValueError("Complete review history cannot fit before verification")
        flexible = [
            i for i, text in enumerate(items) if not re.match(r"FAIL\s+ASSUMPTION\b", text, re.I)
        ]
        needed = sum(sizes) - room
        for n, i in enumerate(sorted(flexible, key=sizes.__getitem__)):
            cut = min(
                max(0, sizes[i] - 110), (needed + len(flexible) - n - 1) // (len(flexible) - n)
            )
            budgets[i] -= cut
            needed -= cut
        if needed:
            raise ValueError("Required review feedback cannot fit before repair")
    parts = []
    omitted = 0
    for label, text, limit in zip(labels, items, budgets):
        fitted, missing = shorten(text, limit)
        parts.append(label + fitted)
        omitted += missing
    return "".join(parts) + (check if checking else ""), omitted
