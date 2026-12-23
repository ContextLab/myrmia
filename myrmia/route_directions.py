"""Assess explicit output directions independently of the proposed plan."""

from pathlib import Path
import re
import unicodedata

from . import allocation, destination, project, resources

# Parse entire literals. Never take the last word of an unquoted spaced name.
_LITERAL = re.compile(
    r"""(?<![\w./\\:-])(?:([`"'])((?:(?!\1)[^\n])+?\.\w+)\1|“([^”\n]+?\.\w+)”|"""
    r"""‘([^’\n]+?\.\w+)’|([\w./-]+\.\w+))(?=$|\s|[,.!?:;](?:\s|$)|[)\]](?:[,.!?:;]?(?:\s|$)))"""
)
_SAFE = re.compile(r"(?i)(?:[\w-]+(?: [\w-]+)*/)*[\w-]+(?: [\w-]+)*\.(?:txt|md)")
# Apply the same exclusions to every instruction, including titles. Content
# constraints can also cause an abstention. This experiment makes no grant
# from ambiguous prose, even when it has a plausible planner interpretation.
_HOLD = re.compile(
    r"(?i)\b(?:scratch|ok(?:ay)?|grammar|proofread|reply|respond|response|only|just|"
    r"alone|original|cop(?:y|ies)|duplicate|backup|extra|another|also|unchanged|untouched|"
    r"preserve|permit\w*|allowed|conditional|subject to|agree\w*|reject\w*|cancel\w*|"
    r"ignore|omit|exclude|skip|hold|stop|wait|await\w*|instead|actually|withdraw\w*|retract\w*|revok\w*|refrain|changed my mind|"
    r"forget|disregard|defer|delay|no|not|never|avoid|without|unless|if|until|"
    r"after|beforehand|permission|approv\w*|consent|confirm\w*|authori[sz]\w*|"
    r"could|should|might|maybe|perhaps|suppose|imagine|optional|alternative|either|or|"
    r"example|sample|previous\w*|formerly|already|existing|overwrite|replace|update|"
    r"edit|append|rename|revise|delete|modify|chat|paste|inline|preview|"
    r"quoted?|says?|said|phrase|template|tutorial|command|how to|for instance|"
    r"sign[ -]?off|signs? off|go[ -]?ahead|green light|first ask|second thought|"
    r"but|except|rather|however|leave (?:it|that|the file)|off disk|on disk|"
    r"version|additional|write over|over the|insert|at the (?:end|beginning|top|bottom)|in the middle|before (?!\d)|pending|once|later|"
    r"access|grant|line[s]? \d|between lines|paragraph \d|in place|in memory|when|ask (?:me|for|the user)|hypothetical|as (?:the |an? )?(?:input|source))\b"
    r"|n['’]t\b|[?\\]|\x60{3}"
)
_MISSING = re.compile(
    r"(?i)\b(?:attached|attachments?|supplied|uploaded|enclosed|provided|input|source)\b"
)
_SOURCE = re.compile(
    r"(?i)\b(?:from|using|based|about|of|according|included|stored|listed|found|recorded|noted|given|kept|saved|written|reported|published|"
    r"described|mentioned|reference\w*|referring|read|see|example|changes|data|"
    r"contents?|input|source|located|contained|instruction\w*|shown|appears?|present)\b"
)
_SAVE = re.compile(
    r"(?i)^(?:please )?(save|write|draft|compose|create|prepare|put(?: together)?) (?:([\w'’ -]{1,160}) )?(?:in|to|into|as|under) (?:the file )?$"
)
_PARALLEL = re.compile(
    r"(?i)^(?:please )?(?:write|create|draft|prepare|compose|make) (?:two|2) [\w'’ -]{1,160}[.!]\s+"
)


def _literals(text):
    for m in _LITERAL.finditer(text):
        name = next(g for g in m.groups()[1:] if g is not None)
        if name.lower() not in ("a.m", "p.m", "e.g", "i.e") and not re.fullmatch(r"\d+\.\d+", name):
            yield name, m


