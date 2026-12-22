"""Identify explicit output locations before splitting instructions at commas.

Only the parsing copy is normalized. Quoted paths have already been protected.
"""

import re

from . import resources

_PATH = resources.FILE_TOKEN
_BOUNDARY = re.compile(r"([.!?;](?=\s|$)|\n)")
_COUNTS = {"a": 1, "an": 1, "one": 1, "both": 2, "two": 2, "three": 3, "four": 4, "five": 5}
_DECLARATION = re.compile(
    r"(?i)^(?:save|write|create|produce|deliver|provide|generate|return) +"
    r"(?:(?:the|these|following) +){0,2}(?:(?P<count>a|an|both|one|two|three|four|five|\d{1,3}) +)?"
    r"(?:(?:new|separate|plain|text|output|markdown|csv|different) +){0,4}(files?)"
    r"(?: +(?:at the top level of the project|in the (?:project )?root))?\s*:?$"
)
_FRONT = re.compile(
    rf"(?i)^in +(?:(?:a |the )?(?P<kind>first|second|third|new|separate|another) +"
    rf"file (?:named|called) +)?(?P<path>{_PATH})(?P<alt>(?:,? +or +(?:in +)?{_PATH})?)"
    r",\s*(?=(?:please +)?(?:give|tell|put|list|write|include|show|record|summarize)\b)"
)
_FIRST = re.compile(rf"(?i)^(?:write|make|produce|create|save|deliver|provide) +({_PATH})")
_PASSIVE = re.compile(
    rf"(?i)^(?:(?:the +)?(?:new|output|finished|final) +files? +(?:should|must) +be"
    rf"|provide +(?:the +)?(?:finished|final|new|output) +files? +to +be)"
    rf" +(?:(?:named|called) +)?(?={_PATH})"
)
_SAVE_AS = re.compile(
    rf"(?i)^save +(?:your|the|my|this) +(?:version|copy|result|file|report) +under +the +name +(?={_PATH})"
)
_NEW = re.compile(
    rf"(?i)^(?:provide|create|save|write) +(?:a +)?new +file +(?:called|named) +(?={_PATH})"
)
_ANOTHER = re.compile(
    rf"(?i)^({_PATH}(?: +for +(?:[\w-]+ +){{0,3}}[\w-]+)?) +and +another +(?:called|named) +(?={_PATH})"
)
_TRANSFER = re.compile(
    rf"(?i)^(?:from +[^,]+,\s*|read +[^,]*? +and +|(?:produce|write|save) +{_PATH}[^,]*?, +then +)?"
    # Permit a list of objects, not a source description or an embedded verb.
    rf"(?P<verb>extract|pull|put) +(?:(?!(?:from|using|who|that|which|when|where|in|into|to|by|with)\b)"
    rf"[\w-]+,? +){{1,16}}(?<!ed )(?<!ing )into +(?P<path>{_PATH})"
)
_INDIRECT = re.compile(
    r"(?i)\b(?:how|not|never|don['’]t|without|instructions|example|button|users?|click|interface|"
    r"explain|describe|tell|ask|what|if|should|goes|went|option|control|instead|whether|script|"
    r"code|function|app|tool|program)\b"
)


_UI_TRIGGER = re.compile(
    r"(?i)\b(?:clicks?|clicked|button|downloads?|on demand|when(?:ever)?|if|press(?:ed|es)?|"
    r"on (?:submit|export|input|request|selection)|automatically when)\b"
)

_AFTER_READ = re.compile(r"(?i)^(read +[^,]*? +and +)(?:put|draft) +(.+)$")


def count(match):
    word = (match["count"] or "").lower()
    if word.isdecimal():
        return int(word)
    return _COUNTS.get(word, 1 if match[2].lower() == "file" else 5)


# These are references to sources, even after a direct writing instruction.
# Normalize before the existing splitter shares an action across a list.
_INPUT = (
    r"(?:(?:the|a|two|new|old|existing|source|input|attached|previous|files?|named|called) +){0,7}"
    + _PATH
)
_COMPARE = re.compile(
    rf"(?i)(?<!\S)(?:compare|comparing) +({_INPUT}) +(?:with|to|and) +(?={_INPUT})"
)
_SOURCE = re.compile(
    rf"(?i)(?<!\S)(?:(?:links?|references?) +to|"
    rf"(?:list +of|explaining|summarizing|describing|with|about|of) +(?:the +)?changes? +to|(?:the +)?same +(?:layout|format|style) +as|"
    rf"on +(?:the +)?files? +(?:named|called)|such +as|comparing|summari[sz]ing)(?= +{_INPUT})"
)
_JOIN = re.compile(
    r"(?i)^(?:, *(?:(?:and|plus) +)?(?:then +)?| +(?:(?:and|plus) +(?:then +)?|then +))(?:please +)?"
)
_NEXT = re.compile(
    rf"(?i)^(?:in +|"
    rf"(?:a +)?(?:separate |companion |new )?file +(?:called|named) +)?({_PATH})"
)
_COMPANION = re.compile(
    r"(?i)^(?: +with +|, *(?:(?:and|plus) +)?| +(?:and|plus) +)(?:an? +|the +)?(?:backup +)?(?:copy|copies|appendix|table|(?:companion|new) +file) +"
    r"(?:(?:saved|written) +)?(?:as|to|called|named) +"
)
_FORMAT = re.compile(r"(?i)^(?:a +)?(?:workbook|spreadsheet|pdf|zip|patch|diff)\b(?![./-]\w)")
_PATH_AT = re.compile(rf"(?i)({_PATH})")
CHOICE = re.compile(
    rf"""(?i)[`'"]?,?\s+or\s+(?:(?:in|into|to|as|called|named)\s+|"""
    rf"""(?:put|draft|write|save|create|produce|extract|pull)\s+"""
    rf"""(?:(?:[\w-]+\s+){{0,8}}(?:in|into|to|as|named|called)\s+)?)?[`'"]?{_PATH}"""
)


