"""Field-level review of short prose answers. Every field retains the full task as scope.

The parser identifies explicit coordinated requests. A focus phrase helps the
reviewer locate a field, but never replaces the question or certifies its meaning.
"""

import json
import re

from .adjudication import inquiry_question
from .native import require

VERDICTS = ("MATCH", "MISSING", "WRONG", "UNSUPPORTED", "UNCLEAR")
WH = r"(?:where|when|who(?:m|se)?|why|how|which|what)\b"
COORD = r"\s*(?:,\s*(?:and\s+)?|\band\s+|&\s*)"
ACTION = (
    "Review the writer's response. Ignore formatting directions for the writer. "
    "Check each numbered value against the full request. Sources are background only. "
    "A bare name, number or yes/no can fill a field. "
    "Return MATCH for the requested value, MISSING for an omitted part, WRONG for a different subject "
    "or property, UNSUPPORTED for an ungrounded value, UNCLEAR if uncertain. "
    "One verdict per field in order, separated by commas."
)


def enabled(cfg):
    return cfg.get("revision", 0) >= 23 and cfg["format"] == "answer"


def constrained(cfg):
    return cfg.get("revision", 0) >= 28 and cfg.get("format") == "answer"


REPAIR = "\nRebuild the requested values from the originals. Cite each link and its value."
REPAIRABLE = ("invalid field layout", "unbound measurement")


def layout(cfg, claim):
    parts = values(claim)
    slots = field_context(cfg)[0]
    return len(parts) == len(slots) and not any(
        absent(value, slot) for value, slot in zip(parts, slots, strict=True)
    )


def writer_count(cfg):
    n = len(fields(cfg))
    require(0 < n <= 72, "Requested fields exceed the 144-character answer limit")
    return n


def grammar(cfg, suffix):
    """The citation grammar is independent of the requested field count."""
    n = writer_count(cfg)
    # The envelope still enforces the total length. Keep spaces inside values.
    head = ' ";" '.join(["value"] * n)
    return (
        'root ::= "NONE" | '
        + head
        + ' " | " r0\n'
        + r'value ::= " "? [^\x00-\x20\x7f-\xa0\u1680\u115f\u1160\u2000-\u200f\u2028-\u202f\u205f\u2060\u2800\u3000\u3164\ufeff\uffa0;|] [^\x00-\x1f\x7f-\x9f;|]{0,143}'
        + suffix
    )


REQUEST = (
    r"(?:give|list|state|provide|return|identify|name|tell me|report|include|specify|supply)\b"
)
INTERROGATIVE = r"(?:(?:in|on|at|by|to|from|for|with)\s+)?" + WH
AUXILIARY = r"(?:is|are|was|were|do|did|does|has|have|had|will|can|would|could|should)"
QUALIFIER = r"(?:of|for|from|in|at|on|by|to|with)"


def coordinated(clause):
    """Split a requested list before the predicate, never its coordinated subject."""
    directive = re.match(REQUEST + r"\s+", clause, re.I)
    query = re.match(r"(?:(?:in|on|at|by|to|from|for|with)\s+)?(?:what|which)\s+", clause, re.I)
    lead = directive or query
    if not lead:
        return []
    body = clause[lead.end() :]
    if re.match(r"(?i)^of\s+", body):
        return []
    # In "what are the X and Y of ..." the copula precedes the list.
    # In "what X did A and B ..." only X can be a requested field.
    copula = re.match(r"(?i)^(?:are|is|was|were)\s+", body) if query else None
    if copula:
        body = body[copula.end() :]
    boundary = re.search(r"\s+(?:" + AUXILIARY + r"|that|who|which|where|whose)\b", body, re.I)
    if boundary:
        body = body[: boundary.start()]
    if re.search(r"(?i)\bor\b", body):
        return []
    names = [n.strip() for n in re.split(COORD, body, flags=re.I)]
    if len(names) < 2 or not all(names):
        return []
    if query and not (boundary or copula):
        # A bare finite clause such as "Which person wrote A and B?"
        # does not establish that A and B are requested outputs.
        if any(len(n.split()) > 1 for n in names):
            return []
    if not re.search(r"(?i)\band\b|&", body) and not directive:
        return []
    # Keep an object list inside a shared qualifier together ("the
    # difference between X and Y", "the owner of X and Y"). Repeated
    # complements or determiners signal parallel requested heads.
    if len(names) == 2 and re.search(r"\s+(?:" + QUALIFIER + r"|between)\s+", names[0], re.I):
        if (" between " in names[0].casefold() or names[1][0].isupper()) and not (
            re.search(r"\s+" + QUALIFIER + r"\s+", names[1], re.I)
            or re.match(r"(?:the|a|an|its|their|his|her)\s+", names[1], re.I)
        ):
            return []
    return names


