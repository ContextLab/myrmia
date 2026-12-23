"""Versioned checks for the final linked chat answer, separate from model judgment."""

from bisect import bisect_right, bisect_left
import json
import re
import string
from decimal import Decimal, InvalidOperation

from . import final_text, project, review_links

# A complete final instruction is intentionally narrower than finding keywords
# anywhere in examples, source text or an assignment to a child.
_INSTRUCTION = re.compile(
    r"(?:please )?(?:give|return|send|print|output|respond|answer|reply|provide)"
    r"(?: with| in| as)? (?:(?:just|only) (?:a |an |the )?(number|integer)"
    r"|(?:a single|one) (line)|(?:only|just) (?:a |an |the )?(?:compact )?json (object|array)"
    r"|(?:a |an |the )?(number|integer) only)[.!]?",
    re.I,
)
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_LABEL = {
    "integer": "one plain integer",
    "number": "one plain number",
    "line": "one line",
    "object": "one JSON object with unique keys",
    "array": "one JSON array with unique object keys",
}
LEGACY_QUESTION = '\nTest competing readings against the sources. If results differ, give alternatives unless told to assume. Only if a consequential choice needs the user, return just MYRMIA {"question":"one precise question"}.'
_SCOPE = (
    "\nRecompute. Check the scope of each quantity. Which repeats? Follow explicit units, supplied rules and "
    "authorized assumptions. Do not reopen alternatives they rule out. A base rate alone "
    "cannot settle a separate adjustment."
)
_LEGACY_REVIEW = (
    "\nCheck the whole answer, even caveats after a correct total. Choose one verdict. "
    "For an unsupported choice affecting the result without labeled alternatives, write "
    "FAIL ASSUMPTION with missing fact, both outcomes and any other errors. For other errors "
    "write FAIL with a fix. Stop there on failure.\n"
)
_APPROVAL = (
    "To approve, use no blank lines. Line 1 is a keyword and exactly two space-separated JSON strings, "
    "each containing letters. For BASIS quote one continuous source excerpt (2+ words). "
    "Put all other facts inside the distinct explanation (3+ words). Cite only one passage. "
    "Answer quotes must contain letters or digits. Never cut through a number.\n"
    'BASIS "exact source excerpt" "explain which scope it settles and why"'
)
_CASES = (
    "\nOr quote two distinct conditional outcomes in the answer, one number each, using\n"
    'CASES "first labeled result" "second labeled result"'
)

_PRICE = re.compile(r"([$£€])\s*\d+(?:,\d{3})*(?:\.\d+)?")
_RATE_UNIT = re.compile(r" +per +[a-z]+\b", re.I)


def _bare_rate(goal):
    """Identify a price per unit before a separate price in a later sentence."""
    prices = list(_PRICE.finditer(goal))
    if len(prices) != 2:
        return None
    first, second = prices
    unit = _RATE_UNIT.match(goal, first.end())
    if not unit or first[1] != second[1]:
        return None
    if not re.search(r"[.!?]\s+|\n", goal[unit.end() : second.start()]):
        return None
    # A second rate can itself disambiguate the calculation.
    clause = re.split(r"(?<=[.!?])\s+|\n", goal[second.end() :], maxsplit=1)[0]
    if re.search(r"(?i)\b(?:per|each|apiece)\b|^\s*/\s*[a-z]", clause):
        return None
    return [first.start(), unit.end()]


def inputs(session, task):
    """Only root instructions can prescribe the public output."""
    options = session.request["options"]
    yield "goal", session.request["goal"]
    for key in ("instructions", "check"):
        if isinstance(options.get(key), str) and options[key] and options.get("mode") != "exact":
            yield key, options[key]
    guidance = session.store.list_guidance(task["run_id"])
    if not guidance:
        return
    responses = {
        e["data"]["id"]: e["data"]
        for e in session.events("response")
        if e["data"].get("decision_kind") != "delivery"
    }
    applied = {
        e["data"]["guidance"]: e["data"]["id"]
        for e in session.events("applied")
        if "guidance" in e["data"]
    }
    for row in guidance:
        if row["task_id"] not in (None, task["id"]):
            continue
        note = row["note"]
        if row["id"] in applied:
            note = responses[applied[row["id"]]]["answer"]
        elif note.startswith("Clarification "):
            # Older applied events lacked a guidance ID. Match the complete
            # generated envelope, never split on a marker inside a question.
            for data in responses.values():
                if note == (
                    f"Clarification {data['version']} from {data['task']} (apply where relevant): "
                    + data["question"]
                    + "\nUser response: "
                    + data["answer"]
                ):
                    note = data["answer"]
                    break
        yield f"guidance-{row['id']}", note


