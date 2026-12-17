"""Exact, source-backed measurements in short answers.

Check a small grammar of direct quantities and explicit conversions. A number
can never select its own unit from a document. Identity, relevance and the
meaning of prose remain separate support and challenge decisions.
"""

from dataclasses import dataclass, replace
from fractions import Fraction
import re
import unicodedata

from .delivery import digest, canonical
from . import measurement_scope as scoped
from .quantities import SCALES

# Each key denotes one unit, including full word and abbreviation variants.
# Do not treat calendar months and years as constant numbers of seconds.
_ALIASES = {
    "ms": "ms millisecond milliseconds",
    "s": "s sec secs second seconds",
    "min": "min mins minute minutes",
    "h": "h hr hrs hour hours",
    "day": "day days",
    "week": "week weeks",
    "year": "yr yrs year years",
    "month": "month months",
    "mm": "mm millimeter millimeters millimetre millimetres",
    "cm": "cm centimeter centimeters centimetre centimetres",
    "m": "m meter meters metre metres",
    "km": "km kilometer kilometers kilometre kilometres",
    "mg": "mg milligram milligrams",
    "g": "g gram grams",
    "kg": "kg kilogram kilograms",
    "%": "% percent percentage",
}
_SCALE = {k: (dim, Fraction(n)) for dim, items in SCALES.items() for k, n in items.items()}
_SCALE.update(
    ms=("duration", Fraction(1, 1000)),
    day=("duration", Fraction(86400)),
    week=("duration", Fraction(604800)),
    month=("calendar", Fraction(1)),
    year=("calendar", Fraction(12)),
)
_SCALE["%"] = ("ratio", Fraction(1, 100))
_SCALE[":"] = ("ratio", Fraction(1))
_UNIT = {word: key for key, names in _ALIASES.items() for word in names.split()}
_SYMBOLS = {"ms"} | set(SCALES["mass"]) | set(SCALES["length"]) | set(SCALES["duration"])
_UNIT_STEM = "(?:" + "|".join(sorted(_UNIT, key=len, reverse=True)) + ")"
_UNIT_TEXT = _UNIT_STEM + r"(?!\w)"
_SMALL = dict(
    zip(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(),
        range(20),
    )
)
_TENS = dict(
    zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10))
)
_WORD = r"(?:" + "|".join((*_SMALL, *_TENS)) + r")"
_DECIMAL = r"(?:[0-9]{1,25}(?:\.[0-9]{1,20})?|\.[0-9]{1,20})"
_NUMBER = r"(?:" + _DECIMAL + "|" + _WORD + r"(?:[ -]" + _WORD + r")?)"
_AMOUNT = re.compile(
    r"(?<!\w)(?P<value>"
    + _NUMBER
    + r")\s*(?:(?P<unit>"
    + _UNIT_TEXT
    + r")|:\s*(?P<den>"
    + _DECIMAL
    + r")(?!\w))",
    re.I,
)
_BARE = re.compile(_NUMBER, re.I)
_TIME = ("duration", "calendar")


def number(text):
    if re.fullmatch(_DECIMAL, text):
        return Fraction(text)
    parts = text.casefold().replace("-", " ").split()
    if len(parts) == 1:
        return _SMALL.get(parts[0], _TENS.get(parts[0]))
    if len(parts) == 2 and parts[0] in _TENS and parts[1] in _SMALL and 0 < _SMALL[parts[1]] < 10:
        return _TENS[parts[0]] + _SMALL[parts[1]]
    return None


@dataclass(frozen=True)
class Request:
    dimensions: tuple[str, ...]
    target: str = ""
    legacy_exact: bool = False
    auto_convert: bool = False
    source_scale: bool = False
    verbatim: bool = False
    numeric: bool = False
    input_unit: str = ""
    input_total: Fraction | None = None
    contract: scoped.Contract | None = None
    bridge_question: str = ""


_DIRECTIVE = re.compile(
    r"(?:^|(?<=[?!;.\n]))[ \t]*(?:please\s+)?(?:answer|respond|report|give|return|provide|express)"
    r"(?:\s+(?:only|just))?(?:\s+(?:(?:the|a|an|your|my|its)\s+)?"
    r"(?:(?:short|brief|bare|exact|concise|single|plain|final|numeric|numerical)\s+)*"
    r"(?:answer|response|result|value))?(?:\s+only)?\s+in\s+"
    r"(?P<scale>(?:(?:square|cubic)\s+)?" + _UNIT_STEM + r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁻]*(?!\w)"
    r"(?:[ \t]*(?:and\b|or\b|per\b|/|&|,)[ \t]*(?:in\s+)?" + _UNIT_TEXT + r")*)"
    r"(?:[ \t]+only)?[ \t]*(?:[.!]|(?=[?;\n]|$)|(?P<more>,?\s+and\s+|,\s*)(?=[a-z]))",
    re.I,
)


_FOCUS = r"(?:only|just|solely|exclusively)"


def unit_policy(task, *, revision=26):
    """Separate standalone unit constraints before parsing positive targets.

    A negative instruction cannot supply the destination of a conversion.
    Return the remaining question, source-unit requirement and target list.
    A source constraint and a target are conjunctive, never last-writer-wins.
    """
    if revision >= 27:
        task = re.sub(
            r"(?im)(^|[.!?;]\s+)(?:target |output |answer )?units?\s*:\s*(?=" + _UNIT_TEXT + r")",
            r"\1Use ",
            task,
        )
    source_scale = False
    targets = []
    parts = []
    for sentence in re.split(r"(?<=[.!?;:])(?=\s)|(?<=\n)", task):
        content = sentence.strip().rstrip(".;!:").strip()
        label = re.match(r"(?i)^question:\s*", content)
        if label:
            content = content[label.end() :]
        content = re.sub(r"(?i)^please\s+", "", content)
        negative = re.fullmatch(
            r"(?i)(?:no\s+(?:unit\s+)?conversions?|(?:do not|don['’]t|never)\s+"
            r"(?:convert|change)(?:\s+(?:the\s+)?(?:answer|value|units?))?"
            r"(?:\s+(?:to|into|in)\s+" + _UNIT_TEXT + r")?)",
            content,
        )
        units = re.fullmatch(
            r"(?i)(?:use|keep|preserve|retain|answer|give|return|report|express|provide)"
            r"(?:\s+(?:the|your|its|my|answer|result|value|in|using|with|as|from|of|original|"
            r"source|same|given|reported|units?|unchanged|document|text|passage|stated|written))+",
            content,
        )
        destination = re.fullmatch(
            r"(?i)(?:use|(?:answer|return|give|report|respond|express|provide)"
            r"(?:\s+(?:the|your|answer|result|value|only))*\s+(?:in|using))\s+("
            + _UNIT_TEXT
            + r")",
            content,
        )
        if revision >= 27:
            content = re.sub(rf"(?i)^{_FOCUS}\s+(?=\w+\s)", "", content)
            content = re.sub(
                r"(?i)\s+(?:as (?:the |your )?(?:output )?units?|for (?:the |your )?(?:answer|result|output|response))$",
                "",
                content,
            )
            exclude = re.fullmatch(r"(?i)(.+?)\s*,?\s+not\s+(" + _UNIT_TEXT + ")", content)
            if exclude and re.search(r"(?i)\b" + _UNIT_TEXT + "$", exclude[1]):
                content = exclude[1]
        if (
            revision >= 27
            and not destination
            and not re.fullmatch(
                r"(?i)(?:give|provide|report|return|write|output) (?:the )?" + _UNIT_TEXT, content
            )
        ):
            # A standalone destination can carry a focus marker on either
            # side. Do not treat a unit inside a source phrase as an order.
            destination = re.fullmatch(
                r"(?i)(?:(?:use|return|report|give|answer|reply|respond|express|provide|output|write|state|show|print|supply|present|display|specify|list|format|render)"
                rf"(?:\s+(?:in|as|using|with|the|your|unit|units|of|answer|response|result|value|output|it|this|that|them|these|those|{_FOCUS}))*\s+|"
                rf"{_FOCUS}\s+|(?=\w+ (?:alone|{_FOCUS})$))("
                + _UNIT_TEXT
                + rf")(?:\s+(?:alone|{_FOCUS}))?",
                content,
            )
        if negative or (
            units
            and re.search(r"(?i)\bunits?\b", content)
            and re.search(
                r"(?i)\b(?:keep|retain|preserve|source|original|same|unchanged|reported|given|document|text|passage|stated|written)\b",
                content,
            )
        ):
            source_scale = True
        elif scale := _DIRECTIVE.fullmatch(content):
            # Consume the entire direction, including its terminator.
            # Neither punctuation nor an adjacent label is a field.
            targets.append("in " + scale["scale"])
        elif destination:
            targets.append("in " + destination[1])
        else:
            parts.append(sentence)
            continue
        if label:
            parts.append("Question: ")
    return "".join(parts).strip(), source_scale, targets