def presentation(text):
    # Only a complete presentation directive qualifies. A requested
    # property ("Give the year.") remains an additional obligation.
    return (
        re.fullmatch(
            r"(?i)(?:please\s+)?(?:give|provide|return|write|supply)\s+"
            r"(?:(?:only|just)\s+)?(?:(?:the|a|an)\s+)?"
            r"(?:(?:short|brief|bare|exact|concise|single|plain)\s+)*"
            r"(?:answer|response|value|name)(?:\s+only)?[.!]?",
            text.strip(),
        )
        is not None
    )


def extract(task, directive_pattern=REQUEST, quote_lists=False):
    headings = []
    parts = re.split(
        r"(?i)(?:\?+\s*|;\s*|\n+)(?:and\s+)?(?=" + INTERROGATIVE + "|" + directive_pattern + r")",
        task.strip(),
    )
    for part in parts:
        if not part.strip() or presentation(part):
            continue
        part = re.sub(r"(?i)^(?:question:\s*|please\s+)", "", part.strip()).rstrip("?.")
        # Introductory scope, e.g. "According to section 2, where ...",
        # stays in the task. It does not request an extra response.
        if not re.match(INTERROGATIVE + "|" + directive_pattern, part, re.I):
            part = re.sub(
                r"(?i)^[^,?]+,\s*(?=" + INTERROGATIVE + "|" + directive_pattern + r")", "", part
            )
        # A bare "name" or "state" between separators is a requested
        # noun. A new imperative must introduce its own object.
        directive = directive_pattern + r"(?=\s+(?!(?:and|of|for|in)\b)\w)"
        for clause in re.split(
            COORD + r"(?=" + INTERROGATIVE + "|" + directive + r")", part, flags=re.I
        ):
            if names := coordinated(clause):
                # The quote imperative governs the entire noun list.
                # Another imperative has already started a new clause.
                if quote_lists and re.match(r"(?i)^give verbatim\s+", clause):
                    names[0] = re.sub(r"(?i)^verbatim\s+", "", names[0])
                    headings.extend((name, "Give verbatim " + name) for name in names)
                else:
                    headings.extend((name, name) for name in names)
                continue
            copular = re.match(r"(?i)^(?:which|what)\s+(?:is|was|are|were)\s+(.+)", clause)
            if copular:
                phrase = re.split(r"\s+" + QUALIFIER + r"\s+", copular[1], maxsplit=1, flags=re.I)[
                    0
                ]
                headings.append((phrase, clause))
                continue
            match = re.match(
                r"(?i)^((?:(?:in|on|at|by|to|from|for|with)\s+)?(?:which|what|how)\s+"
                r"(?:(?:is|are|was|were)\s+)?(?:the\s+)?(?:[\w'-]+['’]s\s+)?[\w'-]+|"
                + INTERROGATIVE
                + r")",
                clause,
            )
            headings.append((match[1] if match else "Full request", clause))
    return headings


_FIELD_ALIASES = {
    "where": {
        "place",
        "birthplace",
        "location",
        "city",
        "town",
        "country",
        "region",
        "address",
    },
    "when": {"time", "date", "day", "month", "year", "birthday"},
    "who": {"person", "name", "author", "owner", "winner"},
}


