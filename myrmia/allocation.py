"""Price work on the public ask and board paths against the original limits."""

import hashlib
import json
import math
import platform
import re

from . import resources


def brief(goal, files):
    """Recognize only narrow output contracts. Preserve unclassified requests."""
    lead = goal.strip().splitlines()[0] if goal.strip() else ""
    edit = re.match(
        r"(?i)(?:please\s+)?(?:implement|patch|modify|fix|update|refactor|migrate|add|remove|change)\b",
        lead,
    )
    artifact = re.search(
        r"(?i)\b(?:deliver|provide|return|create|generate|produce|build|send|write)\s+(?:(?:a|an|the|me|working|downloadable)\s+)*(patch|pull request|workbook|spreadsheet|pdf|zip|project folder|application|app|web ?site)\b",
        goal,
    )
    advice = re.match(
        r"(?i)(?:please\s+)?(?:explain|review|suggest|advise|describe|how (?:can|do|would) I)\b",
        lead,
    )
    change = (
        edit
        and files
        and not advice
        and (
            re.search(
                r"(?i)\b(?:implementation|source|code|feature|files?|repository|project|support|options?|controls?|function|module|class|component|dependency|tests?|bug|interface|logic)\b",
                goal,
            )
            or edit[0].lower().split()[-1] in ("patch", "refactor", "implement", "migrate")
        )
    )
    if artifact or change:
        name = artifact[1] if artifact else "project change"
        return "artifact", name
    if re.search(
        r"(?i)\b(?:read|analy[sz]e|extract|reproduce|use)\b[^.\n]*\b(?:pdf|image|screenshot|video|recording)\b",
        goal,
    ) and any(not f["text"] for f in files):
        return "binary", "reading a binary attachment"
    if (
        advice
        or lead.endswith("?")
        or re.match(
            r"(?i)(?:summari[sz]e|compare|answer|list|translate|calculate|return|say|give a text answer)\b",
            lead,
        )
    ):
        return "text", "reviewed response"
    return "unknown", "scope needs inspection"


def contract(session, *, text_only):
    kind, output = brief(session.request["goal"], session.files)
    session.event(
        "requirements",
        version=1,
        output=output,
        source_range=[0, len(session.request["goal"].encode())],
        verification="model review" if text_only else "job-specific check",
        qualification="unresolved" if kind == "unknown" else "output form only",
        kind_of_request=kind,
        source="original goal",
        evidence=[f["id"] for f in session.files],
        unreadable=[f["id"] for f in session.files if not f["text"]],
        reviewed_text_only=text_only,
    )
    if text_only and kind in ("artifact", "binary"):
        raise ValueError(
            f"Unmet requirement: {output}. This route returns reviewed text only. No artifact was delivered."
        )
    return kind


def identity(worker, slots, session):
    # No source content or model output is stored in the service history.
    fields = [worker[k] for k in ("endpoint", "model", "provider")]
    return hashlib.sha256(
        json.dumps(
            [
                fields,
                slots,
                2,
                platform.machine(),
                platform.release(),
                session.request["options"].get("documents"),
                len(session.request["goal"].encode()).bit_length(),
                sum(f["size"] for f in session.files).bit_length(),
            ],
            sort_keys=True,
        ).encode()
    ).hexdigest()


def samples(store, key):
    with store._lock:
        rows = store._conn.execute(
            "SELECT role,seconds,complete FROM service_samples WHERE profile=? ORDER BY id DESC LIMIT 96",
            (key,),
        ).fetchall()
    groups = {}
    for role, seconds, ok in rows:
        groups.setdefault(role, []).append((seconds, ok))
    return resources.profile(groups)


def timing(session, worker, role, seconds, complete):
    slots = session.store.service_slots
    key = identity(worker, slots, session)
    with session.store.atomic():
        session.store._conn.execute(
            "INSERT INTO service_samples(profile,role,seconds,complete) VALUES (?,?,?,?)",
            (key, role, seconds, int(complete)),
        )
        session.event(
            "service",
            operation=role,
            elapsed_s=seconds,
            complete=complete,
            slots=slots,
            profile=key,
        )


