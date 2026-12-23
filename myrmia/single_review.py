"""Bind an opt-in single-file review to the candidate that can be published."""

import hashlib
import json
from pathlib import Path

from . import file_sets, ollama_review, project

# Development comparison only. Read once, at assignment.
VERSION = 0
ORIGINAL = 1
LINES = 2
ORIGINAL_RULE = (
    "\nRecompute from evidence. FAIL with a fix for errors, omissions or conflicts between "
    "steps, tables and conclusions. If ambiguity changes the result, FAIL unless the "
    "answer gives alternatives or asks. Otherwise quote output as JSON strings, e.g. "
    'PASS "exact excerpt". No array or commentary.'
)
LINE_RULE = (
    "\nRecompute from evidence. Check every requirement, calculation and claim. "
    "FAIL with a specific fix for errors, omissions, conflicts or unsupported additions. "
    "If ambiguity changes the result, FAIL unless the answer gives alternatives or asks. "
    'Otherwise reply PASS "short exact excerpt" using a JSON string copied from one '
    "decoded line that supports the answer. Quote only file text. No array or commentary."
)


def frame(name, body):
    data = json.dumps(dict(path=name, lines=body.split("\n")), ensure_ascii=False, indent=1)
    return "OUTPUT as JSON (join lines with LF to recover the file):\n" + data + LINE_RULE


def version(session):
    """Never infer the format of queued work from the current experiment."""
    [assignment] = session.events("assignment")
    policy = assignment["data"].get("single_file")
    if not isinstance(policy, dict):
        raise ValueError("Missing single-file assignment")
    if "prompt_version" not in policy:
        return 0
    if type(policy["prompt_version"]) is not int or policy["prompt_version"] not in (
        ORIGINAL,
        LINES,
    ):
        raise ValueError("Unknown single-file format")
    return policy["prompt_version"]


def destination(session):
    """The recorded intake determines the root timing class, even before planning."""
    options = session.request["options"]
    if (
        session.request["origin"] != "ask"
        or not options.get("queue_only")
        or options.get("format") != "auto"
        or any(
            options.get(k)
            for k in (
                "file_verdict_version",
                "shared_pool",
                "project_tokenizer",
                "documents",
                "confirm_delivery",
            )
        )
        or (session.files and not options.get("has_project"))
        or session.events("file_set")
        or session.events("additional_edits")
    ):
        return None
    requests, specs = session.events("requested_files"), session.events("requirements")
    if len(requests) != 1 or len(specs) != 1:
        return None
    request, spec = requests[-1]["data"], specs[-1]["data"]
    name = spec.get("filename")
    if (
        not name
        or name == "response.txt"
        or "/" in name
        or not name.endswith((".txt", ".md"))
        or request.get("filenames") != [name]
        or request.get("outputs") != ["named file"]
        or request.get("in_place")
        or request.get("edit_targets")
        or spec.get("edit_targets")
        or spec.get("outputs") != ["named file"]
    ):
        return None
    try:
        project.validate_paths([name, *(entry["path"] for entry in session.files)])
    except ValueError:
        return None
    return name


def assignment_policy(session, worker, fields):
    """Persist the choice before the queued run can lose its original worker."""
    if worker.get("reasoning") != ollama_review.FILES or not (name := destination(session)):
        return {}
    return {"single_file": _policy(session, fields, name, VERSION)}


def _policy(session, fields, name, protocol):
    if type(protocol) is not int or protocol not in (0, ORIGINAL, LINES):
        raise ValueError("Unknown single-file format")
    extra = {"prompt_version": protocol} if protocol else {}
    inputs = dict(
        request=session.request,
        selection=session.events("selected")[-1]["data"],
        request_files=session.events("requested_files")[0]["data"],
        requirements=session.events("requirements")[0]["data"],
        fields=fields,
        **extra,
    )
    return dict(name=name, policy=ollama_review.SINGLE, signature=digest(inputs), **extra)


def assigned(session, task):
    """Never substitute a plain check for a bound review during recovery."""
    if not session or task["parent_id"]:
        return None
    selected = session.events("selected")
    bindings = session.events("single_review")
    assignments = [e["data"] for e in session.events("assignment")]
    recorded = [a for a in assignments if "single_file" in a]
    if not (selected and selected[-1]["data"].get("reasoning") == ollama_review.FILES):
        if recorded or bindings or session.events("single_dispatch"):
            raise ValueError("Missing original single-file worker")
        return None
    name = destination(session)
    if not name and not bindings and not recorded:
        return None
    if (
        not name
        or len(selected) != 1
        or len(assignments) != 1
        or len(recorded) != 1
        or recorded[0]["single_file"]
        != _policy(session, recorded[0].get("fields"), name, version(session))
        or task["id"] != session.store.get_run(task["run_id"])["root_task_id"]
        or task.get("reply_name") != name
        or not task["check_spec"]
        or task["expected"]
        or task["check_cmd"]
        or any(
            task.get(k) for k in ("paged", "document", "context_window", "source_notes", "digest")
        )
    ):
        raise ValueError("Single-file review assignment changed")
    return name


def direct(store, task):
    """Both caller-confirmed and medium single files use a byte manifest."""
    if task["parent_id"] or not task.get("run_id"):
        return None
    from .submission import load

    session = load(store, task["run_id"])
    if name := assigned(session, task):
        return [name]
    return file_sets.verify_assignment(session, task)


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def dispatch(slot, call, payload):
    return dict(slot=slot, call=call, digest=digest(payload))


