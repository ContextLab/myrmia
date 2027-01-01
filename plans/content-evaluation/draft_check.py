"""Verify proposed quotations inside the original ranges for a single reading."""

import json
import re

SCHEMA = {
    "type": "array",
    "maxItems": 2,
    "items": {
        "type": "object",
        "properties": {
            "entry": {"type": "integer"},
            "quote": {"type": "string"},
            "change": {"type": "string"},
        },
        "required": ["entry", "quote", "change"],
        "additionalProperties": False,
    },
}


def _unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("Duplicate keys")
    return obj


def _bad_number(value):
    raise ValueError(value)


def _find(item, pieces):
    if (
        not isinstance(item, dict)
        or set(item) != {"quote", "change", "entry"}
        or type(item["entry"]) is not int
        or type(item["quote"]) is not str
        or type(item["change"]) is not str
    ):
        return {"error": "shape"}
    try:
        needle = item["quote"].encode()
        item["change"].encode()
    except UnicodeError:
        return {"error": "invalid text"}
    if not re.search(r"\w", item["quote"]) or not item["change"].strip():
        return {"error": "no words or change"}
    found = None
    present = False
    for r, raw in pieces:
        if r.ordinal != item["entry"]:
            continue
        present = True
        pos = raw.find(needle)
        if pos < 0:
            continue
        if found is not None or raw.find(needle, pos + 1) >= 0:
            return {"error": "ambiguous"}
        start = r.start + pos
        found = dict(key=r.key, ordinal=r.ordinal, start=start, end=start + len(needle))
    if found is None:
        return {"error": "not found" if present else "unknown entry"}
    return dict(**found, quote=item["quote"], change=item["change"])


def verify_reply(tree, root, ranges, reply):
    """Use prechecked read descriptors. A match locates words, not their meaning."""
    from second_reading import check

    if reply["finish"] == "length":
        return {"status": "cutoff", "items": []}
    if reply["finish"] != "stop":
        raise ValueError("Incomplete transport")
    try:
        rows = json.loads(reply["text"], object_pairs_hook=_unique, parse_constant=_bad_number)
    except (ValueError, RecursionError):
        return {"status": "invalid JSON", "items": []}
    if not isinstance(rows, list) or len(rows) > 2:
        return {"status": "invalid array", "items": []}
    pieces = []
    for r in ranges:
        check(tree, root, r)
        pieces.append((r, tree.read(r.key, r.start, r.end)))
    items = [_find(row, pieces) for row in rows]
    for item in items:
        if "error" not in item:
            raw = tree.read(item["key"], item["start"], item["end"])
            if item["quote"].encode() != raw:
                raise ValueError("Original quote differs")
    return {"status": "suggestions" if rows else "empty", "items": items}