def instructions(task):
    """Collect standalone output-scale instructions without creating a field."""
    from .answer_fields import INTERROGATIVE, REQUEST, presentation, coordinated

    scales = []

    def consume(match):
        scales.append("in " + match["scale"])
        if match["more"] and not re.match(INTERROGATIVE + "|" + REQUEST, task[match.end() :], re.I):
            return "Identify "
        return ""

    # Normalize only the parser's working copy. The unmodified goal is
    # still quoted for review and committed in each receipt.
    task = re.sub(r"(?i)\b(ms|secs?|mins?|hrs?|yrs?)\.(?=\s*(?:and\b|or\b|,|&|/))", r"\1", task)
    # Keep unit annotations together before the field parser considers
    # commas and conjunctions. A list of scales remains unsupported.
    task = re.sub(
        r"[\[(]\s*(?:in\s+)?("
        + _UNIT_TEXT
        + r"(?:\s*(?:and\b|or\b|,|&|/)\s*(?:and\s+)?"
        + _UNIT_TEXT
        + r")*)\s*[\])]",
        lambda m: " in " + "/".join(re.findall(_UNIT_TEXT, m[1], re.I)),
        task,
        flags=re.I,
    )
    task = _DIRECTIVE.sub(consume, task).strip()
    # A presentation-only prefix is not itself the requested field. This
    # also handles "Return the exact answer. Question: How long ...?".
    lead = re.match(r"(?is)^([^.:!?\n]+)[.:!]\s*(?:question:\s*)?(.+)$", task)
    if lead and presentation(lead[1]):
        task = lead[2]
    task = re.sub(r",\s+(?=in\s+" + _UNIT_TEXT + ")", " ", task, flags=re.I)

    def scoped_scale(match):
        scale, body = match.groups()
        content = body.rstrip(" .!\t")
        ending = body[len(content) :]
        body = content
        # Scope the prefix to the measured nouns, regardless of their
        # order relative to a title or name. A plural property can also
        # introduce a coordinated list of subjects.
        names = coordinated(body)
        if names:
            shared = re.search(
                r"(?i)\b(?:lengths|durations|distances|heights|widths|depths|weights|masses|ages)\b",
                names[0],
            )
            parts = []
            pos = 0
            for name in names:
                end = body.index(name, pos) + len(name)
                parts.append(body[pos:end])
                if shared or dimensions(name.casefold(), name.casefold(), scale):
                    parts.append(" " + scale)
                pos = end
            parts.append(body[pos:])
            return "".join(parts) + ending
        return body + " " + scale + ending

    # Move an introductory scale onto its own question, keeping it
    # separate from any subsequent coordinated question.
    task = re.sub(
        r"(?:^|(?<=[?!;\n])|(?<=Question: ))[ \t]*(in\s+" + _UNIT_TEXT + r")\s*,\s*"
        r"([^?;\n]+?)(?=[?;\n]|$|\s*(?:,|\band\b|&)\s*(?:" + INTERROGATIVE + "|" + REQUEST + r"))",
        scoped_scale,
        task,
        flags=re.I,
    )
    return task, " ".join(scales)


def unscaled_label(label):
    """Only for matching a declared field. Keep the actual scale in the clause."""
    return re.sub(r"\s+in\s+" + _UNIT_TEXT + r"$", "", label, flags=re.I)


def group_scales(scopes):
    """A second scale in the same list is not a separate untyped answer."""
    grouped = []
    for label, clause in scopes:
        if grouped and (
            (_AMOUNT.fullmatch(grouped[-1][1]) and _AMOUNT.match(clause))
            or (
                re.fullmatch(r"(?:(?:in|to|into)\s+)?" + _UNIT_TEXT, clause, re.I)
                and re.search(r"\b(?:in|to|into|how many)\s+" + _UNIT_TEXT, grouped[-1][1], re.I)
            )
        ):
            name, prev = grouped.pop()
            grouped.append((name + " and " + label, prev + " and " + clause))
        else:
            grouped.append((label, clause))
    return grouped


_COMPOUND = re.compile(
    r"\s*(?:[/·^×*⁰¹²³⁴⁵⁶⁷⁸⁹⁻]|(?:per|squared|cubed|points?)\b|"
    + _UNIT_STEM
    + r"(?:[⁰¹²³⁴⁵⁶⁷⁸⁹⁻]|[−^-]?\d|\b))",
    re.I,
)
_ORDINAL = re.compile(
    r"(?:\s+|[-‐‑])(?!(?:in|of|to|for|from|and|or|did|was|is|are|does|do)\b)[a-z]", re.I
)


def dimensions(label, task, scope):
    desired = ()
    if (
        re.search(r"\b(?:duration|elapsed time|run(?:ning)?[ -]?time|age)s?\b|^how old\b", label)
        or re.search(r"\b(?:how much time|length of time)\b", task)
        or re.match(r"^(?:what|which)\s+(?:run|running|elapsed)[ -]+time\b", task)
        or (
            re.search(r"\btime\b", label)
            and re.search(r"\b(?:in|to|into)\s+" + _UNIT_TEXT, scope, re.I)
        )
    ):
        desired = _TIME
    elif re.match(r"how long\b", label):
        desired = (
            _TIME
            if re.search(r"\b(?:last|lasted|take|took|elapsed|duration|run|ran|running)\b", task)
            else (*_TIME, "length")
        )
    elif re.search(r"\blengths?\b", label) and any(
        _SCALE[_UNIT[unit]][0] in _TIME
        for unit in re.findall(r"\b(?:in|to|into)\s+(" + _UNIT_TEXT + ")", scope.casefold())
    ):
        # “Length” can denote time or distance. An explicit time unit
        # disambiguates it without guessing from the recording's subject.
        desired = _TIME
    elif re.search(
        r"\b(?:length|distance|height|width|depth)s?\b|^how (?:far|high|tall|wide|deep)\b", label
    ):
        desired = ("length",)
    elif re.search(r"\b(?:weights?|mass(?:es)?)\b|^how heavy\b", label) or (
        label == "how much" and re.search(r"\bweigh\b", task)
    ):
        desired = ("mass",)
    elif re.search(r"\b(?:ratios?|percent|percentages?)\b", label):
        desired = ("ratio",)
    return desired