def contract(session, task):
    if task["parent_id"]:
        return {}
    sources = list(inputs(session, task))
    goal = session.request["goal"]
    scope = bool(
        re.search(
            r"(?i)\b(how (?:many|much)|calculate|compute|total|sum|combined|altogether)\b", goal
        )
        and re.search(
            r"\b[0-9]+(?:[.,][0-9]+)*%?(?: +[a-z]+){0,3} +(?:per|each|apiece)\b", goal, re.I
        )
        and len(re.findall(r"(?<!\w)[0-9]+(?:[.,][0-9]+)*\b", goal)) >= 2
    )
    found = {}
    conflict = False
    for origin, text in sources:
        clauses = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
        matches = [_INSTRUCTION.fullmatch(c.strip()) for c in clauses]
        if any(matches[:-1]):
            conflict = True
        match = matches[-1]
        preceding = " ".join(clauses[:-1]).strip()
        # A prohibition on extra content reinforces a bare output instruction.
        additions = re.sub(
            r"(?i)\b(?:(?:do not|don['’]t|never) (?:include|give|add|provide|show|append|use)|no) "
            r"(?:an? |the |your )?(?:explanation|reasons?|reasoning|work|steps|units|markdown)\b",
            "",
            preceding if match else text,
        )
        if origin.startswith("guidance-") and re.search(
            r"(?i)\b(?:format|explain|markdown|append|instead|ignore|replace|"
            r"change (?:the )?(?:answer|response|output)|(?:return|reply|respond|answer) with)\b",
            additions,
        ):
            conflict = True
        if re.search(
            r"(?i)\b(?:include|give|add|provide|show|append) (?:an? |the |your )?(?:explanation|reasons?|reasoning|work|steps|units)\b",
            additions,
        ):
            conflict = True
        if match and not re.search(
            r"(?i)\b(example|hypothetical|instead|otherwise|ignore|quoted|translate|rewrite|verbatim)\b|[\x60]{3}|:$",
            preceding,
        ):
            found[origin] = next(x.lower() for x in match.groups() if x)
    kinds = set(found.values())
    kind = next(iter(kinds)) if len(kinds) == 1 and not conflict else None
    rules = dict(version=4 if scope else 1, shape=kind, origins=found, scope=scope)
    if session.request["options"].get("mode") != "exact":
        rules["delivery"] = final_text.policy(sources)
    if scope and (span := _bare_rate(goal)):
        rules["base_rate"] = span
    return rules


def _approval_format(shape, repair):
    text = (
        "\nEvidence THEN PASS, no blank lines. Never cut numbers. "
        "BASIS needs the deciding source rule, never the answer. Use two space-separated JSON strings with letters.\n"
        'BASIS "one continuous source clause (2+ words)" "explain its scope (3+ words)"'
    )
    if shape not in ("number", "integer"):
        text += (
            "\nOr for open alternatives copy two distinct labeled outcomes verbatim from the answer. "
            "One complete numeric value per excerpt.\n"
            'CASES "first labeled result" "second labeled result"'
        )
    if not repair:
        text += '\nRequired next line (end at closing quote):\nPASS "exact answer excerpt"'
    return text


