"""How often do ordinary conversation readers use all six observation slots?"""

import csv
import json
from pathlib import Path
import sys

from findings import recordings


def coverage(family, c, events):
    sources = c["sources"]
    entries = set(range(1, len(sources) + 1))
    users = {i for i, (role, _, _) in enumerate(sources, 1) if role == "prompt"}
    groups = {}
    completed = {}
    matched = set()
    writer = set()
    for event in events:
        action = event["action"]
        path = event.get("path", "")
        if action == "ranges":
            ordinals = {r["ordinal"] for r in event["ranges"]}
            if path == "answer":
                writer |= ordinals
            else:
                assert path.startswith("read ") and path not in groups
                groups[path] = ordinals
        elif action == "gather" and "error" not in event:
            assert path in groups and path not in completed
            schema = event["reply"]["request"]["format"]
            assert schema["maxItems"] == 6
            completed[path] = len(json.loads(event["reply"]["text"]))
        elif action == "anchor":
            matched.update(r["ordinal"] for r in event["matches"])
    assert set(completed) == set(groups) and set.union(*groups.values()) == entries
    assert writer <= entries and matched <= entries and max(completed.values()) <= 6
    return dict(
        study=family,
        case=c["id"],
        groups=len(groups),
        over_six=sum(len(g) > 6 for g in groups.values()),
        at_limit=sum(n == 6 for n in completed.values()),
        entries=len(entries),
        matched=len(matched),
        user_entries=len(users),
        users_without_match=len(users - matched),
        writer_entries=len(writer),
        writer_only=len(writer - matched),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    rows = [
        coverage(f, c, es) for f, c, es in recordings(Path(sys.argv[1])) if c["id"].startswith("h")
    ]
    out = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
