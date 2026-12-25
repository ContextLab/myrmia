"""Prepare public requests, then score completed QASPER training runs offline."""

import json
from pathlib import Path
import sys

from benchmarks import short_papers as short
from benchmarks.spending import qasper
from examples.content.audit import require
from examples.content.record import read_events
from examples.content.relationships import MODEL, tokenizer

DATA = Path(".benchmarks/spending")


def select(train, count):
    reserved = {row["paper"] for row, _ in short.assignment(train)}
    papers = []
    for pid in sorted(train, key=qasper.rank)[12:]:
        if pid in reserved:
            continue
        paper = train[pid]
        item = min(paper["qas"], key=lambda q: qasper.rank(q["question_id"]))
        packet = qasper.render(paper, item["question"])
        if not 16000 <= len(packet.text.encode()) <= 45000:
            continue
        request = short.request(packet)
        size = count(request)
        if 4600 <= size <= 9000:
            case = dict(id=f"paper{len(papers) + 1:02d}", request=request, sources=[], window=4096)
            ids = dict(paper=pid, question=item["question_id"], tokens=size)
            papers.append((case, ids, packet))
            if len(papers) == 10:
                return papers
    raise ValueError("Too few papers")


def prepare(folder):
    train = json.loads(short.verified(DATA / qasper.TRAIN))
    papers = select(train, tokenizer(MODEL))
    folder.mkdir()
    (folder / "inputs.json").write_text(json.dumps([case for case, _, _ in papers]))
    (folder / "ids.json").write_text(json.dumps([ids for _, ids, _ in papers], indent=2))


def delivered(packet, gold, intervals):
    """Count each annotated paragraph once. Repeated text may have several addresses."""
    source = short.request(packet).encode()
    positions = {text: [] for text in gold}
    cursor = len((packet.prompt + "\n\n").encode())
    for key, text in packet.references.items():
        raw = f"[{key}] {text}".encode()
        start = source.index(raw, cursor)
        cursor = start + len(raw)
        if text in positions:
            positions[text].append((key, start, cursor))
    return [
        dict(
            text=text,
            ids=[key for key, _, _ in positions[text]],
            seen=any(lo <= a and b <= hi for _, a, b in positions[text] for lo, hi in intervals),
        )
        for text in sorted(positions)
    ]


def score(folder):
    from benchmarks.short_grade import evaluator
    from examples.content.audit_relationships import audit

    done = json.loads((folder / "finished.json").read_text())
    native = evaluator(DATA)
    train = json.loads(short.verified(DATA / qasper.TRAIN))
    papers = select(train, tokenizer(MODEL))
    require(done["cases"] == len(papers), "Unfinished batch")
    for name, expected in (
        ("inputs", [c for c, _, _ in papers]),
        ("ids", [i for _, i, _ in papers]),
    ):
        require(
            json.loads((folder / (name + ".json")).read_text()) == expected, "Assignment changed"
        )
    target = folder / "recordings"
    rows = []
    for case, ids, packet in papers:
        paper = train[ids["paper"]]
        refs = native.get_answers_and_evidence({ids["paper"]: paper}, False)[ids["question"]]
        gold = {text for ref in refs for text in ref["evidence"]}
        row = dict(
            id=case["id"],
            ids=ids,
            title=paper["title"],
            prompt=packet.prompt,
            references=[r["answer"] for r in refs],
        )
        for mode in ("relate", "single"):
            name = mode + "-" + case["id"]
            check = audit(target, name, case)
            require(
                check["finished"] == ([case["id"], mode] not in done["failures"]), "Status changed"
            )
            events = read_events(target / (name + ".jsonl"))
            calls = [e["reply"] for e in events if "reply" in e]
            answer = next((e["text"] for e in events if e["action"] == "result"), None)
            intervals = []
            if check["finished"]:
                if mode == "single":
                    intervals = [(0, len(case["request"].encode()))]
                else:
                    for e in events:
                        if e["action"] == "task":
                            intervals.extend((r["start"], r["end"]) for r in e["slices"])
                        if e["action"] == "ranges" and e["path"] == "answer":
                            intervals.extend((r["start"], r["end"]) for r in e["ranges"])
            else:
                answer = None
            row[mode] = dict(
                **short.scores(native, packet, ids, paper, answer),
                answer=answer,
                delivery=delivered(packet, gold, intervals),
                audit=check,
                calls=len(calls),
                max_input=max((c["input_tokens"] for c in calls), default=0),
                tokens=sum(c["input_tokens"] + c["output_tokens"] for c in calls),
                recording=short.hashed(json.dumps(events, sort_keys=True)),
            )
        rows.append(row)
    (folder / "scores.json").write_text(json.dumps(rows, indent=2))


if __name__ == "__main__":
    {"prepare": prepare, "score": score}[sys.argv[1]](Path(sys.argv[2]))
