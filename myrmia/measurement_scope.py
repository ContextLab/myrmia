"""Closed direct measurement clauses and their source-relative commitments.

Cues can veto an interpretation. A tentative assertion needs a positive parse
of the operator and the predicate in the same credited clause. All other
identity and support checks still apply.
"""

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from importlib.resources import files
import re
import unicodedata

from . import scope
from .adjudication import Atom, Field
from .delivery import digest, canonical

_PROPERTY = r"(?:duration|elapsed time|amount of time|length of time|run(?:ning)?[ -]?time|length|distance|weight|mass|height|width|depth)"
_MODIFIER = r"(?:total|exact|possible|suggested|tentative|potential|proposed|hypothetical)"
_QUALIFIED_PROPERTY = r"(?:" + _MODIFIER + r" )*" + _PROPERTY
_HOW = r"(?:long|far|high|wide|deep|tall|heavy|much(?: time)?|many \w+)"
_MODAL = (
    r"\b(?:might|could)\b|\b(?:how " + _HOW + "|(?:what|which) (?:the )?" + _PROPERTY + r") may\b"
)
_INTENT = re.compile(
    r"\b(?:possibly|possible|possibilit(?:y|ies)|suggest(?:s|ed|ion|ions|ing)?|proposed|tentative|hypothetical|potential)\b|"
    + _MODAL,
    re.I,
)
_OPEN = re.compile(
    r"\b(?:still|remains?|currently|open)\b|" + _MODAL,
    re.I,
)
_OPAQUE = re.compile(r"\b(?:code|identifier|id|label|title|name|serial number)s?\b", re.I)
_HEAD = re.compile(r"\b(" + _PROPERTY + r")s?\b", re.I)
_LABEL = r"(?:[A-Z]|[A-Z][0-9]+)"
_NUMBER_FORM = r"(?:integers?|whole numbers?|(?:decimal )?digits?|numerals?|numbers?|numeric(?:al)?(?: (?:answers?|values?|responses?|outputs?|part|portion|format))?)"
_NUMBER_ONLY = re.compile(
    r"\b(?:(?:only|just|bare|single|one|plain|solely|exclusively) (?:(?:a|an|the|one|single|bare) )*"
    + _NUMBER_FORM
    + "|"
    + _NUMBER_FORM
    + r" (?:only|alone|exclusively)|"
    r"(?:no|without|omit|exclude|drop|leave out|do not (?:include|give|supply|write|add|append|print|show|use)|don't (?:include|give|use)) "
    r"(?:(?:a|the|any|all|measurement|of) )*(?:units?|words?)|"
    r"(?:return|give|provide|answer|reply|respond|write|output|use) (?:(?:with|in|as|solely|exclusively|only|just|a|an|the) )*"
    + _NUMBER_FORM
    + r"(?=[.?!,;]|$))\b",
    re.I,
)
_NO_QUALIFIER = re.compile(r"\b(?:value only|only the value|bare value|no qualifiers?)\b", re.I)


@dataclass(frozen=True)
class Contract:
    mode: str
    owner: str = ""
    blocked: bool = False
    predicates: tuple[str, ...] = ()
    subject: str = ""
    digits: bool = False
    numeric_only: bool = False
    period: str = ""
    role_verb: str = ""
    attribute: str = ""
    course: str = ""
    title_slot: bool = False
    display: bool = False
    excluded_units: tuple[str, ...] = ()

    @property
    def inventory(self):
        return self.mode == "open" or bool(self.owner and self.mode == "actual")


def unassigned_measurement(clause):
    """Independent backstop for an unsplit list or counted quantity."""
    from .measurements import _UNIT_TEXT, _ORDINAL, _AMOUNT, _SYMBOLS

    # Boolean claims with a quantity require entailment of the complete
    # measured proposition. Neither bare Yes nor No is a value witness.
    if (
        _AMOUNT.search(clause)
        and re.search(
            r"(?i)\b(?:did|does|do|is|was|were|are|has|had|have|can|could|might|may|would|should|will|true|false|confirm|verify|determine|whether)\b",
            clause,
        )
        and not re.match(r"(?i)^(?:who|where|when|why|how many)\b", clause)
    ):
        return True
    # Quantities embedded as operands of a possibility question must
    # not disappear just because the intended answer could be yes/no.
    if (
        _INTENT.search(clause) or re.match(r"(?i)^(?:may|is it possible)\b", clause)
    ) and _AMOUNT.search(clause):
        return True

    # Test the whole quantity vocabulary independently of the accepted
    # interrogative patterns. An incidental operand, event label, ordinal
    # or calendar identifier is not a destination unit.
    if re.match(
        r"(?i)^(?:who|where|when|why|how many (?!" + _UNIT_TEXT + r"))\b", clause
    ) and not re.search(r"(?i)\band\b|[,;&+]", clause):
        return False
    # Possessive endings are not the seconds symbol. A clock question
    # asks when an event occurred, not how much time it consumed.
    unbound = re.sub(r"(?i)(?<=\w)['’]s\b", "", _AMOUNT.sub(" ", clause))
    if re.fullmatch(
        r"(?i)(?:at )?what time (?:was|is|were|are) (?:[\w-]+ )+(?:born|in [\w-]+)(?: on [\w-]+)?",
        unbound,
    ):
        return False
    for match in re.finditer(
        r"(?i)\b(time|period|interval|timespan|elapsed|duration|latency|" + _UNIT_TEXT + r")\b",
        unbound,
    ):
        token = match[1]
        if token.lower() == "second" and _ORDINAL.match(unbound[match.end() :]):
            continue
        if token.lower() in _SYMBOLS and not token.islower():
            continue
        if token.lower() in ("year", "month", "day") and not re.search(
            r"(?i)\b(?:how many|number of|total|elapsed|duration|take|takes|taken|took|spend|spends|spent|require[ds]?|need(?:s|ed)?|elapse[ds]?|last(?:s|ed)?|use[ds]?|allow(?:ed|s)?)\b",
            unbound,
        ):
            continue
        if _OPAQUE.search(unbound) and not re.search(r"(?i)\band\b|[,;&+]", unbound):
            continue
        return True
    parts = re.split(r"(?i)\b(?:and|plus)\b|[,;&+]", clause)
    return len(parts) > 1 and any(
        re.match(r"(?i)^(?:(?:the|its|a|one) )*" + _QUALIFIED_PROPERTY + r"\b", part.strip())
        and property_head(part.strip()) != "opaque"
        for part in parts
    )


def ordinary_numeric_slot(clause):
    """Roles with an independent reason to expect a bare numeral."""
    return bool(
        _OPAQUE.search(clause)
        or re.search(
            r"(?i)\b(?:year|month|day|date|rank|count|score|number|position|order|how many)\b",
            clause,
        )
    )


def compact_list(clause):
    """Restore the implicit command in a bare list of requested fields."""
    body = re.sub(r"(?i)^(?:what|which|report|list|state|identify) (?:(?:are|were) )?", "", clause)
    if (
        (_HEAD.search(body) or unassigned_measurement(body))
        and re.search(r"(?i)\band\b|[,;&]", body)
        and re.match(
            r"(?i)^(?:the )?(?:" + _OPAQUE.pattern + "|" + _QUALIFIED_PROPERTY + r")\b", body
        )
    ):
        return "Give " + body
    return clause


def property_head(clause):
    # Parse the requested head before prepositional complements. Quantity
    # names in the subject of an ordinary question do not create a field.
    if re.match(r"(?i)^(?:who|where|when|why|how)\b", clause):
        return ""
    head = _HEAD.search(clause)
    if not head:
        return ""
    opaque = _OPAQUE.search(clause)
    if (
        opaque
        and not re.match(r"['’]s\b", clause[opaque.end() :])
        and (
            opaque.start() < head.start()
            and bool(clause[opaque.end() : head.start()].strip())
            or opaque.start() >= head.end()
            and not clause[head.end() : opaque.start()].strip()
        )
    ):
        return "opaque"
    before = clause[: head.start()]
    if not _INTENT.search(clause) and re.search(
        r"(?i)\b(?:of|for|in|with|about|by|from)\s+", before
    ):
        return ""
    return "duration" if head[1].lower().endswith("of time") else head[1]


