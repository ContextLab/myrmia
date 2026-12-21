"""Recognize only a direct final prohibition on mentioning named topics."""

import re

_END = re.compile(
    r"(?:^|[.!?]\s+)(?:please )?(?:do not mention|don['’]t mention|"
    r"leave out(?: anything about)?|omit any mention of) ([a-z][a-z ,\-]{1,140})[.!]?$",
    re.I | re.ASCII,
)
_UNCERTAIN = re.compile(
    r"""["“”\x60]|\b(?:translate\w*|translation|proofread\w*|edit\w*|rewrit\w*|rephras\w*|quote\w*|example|sample|"""
    r"(?:this|the following|sample) instructions?|hypothetical|unless|if|ignore|instead|override|disregard|except|verbatim)\b",
    re.I,
)
_MODIFIER = re.compile(
    r"\b(?:when|where|if|unless|except|but|including|other|only|all|no|not|any|about|"
    r"in|of|at|with|for|from|that|which|who|the|a|an|it|them|this|those|and|or|please|"
    r"after|before|above|below|here|there|as|also|then|until|without|outside|inside)\b",
    re.I,
)


def topics(goal):
    goal = goal.strip()
    match = _END.search(goal)
    if not match or _UNCERTAIN.search(goal[: match.start()]):
        return []
    # Only a simple list. A relative clause can change the meaning of a noun.
    items = re.split(r", (?:and |or )?| (?:and|or) ", match[1].lower())
    if (
        len(items) > 2
        and "leave out anything about " in match[0].lower()
        and ", or " in match[1].lower()
        and " and " not in match[1].lower()
        and re.fullmatch(r"[a-z]+ that stayed the same", items[-1])
    ):
        items.pop()
    if not 1 <= len(items) <= 5:
        return []
    for item in items:
        if (
            not re.fullmatch(r"[a-z]{2,}(?:[ -][a-z]{2,})?", item)
            or _MODIFIER.search(item)
            or re.search(rf"\b{re.escape(item)}\b", goal[: match.start()], re.I)
        ):
            return []
    return items


def mentioned(items, body):
    # Match visible words, even in a disclaimer. Do not expand to synonyms.
    plain = " ".join(re.sub(r"[*\x60]|(?<!\w)_+|_+(?!\w)", "", body).split())
    return any(re.search(rf"\b{re.escape(item)}\b", plain, re.I) for item in items)