def instruction(rules, *, checking=False, repair=False):
    prompt = ""
    if policy := rules.get("delivery"):
        prompt += final_text.instruction(
            policy, checking=checking, scoped=rules["scope"], repair=repair
        )
    elif rules and not checking:
        prompt += LEGACY_QUESTION
    if shape := rules.get("shape"):
        prompt += "\nThe whole answer must be " + _LABEL[shape] + "."
        if shape != "line":
            prompt += " No added text or Markdown."
    if rules.get("scope"):
        prompt += _SCOPE
        if checking:
            if policy and policy["version"] in (5, 6, 7):
                return prompt  # One combined example is fitted with the review contract.
            if policy and policy["version"] == 4 and shape not in ("number", "integer"):
                start = "" if repair else "PASS "
                end = "" if repair else ' "answer excerpt"'
                suffix = "" if repair else ", then an exact answer quote"
                prompt += (
                    f"\nUse two space-separated JSON strings with letters{suffix}, no blank lines. Never cut numbers. BASIS cites source, never the answer."
                    f'\n{start}BASIS "deciding clause (2+ words)" "why it applies (3+ words)"{end}'
                    "\nOR copy both labeled alternatives exactly. One value each OR entire |...| rows (label first, total last)."
                    f'\n{start}CASES "first result" "second result"{end}'
                )
            elif policy and policy["version"] in (3, 4) and not repair:
                prompt += (
                    "\nChoose ONE approval line, no blank lines. Use two space-separated JSON strings with letters then an exact answer quote. BASIS cites source, never the answer. Never cut numbers."
                    '\nPASS BASIS "deciding source clause (2+ words)" "why it applies (3+ words)" "answer excerpt"'
                )
                if shape not in ("number", "integer"):
                    prompt += (
                        "\nOR for open alternatives quote two disjoint labeled results verbatim from the answer, exactly one value each."
                        '\nPASS CASES "first result" "second result" "answer excerpt"'
                    )
            elif policy:
                prompt += _approval_format(shape, repair)
            else:
                prompt += _LEGACY_REVIEW + _APPROVAL
                if shape not in ("number", "integer"):
                    prompt += _CASES
                if not repair:
                    prompt += '\nLine 2 only (end at closing quote):\nPASS "exact answer excerpt"'
        elif not policy:
            prompt += (
                "\nOnly if still unresolved, give both labeled outcomes. If the requested format "
                'prevents that, reply only MYRMIA {"question":"one precise question"}.'
            )
    return prompt


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate key")
    return dict(pairs)


def _invalid(value):
    raise ValueError("nonstandard constant")


def _bounded(text):
    # Bound nesting independent of interpreter recursion and native stack limits.
    depth = 0
    string = escaped = False
    for ch in text:
        if escaped:
            escaped = False
        elif string and ch == "\\":
            escaped = True
        elif ch == '"':
            string = not string
        elif not string:
            depth += (ch in "[{") - (ch in "]}")
            if not 0 <= depth <= 128:
                return False
    return True


def json_value(text):
    if not _bounded(text):
        raise ValueError("Excessive JSON nesting")
    return json.loads(
        text, object_pairs_hook=_unique, parse_constant=_invalid, parse_int=str, parse_float=str
    )


def conforms(shape, body):
    answer = body.strip()
    if shape == "line":
        return len(answer.splitlines()) == 1
    if shape == "integer":
        return bool(re.fullmatch("[+-]?[0-9]+", answer))
    if shape == "number":
        return bool(_NUMBER.fullmatch(answer))
    if shape in ("object", "array"):
        try:
            obj = json_value(answer)
        except (ValueError, RecursionError):
            return False
        return isinstance(obj, dict if shape == "object" else list)
    return False