_LOCAL = re.compile(r"(?<![\w-])" + _LABEL + r"(?![\w-])")
_ACTIONS = {
    r"last(?:ed)?": ("lasted", "ran for"),
    r"take|taken|took": ("took", "lasted"),
    r"speak|spoke|spoken": ("spoke for",),
    r"stay(?:ed)? in second place": ("stayed in second place for",),
    r"run|ran": ("ran for",),
    r"weigh(?:ed)?": ("weighs", "weighed"),
    r"travel(?:ed|led)?": ("traveled", "travelled"),
    r"measure(?:d)?": ("measured", "measures"),
}


def direct_label(request, owner):
    """Recognize the complete role of one local event. A label appearing
    somewhere in another noun phrase cannot establish the target event.
    """
    from .measurements import _UNIT_TEXT

    text = re.sub(r"(?i),?\s+in\s+" + _UNIT_TEXT + r"$", "", request).strip()
    text = text.translate(str.maketrans("’", "'", '"“”‘'))
    label = r"(?:event )?" + re.escape(owner)
    if re.fullmatch(
        r"(?:how (?:long|far|high|wide|deep|tall|heavy|much(?: time)?|many "
        + _UNIT_TEXT
        + r")|(?:what|which) (?:number of "
        + _UNIT_TEXT
        + "|"
        + _PROPERTY
        + r")) "
        r"(?:did|does|has|had|might|may|could|was|is) "
        + label
        + r"(?: (?:have )?(?:"
        + "|".join((*_ACTIONS, "be", "been"))
        + r"))?",
        text,
        re.I,
    ):
        return True
    # An event may own the property or be its explicit complement.
    prefix = r"(?:(?:what|which|give|return|provide|state|report|identify) )?(?:(?:was|is) )?(?:(?:the|a|one) )?"
    if re.fullmatch(
        prefix + r"distance (?:travel(?:ed|led) by " + label + "|" + label + r" travel(?:ed|led))",
        text,
        re.I,
    ):
        return True
    prop = _QUALIFIED_PROPERTY
    tail = r"(?: (?:was |is )?(?:suggested|proposed|given|reported|recorded|possible))?"
    return bool(
        re.fullmatch(
            prefix
            + r"(?:"
            + label
            + r"'s "
            + prop
            + tail
            + "|"
            + prop
            + tail
            + r" (?:of|for) "
            + label
            + tail
            + r")",
            text,
            re.I,
        )
    )


def actions(request, owner, dimensions):
    """Recognize the complete activity of a keyed question, or abstain."""
    # A conversion suffix is already independently checked by the unit parser.
    from .measurements import _UNIT_TEXT

    body = re.sub(r"(?i),?\s+in\s+" + _UNIT_TEXT + r"$", "", request).strip()
    body = re.sub(r"(?i)\b(" + _PROPERTY + r")s(?= of )", r"\1", body)
    body = re.sub(
        r"""["“”‘’'](?=""" + re.escape(owner) + r"""\b)|(?<=\w)["“”’'](?=\s|$)""", "", body
    )
    subject = r"(?:event )?" + re.escape(owner)
    activity = re.search(
        r"\b(?:did|does|has|had|have|will|might|may|could)\s+" + subject + r"\s+(?:have )?(.+)$",
        body,
        re.I,
    )
    if activity and activity[1].lower() not in ("be", "been"):
        for pattern, verbs in _ACTIONS.items():
            if re.fullmatch(pattern, activity[1], re.I):
                return verbs
        return None
    if re.search(
        r"(?i)\b(?:duration|elapsed time|amount of time|length of time|run(?:ning)?[ -]?time)\b",
        body,
    ):
        return ("lasted", "took", "ran for", "was", "is")
    if "mass" in dimensions or re.search(r"(?i)\b(?:mass|weight|heavy)\b", body):
        return ("weighed", "weighs", "was", "is")
    if re.match(r"(?i)how many ", body):
        if "duration" in dimensions or "calendar" in dimensions:
            return ("lasted", "ran for", "took", "was", "is")
        if "length" in dimensions:
            return ("measured", "measures", "was", "is")
    if (
        "duration" in dimensions
        and "length" not in dimensions
        and re.search(r"(?i)\b(?:length|long)\b", body)
    ):
        return ("lasted", "ran for", "took", "was", "is")
    if "duration" in dimensions and "length" in dimensions and re.search(r"(?i)\blong\b", body):
        return ("measured", "measures", "was", "is", "lasted", "ran for")
    if re.search(
        r"(?i)\b(?:length|distance|long|height|width|depth|wide|deep|high|tall|far)\b", body
    ):
        return ("measured", "measures", "was", "is")
    return None


_MONTH = (
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
)
_PERIOD = re.compile(r"\b(?:in|during) (" + _MONTH + r"(?: \d{4})?|\d{4})\b", re.I)


def shared_frame(clause, goal):
    """Only restore unambiguous modifiers on a coordinated bare head.
    Independent interrogatives keep their own predicates and operators.
    """
    from .measurements import _UNIT_TEXT

    head = re.sub(r"(?i)\s+in\s+" + _UNIT_TEXT + r"$", "", clause)
    if not re.fullmatch(
        r"(?i)(?:(?:its|the|a|one) )*" + _QUALIFIED_PROPERTY,
        head,
    ):
        return clause
    if re.search(r"(?i)\b(?:were|are) (?:suggested|proposed)\b", goal):
        clause = "suggested " + clause
    # A single label or named possessor can bind both slots. A mixture
    # of owners is unresolved unless each field has its own subject.
    labels = set(_LOCAL.findall(goal))
    if labels:
        return clause + " for " + " and ".join(sorted(labels))
    possessor = re.search(r"\b((?:[Tt]he )?[A-Z][\w-]+|[Tt]he [\w-]+)['’]s\b", goal)
    complement = re.search(
        r"(?i)\b(?:"
        + _PROPERTY
        + r"|"
        + _OPAQUE.pattern
        + r")(?: (?:were|are) (?:given|suggested|reported|proposed))? (?:of|for) ((?:the )?[\w-]+(?: [\w-]+){0,2}?)(?=[.?!,]?$| and |, )",
        goal,
    )
    name = possessor or complement
    return clause + " for " + name[1] if name else clause