def _key(name):
    return unicodedata.normalize("NFC", name).casefold()


def _direction(goal, match, parallel):
    prefix = re.split(r"(?<=[.!;])\s+|\n", goal[: match.start()])[-1].lstrip()
    if prefix.lower() == "in ":
        tail = goal[match.end() :]
        return bool(
            parallel
            and (
                re.match(r"(?i),\s+(?:write|draft|compose|create|prepare)\b", tail)
                or re.match(r"(?i),\s+(?:give|remind|tell|ask|provide|list|include)\b", tail)
            )
        )
    action = _SAVE.fullmatch(prefix)
    if not action:
        return False
    obj = action[2] or ""
    if _SOURCE.search(obj) or re.search(
        r"(?i)\b(?:by|in|to|into|from|as|under|time|space|money|effort)\b", obj
    ):
        return False
    # Require a creation phrase. A definite object ("the amounts recorded
    # in ...") can reference data to read rather than an output.
    return bool(
        re.match(r"(?i)^(?:an? |it$|that (?:list|report|note|draft)$)", obj)
        or not obj
        and action[1].lower() == "save"
    )


# Replace literals *after* identifying them in the untouched field. These
# markers are forbidden in the source, and never become actual paths.
def _marked(text, sources, targets):
    if "§" in text or "¶" in text:
        return "", {}
    parts, found = [], {}
    offset = 0
    for path, match in _literals(text):
        parts.append(text[offset : match.start()])
        if path in sources:
            if not destination.input_reference(text, match):
                return "", {}
            parts.append("¶")
        elif path in targets:
            found.setdefault(path, list(match.span()))
            parts.append("§")
        else:
            return "", {}
        offset = match.end()
    parts.append(text[offset:])
    value = "".join(parts)
    # A separate naming instruction can omit the extension completely.
    # Check residual text after all recognized source/output spans are gone.
    if destination.extra_target(
        " ".join(value.replace("§", "out.txt").replace("¶", "in.txt").split())
    ):
        return "", {}
    if re.search(
        r"(?i)\b(?:second|third|fourth|separate|different|new) (?:one|file|document|version|item|note|report) (?:under|in|as|at|named|called|to) (?!§)",
        value,
    ):
        return "", {}

    # Disallow leftover path fragments, unparsed quotes and extra names.
    value = re.sub(r"(?i)\b(?:a|p)\.m\.", "time", value)
    if re.search(r'["“”/\\`]|(?<!\w)[‘\']|\w\.\w', value):
        return "", {}
    return re.sub(r"(?i)\b(?:one|1) or (?:two|2) sentences\b", "sentences", value), found


_ACTION = re.compile(
    r"(?i)\b(?:save|write|create|compose|draft|prepare|make|output|attach|export|"
    r"send|deliver|return|print|publish|generate|produce|store|file|name|named|called|"
    r"move|change|remove|erase|clear|download|upload|provide|format|convert|add|use)\b"
)
_DETAIL = re.compile(
    r"(?i)^(?:ask (?:them|him|her|the \w+) to|tell|remind|mention|include|list|give|explain|describe|highlight|"
    r"thank|summarize|state|address|cover|note|say)\b"
)
_CONTENT = re.compile(
    r"(?i)^(?:asking|telling|reminding|mentioning|including|listing|giving|explaining|"
    r"describing|highlighting|thanking|summarizing|stating|containing|with|about|"
    r"using|based on|from|that|for (?:the |our |my |your )?[a-z]+(?: [a-z]+){0,4}$)\b"
)


