"""Candidate reply format for offline assessment. This never performs an action."""

from copy import deepcopy
import json
from myrmia import project, shared_pool
from benchmarks.work_order import protocol

TEXT = {"type": "string"}
NUMBER = {"type": "integer", "minimum": 0}


def obj(**fields):
    return dict(type="object", properties=fields, required=list(fields), additionalProperties=False)


def array(item):
    return dict(type="array", items=item)


PLAN = obj(
    title=TEXT,
    instructions=TEXT,
    check=TEXT,
    subtasks=array(obj(goal=TEXT, check=TEXT)),
    new_files=array(obj(path=TEXT, quote=TEXT)),
)
FILES = [
    obj(list=NUMBER, prefix=TEXT),
    obj(read=NUMBER, offset=NUMBER),
    obj(read=NUMBER, offset=NUMBER, find=TEXT),
    obj(outline=NUMBER),
    obj(outline=NUMBER, start=NUMBER, end=NUMBER),
]
NOTES = [obj(note=TEXT), obj(notes=NUMBER)]


def schema(files, *, notes=True, final=False):
    choices = [PLAN]
    if not final:
        if files:
            choices.extend(FILES)
        if notes:
            choices.extend(NOTES)
    return deepcopy(obj(action={"anyOf": choices}))


def conforms(value, spec):
    """Check the restricted vocabulary above, requiring actual integer counters."""
    if "anyOf" in spec:
        return any(conforms(value, s) for s in spec["anyOf"])
    if spec["type"] == "object":
        fields = spec["properties"]
        return (
            isinstance(value, dict)
            and value.keys() == fields.keys()
            and all(conforms(value[k], s) for k, s in fields.items())
        )
    if spec["type"] == "array":
        return isinstance(value, list) and all(conforms(x, spec["items"]) for x in value)
    if spec["type"] == "integer":
        return type(value) is int and value >= spec["minimum"]
    if spec["type"] == "string":
        return isinstance(value, str)
    raise ValueError("Unknown schema type")


def _partial_fields(text, *, root=True):
    """Read complete leading fields of a broken root or action for review only."""
    fields = {}
    decoder = json.JSONDecoder(
        object_pairs_hook=shared_pool.unique, parse_constant=protocol.invalid_number
    )
    remaining = text[1:].lstrip()
    try:
        while remaining:
            key, n = decoder.raw_decode(remaining)
            rest = remaining[n:].lstrip()
            if not isinstance(key, str) or not rest.startswith(":"):
                break
            if key != "new_files" and key in fields:
                fields.pop(key)
                break
            rest = rest[1:].lstrip()
            if root and key == "action" and rest.startswith("{"):
                return _partial_fields(rest, root=False)
            if key == "new_files":
                # Skip only the proposal value. The second review gets the raw
                # malformed reply even when the proposal preceded the plan.
                _, n = json.JSONDecoder().raw_decode(rest)
            else:
                fields[key], n = decoder.raw_decode(rest)
            remaining = rest[n:].lstrip()
            if not remaining.startswith(","):
                break
            remaining = remaining[1:].lstrip()
    except (ValueError, RecursionError, OverflowError):
        pass
    return fields


def review_only(text):
    """Find a single readable draft for blinded audit, never for acceptance."""
    decoder = json.JSONDecoder(
        object_pairs_hook=shared_pool.unique, parse_constant=protocol.invalid_number
    )
    matches = []
    start = 0
    while (start := text.find("{", start)) >= 0:
        raw = None
        try:
            entry, start = decoder.raw_decode(text, start)
            outer = entry.get("action")
            containers = [entry]
            if isinstance(outer, dict):
                containers.append(outer)
            candidates = containers + [
                c["plan"] for c in containers if isinstance(c.get("plan"), dict)
            ]
            drafts = [c for c in candidates if "instructions" in c or "check" in c]
            if len(drafts) > 1:
                return None, None
            if not drafts:
                continue
            action = drafts[0]
        except (ValueError, RecursionError, OverflowError):
            # Never restart inside a draft and mistake a nested subtask for a plan.
            raw = text[start:]
            action = _partial_fields(raw)
            start = len(text)
        if not isinstance(action, dict) or not any(k in action for k in ("instructions", "check")):
            continue

        def visible(value):
            if isinstance(value, str):
                return value.encode(errors="backslashreplace").decode()
            return None

        fields = {k: visible(action.get(k)) for k in ("title", "instructions", "check")}
        parts = action.get("subtasks")
        fields["subtasks"] = (
            [
                {k: visible(part.get(k)) for k in ("goal", "check")}
                if isinstance(part, dict)
                else None
                for part in parts
            ]
            if isinstance(parts, list)
            else None
        )
        proposals = action.get("new_files")
        if raw is not None:
            proposals = {"invalid_raw": raw}
        elif isinstance(outer, dict) and action is not outer and "new_files" in outer:
            proposals = {"inside": proposals, "outside": outer["new_files"]}
        elif action is not entry and "new_files" in entry:
            proposals = {"inside": proposals, "outside": entry["new_files"]}
        try:
            json.dumps(proposals, ensure_ascii=False, allow_nan=False).encode()
        except (ValueError, RecursionError):
            proposals = {"invalid_raw": json.dumps(proposals)}
        matches.append((fields, proposals))
    return matches[0] if len(matches) == 1 else (None, None)