def request(label, task, header=""):
    """Interpret only requested measurements, not numbers in the subject."""
    preposition = r"(?i)^(?:in|on|at|by|to|from|for|with)\s+(?=how\b)"
    label = re.sub(preposition, "", label.strip().casefold())
    original = re.sub(preposition, "", task.strip())
    task = original.casefold()
    if label == "full request":
        command = re.match(
            r"(?:please\s+)?(?:convert|express|give|report|return|list|provide|state|identify|include|supply|specify|tell me)\s+(.+)",
            task,
        )
        if not command:
            return None
        label = re.split(r"\s+(?:of|for|from|in|at|on)\s+", command[1], maxsplit=1)[0]
    scope = header + " " + original
    if re.match(r"(?:who|when|where|why)\b", label) or (
        re.search(r"\bage\b", label)
        and re.search(r"\bage[ -](?:group|category|bracket|class)\b", task)
    ):
        return None
    desired = dimensions(label, task, scope)
    # An explicit conversion may constrain both sides. Carry the input
    # quantity or scale separately so an unrelated cited value cannot
    # replace the operand named by the user.
    convert = re.match(r"(?i)^(?:please\s+)?(?:convert|express)\s+", original)
    # Locate the amount independently of the connective words ("is",
    # "are there in", "equal", ...). Never select one term of a sum.
    literal = re.match(
        r"(?i)^(?:how many\s+"
        + _UNIT_TEXT
        + r"\.?\s+(?:(?:are|were|is|was|would be|equal|equals|make|make up)\s+)?(?:there\s+)?(?:in\s+)?(?=[^\w]|\d|"
        + _WORD
        + r"\b)|what\s+(?:is|are|was|were)\s+(?=[^\w]|\d|"
        + _WORD
        + r"\b))",
        original,
    )
    unit_question = re.match(r"(?i)how many\s+(" + _UNIT_TEXT + ")", original)
    if (
        unit_question
        and unit_question[1].casefold() == "second"
        and _ORDINAL.match(original[unit_question.end() :])
    ):
        return None
    # An indefinite article inside a conversion is not an invitation
    # to choose an arbitrary value from a cited passage.
    if (
        convert or unit_question or re.match(r"(?i)what\s+(?:is|was|are|were)\s+", original)
    ) and re.search(r"(?i)\b(?:a|an)\s+" + _UNIT_TEXT, original):
        return Request(())
    # The field parser may remove a directive or copula when splitting
    # coordinated requests. A value with an output scale still has an
    # operand, regardless of whether its opening words were retained.
    conversion_question = _AMOUNT.match(original) or (
        re.search(r"(?i)\b(?:in|into|to)\s+" + _UNIT_TEXT, scope) and _AMOUNT.search(original)
    )
    operands = (
        list(_AMOUNT.finditer(original))
        if convert or literal or unit_question or conversion_question or desired == ("ratio",)
        else []
    )
    if not operands and (
        unit_question or convert or re.search(r"(?i)\b(?:in|into|to)\s+" + _UNIT_TEXT, scope)
    ):
        tail = original[unit_question.end() :] if unit_question else original
        if re.search(
            r"(?i)(?:\b(?:a|an|half|quarter|third|hundred|thousand|million|"
            + _WORD
            + r")\b|\d|[¼½¾⅐-⅞])[\s‐‑–—-]+"
            + _UNIT_TEXT,
            tail,
        ):
            return Request(())
    # The length in “how many seconds did it take to run 100 m” scopes
    # the subject. Only the duration is requested. A literal conversion
    # has neither this predicate nor a separate measured property.
    if len(operands) == 1 and not (literal or convert):
        subject = original[: operands[0].start()]
        target = _UNIT.get(unit_question[1].casefold()) if unit_question else None
        amount = quantity(operands[0])
        requested = (_SCALE[target][0],) if target else desired
        tail = original[operands[0].end() :].strip()
        # Only two positive subject forms can set aside a dimension.
        # A generic auxiliary or preposition says nothing about whether
        # the user is asking for an (impossible) conversion.
        activity = not tail and re.search(
            r"\b(?:take|takes|took|taken|needed|required)\s+to\s+[a-z]+\s+$",
            subject,
            re.I,
        )
        # "Duration of the 100 m race" contains a determiner and a noun
        # after the distance. "Length of 11 km measured in seconds"
        # contains neither. Keep the operand when the role is unclear.
        measured_subject = re.search(
            r"\b(?:duration|length|distance|weight|mass|height|width|depth|time)\s+"
            r"(?:of|for)\s+(?:the|an?|this|that|its|their|our|my|your)\s+$",
            subject,
            re.I,
        ) and re.fullmatch(
            r"(?i)(?!\w+(?:ed|ing)\b|(?:equal|equals|represent|represents|in|into|as|to)\b)"
            r"[a-z][\w-]*(?:\s+in\s+" + _UNIT_TEXT + r")?",
            tail,
        )
        if (
            requested
            and amount
            and _SCALE[amount[0]][0] not in requested
            and not (set(requested).intersection(_TIME) and _SCALE[amount[0]][0] in _TIME)
            and (activity or measured_subject)
        ):
            operands = []
    input_unit = ""
    input_total = None
    if operands:
        if len(operands) != 1:
            return Request(())
        operand = operands[0]
        left = original[: operand.start()]
        if unit_question:
            left = re.sub(r"(?i)\b(?:equivalent|equal|corresponds?)\s+to\s*$", "", left)
        right = original[operand.end() :].removeprefix(".")
        parsed = quantity(operand)
        if (
            not parsed
            or left.endswith(".")
            or partial(left, right)
            or _COMPOUND.match(right)
            or (
                right.strip()
                and not (
                    unit_question
                    and re.fullmatch(
                        r"(?i)\s+(?:equal|represent|make up|contain|correspond to)", right
                    )
                )
                and not re.fullmatch(r"(?i)\s+(?:in|to|into)\s+" + _UNIT_TEXT, right)
            )
        ):
            return Request(())
        input_unit, input_total = parsed
    elif literal and re.search(r"\d|\b" + _WORD + r"\b", original[literal.end() :], re.I):
        return Request(())
    elif convert:
        rest = original[convert.end() :]
        if re.match(r"(?i)(?:[^\w]|\d|" + _WORD + r"\b)", rest):
            return Request(())
        if src := re.search(r"(?i)(?:^|\bfrom\s+)(" + _UNIT_TEXT + ")", rest):
            word = src[1].casefold()
            if word not in _UNIT or (word in _SYMBOLS and not src[1].islower()):
                return Request(())
            input_unit = _UNIT[word]
    if re.search(r"\bpercent(?:age)?[\s-]+points?\b", task) and (
        re.search(r"\bpercent(?:age)?\b", label)
        or re.search(r"\b(?:difference|increase|decrease|change)\b", label)
        or re.match(r"how many\s+percentage", task)
    ):
        return Request(())
    # A unit supplied by the question permits a numeric response only when
    # it specifies the requested scale. An unrelated quantity does not.
    if input_unit:
        if desired and _SCALE[input_unit][0] not in desired:
            return Request(())
        desired = (_SCALE[input_unit][0],)
    if (
        not desired
        and not convert
        and not (
            label.startswith("how many")
            and re.search(
                r"\bhow many\s+(?:(?:square|cubic)\s+)?" + _UNIT_STEM + r"(?![a-z])", task
            )
        )
    ):
        return None
    if re.search(
        r"\b(?:how many|in|to|into)\s+(?:(?:square|cubic)\s+"
        + _UNIT_TEXT
        + "|"
        + _UNIT_STEM
        + r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁻])",
        scope,
        re.I,
    ):
        return Request(())
    targets = set()
    for match in re.finditer(r"\b(?:how many|in|to|into)\s+(" + _UNIT_TEXT + r")", scope, re.I):
        word = match[1].casefold()
        tail = scope[match.end() :]
        if word == "second" and _ORDINAL.match(tail):
            continue
        if _COMPOUND.match(tail) or re.match(
            r"\s*(?:(?:,|and\b|or\b|&)\s*(?:and\s+|or\s+)?" + _UNIT_TEXT + r")",
            tail,
            re.I,
        ):
            return Request(())
        if word not in _UNIT or word in _SYMBOLS and not match[1].islower():
            return Request(())
        targets.add(_UNIT[word])
    if convert and not targets:
        return Request(())
    if not desired:
        if not targets:
            return None
        desired = tuple(sorted({_SCALE[t][0] for t in targets}))
    if len(targets) > 1 or any(_SCALE[t][0] not in desired for t in targets):
        return Request(())
    target = next(iter(targets), "")
    if target and "length" in desired and len(desired) > 1:
        desired = ("length",) if _SCALE[target][0] == "length" else _TIME
    if "ratio" in desired and not target:
        target = "%" if re.search(r"\b(?:percentage|percent)\b", label) else ":"
    return Request(
        desired, target, numeric=bool(targets), input_unit=input_unit, input_total=input_total
    )


