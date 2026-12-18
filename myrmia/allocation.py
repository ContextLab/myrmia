"""Price work on the public ask and board paths against the original limits."""

import hashlib
import json
import math
import platform
import re
import time

from . import resources


def named_file(goal):
    match = re.search(
        r"(?i)\b(?:save|write|output|return|deliver|create)\b[^.\n]*\b(?:as|to)\s+[`'\"]?([\w-]+\.\w+)\b",
        goal,
    )
    return match[1] if match else None


def brief(goal, files):
    """Recognize only narrow output contracts. Preserve unclassified requests."""
    # Only explicit output requests can veto a text answer. The whole
    # unmodified brief remains authoritative in the generated assignment.
    instruction = re.sub(r"(?i)\b(?:do not|don't|never)\b[^.\n,]*[.,]?", "", goal).strip()
    lead = instruction.splitlines()[0] if instruction else ""
    lead = resources.lead(lead)
    if (
        any(not f["text"] for f in files)
        and re.search(r"(?i)\b(?:pdf|image|screenshot|video|recording|binary)\b", instruction)
        and not re.search(
            r"(?i)\b(?:how (?:do|can|would)|ignore|exclude|without reading)\b", instruction
        )
    ):
        return "binary", "reading a binary attachment"
    if resources.ADVICE.match(lead):
        secondary = re.search(
            r"(?i)(?:\band\b|\bthen\b|[.?!\n,])\s*(?:also\s+|please\s+)*((?:give|provide|include|return|deliver|create|build|save|write|apply|update|patch|fix|modify|implement)\b.*)",
            instruction,
        )
        if not secondary:
            return "text", "reviewed response"
        lead = instruction = instruction[secondary.start(1) :]
    edit = re.match(
        r"(?i)(?:please\s+)?(?:implement|patch|modify|fix|update|refactor|migrate|add|remove|change)\b",
        lead,
    )
    artifact = re.search(
        r"(?i)\b(?:give|apply|include|deliver|provide|return|create|generate|produce|build|send|write)\s+(?:(?:a|an|the|me|working|downloadable)\s+)*(patch|(?:unified )?diff|pull request|workbook|spreadsheet|pdf|zip|project folder|application|app|web ?site)\b",
        instruction,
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
    if artifact or change or (edit and edit[0].lower() == "patch"):
        name = artifact[1].lower() if artifact else "project change"
        return "artifact", "patch" if name in ("diff", "unified diff") else name
    if named_file(instruction):
        return "artifact", "named file"
    if re.search(
        r"(?i)\b(?:read|analy[sz]e|extract|reproduce|use|attached|uploaded|does|in the)\b[^.\n]*\b(?:pdf|image|screenshot|video|recording)\b",
        goal,
    ) and any(not f["text"] for f in files):
        return "binary", "reading a binary attachment"
    if (
        advice
        or lead.endswith("?")
        or ("?" in goal and not edit)
        or re.match(
            r"(?i)(?:summari[sz]e|compare|answer|list|translate|calculate|return|say|give a text answer)\b",
            lead,
        )
    ):
        return "text", "reviewed response"
    return "unknown", "scope needs inspection"


def supplied(session, room=1800, *, readable_only=False):
    """Use the same rendered range inventory as the actual small-file handoff."""
    from . import project

    if not session.files:
        return True
    if not readable_only and not all(f["text"] for f in session.files):
        return False
    if session.request["origin"] == "ask" and not session.request["options"].get("has_project"):
        # The classic inline text path renders complete workspace files on
        # both producer and review turns up to the document tree threshold.
        return sum(f["size"] + len(f["path"].encode()) + 16 for f in session.files) <= 7900
    if room < 160:
        return False
    data = json.loads(project.overview(session.root, session.files, min(1800, room)))
    full = {
        s["id"] for s in data.get("samples", []) if s.get("start") == 0 and s.get("next") is None
    }
    return len(full) == sum(f["text"] for f in session.files)


def discovery(session):
    """Include a retrieval continuation when answering needs omitted project text."""
    if not session.request["options"].get("has_project") or not session.files:
        return 0
    return int(any(f["text"] for f in session.files) and not supplied(session, readable_only=True))


UNSUPPORTED = {"pdf", "workbook", "spreadsheet", "zip", "pull request", "project folder"}


def check_page_outputs(goal, instructions, check):
    """Separate a second deliverable from functionality inside the requested page."""
    for field in (goal, instructions, check):
        if not field:
            continue
        for clause in re.split(r"(?i)(?:\band\b|\bthen\b|[.!?;,\n])\s*", field):
            clause = re.sub(r"(?i)^(?:also|separately)\s+", "", resources.lead(clause))
            if re.match(
                r"(?i)^(?:return|give|provide|include|deliver|create|generate|produce|build|send|write)\b",
                clause,
            ):
                kind, item = brief(clause, [])
                if kind == "artifact" and (item in UNSUPPORTED or item == "patch"):
                    # "Create a page with a button to generate a PDF" names a
                    # capability of the page, not a second delivered file.
                    if re.search(
                        r"(?i)\b(?:page|button|control|click|export|download|allows?|lets?)\b.+\b(?:create|generate|produce|return|write|give|provide|send)\b",
                        clause,
                    ):
                        continue
                    raise ValueError(
                        f"Unmet requirement: separate {item} cannot be delivered by the page route."
                    )


def outputs(goal, files, instructions=None, check=None):
    """A filename is independent of the requested content and acceptance check."""
    fields = [goal] + [v for v in (instructions, check) if v and v != goal]
    if any(not isinstance(v, str) for v in fields):
        raise ValueError("Use text for the goal, instructions and acceptance check")
    requests = [brief(v, files) for v in fields]
    names = {
        name
        for v, (kind, _) in zip(fields, requests)
        if kind == "artifact" and (name := named_file(v))
    }
    if len(names) > 1:
        raise ValueError("Multiple requested output names. Specify the primary output.")
    required = list(dict.fromkeys(out for kind, out in requests if kind == "artifact"))
    for kind, out in requests:
        if kind == "binary":
            return kind, out, None, required
    if required:
        return (
            "artifact",
            next((v for v in required if v != "named file"), required[0]),
            next(iter(names), None),
            required,
        )
    return *requests[0], None, required


def contract(session, *, text_only, instructions=None, check=None):
    kind, output, filename, required = outputs(
        session.request["goal"], session.files, instructions, check
    )
    session.event(
        "requirements",
        version=2,
        output=output,
        outputs=required,
        filename=filename,
        check_range=[0, len(check.encode())] if check else None,
        source_range=[0, len(session.request["goal"].encode())],
        verification="model review" if text_only else "job-specific check",
        qualification="unresolved" if kind == "unknown" else "output form only",
        kind_of_request=kind,
        source="original goal"
        + (" and accepted instructions" if instructions else "")
        + (" and review check" if check else ""),
        instructions_range=[0, len(instructions.encode())] if instructions else None,
        evidence=[f["id"] for f in session.files],
        unreadable=[f["id"] for f in session.files if not f["text"]],
        reviewed_text_only=text_only,
    )
    if kind == "binary":
        raise ValueError(f"Unmet requirement: {output}. Supply a readable text source.")
    if text_only and kind == "artifact":
        raise ValueError(
            f"Unmet requirement: {output}. This route returns reviewed text only. No artifact was delivered."
        )
    return kind


def output_problem(session, paths, root):
    """Check the observed file shape before sending an answer for review."""
    from pathlib import Path

    requirements = session.events("requirements")
    if not requirements:
        return None
    spec = requirements[-1]["data"]
    output = spec["output"].lower()
    names = [Path(p).name for p in paths]
    expected = spec.get("filename")
    if (
        expected
        and expected not in names
        and (resources.html_output(expected) or not any(resources.html_output(n) for n in names))
    ):
        return f"Unmet requirement: the requested file {expected} was not produced."
    patches = [p for p in paths if Path(p).suffix.lower() in (".patch", ".diff")]
    required = spec.get("outputs", [output])
    if "patch" in required or patches:
        for path in patches or paths:
            data = Path(root, path).read_text(errors="replace")
            if re.search(r"(?m)^--- .+\n\+\+\+ .+\n@@ .+@@", data) and re.search(
                r"(?m)^[+-](?![+-])", data
            ):
                return None
        return "A patch was requested but no unified diff was produced."
    if spec.get("kind_of_request") != "artifact":
        return None
    if (
        "project change" in required
        and all(Path(name).suffix.lower() in (".txt", ".md") for name in names)
        and not any(f["path"] in names for f in session.files)
    ):
        return "Unmet project change: a separate explanation does not change the supplied files."
    if names == ["response.txt"] and output != "named file":
        return f"Unmet requirement: {output}. Only a text reply was produced."
    return None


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
    role = "solve" if role == "integrate" else role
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
    if rid := session.row.get("run_id"):
        run = session.store.get_run(rid)
        left = session.store.remaining_time(rid)
        balance = None if run["max_calls"] is None else run["max_calls"] - run["calls_reserved"]
    else:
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
                profile["save"] = resources.save_allowance(left)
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
        elif not browser and parts > 1 and slots == 1 and left is not None and eligible:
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


def protect_plan(session, *, readers=0, parts=0, exact=False, browser=False):
    """Retain the actual execution graph for every turn of a planning request."""
    session.work = dict(readers=readers, parts=parts, exact=exact, browser=browser)
    session.minimum = resources.minimum(**session.work)


def protect_execution(session, worker, readers, browser, *, adaptive=False):
    """Before optional routing or drafting, price the smallest supported route."""
    remaining = session.remaining()
    if remaining is None:
        return False
    history = samples(session.store, identity(worker, session.store.service_slots, session))
    roles = ["read"] * readers + ["solve", "verify"] + ["verify"] * int(browser)
    if not all(role in history for role in roles):
        return False
    execution = sum(history[role]["conservative"] for role in roles) + resources.save_allowance(
        remaining
    )
    draft = history.get("plan" if adaptive else "draft", {}).get("conservative")
    skip = draft is None or execution + draft >= remaining
    session.event(
        "preflight", remaining_s=remaining, execution_s=execution, draft_s=draft, skip_optional=skip
    )
    if skip:
        session.event("direct", reason="preserve execution and checks before optional planning")
    return skip


def share(remaining, operations):
    if remaining is None:
        return None
    if remaining <= 0:
        raise ValueError("Submission deadline expired")
    # Reserve a bounded share even for saving a small final result.
    return resources.allocate(
        remaining, [0] * max(1, operations), protected=resources.save_allowance(remaining)
    )[0]


def cutoff(session, req, role, worker, planning, *, queued=False):
    """Called after queueing. The current operation is included exactly once."""
    store = session.store
    rid = session.row["run_id"]
    if planning:
        seconds = session.remaining()
        if session.work:
            future = (
                ["read"] * session.work["readers"]
                + ["solve", "verify"] * session.work["parts"]
                + ["solve"]
                + ["verify"] * (int(not session.work["exact"]) + int(session.work["browser"]))
            )
        else:
            future = ["read"] * max(0, session.minimum - 2) + ["solve", "verify"][: session.minimum]
        balance = None if session.limit is None else session.limit - session.used
    else:
        run = store.get_run(rid)
        seconds = store.remaining_time(rid)
        graph = store.unfinished(rid)
        future = [op for key, (op, _) in graph.items() if key != role["attempt"]]
        balance = None if run["max_calls"] is None else run["max_calls"] - run["calls_made"]
    count = 1 + len(future)
    if seconds is None:
        budget = None
    else:
        history = samples(store, identity(worker, store.service_slots, session))
        current = role["kind"] if planning else graph.get(role["attempt"], (role["kind"], ()))[0]
        floors = [history.get(op, {}).get("conservative", 0) for op in [current, *future]]
        waiting = 0
        if queued and not planning:
            waiting = sum(
                a["status"] == "dispatched" and a["id"] != role["attempt"]
                for a in store.list_attempts(rid)
            )
        save = resources.save_allowance(seconds)
        if planning and session.work and store.service_slots > 1 and all(floors[1:]):
            profile = {k: v["conservative"] for k, v in history.items()}
            steps = resources.workload(**session.work, profile=dict(profile, save=0))
            hold = resources.schedule(steps, store.service_slots).finish
            budget = resources.allocate(seconds, [floors[0], hold], protected=save)[0]
        elif not planning and store.service_slots > 1 and all(floors) and role["attempt"] in graph:
            # Each tool continuation starts a new service interval. Only deduct
            # elapsed time on the actual transport still holding a slot.
            with store._lock:
                active = dict(store.active_sends)
            now = time.monotonic()
            steps = []
            for key, (op, deps) in graph.items():
                duration = history[op]["conservative"]
                if key in active:
                    start, end = active[key]
                    duration = max(0, min(start + duration, end) - now)
                steps.append(resources.Step(key, duration, deps))
            estimate = resources.schedule(steps, store.service_slots, seconds - save)
            if estimate.status != "fits":
                raise ValueError("Remaining parallel schedule: " + estimate.status)
            job = role["attempt"]
            budget = floors[0] + max(
                0, estimate.latest[job] - (0 if queued else estimate.intervals[job][1])
            ) / len(steps)
            if queued:
                budget += estimate.intervals[job][1]
        else:
            windows = resources.allocate(seconds, floors, protected=save)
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