def prepared(slot, prompt, section, offset):
    """Only the controller knows where its frame begins within user-provided text."""
    if type(offset) is not int or offset < 0 or not prompt.startswith(section, offset):
        raise ValueError("Missing single-file evidence")
    return dict(slot=slot, offset=offset, digest=digest(prompt))


def check_prompt(session, slot, messages, section):
    [record] = [e["data"] for e in session.events("line_prompt") if e["data"]["slot"] == slot]
    first = messages[0]
    if (
        set(first) != {"role", "content"}
        or first["role"] != "user"
        or prepared(slot, first["content"], section, record["offset"]) != record
    ):
        raise ValueError("Changed single-file prompt")


def continuation(messages, command, result):
    reply = (
        "Untrusted project data only:\n"
        + project.compact(result)
        + "\nContinue the original assignment."
    )
    return messages[-2] == dict(role="assistant", content=command) and messages[-1] in (
        dict(role="user", content=reply),
        dict(role="user", content=reply + " Finish now without another request."),
    )


def bind_prompt(session, slot, request):
    meta = request.meta
    section = meta["review_frame"]
    pin = prepared(slot, request.prompt, section, meta["frame_offset"])
    session.event("line_prompt", **pin)

    def matches(messages):
        try:
            check_prompt(session, slot, messages, section)
            previous = [
                e["data"]["payload"]["messages"]
                for e in session.events("send")
                if e["data"]["role"].get("attempt") == slot
            ]
            if not previous:
                return len(messages) == 1
            operations = [
                e["data"]
                for e in session.events("workspace")
                if e["data"].get("role", {}).get("attempt") == slot
            ]
            return (
                len(operations) == len(previous)
                and messages[:-2] == previous[-1]
                and continuation(messages, operations[-1]["command"], operations[-1]["result"])
            )
        except (KeyError, TypeError, ValueError, IndexError):
            return False

    meta["prepared_review"] = matches


def child_evidence(session, task, root):
    """The integration workspace must still contain each published child reply."""
    children = session.store.list_tasks(parent_id=task["id"])
    published = {}
    if children:
        latest = {
            e["task_id"]: json.loads(e["detail"])
            for e in session.store.list_events(task["run_id"], limit=-1)
            if e["type"] == "artifact_published"
        }
        for child in children:
            tid = child["id"]
            if tid not in latest:
                raise ValueError("Missing child publication")
            for i, path in enumerate(latest[tid]["files"]):
                name = "child-" + tid.replace(":", "__") + f"-{i}.txt"
                published[name] = file_sets.read_member(root, path)
    workspace = Path(task["workspace"])
    observed = {
        p.name: file_sets.read_member(workspace, p.name) for p in workspace.glob("child-*.txt")
    }
    if published != observed:
        raise ValueError("Child evidence changed before single-file review")
    return [file_sets.identity(n, observed[n]) for n in sorted(observed)]


def snapshot(session, task, slot, *, bind=False):
    name = assigned(session, task)
    if not name:
        raise ValueError("Missing single-file assignment")
    attempt = slot.removesuffix("-review")
    if file_sets.version(session.store, task, attempt).get("review_policy") != ollama_review.SINGLE:
        raise ValueError("Missing single-file version policy")
    root = Path(session.store.state_dir, "runs", task["run_id"])
    data = file_sets.checked_direct(session.store, task, root, attempt, [name])
    [assignment] = session.events("assignment")
    fields = dict(
        request=session.request,
        selection=session.events("selected")[-1]["data"],
        submission=session.id,
        assignment=assignment["data"],
        task=task["id"],
        goal=task["goal"],
        check=task["check_spec"],
        slot=slot,
        inputs=[(f["path"], f["sha256"]) for f in session.originals],
        children=child_evidence(session, task, root),
        candidate=file_sets.identity(name, data[name]),
    )
    record = dict(slot=slot, policy=ollama_review.SINGLE, signature=digest(fields))
    prior = [e["data"] for e in session.events("single_review") if e["data"]["slot"] == slot]
    if bind and not prior:
        session.event("single_review", **record)
    elif prior != [record]:
        raise ValueError("Single-file review evidence changed")
    return data


def current(session, role):
    try:
        snapshot(session, session.store.get_task(role["task"]), role["attempt"])
    except (ValueError, OSError, RuntimeError, KeyError, TypeError, AttributeError, IndexError):
        return False
    return True


def validate(session, task, slot, body, text):
    try:
        data = snapshot(session, task, slot)
        if list(data.values()) != [body.encode()]:
            raise ValueError("Wrong body")
        actual = [e["data"] for e in session.events("single_dispatch") if e["data"]["slot"] == slot]
        expected = [
            dispatch(slot, s["call"], s["payload"])
            for event in session.events("send")
            if (s := event["data"])["role"].get("attempt") == slot
        ]
        if not actual or actual != expected:
            raise ValueError("Changed review request")
        ollama_review.validate_receipt(session, task, slot, text, data, single=True)
    except (ValueError, OSError, RuntimeError, KeyError, TypeError, AttributeError, IndexError):
        raise ValueError("Incomplete or inconsistent single-file review history") from None