def contract(clause, goal, verbatim, *, measurement, single):
    if not single:
        clause = shared_frame(clause, goal)
        # A common plural property governs each member after coordination
        # splits the sentence. Restore it before checking the actor.
        shared = re.search(r"(?i)\b(" + _PROPERTY + r")s of (the [\w-]+) and (the [\w-]+)\b", goal)
        if shared:
            for name in shared.groups()[1:]:
                member = re.fullmatch(
                    r"(?i)(?:the " + shared[1] + r"s of )?" + re.escape(name) + r"( in \w+)?",
                    clause,
                )
                if member:
                    clause = shared[1] + " of " + name + (member[1] or "")
    # Resolve a direct embedded question with the same activity grammar
    # as its interrogative form. An unexplained tail must not disappear.
    from .measurements import _UNIT_TEXT

    relative = re.fullmatch(
        r"(?i)(how long|how far|how many " + _UNIT_TEXT + r") "
        r"((?:the )?[\w-]+) (spoke|ran|travelled|traveled|weighed|measured|lasted|took|stayed in second place)"
        r"( in " + _UNIT_TEXT + r")?",
        clause,
    )
    if relative and relative[2].casefold() not in ("did", "does", "was", "is", "has", "had"):
        clause = f"{relative[1]} did {relative[2]} {relative[3]}{relative[4] or ''}"
    periods = {v.casefold() for v in _PERIOD.findall(goal)}
    period = next(iter(periods)) if len(periods) == 1 else ""
    clause = _PERIOD.sub("", clause).strip()
    frame_intent = re.match(r"(?i)^([^,?!]+),\s*(?:how|what|which)\b", goal)
    tentative = bool(_INTENT.search(clause) or frame_intent and _INTENT.search(frame_intent[1]))
    mode = ("open" if _OPEN.search(clause) else "suggested") if tentative else "actual"
    # Never drop a potentially keyed owner inside quotes, a compound
    # subject or a preposed frame omitted from the compact field cue.
    owners = _LOCAL.findall(clause)
    if not owners and not single and re.search(r"(?i)\b(?:its|their|his|her)\b", clause):
        owners = _LOCAL.findall(goal)
    frame = re.match(r"(?i:for|about|regarding)\s+(" + _LABEL + r")\s*,", goal)
    if frame:
        owners.append(frame[1])
    blocked = (
        len(periods) > 1
        or bool(
            re.search(r"(?i)\b(?:as )?(?:suggested|reported|proposed) by\b|\baccording to\b", goal)
        )
        or len(set(owners)) > 1
        or bool(
            re.search(
                r"\b(?:still|remains?|currently|open|assuming|unless|if|never|either|or)\b",
                clause,
                re.I,
            )
        )
    )
    from .measurements import _UNIT, _UNIT_TEXT

    # A prohibition constrains the rendering even when no positive
    # destination was specified. Keep it separate from source-unit policy.
    exclusions = []
    # Check the whole negated direction, including coordinated units,
    # regardless of the verb, object or focus marker used in the command.
    # A prohibition on conversion is handled separately by unit_policy.
    for denial in re.finditer(
        r"(?i)\b(?:not|don['’]t|never|no|except|avoid|without|exclude|omit)\s+"
        r"(?!convert\b|conversions?\b|change\b|quote\b|copy\b)([^.?!;:\n]+)",
        goal,
    ):
        exclusions.extend(re.findall(r"(?i)\b(" + _UNIT_TEXT + ")", denial[1]))
    excluded = tuple(sorted({_UNIT[word.lower()] for word in exclusions}))
    blocked |= measurement.target in excluded
    if frame and not _LOCAL.search(clause):
        blocked = True
    request = re.split(r"[?!]|\.\s", clause, maxsplit=1)[0]
    request = re.sub(r"(?i)\bactually\s+", "", request)
    if owners and re.fullmatch(_LABEL, owners[0]) and _LOCAL.search(request):
        blocked |= not direct_label(request, owners[0])
    blocked |= bool(owners and re.search(r"(?i)\b(?:both|and)\b|&", request))
    blocked |= bool(
        re.search(r"\b(?:not|no|without|except|would|should|cannot)\b|n['’]t\b", request, re.I)
    )
    if measurement.input_total is None and re.search(r"\bwill\b", request, re.I):
        blocked = True
    format_text = re.sub(r"[-‐‑–—]+", " ", goal)
    format_text = re.sub(r"(?i)\bnumerically\b", "numeric only", format_text)
    format_text = re.sub(
        r"(?i)\b(output|answer|result|format|reply|response)\s*:\s*", "output ", format_text
    )
    number_format = list(_NUMBER_ONLY.finditer(format_text))
    # The direct grammar has no rounding policy. Do not reinterpret
    # precision constraints as a request for a different exact unit.
    blocked |= bool(
        re.search(
            r"(?i)\b(?:whole "
            + _UNIT_TEXT
            + r"|round(?:ed|ing)? to|significant (?:digits?|figures?)|decimal places?)\b",
            format_text,
        )
    )
    if tentative:
        # This integration has no speaker-path annotation. An explicit
        # source of a suggestion cannot be inferred from an event label.
        blocked |= bool(
            re.search(
                r"(?i)\b(?:by|according to|from)\b|\b(?:suggested|reported|given|proposed) to\b|\b(?:did|does|has|had)\b.+\b(?:suggest|propose|report)\w*\b",
                request,
            )
        )
        # Inspect presentation headers before the field extractor drops
        # them. Only known, compatible containers preserve this assertion.
        marker = re.search(r"(?i)\bquestion\s*:\s*", goal)
        if marker:
            header = goal[: marker.start()].strip()
            blocked |= not all(
                line in ("Format: Markdown", "Format: sentence")
                or line.lower().startswith("requested fields:")
                for line in header.splitlines()
                if line.strip()
            )
        # An unparsed presentation direction may require an incompatible
        # output. Only support the known format of a standalone assertion.
        blocked |= bool(
            re.search(r"[?!]\s*\w", clause)
            or re.search(
                r"\b(?:number(?! of )|numeric|digits?|bare|unqualified|qualifiers?)\b", goal, re.I
            )
        )
        blocked |= bool(
            verbatim
            or number_format
            or _NO_QUALIFIER.search(goal)
            or re.search(
                r"\b(?:both|together|all|either|and|or|assuming|if|not|never)\b|\b"
                + _PROPERTY
                + r"s\b",
                clause,
                re.I,
            )
        )
    if not owners and mode == "open":
        subject = re.search(r"(?i)\b(?:might|may|could) (.+?) (?:have |be )", clause)
        if not subject:
            blocked = True
        else:
            owners.append(subject[1])
    if (owners or single or tentative) and re.search(
        r"\b[\w-]+['’]s\s+(?!(?i:" + _QUALIFIED_PROPERTY + r")\b)", request
    ):
        blocked = True
    subject = pronoun = ""
    display = False
    if not owners:
        # Bind an independently recognizable subject, even when it is a name
        # or a definite noun phrase rather than a local identifier.
        actor = re.search(
            r"(?i:\b(?:did|does|has|had|might|may|could) )"
            r"((?:[Tt]he )?[\w-]+(?: [\w-]+){0,3}?) (?i:(?:have )?(?:"
            + "|".join(_ACTIONS)
            + r"))\b",
            request,
        )
        complement = re.search(
            r"(?i:\b" + _PROPERTY + r"s?\b.*?\b(?:of|for) )"
            r"((?:[Tt]he )?[a-zA-Z][\w-]*(?: [\w-]+){0,2}?)(?=$|,| (?i:in|was|is)\b)",
            request,
        )
        possessive = re.search(
            r"\b((?:[Tt]he )?[A-Za-z][\w-]+)['’]s\s+(?i:" + _QUALIFIED_PROPERTY + r")\b",
            request,
        )
        # A preposition can introduce an additional restriction. All
        # recognized roles must consume their complete complement.
        for role in (complement, possessive):
            if role:
                remaining = request[role.end() :].strip()
                if remaining and not re.fullmatch(r"(?i),?\s*in " + _UNIT_TEXT, remaining):
                    blocked = True
        # A recognized auxiliary without a recognized action is a
        # blocking obligation. Keep the full relational noun phrase when
        # the name must be resolved via the reader's separate bridge.
        if (
            not actor
            and measurement.input_total is None
            and re.search(r"(?i)\b(?:did|does|has|had)\s+", request)
        ):
            actor = re.search(
                r"(?i)\b(?:did|does|has|had) (the [\w -]+ of .+?) (?:" + "|".join(_ACTIONS) + r")$",
                request,
            )
            # A generic timer display accepts only the direct listed
            # time. Other instruments, observers and verbs need attribution.
            if not actor:
                display = bool(
                    re.fullmatch(r"(?i)(?:what|which) elapsed time did the timer display", request)
                )
                blocked |= not display
        if actor and actor[1].lower() in ("it", "she", "he", "they"):
            pronoun = actor[1]
        copula = re.match(
            r"(?i)^(?:how "
            + _HOW
            + "|(?:what|which) "
            + _PROPERTY
            + r") (?:is|was|were|are) (.+?)(?: in "
            + _UNIT_TEXT
            + r")?$",
            request,
        )
        if copula and re.match(r"(?i)^(?:reserved|allocated) for ", copula[1]):
            copula = None
        if copula and re.match(
            r"(?i)^(?:suggested|proposed|given|reported|listed|recorded|used)\b", copula[1]
        ):
            copula = None
        named = (
            None
            if measurement.input_total is not None
            else actor or possessive or complement or copula
        )
        if complement and complement[1].lower() in ("time", "the time"):
            named = actor or possessive
        if (
            named
            and named[1].casefold() not in ("it", "they", "he", "she", "its", "their")
            and not named[1][0].isdigit()
        ):
            subject = named[1].casefold()
        # Never erase a noun modifying the measured property. A compact
        # noun phrase such as "broadcast duration" identifies its subject.
        if not subject and not pronoun and measurement.input_total is None:
            compact = re.fullmatch(
                r"(?i)(?:(?:what|which|give|return|provide|state|report|identify|quote) )?"
                r"(?:(?:was|is) )?(?:(?:the|its|a|one|possible|suggested|potential|tentative|exact|verbatim|original|total) )*"
                r"([\w-]+(?: [\w-]+){0,2}?) "
                + _PROPERTY
                + r"(?: (?:was|is) (?:suggested|proposed|given|recorded|reported|listed))?(?: in \w+)?",
                request,
            )
            if (
                compact
                and not re.search(r"(?i)\b(?:wording|text|phrase) of\b", compact[1])
                and not re.fullmatch(
                    r"(?i)(?:the|its|this|that|one|a|exact|possible|suggested|original|verbatim|total|potential|tentative|running|elapsed|of|what|give|which|is|was|return|provide|state|report|identify|quote)(?: \w+)*",
                    compact[1],
                )
            ):
                subject = "the " + compact[1].casefold()
        # A relative clause can introduce an actor even without an
        # auxiliary. Do not silently ignore the complement of the head.
        prop = _HEAD.search(request)
        if (
            prop
            and not named
            and not pronoun
            and measurement.input_total is None
            and prop[1].lower() != "distance"
        ):
            tail = request[prop.end() :].strip()
            # Only presentation, a supported passive report or a
            # direct display question can remain after subject resolution.
            tail = re.sub(r"(?i),?\s*\b(?:in|to|into) " + _UNIT_TEXT + "$", "", tail).strip()
            if tail and not re.fullmatch(
                r"(?i)(?:(?:was|is) )?(?:suggested|proposed|given|recorded|reported|listed|possible)|"
                r"of (?:the )?\d+(?:\.\d+)? \w+ race|did (?:the )?[\w-]+ (?:display|show|indicate)|(?:exactly|verbatim|word for word)",
                tail,
            ):
                blocked = True
    key = owners[0] if owners else subject or pronoun
    predicates = actions(request, key, measurement.dimensions) if key else ()
    # Running can itself be the measured activity. A name or bare label
    # supplies no basis for using that duration as an endurance claim.
    if (
        predicates == ("lasted", "ran for")
        and key
        and not re.match(r"(?i)^the ", key)
        and key.lower() != "it"
    ):
        predicates = ("lasted",)
    # A separate speaker field can identify a talk through a direct
    # speaking-time assertion. The credited speaker is checked in audit.
    paired = not single and re.search(
        r"(?i)\b(?:who (?:spoke|was (?:the )?speaker)|speaker['’]s name|name of (?:the )?speaker|(?:name|identify|give) (?:the )?speaker)\b",
        goal,
    )
    # Compile the paired role before looking at candidate values. A
    # relative speaking-time clause can omit the auxiliary and subject.
    implied_speech = re.fullmatch(
        r"(?i)(?:(?:for )?how long(?: (?:they|he|she|the speaker) spoke)?|"
        r"(?:give |report |state )?(?:the )?(?:duration|speaking time))"
        r"(?: in " + _UNIT_TEXT + r")?",
        request,
    )
    speaker = bool(
        paired
        and not tentative
        and (
            measurement.input_total is not None
            or predicates == ("spoke for",)
            or not owners
            and predicates
            and "lasted" in predicates
            and (subject in ("the talk", "the speech") or pronoun.lower() == "it")
            or not owners
            and subject in ("", "the speaker")
            and implied_speech
        )
    )
    role_verb = ""
    if paired and not speaker and measurement.input_total is None:
        # A question about a different activity requires an independent
        # link. The mere presence of a speaking-time assertion cannot help.
        blocked = True
    if speaker:
        role_verb = "spoke for"
        predicates = tuple(dict.fromkeys((*(predicates or ()), role_verb)))
    elif (
        not single
        and not tentative
        and re.search(r"(?i)\bname\b", goal)
        and predicates in (("spoke for",), ("ran for",), ("stayed in second place for",))
    ):
        role_verb = predicates[0]
    if (
        not single
        and not key
        and not role_verb
        and measurement.input_total is None
        and re.match(r"(?i)^how (?:long|far) (?!in |was |is |were |are )", request)
    ):
        blocked = True
    # An explicit activity is binding even when the actor is a pronoun.
    # The generic "it lasted" and literal operands still allow measured
    # tables and direct descriptions of the elapsed interval.
    if pronoun.lower() in ("he", "she", "they"):
        subject = pronoun.lower()
    if pronoun and (
        measurement.input_total is not None or re.search(r"(?i)\b(?:it take to)\b", request)
    ):
        predicates = ()
    if pronoun.lower() == "it" and predicates == ("lasted", "ran for"):
        predicates = (*predicates, "was", "is", "took", "")
    blocked |= predicates is None
    digits = any(
        re.search(r"(?i)\b(?:digits?|integers?|whole numbers?)\b", match[0])
        for match in number_format
    )
    prop = _HEAD.search(request)
    attribute = prop[1].lower() if prop else ""
    if not attribute:
        for word, meaning in (
            ("long", "length"),
            ("wide", "width"),
            ("high", "height"),
            ("tall", "height"),
            ("deep", "depth"),
            ("far", "distance"),
        ):
            if re.search(r"(?i)\bhow " + word + r"\b", request):
                attribute = meaning
    if attribute == "distance" and not subject:
        # An implicit or passive actor must be resolved before release.
        actor = re.search(
            r"(?i)\bdistance (?:travel(?:ed|led) by (.+?)|(.+?) travel(?:ed|led))(?: in \w+)?$",
            request,
        )
        if actor:
            if not owners:
                subject = (actor[1] or actor[2]).casefold()
            predicates = ("traveled", "travelled")
        elif prop and not owners and not pronoun:
            from .measurements import _UNIT_TEXT

            tail = request[prop.end() :].strip()
            if tail and not re.fullmatch(r"(?i)in " + _UNIT_TEXT, tail):
                blocked = True
    course = ""
    if re.search(r"(?i)\bit take to\b|\brace\b", request) and "duration" in measurement.dimensions:
        from .measurements import _AMOUNT, _SCALE, quantity

        distances = [
            str(value[1])
            for m in _AMOUNT.finditer(request)
            if (value := quantity(m)) and _SCALE[value[0]][0] == "length"
        ]
        if len(distances) == 1 and re.search(r"(?i)\b(?:run|race)\b", request):
            course = distances[0]
        else:
            blocked = True
    title_slot = not single and bool(re.search(r"(?i)\btitle\b", goal))
    return Contract(
        mode,
        owners[0] if owners else "",
        blocked,
        predicates or (),
        subject,
        digits,
        bool(number_format),
        period,
        role_verb,
        attribute,
        course,
        title_slot,
        display,
        excluded,
    )


