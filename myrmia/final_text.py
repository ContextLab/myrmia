"""Additional delivery rules for a new linked final text review."""

import re

from . import exclusions, neutrality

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


CURRENT = 7
_TABLE_END = re.compile(
    r"(?:^|[.!?]\s+)(?:please )?(?:(?:give|return|provide|output) )?"
    r"(?:just|only) (?:the|a) (?:markdown )?table(?:,? please)?[.!]?$",
    re.I,
)
_TABLE_CONFLICT = re.compile(
    r"""["“”\x60]|\b(?:if|unless|except|example|instead|also|then|separately|ignore|quoted?|translate|"""
    r"section|part|summary|explain\w*|explanation|paragraph|sentences?|append|footnote|chart|graph|tables|followed by|(?:and|include|add|write) (?:a |one )?(?:brief |short )?notes?)\b",
    re.I,
)


def _table_only(goal):
    return bool(
        re.search(r"\bmarkdown table\b", goal, re.I)
        and _TABLE_END.search(goal)
        and not _TABLE_CONFLICT.search(goal)
    )


def _outside_table(body):
    """Find unambiguous extra lines around a single pipe table."""
    rows = body.strip().splitlines()
    pipes = [i for i, row in enumerate(rows) if "|" in row]
    if len(pipes) < 3 or pipes[-1] - pipes[0] + 1 != len(pipes):
        return False
    start = pipes[0]
    divider = rows[start + 1].strip().strip("|").split("|")
    if not all(re.fullmatch(r"\s*:?-+:?\s*", cell) for cell in divider):
        return False
    return start > 0 or pipes[-1] < len(rows) - 1


def policy(sources, *, version=None):
    """Store what was recognized at dispatch. Never infer a cap from a plan."""
    if version is None:
        version = CURRENT
    result = {"version": version}
    if len(sources) == 1 and sources[0][0] == "goal":
        if version in (3, 4, 5, 6, 7) and _table_only(sources[0][1].strip()):
            result["table_only"] = True
        if version == 7 and (topics := exclusions.topics(sources[0][1])):
            result["exclude_topics"] = topics
        if version in (6, 7) and neutrality.requested(sources[0][1], labels=version == 7):
            result["neutral"] = True
        match = _CAP.fullmatch(sources[0][1].strip())
        if match:
            details = match["details"] or ""
            if not _AMBIGUOUS.search(details) and (version == 1 or not _MULTIPLE.search(details)):
                result["max_words"] = int(match["max"] or match["count"])
    return result


def sections(sources, body):
    """Place the checked text next to its quote instructions without parsing user data."""
    return f"{sources}\nCURRENT ANSWER:\n{body}\nEND ANSWER"


def _whole(policy, repair, *, compact=False):
    approval = "one block" if repair else "one line"
    rule = "Do not favor either option, even implicitly. " if policy.get("neutral") else ""
    if policy.get("version") == 7:
        if compact:
            return (
                "\nOne verdict. Check requests, prohibitions even in notes, advice, format, "
                "each alternative, units and shared totals per group. Respect permissions. "
                + rule
                + "Unsupported choice even with alternatives? FAIL ASSUMPTION with rule, outcomes, errors. "
                f"Else FAIL all fixes or approve in {approval}. Keep Markdown. "
            )
        return (
            "\nOne verdict for all. Check every request, prohibition, format and final advice. "
            "Forbid excluded topics even in notes. Choices and reasons only as asked. "
            + rule
            + "Recompute each alternative and dependent steps vs shared totals per group using source units. "
            "Can rival readings change the required result? Respect permission to assume. Only allow viable readings. "
            "No default guesses. Conflicts do not authorize both. "
            "Unsupported choice even with alternatives? FAIL ASSUMPTION with missing rule, outcomes and other errors. "
            f"Any fault? FAIL all fixes. Else approve in {approval}. "
            "\nFor answer quotes take one continuous short excerpt from one line of CURRENT ANSWER. Keep Markdown. Escape JSON. One line per record."
        )
    if compact:
        return (
            "\nOne verdict. Check all requests, prohibitions, choices, format, final advice, "
            "each alternative, units and shared totals per group. Respect permissions. "
            + rule
            + "Unsupported choice even with alternatives? FAIL ASSUMPTION with rule, outcomes, errors. "
            f"Else FAIL all fixes or approve in {approval}. Keep Markdown. "
        )
    return (
        "\nOne verdict for the whole answer, never per part. Check every request, prohibition, format, heading and final advice. "
        "Require choices and reasons only as requested. "
        + rule
        + "Recompute each alternative and dependent steps vs shared totals per group using source units. "
        "Can rival readings change the required result? Respect permission to assume. Only allow viable readings. "
        "No default guesses. Conflicts do not authorize both. "
        "Unsupported choice even with alternatives? FAIL ASSUMPTION with missing rule, outcomes and other errors. "
        f"Any error or omission anywhere? FAIL with all fixes. Otherwise approve in {approval}. "
        "\nFor answer quotes copy one continuous excerpt from CURRENT ANSWER only. Keep Markdown. One line per record."
    )


