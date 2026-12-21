"""A bounded path from requested record IDs to original rows, independent of summaries."""

from collections import defaultdict
from pathlib import Path
import csv
import re

# Match whole identifiers, never a numeric suffix or an ID inside a longer key.
IDENTIFIER = re.compile(
    r"(?<![\w.-])[A-Za-z]{1,16}[-_]?\d{1,16}(?:[-_][a-zA-Z0-9]+)*(?![\w-]|\.\w)"
)
UPDATE = re.compile(
    r"\b(?:correct\w*|amend\w*|replac\w*|supersed\w*|revis\w*|update\w*|late note|errat\w*)\b", re.I
)
MONTH = re.compile(
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)[-_]?\d{1,4}",
    re.I,
)
LABEL = "Requested record excerpts"
PARTIAL = "Partial record coverage. Matches or amendments may be missing."


def identifiers(text):
    return {m[0].casefold() for m in IDENTIFIER.finditer(text) if not MONTH.fullmatch(m[0])}


def near_match(wanted):
    """Keep longer table keys out of header expansion without hiding unrelated rules."""
    # Index the letter/number stem, bounded by IDENTIFIER. Consider every
    # possible start (including inside XA-07), never every key per row.
    stem = re.compile(r"[a-z]{1,16}[-_]?\d{1,16}")
    stems = {stem.match(key)[0] for key in wanted}
    lengths = {len(key) for key in stems}

    def matches(raw):
        text = raw.casefold()
        return any(
            text[m.start() : m.start() + n] in stems
            for m in re.finditer(r"(?=[a-z]{1,16}[-_]?\d)", text)
            for n in lengths
        )

    return matches


def blocks(lines, sep):
    """Return whole logical records and their physical source offsets."""
    if sep:
        rows = csv.reader((x + "\n" for x in lines), delimiter=sep, strict=True)
        start = 0
        columns = None
        try:
            for row in rows:
                end = rows.line_num
                if row:
                    if columns is None:
                        columns = len(row)
                    yield start, end, len(row) == columns and columns > 1
                start = end
        except csv.Error:
            # Never reconstruct partial quoted fields via the generic fallback.
            yield start, len(lines), False
        return
    start = 0
    for i, line in enumerate(lines):
        # In prose a line starting with another ID can finish a wrapped
        # qualification. Split at a new ID only after a complete sentence.
        if not line.strip() or (
            i > start
            and lines[i - 1].rstrip().endswith((".", "!", "?"))
            and IDENTIFIER.match(line.lstrip())
        ):
            if i > start:
                yield start, i, True
            start = i if line.strip() else i + 1
    if start < len(lines):
        yield start, len(lines), True


def select(paths, wanted, budget):
    """Keep corrections first, then rotate through requested keys and files."""
    protected = defaultdict(set)
    if not wanted:
        return [], protected, ()
    related = near_match(wanted)
    groups = defaultdict(list)
    headers = {}
    missing = False
    found = set()
    for path in paths:
        p = Path(path)
        lines = p.read_text().splitlines()
        sep = {".tsv": "\t", ".csv": ","}.get(p.suffix.lower())
        header = ()
        update_table = False
        for start, end, valid in blocks(lines, sep):
            raw = "\n".join(lines[start:end])
            if sep and end - start > 1:
                # A physical line inside a quoted cell is not a complete fact.
                protected[p].update(range(start, end))
            if sep and header == ():
                header = (
                    (f"{p.name}:{start + 1} {raw}",) if valid and len(raw.encode()) <= 420 else None
                )
                if header:
                    headers[header[0]] = raw
                    update_table = bool(UPDATE.search(raw))
                    continue
            keys = identifiers(raw) & wanted
            if not keys:
                if sep and related(raw):
                    protected[p].update(range(start, end))
                continue
            found.update(keys)
            if (
                not sep
                and start
                and len(lines[start - 1]) <= 120
                and UPDATE.search(lines[start - 1])
                and not identifiers(lines[start - 1])
            ):
                start -= 1
                raw = lines[start] + "\n" + raw
            protected[p].update(range(start, end))
            if (
                not valid
                or header is None
                or len(raw.encode()) > max(budget, 480)
                or any(len(lines[j].encode()) > 480 for j in range(start, end))
            ):
                missing = True
                continue
            if sep:
                body = (f"{p.name}:{start + 1} {raw}",)
            else:
                body = tuple(f"{p.name}:{j + 1} {lines[j]}" for j in range(start, end))
            amended = update_table or bool(UPDATE.search(raw))
            groups[not amended, min(keys), p].append(header + body)

    if not found:
        return [], protected, ()
    # Round-robin by occurrence in each file. A frequently repeated key
    # should not take the entire allowance before other keys are seen.
    ordered = sorted(
        (ordinary, index, key, str(path), block)
        for (ordinary, key, path), blocks in groups.items()
        for index, block in enumerate(blocks)
    )

    def fit(room):
        selected = {}
        skipped = False
        for *_, block in ordered:
            extra = [v for v in block if v not in selected]
            cost = sum(len(v.encode()) + 1 for v in extra)
            if cost > room:
                skipped = True
                continue
            selected.update(dict.fromkeys(extra))
            room -= cost
        return list(selected), skipped

    if budget <= len(LABEL) + 10:
        return (["Partial"] if budget > 7 else []), protected, ()
    budget -= len(LABEL) + 1
    rows, skipped = fit(budget)
    if missing or skipped or found != wanted:
        warning = PARTIAL if budget > len(PARTIAL) else "Partial"
        if budget <= len(warning):
            return [], protected, ()
        rows, _ = fit(budget - len(warning) - 1)
        rows.insert(0, warning)
    return [LABEL, *rows], protected, tuple(headers[r] for r in rows if r in headers)