def _normalized_label(text):
    text = text.casefold().replace("’", "'").strip(" .?!")
    text = re.sub(
        r"^(?:(?:in|on|at|by|to|from|for|with)\s+)?(?:which|what)\s+(?:(?:is|are|was|were)\s+)?",
        "",
        text,
    )
    return re.sub(r"^(?:the|a|an)\s+", "", text)


def union(labels, headings, *, measured=False):
    """Do not use a declaration to erase a different interrogative.

    Resolve only direct label restatements or a shared question word
    with a compatible output kind. Keep unmatched requests mandatory.
    """
    unmatched = set(range(len(labels)))
    normalized_labels = list(map(_normalized_label, labels))
    if measured:
        from .measurements import unscaled_label
    merged = []
    for heading, clause in headings:
        phrase = _normalized_label(heading)
        plain = re.sub(r"^[\w'-]+'s\s+", "", phrase)
        exact = [i for i in sorted(unmatched) if normalized_labels[i] == phrase]
        compatible = [
            i
            for i in sorted(unmatched)
            if normalized_labels[i] == plain
            or normalized_labels[i] in _FIELD_ALIASES.get(phrase, set())
        ]
        match = exact[0] if exact else compatible[0] if len(compatible) == 1 else None
        if measured and match is None and unmatched:
            # “Duration in seconds” can restate “duration”. Match only
            # one unambiguous restatement, not two different scales.
            candidates = []
            for i in sorted(unmatched):
                name = normalized_labels[i]
                if name in (unscaled_label(phrase), unscaled_label(plain)):
                    candidates.append((i, clause))
                elif unscaled_label(name) in (phrase, plain) and name != unscaled_label(name):
                    scale = labels[i][len(unscaled_label(labels[i])) :]
                    candidates.append((i, clause + scale))
            if len(candidates) == 1:
                match, clause = candidates[0]
        if match is not None:
            unmatched.remove(match)
            merged.append((labels[match], clause))
        else:
            merged.append((heading, clause))
    return merged + [(labels[i], labels[i]) for i in sorted(unmatched)]


def fields(cfg):
    """Labels are only cues. Retain the complete original task in the review."""
    return [label for label, _ in field_context(cfg)[0]]


def field_context(cfg):
    return field_details(cfg)[:2]


def field_details(cfg):
    """Keep each field, its clause and the global scale and quotation policy."""
    verbatim = source_scale = False
    targets = []
    task = inquiry_question(cfg, cfg["goal"])
    measured = cfg.get("revision", 0) >= 24 and cfg.get("format") == "answer"
    global_scale = ""
    if measured:
        from .measurements import instructions, group_scales, quote_directions, quote_command

        # Drop a trailing order marker before moving any introductory
        # scale. Otherwise the scale attaches to a spurious last field.
        task = re.sub(r"(?im)(?:,[ \t]*|[ \t]+)respectively(?=[ \t]*(?:[.?!;]|$))", "", task)
        if cfg["revision"] >= 26:
            from .measurements import unit_policy

            task, source_scale, targets = unit_policy(task, revision=cfg["revision"])
        if cfg["revision"] >= 25:
            task, verbatim = quote_directions(task)
        task, global_scale = instructions(task)
        if targets:
            global_scale = "; ".join(filter(None, [global_scale, *targets]))
        if cfg["revision"] >= 26 and global_scale:
            # A complete output instruction has no grammatical continuation
            # in the question (e.g. "second" cannot modify its first noun).
            global_scale += ";"
        if cfg["revision"] >= 25:
            # Removing a standalone output scale may expose another
            # presentation instruction at either end of the question.
            if global_scale:
                task, exposed = quote_directions(task)
                verbatim |= exposed
            start, marker, query = task.partition("\nQuestion: ")
            task = start + marker + quote_command(query) if marker else quote_command(task)
        task = re.sub(
            r"(?i)\bplease\s+(?=" + INTERROGATIVE + "|" + REQUEST + r"|(?:convert|express)\b)",
            "",
            task,
        )
    labels = []
    remaining = []
    for line in task.splitlines():
        declared = re.fullmatch(r"(?i)\s*requested fields:\s*(.+)", line)
        if declared:
            labels.extend(
                s.strip(" .?!")
                for s in re.split(COORD + "|;", declared[1], flags=re.I)
                if s.strip()
            )
        elif line.strip():
            remaining.append(line.strip())
    directive_pattern = r"(?:" + REQUEST + r"|(?:convert|express)\b)" if measured else REQUEST
    headings = questions(
        "\n".join(remaining), directive_pattern, measured and cfg["revision"] >= 25
    )
    if measured and cfg["revision"] >= 27 and len(headings) == 1:
        from .measurement_scope import compact_list

        clause = headings[0][1]
        expanded = compact_list(clause)
        if expanded != clause:
            headings = questions(expanded, directive_pattern, True)
    scopes = union(labels, headings, measured=measured) or [("Full request", task)]
    return (group_scales(scopes) if measured else scopes), global_scale, verbatim, source_scale


