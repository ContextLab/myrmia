"""Score the second reader only after the entire model run and wire replay close."""

from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys
from check_second_reading import contains, coord, load, union
from fresh_scores import parse, votes
from myrmia.content_access import Range
from reopen_recording import closed, opened, require
from second_reading import surroundings

LIB = Path(__file__).resolve().parent


def hit(mark, locations, seen):
    """At least one previously unseen marked byte in the quotation itself."""
    i, a, b = mark
    visible = union(seen)
    return any(
        j == i and max(a, c) < min(b, d) and not contains((i, max(a, c), min(b, d)), visible)
        for j, c, d in locations
    )


def read_rows(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def score(root):
    closed(root)
    base = root.parent / "fresh"
    archive = root.parent / "reopen" / "audited"
    checked = load(base, archive)
    done = json.loads((root / "study" / "done.json").read_bytes())
    require(done["count"] == 499)
    tags = {tag for tag, _ in checked}
    require(set(done["results"]) == tags)
    marks = read_rows(LIB / "fresh-passages.csv")
    votes_by_tag = parse(read_rows(LIB / "fresh-votes.csv"))
    usage = defaultdict(Counter)
    with (root / "study/events.jsonl").open() as log:
        for line in log:
            event = json.loads(line)
            u = usage[event["run"]]
            u["count"] += 1
            u["inputs"] += event["reply"]["input_tokens"]
            u["outputs"] += event["reply"]["output_tokens"]
    require(set(usage) == tags)
    calls = []
    rows = []
    for tag in sorted(tags):
        family, m = tag.split("-")
        known = votes(votes_by_tag[family], False)
        info, batches = checked[tag, "all"]
        original = batches[0]
        checks = done["results"][tag]
        require(len(checks) == info["messages"])
        require(usage[tag]["count"] == len(checks) and usage[tag]["inputs"] == info["inputs"])
        selected = defaultdict(list)
        tally = Counter()
        for n, check in enumerate(checks, 1):
            tally[check["status"]] += 1
            for item in check["items"]:
                tally["proposals"] += 1
                if "error" in item:
                    tally["rejected"] += 1
                    tally[item["error"]] += 1
                else:
                    selected[coord(item)].append(n)
        with opened(base / "study" / (tag + ".db")) as tree:
            snapshot = json.loads((archive / (tag + ".json")).read_bytes())["root"]

            def ref(i, a, b):
                s = tree.source(snapshot, i - 1)
                return Range(i, s.key, a, b, s.kind, s.name[:96])

            extras = surroundings(tree, snapshot, [], [ref(*loc) for loc in selected])
        restored = original + [(r.ordinal, r.start, r.end) for r in extras]
        new = sum(not contains(k, union(original)) for k in selected)
        calls.append(
            dict(
                case=family,
                method=m,
                complete=int(m in known["complete"]),
                messages=len(checks),
                inputs=usage[tag]["inputs"],
                outputs=usage[tag]["outputs"],
                cut=tally["cutoff"],
                invalid=tally["invalid JSON"] + tally["invalid array"],
                empty=tally["empty"],
                proposals=tally["proposals"],
                rejected=tally["rejected"],
                shape=tally["shape"],
                invalid_text=tally["invalid text"],
                blank=tally["no words or change"],
                ambiguous=tally["ambiguous"],
                absent=tally["not found"],
                wrong_entry=tally["unknown entry"],
                unique=len(selected),
                new=new,
            )
        )
        for r in marks:
            if r["case"] != family or r["method"] != m:
                continue
            t = tuple(int(r[k]) for k in ("entry", "start", "end"))
            before = contains(t, original)
            require(before == (r["coverage"] == "full"))
            pages = sorted({n for q, ns in selected.items() if hit(t, [q], original) for n in ns})
            part = "part" + r["part"]
            joint = any(
                all(
                    contains(tuple(int(other[k]) for k in ("entry", "start", "end")), b)
                    for other in marks
                    if (other["case"], other["method"], other["part"]) == (family, m, r["part"])
                )
                for b in batches
            )
            rows.append(
                dict(
                    case=family,
                    method=m,
                    part=r["part"],
                    entry=t[0],
                    start=t[1],
                    end=t[2],
                    passed=int(m in known[part]),
                    before=int(before),
                    hit=int(bool(pages)),
                    intact=int(contains(t, restored)),
                    combined=int(contains(t, union(restored))),
                    joint=int(joint),
                    pages=" ".join(map(str, pages)),
                )
            )
    return calls, rows


def outcome(rows):
    parts = defaultdict(list)
    hits = defaultdict(set)
    for r in rows:
        parts[r["case"], r["method"], r["part"]].append(r)
        if r["hit"] and not r["before"] and (r["case"], r["part"]) in {("b3", "4"), ("c2", "3")}:
            hits[r["case"], r["part"], r["entry"], r["start"], r["end"]].add(r["method"])
    split = [v for v in parts.values() if not any(r["joint"] for r in v)]
    missing = [r for r in rows if not r["before"]]
    require(len(rows) == 190 and len(parts) == 98 and len(split) == 22 and len(missing) == 58)
    return dict(
        direct=sum(r["hit"] for r in missing),
        restored=sum(r["intact"] for r in missing),
        split_available=sum(all(r["intact"] for r in v) for v in split),
        paired=[key for key, s in hits.items() if s == {"B", "O"}],
    )


if __name__ == "__main__":
    calls, rows = score(Path(sys.argv[1]))
    summary = outcome(rows)
    dest = Path(sys.argv[2])
    dest.mkdir()
    for fname, items in [("calls", calls), ("marks", rows)]:
        with (dest / (fname + ".csv")).open("x", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(items[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(items)
    print(json.dumps(summary))
