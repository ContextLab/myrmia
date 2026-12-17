"""Offline HotpotQA evaluation of a fixed, paired Complete reader run."""

from benchmarks import study_gate
import argparse
import itertools
import json
import math
import random
import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from statistics import fmean

from myrmia.delivery import digest
from . import complete_hotpot as study, hotpot

METRICS = ("em", "f1", "sp_em", "sp_f1", "joint_em", "joint_f1")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pairs(deltas, samples=20000):
    """Use questions as sampling units. Enumerate null swaps only for non-ties."""
    rng = random.Random(1024)
    n = len(deltas)
    boot = sorted(fmean(rng.choices(deltas, k=n)) for _ in range(samples))
    nonzero = [d for d in deltas if d != 0]
    observed = abs(math.fsum(nonzero))
    p = None
    if len(nonzero) <= 20:
        tail = sum(
            abs(math.fsum(draw)) >= observed - 1e-12
            for draw in itertools.product(*[(v, -v) for v in nonzero])
        )
        p = tail / 2 ** len(nonzero)
    return dict(
        difference=fmean(deltas),
        low=boot[int(samples * 0.025)],
        high=boot[int(samples * 0.975) - 1],
        wins=sum(v > 0 for v in deltas),
        losses=sum(v < 0 for v in deltas),
        ties=n - len(nonzero),
        paired_p=p,
    )


def panel(rows, records):
    index = {(r["qid"], r["mode"]): r for r in records}
    keys = {(q["id"], mode) for q in rows for mode in study.MODES}
    require(
        len(index) == len(records) and set(index) == keys,
        "Expected one result per question and arm",
    )
    return [[index[q["id"], m] for m in study.MODES] for q in rows]


def audit_reader(folder, item, docs, question, backend):
    study_gate.legacy_entry("score_complete_hotpot.audit_reader")
    rid = item["id"]
    require(re.fullmatch("[0-9a-f]{32}", rid), "Bad run id")
    path = folder / "state" / "complete" / (rid + ".db")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        run = db.execute("SELECT * FROM run").fetchone()
        cfg = json.loads(run["config"])
        nodes = list(db.execute("SELECT * FROM nodes ORDER BY id"))
        receipts = [
            json.loads(a[0])
            for a in db.execute("SELECT receipt FROM attempts WHERE receipt IS NOT NULL")
        ]
        files = list(db.execute("SELECT * FROM files ORDER BY id"))
    require(
        cfg["goal"] == study.task(question)
        and cfg["directions"] == study.DIRECTIONS
        and cfg["context"] == study.WINDOW
        and cfg["slots"] == 1
        and cfg["fraction"] == 0.6
        and cfg["max_calls"] == 64
        and not cfg.get("pin")
        and cfg["operation"] == "text"
        and cfg["id"] == rid,
        "Reader configuration mismatch",
    )
    require(
        run["status"] == item["status"]
        and run["calls"] == item["calls"]
        and (run["answer"] or "") == item["response"],
        "Reader result mismatch",
    )
    require(
        len(files) == len(docs)
        and sum(f["credited"] for f in files) == item["bytes"]
        and sum(f["complete"] for f in files) == item["covered"],
        "Reader credit mismatch",
    )
    for f, (name, lines) in zip(files, docs, strict=True):
        require(
            f["name"] == name and f["hash"] == digest("".join(lines).encode()), "Document mismatch"
        )
    require(
        len(receipts) == item["receipts"]
        and sum(r["prefill"] for r in receipts) == item["input_tokens"]
        and sum(r["generated"] for r in receipts) == item["output_tokens"],
        "Receipt accounting mismatch",
    )
    require(
        all(
            r["backend"] == backend
            and r["model"] == study.MODEL
            and r["prefill"] + r["generated"] <= study.WINDOW
            for r in receipts
        ),
        "Bad model or prompt size",
    )
    complete = item["status"] == "complete"
    if complete:
        require(
            len(receipts) == run["calls"]
            and item["covered"] == len(files)
            and item["bytes"] == item["total_bytes"],
            "Incomplete receipt set",
        )
        require(
            nodes[-1]["id"] == run["root"] and nodes[-1]["summary"] == run["answer"], "Bad writer"
        )
    received = Counter()
    stages = {}
    for n in nodes:
        if n["status"] != "done":
            require(not complete, "Unfinished instance")
            continue
        proof = json.loads(n["receipt"])
        require(
            proof["output"] == digest(n["summary"].encode())
            and proof["node"] == n["id"]
            and proof in receipts,
            "Bad finding",
        )
        if n["role"] == "read":
            i = n["file"]
            raw = "".join(docs[i][1]).encode()
            require(
                n["start"] == received[i]
                and n["end"] <= len(raw)
                and proof["source"] == digest(raw[n["start"] : n["end"]]),
                "Unexpected source range",
            )
            received[i] = n["end"]
        if n["role"] != "write":
            stages.setdefault(str(n["level"]), set()).update(hotpot.refs(n["summary"]))
    require(
        all(received[i] == f["credited"] for i, f in enumerate(files)),
        "Source receipts do not cover credited ranges",
    )
    return stages