def _request(text, parallel):
    """Every clause must contribute a destination, attached evidence or its content."""
    if not text or _HOLD.search(" ".join(text.split())):
        return False
    if re.search(
        r"(?i)\b(?:give|tell|show|ask|remind|let|keep) (?:me|us|my|our)\b|\b(?:readme|license|changelog)\b",
        text,
    ):
        return False
    # Punctuation introducing additional clauses is outside the grammar.
    if re.search(r"[—–…]|--|(?<!\d):|:(?!\d)|[()\[\]{}]|\b(?:I|we|you)\b", text, re.I):
        return False
    seen = False
    for index, line in enumerate(re.split(r"[.!;](?=\s|$)|\n", text)):
        line = line.strip()
        if not line:
            continue
        if index == 0 and parallel:
            if _ACTION.search(re.split(r"(?i)\b(?:two|2) ", line, 1)[-1]):
                return False
            continue
        if re.fullmatch(r"(?i)(?:please )?(?:use|read|consult) (?:the (?:file )?)?¶", line):
            continue
        # Additional prose may constrain the content. Do not accept another
        # deliverable or a location directive in that prose.
        detail = line.partition("§")[2] if "§" in line else line
        if re.search(
            r"(?i)\b(?:second(?= (?:one|[a-z]+ (?:under|in|as|to)))|third|fourth|separate|other|additional|different|new|under|as|into|path|directory|location|destination|within|document|notes?|files?|attachments?|saved|written|outputs?|deliverables?|report|message|letter|summary|brief|format|draft)\b",
            detail,
        ):
            return False
        if "§" not in line:
            # A separate sentence can continue the content for a previously
            # identified recipient. Arbitrary additional requests are ambiguous.
            if (
                seen
                and re.match(r"(?i)^(?:ask|remind|tell) (?:them|him|her) (?:to|that) ", line)
                and not _ACTION.search(line)
                and not re.search(
                    r"(?i)\b(?:in|into|under|as|here|first|elsewhere|same|again|there|above|below|second|else|now|next|then)\b",
                    line,
                )
            ):
                continue
            return False
        head, tail = line.split("§", 1)
        if "§" in tail or _ACTION.search(head.split(" ", 2)[-1].removeprefix("the file ")):
            return False
        if head.lower() == "in ":
            if not tail.startswith(", "):
                return False
            tail = tail[2:]
            if not (
                parallel
                and _DETAIL.match(tail)
                or re.match(r"(?i)^(?:write|draft|compose|create|prepare|provide) ", tail)
            ):
                return False
            tail = tail.split(" ", 1)[-1]
        elif tail and not _CONTENT.match(tail.lstrip(", ")):
            return False
        if _ACTION.search(tail):
            return False
        seen = True
    return seen


# A title may describe a deliverable but cannot prove it. In both other
# fields, require an affirmative relation to *each* occurrence of each path.
_GROUP = re.compile(
    r"(?i)\b(?:create|write|save|prepare|produce) (?:[\w,-]+ ){0,6}(?:files?|documents?|notes?|notices?|outputs?)\b"
)
_PREFIX = re.compile(
    r"(?i)(?:^|[,:;]\s*|\band )(?:(?:please )?(?:create|write|save|produce|output|deliver|generate)"
    r"(?: (?:a|the|new|two|both|text|markdown|output|plain|plain-text|files?|named|called|as|to|in|into|at))*"
    r"|(?:new |output )?files? (?:are )?(?:created|written|saved|exist)|(?:output|deliverable)s?)[: ]*"
    r"$"
)