# In revision 24 "exact" accidentally selected a literal-text check.
# Keep it only when replaying those runs. Exact quantities are compared
# by rational value and unit, with source spelling preserved in the witness.
_QUOTE = re.compile(
    r"\b(?:verbatim(?=\s*(?:[.!?,;:]|$)|\s+(?:answer|quote|value|measurement|duration|the|from|in|as)\b)|"
    r"word[ -]for[ -]word|(?:exact|original) (?:source )?(?:wording|text|quote|phrase)|"
    r"exactly as (?:written|stated|printed|quoted)|(?:quote|copy) (?:the |its |your |an? )?(?:exact |original )?"
    r"(?:it|them|source|text|wording|measurement|duration|answer|value|length|distance|weight|height|mass|time))\b",
    re.I,
)


# A standalone instruction may use these presentation words in
# different orders. Exclude field names and conjunctions so a named
# property or a second command can never become a global instruction.
_QUOTE_DIRECTION = (
    r"(?:please\s+)?(?:return|give|use|provide|write|quote|copy|answer|respond|supply)\b"
    r"(?:[ \t]+(?:a|an|the|its|your|it|them|as|in|with|from|of|for|only|just|"
    r"answer|response|question|(?:source|text|passage|document)(?:['’]s)?|"
    r"original|exact|direct|verbatim|directly|exactly|written|stated|printed|quoted|"
    r"wording|words?|word-for-word|quote|quotation|phrase)\b)*"
)


def literal_wording(clause):
    # A negative instruction affects only the wording check. Never cut
    # the rest of a clause out of the requested field list.
    cue = re.sub(
        r"(?i)\b(?:do not|don['’]t|never)\s+(?:quote|copy|answer|give|return|use|respond|provide)\b.*?(?=[,?.!;\n]|\band\b|$)",
        "",
        clause,
    )
    return bool(re.match(r"(?i)^give verbatim\b", cue) or _QUOTE.search(cue))


def _presentation_direction(sentence):
    """True for a quotation, False for other presentation, None for content."""
    from .answer_fields import presentation

    body = sentence.strip().rstrip(".!:;").strip()
    if presentation(body) or re.fullmatch(r"(?i)(?:please\s+)?(?:answer|respond)\s+exactly", body):
        return False
    if re.fullmatch(
        r"(?i)(?:please\s+)?(?:do not|don['’]t|never)\s+(?:"
        + _QUOTE_DIRECTION
        + r"|(?:quote|copy)\b(?:(?!\b(?:and|then|but)\b)[^,.!?;:\n])*)",
        body,
    ):
        return False
    if re.fullmatch(_QUOTE_DIRECTION, body, re.I) and (
        re.search(
            r"(?i)\b(?:quote|quotation|copy|wording|(?:exact|original|source['’]s) words|verbatim)\b",
            body,
        )
        or literal_wording(body)
    ):
        return True
    return None


def quote_directions(task):
    """Separate generic presentation instructions from field-specific ones."""
    # A presentation wrapper can itself contain a labelled question with
    # its own explicit quote instruction. Process both boundaries.
    task = re.sub(r"(?i)^\s*question:\s*", "", task.strip())
    task = re.sub(r"(?i)(?:\n[ \t]*|(?<=[.!:])[ \t]+)question:\s*", "\nQuestion: ", task, count=1)
    prefix, marker, question = task.partition("\nQuestion: ")
    global_quote = False
    parts = []
    for part in [prefix, question] if marker else [task]:
        # Check whole sentences at both boundaries, in either order.
        # Keep the interior intact, including punctuation and field lists.
        sentences = re.split(r"(?<=[.?!;:])(?=\s)|(?<=\n)", part)
        lo, hi = 0, len(sentences)
        while lo < hi:
            direction = _presentation_direction(sentences[lo])
            if direction is None and sentences[lo].strip():
                break
            global_quote |= bool(direction)
            lo += 1
        while hi > lo:
            direction = _presentation_direction(sentences[hi - 1])
            if direction is None and sentences[hi - 1].strip():
                break
            global_quote |= bool(direction)
            hi -= 1
        part = "".join(sentences[lo:hi]).strip()
        if part.strip():
            parts.append(part)
    task = marker.join(parts)
    return task, global_quote


def quote_command(task):
    """Apply to the question itself after removing presentation headers."""
    return re.sub(
        r"(?im)^(?:question:\s*)?(?:please\s+)?(?:(?:quote|copy)\s+|"
        r"(?:give|return|use|provide)\s+the (?:exact|original) wording of\s+)",
        "Give verbatim ",
        task,
    )