def evaluate(row, item, folder, backend):
    study_gate.legacy_entry("score_complete_hotpot.evaluate")
    docs = list(study.documents(row["context"]))
    lines = [line for _, batch in docs for line in batch]
    data = "".join(lines).encode()
    require(
        item["documents"] == len(docs)
        and item["total_bytes"] == len(data)
        and item["input_sha256"] == digest(data),
        "Source mismatch",
    )
    ok = item["status"] == "complete"
    lookup = hotpot.passages(row["context"])
    support = row["supporting_facts"]
    gold = set(zip(support["title"], support["sent_id"], strict=True))
    ids = {key for key, value in lookup.items() if value[:2] in gold}
    require(len(ids) == len(gold), "Unmapped gold citation")
    stages = {}
    if item["mode"] == "reader":
        stages = audit_reader(folder, item, docs, row["question"], backend)
    elif ok:
        end = item["lines"]
        require(
            0 <= end <= len(lines) and (item["mode"] != "full" or end == len(lines)),
            "Missing articles",
        )
        text = "".join(lines[:end])
        proof = item["proof"]
        request = study.prompt(row["question"], text)
        limit = study.WINDOW if item["mode"] == "prefix" else study.LARGE
        require(
            item["bytes"] == len(text.encode())
            and proof["prompt"] == digest(request.encode())
            and proof["echo"] == digest((study.Llama.before + request + study.Llama.after).encode())
            and proof["backend"] == backend
            and proof["model"] == study.MODEL
            and proof["prefill"] == item["input_tokens"]
            and proof["generated"] == item["output_tokens"]
            and proof["prefill"] + 128 <= limit
            and item["calls"] == 1,
            "Direct receipt mismatch",
        )
        stages["input"] = {m[1] for line in lines[:end] if (m := re.match(r"\[([A-Z]\d+)\]", line))}
    require(ok or not item["response"], "Failed output cannot be scored as a prediction")
    pred = hotpot.parse_answer(lookup, item["response"])
    scores = hotpot.score(row, **pred) if ok else dict.fromkeys(METRICS, 0)
    return dict(
        **item,
        **pred,
        scores=scores,
        gold_ids=sorted(ids),
        retained_ids={k: sorted(ids & v) for k, v in stages.items()},
    )


def report(dataset, folder):
    study_gate.legacy_entry("score_complete_hotpot.report")
    manifest = json.loads((folder / "manifest.json").read_text())
    rows = study.cases(dataset, len(manifest["ids"]))
    meta = study.metadata(dataset, rows)
    require(
        all(manifest[k] == value for k, value in meta.items()),
        "Dataset, prompts, sample or source code changed",
    )
    records = list(map(json.loads, (folder / "predictions.jsonl").read_text().splitlines()))
    grouped = panel(rows, records)
    results = []
    for row, group in zip(rows, grouped, strict=True):
        values = {r["mode"]: evaluate(row, r, folder, manifest["backend"]) for r in group}
        results.append(
            dict(
                id=row["id"],
                type=row["type"],
                question=row["question"],
                gold=row["answer"],
                arms=values,
            )
        )
    totals = {}
    for mode in study.MODES:
        arm = [r["arms"][mode] for r in results]
        totals[mode] = dict(
            **{k: fmean(r["scores"][k] for r in arm) for k in METRICS},
            complete=sum(r["status"] == "complete" for r in arm),
            articles=sum(r["documents"] for r in arm),
            calls=sum(r["calls"] or 0 for r in arm),
            unknown_calls=sum(r["calls"] is None for r in arm),
            **{
                k: sum(r[k] for r in arm)
                for k in ("input_tokens", "output_tokens", "bytes", "total_bytes", "seconds")
            },
        )
        export = {
            "answer": {r["qid"]: r["answer"] for r in arm},
            "sp": {r["qid"]: r["sources"] for r in arm},
        }
        (folder / f"{mode}-predictions.json").write_text(json.dumps(export, indent=2))
    contrasts = {
        mode: pairs(
            [
                r["arms"]["reader"]["scores"]["joint_f1"] - r["arms"][mode]["scores"]["joint_f1"]
                for r in results
            ]
        )
        for mode in ("prefix", "full")
    }
    summary = dict(n=len(rows), totals=totals, joint_f1_reader_minus=contrasts)
    (folder / "scores.json").write_text(json.dumps(summary, indent=2))
    (folder / "items.json").write_text(json.dumps(results, indent=2, ensure_ascii=False))
    gold = [
        dict(
            _id=r["id"],
            answer=r["answer"],
            supporting_facts=list(
                zip(r["supporting_facts"]["title"], r["supporting_facts"]["sent_id"])
            ),
        )
        for r in rows
    ]
    (folder / "gold.json").write_text(json.dumps(gold, indent=2))
    return summary


if __name__ == "__main__":
    study_gate.legacy_entry("score_complete_hotpot.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.dataset, args.folder), indent=2))
