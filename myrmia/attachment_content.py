"""Classify the rest of a direct attachment order, without changing any messages."""

import re

from . import allocation

# Only descriptions of the one artifact can follow "as". A new name is
# never taken from this text. Check the remaining words for conflicts too.
_FORM = r"(?:note|message|reminder|notice|brief(?:ing)?|summary|update|report|list|paragraph|bulletin|table|memo)"
_LENGTH = r"(?:one|two|three|four|five|six|single|\d+)"
_DESCRIPTION = re.compile(
    rf"as (?:a |an |the )?(?:(?:short|brief|quick|plain|simple|concise|small|text|{_LENGTH}-sentence) )*{_FORM}\b",
    re.IGNORECASE,
)
_HEAD = re.compile(
    r"(?:use|include|list|keep|read|omit|check|compare|verify|ensure|treat|look for|"
    r"find|summari[sz]e|describe|mention|state|identify|explain|highlight|"
    r"focus on|leave out|base it on|start with|limit it to|note|specify|cover|"
    r"give|say|call out|search for|break|group|classify|answer) ",
    re.IGNORECASE,
)
# The same restrictions apply inside the leading sentence, a coordinated
# direction and a separate check. Commands can be joined without punctuation.
_ACTION = re.compile(
    r"\b(?:write|create|make|save|produce|generate|export|copy|send|deliver|publish|"
    r"whenever|creation|duplicate|replica|cloned?|missing (?:logs?|sources?|files?)|downloadable|accompanying (?:memo|document|attachment|note)|"
    r"assuming|assent|say-so|only given|depending on|as long as|in case|as and when|in the event|should|"
    r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday) (?:morning|afternoon|evening|night)|"
    r"from (?:today|tomorrow|tonight)|(?:minutes?|hours?|days?|weeks?|months?|years?) (?:from|hence|out)|"
    r"fortnights?|say so|standalone|as (?:its|their) own|via|in person|"
    r"respond|reply|aloud|orally|hence|next (?!shift\b)|"
    r"on disk|delivery|only under|supervision|"
    r"(?<!dated )(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)$|"
    r"(?:minutes?|hours?|days?|weeks?|months?|years?) (?!earlier\b|later\b)|"
    r"(?:business|working|calendar) days?|"
    r"in (?:a |the )?(?:few|couple of|several) (?:minutes?|hours?|days?|weeks?|months?|years?)|"
    r"scratch|defer|withdraw|later|postpone|abort|retract|delay|nevermind|forget|"
    r"give|provide|supply|build|separate|signal|tomorrow|eventually|future|"
    r"condition(?:al)?|changed (?:my|our) mind|say yes|next (?:day|week|month|year)|"
    r"(?:on|this|next) (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|"
    r"show|when|once|after|provided|switch|redirect|"
    r"archive|notify|contact|output|prepare|draft|destination|sign(?:s|ed|ing)?|clearance|fax|authorize|endorsement|from now|"
    r"as soon as|first (?:get|do|let)|text (?:it|me|them|this)|call (?!out\b)|"
    r"second (?!(?:line|time|row|column)\b)|also (?:need|want)|"
    r"blessing|decide|decision|review(?:ed|ing)?|first run|"
    r"check with|(?:check|verify|ensure|see) (?:that |whether |if )?(?:i|we|you|my|our|with)|"
    r"(?:i|we|you|they) (?:see|read|inspect|alter|correct|check|update|change|fix|review)|"
    r"prior to|on receipt|subject to|dependent on|pending|contingent|"
    r"while|by (?:first )?\w+ing|changing|fixing|updating|editing|correcting|modifying|replacing|deleting|removing|"
    r"alert|inform|phone|notify|broadcast|message (?:me|them|the team)|"
    r"tonight|this (?:afternoon|evening|weekend)|next (?:morning|evening|weekend)|"
    r"email|e-mail|mail|post|share|distribute|upload|print|put|move|forward|circulate|"
    rf"(?:other|extra|different|standalone|new) (?:[\w-]+ ){{0,3}}(?:version|file|attachment|document|{_FORM})s?|versions|"
    rf"(?:document|{_FORM}) (?:per|for each)|edits|"
    r"(?:two|three|four|five|six|multiple|several|both|\d+) (?:[\w-]+ ){0,3}"
    r"(?:notes|memos|documents|messages|reports|briefings|versions|summaries|notices|bulletins)|"
    rf"(?:one|1) (?:version|file|{_FORM}) .+ and (?:one|1) |"
    r"following (?:my|our|the)|go ahead|do nothing|not yet|"
    r"in (?:a|an|\w+)(?: and a half)? (?:minute|hour|day|week|month|year)s?|"
    r"run .{1,45} by|leave (?!out\b)|for now|"
    r"(?:new|different|alternate|alternative) (?:file ?)?name|next (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|"
    r"await|withhold|refrain|until|someday|on my|at my|this coming|plus|"
    r"(?:be|been|are|is|get|gets) (?:\w+ly )?(?:removed|fixed|amended|changed|deleted|edited|modified|updated|replaced|revised|overwritten|corrected|saved|sent)|"
    r"only (?:on|with|upon|at|following|during|for|in)|go[- ]ahead|otherwise|under (?:a|the) name|"
    r"reach out|pass (?:this|it|that) (?:along|on|to)|beforehand|follow up)\b",
    re.IGNORECASE,
)
_EDIT = re.compile(
    r"(?:apply|text|report|correct|overwrite|amend|alter|delete|erase|rewrite|reformat|adjust|replace|"
    r"rename|touch|set|insert|revise|clear|mark|swap|strip|drop|discard|reorder)\b",
    re.IGNORECASE,
)


