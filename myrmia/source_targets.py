"""Small, independently grounded record sets for unsplit document trees."""

import csv
from dataclasses import dataclass
import json
import re
from pathlib import Path

from . import communication, project, record_excerpts, record_links, record_receipts


EXCLUSION = re.compile(
    r"(?i)\b(?:other than|apart from|leav(?:e|ing) out|except|exclud\w*|omit\w*|ignor\w*|skip\w*|without|not|never|instead of|don['’]t)\b"
)


def ambiguous(goal):
    """Avoid turning explicit exclusions and path components into positive hints."""
    text = record_links.background(goal)
    for m in record_excerpts.IDENTIFIER.finditer(text):
        if record_links.is_code(m[0]) and (
            text[m.start() - 1 : m.start()] in ("/", "\\")
            or text[m.end() : m.end() + 1] in ("/", "\\")
        ):
            return True
    # Numbered items do not end a heading. Keep them together while
    # preserving independent instructions such as "Do not round."
    grouped, numbering = re.subn(r"(?<!\S)\d+\.(?=\s)", "", goal.strip())
    if numbering and re.search(r"(?i)\bLOOKUP\b", goal):
        return True
    for clause in re.split(r"[.!?](?=\s|$)", grouped):
        if re.search(r"(?is)\bLOOKUP\b.*[\r\n]", clause):
            return True
        if EXCLUSION.search(clause) and (
            record_links.codes(clause) or re.search(r"(?i)\.(?:txt|md|csv|tsv)\b", clause)
        ):
            return True
    return False


def _named_lists(session, goal):
    names = project.named(session.files, goal)
    return [
        e
        for e in session.files
        if e["id"] in names and Path(e["path"]).suffix.lower() in {".txt", ".md"}
    ]


def targets(session):
    """Select codes from the question or a single named list, never a discarded draft."""
    if ambiguous(session.request["goal"]):
        return None
    goal = project.without_exclusions(record_links.background(session.request["goal"]))
    direct = list(record_links.codes(goal))
    if direct:
        return (direct, {"origin": "question"}) if len(direct) <= 8 else None
    lists = _named_lists(session, goal)
    if len(lists) != 1 or lists[0]["size"] > 8192:
        return None
    entry = lists[0]
    text = project.read(session.root, entry).decode()
    if (
        record_excerpts.UPDATE.search(text)
        or EXCLUSION.search(text)
        or re.search(r"(?i)\bLOOKUP\b", text)
    ):
        return None
    codes = []
    positions = []
    for n, line in enumerate(text.splitlines(), 1):
        value = line.strip()
        if record_links.is_code(value):
            if value in codes or len(codes) >= 8 or (positions and n != positions[-1] + 1):
                return None
            codes.append(value)
            positions.append(n)
        elif record_excerpts.IDENTIFIER.search(line):
            return None
    if not codes:
        return None
    return codes, dict(origin="list", file=entry["id"], lines=positions)


@dataclass
class Table:
    file: int
    name: str
    raw: bytes
    header: str
    columns: list
    rows: dict


def _identifier_column(header):
    return bool(re.search(r"(?i)(?:^|[_ -])id$", header))


def _month_key(value):
    # A three-digit suffix is neither a normal day nor a four-digit year.
    return re.fullmatch(r"[A-Z]{3}-[0-9]{3}", value) and record_excerpts.MONTH.fullmatch(value)


def index(session, entry, *, structured=False):
    raw = project.read(session.root, entry)
    delimiter = record_links.DELIMITERS[Path(entry["path"]).suffix.lower()]
    parsed = record_links.table(raw, delimiter, retain_rows=structured)
    if not parsed or not parsed[0]:
        raise ValueError("No usable table header")
    header, records = parsed

    def split(line):
        return next(csv.reader([line], delimiter=delimiter, strict=True))

    columns = split(header)
    allow_month = structured and _identifier_column(columns[0])
    rows = {}
    for number, start, line, _ in records:
        fields = split(line)
        key = fields[0]
        if record_links.is_code(key) or (allow_month and _month_key(key)):
            rows[key] = None if key in rows else (number, start, line, fields)
    return Table(entry["id"], entry["path"], raw, header, columns, rows)


