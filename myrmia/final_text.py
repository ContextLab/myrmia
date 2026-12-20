"""Additional delivery rules for a new linked final text review."""

import re

# A small positive grammar for a whole response. A cap on a section, a quoted
# example or a second deliverable is for the model to interpret.
_CAP = re.compile(
    r"(?:please )?(?:use (?:both|the) attachments to )?write (?:an? |one )"
    r"(?:(?:short|brief|concise|board|staff|newsletter|public|news|weekly|monthly|project) ){0,2}"
    r"(?:summary|update|paragraph|notice|abstract|brief|announcement|message|report) "
    r"(?:(?:on|about) (?:(?!and |or |with |in |plus |including |excluding |per |each |every )[a-z-]+ ){1,8})?"
    r"in (?:at most (?P<max>[1-9][0-9]{0,4}) words|(?P<count>[1-9][0-9]{0,4}) words or fewer)"
    r"[.!]?(?:\s+(?P<details>(?:include|tell|mention|explain|cover) [^.?!\n]+[.!]?))?",
    re.I,
)
_AMBIGUOUS = re.compile(
    r"\b(?:words?|limits?|instead|except|excluding|outside|additional|separately|separate|versions?|every|variants?|outputs?|copies|"
    r"exclude\w*|count|counted|counting|citations?|append|then|plus|afterwards|also|another|add|ignore|write|per|sections?|"
    r"paragraphs?|headings?|titles?|footnotes?|appendix|references?|captions?|parts?|"
    r"if|unless|without|not|exempt|cap|budget|length|override|exceed\w*|longer|beyond|"
    r"maximum|more than|after|before|followed|preface|supplement|second|extra)\b",
    re.I,
)


# A second deliverable can have a separate allowance. Version 1 shipped in
# the pilot archive, so continue reading it with its original grammar.
_MULTIPLE = re.compile(
    r"\b(?:disregard|waive|waiver|each|apiece|both|in addition|as well|one for|translations?|translate|"
    r"summar(?:y|ies)|updates?|notices?|abstracts?|briefs?|announcements?|messages?|"
    r"reports?|tables?|lists?|charts?|diagrams?|files?|attachments?|appendices)\b",
    re.I,
)


def policy(sources, *, version=2):
    """Store what was recognized at dispatch. Never infer a cap from a plan."""
    result = {"version": version}
    if len(sources) == 1 and sources[0][0] == "goal":
        match = _CAP.fullmatch(sources[0][1].strip())
        if match:
            details = match["details"] or ""
            if not _AMBIGUOUS.search(details) and (version == 1 or not _MULTIPLE.search(details)):
                result["max_words"] = int(match["max"] or match["count"])
    return result


def sections(sources, body):
    """Place the checked text next to its quote instructions without parsing user data."""
    return f"{sources}\nCURRENT ANSWER:\n{body}\nEND ANSWER"


def instruction(policy, *, checking, scoped, repair):
    if checking:
        text = (
            "\nRecompute headline, steps, constraints and each alternative. Check dependent values against shared totals per group using source units. "
            "Can rival readings change the required result? No default guesses. "
            + ("" if scoped else "Respect explicit rules and permission to assume. ")
            + "Only allow viable readings. Neither custom nor silence settles a choice. Conflicting sources do not authorize both. "
            "Unsupported choice even with alternatives? FAIL ASSUMPTION with missing rule, outcomes "
            "and other errors. Other faults? FAIL with fix. Stop on failure."
        )
        if repair and not scoped:
            text += " Compare earlier drafts if present. Mark corrections FIXED."
        text += "\nFor answer quotes copy one continuous short excerpt from CURRENT ANSWER only. Keep Markdown. One line per record. Escape newlines as \\n in JSON."
        if not scoped and not repair:
            text += ' PASS "exact excerpt" (JSON string). Stop at closing quote. No wrappers, objects or commentary.'
    else:
        text = (
            "\nUse supplied rules and files first. Never invent exceptions. Label assumptions. "
            "Check each alternative and constraint. Align headline and steps. Recompute dependent values from shared totals per group using source units. "
            "When allowed, flag uncertainty in a draft or give labeled cases without favoring one. "
            "Only if asked to consult the user or a missing decision blocks a compliant answer, "
            'reply only MYRMIA {"question":"one precise question"}.'
        )
    if cap := policy.get("max_words"):
        text += f"\nWhole response limit: {cap} whitespace-separated words including headings."
    return text


def compact_review(policy, repair):
    """Keep the mandatory rules when a full review would crowd out evidence."""
    text = (
        "\nCheck headline, steps, units, constraints and each alternative. Check dependent values against shared totals per group. Respect rules and permissions. "
        "Unsupported choice even with alternatives? FAIL ASSUMPTION with missing rule, outcomes and errors. "
    )
    if repair:
        text += "Compare earlier drafts. Keep Markdown. Exact quotes. One line per record."
    else:
        text += (
            'FAIL with fix or PASS "exact excerpt" (JSON string) from CURRENT ANSWER only. '
            "Keep Markdown. One line per record. End at quote."
        )
    if cap := policy.get("max_words"):
        text += f"\nWhole response limit: {cap} whitespace-separated words including headings."
    return text


def enforce(policy, body, result):
    if result[0] is True and (limit := policy.get("max_words")):
        count = len(body.split())
        if count > limit:
            return False, (
                f"FAIL Whole response has {count} words including headings. "
                f"Shorten to at most {limit} whitespace-separated words."
            )
    return result