def requests(cfg):
    from .answer_fields import field_details

    if cfg.get("revision", 0) < 24 or cfg.get("format") != "answer":
        return {}
    goal = cfg["goal"]
    scopes, global_scale, global_quote, source_scale = field_details(cfg)
    legacy = cfg["revision"] == 24
    legacy_exact = legacy and bool(re.search(r"\b(?:exact|verbatim|word for word)\b", goal, re.I))
    result = {}
    property_label = ""
    for i, (label, clause) in enumerate(scopes):
        if not legacy:
            # The compact field cue can end at “exact” or “wording”.
            # Recover the requested property from that same clause.
            head = re.match(
                r"(?i)^(?:which|what)\s+(?:(?:is|are|was|were)\s+)?(?:the\s+)?"
                r"(?:(?:exact|original)\s+(?:source\s+)?(?:wording|text|phrase)\s+of\s+(?:the\s+)?|exact\s+)"
                r"(duration|length|height|width|depth|mass|weight|distance|run[ -]?time|running time|elapsed time|percentage|ratio|age)\b",
                clause,
            )
            if head:
                label = head[1]
        if cfg["revision"] >= 27:
            head = scoped.property_head(clause)
            if head == "opaque":
                property_label = ""
                continue
            if head:
                label = head
        interpreted = clause
        if cfg["revision"] >= 27:
            counted = re.match(
                r"(?i)^(?:(?:which|what|give|return|provide|report|list|specify|tell me|state|identify|output|write|find|determine)\s+)?(?:(?:was|is)\s+)?(?:the\s+)?number of (?="
                + _UNIT_TEXT
                + r")",
                clause,
            )
            if label.casefold() == "how much" and re.search(r"(?i)\bweigh(?:s|ed|ing)?\b", clause):
                label = "mass"
            if counted:
                interpreted = "How many " + clause[counted.end() :]
                # Restore the auxiliary and preserve the event in a counted
                # relative clause before applying the ordinary question rules.
                relative = re.fullmatch(
                    r"(?i)How many ("
                    + _UNIT_TEXT
                    + r") ([\w-]+) (?:(might|may|could) have )?lasted",
                    interpreted,
                )
                if relative:
                    unit, who, modal = relative.groups()
                    action = f"{modal} {who} have lasted" if modal else f"did {who} last"
                    interpreted = f"How many {unit} {action}"
                label = "How many"
        r = request(label, interpreted, global_scale)
        if cfg["revision"] >= 27 and head and not r:
            r = Request(())
        if (
            r is None
            and property_label
            and label == clause
            and (
                re.match(r"(?i)^(?:of|for)\s+", clause)
                or re.search(r"(?i)\b(?:in|to|into)\s+" + _UNIT_TEXT, clause)
            )
        ):
            # “The length of A in seconds and of B in meters” shares
            # the property, never the output unit or the source value.
            r = request(property_label, clause, global_scale)
        else:
            property_label = label if r else ""
        if r:
            verbatim = not legacy and (global_quote or literal_wording(clause))
            result[i] = replace(
                r,
                legacy_exact=legacy_exact,
                verbatim=verbatim,
                auto_convert=cfg["revision"] >= 26 and not source_scale and not verbatim,
                source_scale=source_scale,
                contract=scoped.contract(
                    interpreted, goal, verbatim, measurement=r, single=len(scopes) == 1
                )
                if cfg["revision"] >= 27
                else None,
            )
    if cfg["revision"] >= 27:
        for i, req in result.items():
            # A speaking interval or time in a position is temporal even
            # when "how long" alone could ask for a physical length.
            if req.contract.predicates in (("spoke for",), ("stayed in second place for",)):
                result[i] = replace(req, dimensions=tuple(d for d in req.dimensions if d in _TIME))
        for i, (_, clause) in enumerate(scopes):
            if i not in result and scoped.unassigned_measurement(clause):
                result[i] = Request((), contract=scoped.Contract("actual", blocked=True))
        # Coordination can split an operator away from its quantities.
        # This renderer cannot establish a shared possibility group.
        if (
            scoped._INTENT.search(goal)
            or re.search(r"(?i)^(?:may .+? (?:have|be)|.+? may (?:have|be))\b", goal)
        ) and len(list(_AMOUNT.finditer(goal))) > 1:
            if not result:
                result[0] = Request((), contract=scoped.Contract("actual", blocked=True))
            for index, req in result.items():
                result[index] = replace(req, contract=replace(req.contract, blocked=True))
    if cfg["revision"] >= 28:
        for i, r in result.items():
            if r.contract and scoped.indirect(r.contract.subject):
                result[i] = replace(r, bridge_question=scopes[i][1])
    uncertain = [k for k, r in result.items() if r.contract and r.contract.mode != "actual"]
    keyed = [
        (i, r.contract.owner, scoped.field_identity(r))
        for i, r in result.items()
        if r.contract and r.contract.owner
    ]
    if len({(owner, actions) for _, owner, actions in keyed}) != len(keyed):
        for i, _, _ in keyed:
            r = result[i]
            result[i] = replace(r, contract=replace(r.contract, blocked=True))
    if len(uncertain) > 1:
        for k in uncertain:
            r = result[k]
            result[k] = replace(r, contract=replace(r.contract, blocked=True))
    return result


def quantity(match):
    amount = number(match["value"])
    if amount is None:
        return None
    if match["den"]:
        divisor = Fraction(match["den"])
        return (":", Fraction(amount) / divisor) if divisor else None
    symbol = match["unit"]
    unit = _UNIT.get(symbol.casefold())
    if unit is None or (symbol.casefold() in _SYMBOLS and not symbol.islower()):
        return None
    if match["value"][-1].isalpha() and match.end("value") == match.start("unit"):
        return None
    return unit, amount * _SCALE[unit][1]


def magnitude(req, value):
    """Semantic comparison only. Output units and quotations are checked separately."""
    if match := _AMOUNT.fullmatch(value):
        parsed = quantity(match)
    elif req.numeric and req.target and _BARE.fullmatch(value):
        parsed = proposed(req, value)
    else:
        return None
    if parsed:
        unit, total = parsed
        dimension = _SCALE[unit][0]
        if dimension in req.dimensions and dimension in ("duration", "calendar", "mass", "length"):
            return dimension, str(total)
    return None


def proposed(req, value):
    if match := _AMOUNT.fullmatch(value):
        parsed = quantity(match)
        if parsed:
            unit, total = parsed
            if _SCALE[unit][0] in req.dimensions and (not req.target or unit == req.target):
                return unit, total
    elif req.numeric and _BARE.fullmatch(value):
        magnitude = number(value)
        if magnitude is not None:
            return req.target, magnitude * _SCALE[req.target][1]
    return None


# Reject a number that is merely the suffix of another, or part of a
# qualified, ranged, compound, negative or per-unit statement.
_LEFT = re.compile(
    r"(?:\b(?:approx|est|ca|(?:min|max)(?:imum)?(?:\s+of)?)\.?|[0-9]\s*[,.:/x'’‘ʼ]|[&~≈≃≅≤≥≠×÷*·^±+−–—<>/-]|\b(?:not(?:\s+(?:exactly|even|quite|actually|precisely))?|never|under|over|about|around|quite|approximately|nearly|estimated|estimate of|estimated at|estimated to be|circa|"
    r"almost|roughly|between|from|to|than|least|most|plus|minus|twice|thrice|double|triple|half|times|multiplied by|divided by|negative|and|or|hundred|thousand|million|point|"
    + _WORD
    + r"|\d+))\s*$",
    re.I,
)
_RIGHT = re.compile(
    r"\s*(?:(?:\(\s*)?[/–—+±:&~≈≃≅≤≥≠×÷*·^−<>-]|\b(?:per|each|or|ago|approx|est|times|multiplied|divided|give or take|roughly|about|around|estimated|estimate|circa|nearly|almost|plus|minus|less|more|shorter|longer|at\s+(?:(?:the|a)\s+)?(?:most|least|minimum|maximum|best|worst)|max(?:imum)?|min(?:imum)?|approximately)\b|(?:,?\s*(?:and|to|&)\s+|,\s*)?(?:"
    + _NUMBER
    + r"\b|(?:a\s+)?(?:half|quarter|third)\b|[¼½¾⅐-⅞]))",
    re.I,
)


