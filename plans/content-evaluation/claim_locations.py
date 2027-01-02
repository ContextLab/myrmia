"""Retrospective check of quote locations on an already closed recording."""

import csv
import json
from pathlib import Path
import sys


def matches(shown, quote):
    """Find every occurrence, including repeats that overlap, inside individual excerpts."""
    if not quote.strip():
        return
    needle = quote.encode()
    for i, (ref, body) in enumerate(shown, 1):
        at = body.find(needle)
        while at >= 0:
            yield i, ref["ordinal"], ref["start"] + at, ref["start"] + at + len(needle)
            at = body.find(needle, at + 1)


def inspect(events, entries):
    pending = {}
    shown = {}
    for e in events:
        kind = e["action"]
        key = e.get("path")
        if kind == "ranges" and key.startswith("point "):
            shown[key] = [
                (r, entries[r["ordinal"] - 1][r["start"] : r["end"]]) for r in e["ranges"]
            ]
        if kind == "investigate" and "error" not in e:
            pending[key] = e
        if kind != "finding" or key not in pending:
            continue
        attempt = pending.pop(key)
        quotes = json.loads(attempt["reply"]["text"])["quotes"]
        for index, proposal in enumerate(quotes, 1):
            found = list(matches(shown[key], proposal["quote"]))
            unique = found[0] if len(found) == 1 else ("",) * 4
            pos, entry, start, end = unique
            named = proposal["entry"]
            yield dict(
                call=attempt["number"],
                run=e["run"],
                point=int(key.split()[1]),
                index=index,
                status=e["status"],
                named=named,
                matches=len(found),
                excerpt=pos,
                original=entry,
                start=start,
                end_exclusive=end,
            )


def run(folder):
    from itertools import groupby

    with (folder / "study/events.jsonl").open() as stream:
        for name, group in groupby(map(json.loads, stream), key=lambda e: e["run"]):
            tag, method = name.split("-")
            if method in "GR":
                case = json.loads((folder / "cases" / (tag + ".json")).read_bytes())
                entries = [s[2].encode() for s in case["sources"]] + [case["request"].encode()]
                yield from inspect(group, entries)


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    if (
        (folder / ".launch-lock").exists()
        or (folder / "standby/exitcode").read_text().strip() != "0"
        or not (folder / "standby/ended").exists()
    ):
        raise SystemExit("Wait for verified closure")
    import subprocess

    subprocess.run(
        [
            "shasum",
            "-a",
            "256",
            "-c",
            *(folder / (k + ".sha256") for k in ("cases", "replay", "untouched", "frozen")),
        ],
        check=True,
        cwd=Path(__file__).resolve().parents[2],
        stdout=subprocess.DEVNULL,
    )
    items = list(run(folder))
    if items:
        writer = csv.DictWriter(sys.stdout, fieldnames=items[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(items)
