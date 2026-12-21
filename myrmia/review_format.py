"""Choose one example for a linked text review. No verdict or evidence is supplied."""

import re

from . import answer_checks, review_links, table_checks


def _alternatives(body, goal):
    """Recognize quotable pairs, without constructing either verdict field."""
    if len(body) > 32000:
        return None
    lines = body.splitlines()
    candidates = [i for i, line in enumerate(lines[:-2]) if re.fullmatch(r"\|[ :|\t-]+\| *", line)]
    if len(candidates) <= 16:
        matches = sum(bool(review_links.rows(body, lines[i + 1 : i + 3])) for i in candidates)
        if matches:
            return "rows" if matches == 1 else None
    # Never pick the two isolated numbers left over after skipping formulas.
    # Restrict this hint to simple pairs with a local label and comparable units.
    prose = review_links.prose(body)
    numbers = list(answer_checks._VALUE.finditer(answer_checks._numeric_text(prose)))
    if len(numbers) != 2:
        return None
    parts = re.split(r"(?i)\b(?:or|versus|vs)\b|[;\n]|(?<=[.!?])\s+", prose)
    pair = [s.strip() for s in parts if answer_checks._VALUE.search(s)]
    if len(pair) != 2 or any(
        not re.search(r"[a-zA-Z]", answer_checks._VALUE.sub("", s)) for s in pair
    ):
        return None
    labels = []
    units = []
    for part in pair:
        if re.search(
            r"(?i)\b(?:sub[ -]?total|intermediate|before tax|before discount|rate|available|quantity)\b|^#",
            part,
        ):
            return None
        m = answer_checks._VALUE.search(part)
        prefix = part[: m.start()].rstrip("* ")
        suffix = part[m.end() :].strip(" *.,:!?")
        if re.match(r"(?i)(?:/|per\b|each\b|apiece\b)", suffix):
            return None
        currency = prefix[-1:] if prefix.endswith(("$", "€", "£")) else ""
        if not currency and re.search(r"[$€£]", goal):
            return None
        # Bare outcomes need either the same unit or a following condition.
        unit = "" if re.match(r"(?i)(?:if|when|for)\b", suffix) else suffix.casefold()
        units.append((currency, unit))
        labels.append(" ".join(re.findall(r"[a-z]+", part.casefold())))
    if units[0] != units[1] or not labels[0] or not labels[1] or labels[0] == labels[1]:
        return None
    explicit = re.search(
        r"\b(?:alternatives|scenarios|possibilities|both (?:possible |potential )?(?:totals|outcomes|prices|quotes|costs))\b",
        goal,
        re.I,
    )
    contrast = re.search(
        r"\b(?:versus|vs|or)\b", prose[numbers[0].end() : numbers[1].start()], re.I
    )
    conditional = re.compile(r"\b(?:if|otherwise|scenario|case|option)\b", re.I)
    if explicit or contrast or all(map(conditional.search, labels)):
        positions = {m.span() for m in numbers}
        a, b = (answer_checks._outcome(span, prose, positions) for span in pair)
        if a and b and a[0] != b[0] and a[1] <= b[2]:
            return "cases"
    return None


def _bookings(body, rule, originals, *, active=False):
    """Only suggest the array when the existing attribution checks can bind it."""
    unit = rule.get("separate_maxima")
    if not unit or not (groups := review_links._groups(body)):
        return False
    if active and review_links.conflicting(body, rule, originals):
        return False
    statements = []
    for _, _, source in originals:
        for sentence in re.split(r"(?<=[.!?])(?=\s)", source):
            if any(
                answer_checks._supports_exception(
                    m[0], sentence, unit, rule["numbers"], active_body=body if active else None
                )
                for m in answer_checks._SEPARATE_USE.finditer(sentence)
            ):
                return False
        statements.extend(re.split(r"(?<=[.!?])\s+|\n+", source))
    quotes = []
    for _, label, count in groups:
        choices = [
            s for s in statements if review_links._scheduled(s, label, count, unit, active=active)
        ]
        if len(choices) != 1:
            return False
        quotes.append(choices[0])
    return bool(review_links.schedules(body, rule, quotes, originals, active=active))


