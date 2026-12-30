"""Audit the ordinary reader's evidence retrospectively. Requires closed local recordings."""

from collections import Counter
import csv
from dataclasses import asdict, replace
from itertools import groupby
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from examples.content.record import MODEL, read_events
from myrmia import ContentTree
from myrmia.content_access import Range
from myrmia.content_findings import ContentFindings
from myrmia.content_navigator import reading_frame
from myrmia.content_work import Job


def recordings(root):
    for family in ("parity", "revision"):
        folder = root / family
        if family == "parity":
            runs = {
                f.stem.removeprefix("relate-"): read_events(f)
                for f in sorted((folder / "study").glob("relate-*.jsonl"))
            }
            assert len(runs) == 32
        else:
            events = read_events(folder / "study" / "events.jsonl")
            runs = {}
            for name, entries in groupby(events, lambda e: e["run"]):
                if name.endswith("-O"):
                    tag = name[:-2]
                    assert tag not in runs
                    runs[tag] = list(entries)
            assert len(runs) == 12
        for tag, events in runs.items():
            case = json.loads((folder / "cases" / (tag + ".json")).read_bytes())
            assert tag == case["id"]
            yield family, case, events


def restore(folder, case, events):
    """Rebuild on disk from case files. Do not open any archived database."""
    entries = case["sources"] + [["prompt", "User", case["request"]]]
    results = [e["text"] for e in events if e["action"] == "result"]
    if results:
        (result,) = results
        entries.append(["response", MODEL, result])
    else:
        assert events[-1]["action"] == "failure"
    history, notes = folder / "history.db", folder / "notes.db"
    with ContentTree(history, page_bytes=3000) as tree, ContentTree(notes) as notebook:
        assert tree.root is notebook.root is None
        observer = ContentFindings(tree, notebook)
        for e in events:
            if e["action"] == "append":
                i = tree.node(tree.root).count if tree.root else 0
                kind, name, text = entries[i]
                assert e["before"] == tree.root
                root = tree.append(kind, name, text)
                src = tree.source(root, i)
                assert root == e["root"] and src.key == e["key"]
                assert (e["kind"], e["name"], e["size"]) == (kind, name, len(text.encode()))
                assert tree.read(src.key) == text.encode()
            observer(e)
        assert tree.node(tree.root).count == len(entries)
        return history, notes, notebook.root


def original(entries, r):
    assert 1 <= r.ordinal <= len(entries)
    kind, name, text = entries[r.ordinal - 1]
    assert (r.kind, r.name) == (kind, name[:96])
    raw = text.encode()
    assert 0 <= r.start < r.end <= len(raw)
    return raw[r.start : r.end].decode()


def locate(entries, finding):
    """Independent word search in each slice of the original case, in worker order."""
    words = re.findall(r"\w+", finding.quote)
    if not 0 < len(words) <= 60:
        return ()
    pattern = re.compile(r"\b" + r"\W+".join(map(re.escape, words)) + r"\b", re.I)
    found = {}
    for r in finding.group:
        text = original(entries, r)
        for hit in pattern.finditer(text):
            lo, hi = (r.start + len(text[:pos].encode()) for pos in hit.span())
            found[replace(r, start=lo, end=hi)] = hit[0]
    return tuple(found.items())


def writer(job, entries, refs):
    prefix = job.prompt(
        "The request and ordered excerpts from original inputs. Some text was omitted. "
        "Bracketed labels identify each entry and its original byte offsets."
    )
    suffix = (
        "\n\nEnd of excerpts. Complete the request below. Check each link against the "
        "original wording. For changes, compare the conditions before and after. "
        "Distinguish what is stated from inference. Avoid unsupported extras. "
        "Give only what the user asked for, concisely.\n" + job.goal
    )
    return prefix + "".join(r.label() + original(entries, r) for r in refs) + suffix


def check_message(event, prompt):
    assert event["prompt"] == prompt
    assert event["reply"]["request"]["messages"] == [{"role": "user", "content": prompt}]


