"""Corroborate a single unresolved destination. Never grant scope from a plan."""

import json
from pathlib import Path
import re
import unicodedata

from . import allocation, artifacts, file_sets, planning, project, resources

# Archived experiment. Previously linked assignments keep their saved name.
VERSION = 0
_DATA = re.compile(r"(?<![\w./-])(?:[\w.+-]+@[\w-]+(?:\.[\w-]+)+|[$£€]\d+\.\d{2}(?![\w/.-]))")
_PATH = re.compile(r"(?<![\w./\\:-])" + resources.FILE_TOKEN, re.I)
_SCOPE = re.compile(
    r"(?i)\b(?:wait|ignore|hold off|stop(?=$|[.!?]| now| writing| there)|pause|"
    r"not(?! (?:include|add|mention)\b)|\w+n['’]t|no(?! (?:other sections?|content from|trailing blank|duplicates?)\b)|"
    r"without(?! (?:a )?(?:trailing )?blank line\b)|skip|abandon|second thought|never mind|inline|"
    r"check with|consult me|let me|before|hold|allow\w*|proceed|directly here|just (?:answer|reply|respond)|"
    r"back|return|send|resend|forward|attach|deliver (?:it|them|that|those)|"
    r"(?:save|write|copy|edit|replace|update|overwrite|change|modify|revise) (?:it|them|that|those)|"
    r"(?:in|into|over|to|onto) (?:it|them|that file|those files)|"
    r"here|upon|request|only (?:show|save|write|create|display)|"
    r"preview|sample|prompt|template|illustration|back[- ]?up|duplicate copy|extra copy|"
    r"existing|feedback|instructions?|tutorial|alternativ\w*|ok(?:ay)?|sign[ -]?off|green light|give the word|but|after (?:I|we|you|the user)|"
    r"(?:answer|reply|respond) (?:only|directly|in (?:the )?conversation)|"
    r"permission|approv\w*|confirm\w*|consent|authori[zs]\w*|agree\w*|go[- ]ahead|"
    r"chat|respond here|answer here|"
    r"reply here|only (?:once|after|when)|pending|until|once (?:I|we|you)|"
    r"when (?:I|we|you)|subject to|cancel|disregard|scratch that|forget (?:it|that)|"
    r"additional|another|second (?:copy|output|file)|also (?:write|save|deliver|return|provide|create|include|supply|give)|"
    r"files|instead of|originally|previously|file called|copy (?:called|named)|"
    r"zip|pdf|workbook|spreadsheet|app|website|dashboard|html)\b"
)
# Do not promote conditional directions, earlier speech or examples. This
# intentionally declines uncertain requests without changing their old route.
_CONFLICT = re.compile(
    r"(?i)\b(?:example|e\.g|instead|actually|cancel|unless|if|"
    r"ask|beforehand|might|maybe|perhaps|suppose|imagine|said|says|suggested|"
    r"sentences?|phrases?|translat\w*|(?:this|following|below) (?:text|passage|excerpt|line)|"
    r"quoted?|advice|explain how|how (?:can|do|should|to)|instructions? (?:say|read)|"
    r"for instance|previously|formerly|already|used to|old file|existing|forgot|"
    r"in[ -]place|overwrite|append|rename|replace|delete|edit|modify|patch|"
    r"download|upload|button|website|in chat|reply here|only reply|either|or|"
    r"another file|second file|both files|new files|additional file|separate file|"
    r"don['’]t|do not|never|avoid|without (?:writing|saving|creating))\b"
)
# Match an imperative in its original sentence. In particular, a lone
# preposition or a reference to data “in” a file cannot bind that file.
_START = r"(?i)^(?:(?:please|just|can you|could you|would you)\s+)*"
_NAME = re.compile(
    _START + r"(?:"
    r"(?:use [^!?;\n]{1,100} and )?(?:call|name) (?:the |this |our )?(?:new )?(?:file|output|result)|"
    r"(?:the |my |our )?(?:new |output )file (?:should|must) be (?:named|called)|"
    r"save [^.!?;\n]{1,100} under the name)\s+$"
)
_SAVE = re.compile(
    _START + r"(?:(use [^.!?;\n]{1,100} to )?)save "
    r"((?:[\w'-]+ +){1,18})in $"
)
# The drafter must assign the file an output role, independently of the
# original wording. An ambiguous second mention also causes fallback.
# Keep the object a short noun phrase. A link such as "of the file
# named" or "according to" can turn a destination into source material.
_DELIVERY = re.compile(
    r"(?i)\b(?:write|save|create|produce|export|deliver|generate|output|extract|copy|put) "
    r"(?:the file |a file |(?:[\w'-]+ ){0,12}(?:as|to|into) |(?:(?:a|the) )?(?:new |output )?file (?:named|called) )?$"
)
_SOURCE_LINK = re.compile(
    r"(?i)\b(?:of|from|in|about|using|according|based|on|per the|see|read|under|with|"
    r"source|input|attached|existing|shown|found|stored|listed|mentioned|contained|appearing|named|called)\b"
)
_RETRACT = re.compile(
    # Allow content exclusions, but abstain on a general denial.
    r"(?i)\b(?:do not|don['’]t|must not|never|no need to|avoid) "
    r"(?!(?:include|add|mention)\b)|"
    r"\b(?:do not|don['’]t|must not|never|no need to|avoid|without) "
    r"(?:\w+ ){0,3}(?:file|make|save|write|produce|deliver|return|provide|create|export|generate|output|use|name)\w*\b"
    r"|\b(?:should|unless|if|may|permission|ask|explain how|how to|in chat|reply only|instead|already exists|rename|overwrite|in[ -]place)\b"
)