def questions(task, directive_pattern=REQUEST, quote_lists=False):
    if not task:
        return []
    header, sep, query = task.partition("\nQuestion: ")
    headings = extract(query, directive_pattern, quote_lists) if sep else []
    if not sep:
        return extract(task, directive_pattern, quote_lists) or [("Full request", task)]
    if presentation(header):
        return headings or [("Full request", query)]
    if (
        re.match(
            r"(?i)^(?:please\s+)?(?:" + INTERROGATIVE + "|" + directive_pattern + r")",
            header.strip(),
        )
        or "?" in header
    ):
        headings = extract(header, directive_pattern, quote_lists) + headings
    return headings or [("Full request", query)]


def review_goal(cfg, task):
    if enabled(cfg):
        return "Evaluate the response to this quoted writer request: " + json.dumps(
            task, ensure_ascii=False
        )
    return task


def instruction(cfg):
    from .measurements import requests

    if quantities := requests(cfg):
        order = json.dumps(fields(cfg), ensure_ascii=False)
        instruction = "Copy each complete measurement exactly, including its unit, unless a conversion was requested."
        if cfg["revision"] >= 25:
            instruction = (
                "Include each measurement's unit. Copy the original wording for fields that request a quotation."
                if any(r.verbatim for r in quantities.values())
                else "Give each complete measurement with its unit. Keep the source unit unless a conversion was requested."
            )
        if cfg["revision"] >= 26 and all(r.auto_convert for r in quantities.values()):
            instruction = "Include each measurement's unit. Use the requested scale or an exactly equivalent measurement."
        for i, req in quantities.items():
            if req.contract and req.contract.mode != "actual":
                form = (
                    "Possibly <value and unit>"
                    if req.contract.mode == "open"
                    else "<value and unit> was suggested"
                )
                instruction += f" Field {i + 1} needs an explicit source possibility. Write {form}."
        heading = f"Give one value per field in order {order}, separated by semicolons. "
        if constrained(cfg) and len(fields(cfg)) == 1:
            heading = "Return just one value. "
        return (
            heading
            + instruction
            + " Then | and the supporting letters in order, separated by commas. For missing evidence say NONE."
        )
    if enabled(cfg) and len(fields(cfg)) > 1:
        order = json.dumps(fields(cfg), ensure_ascii=False)
        return f"Return one value per field in this order {order}. Separate values by semicolons, then give | and all supporting letters separated by commas. If evidence is insufficient say NONE."
    return None


def spec(cfg):
    n = len(fields(cfg))
    grammar = (
        "root ::= "
        + ' "," '.join(["field"] * n)
        + "\nfield ::= "
        + " | ".join(map(json.dumps, VERDICTS))
    )
    from .measurements import requests

    action = ACTION
    if requests(cfg):
        action = action.replace(
            "A bare name, number or yes/no can fill a field.",
            "A measurement needs its unit unless the question supplies it. Check the scale.",
        )
    return action, grammar, 8 * n + 4


def values(claim):
    return [v.strip() for v in claim.split(";")]


