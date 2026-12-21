"""Narrow checks for direct advice when the user reserves a choice."""

import re

_END = re.compile(
    r"(?:^|[.!?]\s+|,? and )(?:please )?(?:leave the choice open|"
    r"(?:do not|don['’]t) recommend either(?: option| interpretation| alternative)?)"
    r"[.!]?$|\swithout picking one[.!]?$",
    re.I,
)
_CONFLICT = re.compile(
    r"\b(?:translat\w*|edit\w*|rewrit\w*|rephras\w*|proofread\w*|quotes?|quoted|instructions?|"
    r"example|sample|recommend\w*|advise|prefer\w*|choose|pick|unless|instead|ignore|"
    r"disregard|except|override|conditional|if|assuming|provided|should we|tell me which|best)\b"
    r"|(?:^|[.!?]\s+)(?:when|where)\b",
    re.I,
)


def requested(goal, *, labels=False):
    goal = goal.strip().replace("’", "'")
    if labels:
        goal = re.sub(r'([.!?])(["”])(?=\s+)', r"\2\1", goal)
    match = _END.search(goal)
    if not match:
        return False
    before = goal[: match.start()]
    if match[0].lstrip(", ").lower().startswith(("without ", "and ")):
        sentence = re.split(r"(?<=[.!?])\s+", before)[-1]
        if not re.match(
            r"(?i)^(?:please )?(?:show|label|give|list|compare|provide|calculate|describe|explain|present)\b",
            sentence,
        ):
            return False
        if re.search(
            r"\b(?:not|never|cannot|can't|don't|whether|said|wrote|in case|in the event)\b",
            sentence,
            re.I,
        ):
            return False
    return not (
        _CONFLICT.search(before)
        or before.count('"') % 2
        or before.count("“") != before.count("”")
        or "`" in before
    )


_ADVICE = re.compile(
    r"(?:(?:my )?recommendation:\s*)?"
    r"(?:until (?:that|this|it) is confirmed,\s*)?"
    r"(?:(?:(?:i |we )(?:would )?recommend (?:choosing |picking )?|"
    r"(?:you should )?(?:choose|pick|go with) )"
    r"(?:option [ab12]|(?:the )?(?:first|second|higher|lower|cheaper|more expensive) (?:one|option|figure|total))"
    r"|(?:you should )?budget for the (?:higher|lower) (?:figure|total|amount))",
    re.I,
)


def favors_choice(body):
    """Match standalone imperatives. Leave quotes and conditions to the reviewer."""
    if "```" in body or "~~~" in body:
        return False
    # Preserve sentence boundaries after quoted labels, but never read their
    # contents as advice. Leave incomplete speech to the model.
    body = re.sub(
        r""""[^"]*"|“[^”]*”|‘[^’]*’|(?<!\w)'[^'\n]+'(?!\w)|\x60[^\x60]*\x60""",
        lambda match: "quoted." if match[0][-2] in ".!?" else "quoted",
        body,
    )
    if any(marker in body for marker in ('"', "“", "‘")):
        return False
    continuation = False
    lines = body.splitlines()
    for index, line in enumerate(lines):
        if not line.strip():
            continuation = False
            continue
        wrapped = continuation
        line_end = line.rstrip("*_ ")
        continuation = not line_end.endswith((".", "!", "?")) and not re.fullmatch(
            r"(?i)[*#_ ]*(?:my )?recommendation:[*_ ]*", line
        )
        if line.startswith(("    ", "\t")) or line.lstrip().startswith(">"):
            continue
        line = re.sub(r"[*_]", "", line).strip().lstrip("#- ")
        for i, sentence in enumerate(re.split(r"(?<=[.!?])\s+", line)):
            if not i and wrapped:
                continue
            if match := _ADVICE.match(sentence):
                if (
                    continuation
                    and index + 1 < len(lines)
                    and lines[index + 1].strip()
                    and line.endswith(sentence)
                ):
                    # The next line can qualify this advice (e.g. "if booked separately").
                    continue
                rest = sentence[match.end() :]
                if re.fullmatch(
                    r"(?: \([$€£]?[\d,.]+\))?(?: to be safe(?:, or hold .+)?)?[.!]?", rest, re.I
                ):
                    return True
    return False