def instruction(policy, *, checking, scoped, repair):
    if checking and policy.get("version") in (6, 7):
        text = _whole(policy, repair)
    elif checking:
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
        if not scoped and not repair and policy.get("version") not in (5, 6, 7):
            text += ' PASS "exact excerpt" (JSON string). Stop at closing quote. No wrappers, objects or commentary.'
    else:
        text = (
            "\nUse supplied rules and files first. Never invent exceptions. Label assumptions. "
            "Check each alternative and constraint. Align headline and steps. Recompute dependent values from shared totals per group using source units. "
            "When allowed, flag uncertainty in a draft or give labeled cases without favoring one. "
            "Only if asked to consult the user or a missing decision blocks a compliant answer, "
            'reply only MYRMIA {"question":"one precise question"}.'
        )
    if policy.get("table_only"):
        text += (
            "\nRequire a Markdown table only. Reject surrounding prose."
            if checking
            else "\nMarkdown table only. No prose before or after it."
        )
    if cap := policy.get("max_words"):
        text += f"\nWhole response limit: {cap} whitespace-separated words including headings."
    return text


def compact_review(policy, repair, *, disputed=False):
    """Keep the mandatory rules when a full review would crowd out evidence."""
    text = (
        "\nCheck headline, steps, units, constraints and each alternative. Check dependent values against shared totals per group. Respect rules and permissions. "
        "Unsupported choice even with alternatives? FAIL ASSUMPTION with missing rule, outcomes and errors. "
    )
    if policy.get("version") in (6, 7):
        text = _whole(policy, repair, compact=True)
        if repair:
            text += "Keep checking all constraints even when earlier objections are fixed. "
        if policy.get("version") == 7:
            if repair or disputed:
                text += "Short CURRENT ANSWER quotes. Escape JSON. One line per record."
            else:
                text += 'PASS "exact excerpt" (short JSON string from one line of CURRENT ANSWER).'
        elif repair or disputed:
            text += "Quote CURRENT ANSWER exactly. One line per record."
        else:
            text += 'PASS "exact excerpt" (JSON string) from CURRENT ANSWER only.'
    elif repair:
        text += "Compare earlier drafts. Keep Markdown. Exact quotes. One line per record."
    elif disputed:
        text += "FAIL with fix for errors. Keep Markdown. One line per record."
    else:
        text += (
            'FAIL with fix or PASS "exact excerpt" (JSON string) from CURRENT ANSWER only. '
            "Keep Markdown. One line per record. End at quote."
        )
    if policy.get("table_only"):
        text += "\nRequire a Markdown table only. Reject surrounding prose."
    if cap := policy.get("max_words"):
        text += f"\nWhole response limit: {cap} whitespace-separated words including headings."
    return text


def enforce(policy, body, result):
    if (
        result[0] is True
        and policy.get("exclude_topics")
        and exclusions.mentioned(policy["exclude_topics"], body)
    ):
        return (
            False,
            "FAIL Remove all mentions of explicitly excluded topics, including notes about omissions.",
        )
    if result[0] is True and policy.get("neutral") and neutrality.favors_choice(body):
        return (
            False,
            "FAIL Remove advice favoring one option. Leave the choice open.",
        )
    if result[0] is True and policy.get("table_only") and _outside_table(body):
        return False, "FAIL Give the Markdown table only. Remove text outside the table."
    if result[0] is True and (limit := policy.get("max_words")):
        count = len(body.split())
        if count > limit:
            return False, (
                f"FAIL Whole response has {count} words including headings. "
                f"Shorten to at most {limit} whitespace-separated words."
            )
    return result