def field_identity(req):
    """Property aliases and activity inflections must name the same slot."""
    c = req.contract
    if c.attribute in ("height", "width", "depth"):
        return c.attribute
    if "duration" in req.dimensions:
        return next(
            (p for p in ("spoke for", "stayed in second place for") if p in c.predicates),
            "duration",
        )
    return req.dimensions


def retry_amount(text, req):
    """Only veto a retry. Never broaden a permitted rendering.

    A recognized assertion retains its commitment. Unrecognized packaging
    around one exact value cannot erase an objection for this same question.
    """
    from fractions import Fraction
    from .measurements import (
        _AMOUNT,
        _NUMBER,
        _UNIT_TEXT,
        _DECIMAL,
        _UNIT,
        _SCALE,
        _SYMBOLS,
        magnitude,
        number,
    )

    # Fullwidth ASCII is a presentation variant in a retry. Preserve
    # distinctions such as superscripts and fractions in quantities.
    text = "".join(chr(ord(c) - 0xFEE0) if "！" <= c <= "～" else c for c in text)
    # Invisible formatting controls can split a single visible token.
    text = "".join(
        c for c in text if unicodedata.category(c) != "Cf" and not "\ufe00" <= c <= "\ufe0f"
    )
    # Emphasis markers can occur within a token. Preserve underscores in
    # grouped numerals until their grouping has been checked.
    text = re.sub(r"[*\x60~]|(?<!\d)_|_(?!\d)", "", text)
    text = " ".join(text.split()).rstrip(" .!?")
    # Keep a well-formed grouped numeral together. Otherwise a suffix
    # such as "260 seconds" could erase the leading 1 in "1,260".
    text = re.sub(
        r"(?<![\d.])\d{1,3}(?:[, '’_]\d{3})+(?!\d)", lambda m: re.sub(r"\D", "", m[0]), text
    )
    text = text.replace("⁄", "/").replace("∕", "/")
    text = re.sub(r"(?i)(?<=[a-z])['’]s\b", "", text)
    text = re.sub(r"(?i)(?<=[a-z])\(s\)", "s", text)
    wrappers = {"(": ")", "[": "]", "{": "}", '"': '"', "“": "”", "‘": "’"}
    while len(text) > 1 and wrappers.get(text[0]) == text[-1]:
        text = text[1:-1].strip()
    mode, raw = proposed(text)
    raw = raw.rstrip(" .!?")
    # Uppercase duration abbreviations can be cosmetic. Keep scientific
    # prefixes case-sensitive (e.g. mg and Mg represent different scales).
    raw = re.sub(r"(?i)(?<![a-z])(?:min|sec|hr)s?\b", lambda m: m[0].lower(), raw)
    if _AMOUNT.fullmatch(raw):
        return mode, magnitude(req, raw)

    # Scan each full numeric token once, before interpreting its packaging.
    # Do not treat the denominator, exponent or unsigned suffix as a value.
    scalar = (
        r"(?:"
        + _DECIMAL
        + r"\s*/\s*"
        + _DECIMAL
        + "|"
        + _DECIMAL
        + r"e[+-]?[0-9]+|"
        + _NUMBER
        + ")"
    )
    raw = unicodedata.normalize("NFC", raw)
    tokens = re.finditer(
        r"(?<!\w)(?:(?P<num>[-−+]?\s*"
        + scalar
        + r")(?![\d/])(?P<suffix>"
        + _UNIT_TEXT
        + r")?(?!\w)|(?P<unit>"
        + _UNIT_TEXT
        + r"))",
        raw,
        re.I,
    )
    numbers, units, order = [], [], []
    end = 0
    # A different commitment can clear a prior objection only if the
    # entire frame is understood. Keep unparsed prose out of this proof.
    residual = []
    for token in tokens:
        residual.append(raw[end : token.start()])
        # Never commit to a partial magnitude. Unrecognized numerals,
        # including superscripts or a denominator with an ordinal ending,
        # make the previous attempt unresolved.
        if any(c.isnumeric() for c in raw[end : token.start()]):
            return mode, None
        end = token.end()
        if token["num"]:
            value = token["num"].strip()
            if value.startswith(("-", "−")):
                return mode, None
            value = value.removeprefix("+").strip()
            amount = number(value)
            if amount is None:
                mantissa, exp, power = value.lower().partition("e")
                try:
                    if exp:
                        # Limit the exponent by magnitude, independent of
                        # presentation zeros, before constructing a power.
                        digits = power.lstrip("+-").lstrip("0") or "0"
                        if len(digits) > 2:
                            return mode, None
                        exponent = int(digits) * (-1 if power.startswith("-") else 1)
                        amount = Fraction(mantissa) * Fraction(10) ** exponent
                    else:
                        numerator, denominator = value.split("/")
                        amount = Fraction(numerator.strip()) / Fraction(denominator.strip())
                except (ValueError, ZeroDivisionError):
                    return mode, None
            order.append("number")
            numbers.append(amount)
        unit = token["unit"] or token["suffix"]
        if unit:
            if unit.lower() in _SYMBOLS and not unit.islower():
                return mode, None
            order.append("unit")
            units.append(_UNIT[unit.lower()])
    residual.append(raw[end:])
    if any(c.isalpha() for fragment in residual for c in fragment):
        mode = req.contract.mode
    if any(c.isnumeric() for c in raw[end:]):
        return mode, None
    if not units and req.numeric and req.target:
        units.append(req.target)
    if numbers and len(numbers) == len(units):
        # Pair only adjacent, consistent token orders. Inspect the exact
        # totals already parsed, without a second narrower tokenization.
        if len(numbers) > 1 and order not in (
            ["number", "unit"] * len(numbers),
            ["unit", "number"] * len(numbers),
        ):
            return mode, None
        totals = set()
        for amount, unit in zip(numbers, units):
            dim, scale = _SCALE[unit]
            if dim not in req.dimensions or dim not in ("duration", "calendar", "mass", "length"):
                return mode, None
            totals.add((dim, str(amount * scale)))
        if len(totals) == 1:
            return mode, totals.pop()
    return mode, None


