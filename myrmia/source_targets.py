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
    unique: bool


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
    seen = set()
    unique = True
    for number, start, line, _ in records:
        fields = split(line)
        key = fields[0]
        if structured:
            folded = key.strip().casefold()
            if not folded or folded in seen or key != key.strip():
                unique = False
            seen.add(folded)
        if record_links.is_code(key) or (allow_month and _month_key(key)):
            rows[key] = None if key in rows else (number, start, line, fields)
    return Table(entry["id"], entry["path"], raw, header, columns, rows, unique)


@dataclass
class Matches:
    origin: dict
    primary: Table
    secondary: Table
    keys: list
    links: dict | None

    def records(self):
        for key in self.keys:
            yield self.primary, key
        for key in self.keys if self.links is None else dict.fromkeys(self.links.values()):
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
                if table is self.secondary and self.links is not None:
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


# The two tables independently describe the listed entities. Their other fields
# must not compete for the same meaning. A file mention alone is insufficient.
_UNCERTAIN = re.compile(
    r"(?i)\b(?:cancel\w*|remov\w*|remain\w*|complement|outside|absent|unlisted|"
    r"other|nonlisted|reject\w*|discard\w*|minus|avoid\w*|drop\w*|subtract\w*|"
    r"only|unless|lookup|missing|disregard\w*|restrict\w*|limit(?:ed|ing)?|just|leav(?:e|ing)|"
    r"first|second|third|fourth|fifth|sixth|last|next|top|bottom|[1-6](?:st|nd|rd|th)|exclus\w*|filter\w*|inactive|blacklist\w*|denylist\w*)\b"
)


def _positive_list(goal, names, manifest, key):
    """Recognize a narrow list request, leaving unfamiliar wording to the readers."""
    if len({name.casefold() for name in names}) != 3:
        return False
    if any(not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z]+", name) for name in names):
        return False
    remaining = goal
    for name in names:
        path = r"(?:^|(?<=[\s(]))" + re.escape(name) + r"(?=$|[\s),;!?]|\.(?:\s|$))"
        remaining, count = re.subn(path, " ", remaining)
        if not count or (name == manifest and count != 1):
            return False
    if re.search(r"(?i)[\w-]\.[a-z][\w-]*\b", remaining):
        return False

    lead, tail = goal.strip().split(manifest, 1)
    entity = re.escape(key.removesuffix("_id").replace("_", " "))
    if re.fullmatch(rf"(?i)(?:please )?for (?:each|the) {entity}s? in ", lead):
        tail = tail.strip().removeprefix(",").strip()
    elif re.fullmatch(
        rf"(?i)(?:(?:can|could|would) you (?:check |tell me )?)?"
        rf"which {entity}s? on (?:[a-z’'-]+ ){{0,4}}list \(",
        lead,
    ) and tail.startswith(")"):
        tail = tail[1:].strip()
    else:
        return False

    # Protect paired source names while separating coordinated instructions.
    tables = [re.escape(n) for n in names if n != manifest]
    for a, b in (tables, tables[::-1]):
        tail = re.sub(rf"{a} (?i:and) {b}", "both tables", tail)
    if re.search(r"(?i)\b(?:but|yet|however|no(?! more than\b))\b", tail):
        return False
    clauses = re.split(r"(?i)([,;!?\n]|\.(?=\s|$)|\band\b)", tail.rstrip(".!?"))
    fields = False
    actions = r"(?:compare|use|check|read|join|match|combine|find|calculate|determine|decide|say|identify|classify|qualify|sold|need|require)"
    output = r"(?:write|return|give|include|list|report|show|print|provide|format|keep|state|mark|label|flag)"
    for i in range(0, len(clauses), 2):
        clause = clauses[i].strip()
        if i and clauses[i - 1].casefold() not in (",", "and"):
            fields = False
        if re.search(
            r"(?i)\b(?:scope|omit|besides|excluding|instead|except|rather than)\b", clause
        ):
            return False
        if re.fullmatch(rf"(?i)(?:{actions}|{output})\b[^;!?\n]*", clause):
            fields = bool(re.search(rf"(?i)\b{output}\b", clause))
            continue
        if not i:
            return False
        # Decision rules, threshold comparisons and short output field lists.
        if re.fullmatch(r"(?i)(?:if |when |we .+ when ).+", clause):
            continue
        if re.fullmatch(
            r"(?i)(?:the )?[\w -]{1,60} (?:is|are) (?:at least|at most|no more than|below|above|under|over) .+",
            clause,
        ):
            continue
        if fields and re.fullmatch(r"(?i)[a-z_]+(?: [a-z_]+)?(?: for each [a-z_]+)?", clause):
            continue
        return False
    return True


def parallel(session, tables, keys, origin):
    goal = session.request["goal"]
    check = session.request["options"].get("check")
    if (
        len(session.files) != 3
        or len(tables) != 2
        or origin["origin"] != "list"
        or len(keys) > 6
        or (
            check
            and check != goal
            and not re.fullmatch(r"(?i)use (?:short lines|plain text)\.?", check.strip())
        )
        or EXCLUSION.search(goal)
        or _UNCERTAIN.search(goal)
        or record_excerpts.UPDATE.search(goal)
        or record_excerpts.IDENTIFIER.search(goal)
        or re.search(r"[a-zA-Z]{1,12}-[0-9]{2,12}", goal)
    ):
        return None
    entry = session.files[origin["file"]]
    if not _positive_list(
        goal, [e["path"] for e in session.files], entry["path"], tables[0].columns[0]
    ):
        return None
    if project.read(session.root, entry).decode().splitlines() != keys:
        return None

    a, b = tables
    key = a.columns[0]
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*_id", key) or key != b.columns[0]:
        return None
    common = set(map(str.casefold, a.columns)) & set(map(str.casefold, b.columns))
    if common != {key.casefold()}:
        return None
    if any(not t.unique or not all(t.rows.get(k) for k in keys) for t in tables):
        return None
    return Matches(dict(origin, parallel=True), a, b, keys, None)


def match(session, selection):
    """Match a single link or two independently named tables sharing a list."""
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
        version = session.request["options"].get("communication_version")
        structured = version in (7, 8, communication.VERSION)
        tables = [index(session, e, structured=structured) for e in entries]
        primary = [t for t in tables if any(k in t.rows for k in keys)]
        if version in (8, communication.VERSION) and len(primary) == 2:
            return parallel(session, tables, keys, origin)
    except (OSError, ValueError, csv.Error):
        return None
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
