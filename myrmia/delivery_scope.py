"""Withhold automatic file assignments when the caller defers or discusses them."""

import re

from . import resources

VERSION = 0

# Keep the condition together with the governed action, even across a comma.
# Do not apply control language inside a requested literal to the outer command.
_QUOTES = re.compile(r"""(?<!\w)(["'`])(.+?)\1(?!\w)""", re.S)
_ACTION = re.compile(
    r"\b(?:sav(?:e|ing)|writ(?:e|ing)|creat(?:e|ing)|produce|generate|make|build|export|"
    r"deliver|send|publish|output|patch|files?|give|include|provide|return|supply)\b",
    re.I,
)
_CONSENT = (
    r"(?:approv\w*|ok(?:ay)?|sign[ -]?off|go[ -]?ahead|permission|consent|"
    r"authori[sz]\w*|confirm\w*|agree|green light|say yes)"
)
_DEPENDS = re.compile(
    rf"\b(?:if|when|once|until|unless|after|before|pending|only (?:on|with)|subject to)\b.{{0,90}}?\b{_CONSENT}\b"
    rf"|\b(?:wait|ask|check with|get|need|require|obtain|request|seek)\b.{{0,52}}?\b{_CONSENT}\b"
    rf"|\b{_CONSENT}\b (?:is )?(?:required|first|before|needed|pending)"
    r"|\b(?:ask|check with) me (?:first|before)\b",
    re.I,
)
_CANCEL = re.compile(
    r"\b(?:scratch that|never mind|nevermind|cancel (?:that|the file)|(?:i|we) changed (?:my|our) mind|ignore (?:that|the previous)|"
    r"hold (?:off|on)|on second thought|forget (?:that|the file)|not yet|no files?\b|"
    r"(?:do not|don't|never) (?:actually |yet )?(?:create|save|write|make|generate|send|publish|deliver|give|produce|return|supply|provide|export|build)\b|"
    r"(?:wait|pause) (?:before|to|for (?:me|my|the go))|"
    r"(?:only|just) (?:reply|answer|respond|paste|show me) (?:here|in chat|the text)|"
    r"(?:in )?chat only|only in chat|(?:reply|answer|respond) (?:here|in chat) instead)\b",
    re.I,
)
_MENTION = re.compile(
    r"\b(?:would it|should (?:i|we)|could (?:i|we)|can (?:i|we)|told me to|used to|"
    r"(?:example|sample) (?:of|from|instruction)|(?:that|which) mentions?|"
    r"(?:discuss|explain|review|rewrite|rephrase|edit|check|translate) (?:this |the )?"
    r"(?:line|instruction|example|command|wording|grammar))\b",
    re.I,
)
_PRESENT = re.compile(
    r"\b(?:how|which|what|why|say|tell me|let me know|suggest|"
    r"summari[zs]e|translate|explain|rephrase|review|discuss|describe|show me|answer|reply|respond|"
    r"give me|report conflicts|check the grammar|paste|show|list|compare|calculate|write a draft|propose)\b|^(?:is|are|do(?! not|n't)|does|can|will|should|(?:please |just )?draft)\b",
    re.I,
)
_LATER = re.compile(
    r"(?:^(?:later|eventually|someday|in the future|tomorrow)\b|\b(?:later|eventually|someday|in the future|tomorrow)$|\b(?:will|can|may|might|\w+'ll)\b.*\b(?:later|eventually|someday|tomorrow)\b)",
    re.I,
)


def _parts(field, names):
    # Normalize punctuation only in this private classification view.
    text = field.translate(str.maketrans("“”‘’", "\"\"''"))

    def mask(m):
        inner = m[2]
        if inner in names:
            return " scope-target.txt "
        if _ACTION.search(inner) and (
            re.search(resources.FILE_TOKEN, inner, re.I)
            or any(n in inner for n in names)
            or resources.page_request(inner)
            or re.search(r"(?i)\b(?:patch|diff)\b", inner)
        ):
            return " [quoted direction] "
        return " [literal] "

    text = " ".join(_QUOTES.sub(mask, text).split())
    # Split only at a new instruction, retaining a leading condition with
    # its verb. A withdrawal may refer back across a sentence boundary.
    for clause in re.split(
        r"(?i)(?:[.!;?]+(?=\s|$)|,?\s+(?:and|but|then)\s+|,\s+"
        r"(?=(?:for now|in the meantime|instead|right now|meanwhile)))\s*",
        text,
    ):
        # A second imperative after an existing output starts another
        # obligation. Keep a leading condition with its first imperative.
        from .allocation import _requirements

        head, sep, rest = clause.partition(", ")
        while sep and any(_requirements(head, [])) and _ACTION.match(resources.lead(rest)):
            yield head
            head, sep, rest = rest.partition(", ")
        yield head + sep + rest