def directed(part, location):
    """Return a path and tail for direct actions, including their restrictions."""
    direct = re.match(r"(?i)^(?:put|draft) +", part)
    if direct:
        if m := location.match("Write " + part[direct.end() :]):
            return m.string[m.start(1) :]
    if m := _TRANSFER.match(part):
        if not _INDIRECT.search(part[: m.start("path")]):
            return part[m.start("path") :]
    return None


def isolated(text, location, *, require_action=False):
    """Read a path and its immediate list, never the rest of its description."""
    clauses = []
    first = _PATH_AT.match(text)
    path, tail = first[1], text[first.end() :]
    while True:
        choice = CHOICE.match(tail)
        clauses.append("Write a file in " + path + (choice[0] if choice else ""))
        if choice:
            break
        new_step = False
        if copy := _COMPANION.match(tail):
            tail = tail[copy.end() :]
        elif join := _JOIN.match(tail):
            new_step = "then" in join[0].lower()
            tail = tail[join.end() :]
        else:
            break
        if linked := directed(tail, location):
            require_action = False
            tail = linked
        elif repeated := location.match(tail) or _FIRST.match(tail):
            require_action = False
            tail = tail[repeated.start(1) :]
        elif new_step or _FRONT.match(tail):
            # A new instruction cannot inherit the earlier file action.
            break
        if item := _NEXT.match(tail):
            path, tail = item[1], tail[item.end() :]
        elif item := location.match("Write " + tail):
            path, tail = item[1], item.string[item.end() :]
        elif fmt := _FORMAT.match(tail):
            clauses.append("Write " + fmt[0])
            break
        else:
            break
    return [] if require_action else clauses


def supplement(part, location, separate_only):
    """Return the start of the additional list, keeping a preceding output first."""
    # A condition inside the requested explanation describes its contents.
    action = re.split(r"(?i) +(?:explaining|describing|listing|showing) +", part, maxsplit=1)[0]
    if _UI_TRIGGER.search(action) and _UI_TRIGGER.search(_PATH_AT.sub("filename", action)):
        return
    pair = _AFTER_READ.match(part)
    if pair and not _INDIRECT.search(pair[1]):
        part = part[pair.end(1) :]
    if target := directed(part, location):
        yield from isolated(target, location)
    elif first := location.match(part) or _FIRST.match(part):
        yield from isolated(part[first.start(1) :], location, require_action=True)
    elif not separate_only and (
        named := _NEW.match(part) or _PASSIVE.match(part) or _SAVE_AS.match(part)
    ):
        tail = part[named.end() :]
        yield from isolated(tail, location)
        if another := _ANOTHER.match(tail):
            yield from isolated(tail[another.end() :], location)


def action_end(original, action):
    """Keep subsequent actions independent from the first file's description."""
    boundary = re.search(
        rf"(?i)(?:, *| +(?:then|and|plus) +)(?:then +)?(?:please +)?(?:{action}) +", original
    )
    return boundary.start() if boundary else len(original)


def explicit(goal, location, quoted, *, action, separate_only=False):
    """Add isolated location clauses to the private parsing copy only."""
    pieces = _BOUNDARY.split(goal)
    remaining = 0
    seen = set()
    prior_output = False
    for i in range(0, len(pieces), 2):
        original = pieces[i]
        part = resources.lead(original)
        if not part:
            if i and pieces[i - 1] == "\n" and i + 1 < len(pieces) and pieces[i + 1] == "\n":
                remaining, prior_output = 0, False
            continue
        # A description after an output can name sources. Do not rewrite
        # independent instructions such as "save changes to report.md".
        if location.match(part) or _NEW.match(part):
            end = action_end(original, action)
            description = _COMPARE.sub(r"from \1 from ", original[:end])
            original = pieces[i] = _SOURCE.sub("from", description) + original[end:]
        if header := _DECLARATION.fullmatch(part):
            seen.clear()
            remaining, prior_output = count(header), False
            if part.endswith(":") and i + 2 < len(pieces) and _FRONT.match(pieces[i + 2].strip()):
                pieces[i] = original.rstrip()[:-1] + "."
            continue
        front = _FRONT.match(part)
        if front and (
            remaining
            or (front["kind"] or "").lower() == "new"
            or (
                prior_output
                and re.match(
                    r"(?i)^in +(?:(?:a|the) +(?:second|third|separate)|another) +file ", part
                )
            )
        ):
            pieces[i] = f" Write a file in {front['path']}{front['alt']}. " + original
            path = quoted.get(front["path"], front["path"])
            if path not in seen:
                remaining = max(0, remaining - 1)
                seen.add(path)
            prior_output = False
            continue
        if not re.match(r"(?i)^(?:skip|omit|exclude)\b", part) or re.search(_PATH, part, re.I):
            remaining = 0
        added = list(supplement(part, location, separate_only))
        first = _FIRST.match(part)
        if added:
            clauses = ". ".join(added)
            if first and (transfer := _TRANSFER.match(part)):
                offset = transfer.start("verb")
                pieces[i] = " " + part[:offset] + clauses + ". " + part[offset:]
            else:
                pieces[i] = " " + clauses + ". " + original
        prior_output = bool(first or location.match(part) or added)
    return "".join(pieces)