def observations(events, job, entries):
    """Derive expected observations from replies independently of anchor events."""
    first, last = reading_frame("\n".join((job.goal, job.assignment, job.deliverable, job.check)))
    group = path = None
    for e in events:
        if e["action"] == "ranges":
            group = tuple(Range(**r) for r in e["ranges"])
            path = e["path"]
        if e["action"] != "gather":
            continue
        assert path == e["path"] and path.startswith("read ")
        block = "".join(r.label() + original(entries, r) for r in group)
        check_message(e, first + block + last)
        if "error" in e:
            assert e["reply"]["finish"] == "length"
            continue
        assert e["reply"]["finish"] == "stop"
        rows = json.loads(e["reply"]["text"])
        assert isinstance(rows, list) and len(rows) <= 12
        for row in rows:
            yield path, group, row["quote"], row["relation"], row["strength"]


def audit(folder, family, case, events):
    history, notes, fixed = restore(folder, case, events)
    entries = case["sources"] + [["prompt", "User", case["request"]]]
    actions = Counter(e["action"] for e in events)
    (answer,) = [e for e in events if e["action"] == "ranges" and e["path"] == "answer"]
    refs = [Range(**r) for r in answer["ranges"]]
    tasks = [e["text"] for e in events if e["action"] == "task"]
    (goal,) = tasks or [case["request"]]
    expected = writer(Job(goal), entries, refs)
    work = [e for e in events if e["action"] == "work"]
    assert work and answer["reminded"]
    for e in work:
        assert e["key"] == answer["key"]
        check_message(e, expected)
    assert all(e.get("error") for e in work[:-1])
    counts = Counter(
        appends=actions["append"],
        groups=actions["ranges"] - 1,
        reads=actions["gather"],
        writes=actions["work"],
        suggestions=actions["anchor"],
        excerpts=len(refs),
    )
    with ContentTree(history) as tree, ContentTree(notes) as notebook:
        observer = ContentFindings(tree, notebook)
        request = tree.snapshot(len(entries))
        snapshot = tree.snapshot(len(entries) if tasks else len(entries) - 1)
        assert answer["key"] == snapshot
        for r in refs:
            assert tree.source(snapshot, r.ordinal - 1).key == r.key
        assert notebook.root == fixed and notebook.node(fixed).count == counts["suggestions"]
        anchors = [e for e in events if e["action"] == "anchor"]
        for e, proposed, (position, f, texts) in zip(
            anchors,
            observations(events, Job(goal), entries),
            observer.for_request(fixed, request),
            strict=True,
        ):
            assert f.snapshot == snapshot and f.request == request
            assert proposed == (f.path, f.group, f.quote, f.relation, f.strength)
            assert (f, texts) == observer.open(notebook.snapshot(position), position)
            assert (f.path, f.quote, f.relation, f.strength) == tuple(
                e[k] for k in ("path", "quote", "relation", "strength")
            )
            assert locate(entries, f) == tuple(zip(f.matches, texts, strict=True))
            if not f.matches:
                counts["unlocated"] += 1
                continue
            counts["single" if len(f.matches) == 1 else "multiple"] += 1
            counts["suppressed"] += f.suppressed
            assert f.suppressed or e["matches"] == [asdict(r) for r in f.matches]
            hits = sum(
                any(
                    (r.ordinal, r.key) == (m.ordinal, m.key)
                    and r.start <= m.start
                    and m.end <= r.end
                    for r in refs
                )
                for m in f.matches
            )
            counts["visible"] += hits > 0
            counts["partial"] += 0 < hits < len(f.matches)
            counts["direct"] += f.strength == "direct"
            counts["direct_visible"] += f.strength == "direct" and hits > 0
    keys = "appends groups reads writes excerpts suggestions single multiple unlocated suppressed visible partial direct direct_visible"
    return dict(study=family, case=case["id"], **{k: counts[k] for k in keys.split()})


def main(root):
    if not __debug__:
        raise RuntimeError("Enable assertions for this audit")
    rows = []
    for family, case, events in recordings(root):
        with TemporaryDirectory() as tmp:
            rows.append(audit(Path(tmp), family, case, events))
    out = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    out.writeheader()
    out.writerows(rows)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