_JOIN = r"(?i)(\b(?:and|then|also|please|to)\b|[,;:–—&+])"
_SOURCE_LEFT = re.compile(
    r"(?i)(?:^| )(use|omit|read|check|verify|treat|compare|using|in|from|with|against|"
    r"of|between|versus|vs|and|to|on|,|§)(?: (?:file|only|the|original|revised|updated|new|old|provided|supplied|attached|two|both))* $"
)


def _source_roles(clause):
    """Each source ends a reference or leads into a specific read relation."""
    if re.search(r"(?i)\bfile\b(?! §)", clause):
        return False
    for match in re.finditer("§", clause):
        prefix = clause[: match.start()]
        role = _SOURCE_LEFT.search(prefix.replace(",", " ,"))
        if not role:
            return False
        if role[1].lower() in ("in", "on", "of", "to"):
            action = re.split(_JOIN, prefix)[-1].strip()
            if role[1].lower() != "in" and re.search(
                r"(?i)\b(?:based on|(?:summary|comparison|description|differences|contents|overview) of) (?:the )?$",
                prefix,
            ):
                action = "read source"
            if not re.match(
                r"(?i)(?:check|verify|look for|search for|find|compare|read|identify|use (?:information|facts|data) supplied) ",
                action,
            ):
                return False
        tail = clause[match.end() :].strip()
        if not tail:
            continue
        # Between inputs, accept an ordinary list or contrast. Do not
        # consume an arbitrary qualification just because a source appeared.
        if re.match(
            r"(?i)^,? ?(?:(?:and|with|against|to|versus|vs) )?(?:(?:the|original|revised|updated|new|old) )*§",
            tail,
        ):
            continue
        if re.match(
            r"(?i)^as (?:the )?(?:original|revision|update|baseline|reference|current|revised|source|final)"
            r"(?: (?:schedule|source|version|record|text|reference))?(?=$|,| and )",
            tail,
        ):
            continue
        if re.match(r"(?i)^(?:that|which) depart ", tail):
            continue
        if re.match(r"(?i)^in (?:under )?\d+ (?:words?|lines?)$", tail):
            continue
        continuation = re.match(r"(?i)^,? ?(?:(?:and|then|to|only to) )", tail)
        if not continuation or not _HEAD.match(tail[continuation.end() :]):
            return False
    return True


