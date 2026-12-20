"""Bounded checks on integer tables. Calculated values never supply source evidence."""

import re

# Match whole column headings. Only simple, single-table, integer cases are
# interpretable here. Even a clean match cannot establish the intended units.
_BALANCE = (
    r"available|usable|initial|starting|(?:available|usable|initial|starting) (?:stock|quantity|units)",
    r"per [a-z]+|units per [a-z]+",
    r"remaining|left|leftovers?|remainder|(?:stock|units) (?:remaining|left)",
)
_PRICE = (r"qty|quantity|count", r"unit price|price per unit", r"subtotal|line total")


def _columns(headers, patterns):
    indices = []
    for pattern in patterns:
        matches = [i for i, label in enumerate(headers) if re.fullmatch(pattern, label)]
        if len(matches) != 1:
            return None
        indices.append(matches[0])
    return indices


def _table(body):
    if len(body) > 32000 or "```" in body or "~~~" in body:
        return
    lines = body.splitlines()
    indices = [i for i, line in enumerate(lines) if "|" in line]
    if not 3 <= len(indices) <= 66 or indices[-1] - indices[0] + 1 != len(indices):
        return
    rows = []
    for i in indices:
        line = lines[i]
        if not (line.startswith("|") and line.rstrip().endswith("|")) or "\\" in line:
            return
        cells = [v.strip() for v in line.strip()[1:-1].split("|")]
        if not 3 <= len(cells) <= 20 or not all(cells):
            return
        if rows and len(cells) != len(rows[0]):
            return
        rows.append(cells)
    if not all(re.fullmatch(r":?-{3,}:?", v) for v in rows[1]):
        return
    headers = [s.lower() for s in rows[0]]
    if len(set(headers)) == len(headers):
        return headers, rows[2:]


def finding(body, *, modern=False, links=False):
    """Return at most one conditional check, with no arbitrary text from cells."""
    if not (table := _table(body)):
        return None
    headers, rows = table
    balance = _columns(headers, _BALANCE)
    price = _columns(headers, _PRICE)
    if bool(balance) == bool(price):
        return None
    columns = balance or price
    positions = ", ".join(str(i + 1) for i in columns)
    prefix = f"\nCheck table columns {positions} against sources. "
    balances = []
    first = None
    discrepancy = None
    for number, row in enumerate(rows, 1):
        values = [row[i] for i in columns]
        if not all(re.fullmatch("[0-9]{1,12}", v) for v in values):
            return None
        a, b, c = map(int, values)
        if balance:
            if not b or a < c or (a - c) % b:
                return None
            count = (a - c) // b
            balances.append((a, b, c, count))
            equation = f"row {number}: ({a}-{c})/{b}={count}"
            if first is None:
                first = count, equation
            elif first[0] != count and not discrepancy:
                equation_of_difference = equation
                values_to_check = [str(first[0]), str(count)]
                discrepancy = (
                    f"Do rows share one count? {first[1]}, {equation}. "
                    "If shared, check every remainder at the actual count. Counts may be independent."
                )
        elif a * b != c and not discrepancy:
            values_to_check = [str(a * b), str(c)]
            discrepancy = (
                f"Does quantity times unit price govern row {number}? {a}*{b}={a * b} vs {c}. "
                "Check for authorized adjustments."
            )
    if not discrepancy:
        return None
    rule = dict(version=1, numbers=values_to_check)
    if modern and balances and all(c < b for a, b, c, count in balances):
        # Every row independently used as many units as it could.
        shared = min(row[3] for row in balances)
        unit = headers[balance[1]].split()[-1]
        rule["separate_maxima"] = unit
        for i, (a, b, c, count) in enumerate(balances, 1):
            if count != shared:
                discrepancy = (
                    f"{first[1]}, {equation_of_difference}. Separate maxima. "
                    f"If one common maximum ({shared}), row {i} needs {a}-{shared}*{b}={a - shared * b} left, not {c}. "
                )
                if not links:
                    discrepancy += "Check actual use. Separate counts need an explicit independent schedule or both counts with units."
                break
    return prefix + discrepancy, rule


def observation(body):
    if result := finding(body):
        return result[0]


def requirement(body, *, scoped, repair, modern=False, links=False):
    if not (result := finding(body, modern=modern, links=links)):
        return None
    hint, rule = result
    numbers = rule["numbers"]
    if links and "separate_maxima" in rule:
        order = (
            ("BASIS or CASES, " if scoped else "") + "PASS, dispositions"
            if repair
            else ("BASIS or CASES plus answer quote" if scoped else '"answer excerpt"')
        )
        start = "" if repair else "PASS "
        return rule, hint + (
            'Cite explicit independence or use ["booking","booking"] as source. Quote both full sentences in row order (named team is booked or scheduled for N units).'
            f'\nIf wrong FAIL. Else {start}EXCEPTION "source (2+ words)" "justify both {numbers[0]} and {numbers[1]} (3+ words)"'
            + ("\nThen " if repair else " ")
            + order
        )
    if modern and not repair:
        after = "before BASIS or CASES" if scoped else "before the answer quote"
        hint += (
            f"\nIf wrong FAIL with fix. If justified insert EXCEPTION {after}. One line starting with:\n"
            f'PASS EXCEPTION "exact deciding source (2+ words)" "justify {numbers[0]} and {numbers[1]} (include both, 3+ words)"'
        )
        if not scoped:
            hint += ' "answer excerpt"'
        else:
            hint += " then the scope keyword and all three strings."
        return rule, hint
    order = "BASIS or CASES, " if scoped else ""
    order += "PASS alone, numbered dispositions" if repair else 'PASS "answer excerpt"'
    hint += (
        "\nIf unsupported FAIL with fix. If justified start with two JSON strings:\n"
        f'EXCEPTION "exact original source (2+ words)" "justify {numbers[0]} and {numbers[1]} (include both integers, 3+ words)"'
        f"\nThen {order}."
    )
    return rule, hint


def attach(payload, hint, room):
    """Append only in surplus space. Never mutate the next turn's messages."""
    if len(hint.encode()) <= room:
        messages = list(payload["messages"])
        for i, message in enumerate(messages):
            if message["role"] == "user" and isinstance(message.get("content"), str):
                messages[i] = dict(message, content=message["content"] + hint)
                return dict(payload, messages=messages), "included"
    return payload, "no_room"