def render(cfg, claim):
    parts = values(claim)
    labels = fields(cfg)
    # Use the compact form when the repeated framing alone would
    # take a large share of the window. Choose it before generation,
    # independent of the claim, so replay and preflight agree.
    compact = (
        constrained(cfg)
        and len(labels) * len("Field () — response: ") > cfg.get("context", 1024) // 2
    )
    lines = [
        (f"{i + 1}. {name}: " if compact else f"Field {i + 1} ({name}) — response: ")
        + (parts[i] if i < len(parts) else "")
        for i, name in enumerate(labels)
    ]
    if len(parts) > len(labels):
        lines.append("Unassigned response: " + "; ".join(parts[len(labels) :]))
    return "\n".join(lines)


def parse(cfg, reply):
    votes = reply.split(",")
    require(
        len(votes) == len(fields(cfg)) and all(v in VERDICTS for v in votes),
        "Invalid field verdicts",
    )
    return votes


# Explicit gaps in an otherwise well-formed, multi-value answer. Check
# normalized words so Markdown, curly apostrophes and labels cannot turn a
# missing value into a separate affirmative assertion.
_GAP = re.compile(
    r"\b(?:unknown|missing|unavailable|unspecified|undetermined|unresolved|"
    r"unclear|unsupported|withheld|omitted|unreported|absent|unanswered|"
    r"none|null|blank|n a|tbd|tba)(?:$| (?:in|by|from|on|as|to|for|per|based|according|see|given|within|because|due|here)\b)"
    r"|\b(?:to be (?:determined|announced|confirmed)|"
    r"not (?:provided|given|known|available|specified|stated|applicable|"
    r"mentioned|listed|reported|found|disclosed|supplied|clear|sure)|"
    r"no (?:answer|information|data|evidence)(?: available| provided)?|"
    r"(?:cannot|can t|unable to) (?:determine|say|tell|identify|answer))"
    r"\b"
    r"|\b(?:i|we) (?:do not|don t|dont) know\b"
)


def gap_text(text, slot):
    """One tokenization for a full field and all of its inspected parts."""
    from .ledger import claim_key

    words = " ".join(claim_key(text))
    if slot is None:
        return words
    # Existing insufficiency markers can govern a noun phrase. Map
    # those phrases to the same explicit gap as "no evidence".
    words = re.sub(
        r"\b(?:insufficient|not enough|no) (?:information|evidence|data|context)\b",
        "no evidence",
        words,
    )
    # Recognize each reserved initialism independently, including two
    # consecutive alternatives. Never join ordinary names or codes.
    return re.sub(r"\bt ?b ?[ad]\b", lambda m: m[0].replace(" ", ""), words)


def empty_label(text, slot):
    """Recognize labels without an answer, even inside a longer field request."""
    from .ledger import claim_key, substantive

    if re.search(r"(?:\s[-–—]|--|[:=])[\W_]*$", text):
        return True
    label, clause = slot
    head = clause if label == "Full request" else label
    head = re.sub("^" + REQUEST + r"\s+", "", head, flags=re.I)
    head = _normalized_label(head)
    heading = set(claim_key(re.split(r"\s+" + QUALIFIER + r"\s+", head, maxsplit=1)[0]))
    for key, group in _FIELD_ALIASES.items():
        if key in heading or not group.isdisjoint(heading):
            heading.update(group | {key})

    normalized = gap_text(text, slot)
    if _GAP.search(normalized):
        return True
    words = normalized.split()
    if not words:
        return True
    # Remove the label only for a missing-value veto. Never infer an
    # answer by removing words from what the writer actually returned.
    if heading.isdisjoint(words):
        return False
    # A missing-value marker modifying the requested noun remains
    # missing if the writer expands it, e.g. "unknown year of birth"
    # in response to "when". The qualifier supplies no new value.
    for i, word in enumerate(words):
        if word in heading and i and _GAP.fullmatch(" ".join(words[:i])):
            return True
    # A repeated heading can include its entire qualifier. Require
    # overlap with the head before counting qualifier words as labels.
    heading.update(claim_key(head))
    # A trailing placeholder is empty even if more framing words
    # intervene between it and the requested label.
    # NFKC expands the ellipsis character into three periods.
    if trailing := re.search(r"[\W_]+$", text):
        marks = trailing[0]
        # A placeholder can touch a label or its linking word. Do
        # not mistake underscores attached to a code for a blank.
        framed = words[-1] in heading or words[-1] in {"is", "are", "was", "were", "be", "as"}
        if re.search(r"\.{3,}|\([\W_]*\)|\?|\s_", marks) or framed and "_" in marks:
            return True
    # Test the original tokens first. In particular, the final A
    # in N.A. is part of the placeholder, not a removable article.
    # Treat a linking verb as framing only when inspecting a
    # recognized field label. It cannot supply the missing object.
    linking = {"is", "are", "was", "were", "be"}
    for omit in (heading, heading | {"the", "a", "an"} | linking):
        remainder = " ".join(word for word in words if word not in omit)
        if not remainder:
            return not linking.isdisjoint(words) or bool(re.search(r"[^\w\s]|_", text))
        if not substantive(remainder) or _GAP.fullmatch(remainder):
            return True
    return False