@dataclass(frozen=True)
class Passage:
    uid: int
    file: int
    offset: int
    text: str
    before: str
    after: str
    left_clipped: bool
    right_clipped: bool


_RATIO_LEAD = re.compile(
    r"\b(?:ratio|proportion)(?:\s+(?:used|reported|given|recorded|measured))?"
    r"(?:\s+(?:is|was|of|equals))?\s*[:=]?\s*$",
    re.I,
)
_RATIO_TAIL = re.compile(r"(?:[.,]\d|\s*(?:" + _UNIT_TEXT + r"|[ap]\.?m\.?\b))", re.I)


_SHORT = r"(?:ms|secs?|mins?|hrs?|yrs?|[a-z]{1,2})"
_PRECEDING = re.compile(
    r"(?<!\w)(?:"
    + _NUMBER
    + r"|an?|half|[¼½¾⅐-⅞])\s*(?:"
    + _UNIT_TEXT
    + "|"
    + _SHORT
    + r"\.)\s*,?\s*$",
    re.I,
)
_FOLLOWING = re.compile(
    r"(?:(?:and|to|x)\s*)?"
    + _NUMBER
    + r"\s*"
    + _UNIT_TEXT
    + r"|x\s*"
    + _NUMBER
    + r"|(?:(?:and|to)\s+)?(?:a|an|every)\s+"
    + _UNIT_TEXT,
    re.I,
)


def partial(left, right):
    """Adjacent context can invalidate a witness even across a unit cut."""
    prefix = left.rstrip().rstrip(" \t,:(['‘’“\"").rstrip()
    suffix = right.lstrip().lstrip(",([)‘’“”'\"").lstrip()
    if any(unicodedata.category(c) in {"Sm", "Pd"} for c in (prefix[-1:] + suffix[:1])):
        return True
    return bool(
        _LEFT.search(prefix)
        or _RIGHT.match(suffix)
        or _PRECEDING.search(prefix)
        or _FOLLOWING.match(suffix)
    )


_UNIT_MARK = re.compile(r"(?<![a-z])" + _UNIT_TEXT, re.I)


def unparsed(passage, req):
    """Every candidate unit and predicate needs an accounted-for expression.

    This is a veto pass. Never promote a value reconstructed across a cut.
    """
    text = passage.text
    if req.bridge_question and (
        (passage.left_clipped and not passage.before.strip())
        or (
            passage.right_clipped
            and not passage.after.strip()
            and not text.rstrip().endswith((".", "!", "?", ";"))
        )
    ):
        return True
    if (passage.before.strip() and not re.search(r"[.!?;]\s*$", passage.before)) or (
        passage.after.strip()
        and not re.match(r"\s*[.!?;]", passage.after)
        and not text.rstrip().endswith((".", "!", "?", ";"))
    ):
        return True
    measured_passage = bool(_AMOUNT.search(text))
    for clause in scoped.clauses(text):
        if scoped.other_label(clause, req.contract):
            continue
        residual = _AMOUNT.sub(" ", clause)
        # Local labels S, M, G and H are not unparsed unit symbols.
        residual = scoped.without_labels(residual)
        residual = re.sub(r"(?i)\bsecond[ -]place\b", "", residual)
        if any(
            _SCALE[_UNIT[m[0].casefold()]][0] in req.dimensions
            for m in _UNIT_MARK.finditer(residual)
        ):
            return True
        # An independently parsed property of this actor is not a rival
        # just because the actor is the same. Parse the complete assertion
        # without imposing this field's predicate, and check the scale.
        amounts = list(_AMOUNT.finditer(clause))
        if len(amounts) == 1 and (parsed := quantity(amounts[0])):
            dimension = _SCALE[parsed[0]][0]
            if dimension not in req.dimensions:
                neutral = scoped.Contract("actual")
                strength, ref = scoped.check_clause(
                    replace(passage, text=clause, before="", after=""),
                    amounts[0],
                    neutral,
                    dimension,
                )
                if (
                    strength == "outside"
                    or strength in ("actual", "possible")
                    and (ref["attribute"] or ref["predicate"] not in ("was", "is"))
                ):
                    continue
        # A recognized, different dimension can discharge a bare pronoun
        # for this field. Do not count distances as duration observations.
        if (
            not req.contract.owner
            and _AMOUNT.search(clause)
            and not scoped.candidate(
                re.sub(r"(?i)^\s*it\b", "", clause), req.dimensions, req.contract
            )
        ):
            continue
        if scoped.candidate(
            clause, req.dimensions, req.contract, measured_passage=measured_passage
        ) and not any(
            quantity(m) and _SCALE[quantity(m)[0]][0] in req.dimensions
            for m in _AMOUNT.finditer(clause)
        ):
            return True
    return False


def observations(passage, req):
    text = passage.text
    for m in _AMOUNT.finditer(text):
        unit = ":" if m["den"] else _UNIT.get(m["unit"].casefold())
        if unit is None:
            yield m, None
            continue
        if _SCALE[unit][0] not in req.dimensions:
            continue
        # Neighboring bytes may veto a cut or qualified expression.
        # They cannot contribute any part of a positive witness.
        left = (passage.before + text[: m.start()])[-256:]
        right = (text[m.end() :] + passage.after)[:256]
        if unit != ":" and re.fullmatch(_SHORT, m["unit"], re.I):
            right = right.removeprefix(".")
        if (
            (left and (left[-1].isalnum() or left[-1] in "_."))
            or (right and (right[0].isalnum() or right[0] == "_"))
            or (passage.left_clipped and not left.strip())
            or (passage.right_clipped and not right.strip())
            or partial(left, right)
            or re.match(r"\.\s*(?:per|each|at (?:least|most))\b", right, re.I)
            or _COMPOUND.match(right)
            or (unit == "s" and m["unit"].casefold() == "second" and _ORDINAL.match(right))
            or (
                unit == ":"
                and (_RATIO_TAIL.match(right) or not _RATIO_LEAD.search(text[: m.start()]))
            )
        ):
            yield m, None
        else:
            yield m, quantity(m)


# Keep leading articles and case. Search normalization can merge distinct titles.
_CONNECTOR = (
    r"(?:(?:of|at|in|on|to|for|from|by|with|de|van|von|da|del)(?: (?:the|a|an|la|el))?|the)"
)


def name_text(text):
    return unicodedata.normalize("NFC", " ".join(text.split()))


def numbered_continuation(right):
    """Veto an index before the next unambiguous clause boundary.

    Tokenize rather than listing spellings for episode/volume markers.
    Punctuation can separate a prefix from its index, even without spaces.
    """
    import unicodedata

    # Case cannot delimit the search. Both a name and its index
    # marker may be capitalized. Periods can also mark abbreviations.
    right = right.removeprefix(",")
    if not right.startswith(" "):
        return False
    for match in re.finditer(r"[^\W\d_]+|\d+|[,!?;]", unicodedata.normalize("NFKC", right)):
        token = match[0]
        if token[0].isdigit() or re.fullmatch(rf"(?:[ivxlcdm]+|{_WORD})", token, re.I):
            return True
        if token in ",!?;":
            return False
    return False