# These transformations are confined to a classification view. Resolve
# specific grammatical roles, never a whole sentence or the user's path.
_STYLE = re.compile(
    r"in (?:a |an )?(?:(?:short|brief|concise|friendly|warm|neutral|clear|simple|"
    r"conversational|professional|formal|positive|plain|informal|polite|factual) )+"
    r"(?:tone|voice|style|language|english|prose|text)",
    re.IGNORECASE,
)
# A past fact can qualify a list item. Preserve every word in the
# subject and predicate for the other checks, including action vetoes.
_PAST_DAY = re.compile(
    r"\b((?:we|they|that|which) (?:received|collected|took|went|sold|bought|delivered|"
    r"started|arrived|departed|left|ended)(?: [\w’-]+)?) on "
    r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday)$",
    re.IGNORECASE,
)
# Match the complement through the end. "Give" may introduce a
# hand-off and "answer" may direct the worker to another channel.
_MEASURE = (
    rf"(?:(?:the|a|an|{_LENGTH}) )?"
    r"(?:(?:overall|total|final|first|last|opening|closing|drop-off|pickup|start|end|daily|weekly) )?"
    r"(?:counts?|totals?|dates?|times?|amounts?|numbers?|prices?|"
    r"quantities|quantity|hours?|names?|locations?|reasons?|figures?|percentages?)"
)
_QUANTITY = re.compile(
    rf"(^|, | and | then )give (?=(?:{_MEASURE}(?: of [\w-]+s(?: taken [\w-]+)?)?"
    rf"|(?:{_MEASURE}|the [\w-]+), (?:[\w-]+ )?(?:limit|{_MEASURE}) and "
    rf"(?:{_MEASURE} for (?:the |each |a )?[\w-]+|instructions for (?:[\w-]+ )?[\w-]+s)"
    rf"(?: in {_LENGTH} words(?: or fewer)?)?)$)",
    re.IGNORECASE,
)
_GROUP = re.compile(
    r"(?:break (?:the |all )?(?:[\w-]+ )?[\w-]+s down|"
    r"(?:group|classify) (?:the |all )?(?:[\w-]+ )?[\w-]+s) by "
    r"(?:type|date|name|category|year|month|day|time|location|status|size|price|source|region)",
    re.IGNORECASE,
)
_ANSWER = re.compile(
    rf"answer (?:{_LENGTH} )?(?:common |frequent )?questions? about (?:the )?[\w-]+",
    re.IGNORECASE,
)
_ATTRIBUTION = re.compile(
    r"naming the (?:responsible )?(?:person|author|owner|speaker|participant)"
    r"(?: only where the (?:log|record|report|text|source|document|table|note|notice)"
    r" (?:says|states|shows|records) who (?:it is|they are))?",
    re.IGNORECASE,
)


def _facts(text):
    """Distinguish an imperative from a reported fact or requested field."""
    text = _PAST_DAY.sub(r"\1 dated \2", text)
    if _QUANTITY.search(text):
        text = _QUANTITY.sub(r"\1include ", text)
        text = re.sub(r"(?i) and instructions for ", " and guidance for ", text)
    prefix, comma, tail = text.rpartition(", ")
    if comma and _ATTRIBUTION.fullmatch(tail):
        text = prefix + comma + re.sub(r"(?i)\bsays\b", "states", tail)
    text = re.sub(
        r"(?i)^(read (?:the )?(?:data|facts|information) )?from (?:the )?(?:two|both|attached|supplied|input) files$",
        r"\1from attachments",
        text,
    )
    text = re.sub(
        r"(?i)\b(reason|date|amount|cost) (?:of|for) (?:the |each |a )?return$",
        r"\1 for that transaction",
        text,
    )
    # A reported capability inside a question about an object. Do not
    # interpret an instruction to put content on another surface this way.
    text = re.sub(
        r"(?i)\b(explain|describe|state) what (the (?:[\w-]+ ){1,3})can put on (an? [\w-]+)$",
        r"\1 what \2can include on \3",
        text,
    )
    return text


