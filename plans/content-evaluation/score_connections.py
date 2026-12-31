"""Separate post-construction check of the development authors' original source anchors."""

from collections import Counter
import csv
from itertools import combinations
import json
from pathlib import Path
import sys

from findings import recordings, MODEL
from myrmia.content_reader import ollama_tokenizer


def strings(item, path=""):
    if isinstance(item, dict):
        for k, part in item.items():
            if k in ("quote", "quotes"):
                for n, q in enumerate(part if isinstance(part, list) else [part]):
                    assert isinstance(q, str) and q
                    yield f"{path}/{k}/{n}", q, item.get("location", "")
            else:
                yield from strings(part, f"{path}/{k}")
    elif isinstance(item, list):
        if len(item) == 2 and type(item[0]) is int and isinstance(item[1], str):
            yield path, item[1], ""
        else:
            for n, row in enumerate(item):
                yield from strings(row, f"{path}/{n}")


def targets(reference, entries):
    for path, quote, location in strings(reference["source_anchors"]):
        hits = []
        for i, (_, name, text) in enumerate(entries, 1):
            raw = text.encode()
            needle = quote.encode()
            start = raw.find(needle)
            while start != -1:
                hits.append(
                    dict(
                        ordinal=i,
                        start=start,
                        end=start + len(needle),
                        name=name,
                        line=raw[:start].count(b"\n") + 1,
                    )
                )
                start = raw.find(needle, start + 1)
        if len(hits) > 1:
            # The author's file and lines disambiguate identical implementation text.
            assert location == "genericpath.py:81-95" and len(hits) == 2
            (target,) = [h for h in hits if h["name"] == "genericpath.py" and 81 <= h["line"] <= 95]
        else:
            (target,) = hits
        yield dict(path=path, hits=hits, target=target)


def overlaps(target, spans):
    for r in spans:
        if r["ordinal"] == target["ordinal"]:
            start = max(target["start"], r["start"])
            end = min(target["end"], r["end"])
            if start < end:
                yield set(range(start, end))


def score_one(root, case, events, item, count):
    tag = case["id"]
    previous = root / "findings"
    detail = json.loads((previous / "details" / (tag + ".json")).read_bytes())
    inputs = json.loads((previous / "inputs" / (tag + ".json")).read_bytes())["prompts"]
    original = next(e for e in events if e.get("path") == "answer" and e["action"] == "ranges")
    assert inputs["D"] == next(e["prompt"] for e in events if e["action"] == "work")
    assert item["cap"] == count(inputs["X"])
    views = dict(
        O=original["ranges"],
        I=detail["ranges"]["I"],
        X=detail["ranges"]["X"],
        Q=item["Q"],
        L=item["L"]["ranges"],
        R=item["R"]["ranges"],
    )
    slices = next((e["slices"] for e in events if e["action"] == "task"), [])
    sizes = {m: count(inputs[k]) for m, k in [("O", "D"), ("X", "X"), ("I", "I")]}
    sizes.update({m: item[m]["tokens"] for m in "LR"})
    if tag.startswith("p"):
        return dict(rows=[], tokens=sizes)
    entries = case["sources"] + [["prompt", "User", case["request"]]]
    key = json.loads((root / "revision" / "keys" / (tag + ".json")).read_bytes())
    rows = list(targets(key["reference"], entries))
    for row in rows:
        target = row["target"]
        status = {}
        old = set()
        for k, spans in views.items():
            delivered = spans if k == "Q" or not spans else spans + slices
            coverage = list(overlaps(target, delivered))
            status[k] = (
                "full"
                if any(len(x) == target["end"] - target["start"] for x in coverage)
                else "partial"
                if coverage
                else "missing"
            )
            if k in "OXR":
                old.update(*coverage)
        new = status["L"] == "full" and all(status[k] != "full" for k in "OXR")
        linked = []
        if new:
            for link in item["links"]:
                if any(block - old for block in overlaps(target, [link["source"]])):
                    linked.append(link)
        row.update(
            status=status,
            new=new,
            witness=bool(linked),
            other=any(x["other_entry"] for x in linked),
        )
    return dict(rows=rows, tokens=sizes)


def main(root, archive, dest):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    count = ollama_tokenizer(MODEL)
    result = {}
    header = ["study", "case", "limit", "R_min", "L_min", "links", "elsewhere"]
    header += [k + "_tokens" for k in "OIXRL"]
    header += [k + "_" + s for k in "OQIXRL" for s in ["full", "partial", "missing"]]
    header += ["new", "directly_linked", "cross_entry"]
    out = csv.DictWriter(sys.stdout, fieldnames=header, lineterminator="\n")
    out.writeheader()
    for family, c, events in recordings(root):
        tag = c["id"]
        item = json.loads((archive / (family + "-" + tag + ".json")).read_bytes())
        assert (item["case"], item["study"]) == (tag, family)
        row = dict(
            study=family,
            case=tag,
            limit=item["cap"],
            R_min=item["R"]["minimum"],
            L_min=item["L"]["minimum"],
            links=len(item["links"]),
            elsewhere=sum(x["other_entry"] for x in item["links"]),
        )
        if family == "revision":
            data = score_one(root, c, events, item, count)
            row.update({m + "_tokens": n for m, n in data["tokens"].items()})
            if not data["rows"]:
                out.writerow(row)
                continue
            result[tag] = data
            for k in "OQIXRL":
                freq = Counter(q["status"][k] for q in data["rows"])
                row.update({k + "_" + s: freq[s] for s in ["full", "partial", "missing"]})
            for label, field in [
                ("new", "new"),
                ("directly_linked", "witness"),
                ("cross_entry", "other"),
            ]:
                row[label] = sum(r[field] for r in data["rows"])
        out.writerow(row)
    assert len(result) == 9 and sum(len(d["rows"]) for d in result.values()) == 112
    assert sum(len(r["hits"]) for d in result.values() for r in d["rows"]) == 114
    full = {
        k: {t + r["path"] for t, d in result.items() for r in d["rows"] if r["status"][k] == "full"}
        for k in "OQIXRL"
    }
    differences = {
        a + " vs " + b: dict(gains=sorted(full[a] - full[b]), losses=sorted(full[b] - full[a]))
        for b, a in combinations(full, 2)
    }
    with dest.open("x") as file:
        json.dump(dict(cases=result, paired=differences), file, indent=2)


if __name__ == "__main__":
    main(*(Path(arg) for arg in sys.argv[1:]))
