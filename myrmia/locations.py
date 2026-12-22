"""Narrow writing instructions of the form 'write a document in FILE'.

The input is the parser's private copy, with quoted names protected. Never
replace words in a user request, saved goal or model message.
"""

import re

from .resources import FILE_TOKEN

COMPOSE = r"draft|prepare|compose"
_ACTION = rf"write|save|create|produce|generate|output|{COMPOSE}"
_MODIFIER = (
    r"a|an|the|short|brief|final|new|quick|small|separate|detailed|concise|formal|friendly|"
    r"polished|internal|public|public-facing|customer-facing|technical|written|one-page|"
    r"one-paragraph|plain-text|plain-language|daily|weekly|morning|evening|executive|"
    r"action|event|delivery|staff|customer|budget|safety|incident|project|board|progress|"
    r"handover|shift|opening|closing|vendor|training|press|launch|research|status|purchase"
)
_DOCUMENT = (
    r"note|brief|summary|table|report|memo|letter|checklist|list|outline|handoff|file|"
    r"recommendation|proposal|analysis|comparison|assessment|decision|recap|digest|overview|"
    r"plan|guide|how-to|update|notice|announcement|advisory|message|email|invitation|"
    r"reminder|bulletin|newsletter|statement|response|answer|review|briefing|schedule|"
    r"itinerary|agenda|instructions|minutes|transcript|abstract|draft|manual|script|"
    r"blurb|description|explanation|write-up"
)
_RECIPIENT = (
    r"(?:for\s+(?:(?:the|our|my|your|a)\s+)?"
    r"(?:(?!(?:each|every|all|any|per|listed|named|using|from|with|about|in|of)\b)[\w-]+\s+){0,2}"
    r"(?:team|manager|staff|board|committee|client|customer|director|lead|editor|reader|"
    r"audience|organizer|coordinator)\s+)?"
)
IN_FILE = re.compile(
    rf"(?i)^(?:{_ACTION})\s+(?:(?:{_MODIFIER})\s+){{0,4}}?(?:{_DOCUMENT})\s+"
    rf"""{_RECIPIENT}in\s+[`'"]?({FILE_TOKEN})"""
    r"(?!\s+(?:is|was|as)\s+(?:only\s+)?(?:an?\s+)?(?:example|sample|illustration)\b)"
)
# Four modifiers, one object and up to five recipient words before "in".
CHOICE = re.compile(
    rf"""(?i)[`'"]?\s+or\s+(?:(?:{_ACTION})\s+)?"""
    rf"""(?:(?:[\w-]+\s+){{0,10}}?(?:in|to|as|named|called)\s+)?[`'"]?{FILE_TOKEN}"""
)

# A location already names the object of "write". A later mention in its
# description needs its own transfer direction to authorize another output.
# The caller split at commas and "and" before invoking normalize().
_MENTION = re.compile(rf"(?i)(?<![\w./\\:-]){FILE_TOKEN}")
# Require a copy/output noun or an explicit request for a new file. A
# reference to "files named X" on its own can describe existing sources.
_TRANSFER = re.compile(
    rf"(?i)(?:^\s+(?:(?:from|using|based on)\s+(?:from\s+)?{FILE_TOKEN}"
    rf"(?:\s+and\s+{FILE_TOKEN})*\s+)?(?:saved|written|exported)\s+(?:as|to)|"
    r"\s+with\s+(?:(?:a|an|the)\s+)?"
    r"(?:(?:new|second|additional|another|companion|separate)\s+"
    r"(?:(?!(?:from|named|called|using|in|to|as|of|based|links?)\b)[\w-]+\s+){1,4}?"
    rf"|(?:copies|copy|appendix|totals?|results?|{_DOCUMENT})\s+)"
    r"(?:(?:to|named|called)|(?:\S+\s+){0,8}?(?:(?:saved|written|exported)\s+(?:as|to)|as)))\s+$"
)


def transfer_after_sources(description, part):
    """Continue the same output object over a coordinated list of inputs."""
    full = description + " and " + part
    offset = len(full) - len(part)
    for mention in _MENTION.finditer(full, offset):
        if _TRANSFER.search(full, 0, mention.start()):
            return full[mention.start() :]
    return None


def without_source_labels(part):
    # A name attached to an input noun is not a destination marker.
    return re.sub(
        r"(?i)(\b(?:of|from|using|with|about|based on|between|compare)\s+(?:(?:the|a|an|source|input|attached|file|files|document|data)\s+)*)(?:named|called)\s+",
        r"\1",
        part,
    )


def explicit_destination(directive, named):
    """Does the limit apply to the first object or only to its content?"""
    first = re.split(r"(?i),\s*|\s+(?:and|then)\s+", directive, maxsplit=1)[0]
    first = without_source_labels(first)
    action = re.sub(rf"(?i)^(?:{COMPOSE})\b", "write", first)
    return IN_FILE.match(first) or any(match.start() == 0 for match in named(action))


def without_limits(goal, actions, named):
    """Keep exclusive lists out of the affirmative destinations."""
    pieces = re.split(r"([.!?;]+(?=\s|$)|\n)", goal)
    for i in range(0, len(pieces), 2):
        # A comma or a new instruction can introduce a limit mid-sentence.
        sentence = pieces[i]
        for limit in re.finditer(
            rf"(?i)\b(?:only\s+({actions})|({actions})\s+(?:only|just))\s+", sentence
        ):
            tail = sentence[limit.end() :]
            directive = (limit[1] or limit[2]) + " " + tail
            if explicit_destination(directive, named):
                pieces[i] = sentence[: limit.start()]
                break
    return "".join(pieces)


def normalize(part):
    """Let a recognized composition govern a list without expanding other verbs."""
    match = IN_FILE.match(part)
    if not match:
        return part
    head = re.sub(rf"(?i)^(?:{COMPOSE})\b", "write", part[: match.end()])
    tail = part[match.end() :]
    if CHOICE.match(tail):
        return head + tail
    # Do not propagate "write" across inputs, e.g. comparing A and B,
    # linking to A and B, or using the same template as A and B.
    start = 0
    pieces = [head]
    transfer_start = 0
    for mention in _MENTION.finditer(tail):
        link = tail[start : mention.start()]
        # Keep qualifiers such as "as a PDF" for the format checks.
        pieces.append(link)
        # Keep the object across intervening sources ("with a table of
        # totals from fees.csv as out.csv"). Consume each direction once.
        if _TRANSFER.search(tail, transfer_start, mention.start()):
            transfer_start = mention.end()
            pieces.append(" as ")
            if CHOICE.match(tail, mention.end()):
                return "".join(pieces) + tail[mention.start() :]
        else:
            pieces.append(" from ")
        pieces.append(mention[0])
        start = mention.end()
    return "".join(pieces) + tail[start:]