def proposed(text):
    if match := re.fullmatch(r"(?i)possibly (.+)", text):
        return "open", match[1]
    if match := re.fullmatch(r"(?i)(.+) was suggested", text):
        return "suggested", match[1]
    return "actual", text


# Direct predicate with an independently delimited subject. No embedding,
# negation or condition may be silently dropped from this grammar.
_TIME_VERBS = ("lasted", "took", "ran for", "spoke for", "stayed in second place for")
_LENGTH_VERBS = ("traveled", "travelled")
_MASS_VERBS = ("weighs", "weighed")
_VERBS = (*_TIME_VERBS, *_LENGTH_VERBS, *_MASS_VERBS, "measured", "measures", "was", "is")
# A noun phrase is licensed by its form. Do not let an arbitrary sequence of
# words swallow a higher predicate, a negation or a report of someone else's claim.
_TITLE = r"(?-i:[A-Z][\w-]*(?: [A-Z][\w-]*){0,5})"


def indirect(subject):
    return re.match(
        r"the .+ (?:chosen|selected|commissioned|created|produced) (?:for|by) ",
        subject.partition(" of ")[2],
    )


_PLAIN_NOUN = r"(?:the (?:(?:original|listed) )?[\w-]+|the ratio used|[\w-]+(?: \d+)?|the \w+ and the \w+ both)"
_NOUN = (
    r"(?:the (?:(?:original|listed) )?[\w-]+(?: (?:of )?" + _TITLE + r")?"
    r"|the " + _TITLE + r" [\w-]+|the ratio used|[\w-]+(?: \d+)?|the \w+ and the \w+ both)"
)
_PARTICIPLE = {"spoken for": "spoke for", "run for": "ran for", "taken": "took", "been": "was"}
_DIRECT = re.compile(
    r"(?P<owner>" + _NOUN + r")\s+"
    r"(?:(?P<modal>(?:may|might|could) have |possibly |perhaps )|actually )?"
    r"(?P<verb>" + "|".join((*_VERBS, *_PARTICIPLE)) + r")\s*$",
    re.I,
)
_CUE = re.compile(
    r"\b(?:may|might|could|possibly|possible|potentially|perhaps|maybe|probably|likely|unlikely|supposedly|apparently|allegedly|reportedly|roughly|estimat\w*|approximat\w*|suggest\w*|believ\w*|said|says|told|claim\w*|report(?:s|ed)? that|denied|if|unless|assuming|conditional|would|should|can|cannot|no|none|nothing|nobody|neither|not|never|either|or)\b",
    re.I,
)
_BOUNDARY = re.compile(r"(?<=[.!?;])(?=\s|$)")


def statement_frame(text):
    """Separate direct time and correction prefixes before assigning roles."""
    text = re.sub(r"^Correction:\s*", "", text.lstrip(), flags=re.I)
    dated = _PERIOD.match(text)
    return (text[dated.end() :].lstrip(", "), dated[1].casefold()) if dated else (text, "")


def other_label(clause, policy):
    """Discharge only a direct predicate with a distinct explicit event."""
    if not re.fullmatch(_LABEL, policy.owner):
        return False
    from .measurements import _AMOUNT, quantity

    clause, _ = statement_frame(clause)
    m = re.match(
        r"^("
        + _LABEL
        + r")\s+(?i:(?:(?:might|may|could) have |possibly )?(?:"
        + "|".join(_VERBS)
        + r") )",
        clause,
    )
    if not m or m[1] == policy.owner or re.search(r"\b" + re.escape(policy.owner) + r"\b", clause):
        return False
    # The article in a separate event's "an hour" establishes a
    # measurement, but it cannot supply a numeric witness for this event.
    value = re.sub(r"(?i)^an? (?=[a-z])", "one ", clause[m.end() :].strip().rstrip(".!?;"))
    amount = _AMOUNT.fullmatch(value)
    return bool(amount and quantity(amount))


def without_labels(clause):
    text, _ = statement_frame(clause)
    text = re.sub(r"(?i)(?<=[\w])['’]s(?=\s+" + _QUALIFIED_PROPERTY + r"\b)", "", text)
    text = re.sub(r"^(?i:(?:the )?" + _PROPERTY + r" of )" + _LABEL + r"(?=\s|[:=])", "", text)
    return re.sub(r"^" + _LABEL + r"(?=\s+\w|['’]s\b)", "", text)


def clauses(text):
    return _BOUNDARY.split(text)


_METADATA_FIELD = re.compile(
    r"(?i)(?:(?:give|report|state|identify|list|what|which) (?:(?:is|was|are|were) )?)?"
    r"(?:(?P<possessor>(?:the )?[\w-]+)['’]s |(?:its|the) )?"
    r"(?:(?P<property>" + _PROPERTY + r") )?"
    r"(?P<role>title|name|code|identifier|id|label)"
    r"(?: (?:of|for) (?P<actor>(?:the )?[\w-]+(?: of [\w-]+)?))?(?: verbatim)?"
)