def _affirmative(text, check):
    # A literal list is a single object of the verb. Every item was already
    # validated and recorded at its own offset before collapsing the list.
    text = re.sub(r"§(?:(?:, |,? and )§)+", "§", text)
    grouped = _GROUP.search(text)
    for i, clause in enumerate(
        re.split(r"[.!;]\s+|\n|\band (?=(?:save|create|write|deliver|make) )", text, flags=re.I)
    ):
        if (
            "§" not in clause
            and re.search(
                r"(?i)\b(?:save|create|write|output|deliver|make|export|produce|generate|name|call) ",
                clause,
            )
            and not (i == 0 and _GROUP.fullmatch(clause.split(" for ", 1)[0].rstrip(". ")))
        ):
            return False
    for match in re.finditer("§", text):
        left = re.split(r"[.!?]\s+|\n", text[: match.start()])[-1].strip()
        right = text[match.end() :].lstrip()
        if re.search(
            r"(?i)\b(?:read|review|inspect|use|from|existing|input|source|consult|compare|check the source)\b[^,;:]*$",
            left,
        ):
            return False
        if re.match(
            r"(?i)^(?:(?:, )?and\b|plus |alongside |as well as |or |(?:as |is |was )?(?:the |an? )?(?:input|source|original)\b)",
            right,
        ):
            return False
        if right.startswith(", ") and not re.match(
            r"(?i)^, (?:write|give|include|draft|compose|create|contain(?:ing)?|with|each) ", right
        ):
            return False
        if _PREFIX.search(left + " ") and (
            check or re.search(r"(?i)\b(?:create|write|save|produce|deliver|generate)\b", left)
        ):
            continue
        if (
            check
            and re.match(
                r"(?i)^(?:(?:must |should )?(?:be |is |are )?)?(?:exists?|created|written|saved|delivered|produced|contains?|includes?|has|is present)\b",
                right,
            )
            and re.search(
                r"(?i)(?:^|[,;:]\s*|\band )(?:(?:the |output |file |verify |ensure |that )*|(?:[\w ]+ )?files? (?:are )?created: )$",
                left + (" " if left else ""),
            )
        ):
            continue
        if not check and grouped and grouped.start() < match.start():
            if left.lower() == "in" and re.match(
                r"(?i)^, (write|give|include|draft|compose|create) ", right
            ):
                continue
            if re.fullmatch(
                r"(?i)(?:the )?(?:first|second|third|fourth) (?:file|note|notice|document) \(", left
            ) and right.startswith(")"):
                continue
        if check and re.search(r"(?i)\bfiles? (?:are )?(?:created|written|exist|saved):", left):
            if re.search(r"(?:[:,;]|\band)$", left):
                continue
        return False
    return True


def evidence(goal, inputs, draft):
    """The user grants permission. The plan may only withhold it."""
    sources = set(inputs)
    refs = [(p, m) for p, m in _literals(goal) if p not in sources]
    names = [p for p, _ in refs]
    if not 1 <= len(names) <= 4 or any(not _SAFE.fullmatch(p) for p in names):
        return {}
    blocked = {_key(Path(p).name) for p in [*inputs, "response.txt"]}
    if any(_key(Path(p).name) in blocked for p in names):
        return {}
    parallel = len(names) == 2 and _PARALLEL.match(goal.strip())
    if any(not _direction(goal, match, parallel) for _, match in refs):
        return {}
    request, found = _marked(goal, sources, names)
    if (
        not _request(request, parallel)
        or resources.page_request(goal)
        or not sources
        and _MISSING.search(request)
    ):
        return {}
    spans = {path: dict(user=span) for path, span in found.items()}
    try:
        allocation.validate_destinations(names)
        project.validate_paths(names + inputs)
        allocation.check_group_fields(names, goal)
    except ValueError:
        return {}
    for key in ("title", "instructions", "check"):
        text = draft.get(key)
        if not isinstance(text, str) or not text or resources.page_request(text):
            return {}
        marked, hits = _marked(text, sources, names)
        if (
            not marked
            or _HOLD.search(" ".join(marked.split()))
            or not sources
            and _MISSING.search(marked)
            or re.search(
                r"(?i)\b(?:source|input|read|summarize|review|inspect|from|use|consult) (?:the |file )*§|§ (?:and |, )?(?:README|LICENSE|CHANGELOG)\b",
                marked,
            )
        ):
            return {}
        if key != "title":
            if hits.keys() != spans.keys() or not _affirmative(marked, key == "check"):
                return {}
            for path in names:
                spans[path][key] = hits[path]
    return spans