def _content_view(clause, *, initial_description):
    """Disambiguate only words with a local content or source role."""
    clause = re.sub(
        r"(?i)\b(?:contact (?:details|information)|e-?mail addresses?|e-?mail address|per share)\b",
        "field",
        clause,
    )
    clause = re.sub(
        r"(?i)\b(the|a|each) provided (?=§|data\b|sources?\b|attachments?\b)",
        r"\1 supplied ",
        clause,
    )
    clause = re.sub(rf"\b{_LENGTH}[ -]sentences?\b", "length", clause, flags=re.IGNORECASE)
    clause = re.sub(
        r"\b(what|which) (\w+) (is|are) in them\b", r"\1 \2 \3 inside", clause, flags=re.IGNORECASE
    )
    clause = re.sub(r"(?i)\bprovided in (?=§)", "supplied in ", clause)
    clause = _facts(clause)
    # Count and time limits describe the requested content.
    clause = re.sub(
        rf"\b({_LENGTH} (?:words|lines|bullets|paragraphs)) or (?:fewer|less)\b",
        r"\1 maximum",
        clause,
        flags=re.IGNORECASE,
    )
    clause = re.sub(
        r"\b(what changed|departures|events) after (?=noon\b|midnight\b|\d{1,2}:\d\d\b)",
        r"\1 past ",
        clause,
        flags=re.IGNORECASE,
    )
    clause = re.sub(
        r"\b(that|which) leave (?=(?:at|from|early|late)\b)",
        r"\1 depart ",
        clause,
        flags=re.IGNORECASE,
    )
    # A positional reference in an instruction to scan a named source.
    if re.match(r"(?:check|look|search) for ", clause, re.IGNORECASE):
        clause = re.sub(
            r"\blater(?= in (?:the )?(?:[\w'’-]+ ){0,4}(?:log|document|record|text|file|report|table|book) in §$)",
            "further",
            clause,
            flags=re.IGNORECASE,
        )
    # A factual field or a bounded description, never a second deliverable.
    factual = re.fullmatch(
        r"give (?:the )?(?:old and new|current|latest|revised|exact) "
        r"(?:times?|dates?|amounts?|numbers?|locations?)"
        r"(?: for (?:any |the )?[\w-]+s(?: moved (?:earlier|later))?)?(?:, using § .*)?",
        clause,
        re.IGNORECASE,
    )
    # Only the first content sentence after a bare filename can describe
    # the output for an audience. Later requests may add another deliverable.
    if factual or (
        initial_description
        and re.match(
            rf"give the (?:[\w-]+ ){{1,3}}a length {_FORM} (?:of|about|that|on) ",
            clause,
            re.IGNORECASE,
        )
    ):
        clause = "Include " + clause[5:]
    return clause


# "Check" can introduce a dependency, an instruction to another person,
# or an evidence comparison. Require a complete factual object or relation.
_FACT = (
    r"(?:(?:the|each|both|all|any) )?"
    r"(?:(?:original|current|updated|revised|new|old|final|correct|reported|attached|provided|scheduled|effective|actual|start|end) )?"
    r"(?:times?|hours?|dates?|values?|numbers?|counts?|amounts?|quantities|quantity|"
    r"timetables?|schedules?|prices?|fares?|rules?|locations?|names?|addresses|address|"
    r"entries|results?|facts?|data|evidence|sources?|records?|details?|corrections?|"
    r"updates?|changes?|spelling|accuracy|answers?|text|colors?|shades?|§)"
)
_ACCURACY = re.compile(
    rf"(?:that )?{_FACT} (?:is|are) (?:correct|accurate|complete|present|included|consistent|exact)"
    rf"|(?:that )?{_FACT} (?:matches|match|agrees with|agree with) {_FACT}",
    re.IGNORECASE,
)
_READ = re.compile(
    rf"(?:for )?{_FACT}(?: against (?:{_FACT}|the [\w’'-]+['’]s [\w-]+(?= in §)))?"
    r"(?: (?:in|from|against|using|with) §)?"
    r"|for [\w-]+ further in (?:the )?(?:[\w'’-]+ ){0,4}(?:log|document|record|text|file|report|table|book) in §",
    re.IGNORECASE,
)


# Distinguish the object of a source or content directive from a
# second instruction, even when the directive itself is unambiguous.
def _reference(lead):
    if "§" in lead:
        # Literal membership and the read relation are checked separately.
        # A real path cannot legitimize an unrelated prefix.
        return bool(
            re.match(
                r"(?i)^(?:use|using|read|from) (?:"
                r"(?:(?:only|the|attached|supplied|provided|original|updated|revised|new|old|file|both|two) )*"
                r"|(?:the )?(?:data|information|facts|times|values) (?:supplied )?(?:in|from) )§",
                lead,
            )
        )
    return bool(
        re.fullmatch(
            r"(?i)(?:use|read|omit|using|from) (?:(?:only|all|the|both|these|our|my|\d+|of|"
            r"attached|supplied|provided|available|input|data|text|accompanying|original|source|"
            + "|".join(_COUNTS)
            + r") )*"
            r"(?:attachments?|sources?|data|guidelines|records?|reports?|logs?|evidence|text|"
            r"documents?|instructions|files?|information|notes?|tables?|schedule|timetable|references?)(?: from attachments| as sources| for (?:the |a )?summary)?",
            lead,
        )
    )