@dataclass(frozen=True)
class Companion:
    role: str
    property: str
    owner: str
    inline: bool


def _role(text):
    return "identifier" if text.lower() == "id" else text.lower()


def _axis(value):
    text = " ".join((value or "").casefold().split())
    return "runtime" if re.fullmatch(r"run(?:ning)?[ -]?time", text) else text


def _related_axes(left, right):
    """Related metadata can raise a conflict without granting credit."""
    return left == right or any(
        left in group and right in group
        for group in (
            {"runtime", "duration", "elapsed time", "length of time", "amount of time"},
            {"mass", "weight"},
        )
    )


def companion_field(clause, witness):
    """Check the entire companion role against the credited direct subject."""
    if re.fullmatch(
        r"(?i)(?:who (?:spoke|was (?:the )?speaker)|(?:give|identify|name) (?:the )?speaker)",
        clause,
    ):
        clause = "the speaker's name"
    field = _METADATA_FIELD.fullmatch(clause)
    if not field:
        return None
    kind = _role(field["role"])
    axis = _axis(field["property"])
    owner = witness["owner"]
    inline = False
    if kind == "title" and witness.get("title"):
        owner = owner.removesuffix(" " + witness["title"])
        inline = True
    elif kind == "name" and witness.get("paired_actor"):
        inline = True
    if inline and axis:
        return None
    for wanted in (field["actor"], field["possessor"]):
        if not wanted or wanted.casefold() == owner.casefold():
            continue
        if wanted.casefold() in ("the speaker", "speaker") and witness.get("speaker"):
            continue
        return None
    return Companion(kind, axis, owner, inline)


_METADATA = re.compile(
    r"(?i)\s*(?:correction:\s*)?(?:the )?(?:(?P<property>" + _PROPERTY + r") )?"
    r"(?P<role>title|name|code|identifier|id|label)"
    r"(?: of (?P<actor>(?:the )?[\w-]+(?: of [\w-]+)?))? (?:is|was) "
    r"(?P<value>" + _TITLE + r"|[\w-]+)[.!]?\s*"
)


def metadata(clause):
    m = _METADATA.fullmatch(clause)
    if (
        not m
        or m["role"].lower() in ("name", "title")
        and (_CUE.search(m["value"]) or _INTENT.search(m["value"]))
    ):
        return None
    return m


def companion(field, expected, witness, inventory, cited):
    """Check direct metadata independently of the answer's magnitude.

    A bare title can refer to the one subject measured in its own passage.
    A separate metadata passage needs an explicit matching owner. Rival
    metadata can veto a claim but cannot itself supply missing credit.
    """
    from .measurements import _AMOUNT

    role, axis = field.role, field.property
    owners = {field.owner.casefold()}
    if role == "name" and witness.get("speaker"):
        owners.update(("the speaker", "speaker"))
    # An inline source supplies positive credit. It never excuses an
    # inconsistent assignment elsewhere in the original inventory.
    found = None
    if field.inline:
        if expected != (witness["title"] if role == "title" else witness["owner"]):
            return None
        found = dict(
            role=role,
            property=axis,
            **{k: witness[k] for k in ("source", "file", "span", "digest")},
        )
    for passage in inventory():
        offset = passage.offset
        for part in clauses(passage.text):
            raw = part.encode()
            start = offset
            offset += len(raw)
            m = metadata(part)
            if not m or _role(m["role"]) != role:
                continue
            observed_axis = _axis(m["property"])
            if not _related_axes(axis, observed_axis):
                continue
            actor = m["actor"]
            if actor and actor.casefold() not in owners:
                if distinct_subjects(field.owner, actor):
                    continue
                return None
            if not actor and (
                passage.uid != witness["source"] or len(list(_AMOUNT.finditer(passage.text))) != 1
            ):
                return None
            if m["value"] != expected:
                return None
            if passage.uid in cited and observed_axis == axis:
                found = dict(
                    role=role,
                    property=axis,
                    source=passage.uid,
                    file=passage.file,
                    span=[start, start + len(raw)],
                    digest=digest(raw),
                )
    return found


def candidate(clause, dimensions, policy, *, measured_passage=False):
    if metadata(clause):
        return False
    # A detached clause has no length limit. Require a separate
    # measurement (checked below), a metadata assignment or a standalone
    # schedule entry. Never infer independence from a missing cue.
    if policy.inventory or measured_passage:
        from .measurements import _AMOUNT

        fragment = clause.strip().rstrip(".!?;").strip()
        if (
            fragment
            and not _AMOUNT.search(fragment)
            and not re.fullmatch(
                r"(?i)(?:(?:the )?(?:title|name|code|identifier) (?:is|was) [\w-]+|"
                r"[\w-]+ at (?:noon|midnight|dawn|dusk))",
                fragment,
            )
        ):
            return True
    # An ungrounded backward reference or a revised commitment may
    # reopen an earlier value. Never use it to establish an assertion.
    if policy.inventory and (
        re.search(
            r"(?i)\bthe (?:event|claim|report|assertion|value|figure|possibility|number|statement|suggestion)\b",
            clause,
        )
        or _CUE.search(clause)
        or _INTENT.search(clause)
        or re.search(r"(?i)\b(?:it|that|this|those|these|former|latter|earlier|previous)\b", clause)
    ):
        return True
    if policy.owner and re.search(
        r"\b" + re.escape(policy.owner) + r"\b",
        clause,
        0 if re.fullmatch(_LABEL, policy.owner) else re.I,
    ):
        return True
    if re.search(
        r"(?i)\b(?:correction|rul(?:e|es|ed|ing) out|impossible|retracted|withdrawn|superseded|refuted|disproved|rescinded|incorrect|invalidated|overturned|disconfirmed)\b|\b\d+:\d+:\d+",
        clause,
    ) or (
        policy.mode != "suggested"
        and re.match(
            r"(?i)^\s*(?:it|that|this|those|these|the (?:claim|report|assertion|value|figure|possibility|number|statement|suggestion))\b",
            clause,
        )
    ):
        return True
    verbs = []
    if {"duration", "calendar"}.intersection(dimensions):
        verbs.extend(
            (
                *_TIME_VERBS,
                "last",
                "duration",
                "elapsed time",
                "length of time",
                "run(?:ning)?[ -]?time",
            )
        )
    if "length" in dimensions:
        verbs.extend((*_LENGTH_VERBS, "length", "distance"))
    if "mass" in dimensions:
        verbs.extend((*_MASS_VERBS, "mass", "weight"))
    return bool(verbs and re.search(r"\b(?:" + "|".join(verbs) + r")\b", clause, re.I))


def _work(text):
    m = re.fullmatch(r"(?i)the (broadcast|recording|speech|talk)(?: of ([a-z][\w-]*))?", text)
    if m:
        return ("speech" if m[1].lower() == "talk" else m[1].lower(), (m[2] or "").lower())


_ADVERB = re.compile(
    r"(?i)(?:^|\s)(?:at (?:most|least)|sometimes|often|seldom|always|once|twice|ever|again|then|almost|about|around|over|under|near|nearly|just|even|only|also|still|perhaps|soon|usually|roughly|circa|instead|now|already|too|too often|more|less|barely|quite|rather|yet|here|there)\b"
)


@lru_cache(maxsize=1)
def _modifiers():
    """Pinned WordNet 3.0 English lemmas. Only a veto, never a name list."""
    data = files("myrmia").joinpath("wordnet-modifiers.txt").read_bytes()
    if (
        sha256(data).hexdigest()
        != "89bedeedf10961539f0b17d690630fb40ef5ead58735ec0130093cb633c4dd3b"
    ):
        raise ValueError("Changed WordNet modifier inventory")
    return frozenset(data.decode("ascii").splitlines())


@lru_cache(maxsize=1)
def _given_names():
    """A bounded spelling vocabulary for unanchored English roles only."""
    data = files("myrmia").joinpath("given-names.txt").read_bytes()
    if (
        sha256(data).hexdigest()
        != "607b065552b765c6174b6972137199c6bfcafce6f39ed98c45788b315c781d53"
    ):
        raise ValueError("Changed first name inventory")
    return frozenset(data.decode("ascii").splitlines())


