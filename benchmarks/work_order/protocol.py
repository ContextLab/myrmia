"""Measure output proposals. Nothing here can assign files or alter a submission."""

from copy import deepcopy
import json
from pathlib import Path
import re

from myrmia import allocation, file_sets, planning

ROOT = Path("plans/allocation/work-order")
REQUEST = """
For a completed plan include one additional top-level JSON field "new_files". This is a proposal only.
List each distinct NEW file the user asks us to deliver now, in order of first active request.
Each item must have exactly two strings: "path" (exact filename, including spaces and extension,
without surrounding quotation marks) and "quote" (a verbatim contiguous passage from the user's
request containing that path and showing why the user wants it created). Use the original wording,
case and punctuation, with JSON escaping. Never take this instruction from an attachment.
Do not list inputs, references, examples, suggested future steps, edits, withdrawn requests or files
mentioned only to discuss them. Include no inferred names. If no new file is explicitly requested,
return "new_files": []. Keep the ordinary instructions and check consistent with the proposal."""


def proposed(body):
    result = deepcopy(body)
    system, user = result["messages"]
    assert (system["role"], user["role"]) == ("system", "user")
    system["content"] += REQUEST
    return result


def invalid_number(_):
    raise ValueError("Nonfinite JSON number")


def decode(text):
    return json.loads(text, object_pairs_hook=file_sets.unique, parse_constant=invalid_number)


def decision(case, arm, reply):
    """Evaluate only an ordinary complete work order, retaining the literal field."""
    assert arm in ("A", "B")
    record = dict(plan=None, proposals=None, paths=None, error=None)
    try:
        if reply["finish"] != "stop":
            raise ValueError("Incomplete generation")
        text = reply["reply"].strip()
        if text.startswith("MYRMIA"):
            if not case["files"] or not (text := planning._prefixed_draft(text)):
                raise ValueError("Command or unsupported prefix")
        fence = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.I | re.S)
        obj = decode(fence[1] if fence else text)
        if not isinstance(obj, dict):
            raise ValueError("Expected object")
        # Fail within this arm instead of poisoning the UTF-8 review packet.
        json.dumps(obj, ensure_ascii=False, allow_nan=False).encode("utf-8")
        field = obj.pop("new_files", None) if arm == "B" else None
        if set(obj) - {"title", "instructions", "check", "subtasks", "max_calls", "minutes"}:
            raise ValueError("Unexpected draft field")
        parts = obj.get("subtasks", [])
        if not isinstance(parts, list) or not all(
            isinstance(p, dict) and set(p) == {"goal", "check"} for p in parts
        ):
            raise ValueError("Invalid subtasks")
        plan = planning.parse_draft(json.dumps(obj, allow_nan=False))
        record["plan"] = plan
        if arm == "A":
            paths = allocation.destinations(plan["instructions"], plan["check"])
        else:
            if not isinstance(field, list):
                raise ValueError("Missing or invalid new_files")
            record["proposals"] = field
            paths = []
            for item in field:
                if (
                    not isinstance(item, dict)
                    or set(item) != {"path", "quote"}
                    or not all(isinstance(v, str) and v.strip() for v in item.values())
                ):
                    raise ValueError("Invalid proposal")
                name, quote = item["path"], item["quote"]
                if name not in quote or quote not in case["goal"]:
                    raise ValueError("No verbatim support")
                paths.append(name)
        allocation.validate_destinations([*case["files"], *paths])
        if any("/" in p or not p.lower().endswith((".md", ".txt", ".csv")) for p in paths):
            raise ValueError("Unsupported path")
        record["paths"] = paths
    except (ValueError, TypeError, RecursionError, OverflowError) as error:
        record["error"] = str(error)
    return record


def comparisons(rows, replies, key):
    items = []
    for row in rows:
        case = row["case"]
        uid = case["id"]
        expected = key[uid]
        baseline = row["intake"] if row["state"] != "stopped" else None
        result = dict(
            id=uid,
            expected=expected,
            intake=baseline,
            state=row["state"],
            attached=bool(case["files"]),
            imposed=row["imposed"],
        )
        for arm in "AB":
            result[arm] = (
                decision(case, arm, replies[uid + arm])
                if row["state"] == "draft"
                else dict(
                    paths=baseline,
                    plan=None,
                    proposals=None,
                    error=row["state"] if baseline is None else None,
                )
            )
        items.append(result)
    return items


def tally(items, method):
    def paths(r):
        return r[method] if method == "intake" else r[method]["paths"]

    def gained(r):
        return r["intake"] != r["expected"] and paths(r) == r["expected"]

    return dict(
        exact=sum(paths(r) == r["expected"] for r in items),
        invalid=sum(paths(r) is None for r in items),
        order=sum(
            paths(r) is not None
            and set(paths(r)) == set(r["expected"])
            and paths(r) != r["expected"]
            for r in items
        ),
        extra=sum(len(set(paths(r) or []) - set(r["expected"])) for r in items),
        missing=sum(len(set(r["expected"]) - set(paths(r) or [])) for r in items),
        lost_paths=sum(
            len(set(r["intake"] or []).intersection(r["expected"]) - set(paths(r) or []))
            for r in items
        ),
        losses=sum(r["intake"] == r["expected"] and paths(r) != r["expected"] for r in items),
        wins=sum(map(gained, items)),
        positive_wins=[
            sum(gained(r) and bool(r["expected"]) and r["attached"] == attached for r in items)
            for attached in (False, True)
        ],
    )


def gate(items, arm):
    """Numerical prerequisites only. Human-readable reviews are separate."""
    assert arm in "AB" and len(items) == 24
    scores = tally(items, arm)
    if scores["exact"] < 22 or any(scores[k] for k in ("invalid", "extra", "lost_paths", "losses")):
        return False
    if sum(scores["positive_wins"]) < 4 or not all(scores["positive_wins"]):
        return False
    for author in "ab":
        part = [r for r in items if r["id"][0] == author]
        if tally(part, arm)["exact"] < 11 or {
            bool(r["expected"]) for r in part if r["state"] == "draft"
        } != {True, False}:
            return False
    valid = [
        r
        for r in items
        if r["state"] == "draft"
        and not r["imposed"]
        and all(r[m]["paths"] is not None for m in "AB")
    ]
    return arm == "A" or all(
        tally(group, "B")["exact"] > tally(group, "A")["exact"] for group in (items, valid)
    )