def _content_object(lead):
    # Treat the object as a unit whether it follows a content verb or
    # the initial "with". A qualifier needs a role in its own right.
    if re.fullmatch(
        r"(?i)list (?:just those in a (?:short |brief )?(?:note|summary|list)|"
        r"each (?:[\w-]+ )?[\w-]+ in (?:time|date|alphabetical|chronological) order"
        r"(?: with its (?:[\w-]+ )?[\w-]+)?)",
        lead,
    ):
        return True
    if form := re.match(
        rf"(?i)with (?:a |an |the )?(?:short |brief |quick |concise )?{_FORM} ", lead
    ):
        topic = lead[form.end() :]
        if _audience(topic):
            return True
        if re.match(r"(?i)(?:of|about|on) ", topic):
            return bool(
                re.fullmatch(
                    r"(?i)(?:of|about|on) (?:the )?(?:(?:provided|supplied|original|revised|departure|arrival|updated|current) )?"
                    r"(?:data|facts|figures|times|results|corrections|prices|changes|schedule|differences|departures|fares|totals|costs|records|values)"
                    r"(?: in bullet points| in §)?",
                    topic,
                )
            )
    lead = re.sub(r"(?i)^(?:with|containing|list) ", "include ", lead)
    if re.fullmatch(
        rf"(?i)include (?:the )?(?:[\w-]+ ){{1,3}}a length {_FORM} (?:of|about|that|on) "
        r"(?:the )?(?:[\w-]+ ){0,2}[\w-]+",
        lead,
    ):
        return True
    if re.fullmatch(rf"(?i)include {_MEASURE}(?: of [\w-]+s(?: taken [\w-]+)?)?", lead):
        return True
    # A short noun phrase, optionally followed by a value, a source or
    # a format. Unclassified modifiers are not part of that object.
    return bool(
        re.fullmatch(
            r"(?i)include (?:(?:the|a|an|any|each|all|all the|both|its) )?"
            r"(?:(?:new|updated|revised|old|final|correct|effective|exact|unchanged|collection|opening|closing|"
            r"start|end|departure|arrival|original|current|unfinished|short|brief|reported|total|initial) ){0,2}[\w’-]+"
            r"(?: of (?:the )?(?:[\w’-]+|[$£€]?\d+(?:\.\d+)?)| from (?:§|attachments)|"
            r" \d+(?:\.\d+)?| field|"
            rf" in (?:plain text|bullet points|plain language|order|length|chronological order|{_LENGTH} (?:words?|lines?|length)))?",
            lead,
        )
    )


def _description(lead):
    """A content verb needs a bounded object even after a valid order."""
    head = re.match(
        r"(?i)(?:summari[sz]e|state|mention|explain|describe|identify|highlight|say|"
        r"note|specify|cover|omit|leave out|focus on|start with|call out) ",
        lead,
    )
    if not head:
        return False
    obj = lead[head.end() :]
    if re.fullmatch(
        r"(?i)(?:what changed(?: past (?:noon|midnight|\d+:\d+) between §)?|"
        r"what the (?:[\w-]+ ){1,3}can include on an? [\w-]+|"
        r"the (?:first |last )?[\w-]+ that has changed|"
        r"any (?:[\w-]+ )?[\w-]+s that now require an? (?:[\w-]+ )?[\w-]+)",
        obj,
    ):
        return True
    return obj == "§" or _content_object("include " + obj)