def complete_names(text):
    """Consume a whole name, including continuations across soft line wraps."""
    text = name_text(text)
    # Use the complete set of capitals in this bounded passage, without
    # case folding the text we match. Never recover a suffix after a
    # combining mark that NFC could not compose.
    extra = set()
    for c in text:
        if c.isascii():
            continue
        if unicodedata.category(c).startswith("M"):
            return
        if c.isupper() or c.istitle():
            extra.add(c)
    capital = (
        r"(?!(?i:called|named|titled) )[A-Z" + re.escape("".join(sorted(extra))) + r"][\w'’ʼ‐‑-]*"
    )
    # Never restart in the middle of a token, even for punctuation
    # outside the small set of allowed within-name joiners.
    pattern = rf"(?<!\S){capital}(?: (?:{_CONNECTOR} )?{capital})+(?![\w'’ʼ‐‑-])"
    for match in re.finditer(pattern, text):
        left, right = text[: match.start()], text[match.end() :]
        if left and (
            unicodedata.category(left.rstrip()[-1]) == "Pd" or re.search(r"(?:\d|[/:&+])\s*$", left)
        ):
            continue
        # Do not treat either side of a subtitle or a numbered
        # continuation as a free-standing name.
        if re.search(rf"{capital}, $", left):
            continue
        if numbered_continuation(right):
            continue
        # A comma may instead introduce a lowercase clause.
        if right.startswith(","):
            if not re.match(
                r", (?:the|a|an|he|she|they|it|which|who|where|when|and|but|while)\b", right
            ):
                continue
            if re.match(
                r", (?:the|a|an) (?:[A-ZÀ-Þ0-9]|part\b|volume\b|version\b|edition\b)", right
            ):
                continue
        if right and not re.match(r"(?:[.,!?;](?: |$)| [a-z]+\b)", right):
            continue
        if re.match(rf" (?:{_CONNECTOR}|part|volume|version|edition|vol|v)\b", right):
            continue
        yield match


def unique_route(graph, start, end):
    """A route is unique iff no other edge path connects two of its vertices."""
    from collections import deque

    prev = {start: None}
    queue = deque([start])
    while queue:
        at = queue.popleft()
        for other in graph[at]:
            if other not in prev:
                prev[other] = at
                queue.append(other)
    if end not in prev:
        return None
    route = [end]
    while route[-1] != start:
        route.append(prev[route[-1]])
    # Remove the proposed path. Every remaining component can touch it
    # at most once, including detours longer than the shortest route.
    for a, b in zip(route, route[1:]):
        graph[a].remove(b)
        graph[b].remove(a)
    visited = set()
    for vertex in route:
        if vertex in visited:
            return None
        visited.add(vertex)
        queue.append(vertex)
        while queue:
            at = queue.popleft()
            for other in graph[at] - visited:
                visited.add(other)
                queue.append(other)
    return route[::-1]


def title_path(req, links, title, measured):
    """Require one cited path to the introduction before using a measurement.

    Treat names as connectivity constraints only. The support judge still
    has to establish the actual relation expressed by each sentence.
    """
    from collections import defaultdict

    # The supported indirect subject ends with exactly one named
    # anchor. Do not accept a surviving substring if another candidate
    # was discarded as malformed or an unparsed qualifier follows.
    question = name_text(req.bridge_question)
    anchors = list(complete_names(question))
    if len(anchors) != 1:
        return None
    match = anchors[0]
    anchor = match[0]
    if (
        title == anchor
        or not name_text(req.contract.subject).endswith(" " + anchor.casefold())
        or any(
            c.isupper() or c.istitle() or c.isdigit()
            for c in question[1 : match.start()] + question[match.end() :]
        )
    ):
        return None
    # Keep occurrences and name strings as separate vertices. A third
    # mention of the same name cannot create a second route by itself.
    graph = defaultdict(set)
    targets = []
    for uid, p in links.items():
        if uid == measured:
            continue
        for m in complete_names(p.text):
            if m[0] == title:
                if re.search(
                    r"(?i)(?<!\S)(?:called|named|titled) $", m.string[: m.start()]
                ) and re.match(r"(?:$|[.,!?;](?:\s|$)|\s+about\b)", m.string[m.end() :]):
                    targets.append(uid)
                continue
            graph[uid].add(m[0])
            graph[m[0]].add(uid)
    if len(targets) != 1:
        return None
    route = unique_route(graph, anchor, targets[0])
    if not route:
        return None

    def step(uid, name):
        p = links[uid]
        return dict(
            source=uid, file=p.file, start=p.offset, digest=digest(p.text.encode()), name=name
        )

    return [step(uid, name) for name, uid in zip(route[::2], route[1::2], strict=True)] + [
        step(measured, title)
    ]