# A second destination need not have a suffix. Treat path separators and
# extensionless names in delivery positions as uncertainty, never evidence.
_EXTRA = re.compile(
    r"""(?i)\b(?:as|named|called|file|write|save|create|deliver|to|under|in|into|output|copy) +"""
    r"""([`"“‘'])([^`"“”‘’']+?)[`"”’']"""
)


_EXPLICIT_TARGET = re.compile(
    r"(?i)\b(?:named|called|(?:file|copy|duplicate|version|output) (?:in|as|to|under|at|into)|"
    r"(?:call|name) (?:(?:the|this|our) )?(?:new )?(?:file|output|result)|"
    r"under the name|(?:create|deliver|save|write|make) (?:a |the )?(?:new )?file) +"
)
_UNSUPPORTED = re.compile(
    r"\b(?:[\w-]+\.\d+[^\s.,]*[a-zA-Z]|"
    r"(?i:write|save|create|deliver|output|file|to|in|into|as) [A-Z][A-Z0-9_-]{1,})"
    r"(?=[.,;:]?(?:\s|$))"
)


def extra_target(text):
    # Require a recognized path directly after every explicit naming marker.
    # A recognized path still has to pass the separate name and role checks.
    for marker in _EXPLICIT_TARGET.finditer(text):
        tail = text[marker.end() :]
        tail = re.sub(r"(?i)^(?:called|named|as|in|at|to|under|into|the name) ", "", tail, count=1)
        if not _PATH.match(tail, int(tail.startswith(("`", '"', "'")))):
            return True
    return _UNSUPPORTED.search(text) or any(not Path(m[2]).suffix for m in _EXTRA.finditer(text))


def veto(text, rule):
    # Only the negative screen folds whitespace. All path matches and the
    # offsets that identify their source come from the untouched strings.
    folded = " ".join(text.split())
    return (
        any(c in text for c in ("?", "/", "\\"))
        or extra_target(folded)
        or _SCOPE.search(folded)
        or rule.search(_DATA.sub(" ", folded))
    )


def mentions(text):
    # Quoted filenames can themselves contain addresses or prices. Return
    # only matches on the original string, preserving spelling and offsets.
    data = iter(_DATA.finditer(text))
    value = next(data, None)
    found = []
    for m in _PATH.finditer(text):
        while value and value.end() <= m.start():
            value = next(data, None)
        if value and value.start() <= m.start() and m.end() <= value.end():
            # A quoted address or an address in a naming position could
            # itself be a literal path. Only ignore ordinary inline data.
            prefix = text[max(0, value.start() - 48) : value.start()]
            if not prefix.endswith(("`", "'", '"', "“", "‘")) and not re.search(
                r"(?i)\b(?:save|create|write|name|file|output|result|named|called|to|as|into|in)\s+$",
                prefix,
            ):
                continue
        found.append(m)
    return found


def complete(text, m):
    start, end = m.span()
    quote = text[start - 1] if start else None
    if quote in ("`", "'", '"'):
        if text[end : end + 1] != quote:
            return False
        start -= 1
        end += 1
    return (not start or text[start - 1].isspace() or text[start - 1] in "([{") and bool(
        re.match(r"(?:[.,:;!?)]*(?:\s|$))", text[end:])
    )