def _actor_name(text, *, anchored=False):
    """Only simple names can establish a separate actor alongside a work."""
    return (
        re.fullmatch(r"[a-z]{2,}", text)
        and text
        not in {
            "we",
            "us",
            "you",
            "her",
            "him",
            "his",
            "our",
            "them",
            "me",
            "my",
            "your",
            "all",
            "everyone",
            "everybody",
            "anyone",
            "anybody",
            "any",
            "every",
            "some",
            "he",
            "she",
            "it",
            "they",
            "that",
            "this",
            "those",
            "these",
            "former",
            "latter",
            "earlier",
            "previous",
            "someone",
            "something",
            "one",
            "another",
            "either",
            "neither",
            "each",
            "both",
            "nobody",
            "nothing",
            "none",
            "correction",
            "there",
            "who",
            "broadcast",
            "recording",
            "speech",
            "talk",
            "programme",
            "program",
            "event",
            "show",
            "time",
            "value",
            "figure",
            "interval",
        }
        and not re.fullmatch(_QUALIFIED_PROPERTY + "|" + _MODIFIER, text)
        and not _ADVERB.search(text)
        and (text == "may" or not _CUE.search(text))
        and text not in _modifiers()
        and (anchored or text in _given_names())
    )


def distinct_subjects(actor, owner):
    """Require positive evidence of distinct direct subjects in either order.

    The question may already have been case-folded. Preserve capitalization
    requirements for source names. A local code might denote a named work.
    """
    if not actor or actor.casefold() == owner.casefold():
        return False
    wanted, given = _work(actor), _work(owner)
    if any(work and work[1] and not _actor_name(work[1]) for work in (wanted, given)):
        return False
    if wanted and given:
        # A missing complement can be a shorter reference to the same work.
        return wanted[0] != given[0] or bool(wanted[1] and given[1] and wanted[1] != given[1])
    if given:
        return bool(_actor_name(actor.casefold()) and actor.casefold() != given[1])
    if not re.fullmatch(r"[A-Z](?:[a-z]+|[0-9]+)?", owner):
        return False
    if owner == "I" and not re.fullmatch(_LABEL, actor):
        return False
    if wanted:
        return bool(_actor_name(owner.casefold()) and owner.casefold() != wanted[1])
    return bool(
        (re.fullmatch(_LABEL, actor) or _actor_name(actor.casefold()))
        and (re.fullmatch(_LABEL, owner) or _actor_name(owner.casefold()))
    )