def _audience(value):
    """Bound the audience or intended use, including a short participial description."""
    return bool(
        re.fullmatch(
            r"(?i)for (?:(?:a|an|the|our|my) )?(?:"
            r"(?:(?:morning|afternoon|evening|night|next|current|new|incoming|outgoing|local) )?"
            r"(?:team|staff|shift|newsletter|visitors?|users?|drivers?|volunteers?|riders?|"
            r"readers?|audience|customers?|guests?|families|parents?|passengers?|people|person)"
            r"(?: (?:attending|collecting|answering|making|joining|taking|visiting|using|handling) (?:[\w'’-]+ ){0,4}[\w'’-]+)?"
            r"|(?:[\w'’-]+ ){0,2}(?:door|board|display|noticeboard|counter|entrance|desk))",
            value,
        )
    )


def _opening(lead):
    if description := _DESCRIPTION.match(lead):
        tail = lead[description.end() :].strip()
        if not tail or _audience(tail):
            return True
        if re.match(r"(?i)^(?:of|about|on) ", tail):
            return _content_object("include " + tail.split(" ", 1)[1])
        if re.match(r"(?i)^(?:with|containing) ", tail):
            return _content_object(tail)
        return _reference(tail) if re.match(r"(?i)^(?:from|using) ", tail) else False
    if _STYLE.fullmatch(lead) or _audience(lead):
        return True
    if re.fullmatch(rf"(?i)in {_LENGTH} (?:words|lines|bullets|paragraphs)(?: maximum)?", lead):
        return True
    if re.match(r"(?i)based on ", lead):
        return _reference("from " + lead[9:])
    return False


def _directive(lead):
    """Every verb must account for its complete argument."""
    if re.match(r"(?i)keep ", lead):
        return bool(
            re.fullmatch(
                rf"(?i)keep (?:(?:[\w-]+ ){{1,3}}(?:private|anonymous|confidential)|"
                rf"(?:it |this |the (?:{_FORM}|answer|text|wording|tone) )?"
                rf"(?:short|brief|concise|simple|plain|exact|clear|the [\w-]+s|"
                rf"(?:(?:under|below) )?{_LENGTH} (?:words?|lines?|paragraphs?)|"
                rf"(?:the )?(?:original|same|exact|current|final|updated) [\w-]+|only (?:the )?[a-z]+))",
                lead,
            )
        )
    if head := re.match(r"(?i)(check|verify|ensure) ", lead):
        statement = lead[head.end() :]
        return bool(
            _ACCURACY.fullmatch(statement)
            or (head[1].lower() != "ensure" and _READ.fullmatch(statement))
        )
    if re.match(r"(?i)(?:use|read|using|from) ", lead):
        return _reference(lead)
    if re.match(r"(?i)(?:include|with|containing|list) ", lead):
        return _content_object(lead)
    if re.match(r"(?i)(?:break|group|classify|answer) ", lead):
        return bool(_GROUP.fullmatch(lead) or _ANSWER.fullmatch(lead))
    if head := re.match(r"(?i)(?:compare|search for|look for|find) ", lead):
        obj = lead[head.end() :]
        return bool(
            _READ.fullmatch(obj)
            or re.fullmatch(
                r"(?i)(?:the |both )?(?:fares|amounts|dates|times|results|values|prices|totals|figures|sources|attachments|schedules)",
                obj,
            )
            or re.fullmatch(
                r"(?i)(?:any |all )?[\w-]+s in § that depart at least [\w-]+ (?:minutes?|hours?) earlier than in §",
                obj,
            )
        )
    if re.match(r"(?i)treat ", lead):
        return bool(
            re.fullmatch(
                r"(?i)treat § as (?:the )?(?:current |original |final )?(?:schedule|version|source|reference|baseline|revision)",
                lead,
            )
        )
    if re.match(r"(?i)(?:limit it to|base it on) ", lead):
        return _reference("from " + lead.split(" ", 3)[-1])
    return _description(lead)


