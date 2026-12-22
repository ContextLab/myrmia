"""Small, independently grounded record sets for unsplit document trees."""

import csv
from dataclasses import dataclass
import json
import re
from pathlib import Path

from . import project, record_excerpts, record_links, record_receipts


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


def targets(session):
    """Select codes from the question or a single named list, never a discarded draft."""
    if ambiguous(session.request["goal"]):
        return None
    goal = project.without_exclusions(record_links.background(session.request["goal"]))
    direct = list(record_links.codes(goal))
    if direct:
        return (direct, {"origin": "question"}) if len(direct) <= 8 else None
    names = project.named(session.files, goal)
    lists = [
        e
        for e in session.files
        if e["id"] in names and Path(e["path"]).suffix.lower() in {".txt", ".md"}
    ]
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


def index(session, entry):
    raw = project.read(session.root, entry)
    delimiter = record_links.DELIMITERS[Path(entry["path"]).suffix.lower()]
    parsed = record_links.table(raw, delimiter)
    if not parsed or not parsed[0]:
        raise ValueError("No usable table header")
    header, records = parsed

    def split(line):
        return next(csv.reader([line], delimiter=delimiter, strict=True))

    rows = {}
    for number, start, line, _ in records:
        fields = split(line)
        key = fields[0]
        if record_links.is_code(key):
            rows[key] = None if key in rows else (number, start, line, fields)
    return Table(entry["id"], entry["path"], raw, header, split(header), rows)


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
        tables = [index(session, e) for e in entries]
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
    return Matches(origin, first, second, keys, links)
