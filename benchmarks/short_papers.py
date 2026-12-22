"""Disjoint training diagnostic on short QASPER papers. No validation access."""

from hashlib import sha256
import json
from pathlib import Path
from random import Random
from statistics import mean

from .spending import qasper

MANIFEST = Path("plans/allocation/spending/papers.json")
N = 12
LIMIT = 15500
DIRECT = "direct"
CLIENT = "client"


def hashed(value):
    return sha256(value.encode()).hexdigest()


def verified(path):
    known = json.loads(MANIFEST.read_bytes())["hashes"]
    if path.name not in (qasper.TRAIN, "evaluator.py"):
        raise ValueError("Expected training file or evaluator")
    data = path.read_bytes()
    if sha256(data).hexdigest() != known[path.name]:
        raise ValueError("Wrong benchmark bytes")
    return data


def request(packet):
    return packet.prompt + "\n\n" + packet.text


def assignment(train):
    """Choose on public text and IDs alone. Keep annotations outside the study."""
    reserved = [row["paper"] for row in json.loads(MANIFEST.read_bytes())["sample"]]
    ordered = sorted(train, key=qasper.rank)
    if (len(train), sum(len(v["qas"]) for v in train.values())) != (888, 2593) or ordered[
        :N
    ] != reserved:
        raise ValueError("Unexpected training assignment")
    lengths, selected = [], []
    order = [CLIENT, DIRECT] * (N // 2)
    Random(37).shuffle(order)
    for pid in ordered[N:]:
        paper = train[pid]
        question = min(paper["qas"], key=lambda q: qasper.rank(q["question_id"]))
        packet = qasper.render(paper, question["question"])
        text = request(packet)
        lengths.append(len(text))
        if len(selected) == N or len(text) > LIMIT:
            continue
        first = order[len(selected)]
        row = dict(
            paper=pid,
            question=question["question_id"],
            title_present=bool(paper["title"]),
            abstract_present=bool(paper["abstract"]),
            sections=len(paper["full_text"]),
            paragraphs=sum(len(s["paragraphs"]) for s in paper["full_text"]),
            captions=len(packet.figures),
            addresses=len(packet.references),
            characters=len(text),
            bytes=len(text.encode()),
            request=hashed(text),
            rendered=hashed(packet.text),
            references=hashed(json.dumps(packet.references, sort_keys=True)),
            order=[first, DIRECT if first == CLIENT else CLIENT],
        )
        selected.append((row, packet))
    if [sum(n <= limit for n in lengths) for limit in (12000, LIMIT, 16000)] != [
        55,
        144,
        157,
    ] or len(selected) != N:
        raise ValueError("Length population changed")
    return selected


def scores(native, packet, question, paper, raw):
    """Pass unchanged predictions to the pinned evaluator for both views."""
    cid = question["question"]
    out = {}
    for mode in [True, False]:
        refs = native.get_answers_and_evidence({question["paper"]: paper}, mode)[cid]
        parsed = qasper.prediction(packet, cid, raw, text_only=mode)
        predictions = (
            {}
            if parsed is None
            else {
                cid: dict(answer=parsed["predicted_answer"], evidence=parsed["predicted_evidence"])
            }
        )
        result = native.evaluate({cid: refs}, predictions)
        out["text" if mode else "full"] = dict(
            answer=result["Answer F1"],
            evidence=result["Evidence F1"],
            missing=result["Missing predictions"],
        )
        if not mode:
            gold = {e for r in refs for e in r["evidence"]}
            out.update(
                unanswerable=any(r["type"] == "none" for r in refs),
                media=any("FLOAT SELECTED" in e for e in gold),
                unmapped=len(gold - set(packet.references.values())),
                malformed=raw is not None and parsed is None,
            )
    return out


def paired(values):
    """Each observation is a within-paper difference."""
    rng = Random(37)
    draws = sorted(mean(rng.choices(values, k=len(values))) for _ in range(10000))
    return dict(difference=mean(values), interval=[draws[249], draws[9749]])


def metrics(row):
    return dict(
        answer=row["text"]["answer"],
        text_evidence=row["text"]["evidence"],
        full_evidence=row["full"]["evidence"],
    )


def summary(outcomes):
    """Average one native score per assigned paper. Unknown usage stays unknown."""
    from collections import Counter

    arms = {}
    scores = {}
    for label in (DIRECT, CLIENT):
        rows = [pair[label] for pair in outcomes]
        attempted = [row for row in rows if row["status"] == "captured"]
        measured = [row for row in rows if "calls" in row]
        scores[label] = [metrics(row) for row in rows]

        def means(group):
            return (
                {key: mean(metrics(r)[key] for r in group) for key in scores[label][0]}
                if group
                else None
            )

        arms[label] = dict(
            statuses=dict(Counter(r["status"] for r in rows)),
            delivered=sum(r["delivered"] for r in rows),
            malformed=sum(r["malformed"] for r in rows),
            missing=sum(r["text"]["missing"] for r in rows),
            exact_answer_wrong_evidence=sum(
                s["answer"] == 1 and s["text_evidence"] < 1 for s in scores[label]
            ),
            exact_both=sum(s["answer"] == s["text_evidence"] == 1 for s in scores[label]),
            all_assigned=means(rows),
            attempted=means(attempted),
            measured=len(measured),
            usage={
                key: sum(r[key] for r in measured)
                if measured and all(r[key] is not None for r in measured)
                else None
                for key in ("calls", "input", "generated", "cached", "reasoning", "seconds", "usd")
            },
        )
    return dict(
        arms=arms,
        client_minus_direct={
            key: paired(
                [a[key] - b[key] for a, b in zip(scores[CLIENT], scores[DIRECT], strict=True)]
            )
            for key in scores[CLIENT][0]
        },
    )