def before(text, match):
    return text[: match.start()].rstrip("`'\"")


def attachment_order(goal, check, name, sources):
    """Verify an existing intake match. Neither a review nor a plan can grant it."""
    from . import delivery_choice, delivery_scope

    fields = [goal] + ([check] if check else [])
    if not delivery_choice.literal(goal, name, sources):
        return False
    # Keep the affirmative syntax short. Do not promote a later mention of
    # a name, a source reference, or a partial path into an output.
    order = re.match(
        r"(?i)^\s*(?:please\s+)?(?:write|create|save|make)\s+"
        r"(?:(?:me )?(?:a |the )?(?:new )?(?:plain text |text )?[\w-]+ (?:named|called|as) )?",
        goal,
    )
    if not order or not goal.startswith(name, order.end()):
        return False
    tail = goal[order.end() + len(name) :]
    if not re.match(
        r"(?i)(?:$|[.!](?:\s|$)|\s+(?:with|using|from|for|containing|based on)\s)", tail
    ):
        return False
    # Allow follow-up content and source constraints, not a second order.
    clauses = re.split(r"(?:[.!;]+(?=\s|$)|\n)\s*", tail)
    if any(
        c and not re.match(r"(?i)^(?:use|include|list|keep|read|omit)\s", c) for c in clauses[1:]
    ):
        return False
    allocation.check_group_fields([name], *fields)
    for field in fields:
        rest = tail if field == goal else field
        # Check complete mentions before screening words. A source such as
        # update.txt is data, not a request to update another file.
        paths = mentions(rest)
        if any(m[0] not in sources for m in paths):
            return False
        # A source list must finish its clause. Unrestricted trailing
        # prose could qualify or defer the entire instruction.
        for i, path in enumerate(paths):
            suffix = rest[path.end() :]
            if re.match(r"^(?:\s*$|[.!](?=\s|$))", suffix):
                continue
            if i + 1 == len(paths) or not re.fullmatch(
                r"(?i)(?:,\s*|\s+)(?:and\s+)?", rest[path.end() : paths[i + 1].start()]
            ):
                return False
        for m in reversed(paths):
            rest = rest[: m.start()] + " source " + rest[m.end() :]
        if field != goal and not re.match(
            r"(?i)^\s*(?:check|verify|ensure|include|keep|list)\s", field
        ):
            return False
        if any(
            allocation.requested_edit(resources.lead(part), [])
            for part in re.split(r"(?i)\b(?:and|then|also|please|to)\b|[,;.!?]\s+|\n", rest)
        ):
            return False
        if veto(field, _CONFLICT) or re.search(
            r"(?i)\b(?:write|create|make|save|produce|generate|export|copy|send|deliver|publish|"
            r"scratch|defer|withdraw|later|postpone|abort|retract|delay|nevermind|forget|"
            r"give|provide|supply|build|separate|signal|tomorrow|eventually|future|"
            r"condition(?:al)?|changed (?:my|our) mind|say yes|next (?:day|week|month|year)|"
            r"(?:on|this|next) (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|"
            r"show|draft first|first let|when|once|after|only (?:on|with)|provided that)\b",
            " ".join(rest.split()),
        ):
            return False
    return not delivery_scope.assess(fields, [name], [])


