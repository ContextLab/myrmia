"""Replay recorded answer and citation checks against the bundled novels."""

from benchmarks import study_gate
import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from examples.books import novels
from myrmia.documents import chapter_ranges
from .needles import CASES, MODES, location, positions, score


def _passages(chapters, records):
    for ref, (start, end) in records:
        if ref not in chapters:
            raise ValueError(f"Unknown chapter {ref}")
        name, heading, base, data = chapters[ref]
        if (
            type(start) is not int
            or type(end) is not int
            or not base <= start < end <= base + len(data)
            or end - start > 864
        ):
            raise ValueError(f"Invalid offset for {ref} at {start}")
        yield dict(file=name, chapter=heading, text=data[start - base : end - base].decode())


def _verify_trial(case, row, hits):
    mode, queries, rounds = row["mode"], row["queries"], row["rounds"]
    terms = re.findall('"([^"]+)"', case.question)
    if mode not in MODES or not isinstance(queries, list) or type(rounds) is not int:
        raise ValueError("Invalid mode, queries or rounds")
    if mode == "agent":
        # A failed lookup can stop before the follow-up. The original logs do not
        # store node and offset arguments, so agent hits need not contain the query.
        extra = rounds - len(queries)
        if (
            rounds < 1
            or len(queries) > len(terms)
            or not (extra == 1 or (extra == 0 and row["error"]))
        ):
            raise ValueError("Invalid agent call count")
        if len(hits) > 2 * len(queries):
            raise ValueError("Too many agent passages")
    elif rounds != 1:
        raise ValueError("Expected one call")
    elif mode == "digest":
        if queries or hits:
            raise ValueError("Digest cannot contain lookups")
    elif queries != terms:
        raise ValueError("Searches must match quoted terms in order")

    response = row.get("raw", row["response"])
    if mode in ("guided", "attached"):
        # The benchmark anchors are unique, but overlapping sections can
        # return the same anchor twice. Cite its chapter only once.
        refs = []
        i = 0
        for term in terms:
            start = i
            while i < len(hits) and term.casefold() in hits[i]["text"].casefold():
                i += 1
            if not 1 <= i - start <= 2:
                raise ValueError(f"Invalid passage count for {term}")
            chapters = {location(hit) for hit in hits[start:i]}
            refs.append(next(iter(chapters)) if len(chapters) == 1 else "?")
        if i != len(hits):
            raise ValueError("Unexpected search results")
        if mode == "attached" and not row["error"]:
            if "raw" not in row:
                raise ValueError("Missing answer before citation attachment")
            response += " | " + ", ".join(refs)
    if response != row["response"] or (row["error"] and response):
        raise ValueError("Response differs from recorded output and citations")


def replay(path):
    study_gate.legacy_entry("rescore_oz.replay")
    books = novels(full=True)
    chapters = {
        f"{int(name[:2])}.{heading.split()[1]}": (name, heading, offset, text.encode())
        for name, book in books.items()
        for heading, offset, text in chapter_ranges(book)
    }
    depths = {}
    groups = defaultdict(dict)
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        group = groups[row["model"], row["mode"]]
        n = row["case"]
        if type(n) is not int or n in group or not 1 <= n <= len(CASES):
            raise ValueError(f"Invalid case {n}")
        case = CASES[n - 1]
        if row.get("question", case.question) != case.question:
            raise ValueError(f"Question mismatch at case {n}")
        if "depth_pct" in row:
            if n not in depths:
                depths[n] = positions(books, case)
            if row["depth_pct"] != depths[n]:
                raise ValueError(f"Depth mismatch at case {n}")
        hits = list(_passages(chapters, row["passages"]))
        _verify_trial(case, row, hits)
        result = score(case, row["response"], hits)
        # The original release predates the optional mention diagnostic.
        if any(row.get(k) is not v for k, v in result.items() if k != "mentioned" or k in row):
            raise ValueError(
                f"Score mismatch at case {n} for {row['model']}, {row['mode']} {result}"
            )
        group[n] = dict(**result, calls=row["rounds"], error=bool(row["error"]))
    if not groups:
        raise ValueError("Empty sample")
    for key, group in groups.items():
        if len(group) != len(CASES):
            raise ValueError(f"Incomplete sample for {key}")
    return groups


def main():
    study_gate.legacy_entry("rescore_oz.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    for key, group in replay(parser.parse_args().path).items():
        print(
            *key,
            {k: sum(row[k] for row in group.values()) for k in group[1]},
            "cross-book",
            sum(group[i]["grounded"] for i in (15, 16)),
        )


if __name__ == "__main__":
    main()