_VALUE = re.compile(r"[+-]?(?:[0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _numeric_text(body):
    # Preserve offsets and grouping inside strings, but don't join adjacent
    # JSON array elements such as [100,200] into a single numeric token.
    shape = {"[": "array", "{": "object"}.get(body.lstrip()[:1])
    if shape and "," in body and conforms(shape, body):
        return re.sub(r'"(?:[^"\\]|\\.)*"|,', lambda m: " " if m[0] == "," else m[0], body)
    return body


def substantive(quote, body, *, pattern=_VALUE):
    """At least one letter or digit, with neither edge inside a number."""
    return any(ch.isalnum() for ch in quote) and any(_whole_positions(quote, body, pattern))


def _whole_positions(quote, body, pattern):
    """Return individual matches so numeric and contextual checks use the same occurrence."""
    interior = {
        i for m in pattern.finditer(_numeric_text(body)) for i in range(m.start() + 1, m.end())
    }
    start = body.find(quote)
    while start != -1:
        if start not in interior and start + len(quote) not in interior:
            yield start, start + len(quote)
        start = body.find(quote, start + 1)


def _outcome(text, body, numbers):
    # Compare the complete number in the answer, never a substring of it.
    label = re.match(r"(?i)^\s*(?:case|option|scenario)\s+\d+\b", text)
    values = list(_VALUE.finditer(text, label.end() if label else 0))
    if len(values) != 1:
        return None
    value = values[0]
    try:
        number = Decimal(value[0].replace(",", ""))
    except InvalidOperation:
        return None
    positions = []
    start = body.find(text)
    while start != -1:
        if (start + value.start(), start + value.end()) in numbers:
            positions.append(start)
        start = body.find(text, start + 1)
    if positions:
        return number, positions[0] + len(text), positions[-1]
    return None


def _pair(line, *, schedules=False):
    kind, _, data = line.partition(" ")
    decoder = json.JSONDecoder()
    try:
        first, end = decoder.raw_decode(data)
        if not data[end:].startswith(" "):
            return None
        second = json.loads(data[end:].lstrip())
    except (ValueError, RecursionError):
        return None
    fields = (first, second)
    if schedules and kind == "EXCEPTION" and isinstance(first, list) and len(first) == 2:
        fields = (*first, second)
    if not all(isinstance(s, str) and re.search(r"[^\W\d_]", s) for s in fields):
        return None
    return kind, first, second


def evidence(line, body, sources, *, strict=False, links=None):
    """Check attribution, not the truth or relevance of a quoted premise."""
    if not (pair := _pair(line)):
        return None
    kind, first, second = pair
    if kind == "BASIS" and len(first.split()) >= 2 and len(second.split()) >= 3 and first != second:
        return next((name for name, source in sources if first in source), None)
    if kind == "CASES" and first in body and second in body:
        if links is not None and "|" in body:
            if "|" in first or "|" in second:
                if not (rows := review_links.rows(body, (first, second))):
                    return None
                links.extend(rows)
                return "answer"
            # Do not accept partial cells under the one-value prose grammar.
            body = review_links.prose(body)
        if strict and not all(
            any(ch.isalpha() for ch in _VALUE.sub("", excerpt)) for excerpt in (first, second)
        ):
            return None
        numbers = {m.span() for m in _VALUE.finditer(_numeric_text(body) if strict else body)}
        a, b = _outcome(first, body, numbers), _outcome(second, body, numbers)
        if a and b and a[0] != b[0] and (a[1] <= b[2] or b[1] <= a[2]):
            return "answer"
    return None


def raw_span(page):
    if (
        "text" in page
        and "id" in page
        and "start" in page
        and not page.get("view")
        and not page.get("cells")
    ):
        return (page["id"], page["start"], page["start"] + len(page["text"].encode()))


def delivered(request, payload):
    """Credit only the fitted base prompt and reads sent after shortening."""
    users = [m.get("content") for m in payload.get("messages", []) if m.get("role") == "user"]
    if (
        not users
        or not isinstance(users[0], str)
        or not users[0].startswith(request.meta["basis_prefix"])
    ):
        return None
    ranges = list(request.meta["inline_files"])
    if users[0].startswith(request.prompt):
        ranges.extend(request.meta.get("preview_files", []))
    if page := request.meta.pop("basis_page", None):
        ranges.append(page)
    return dict(files=[r for r in ranges if r], instructions=request.meta["basis_inputs"])


def _boundaries(passage):
    # A wrapped line or the dot inside a decimal cannot end a denial.
    return [m.end() for m in re.finditer(r"[.!?](?=\s)", passage)]


def sources(session, task, review, *, whole_sentences=False, offsets=False):
    entries = dict(inputs(session, task))
    seen = set()
    selected = project.selection(session, task=task["id"])
    for event in session.current_source_events("send"):
        data = event["data"]
        if data["role"].get("attempt") != review or not (visible := data.get("basis_sources")):
            continue
        for name in visible["instructions"]:
            if name in entries:
                yield (name, 0, entries[name]) if offsets else (name, entries[name].strip())
        for i, start, end in visible["files"]:
            if (i, start, end) in seen or (selected and i not in selected):
                continue
            seen.add((i, start, end))
            entry = session.files[i]
            if entry.get("derived") or not entry["text"]:
                continue
            raw = project.read(session.root, entry)
            passage = raw[start:end].decode()
            left = 0
            if whole_sentences:
                # Omitted context cannot establish whether an apparent rule
                # was negated. Exclude clipped sentences at either boundary.
                bounds = _boundaries(passage)
                left = 0 if not start else (bounds[0] if bounds else len(passage))
                right = len(passage) if end == len(raw) else (bounds[-1] if bounds else 0)
                if offsets:
                    start += len(passage[:left].encode())
                passage = passage[left:right]
            yield (
                (f"file-{i}", start, passage) if offsets else (f"file-{i}[{start}:{end}]", passage)
            )


# Only the discrepancy protocol recognizes these additional signs and
# grouping separators. Match the original text so quote offsets stay exact.
_RESOLUTION_VALUE = re.compile(
    r"[+\-−﹣－﹢＋]?(?:[0-9]+(?:[, '’\u00a0\u2007\u2009\u202f][0-9]{3})*(?:\.[0-9]+)?|\.[0-9]+)"
    r"(?:[eE][+\-−﹣－﹢＋]?[0-9]+)?"
)


def _resolution_numbers(reason):
    for match in _RESOLUTION_VALUE.finditer(reason):
        before = reason[match.start() - 1] if match.start() else ""
        after = reason[match.end() : match.end() + 1]
        if not re.search(r"\w", before + after):
            yield match[0]


_SEPARATE_USE = re.compile(
    r"\b(?:(?:separate|independent|distinct)\s+(?:schedules?|counts?|groups?|teams?|runs?|batches?)|"
    r"(?:run|runs|work|works|operate|operates|scheduled|use|uses|draw|draws|meet|meets)"
    r"(?:\s+\w+){0,4}\s+(?:independently|separately)|"
    r"(?:teams|groups|schedules|counts)\s+are\s+(?:independent|separate))\b",
    re.I,
)
_NEGATED = re.compile(
    r"\b(?:no|non|not|never|neither|nor|without|unless|cannot|prohibited|forbidden)\b|n['’]t\b",
    re.I,
)
_CAPACITY = re.compile(
    r"\b(?:available|possible|capacity|maxima?|maximum|up to|at most|could|can|limit)\b", re.I
)


def _supports_exception(quote, source, unit, numbers, *, active_body=None):
    """Reject stock-only citations for separate maxima. Relevance remains a model decision."""
    if not unit:
        return substantive(quote, source, pattern=_RESOLUTION_VALUE)
    explicit = _SEPARATE_USE.search(quote)
    if not explicit:
        units = re.compile(rf"\s+{re.escape(unit)}s?\b", re.I)
        stated = {
            m[0]
            for m in _RESOLUTION_VALUE.finditer(quote)
            if units.match(quote, m.end()) and (not m.start() or not quote[m.start() - 1].isalnum())
        }
        if not stated.issuperset(numbers):
            return False
    boundaries = [0, *_boundaries(source), len(source)]
    for start, end in _whole_positions(quote, source, _RESOLUTION_VALUE):
        if (start and re.match(r"\w", source[start - 1])) or re.match(r"\w", source[end : end + 1]):
            continue
        left = boundaries[bisect_right(boundaries, start) - 1]
        right = boundaries[bisect_left(boundaries, end)]
        context = source[left:right]
        if active_body is not None:
            if re.search(
                r"(?i)\b(?:if|conditional|proposed|tentative|hypothetical|obsolete|cancell?ed)\b",
                context,
            ):
                continue
            if not explicit:
                # A single count citation cannot concatenate unrelated declarations.
                if re.search(r"[.!?]\s+", context.strip()):
                    continue
                if re.search(r"(?i)\b(?:booked|scheduled)\b", context):
                    if not review_links.paired_booking(active_body, context, unit):
                        continue
        if not _NEGATED.search(context) and (explicit or not _CAPACITY.search(context)):
            return True
    return False


def resolution(
    rule, session, task, review, text, *, ordinary_answer, links=None, body=None, active=False
):
    """Validate a required exception before applying all normal approval checks."""
    if not isinstance(rule, dict) or type(rule.get("version")) is not int or rule["version"] != 1:
        return None, "Unknown resolution rule. Review again."
    numbers = rule.get("numbers")
    if (
        not isinstance(numbers, list)
        or len(numbers) != 2
        or not all(isinstance(x, str) and re.fullmatch("[0-9]+", x) for x in numbers)
        or numbers[0] == numbers[1]
    ):
        return None, "Invalid discrepancy. Review again."
    raw = (text or "").strip()
    if re.match(r"(?i)FAIL", raw):
        feedback = raw[4:].lstrip(": \t")
        if links is not None and re.search(r"(?i)\bEXCEPTION\s*(?::\s*)?\[", feedback):
            return None, "Mixed verdict. Do not combine FAIL and EXCEPTION."
        if re.search(r'\bEXCEPTION\s*(?::\s*)?"', feedback) or any(
            re.match(r"^EXCEPTION\b", line.strip())
            or re.match(r'(?i)^EXCEPTION\s*(?:$|:|")', line.strip())
            for line in feedback.splitlines()
        ):
            return None, "Mixed verdict. Do not combine FAIL and EXCEPTION."
        return raw, _verdict_problem(raw, {"version": 4}, "")
    sent = [
        e["data"]
        for e in session.current_source_events("send")
        if e["data"]["role"].get("attempt") == review
    ]
    if not sent or sent[-1].get("arithmetic") != "included":
        return None, "Unresolved discrepancy. The warning did not fit the final review."
    line, separator, approval = raw.partition("\n")
    pair = _pair(
        line.removesuffix("\r"), schedules=links is not None and bool(rule.get("separate_maxima"))
    )
    if not (
        separator
        and pair
        and pair[0] == "EXCEPTION"
        and approval.startswith(("PASS ", "PASS\n", "PASS\r\n", "BASIS ", "CASES "))
    ):
        return (
            None,
            "Unresolved discrepancy. Give EXCEPTION with source and explanation before approval.",
        )
    if ordinary_answer is not None and not re.fullmatch(r'PASS "[^\r\n]*"', approval):
        return None, "Unclear approval. Supply one JSON answer quote on the PASS line."
    if ordinary_answer is not None:
        try:
            excerpt = json.loads(approval[5:])
        except ValueError:
            return None, "Unclear approval. Supply one JSON answer quote on the PASS line."
        if not substantive(excerpt, ordinary_answer, pattern=_RESOLUTION_VALUE):
            return None, "Unclear approval. Quote the answer without cutting numbers."
    _, quote, reason = pair
    unit = rule.get("separate_maxima")
    passages = []
    if unit and (active or isinstance(quote, list)):
        passages = list(sources(session, task, review, whole_sentences=True, offsets=True))
        if active and review_links.conflicting(body, rule, passages):
            return None, "Unresolved discrepancy. Check conflicting or duplicate bookings."
    if isinstance(quote, list):
        if not (support := review_links.schedules(body, rule, quote, passages, active=active)):
            return None, "Unresolved discrepancy. Cite both named schedules in flagged row order."
        if review_links.copied(reason, quote):
            return None, "Unresolved discrepancy. Explain the counts in your own words."
        links.extend(support)
    elif len(quote.split()) < 2 or not any(
        quote in source
        and _supports_exception(quote, source, unit, numbers, active_body=body if active else None)
        for _, source in sources(session, task, review, whole_sentences=bool(unit))
    ):
        return None, "Unresolved discrepancy. Quote a deciding original source clause."
    values = set(_resolution_numbers(reason))
    if (
        len(reason.split()) < 3
        or (isinstance(quote, str) and reason.strip() == quote.strip())
        or not values.issuperset(numbers)
    ):
        return None, "Unresolved discrepancy. Explain why both flagged values are justified."
    return approval, None


def failure_problem(text):
    """Check directives outside quoted feedback. Keep quote markers for records."""
    raw = re.sub(
        r'"(?:[^"\\]|\\.)*"|“[^”]*”|‘[^’]*’|\x60[^\x60]*\x60' r"|(?<!\w)'[^'\n]+'(?!\w)",
        '"excerpt"',
        text.strip(),
    )
    if problem := _verdict_problem(raw, {"version": 4}, ""):
        return problem
    feedback = re.sub(r"(?i)^FAIL[:\s]*", "", raw)
    if re.search(
        r'\bEXCEPTION\s*(?::\s*)?["\[]|(?im:^\s*EXCEPTION\s*(?:$|:|"|\[))'
        r'|(?i:\bPASS\s+(?:EXCEPTION|BASIS|CASES)\b|\bpass\s*(?::\s*)?"|\bFAIL:)'
        r"|\b(?:PASS|FAIL)\b",
        feedback,
    ):
        return "Mixed verdict. Give a failure or an approval, never both."
    return None


def _verdict_problem(reply, rules, goal):
    """Catch protocol conflicts before the legacy permissive FAIL parser."""
    lines = reply.strip().splitlines()
    if not lines:
        return "Missing verdict."
    if re.match(r"(?i)FAIL", lines[0]):
        failure = re.fullmatch(r"FAIL(?=[:\s]|$)[:\s]*(.*)", reply.strip(), re.I | re.S)
        if not failure or not re.search(
            r"\w", re.sub(r"^ASSUMPTION\b", "", failure[1], flags=re.I)
        ):
            return "Invalid verdict. Give FAIL followed by actionable feedback."
        # Lowercase words inside prose (such as 'show both cases "..."')
        # are different from a directive at the start of a feedback line.
        feedback = failure[1]
        if rules.get("version") == 4:
            for line in feedback.splitlines():
                record = line.strip()
                if re.match(r"(?i)^FAIL(?=[:\s]|$)", record):
                    return "Duplicate verdict. Give one failure with all corrections."
                # Do not mistake ordinary prose like "1 fixed fee is missing" for a directive.
                if re.match(r"^[0-9]+\s+(?:FIXED|DISMISSED)\b", record) or re.match(
                    r'(?i)^[0-9]+\s+(?:FIXED|DISMISSED)\s*(?:$|:|")', record
                ):
                    return "Mixed verdict. Give a failure without approval dispositions."
        if re.search(r'\b(?:BASIS|CASES|PASS)\s*(?::\s*)?"', feedback) or any(
            re.match(r"^(?:BASIS|CASES|PASS)\b", line.strip())
            or re.match(r'(?i)^(?:BASIS|CASES|PASS)\s*(?:$|:|")', line.strip())
            for line in feedback.splitlines()
        ):
            return "Mixed verdict. Give a failure or an approval, never both."
    if lines[0].startswith(("BASIS ", "CASES ")):
        if rules.get("version") == 3 and any(not line.strip() for line in lines):
            return (
                "Invalid approval spacing. Use consecutive lines for evidence, PASS and any "
                "numbered dispositions with no blank lines."
            )
        if (
            rules.get("delivery", {}).get("version") in (3, 4, 5, 6, 7)
            and len(lines) > 1
            and lines[1].startswith(("BASIS ", "CASES "))
        ):
            return "Multiple evidence records. Give one verdict with either BASIS or CASES."
        if len(lines) < 2 or not lines[1].startswith("PASS"):
            return (
                "Missing approval verdict. Give one evidence line then PASS, or FAIL with feedback."
            )
        if span := rules.get("base_rate"):
            pair = _pair(lines[0])
            if (
                pair
                and pair[0] == "BASIS"
                and pair[1].strip(string.whitespace + string.punctuation + "“”‘’…–—")
                in goal[span[0] : span[1]]
            ):
                return "Insufficient evidence. A bare rate cannot settle the separate amount."
    return None


def _approval_lines(reply):
    """Read whole records only. Never splice fragments or strip content from a record."""
    stripped = reply.strip()
    if not stripped.startswith(("BASIS ", "CASES ")):
        return reply, 0
    lines = stripped.replace("\r\n", "\n").split("\n")
    if any(re.search(r"[\r\v\f\x1c-\x1e\x85\u2028\u2029]", line) for line in lines):
        return None, 0
    records = [line for line in lines if line.strip(" \t")]
    return "\n".join(records), len(lines) - len(records)


def judge(rules, session, task, review, body, text, verdict, *, repair, links=None):
    """Keep the recorded verdict intact even when parsing a spaced approval."""
    result = _parse(rules, session, task, review, body, text, verdict, repair=repair, links=links)
    return final_text.enforce((rules or {}).get("delivery") or {}, body, result)


def _parse(rules, session, task, review, body, text, verdict, *, repair, links=None):
    if not rules or rules.get("version") != 4 or not rules.get("scope"):
        return _judge(rules, session, task, review, body, text, verdict, repair=repair, links=links)
    records, gaps = _approval_lines(text or "")
    if records is None:
        return None, "Invalid approval. Use LF or CRLF between records."
    passed, reason = _judge(
        rules, session, task, review, body, records, verdict, repair=repair, links=links
    )
    if gaps:
        # A crash after judgment can replay the same charged receipt before
        # the controller commits its check. Record this parsing step once.
        with session.store.atomic():
            if not any(e["data"]["review"] == review for e in session.events("review_spacing")):
                session.event(
                    "review_spacing", review=review, version=4, blank_lines=gaps, passed=passed
                )
    return passed, text.strip() if passed else reason


def _judge(rules, session, task, review, body, text, verdict, *, repair, links=None):
    """Run after checking input versions. Never rescue an unclear verdict."""
    if not rules:
        return verdict(text)
    strict = rules.get("version") in (3, 4)
    if rules.get("version") in (2, 3, 4) and rules.get("scope"):
        if problem := _verdict_problem(text or "", rules, session.request["goal"]):
            return None, problem
    elif rules.get("version") != 1:
        return None, "Unknown answer check version. Review again."
    origin = None
    remainder = text
    if rules["scope"] and (text or "").strip().startswith(("BASIS ", "CASES ")):
        line, _, remainder = text.strip().partition("\n")
        if (
            links is not None
            and rules.get("shape") in ("integer", "number")
            and line.startswith("CASES ")
        ):
            return None, "Unclear approval. Use BASIS for a single number."
        origin = evidence(line, body, sources(session, task, review), strict=strict, links=links)
        if not repair and (len(remainder.splitlines()) != 1 or not remainder.startswith('PASS "')):
            return (
                None,
                "Unclear approval. Use one PASS line with a JSON string after the evidence.",
            )
        if not repair:
            try:
                quote = json.loads(remainder[5:])
            except ValueError:
                return None, "Unclear approval. Supply one JSON string after PASS."
            if (
                not isinstance(quote, str)
                or not quote.strip()
                or quote not in body
                or (strict and not substantive(quote, body))
            ):
                return None, "Unclear approval. Quote exact text of the answer."
        if not origin or not remainder.startswith("PASS"):
            return (
                None,
                "Unclear approval. Supply source evidence or distinct conditional results before PASS.",
            )
    passed, reason = verdict(remainder)
    if passed is True and rules["scope"] and remainder.strip() == "PASS":
        return None, "Unclear approval. Quote the answer after PASS."
    if passed is True and rules["scope"] and origin is None:
        return None, "Unclear approval. Missing evidence for quantity scope."
    if passed and origin:
        reason = text.strip()
    return check_shape(rules, body, (passed, reason))


def check_shape(rules, body, result):
    passed, reason = result
    if passed is not None and (shape := rules["shape"]) and not conforms(shape, body):
        fix = f"The whole answer must be {_LABEL[shape]}. Check all text and formatting."
        return False, (f"{reason}\n{fix}" if not passed else "FAIL " + fix)
    return passed, reason