def user_direction(goal, match, inputs):
    if not complete(goal, match) or veto(goal, _CONFLICT) or "```" in goal:
        return False
    prefix = before(goal, match)
    if (
        "\n" in prefix
        or ":" in prefix
        or re.search(
            r'["“”`]|\b(?:said|wrote|reads|pasted|excerpt|source text|the following)\b',
            prefix,
            re.I,
        )
    ):
        return False
    rest = goal[match.end() :].lstrip("`'\"")
    if rest and not re.match(r"(?i)(?:[,.;!]| +for )", rest):
        return False
    clause = re.split(r"(?<=[.!?;])\s+|\n", prefix)[-1].lstrip()
    if _NAME.fullmatch(clause):
        # A command to name the file ends here. A leading file declaration
        # may also introduce the task that follows it.
        return bool(
            re.fullmatch(r"[.!]?\s*", rest)
            or (
                clause == prefix
                and re.search(r"(?i)file (?:should|must) be ", clause)
                and re.match(
                    r"(?i)[.!]\s+(?:please )?(?:make|draft|write|list|summari[sz]e|compile|combine|pull together|use|extract|compare|include|put|collect)\b",
                    rest,
                )
            )
        )
    # Accept an end, short purpose or formatting clause. Never turn an
    # arbitrary relative clause after "in NAME" into a new destination.
    if not re.match(
        r"(?i)^(?:$|[.!](?:\s|$)| for (?:[\w'-]+ ){0,7}[\w'-]+(?:[.!]|$)|"
        r", (?:one|with|using|copying|keeping|preserving|including|formatted) )",
        rest,
    ) or re.search(
        r"(?i)\b(?:attached|attachment|source|input|existing|upload(?:ed)?|which|enclosed|provided|supplied)\b",
        rest,
    ):
        return False
    save = _SAVE.fullmatch(clause)
    if not save:
        return False
    source, what = save.groups()
    if _SOURCE_LINK.search(what) or re.search(r"(?i)\b\w+(?:ed|ing) $", what):
        return False
    # A requested artifact, or content extracted from identified supplied
    # material, makes the final 'in' a location for the result.
    return bool(
        re.search(
            r"(?i)\b(?:list|section|note|report|summary|brief|guide|letter|draft|table|checklist|outline|copy|results?|answer|output|version|memo|it|them) $",
            what,
        )
        or (
            source
            and inputs
            and re.search(
                r"(?i)\b(?:window|entrance|times?|dates?|addresses?|numbers?|prices?|names?|items?|details?|values?|figures?|totals?) $",
                what,
            )
            and re.search(r"(?i)\b(?:attached|supplied|provided)\b", source)
        )
    )


def raw_plan(content, draft):
    text = content.strip()
    fence = re.fullmatch(r"```(?:json)?\s*\n(.*?)\n\s*```", text, re.I | re.S)
    if fence:
        text = fence[1]
    try:
        fields = json.loads(text, object_pairs_hook=file_sets.unique)
        if not isinstance(fields, dict) or set(fields) - {
            "title",
            "instructions",
            "check",
            "subtasks",
            "minutes",
            "max_calls",
        }:
            return False
        if fields.get("subtasks") != [] or any(
            type(fields[k]) is not int for k in ("minutes", "max_calls") if k in fields
        ):
            return False
        return planning.parse_draft(text) == draft
    except (ValueError, RecursionError):
        return False


def input_reference(text, match):
    """An archived name must be a reference on both sides of the mention."""
    left = before(text, match)
    right = text[match.end() :].lstrip("\"'`")
    return (
        complete(text, match)
        and re.search(
            r"(?i)\b(?:from|in|use|read|using|based on|consult|check|inspect|matches) (?:the (?:file|input) )?$",
            left,
        )
        and not re.search(
            r"(?i)\b(?:write|deliver|copy|save|return|include|modify|change|update|revise|edit|append|overwrite) [^.!?;\n]{0,80}$",
            left,
        )
        and re.match(
            r"(?i)^(?:$|[.!;](?:\s|$)| \(file \d+\)| (?:and|for|as (?:the |an? )?(?:input|source))\b)",
            right,
        )
        and not re.search(
            r"(?i)\b(?:destination|outputs?|deliverable|target|edit|update|change|revise|overwrite|append|modify|delete|replace|return|send|deliver|write|save|copy|export|provide|publish)\b",
            re.split(r"[.!?;\n]", right, maxsplit=1)[0],
        )
    )


def corroboration(draft, name, inputs):
    result = None
    for key in ("title", "instructions", "check"):
        text = draft[key]
        if veto(text, _RETRACT) or resources.page_request(text):
            return None
        paths, required = allocation._requirements(text, [dict(path=p, text=True) for p in inputs])
        if required or set(paths) - {name}:
            return None
        for m in mentions(text):
            if not complete(text, m):
                return None
            left = before(text, m)
            right = text[m.end() :].lstrip("`'\"")
            writes = _DELIVERY.search(left)
            if writes and _SOURCE_LINK.search(re.sub(r"(?i)(?:named|called) $", "", writes[0])):
                return None
            if m[0] in inputs:
                if writes or not input_reference(text, m):
                    return None
                continue
            if m[0] != name:
                return None
            # Require an action at a clause boundary and a complete target.
            # Do not accept incidental phrasing such as "they could write"
            # or a trailing qualification of which file is meant.
            if writes and (
                not re.search(r"(?i)(?:^|[.!;] +|, +and +)(?:please )?$", left[: writes.start()])
                or not re.match(
                    r"(?i)^(?:$|[.!](?:\s|$)| with | containing | as (?:a )?(?:plain )?text\b)",
                    right,
                )
            ):
                return None
            expected = (
                key == "check"
                and re.fullmatch(r"(?i)(?:the file )?", left)
                and re.match(r"(?i) (?:exists|contains|includes|has)\b", right)
            )
            if expected and re.search(
                r"(?i)\b(?:inputs?|attachments?|to (?:read|summari[zs]e|extract)|"
                r"(?:as|is|the|an?) (?:the |an? )?source(?: file)?)\b",
                re.sub(r"(?i)\b(?:from|in) (?:the )?(?:original )?(?:source|input)\b", "", right),
            ):
                return None
            if not (writes or expected):
                return None
            if not result:
                result = dict(field=key, span=list(m.span()))
    return result