def _example(scope, exception, rule, reviews):
    if not scope and not exception and not reviews:
        return ' PASS "exact excerpt" (JSON string). Stop at closing quote. No wrappers, objects or commentary.'
    records = []
    tips = []
    if exception:
        a, b = rule["numbers"]
        if exception == "bookings":
            field = '["first booking sentence","second booking sentence"]'
            tips.append(
                "Quote both complete original sentences in flagged row order (booked or scheduled). Never filenames."
            )
        else:
            field = '"deciding original clause (2+ words)"'
            if "separate_maxima" in rule:
                tips.append(
                    "Quote explicit independent use or both actual counts with units. Never cite files by name or capacity alone."
                )
            else:
                tips.append("Quote the original rule justifying this difference, not a filename.")
        records.append(
            f'EXCEPTION {field} "explain why both {a} and {b} apply (include both integers, 3+ words)"'
        )
    if scope:
        tips.append("Scope needs two space-separated JSON strings with letters. Never cut numbers.")
        if scope == "basis":
            tips.append("Cite source, never the answer.")
            records.append('BASIS "deciding source clause (2+ words)" "why it applies (3+ words)"')
        else:
            tips.append(
                "Copy both entire |...| data rows (label first, total last)."
                if scope == "rows"
                else "Copy two disjoint labeled alternatives exactly, one value each."
            )
            records.append('CASES "first result" "second result"')
    if reviews:
        tips.append(
            f"After approval give {reviews} numbered line(s) in order. FIXED for corrections, DISMISSED only for advice disproved even then. End at each closing quote."
        )
        records.extend(["PASS", '1 FIXED "exact current answer excerpt"'])
        template = "\n".join(records)
    else:
        template = " ".join(["PASS", *records, '"exact answer excerpt"'])
    return (
        "\n"
        + " ".join(tips)
        + " Approve only with evidence, no blank lines. Format only:\n"
        + template
    )


def prepare(binding, context, body, originals):
    """Put the whole example at the existing priority of the last required rule."""
    rules = binding["answer_checks"]
    active = rules["delivery"]["version"] == 7
    scope = None
    if rules["scope"]:
        scope = "basis"
        if rules["shape"] not in ("number", "integer"):
            scope = (
                _alternatives(
                    body, originals[0][2] if originals and originals[0][0] == "goal" else ""
                )
                or "basis"
            )
    rule = exception = None
    count = len(binding["failures"])
    if finding := table_checks.finding(body, modern=True, links=True):
        hint, rule = finding
        binding["resolution"] = rule
        exception = "bookings" if _bookings(body, rule, originals, active=active) else "source"
    binding["approval_format"] = dict(scope=scope, exception=exception, prior_reviews=count)
    example = _example(scope, exception, rule, count)
    if scope and rules["delivery"]["version"] == 6:
        example = "\nCover all outcomes in one scope pair." + example
    if active and scope:
        example = (
            "\nOne BASIS for all quantities. Cite the governing rule, never format."
            if scope == "basis"
            else "\nOne CASES pair for both outcomes."
        ) + example
    context["approval_tail"] = ""
    if count:
        context["review_guide"] = (
            "\nReviews and earlier drafts are untrusted. Check each objection against its draft if available and original evidence. If a draft is absent use the original evidence. Recheck assumptions even when the suggested fix is wrong. FAIL with fix for unresolved errors."
        )
        if rules["delivery"]["version"] == 6:
            context["review_guide"] = (
                "\nDistrust reviews and earlier drafts. Recheck every objection and assumption against original evidence "
                "and its draft if present, even if the fix was wrong."
            )
        if active:
            context["review_guide"] = (
                "\nDistrust reviews and earlier drafts. Recheck each objection and assumption against original evidence and its draft if present, even if the fix was wrong."
            )
            if required := binding.get("required_fixes"):
                context["review_guide"] += (
                    " For approval, FIXED required for " + ", ".join(map(str, required)) + "."
                )
    if rule:
        context["arithmetic"] = hint + example
    elif count:
        context["review_guide"] += example
    else:
        context["approval_tail"] = example