def evaluate(reply, spec, case):
    """Keep malformed proposals visible for review without accepting their actions."""
    plan, proposals = review_only(reply["reply"])
    result = dict(
        shape=False, accepted=False, action=None, plan=plan, raw_proposals=proposals, error=None
    )
    try:
        if reply["finish"] != "stop":
            raise ValueError("Incomplete generation")
        entry = protocol.decode(reply["reply"])
        json.dumps(entry, ensure_ascii=False, allow_nan=False).encode()
        result["shape"] = conforms(entry, spec)
        action = entry.get("action") if isinstance(entry, dict) else None
        result["action"] = action
        if not result["shape"]:
            raise ValueError("Expected one complete action in the offered format")
        if "title" in action:
            grade = protocol.decision(case, "B", dict(reply=json.dumps(action), finish="stop"))
            if grade["error"] is not None:
                raise ValueError(grade["error"])
        else:
            shared_pool.parse(json.dumps(action))
            sizes = [len(body.encode()) for body in case["files"].values()]
            if "list" in action and action["list"] > len(sizes):
                raise ValueError("Invalid listing")
            if "read" in action or "outline" in action:
                idx = action.get("read", action.get("outline"))
                if idx >= len(sizes):
                    raise ValueError("Unknown file id")
                if action.get("offset", 0) > sizes[idx] or action.get("end", 0) > sizes[idx]:
                    raise ValueError("Outside file")
            if "note" in action:
                project.valid_note(action["note"])
            if "find" in action and not action["find"]:
                raise ValueError("Empty search")
            if "end" in action and action["end"] <= action["start"]:
                raise ValueError("Invalid range")
        result["accepted"] = True
    except (ValueError, TypeError, OverflowError, RecursionError) as exc:
        result["error"] = str(exc)
    return result


TEXT_HEAD = (
    "Return only a JSON object with title, instructions, check (all strings) and subtasks (array)."
)
PLAN_HEAD = (
    "Inside action, a plan has title, instructions, check (all strings) and subtasks (array)."
)
NOTES_HELP = project.NOTES.replace("MYRMIA {", "{").replace(
    "Reply only with that command or finish the assignment.",
    "Choose one operation or the plan.",
)
INLINE = "Before the final JSON plan you may share a note. " + project.NOTES
ATTACHED = "To inspect a source or share a note, return only a MYRMIA command as described below. Otherwise return only this JSON structure:"
GUIDE = project.HELP.replace(
    "reply ONLY with MYRMIA then one JSON object.", "return one operation inside action."
).replace("MYRMIA {", "{")
FIELD = protocol.REQUEST.replace("top-level JSON field", "JSON field inside the plan")
WRAP = '\nReply only with {"action": OBJECT}. OBJECT is either the complete plan or ONE offered operation. No prefix or other text.'


def paired(row):
    """Change only exact instruction segments of captured requests and verify restoration."""
    case = row["case"]
    body = deepcopy(row["first"])
    system, user = body["messages"]
    assert [system["role"], user["role"]] == ["system", "user"]
    files = bool(case["files"])
    if files:
        old, new = (
            ATTACHED,
            "To inspect a source or share a note use one operation described below. Otherwise use this plan structure:",
        )
        start = case["goal"] + "\n\n"
        assert user["content"].startswith(start + project.HELP + "\n")
        tail = user["content"][len(start + project.HELP) :]
        user["content"] = start + GUIDE + tail
    else:
        old, new = (
            INLINE,
            "Before the final JSON plan you may share a note. " + NOTES_HELP,
        )
        assert system["content"].count(TEXT_HEAD) == 1
        system["content"] = system["content"].replace(TEXT_HEAD, PLAN_HEAD)
        assert user["content"] == case["goal"]
    assert system["content"].count(old) == 1
    system["content"] = system["content"].replace(old, new) + FIELD + WRAP
    restored = deepcopy(body)
    sys, msg = restored["messages"]
    sys["content"] = sys["content"].removesuffix(FIELD + WRAP).replace(new, old)
    if files:
        msg["content"] = start + project.HELP + msg["content"][len(start + GUIDE) :]
    else:
        sys["content"] = sys["content"].replace(PLAN_HEAD, TEXT_HEAD)
    assert restored == row["first"]
    return pair(body, files)


def pair(body, files):
    fmt = dict(
        type="json_schema",
        json_schema=dict(name="planner_action", strict=True, schema=schema(files)),
    )
    return dict(P=body, S=dict(body, response_format=fmt))