def binding(req, value, passages, *, inventory=None):
    """Return a replayable unit handle and UTF-8 byte interval, or a blocker."""
    policy = req.contract
    rendered = value
    if policy:
        mode, value = scoped.proposed(value)
        if (
            policy.blocked
            or (policy.numeric_only and not re.fullmatch(_DECIMAL, value))
            or (policy.digits and not re.fullmatch(r"[0-9]+", value))
            or mode != policy.mode
            or (mode != "actual" and not _AMOUNT.fullmatch(value))
        ):
            return {"status": "unsupported scope"}
    parsed = proposed(req, value)
    if not parsed:
        return {"status": "invalid measurement"}
    output_unit, total = parsed
    if policy and output_unit in policy.excluded_units:
        return {"status": "prohibited output unit"}
    if req.input_total is not None and total != req.input_total:
        return {"status": "wrong conversion input"}
    match = None
    same_scale = False
    titles = set()
    links = {}
    measured_titles = set()
    for passage in passages:
        if req.bridge_question:
            links[passage.uid] = passage
        if not req.bridge_question and policy and " of " in policy.subject:
            for title in re.finditer(
                r"(?i:\b(?:called|named|titled) )(" + scoped._TITLE + ")", passage.text
            ):
                titles.add((passage.uid, title[1]))
        if policy and unparsed(passage, req):
            return {"status": "unresolved scope"}
        for m, source in observations(passage, req):
            if policy:
                strength, ref = scoped.check_clause(
                    passage,
                    m,
                    policy,
                    _SCALE[source[0]][0] if source else None,
                    wrapped_title=bool(req.bridge_question),
                )
                if strength == "outside":
                    continue
                if strength == "unknown":
                    return {"status": "unresolved scope"}
                if (strength == "possible") != (policy.mode != "actual"):
                    continue
                if req.bridge_question:
                    if not ref["bridge_title"]:
                        return {"status": "missing measured title"}
                    measured_titles.add(ref["bridge_title"])
                    if len(measured_titles) > 1:
                        return {"status": "ambiguous measured title"}
            if not source:
                return {"status": "uncertain measurement"}
            unit, n = source
            if _SCALE[unit][0] != _SCALE[output_unit][0] or n != total:
                if policy and policy.mode != "actual":
                    continue
                return {"status": "competing measurement"}
            if req.input_unit and req.input_unit != unit:
                continue
            if req.verbatim and m[0] != value:
                continue
            if unit != output_unit:
                if req.source_scale:
                    continue
                if not req.target and not (
                    req.auto_convert
                    and _SCALE[unit][0] in ("mass", "length", "duration", "calendar")
                ):
                    continue
            else:
                same_scale = True
                if req.legacy_exact and m[0] != value:
                    continue
            if policy and policy.role_verb and not ref["paired_actor"]:
                # A generic duration can challenge the value, never fill
                # a paired speaker role, even if it has the requested unit.
                continue
            start = passage.offset + len(passage.text[: m.start()].encode())
            raw = m[0].encode()
            if req.bridge_question and match and ref["bridge_title"]:
                return {"status": "ambiguous title witness"}
            if match is None or (match["original_unit"] != output_unit and unit == output_unit):
                match = dict(
                    status="bound",
                    source=passage.uid,
                    file=passage.file,
                    start=start,
                    end=start + len(raw),
                    digest=digest(raw),
                    original_unit=unit,
                    answer_unit=output_unit,
                    dimension=_SCALE[unit][0],
                    amount=str(total),
                )
                if policy:
                    witness = scoped.receipt(
                        req,
                        rendered,
                        m,
                        ref,
                        output_unit,
                        unit,
                        _SCALE[unit][0],
                        total,
                        n,
                        strength,
                    )
                    if not witness:
                        return {"status": "unresolved scope"}
                    match["scope"] = witness
    if match and policy and (title := match["scope"].get("bridge_title")):
        if not req.bridge_question and not any(
            uid != match["source"] and name == title for uid, name in titles
        ):
            return {"status": "missing title link"}
        if req.bridge_question:
            path = title_path(req, links, title, match["source"])
            if not path:
                return {"status": "missing title path"}
            match["scope"]["path"] = path
    # The same explicitly named subject can recur outside the citations.
    # Include all originals in the receipt and check unresolved ownership.
    named = (
        policy
        and policy.mode == "actual"
        and not policy.owner
        and policy.subject
        and policy.subject not in ("she", "he", "they")
        and not (match and match["scope"].get("bridge_title"))
        and not policy.role_verb
    )
    if match and policy and policy.role_verb and match["scope"]["paired_actor"]:
        named = True
        subject = match["scope"]["owner"]
    else:
        subject = policy.subject if policy else ""
    if match and policy and (policy.inventory or named):
        if inventory is None:
            return {"status": "missing scope inventory"}
        head = digest(canonical(["measurement-inventory-v1", policy.owner or subject, policy.mode]))
        count = 0
        observed = False
        for other in inventory():
            count += 1
            observed |= other.uid == match["source"]
            head = digest(
                canonical([head, other.uid, other.file, other.offset, digest(other.text.encode())])
            )
            # Use the same ownership check for cited and uncited clauses.
            # A missing name can be an abbreviated reference to the event.
            if (
                named
                and not _AMOUNT.search(other.text)
                and any(
                    scoped.candidate(clause, req.dimensions, policy, measured_passage=True)
                    for clause in scoped.clauses(other.text)
                )
            ):
                return {"status": "unresolved scope"}
            if unparsed(other, req):
                return {"status": "unresolved scope"}
            for m, source in observations(other, req):
                strength, ref = scoped.check_clause(
                    other, m, policy, _SCALE[source[0]][0] if source else None
                )
                if strength == "outside":
                    continue
                if strength == "unknown" or not source:
                    return {"status": "unresolved scope"}
                if policy.role_verb and ref["paired_actor"] and ref["owner"] != subject:
                    return {"status": "ambiguous speaker"}
                if _SCALE[source[0]][0] != match["dimension"]:
                    return {"status": "unresolved scope"}
                check = scoped.challenge(policy, match, ref, strength, source[1])
                if not check.supported:
                    return {"status": "competing measurement"}
                head = digest(canonical([head, check.commitment]))
        if not observed:
            return {"status": "incomplete scope inventory"}
        match["scope"]["inventory"] = [head, count]
    if req.legacy_exact and same_scale and match and match["original_unit"] != output_unit:
        return {"status": "missing measurement"}
    return match or {"status": "missing measurement"}


def audit(db, cfg, claim, ids):
    from .answer_fields import values
    from .instances import source
    from .native import require

    def passages(selected):
        for uid in selected:
            row = db.execute(
                "select file,start,end,hash from ev_units where id=?", (uid,)
            ).fetchone()
            require(row, "Missing measurement source")
            raw = source(db, *row[:3])
            require(digest(raw) == row[3], "Changed measurement source")
            file, a, b = row[:3]
            size = db.execute("select size from files where id=?", (file,)).fetchone()[0]
            lo, hi = max(0, a - 256), min(size, b + 256)
            yield Passage(
                uid,
                file,
                a,
                raw.decode(),
                source(db, file, lo, a).decode(errors="ignore"),
                source(db, file, b, hi).decode(errors="ignore"),
                lo > 0,
                hi < size,
            )

    def inventory():
        return passages(r[0] for r in db.execute("select id from ev_units order by id"))

    parts = values(claim)
    checked = {
        i: binding(req, parts[i] if i < len(parts) else "", passages(ids), inventory=inventory)
        for i, req in requests(cfg).items()
    }
    if cfg.get("revision", 0) >= 27 and cfg.get("format") == "answer":
        # Defense in depth. A rendered measurement cannot create a contract,
        # even if the prompt parser missed an unusual question construction.
        from .answer_fields import field_details

        fields = field_details(cfg)[0]
        for i, record in checked.items():
            witness = record.get("scope", {})
            if witness.get("title"):
                titles = [
                    parts[k]
                    for k, (_, clause) in enumerate(fields)
                    if k != i and k < len(parts) and re.search(r"(?i)\btitle\b", clause)
                ]
                if titles != [witness["title"]]:
                    checked[i] = {"status": "unresolved title"}
            if witness.get("paired_actor"):
                names = [
                    parts[k]
                    for k, (_, clause) in enumerate(fields)
                    if k != i
                    and k < len(parts)
                    and re.search(r"(?i)\b(?:who spoke|speaker|name)\b", clause)
                ]
                if names != [witness["owner"]]:
                    checked[i] = {"status": "unresolved speaker"}
            if not witness:
                continue
            for k, (_, clause) in enumerate(fields):
                if k == i or k in checked:
                    continue
                field = scoped.companion_field(clause, witness)
                if not field:
                    checked[i] = {"status": "unresolved companion field"}
                    break
                reference = k < len(parts) and scoped.companion(
                    field, parts[k], witness, inventory, ids
                )
                if not reference:
                    checked[i] = {"status": "unresolved companion"}
                    break
                witness.setdefault("companions", []).append(dict(field=k, **reference))
        for i, part in enumerate(parts):
            # A bare numeral cannot silently extract a quantity from the
            # evidence if the field parser failed to classify its role.
            # A source amount may veto publication, never create a field.
            if (
                i not in checked
                and _BARE.fullmatch(scoped.proposed(part.rstrip(" .!?"))[1])
                and (i >= len(fields) or not scoped.ordinary_numeric_slot(fields[i][1]))
                and any(_AMOUNT.search(p.text) for p in passages(ids))
            ):
                checked[i] = {"status": "unclassified numeric answer"}
            if (
                i not in checked
                and (amount := _AMOUNT.fullmatch(scoped.proposed(part.rstrip(" .!?"))[1]))
                and amount["unit"]
            ):
                if i >= len(fields) or scoped.property_head(fields[i][1]) != "opaque":
                    checked[i] = {"status": "unclassified measurement"}
    return checked


def supported(db, cfg, claim, ids):
    return all(r["status"] == "bound" for r in audit(db, cfg, claim, ids).values())
