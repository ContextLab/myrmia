"""Narrow structural evidence for linked final text. Never supply missing quotes."""

from decimal import Decimal
import re

from . import table_checks


def _plain(cell):
    return cell[2:-2].strip() if cell.startswith("**") and cell.endswith("**") else cell


def _amount(cell):
    m = re.fullmatch(
        r"([$£€]?) *([+-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?)", _plain(cell)
    )
    if m and len(m[2]) <= 40:
        return m[1], Decimal(m[2].replace(",", ""))


def prose(body):
    """Keep isolated prose separators but exclude whole pipe table blocks."""
    lines = body.splitlines(keepends=True)
    i = 0
    while i < len(lines):
        if "|" not in lines[i]:
            i += 1
            continue
        start = i
        while i < len(lines) and "|" in lines[i]:
            i += 1
        if (
            i - start > 1
            or lines[start].count("|") > 1
            or lines[start].strip().startswith("|")
            or lines[start].strip().endswith("|")
        ):
            lines[start:i] = ["\n"] * (i - start)
    return "".join(lines)


def rows(body, quotes):
    """Locate a unique two-alternative table, even after itemized calculations."""
    if len(body) > 32000 or "```" in body or "~~~" in body:
        return None
    lines = body.splitlines()
    positions = []
    for quote in quotes:
        matches = [
            i for i, line in enumerate(lines) if line.rstrip() == quote.rstrip() and quote in line
        ]
        if len(matches) != 1:
            return None
        positions.append(matches[0])
    a, b = sorted(positions)
    if (
        b != a + 1
        or a < 2
        or (a > 2 and "|" in lines[a - 3])
        or (b + 1 < len(lines) and "|" in lines[b + 1])
    ):
        return None
    cells = []
    for line in lines[a - 2 : b + 1]:
        line = line.rstrip()
        if not line.startswith("|") or not line.endswith("|") or "\\" in line or "`" in line:
            return None
        row = [v.strip() for v in line[1:-1].split("|")]
        if not 2 <= len(row) <= 20 or not all(row) or (cells and len(row) != len(cells[0])):
            return None
        cells.append(row)
    header, separator, first, second = cells
    if not all(re.fullmatch(r":?-{3,}:?", cell) for cell in separator):
        return None
    names = [_plain(x).casefold() for x in header]
    labels = r"scenario|case|option|source|alternative|policy|plan"
    outcomes = (
        r"(?:grand |final )?total(?: cost| price| amount)?|cost|amount|(?:[a-z]+ ){0,4}budget"
    )
    detail = r"qty|quantity|count|units?|(?:unit )?(?:rate|price)(?: per [a-z]+)?"
    if (
        len(set(names)) != len(names)
        or not re.fullmatch(labels, names[0])
        or not re.fullmatch(outcomes, names[-1])
        or any(not re.fullmatch(detail, n) for n in names[1:-1])
        or re.search(r"\b(?:per|unit|rate|daily|hourly|annual|monthly|weekly)\b", names[-1])
        or len(set(re.findall(r"[$£€]", "".join(first + second)))) > 1
        or any(not _amount(x) for x in first[1:-1] + second[1:-1])
    ):
        return None
    # A label can qualify the value in another column. Skip explicit
    # currency names, codes and ambiguous three-capital abbreviations.
    if re.search(
        r"\b(?:[A-Z]{3}|(?i:usd|eur|gbp|cad|aud|jpy|cny|inr|nzd|chf|dollars?|euros?|pounds?|yen|rupees?))\b",
        first[0] + " " + second[0],
    ):
        return None
    identities = []
    for row in (first, second):
        name = row[0].split("(", 1)[0].replace("**", "")
        identity = " ".join(re.findall(r"[^\W\d_]+", name.casefold()))
        if not identity or identity in identities:
            return None
        identities.append(identity)
    x, y = _amount(first[-1]), _amount(second[-1])
    if x and y and x[0] == y[0] and x[1] != y[1]:
        return [dict(source="answer", line=i + 1) for i in positions]
    return None