def _scope(part, names, required, page):
    # Reuse the controller's existing vocabulary for *current* obligations,
    # including a separate deliverable without a filename.
    from .allocation import _requirements

    found, items = _requirements(part, [])
    output = bool(found or items or resources.page_request(part))
    writing = _ACTION.search(part)
    if (
        names
        and not required
        and not page
        and re.match(
            r"(?i)^(?:do not|don't|never) (?:create|write|make|save|produce|deliver|give|provide|return|supply|send|publish|generate|export|build) ",
            part.strip(),
        )
        and "scope-target.txt" not in part
        and not any(n.casefold() in part.casefold() for n in names)
        and re.search(resources.FILE_TOKEN, part, re.I)
    ):
        return None, False
    # Words describing the contents of an active writing direction are data.
    direction = re.split(
        r"(?i)\b(?:with instructions (?:on|for)|explaining how|that (?:says|reads)|containing the words)\b",
        part,
        maxsplit=1,
    )[0]
    if _CANCEL.search(direction):
        distinct = bool(
            names
            and (
                resources.SINGLE_PAGE.search(part)
                or re.search(r"(?i)\b(?:patch|diff|workbook|pdf|zip)\b", part)
            )
            and not any(n in part for n in names)
        )
        return "withdrawal or answer-only instruction", distinct
    if _DEPENDS.search(direction):
        return "permission required before delivery", output
    if "[quoted direction]" in part or (writing and _MENTION.search(part)):
        return "instruction quoted or discussed", True
    if writing and (
        _LATER.search(direction)
        or re.search(
            r"(?i)\b(?:may|might|could|will|would|\w+'ll) (?:ask|want|need) (?:you )?to\b",
            direction,
        )
    ):
        return "future action", True
    return None, output


def assess(fields, names, required, *, page=False, instructions=None, workspace=False):
    """Return no change, a reviewed answer, or a stop. Never add a target."""
    # Compare reserved internal paths even when another file was selected.
    # Negative clauses are deliberately absent from the lexical target set.
    reserved = [
        n
        for n in ("response.txt", "summary.txt")
        if any(
            re.search(r"(?<![\w./-])" + re.escape(n) + r"(?![\w/-]|\.\w)", f, re.I) for f in fields
        )
    ]
    if not names and not required and not page:
        # A board job without a reply name can still get a generic writer.
        if not reserved and (
            not workspace
            or not any(
                re.search(resources.FILE_TOKEN, f, re.I)
                or re.search(r"(?i)\b(?:files?|page|patch|chat only)\b", f)
                for f in fields
            )
        ):
            return None
    reason = None
    current = conditional = present = False
    for index, field in enumerate(fields):
        for part in _parts(field, names):
            why, output = _scope(part, names, required, page)
            if why:
                reason = why
                conditional |= output
            else:
                current |= output
            # A review criterion or a noun inside the future command
            # cannot create an immediate task.
            if (
                (index == 0 or field == instructions)
                and (not output or why == "instruction quoted or discussed")
                and _PRESENT.search(
                    re.sub(
                        r"(?i)^(?:please )?(?:do not|don't|never|hold off|wait)\b[^,]*", "", part
                    )
                )
            ):
                present = True
    if not reason:
        return None
    conflict = (
        "project change" in required
        or "response.txt" in reserved
        or any(n.casefold() == "response.txt" for n in names)
        or current
        and (conditional or len(names) > 1 or bool(required) or page)
        or not present
    )
    names = [*names, *(n for n in reserved if n not in {s.casefold() for s in names})]
    return dict(version=1, filenames=names, reason=reason, action="stop" if conflict else "answer")


def held(session):
    return bool(
        session and session.request["options"].get("delivery_scope") and session.events("withheld")
    )


def check_handoff(session, *fields):
    """Do not delegate a withheld destination through a later plan or check."""
    if not held(session):
        return
    decision = session.events("withheld")[-1]["data"]
    for text in fields:
        if not text or text == session.request["goal"]:
            continue
        if any(
            n.casefold() in text.casefold() for n in decision["filenames"]
        ) or resources.page_request(text):
            raise ValueError("The assignment mentions a withheld destination")


def check_plan(session, plan):
    if not held(session):
        return
    nodes = [(plan or {}).get("root", {}), *(plan or {}).get("tasks", [])]
    withheld = session.events("withheld")[-1]["data"]
    if any(n.get("document") for n in nodes) and any(
        name.casefold() == "summary.txt" for name in withheld["filenames"]
    ):
        raise ValueError("Withheld name conflicts with an internal document summary")
    if any(
        n.get("reply_name") != "response.txt" or n.get("expected")
        for n in nodes
        if not n.get("document")
    ) or any(
        session.events(k) for k in ("file_set", "requested_files", "write_required", "route_bound")
    ):
        raise ValueError("File assignment conflicts with withheld delivery")