def absent(value, slot=None):
    """Check each standalone value, including explicitly labelled nonanswers."""
    from .evidence import note_issue
    from .ledger import substantive
    from .adjudication import unmarked

    if slot is not None:
        import unicodedata

        # Inspect only a normalized copy. Apply compatibility folding
        # before splitting, so equivalent delimiters get identical checks.
        # Hangul fillers normalize to two otherwise printable letters.
        if not substantive(value):
            return True
        value = unicodedata.normalize("NFKC", value).replace("\u115f", "").replace("\u1160", "")
        if empty_label(value, slot):
            return True
    parts = [unmarked(p.strip()) for p in re.split(r"[:=]|[—–]|\s+-\s*(?=\s|$)", value)]
    tail = parts[-1]
    if re.search(r"(?i)\bn\s*/\s*a\b", value):
        return True
    if not substantive(value) or not substantive(tail) or note_issue(value) or note_issue(tail):
        return True
    if any(not v for v in parts[1:-1]):
        return True
    before, opening, _ = tail.partition("(")
    if opening and before.strip() and not substantive(before.strip()):
        return True
    if re.match(r"(?i)^\(\s*(?:not|no|see|refer to|source|unavailable|unknown)\b", tail):
        return True
    for part in parts:
        separator = r"[(,]|\s+/\s+" if slot is not None else r"[(,]"
        prefix = re.split(separator, part, 1)[0].strip()
        if slot is not None and prefix and prefix != part:
            if not substantive(prefix) or empty_label(prefix, slot):
                return True
        if any(_GAP.search(gap_text(v, slot)) for v in (part, prefix)):
            return True
    return False


def evaluate(cfg, claim, reply):
    """An optimistic vote cannot fill an absent slot or admit an extra assertion."""
    slots = field_context(cfg)[0]
    parts = values(claim)
    votes = parse(cfg, reply)
    result = []
    for i, (slot, vote) in enumerate(zip(slots, votes, strict=True)):
        name = slot[0]
        value = parts[i] if i < len(parts) else ""
        if absent(value, slot if constrained(cfg) else None):
            vote = "MISSING"
        elif len(parts) > len(slots) and i == len(slots) - 1:
            vote = "UNCLEAR"
        result.append((name, value, vote))
    return result


def check(cfg, claim, reply):
    failed = [
        dict(index=i, reason=reason)
        for i, (_, _, reason) in enumerate(evaluate(cfg, claim, reply), 1)
        if reason != "MATCH"
    ]
    return dict(code="incomplete", question=0, fields=failed) if failed else None


def approved(db, cfg, reply):
    if not enabled(cfg):
        return reply == "YES"
    rows = db.execute("select body from ev_results order by id").fetchall()
    return len(rows) == 1 and check(cfg, rows[0][0], reply) is None