def _coordinated(value):
    """Allow a list of facts or another recognized instruction."""
    parts = re.split(_JOIN, value)
    for i in range(0, len(parts), 2):
        lead = parts[i].strip()
        if not lead:
            continue
        if allocation.requested_edit(lead, []) or _EDIT.match(lead):
            return False
        if (
            re.fullmatch(r"(?i)(?:keep (?:it|this)|limit it)", lead)
            and i + 2 < len(parts)
            and parts[i + 1].lower() == "to"
        ):
            continue
        if re.search(r"(?i)\battachments?\b", lead) and not (
            re.match(r"(?i)(?:use|read|using|from|compare) ", lead)
            or lead.lower().endswith(" from attachments")
        ):
            return False
        if re.search(r"(?i) using (?!§)", lead):
            return False
        if _HEAD.match(lead) or (not i and re.match(r"(?i)(?:with|using|containing|from) ", lead)):
            if not _directive(lead):
                return False
            continue
        if not i:
            if not _opening(lead):
                return False
            continue
        # A new imperative must describe the same output or a source.
        joiner = parts[i - 1].lower()
        if joiner in ("then", "please", "also"):
            return False
        if joiner == "to":
            if (
                i == 2
                and _DESCRIPTION.fullmatch(parts[0].strip())
                and re.match(r"(?i)^(?:the )?\w+ who ", lead)
            ):
                continue
            if re.fullmatch(r"(?i)(?:use|load|read|collect|take|bring|include|list)", lead):
                continue
            if re.fullmatch(rf"(?i){_LENGTH} (?:words?|lines?|paragraphs?|bullets?|length)", lead):
                continue
            return False
        # Source lists and factual lists are not new commands. In particular,
        # the mere presence of an input cannot confer an editing role.
        if re.match(
            r"(?i)^(?:using |based on )?(?:(?:the|original|revised|updated|new|old) )*§", lead
        ):
            continue
        if re.match(r"(?i)(?:use|using|read|from|compare) ", parts[0].strip()) and not any(
            _HEAD.match(p.strip()) for p in parts[2:i:2]
        ):
            return False
        if _ATTRIBUTION.fullmatch(lead) or re.fullmatch(
            r"(?i)(?:how many [\w-]+|(?:what|which) [\w-]+(?: (?:is|are) inside| (?:the )?[\w-]+ can [\w-]+)?)",
            lead,
        ):
            continue
        if not _list_item(lead):
            return False
    return True


def _list_item(lead):
    """A noun phrase may extend a list. A preposition alone is not enough."""
    if re.fullmatch(r"(?i)(?:time|date|location|price|number|cost) of (?:the )?[\w-]+", lead):
        return True
    if re.fullmatch(
        r"(?i)(?:box|size|weight|capacity|age|time|word|page|length|price|quantity|speed) limit",
        lead,
    ):
        return True
    if re.match(rf"(?i)^(?:an? |the )?(?:[\w-]+ ){{0,2}}{_FORM}\b", lead):
        return False
    if re.fullmatch(r"(?i)(?:the )?[\w-]+s (?:that|which) [\w-]+(?: [\w’-]+)? dated \w+", lead):
        return True
    if re.fullmatch(r"(?i)(?:the |both )[\w-]+ [\w-]+s", lead):
        return True
    if re.fullmatch(
        rf"(?i)guidance for (?:[\w-]+ )?[\w-]+s(?: in {_LENGTH} words(?: maximum)?)?", lead
    ):
        return True
    if re.fullmatch(
        r"(?i)(?:the )?(?:(?:start|end|current|new|old|final|revised|exact|updated|total|first|last|correct|effective|original) )?"
        r"(?:times?|amounts?|dates?|locations?|rooms?|reasons?|prices?|addresses|counts?|names?) "
        r"for (?:the|a|an|any|that|each) (?:[\w’-]+ ){0,4}[\w’-]+",
        lead,
    ):
        return True
    # A bare unknown word after "and" may be an imperative. Require a
    # determiner, a plural list member, or an identified field.
    return bool(
        re.fullmatch(
            rf"(?i)(?:the |start |end |current |new |old |final |revised |exact |updated |total |first |last |correct |effective |original )[\w’-]+"
            rf"|[\w’-]+s|{_MEASURE}|quantity|address|duration|role|room|color|shade|field|route",
            lead,
        )
    )


