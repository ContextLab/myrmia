"""Identify export checks without executing code from a candidate page."""

import re


def page_criteria(store, task):
    """Use the original goal and accepted criteria, excluding generated scaffolding."""
    from .submission import load

    session = load(store, task["run_id"]) if store else None
    check = task.get("check_spec") or ""
    if not session:
        return check
    fields = [session.request["goal"], session.request["options"].get("instructions"), check]
    fields.extend(
        n["note"] for n in store.list_guidance(task["run_id"]) if n["task_id"] in (None, task["id"])
    )
    return "\n\n".join(dict.fromkeys(field.strip() for field in fields if field and field.strip()))


# Source hints can include unused helpers. Let a tester explain those explicitly.
_DOWNLOAD = re.compile(
    r"""(?:\bdownload\s*=|\bsetAttribute\s*\(\s*['"]download['"]\s*,|\bsuggestedName\s*:)"""
    r"""\s*(['"`])([^\r\n/'"`\\]{1,240}\.\w{1,12})\1""",
    re.I,
)


# Only require concrete filenames explicitly tied to an export. Input filenames
# elsewhere in the rubric, examples of invalid names and helper strings in the
# source must not become mandatory outputs.
_EXPORT_REQUEST = re.compile(
    r"""\b(?:(?:download|export)(?:ed|s)?|save[ds]?)\s+"""
    r"""(?:(?:the |a )?(?:file|data|results?|report|mix|audio|wav)\s+)?"""
    r"""(?:(?:is |as |named |called |to |saved |must be |should be ){1,3})?"""
    r"""(?:["'`“‘]([^"'“”‘’`\r\n/\\]{1,240}\.(?:json|csv|txt|png|md|svg|html|wav))["'`”’]"""
    r"""|([\w.-]+\.(?:json|csv|txt|png|md|svg|html|wav))\b)""",
    re.I,
)


def required_exports(rubric):
    """Extract requested output names independently of the candidate's own hints."""
    if not rubric:
        return []
    names = []
    for match in _EXPORT_REQUEST.finditer(rubric):
        if re.search(
            r"\b(?:not|never|don['’]t)\s+$",
            rubric[max(0, match.start() - 24) : match.start()],
            re.I,
        ):
            continue
        name = match[1] or match[2]
        if name.lower().endswith(".html") and match[0].lower().startswith("save"):
            from .allocation import _requirements

            # A primary page filename is not an interaction with the page.
            if name in _requirements(rubric, [])[0]:
                continue
        names.append(name)
    return list(dict.fromkeys(names))


def export_names(source, rubric=""):
    hints = [m[2] for m in _DOWNLOAD.finditer(source) if "${" not in m[2]]
    return list(dict.fromkeys(required_exports(rubric) + hints))


def export_evidence(names, observations, passing, required=()):
    """Require one outcome per hint on pass. Allow partial and failed observations."""
    if not isinstance(observations, list) or len(observations) > len(names):
        raise ValueError("Unexpected export evidence")
    remaining = set(names)
    lines = []
    for item in observations:
        if not isinstance(item, dict) or item.get("expected") not in remaining:
            raise ValueError("Check the export list for this version")
        expected = item["expected"]
        remaining.remove(expected)
        reason = item.get("unavailable", "")
        actual, size = item.get("name"), item.get("size")
        if reason and not actual:
            if passing and expected in required:
                raise ValueError(f"Verify the required download {expected} before publishing")
            if not isinstance(reason, str) or not 0 < len(reason.strip()) <= 400:
                raise ValueError("Explain why the export is unreachable in up to 400 characters")
            lines.append(f"{expected} · no exposed control · {reason.strip()}")
            continue
        if (
            not isinstance(actual, str)
            or not 0 < len(actual) <= 255
            or type(size) is not int
            or size < 0
        ):
            raise ValueError(f"Select the original download for {expected}")
        reopened = item.get("reopened") is True
        if passing:
            if actual != expected:
                raise ValueError(
                    f"Expected {expected}, found {actual}. Save an observation and test a "
                    "known download in the same browser to check for browser renaming."
                )
            if not size or not reopened:
                raise ValueError(
                    f"Verify {expected} is nonempty and reopens with the expected content"
                )
        status = "reopened and checked" if reopened else "contents unverified"
        lines.append(f"Expected {expected} · saved {actual} · {size} bytes · {status}")
    if passing and remaining:
        raise ValueError("Check every detected export before publishing")
    return "".join("\n" + line for line in lines)