def _groups(body):
    table = table_checks._table(body)
    if not table:
        return None
    names, rows = table
    indices = table_checks._columns(names, table_checks._BALANCE)
    if not indices or names[0] not in ("team", "group") or {"team", "group"}.issubset(names):
        return None
    labels = [
        re.sub(r" (?:team|group)$", "", _plain(r[0]).casefold().removeprefix("the ")) for r in rows
    ]
    if len(set(labels)) != len(labels) or not all(
        re.fullmatch(r"[a-z]+(?:[ -][a-z]+){0,5}", s) for s in labels
    ):
        return None
    # The modern finding has already checked integer cells and divisibility.
    flagged = []
    for i, row in enumerate(rows):
        a, b, c = (int(row[j]) for j in indices)
        count = str((a - c) // b)
        if not flagged or count != flagged[0][2]:
            flagged.append((i + 1, labels[i], count))
            if len(flagged) == 2:
                return flagged
    return None


_EXCLUDED = re.compile(
    r"\b(?:not|never|no|unless|if|without|but|only|except|or|and|obsolete|previous|former|old|draft|outdated|superseded|ignore|invalid|cancelled|canceled|proposed|exclude|example|tentative|incorrect|fictional|hypothetical|disregard|replaced|expired|wrong)\b",
    re.I,
)


def _booking(label, unit, active):
    name = re.escape(label)
    form = rf"(?:the )?{name}(?: team| group)? is (?:booked|scheduled) for "
    if active:
        form = rf"(?:{form}|(?:the )?(?:(?:team|group) )?{name}(?: team| group)? has (?:booked|scheduled) )"
    return re.compile(
        form + rf"([0-9]+) {re.escape(unit)}s?(?: (?:at|in) the (?:[a-z-]+ ){{0,3}}[a-z-]+)?[.]?",
        re.ASCII | re.I,
    )


def _scheduled(quote, label, number, unit, *, active=False):
    match = _booking(label, unit, active).fullmatch(quote)
    return bool(match and match[1] == number and not _EXCLUDED.search(quote))


def booking_parts(sentence):
    return re.split(r"(?i),? and |; ", sentence.strip())


def paired_booking(body, sentence, unit):
    """One verbatim clause retains source order, unlike two selected quotes."""
    groups = _groups(body)
    parts = booking_parts(sentence)
    if not groups or len(groups) != 2 or len(parts) != 2:
        return False
    return any(
        all(
            _scheduled(part, label, count, unit, active=True)
            for part, (_, label, count) in zip(order, groups, strict=True)
        )
        for order in (parts, parts[::-1])
    )


def conflicting(body, rule, passages):
    """Count distinct visible declarations, deduplicating overlapping pages."""
    groups = _groups(body)
    if not groups:
        return False
    for _, label, count in groups:
        pattern = _booking(label, rule["separate_maxima"], True)
        locations = set()
        for source, offset, text in passages:
            for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
                for part_number, part in enumerate(booking_parts(sentence)):
                    if match := pattern.fullmatch(part):
                        for location in _locations(sentence, [(source, offset, text)]):
                            locations.add((location, part_number))
                            if match[1] != count or len(locations) > 1:
                                return True
    return False


def _locations(quote, passages):
    for source, offset, text in passages:
        for m in re.finditer(re.escape(quote), text):
            before = text[: m.start()].rstrip()
            after = text[m.end() :]
            if before and not (before.endswith((".", "!", "?")) and text[m.start() - 1].isspace()):
                # Allow a simple schedule title at the start of an original file.
                if not (
                    offset == 0
                    and source.startswith("file-")
                    and not _EXCLUDED.search(text[: m.start()])
                    and re.fullmatch(r"(?:[A-Za-z]+ ){1,5}schedule\r?\n", text[: m.start()])
                ):
                    continue
            if not quote.endswith("."):
                after = after.removeprefix(".")
                if after and text[m.end()] != ".":
                    continue
            if after and not after[0].isspace():
                continue
            start = offset + len(text[: m.start()].encode())
            yield source, start, start + len(quote.encode())


def schedules(body, rule, quotes, passages, *, active=False):
    """Resolve two complete statements in comparison order to original byte offsets."""
    unit = rule.get("separate_maxima")
    if not unit or not (groups := _groups(body)) or [g[2] for g in groups] != rule["numbers"]:
        return None
    sources = list(passages)
    links = []
    for quote, (row, label, count) in zip(quotes, groups, strict=True):
        if not _scheduled(quote, label, count, unit, active=active):
            return None
        locations = set(_locations(quote, sources))
        if len(locations) != 1:
            return None
        source, start, end = locations.pop()
        if any(x["source"] == source and start < x["end"] and end > x["start"] for x in links):
            return None
        links.append(dict(source=source, start=start, end=end, row=row))
    return links


def copied(reason, quotes):
    """Repeating the two bookings does not explain the discrepancy."""

    def words(text):
        return re.findall(r"\w+", text.casefold())

    first, second = map(words, quotes)
    actual = words(reason)
    return any(
        actual == a + join + b
        for a, b in ((first, second), (second, first))
        for join in ([], ["and"])
    )
