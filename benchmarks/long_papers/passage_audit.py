"""Replay the selected writer and reviewer payloads without making model calls."""

import json
import re
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.field_return.report import rows
from myrmia import documents
from myrmia import passage_links as links

from . import role_inputs as sources


def expected(paper, notes):
    """Independent check of the frozen single-file input layout in these studies."""
    lines = paper.splitlines()
    tags = [text.split(" ", 1)[0] if re.match(r"^\[E[0-9]+\] ", text) else None for text in lines]
    counts = Counter(tags)
    missing = []
    drops = []
    inline_bytes = 0
    retained = []
    size = 3200
    labeled = nonliteral = 0
    for line in notes.splitlines():
        locator, text = line.split(" ", 1)
        file, num = locator.split(":")
        n = int(num)
        assert file == "paper.txt" and 0 < n <= len(lines)
        nonliteral += text not in lines[n - 1]
        tag = tags[n - 1]
        if tag:
            labeled += 1
            assert counts[tag] == 1
            if tag not in text:
                assert text in lines[n - 1]
                missing.append((locator, tag))
                line = f"{locator} {tag} … {text}"
        used = len(line.encode()) + 1
        inline_bytes += used
        if size >= used:
            size -= used
            retained.append(line)
        else:
            drops.append(locator)
    return {
        "passages": len(notes.splitlines()),
        "labeled": labeled,
        "nonliteral": nonliteral,
        "missing": len(missing),
        "inline_required": inline_bytes - 1,
        "inline_retained": len("\n".join(retained).encode()),
        "inline_drops": len(drops),
    }, missing


def replay(key, case, item):
    task = item["task"]
    paper = item["packet"]["paper"]
    notes = task["source_notes"]
    assert paper == case["source"]["inputs"]["paper.txt"]
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "paper.txt"
        path.write_bytes(paper.encode())
        assert documents.excerpts([path], task["goal"], 3200) == notes
    measures, missing = expected(paper, notes)
    lines = paper.splitlines()
    # The prototype abstains on potential table rows, including math with bars.
    wanted = {
        name: tag
        for name, tag in missing
        if not set("|\t").intersection(lines[int(name.split(":")[1]) - 1])
    }
    extra = links.block(task, {"paper.txt": paper})
    assert extra.startswith(links.HEADER)
    actual = [
        tuple(line.split(" → ")) for line in extra.removeprefix(links.HEADER).strip().splitlines()
    ]
    assert actual == list(wanted.items())
    assert len(extra.encode()) <= 512
    if key == "5-A" and item.get("history"):
        assert wanted["paper.txt:185"] == "[E78]"
    data = case["data"]
    sends = rows(data["trace"]["events"], "send")
    [index] = [i for i, s in enumerate(sends, 1) if s["payload"] == item["requests"]["C"]]
    if item.get("history"):
        assert item["history"]["call"] == index
    selected = sends[index - 1]["role"]
    assert selected["kind"] == "verify" and selected["task"] == task["id"]
    review = selected["attempt"]
    totals = Counter()
    sizes = []
    for send in sends:
        role = send["role"]
        if role.get("attempt") not in (review, review.removesuffix("-review")):
            continue
        payload = send["payload"]
        before = json.dumps(payload)
        new = links.fit(payload, (documents.evidence(task), extra), task["context_window"])[0]
        assert new != payload and json.dumps(payload) == before
        assert len(new["messages"]) == len(payload["messages"])
        assert dict(new, messages=payload["messages"]) == payload
        assert new["messages"][1:] == payload["messages"][1:]
        first = new["messages"][0]
        text = first["content"]
        assert text.count(notes + extra) == 1 and text.count(extra) == 1
        assert dict(first, content=text.replace(extra, "")) == payload["messages"][0]
        assert (
            links._request_bytes(new["messages"], new) + 144 + new["max_tokens"]
            <= task["context_window"]
        )
        label = "reviewer" if role["kind"] == "verify" else "writer"
        before_size = links._request_bytes(payload["messages"], payload)
        after_size = links._request_bytes(new["messages"], new)
        assert after_size - before_size == len(extra.encode())
        sizes.append(
            {"role": label, "before": before_size, "after": after_size, "output": new["max_tokens"]}
        )
        totals[label + "_sends"] += 1
        totals[label + "_bytes"] += len(extra.encode())
    assert totals["writer_sends"] and totals["reviewer_sends"]
    return (
        dict(
            measures,
            **totals,
            requests=sizes,
            map_bytes=len(extra.encode()),
            entries=len(actual),
            restored=sum(pair in actual for pair in missing),
            source=sources.digest(paper),
            capture=item["capture"],
            mapping=sources.digest(extra),
        ),
        set(missing),
        set(actual),
    )


def group(keys, cases, inputs):
    unique = {}
    result = {}
    lines = set()
    passages = set()
    restored_lines = set()
    for key in keys:
        row, locators, mapped = replay(key, cases[key], inputs[key])
        result[key] = row
        unique[(row["source"], inputs[key]["task"]["source_notes"])] = row
        lines.update((row["source"], line) for line, _ in locators)
        restored_lines.update((row["source"], line) for line, _ in mapped)
        passages.update(
            (row["source"], entry) for entry in inputs[key]["task"]["source_notes"].splitlines()
        )

    def totals(records):
        total = Counter()
        for record in records:
            total.update({k: v for k, v in record.items() if type(v) is int})
        return dict(total)

    return {
        "cases": result,
        "totals": totals(result.values()),
        "distinct_files": len({row["source"] for row in result.values()}),
        "distinct_contexts": len(unique),
        "distinct_missing_lines": len(lines),
        "distinct_lines": len({(source, entry.split(" ", 1)[0]) for source, entry in passages}),
        "distinct_restored_lines": len(restored_lines),
        "distinct_passages": len(passages),
        "distinct_missing": totals(unique.values())["missing"],
        "distinct_restored": totals(unique.values())["restored"],
    }


def report():
    latest = sources.cases()
    return {
        "development": group(sources.ORIGINALS, sources.format_reader.records(), latest),
        "retrospective": group(
            sources.review_inputs.ORIGINALS,
            sources.review_inputs.followup.observations(),
            sources.review_inputs.cases(),
        ),
    }


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    print(json.dumps(report(), indent=2, sort_keys=True))
