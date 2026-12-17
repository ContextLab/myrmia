"""Typed comparisons for explicitly named operands, dates and unit-bearing values.

Only complete, direct facts enter this grammar. Numeric quantities are exact
rational numbers. A partial date denotes an interval and overlapping intervals
never establish strict order. Unparsed prose is left to the ordinary reader.
"""

import calendar
from datetime import date
from fractions import Fraction
import re

from .native import require

SCALES = {
    "mass": {"mg": 1, "g": 1000, "kg": 1000000},
    "length": {"mm": 1, "cm": 10, "m": 1000, "km": 1000000},
    "duration": {"s": 1, "min": 60, "h": 3600},
}
PREDICATES = {
    "born first": ("birth", False),
    "born earlier": ("birth", False),
    "born later": ("birth", True),
    "died first": ("death", False),
    "died later": ("death", True),
    "heavier": ("mass", True),
    "lighter": ("mass", False),
    "longer": ("length", True),
    "shorter": ("length", False),
    "of shorter duration": ("duration", False),
}
NAME = r"[\w'-]+(?: [\w'-]+){0,5}"
QUESTION = re.compile(
    r"(?:who|which(?: one)?) (?:was|is) ("
    + "|".join(PREDICATES)
    + r")[,:] ("
    + NAME
    + r") or ("
    + NAME
    + r")\?",
    re.I,
)
DATE = re.compile(r"(" + NAME + r") (was born|died) (?:on|in) (\d{4}(?:-\d\d(?:-\d\d)?)?)", re.I)
VALUE = re.compile(
    r"(" + NAME + r") (weighs|measures|took) (\d{1,25}(?:\.\d{1,20})?) ?([a-z]{1,3})"
)
DIMENSIONS = {"weighs": "mass", "measures": "length", "took": "duration"}


def interval(value):
    parts = list(map(int, value.split("-")))
    y = parts[0]
    a = date(y, parts[1] if len(parts) > 1 else 1, parts[2] if len(parts) > 2 else 1)
    if len(parts) == 3:
        return a, a
    month = parts[1] if len(parts) > 1 else 12
    return a, date(y, month, calendar.monthrange(y, month)[1])


def facts(line):
    text = line.strip().removesuffix(".")
    match = DATE.fullmatch(text)
    if match:
        try:
            interval(match[3])
        except ValueError:
            return
        dimension = "birth" if match[2].casefold() == "was born" else "death"
        yield match[1], dimension, match[3], 1, "calendar"
    elif match := VALUE.fullmatch(text):
        dimension = DIMENSIONS[match[2]]
        if match[4] in SCALES[dimension]:
            yield match[1], dimension, match[3], 1, match[4]


def comparable(row):
    if row["scope"] == "calendar":
        return interval(row["object"])
    value = Fraction(row["object"]) * SCALES[row["predicate"]][row["scope"]]
    return value, value


def select(db, goal):
    match = QUESTION.fullmatch(goal.strip())
    if not match or match[2].casefold() == match[3].casefold():
        return
    dim, maximum = PREDICATES[match[1].casefold()]
    names = (match[2], match[3])
    # Unknown qualifiers, name aliases or alternative assertions in prose
    # require general evidence review. This shortcut is a closed syntax.
    from .instances import source

    count = 0
    for unit in db.execute("SELECT * FROM ev_units ORDER BY id"):
        raw = source(db, unit["file"], unit["start"], unit["end"]).decode()
        if not raw.strip():
            continue
        parsed = list(facts(raw))
        if len(parsed) != 1:
            return
        if any(parsed[0][0].casefold() == n.casefold() and parsed[0][0] != n for n in names):
            return
        if parsed[0][0] in names and parsed[0][1] == dim:
            count += 1
    if count:
        return dim, maximum, names


def compare(flow, inputs):
    dim, maximum, names = inputs
    ids, checks, groups = [], [], []
    for name in names:
        group = []
        for row in flow.db.execute(
            "SELECT * FROM ev_relations WHERE subject=? AND predicate=? ORDER BY id", (name, dim)
        ):
            uid = row["unit"]
            text = flow.original(uid).strip()
            verdict = flow.step("binding", "Statement: " + text, [uid])
            require(verdict == "YES", "Source not validated")
            flow.issue("observation", name, [uid], [], "checked")
            group.append((row, comparable(row), flow.seq))
            checks.append(flow.seq)
            ids.append(uid)
        groups.append(group)
    # Missing, conflicting and overlapping ranges cannot decide a strict comparison.
    for name, group in zip(names, groups):
        if not group:
            return flow.diagnose("missing_dependency", name + " " + dim, ids, checks)
        lo = max(v[0] for _, v, _ in group)
        hi = min(v[1] for _, v, _ in group)
        if lo > hi:
            conflict = [max(group, key=lambda x: x[1][0]), min(group, key=lambda x: x[1][1])]
            return flow.diagnose(
                "disputed",
                name + " " + dim,
                [r["unit"] for r, _, _ in conflict],
                [check for _, _, check in conflict],
            )
    bounds = [(max(v[0] for _, v, _ in g), min(v[1] for _, v, _ in g)) for g in groups]
    if bounds[0][1] < bounds[1][0]:
        low = 0
    elif bounds[1][1] < bounds[0][0]:
        low = 1
    else:
        flow.issue("comparison", dim, ids, checks, "unresolved")
        return dict(code="indeterminate", question=1, spans=ids, checks=checks)
    chosen = 1 - low if maximum else low
    winner = names[chosen]
    earlier = min(groups[low], key=lambda x: x[1][1])
    later = max(groups[1 - low], key=lambda x: x[1][0])
    note = f"Common scale for {dim}. {names[low]} has upper bound {earlier[1][1]}. {names[1 - low]} has lower bound {later[1][0]}. The first bound is strictly smaller."
    parents = [earlier[2], later[2]]
    require(flow.step("entails", note, parents=parents) == "YES", "Unconfirmed ordering")
    flow.put("ev_links", earlier[0]["id"], later[0]["id"], "less than", flow.seq)
    flow.issue("comparison", dim, ids, parents, "checked")
    checks.append(flow.seq)
    return flow.finish(
        note + " The answer is " + winner + ".",
        [winner],
        checks,
        ids,
        winner + ": compatible. " + names[1 - chosen] + ": excluded.",
    )