def resolve(goal, inputs, draft, raw):
    """Return the exact evidence for agreement, or a reason to leave intake alone."""
    paths = []
    for m in mentions(goal):
        if m[0] not in inputs:
            paths.append(m)
        elif not input_reference(goal, m):
            return dict(reason="uncertain source role")
    if len(paths) != 1:
        return dict(reason="no unique new literal")
    m = paths[0]
    name = m[0]
    if name.casefold() == "response.txt" or not name.lower().endswith(
        (".txt", ".md", ".csv", ".tsv", ".json")
    ):
        return dict(reason="unsupported name")
    try:
        artifacts.component(name)
        allocation.validate_destinations([name])
        project.validate_paths([*inputs, name])
    except ValueError:
        return dict(reason="invalid or conflicting path")

    def canonical(s):
        return unicodedata.normalize("NFC", s).casefold()

    if any(canonical(Path(p).name) == canonical(name) for p in inputs):
        return dict(reason="source basename")
    if not user_direction(goal, m, inputs):
        return dict(reason="uncertain user direction")
    if not raw_plan(raw, draft):
        return dict(reason="no independent draft")
    proof = corroboration(draft, name, inputs)
    if not proof:
        return dict(reason="draft does not corroborate")
    return dict(name=name, goal_span=list(m.span()), draft=proof)


def review(session, worker):
    """Only consider the unresolved, unsplit queued route after ordinary planning."""
    from .board import local_worker

    opts = session.request["options"]
    if (
        not VERSION
        or session.request["origin"] != "ask"
        or not opts.get("queue_only")
        or opts.get("format") != "auto"
        or any(
            opts.get(k)
            for k in ("check", "shared_pool", "project_tokenizer", "documents", "allow_cloud")
        )
        or not local_worker(worker)
        or any(
            session.events(k)
            for k in ("requested_files", "external_router", "file_set", "additional_edits")
        )
    ):
        return None
    (entry,) = session.events("requirements")
    contract = entry["data"]
    if (
        contract.get("filename")
        or contract.get("outputs")
        or contract.get("edit_targets")
        or contract.get("qualification") != "unresolved"
    ):
        return None
    drafts = session.events("draft")
    if not drafts:
        return None
    goal = session.request["goal"]
    if "." not in goal or not _PATH.search(goal):
        return None
    draft = drafts[-1]["data"]["fields"]
    replies = session.events("receive")
    if not draft or draft.get("subtasks") or not replies:
        return dict(reason="no single assignment")
    reply = replies[-1]["data"]
    if (
        reply["role"]["kind"] != "draft"
        or reply["role"]["worker"] != worker["id"]
        or reply.get("identity") != "match"
        or reply.get("finish") != "stop"
        or reply.get("tools")
        or not isinstance(reply.get("content"), str)
    ):
        return dict(reason="incomplete or different draft")
    result = resolve(goal, [f["path"] for f in session.originals], draft, reply["content"])
    return dict(result, call=reply["call"], previous=entry["id"])


def bind(session, result):
    """Inside the assignment transaction, supersede only an unresolved intake."""
    entry = session.events("requirements")[-1]
    if entry["id"] != result["previous"] or session.events("requested_files"):
        raise ValueError("The output request changed during planning.")
    name = result["name"]
    session.event("destination_review", version=1, **result)
    session.event(
        "requested_files",
        version=1,
        filenames=[name],
        in_place=False,
        outputs=["named file"],
        edit_targets=[],
    )
    updated = dict(
        entry["data"],
        output="named file",
        outputs=["named file"],
        filename=name,
        qualification="output form only",
        kind_of_request="artifact",
        reviewed_text_only=False,
        verification="job-specific check",
        source="original goal with matching draft",
    )
    session.event("requirements", **updated)
    return name
