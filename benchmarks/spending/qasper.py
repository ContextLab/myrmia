"""QASPER v0.3 development transport. Never send the evaluator's copy to a model."""

import hashlib
import json
from pathlib import Path
from dataclasses import dataclass

TRAIN = "qasper-train-v0.3.json"
DEV = "qasper-dev-v0.3.json"
CONTRACT = (
    'Return one JSON object with "answer" (a string, or "Unanswerable") and '
    '"evidence" (an array of supporting IDs from the paper, empty if none).'
)


def rank(identifier):
    return hashlib.sha256(f"myrmia-pilot-v1/qasper/{identifier}".encode()).digest()


def pilot(directory):
    root = Path(directory)
    train, dev = (json.loads((root / name).read_bytes()) for name in (TRAIN, DEV))
    for data, papers, questions in ((train, 888, 2593), (dev, 281, 1005)):
        if len(data) != papers or sum(len(v["qas"]) for v in data.values()) != questions:
            raise ValueError("Unexpected split counts")
    if train.keys() & dev.keys():
        raise ValueError("Overlapping paper IDs")
    for paper_id in sorted(train, key=rank)[:12]:
        paper = train[paper_id]
        item = min(paper["qas"], key=lambda q: rank(q["question_id"]))
        yield paper_id, item["question_id"], render(paper, item["question"])


@dataclass
class Packet:
    prompt: str
    text: str
    references: dict
    figures: set


def render(paper, question):
    """Number only public input. Keep repeated passages and their separate addresses."""
    refs, figures, rows = {}, set(), [paper["title"]]

    def add(text, *, figure=False):
        key = f"E{len(refs) + 1}"
        if figure:
            figures.add(key)
            text = "FLOAT SELECTED: " + text
        refs[key] = text
        rows.append(f"[{key}] {text}")

    if paper["abstract"]:
        add(paper["abstract"])
    for section in paper["full_text"]:
        rows.append(section["section_name"] or "")
        for paragraph in section["paragraphs"]:
            add(paragraph)
    for entry in paper["figures_and_tables"]:
        add(entry["caption"], figure=True)
    return Packet(question + "\n\n" + CONTRACT, "\n\n".join(rows), refs, figures)


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Repeated field")
    return data


def prediction(packet, question_id, raw, *, text_only=False):
    """Return None to omit a malformed submission from the native prediction file."""
    if not isinstance(raw, str):
        return None
    try:
        data = json.loads(raw, object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or set(data) != {"answer", "evidence"}:
        return None
    answer, ids = data["answer"], data["evidence"]
    if not isinstance(answer, str) or not answer.strip() or not isinstance(ids, list):
        return None
    if not all(isinstance(k, str) for k in ids):
        return None
    evidence = []
    for i, key in enumerate(ids):
        if text_only and key in packet.figures:
            continue
        evidence.append(packet.references.get(key, f"\x00INVALID-{i}"))
    return dict(question_id=question_id, predicted_answer=answer, predicted_evidence=evidence)