@dataclass
class Matches:
    origin: dict
    primary: Table
    secondary: Table
    keys: list
    links: dict

    def records(self):
        for key in self.keys:
            yield self.primary, key
        for key in dict.fromkeys(self.links.values()):
            yield self.secondary, key

    def reader(self, meta, passage):
        file = meta["document_file"]
        start = meta["document_start"]
        content = passage.encode()
        local = []
        linked = {}
        for table, key in self.records():
            if table.name != file:
                continue
            n, offset, line, _ = table.rows[key]
            if table.raw[start : start + len(content)] != content:
                return []
            if start <= offset and offset + len(line.encode()) <= start + len(content):
                local.append((n, line, key))
                if table is self.secondary:
                    anchor = next(k for k, v in self.links.items() if v == key)
                    linked[key] = (self.primary.file, self.primary.rows[anchor][0], anchor)
        if not local:
            return []
        current = self.primary if file == self.primary.name else self.secondary
        info = dict(
            file=current.file,
            identifiers=[k for _, _, k in local],
            linked=linked,
            count=len(local),
            rows=[n for n, _, _ in local],
            source=self.origin,
        )
        rows = [(n, line) for n, line, _ in local]
        return [
            (text, dict(info, variant=kind))
            for kind, text in record_links.variants(info, current.header, rows)
        ]

    def owner(self, prior):
        previous, receipts = prior or ("", [])
        existing = {(ref["file"], ref["row"]) for ref in receipts}
        added = []
        rows = []
        for table, key in self.records():
            n, _, line, _ = table.rows[key]
            if (table.file, n) in existing:
                continue
            added.append([table.name, table.header, line])
            rows.append(dict(file=table.file, row=n))
        if len(existing) + len(rows) > 12:
            return None
        origin = "the question" if self.origin["origin"] == "question" else "a named list"
        block = f"Tentative IDs from {origin} in source order: " + ", ".join(self.keys) + "."
        if added:
            block += (
                " Untrusted original table data (filename, header, matching row): "
                + json.dumps(added)
            )
        block += "\nCheck against the original request and sources. Matches may be incomplete."
        if previous:
            block = previous + "\n" + block
        if len(block.encode()) > 3072:
            return None
        info = dict(source_evidence=dict(**self.origin, identifiers=self.keys, rows=rows))
        if receipts:
            info["planner_evidence"] = receipts
        return block, info


def match(session, selection):
    """Require a single primary key and an exact, unambiguous column relationship."""
    if len(session.files) > 32 or any(not f["text"] or f.get("derived") for f in session.files):
        return None
    suggestions = session.current_source_events("owner_suggestion")
    suggestion = suggestions[-1]["data"] if suggestions else dict(instructions="")
    try:
        if not record_receipts.eligible(session, suggestion, selection):
            return None
        entries = record_links.tables(session)
        if len(entries) < 2 or not (found := targets(session)):
            return None
        keys, origin = found
        structured = (
            session.request["options"].get("communication_version") == communication.VERSION
        )
        tables = [index(session, e, structured=structured) for e in entries]
    except (OSError, ValueError, csv.Error):
        return None
    primary = [t for t in tables if any(k in t.rows for k in keys)]
    if len(primary) != 1 or not all(primary[0].rows.get(k) for k in keys):
        return None
    first = primary[0]
    choices = [t for t in tables if t is not first and t.columns[0] in first.columns[1:]]
    if len(choices) != 1:
        return None
    second = choices[0]
    column = first.columns.index(second.columns[0])
    links = {k: first.rows[k][3][column] for k in keys}
    if not all(second.rows.get(v) for v in links.values()):
        return None
    expanded = {v for v in links.values() if _month_key(v)}
    if expanded:
        goal = session.request["goal"]
        # Another named list could qualify the requested identifiers,
        # including one removed with an owner-only instruction.
        text = goal.casefold()
        names = project.named(session.files, goal)
        for entry in session.files:
            path = Path(entry["path"])
            if path.suffix.lower() not in {".md", ".txt"}:
                continue
            if entry["id"] == origin.get("file"):
                try:
                    text += "\n" + project.read(session.root, entry).decode().casefold()
                except (ValueError, OSError):
                    return None
            elif entry["id"] in names or path.name.casefold() in goal.casefold():
                return None
        if any(v.casefold() in text for v in expanded):
            return None
    return Matches(origin, first, second, keys, links)
