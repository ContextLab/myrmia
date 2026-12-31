"""Build experimental writer views from pre-answer records only. No reference data."""

from dataclasses import asdict
import json
from pathlib import Path
import sys

from findings import MODEL, recordings
from handoff import framing, expand
from myrmia import ContentTree
from myrmia.content_access import Range
from myrmia.content_connections import connections
from myrmia.content_findings import ContentFindings
from myrmia.content_reader import ollama_tokenizer
from myrmia.content_window import _join
from myrmia.content_work import Job


def packed(tree, job, spans, limit, count, expand_all):
    before, after = framing(job)
    best = (-1, -1)
    selected = []
    for radius in range(0, 2817 if expand_all else 1, 16):
        ranges = _join([expand(tree, r, radius) for r in spans])
        prompt = (
            before
            + "".join(r.label() + tree.read(r.key, r.start, r.end).decode() for r in ranges)
            + after
        )
        tokens = count(prompt)
        if radius == 0:
            minimum = tokens
            if tokens > limit:
                break
        if tokens <= limit and (tokens, radius) > best:
            best = (tokens, radius)
            selected = ranges
    return dict(minimum=minimum, tokens=best[0], radius=best[1], ranges=list(map(asdict, selected)))


def build(root, family, case, prefix, count):
    tag = case["id"]
    recent = family == "revision"
    cap = 2816
    if recent:
        views = json.loads((root / "findings" / "inputs" / (tag + ".json")).read_bytes())["prompts"]
        cap = count(views["X"])
    with ContentTree(":memory:", page_bytes=3000) as tree, ContentTree(":memory:") as notebook:
        observer = ContentFindings(tree, notebook)
        sources = iter(case["sources"] + [["prompt", "User", case["request"]]])
        job = Job(case["request"])
        for e in prefix:
            if e["action"] == "append":
                assert tree.append(*next(sources)) == e["root"]
            if e["action"] == "task":
                job = Job(e["text"])
            observer(e)
        assert next(sources, None) is None
        matches = []
        links = []
        other = 0
        for n, f, _ in observer.for_request(notebook.root, tree.root):
            matches.extend(f.matches)
            other += bool(
                f.matches and {r.ordinal for r in f.group} - {r.ordinal for r in f.matches}
            )
            links.extend(dict(position=n, **asdict(c)) for c in connections(tree, f))
        assert matches
        core = _join(matches)
        linked = _join(core + [Range(**link["source"]) for link in links])
        control = packed(tree, job, core, cap, count, recent)
        added = packed(tree, job, linked, cap, count, recent) if linked != core else control
        if not links:
            assert control == added
        for view in control, added:
            if view["tokens"] != -1:
                assert all(
                    any(
                        b["ordinal"] == m.ordinal
                        and b["key"] == m.key
                        and b["start"] <= m.start
                        and m.end <= b["end"]
                        for b in view["ranges"]
                    )
                    for m in (linked if view is added else core)
                )
        return dict(
            study=family,
            case=tag,
            cap=cap,
            Q=list(map(asdict, core)),
            R=control,
            L=added,
            links=links,
            other_opportunities=other,
        )


def main(root, dest):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    count = ollama_tokenizer(MODEL)
    dest.mkdir()
    for family, case, events in recordings(root):
        stop = next(i for i, e in enumerate(events) if e["action"] == "work")
        item = build(root, family, case, events[:stop], count)
        with (dest / (family + "-" + case["id"] + ".json")).open("x") as out:
            json.dump(item, out)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