def _placement(value):
    """Allow source, ordering and format qualifiers, not arbitrary channels."""
    for match in re.finditer(r"(?i)\b(in|on|by|at|through|over|into|onto|within) ", value):
        word = match[1].lower()
        prefix = value[: match.start()].lower()
        tail = value[match.end() :]
        if word in ("in", "on") and tail.startswith("§"):
            continue  # _source_roles checks this span separately
        if word == "in":
            if _STYLE.fullmatch(value[match.start() :]):
                continue
            if re.fullmatch(
                rf"(?i)(?:under |about |at most )?{_LENGTH} (?:words?|lines?|bullets?|paragraphs?|length)(?: maximum)?(?:, .*)?",
                tail,
            ):
                continue
            if re.match(
                r"(?i)^(?:time|date|alphabetical|chronological|reverse) order(?: with |,|$)", tail
            ):
                continue
            if prefix.endswith("further ") and tail.endswith(" in §"):
                continue
            if re.fullmatch(
                r"(?i)(?:plain text|bullet points|order|length|(?:a |an )?(?:short |brief )?(?:note|list|table|paragraph|summary))",
                tail,
            ):
                continue
        if (
            word == "on"
            and _DESCRIPTION.fullmatch(prefix.strip())
            and re.fullmatch(
                r"(?i)the (?:(?:revised|updated|new|current|final) )?(?:fares|rates|prices|changes|times|results|differences|schedule|data)",
                tail,
            )
        ):
            continue
        if word == "on" and prefix.endswith(("based ", "base it ", "can include ")):
            continue
        if word == "at" and re.match(
            r"(?i)^least [\w-]+ (?:minutes?|hours?) (?:earlier|later)\b", tail
        ):
            continue
        if word == "by" and _GROUP.fullmatch(
            re.split(_JOIN, prefix)[-1].strip() + " by " + re.split(_JOIN, tail)[0].strip()
        ):
            continue
        return False
    return True


_COUNTS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
]


_QUANTIFIED = re.compile(
    r"\b(\w+)(?: of)?(?: (?:the|our|my|these|provided|supplied|attached|input|data|text|"
    r"source|original|available|accompanying))* "
    r"(?:files?|attachments?|sources?|logs?|references?|tables?|notes?|documents?|"
    r"records?|reports?|guidelines|schedules?|timetables?)\b",
    re.IGNORECASE,
)


def _source_counts(clause, source_count):
    for match in _QUANTIFIED.finditer(clause):
        word = match[1].lower()
        if word in ("first", "second", "third", "fourth", "fifth", "sixth", "last") or re.fullmatch(
            r"\d+(?:st|nd|rd|th)", word
        ):
            return False
        if word == "both":
            word = "two"
        if word in _COUNTS:
            word = str(_COUNTS.index(word))
        if word.isdecimal() and word != str(source_count):
            return False
    return True


def directions(text, *, source_count, check=False):
    """Return a private scope view, or None if an instruction is ambiguous."""
    parts = re.split(r"(?:[!;\n]+|(?<!\d)\.|\.(?!\d))\s*", text)
    view = []
    for index, raw in enumerate(parts):
        clause = " ".join(raw.split())
        if not clause:
            continue
        if not _source_counts(clause, source_count):
            return None
        if index == 0 and not check:
            if not (
                re.match(r"(?:with|using|from|for|containing|based on) ", clause, re.IGNORECASE)
                or _STYLE.fullmatch(clause)
                or (
                    (description := _DESCRIPTION.match(clause))
                    and re.match(
                        r"(?i)^(?:$|[,]| (?:about|on|to|from|using|for|with|of|based|containing|and|that) )",
                        clause[description.end() :],
                    )
                )
            ):
                return None
        elif check and not index:
            if not re.match(r"(?:check|verify|ensure|include|keep|list) ", clause, re.IGNORECASE):
                return None
        elif re.fullmatch(
            r"(?:do not|don['’]t) (?:speculate|guess)(?: about (?:the )?\w+)?",
            clause,
            re.IGNORECASE,
        ):
            clause = "Omit speculation"
        elif re.match(
            rf"in {_LENGTH} (?:words|lines|bullets|paragraphs)(?: or (?:fewer|less))?, ",
            clause,
            re.IGNORECASE,
        ):
            if not _HEAD.match(clause.split(", ", 1)[1]):
                return None
        elif not _HEAD.match(clause):
            return None
        value = _content_view(
            clause, initial_description=not check and index == 1 and not parts[0].strip()
        )
        if _ACTION.search(value) or not _source_roles(value) or not _placement(value):
            return None
        if not _coordinated(value):
            return None
        view.append(value)
    return ". ".join(view)
