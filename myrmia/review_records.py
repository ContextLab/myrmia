"""Read one complete initial approval into the existing evidence records."""

import json
import re


def approval(text, *, scoped, disputed, cases, schedules=False):
    """Only change the framing. All fields still go through the normal checks."""
    raw = (text or "").strip()
    if not re.match(r"^PASS (?:BASIS|CASES|EXCEPTION)\b", raw):
        return text, None
    problem = (
        "Invalid initial approval. Supply one complete PASS record with the required evidence."
    )
    if len(raw.splitlines()) != 1:
        return None, problem
    decoder = json.JSONDecoder()
    rest = raw[5:]
    lines = []

    def quoted(array=False):
        nonlocal rest
        if not rest.startswith('"') and not (array and rest.startswith("[")):
            raise ValueError
        _, end = decoder.raw_decode(rest)
        value = rest[:end]
        rest = rest[end:]
        return value

    def space():
        nonlocal rest
        if not rest.startswith(" "):
            raise ValueError
        rest = rest.lstrip(" ")

    def pair(allowed):
        nonlocal rest
        name, _, rest = rest.partition(" ")
        if name not in allowed:
            raise ValueError
        first = quoted(schedules and name == "EXCEPTION")
        space()
        second = quoted()
        space()
        lines.append(f"{name} {first} {second}")

    try:
        if disputed:
            pair({"EXCEPTION"})
        if scoped:
            pair({"BASIS", "CASES"} if cases else {"BASIS"})
        lines.append("PASS " + quoted())
    except (ValueError, RecursionError):
        return None, problem
    if rest:
        return None, problem
    return "\n".join(lines), None
