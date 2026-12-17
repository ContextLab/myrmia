"""Small development checks only. No code here dispatches a benchmark panel."""

from benchmarks import study_gate
import argparse
import io
import json
from pathlib import Path
import time

from myrmia import Client, ledger, formal
from myrmia.delivery import canonical, digest
from .hard_cases import cases
from .complete_hotpot import documents
from .hotpot_v2_runner import goal
from .hotpot_v2_scoring import sidecar, evaluate


def inputs(requested=None):
    for case in cases():
        files = [(f"{i}.txt", "\n\n".join(t.splitlines())) for i, t in enumerate(case["documents"])]
        yield case["name"], files, case["question"], case
    sample = Path(".benchmarks/complete-hotpot/sample.jsonl")
    wanted = {i for i in (0, 1, 7, 14) if requested is None or f"dev{i}" in requested}
    if wanted:
        study_gate.legacy_entry("hard_reader.dev_inputs")
    if wanted and sample.is_file():
        from itertools import islice

        with sample.open() as f:
            rows = {i: line for i, line in enumerate(islice(f, max(wanted) + 1)) if i in wanted}
        for i in sorted(wanted):
            row = json.loads(rows[i])
            yield (
                f"dev{i}",
                [(n, "".join(lines)) for n, lines in documents(row["context"])],
                row["question"],
                row,
            )


def lines(files, spans):
    hits = set()
    for span in spans:
        i = span["file"]
        if not (
            all(type(span[k]) is int for k in ("file", "start", "end"))
            and 0 <= i < len(files)
            and 0 <= span["start"] < span["end"] <= len(files[i][1].encode())
        ):
            raise ValueError("Invalid source interval")
        start = 0
        found = False
        for j, text in enumerate(files[i][1].split("\n\n")):
            end = start + len(text.encode())
            if span["start"] < end and span["end"] > start:
                if span["start"] > start or span["end"] < end:
                    raise ValueError("Partial supporting sentence")
                hits.add((i, j))
                found = True
            start = end + 2
        if not found:
            raise ValueError("Source does not include a sentence")
    return sorted(map(list, hits))


def score(case, files, result):
    if "outcome" not in case:
        scored = evaluate(
            case,
            dict(
                mode="evidence",
                response=result["answer"],
                spans=result["spans"],
                status=result["status"],
                ends=result["ends"],
            ),
            sidecar(case["context"]),
        )
        return dict(
            scores=scored["scores"],
            sources=scored["sources"],
            passed=scored["scores"]["joint_em"] == 1,
        )
    support = lines(files, result["spans"])
    ok = (
        result["status"] == "complete"
        and result["answer"] == case["answer"]
        and sorted(case["support"]) == support
    )
    if case["outcome"] != "complete":
        code = (result["diagnostic"] or {}).get("code")
        ok = (
            result["status"] == "unresolved"
            and not result["answer"]
            and support == sorted(case["support"])
            and (
                code == "disputed"
                if case["outcome"] == "disputed"
                else code in ("insufficient", "missing_dependency")
            )
        )
    return dict(sources=support, passed=ok)


def run(folder, name, files, question, case):
    study_gate.legacy_entry("hard_reader.run")
    folder.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    build = formal.build()
    with Client(folder, max_workers=1) as client:
        reader = client.complete_reader
        rid = reader.stage(
            [(n, io.BytesIO(t.encode())) for n, t in files],
            goal=goal("evidence", question),
            worker="native",
            operation="evidence",
            context=1024,
            fraction=0.6,
            max_calls=64,
            slots=1,
        )["id"]
        print(name, build[:10], rid, flush=True)
        reader.start(rid)
        view = reader.wait(rid)
        status = view["status"]
        replay = ledger.replay(reader, rid) if status in ("complete", "unresolved") else None
        with reader.connection(rid) as db:
            ends = [x[0] for x in db.execute("select credited from files order by id")]
            levels = db.execute("select max(level) from nodes").fetchone()[0]
            trace = [
                dict(t)
                for t in db.execute("""select seq,role,output,state,json_extract(request,'$.sources') as units,
                json_extract(proof,'$.prefill') as prefill,json_extract(proof,'$.generated') as generated from ev_turns order by id""")
            ]
            ids = set()
            for row in db.execute(
                "select sources from ev_results r join ev_decisions d on d.id=r.decision"
            ):
                ids.update(json.loads(row[0]))
            diag = view.get("diagnostic")
            if diag:
                ids.update(r["id"] for r in ledger.references(db, diag))
            spans = [
                dict(
                    db.execute("select file,start,end from ev_units where id=?", (uid,)).fetchone()
                )
                for uid in sorted(ids)
            ]
            answer = (
                "\n".join(r[0] for r in db.execute("select body from ev_results order by id"))
                if status == "complete"
                else None
            )
        record = dict(
            name=name,
            id=rid,
            build=build,
            fixture=digest(canonical(case)),
            status=status,
            error=view["error"],
            answer=answer,
            diagnostic=diag,
            spans=spans,
            ends=ends,
            levels=levels,
            calls=view["calls"],
            seconds=round(time.monotonic() - start, 2),
            replay=replay,
        )
        (folder / "trace.json").write_bytes(canonical(trace))
        record.update(score(case, files, record))
        record["passed"] &= bool(
            replay
            and ends == [len(t.encode()) for _, t in files]
            and levels >= 3
            and build == formal.build()
        )
        (folder / "result.json").write_bytes(canonical(record))
        print(record, flush=True)
        return record["passed"]


if __name__ == "__main__":
    study_gate.legacy_entry("hard_reader.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("cases", nargs="+")
    args = parser.parse_args()
    lookup = {k: v for k, *v in inputs(args.cases)}
    results = [run(args.folder / name, name, *lookup[name]) for name in args.cases]
    raise SystemExit(0 if all(results) else 1)