def check_clause(passage, match, policy, dimension, *, wrapped_title=False):
    """Return the field association, operator and original statement handle."""
    text = passage.text
    start = max((b.end() for b in _BOUNDARY.finditer(text, 0, match.start())), default=0)
    end_match = _BOUNDARY.search(text, match.end())
    end = end_match.start() if end_match else len(text)
    if text[end - 1] == ";":
        # A semicolon can introduce a caveat. Only a new independently
        # recognized statement can end the scope of the first assertion.
        from .measurements import _AMOUNT

        tail = (text[end:] + passage.after).lstrip()
        next_value = _AMOUNT.search(tail)
        if not next_value or not _DIRECT.fullmatch(tail[: next_value.start()]):
            return "unknown", None
    if text[end - 1] == "?" or passage.after.lstrip().startswith("?") and not end_match:
        return "unknown", None
    if end > match.end() and text[end - 1] in ".;!":
        end -= 1
    while start < match.start() and text[start].isspace():
        start += 1
    left = text[start : match.start()]
    if wrapped_title:
        # Only the parser's view of the name can ignore soft wrapping.
        # Keep match, original clause boundaries and receipt bytes intact.
        left = unicodedata.normalize("NFC", left)
        left = re.sub(r"(?<=\w)(?:[^\S\r\n]*(?:\r\n?|\n)[^\S\r\n]*|[^\S\r\n]+)(?=[A-Z])", " ", left)
    right = text[match.end() : end]
    # May as a date or a subject is not an operator.
    left, period = statement_frame(left)
    prefix = passage.before if not text[:start].strip() else ""
    suffix = passage.after if not end_match else ""
    if (prefix and not re.search(r"[.!?;]\s*$", prefix)) or (
        suffix and not re.match(r"\s*[.!?;]", suffix)
    ):
        return "unknown", None
    # Keep the property separate from both the object and scale.
    # Width and height share a dimension, never an evidence slot.
    attribute = ""
    possessor = re.fullmatch(r"(?i)(" + _NOUN + r")['’]s (" + _PROPERTY + r") (was|is) ", left)
    if possessor:
        attribute = possessor[2].lower()
        left = possessor[1] + " " + possessor[3] + " "
    column = re.fullmatch(
        r"(?i)(?:the )?("
        + _PROPERTY
        + r")(?: of (.+?))?(?:\s*[:=]\s*| ((?:(?:might|may|could) have been|(?:possibly |perhaps )?(?:was|is))) )",
        left,
    )
    if column:
        attribute = column[1].lower()
        if column[2]:
            left = column[2] + " " + (column[3] or "was") + " "
    axes = {"width", "height", "depth", "distance", "length"}
    if attribute:
        allowed = (
            {"mass"}
            if attribute in {"mass", "weight"}
            else {"length", "duration", "calendar"}
            if attribute == "length"
            else {"length"}
            if attribute in axes
            else {"duration", "calendar"}
        )
        if dimension not in allowed:
            return "unknown", None
    if attribute in axes and policy.attribute in axes and attribute != policy.attribute:
        return "outside", None
    direct = _DIRECT.fullmatch(left)
    if policy.course and direct:
        return "unknown", None
    owner = direct["owner"] if direct else ""
    if policy.display and owner.casefold() != "the listed time":
        return "unknown", None
    possible = bool(direct and direct["modal"])
    verb = direct["verb"].lower() if direct else ""
    if verb in _PARTICIPLE:
        if not (direct["modal"] or "").lower().endswith("have "):
            return "unknown", None
        verb = _PARTICIPLE[verb]
    if policy.role_verb and verb == policy.role_verb:
        # When the question supplies an actor, bind that same actor to
        # both slots. An unrelated name cannot fill the companion field.
        key = policy.owner or policy.subject
        anchored = key not in (
            "",
            "it",
            "he",
            "she",
            "they",
            "the speaker",
            "the talk",
            "the speech",
        )
        if anchored and owner.casefold() != key.casefold():
            return "unknown", None
        if not (
            anchored
            and re.fullmatch(_LABEL, key)
            and key == owner
            and owner != "I"
            or re.fullmatch(r"[A-Z][a-z]+", owner)
            and _actor_name(owner.casefold(), anchored=anchored)
        ):
            return "unknown", None
    # A capitalized modifier can introduce an elliptical correction.
    # Its occurrence cannot identify a new actor or resolve a speaker.
    # Explicit identifiers, possessed properties and independently named
    # subjects have their own structural checks below.
    if (
        direct
        and not attribute
        and re.fullmatch(r"[A-Z][a-z]+", owner)
        and owner.casefold() != (policy.owner or policy.subject).casefold()
        and owner.casefold() in _modifiers()
    ):
        return "unknown", None
    if (
        direct
        and not policy.role_verb
        and not right.strip()
        # Capitalization alone cannot distinguish an actor from a
        # shortened subject or modifier ("Transmission lasted ...").
        # Require a structurally identified work, key, possessed property
        # or a separate activity. An anonymous heading is not an actor.
        and not (column and not column[2])
        and (
            _work(owner)
            or re.fullmatch(_LABEL, owner)
            or attribute
            or verb in ("spoke for", "stayed in second place for", *_LENGTH_VERBS, *_MASS_VERBS)
            or verb == "ran for"
            and not re.match(r"(?i)Correction:", text[start:])
        )
        and distinct_subjects(policy.owner or policy.subject, owner)
    ):
        return "outside", None
    if (
        policy.owner
        and owner != policy.owner
        and (re.fullmatch(_LABEL, policy.owner) or owner.casefold() != policy.owner.casefold())
    ):
        if re.fullmatch(_LABEL, policy.owner) and re.fullmatch(_LABEL, owner) and not right.strip():
            return "outside", None
        return "unknown", None
    # Assign the actor before requiring an axis for this field.
    # An explicit journey measures distance, not an object's extent.
    if (
        policy.attribute in ("width", "height", "depth", "length")
        and verb in _LENGTH_VERBS
        and dimension == "length"
        and not right.strip()
    ):
        return "outside", None
    if policy.attribute in ("width", "height", "depth") and not attribute:
        return "unknown", None
    if policy.period and policy.period != period:
        return "unknown", None
    if (
        policy.predicates
        and not left
        and re.fullmatch(r"were (?:reserved|allocated) for \w+", right.strip(), re.I)
    ):
        return "outside", None
    if (
        policy.subject
        and owner.casefold() in ("it", "he", "she", "they")
        and owner.casefold() != policy.subject
    ):
        return "unknown", None
    bridge_title = ""
    if (
        policy.subject
        and not (policy.role_verb and verb == policy.role_verb)
        and (
            bool(policy.predicates)
            or owner.lower().startswith("the ")
            or re.fullmatch(_LABEL, owner)
            or owner.istitle()
            and owner not in ("It", "They", "He", "She")
            and not policy.subject.startswith("the ")
        )
    ):
        head_only = (
            dimension == "length"
            and policy.subject == "the recording tape"
            and owner.casefold() == "the tape"
        )
        named_title = (
            policy.title_slot
            and owner.casefold().startswith(policy.subject + " ")
            and re.fullmatch(_TITLE, owner[len(policy.subject) + 1 :])
        )
        # For a multi-hop description the subject head and action must
        # agree here. The separate chain check must still resolve the title.
        stem = policy.subject.partition(" of ")[0]
        linked = (
            indirect(policy.subject)
            and owner.casefold().startswith(stem + " of ")
            and re.fullmatch(_TITLE, owner[len(stem) + 4 :])
        )
        if linked and policy.subject != owner.casefold():
            bridge_title = owner[len(stem) + 4 :]
        both = re.fullmatch(r"(the [\w-]+) and (the [\w-]+) both", owner.casefold())
        member = both and policy.subject in both.groups()
        if policy.subject != owner.casefold() and not (
            member or head_only or named_title or linked
        ):
            return "unknown", None
    if policy.predicates and verb not in policy.predicates:
        # Two specific activities of the same actor need not take the
        # same time. A generic elapsed-time statement remains ambiguous.
        activities = {"ran for", "spoke for", "stayed in second place for"}
        event = {"lasted", "took"}
        separate = {"spoke for", "stayed in second place for"}
        if (
            not policy.role_verb
            and not right.strip()
            and dimension in ("duration", "calendar")
            and (
                verb in separate
                and event.intersection(policy.predicates)
                or (verb in event or attribute == "duration")
                and set(policy.predicates) <= separate
            )
        ):
            return "outside", None
        if (
            verb in activities
            and set(policy.predicates) <= activities
            and not right.strip()
            and dimension in ("duration", "calendar")
        ):
            return "outside", None
        if not (
            attribute == "duration" and verb in ("was", "is") and "lasted" in policy.predicates
        ):
            return "unknown", None
    # A bare one-word work title is allowed in direct recording descriptions.
    # Longer titles require the request, relationship or companion title slot.
    # Frequency modifiers and bounds never count as names.
    if _ADVERB.search(owner):
        return "unknown", None
    bare_title = re.fullmatch(r"(?i:the (?:recording|film|show|book|song)) [A-Z][a-z]+", owner)
    title = ""
    if direct and not re.fullmatch(_PLAIN_NOUN, owner, re.I):
        if policy.title_slot:
            titled = re.fullmatch(r"(?i:the [\w-]+) (" + _TITLE + ")", owner)
            if not titled:
                return "unknown", None
            title = titled[1]
        elif (
            not bare_title
            and owner.casefold() != policy.subject
            and owner.casefold() != policy.owner.casefold()
            and not (" of " in policy.subject and " of " in owner.casefold())
        ):
            return "unknown", None
    # Capitalization alone cannot turn an operator into part of a title.
    if re.search(r"(?i)\s+(?:almost|\w+ly)\b", owner):
        return "unknown", None
    # A capitalized May in an explicit matching name complement binds
    # the noun. A following modal still belongs to the predicate.
    named_may = owner == "May" or (
        owner.endswith(" of May")
        and owner.casefold() == (policy.owner or policy.subject).casefold()
        and not _CUE.search(owner[:-3])
    )
    if _CUE.search(owner) and not named_may:
        return "unknown", None
    if direct:
        if (
            (verb in _TIME_VERBS and dimension not in ("duration", "calendar"))
            or (verb in _MASS_VERBS and dimension != "mass")
            or (verb in _LENGTH_VERBS and dimension != "length")
        ):
            return "unknown", None
    # Non-modal measured tables and two explicit distance/time constructions.
    # They cannot expand the direct event grammar or establish a suggestion.
    includes = (
        direct
        and not possible
        and not policy.owner
        and re.fullmatch(r", including (?:the |an? )[\w -]+", right, re.I)
        and not _CUE.search(right)
    )
    if not direct or right.strip() and not includes:
        if policy.owner or policy.mode != "actual":
            return "unknown", None
        from .measurements import _AMOUNT, quantity, _SCALE

        def scale(m):
            parsed = quantity(m)
            return parsed and _SCALE[parsed[0]][0]

        def travel():
            if left.endswith(" in ") and dimension == "duration":
                prefix = left[:-4]
                return (
                    any(
                        m.end() == len(prefix)
                        and scale(m) == "length"
                        and (not policy.course or str(quantity(m)[1]) == policy.course)
                        and re.fullmatch(_PLAIN_NOUN + r" ran ", prefix[: m.start()], re.I)
                        for m in _AMOUNT.finditer(prefix)
                    )
                    and not right.strip()
                )
            if right.startswith(" to go ") and verb == "took":
                distance = _AMOUNT.fullmatch(right[7:])
                return distance and scale(distance) == "length"
            if dimension == "length" and not right.strip():
                return any(
                    scale(m) == "duration"
                    and left[m.end() :] == " to go "
                    and re.fullmatch(_PLAIN_NOUN + r" took ", left[: m.start()], re.I)
                    for m in _AMOUNT.finditer(left)
                )
            return False

        table = re.fullmatch(_PROPERTY + r"\s*[:=]\s*", left, re.I) and not right.strip()
        reserved = not left and re.fullmatch(
            r"were (?:reserved|allocated) for \w+", right.strip(), re.I
        )
        if policy.course and not travel():
            return "unknown", None
        if not (table or reserved or travel()) or possible or _CUE.search(left):
            return "unknown", None
    raw = text[start:end].encode()
    offset = passage.offset + len(text[:start].encode())
    ref = dict(
        owner=owner,
        title=title,
        bridge_title=bridge_title,
        predicate=verb,
        attribute=attribute,
        paired_actor=bool(policy.role_verb and verb == policy.role_verb),
        speaker=policy.role_verb == "spoke for" and verb == policy.role_verb,
        span=[offset, offset + len(raw)],
        digest=digest(raw),
        source=passage.uid,
        file=passage.file,
    )
    return ("possible" if possible else "actual"), ref


def comparison_field(policy, handle, dimension):
    # Only an independently keyed subject can join two source occurrences.
    # Anonymous observations retain their own occurrence as identity.
    event = policy.owner or handle
    return Field(event, "observed " + dimension, "direct", "one event", "original")


def challenge(policy, match, evidence, strength, amount):
    """Check one same-event observation against the credited claim.

    The credited assertion is always present. An uncited observation may
    invalidate it, but cannot replace the witness or qualify a bare answer.
    This fold is valid for a single exclusive quantity, never a joint query.
    """
    witness = match["scope"]
    field = comparison_field(policy, witness["decision"], match["dimension"])
    wanted = Atom(field, match["amount"])
    credited = scope.Assertion((wanted,), (witness["decision"],), possible=policy.mode != "actual")
    rival = scope.Assertion(
        (Atom(field, str(amount)),), (digest(canonical(evidence)),), possible=strength == "possible"
    )
    return scope.decide(
        scope.Question((wanted,), intent=policy.mode),
        [scope.Reading((credited, rival), exclusive=(field,))],
    )


def receipt(
    req, value, match, evidence, output_unit, source_unit, dimension, total, original, strength
):
    """Bind one already checked direct occurrence to its scoped output."""
    policy = req.contract
    handle = digest(canonical(evidence))
    field = comparison_field(policy, handle, dimension)
    atom = Atom(field, str(total))
    assertion = scope.Assertion(
        (Atom(field, str(original)),), (handle,), possible=strength == "possible"
    )
    request = scope.Question((atom,), intent=policy.mode)
    decision = scope.decide(request, [scope.Reading((assertion,))])
    if not decision.supported:
        return None
    return dict(
        **evidence,
        mode=policy.mode,
        decision=decision.commitment,
        rendering=digest(canonical([value, match[0], output_unit, source_unit, "standalone"])),
    )
