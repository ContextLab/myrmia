"""Classify the rest of a direct attachment order, without changing any messages."""

import re

from . import allocation, resources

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
    r"give|say|call out|search for) ",
    re.IGNORECASE,
)
# The same restrictions apply inside the leading sentence, a coordinated
# direction and a separate check. Commands can be joined without punctuation.
_ACTION = re.compile(
    r"\b(?:write|create|make|save|produce|generate|export|copy|send|deliver|publish|"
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
    rf"(?:other|extra) (?:[\w-]+ ){{0,3}}(?:version|file|document|{_FORM})s?|versions|"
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
    factual = re.match(
        r"give (?:the )?(?:old and new|current|latest|revised|exact) "
        r"(?:times?|dates?|amounts?|numbers?|locations?)\b",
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
    r"(?:[\w'’-]+|§)"
)
_ACCURACY = re.compile(
    rf"(?:that )?{_FACT} (?:is|are) (?:correct|accurate|complete|present|included|consistent|exact)"
    rf"|(?:that )?{_FACT} (?:matches|match|agrees with|agree with) {_FACT}",
    re.IGNORECASE,
)
_READ = re.compile(
    rf"(?:for )?{_FACT}(?: against (?:{_FACT}|the [\w’'-]+['’]s [\w-]+))?"
    r"(?: (?:in|from|against|using|with) §)?"
    r"|for [\w-]+ further in (?:the )?(?:[\w'’-]+ ){0,4}(?:log|document|record|text|file|report|table|book) in §",
    re.IGNORECASE,
)


def _coordinated(value):
    """Allow a list of facts or another recognized instruction."""
    parts = re.split(_JOIN, value)
    for i in range(0, len(parts), 2):
        lead = resources.lead(parts[i])
        if not lead:
            continue
        lead = re.sub(r"(?i)^(?:(?:first|next|finally|\w+ly) )+", "", lead)
        if allocation.requested_edit(lead, []) or _EDIT.match(lead):
            return False
        if (
            re.fullmatch(r"(?i)keep (?:it|this)", lead)
            and i + 2 < len(parts)
            and parts[i + 1].lower() == "to"
        ):
            continue
        if re.match(r"(?i)keep ", lead) and not re.match(
            rf"(?i)keep (?:it |this |the (?:{_FORM}|answer|text|wording|tone) )?"
            rf"(?:short|brief|concise|simple|plain|exact|clear|the [\w-]+s$|under |below |to |{_LENGTH} |"
            rf"(?:the )?(?:original|same|exact|current|final|updated) |only (?:the |[a-z]+s?$))",
            lead,
        ):
            return False
        if head := re.match(r"(?i)(check|verify|ensure) ", lead):
            statement = lead[head.end() :]
            if not _ACCURACY.fullmatch(statement) and (
                head[1].lower() == "ensure" or not _READ.fullmatch(statement)
            ):
                return False
        if not i or _HEAD.match(lead):
            continue
        # A new imperative must describe the same output or a source.
        joiner = parts[i - 1].lower()
        if joiner in ("then", "please", "also"):
            return False
        if joiner == "to":
            if re.match(
                r"(?i)^(?:(?:the )?\w+ who |(?:use|load|read|collect|take|bring|include|list)$)",
                lead,
            ):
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
        if re.match(r"(?i)^(?:how|what|which|where|who|why|whether|including) ", lead):
            continue
        if re.match(rf"(?i)^(?:an? |the )?(?:[\w-]+ ){{0,2}}{_FORM}\b", lead):
            return False
        if re.fullmatch(r"(?i)(?:the |both )[\w-]+ [\w-]+s", lead):
            continue
        if not re.fullmatch(
            r"(?i)(?:the )?(?:(?:start|end|current|new|old|final|revised|exact|updated|total|first|last|correct|effective|original) )?"
            r"[\w’-]+(?: (?:for|of|in|at|on|from) .+)?",
            lead,
        ):
            return False
    return True


# Inspect the original clause before any content-only phrases are masked.
# An additional deliverable, channel, recipient or condition changes scope.
_CONFLICT = re.compile(
    r"\b(?:print[- ]?outs?|photo[- ]?cop(?:y|ies)|hard[- ]?cop(?:y|ies)|duplicates?|"
    r"stand[- ]?alone|as (?:its|their) own|accompanying (?:document|file|memo)|"
    r"respond|(?:removed|deleted) from|"
    r"assuming|should|in the event|fortnights?|(?:business|calendar) days?|"
    r"for (?:creation|completion|writing) (?:this|next))\b",
    re.IGNORECASE,
)
_PAIR = re.compile(
    r"\b(?:both|two|2) (?:of )?(?:(?:the|my|attached|supplied|provided) )*"
    r"(?:attachments|files|sources)\b",
    re.IGNORECASE,
)


def directions(text, *, source_count, check=False):
    """Return a private scope view, or None if an instruction is ambiguous."""
    parts = re.split(r"(?:[!;\n]+|(?<!\d)\.|\.(?!\d))\s*", text)
    view = []
    for index, raw in enumerate(parts):
        clause = " ".join(raw.split())
        if not clause:
            continue
        if _CONFLICT.search(clause) or (source_count != 2 and _PAIR.search(clause)):
            return None
        if re.search(r"(?i)\bgive\b", clause) and re.search(
            r"(?i)\bto (?:the |a )?\w+ who\b", clause
        ):
            return None
        if index == 0 and not check:
            if not (
                re.match(r"(?:with|using|from|for|containing|based on) ", clause, re.IGNORECASE)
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
        if _ACTION.search(value) or not _source_roles(value):
            return None
        if not _coordinated(value):
            return None
        view.append(value)
    return ". ".join(view)
