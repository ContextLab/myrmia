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


def policy(sources):
    """Store what was recognized at dispatch. Never infer a cap from a plan."""
    result = {"version": 1}
    if len(sources) == 1 and sources[0][0] == "goal":
        match = _CAP.fullmatch(sources[0][1].strip())
        if match and not _AMBIGUOUS.search(match["details"] or ""):
            result["max_words"] = int(match["max"] or match["count"])
    return result


def instruction(policy, *, checking, scoped, repair):
    text = ""
    if checking:
        text += (
            "\nReject headline, step or conclusion conflicts. Check each alternative and constraint."
            " For PASS quote a short contiguous CURRENT ANSWER span as a JSON string, never a source. Keep Markdown."
        )
        if scoped:
            text += " BASIS needs the deciding source clause."
        elif repair:
            text += " Compare objections to earlier drafts if present. Corrected errors are FIXED."
    else:
        text += (
            "\nReconcile headline and calculation. Check each alternative and constraint. Separate facts from inferences. "
            "For missing rules give labeled alternatives or ask unless authorized to assume."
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