def decide(
    session, worker, *, parts, readers=0, exact=False, browser=False, manual=False, eligible=True
):
    """Choose between feasible proposals. Never silently drop user-specified work."""
    left = session.remaining()
    balance = None if session.limit is None else session.limit - session.used
    slots = session.store.service_slots
    history = samples(session.store, identity(worker, slots, session))
    options = []
    for n in dict.fromkeys((parts, 0)):
        count = resources.minimum(parts=n, readers=readers, exact=exact, browser=browser)
        roles = {"solve"}
        if not exact or n or browser:
            roles.add("verify")
        if readers:
            roles.add("read")
        row = dict(parts=n, minimum=count, timing="unknown")
        if balance is not None and balance < count:
            row["rejected"] = "insufficient calls for required work and checks"
        if not n and parts and (manual or not eligible):
            row["rejected"] = "required split or unqualified direct route"
        if roles <= history.keys():
            for mode in ("expected", "conservative"):
                profile = {k: history[k][mode] for k in roles}
                profile["save"] = 1
                estimate = resources.schedule(
                    resources.workload(
                        parts=n, readers=readers, profile=profile, exact=exact, browser=browser
                    ),
                    slots,
                    left,
                )
                row[mode] = estimate.finish
            row.update(timing=estimate.status, intervals=estimate.intervals, latest=estimate.latest)
            if estimate.status != "fits":
                row["rejected"] = estimate.status
        options.append(row)
    valid = [o for o in options if not o.get("rejected")]
    chosen = valid[0] if valid else None
    if len(valid) > 1:
        if all("conservative" in o for o in valid):
            chosen = min(valid, key=lambda o: (o["conservative"], o["minimum"]))
        elif parts > 1 and slots == 1 and left is not None and eligible:
            # Unknown speed: one serial service cannot be presumed to work in parallel.
            chosen = valid[-1]
    session.event(
        "allocation",
        options=options,
        slots=slots,
        available_calls=balance,
        remaining_s=left,
        profile=history,
        manual=manual,
        selected=chosen["parts"] if chosen else None,
    )
    if chosen is None:
        raise ValueError("No admissible route: " + options[0]["rejected"])
    return chosen["parts"]


def share(remaining, operations):
    if remaining is None:
        return None
    if remaining <= 0:
        raise ValueError("Submission deadline expired")
    # Reserve a bounded share even for saving a small final result.
    return resources.allocate(
        remaining, [0] * max(1, operations), protected=min(1, remaining * 0.02)
    )[0]


def cutoff(session, req, role, worker, planning, *, queued=False):
    """Called after queueing. The current operation is included exactly once."""
    store = session.store
    rid = session.row["run_id"]
    if planning:
        seconds = session.remaining()
        future = ["unknown"] * session.minimum
        balance = None if session.limit is None else session.limit - session.used
    else:
        run = store.get_run(rid)
        seconds = store.remaining_time(rid)
        future = store.mandatory_roles(rid, role["attempt"])
        balance = None if run["max_calls"] is None else run["max_calls"] - run["calls_made"]
    count = 1 + len(future)
    if seconds is None:
        budget = None
    else:
        history = samples(store, identity(worker, store.service_slots, session))
        floors = [history.get(op, {}).get("conservative", 0) for op in [role["kind"], *future]]
        # Recompute before service. Include time for already dispatched peers
        # when waiting in a serial queue, never their future checks.
        waiting = 0
        if queued and not planning:
            waiting = sum(
                a["status"] == "dispatched" and a["id"] != role["attempt"]
                for a in store.list_attempts(rid)
            )
        windows = resources.allocate(seconds, floors, protected=min(1, seconds * 0.02))
        budget = sum(windows[: 1 + waiting])
    if queued:
        return budget
    if budget is not None and not math.isfinite(budget):
        raise ValueError("Invalid operation window")
    session.event(
        "allowance",
        role=role,
        remaining_s=seconds,
        remaining_calls=balance,
        mandatory=count,
        seconds=budget,
        slot_limit=store.service_slots,
    )
    return budget
