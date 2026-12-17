"""Compare wording on the first eight nonterminal records of the frozen museum fixture."""

from benchmarks import study_gate
import argparse
import json
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
import time

from myrmia import Client, ledger
from myrmia.delivery import canonical, digest
from myrmia.native import require
from myrmia.native_worker import Worker

from .freight_replay import clone
from .museum_chain import edge, evaluate, verified
from .hotpot_v2_backend import verify_backend, threads


def variants(request):
    question = request["question"]
    require(question.count("museum shipment") == 1, "Unexpected task")
    for name, goal in (
        ("original", question),
        ("neutral", question.replace("museum shipment", "sequence of mappings")),
        (
            "local",
            "Describe only the relationship stated in this record. Do not infer an endpoint.",
        ),
    ):
        text = request["text"]
        head = text[: request["begin"]]
        require(head.count(question) == 1, "Unexpected question position")
        delta = len(goal) - len(question)
        yield (
            name,
            dict(
                request,
                question=goal,
                text=head.replace(question, goal) + text[len(head) :],
                begin=request["begin"] + delta,
                end=request["end"] + delta,
            ),
        )


def run(folder, output):
    study_gate.legacy_entry("museum_prompts.run")
    folder = folder.resolve()
    manifest, data = verified(folder)
    dispatch = json.loads((folder / "base-dispatch.json").read_bytes())
    require(
        dispatch["case"] == "base" and dispatch["study"] == digest(canonical(manifest)),
        "Wrong dispatch",
    )
    rid = dispatch["id"]
    docs = data["documents"]["base"]
    started = time.monotonic()
    with TemporaryDirectory() as tmp, Client(tmp, max_workers=1) as client:
        reader = client.complete_reader
        clone(folder / "state", reader, folder / "state" / "complete" / (rid + ".db"))
        ledger.replay(reader, rid)
        selected = []
        with reader.connection(rid) as db:
            evaluate(reader, db, rid, data, "base")
            for i, (filename, text) in enumerate(docs, 1):
                if len(edge(text)[1]) != 102:
                    continue
                row = db.execute(
                    "SELECT request,output,proof FROM ev_turns WHERE role='read' AND node=? AND state='accepted'",
                    (i,),
                ).fetchone()
                q = json.loads(row[0])
                verify_backend(json.loads(row[2]), 1024, threads())
                require(
                    q["question"] == data["question"]
                    and q["text"][q["begin"] : q["end"]]
                    == f'[A] Document {i} "{filename}"\n{text}',
                    "Changed source",
                )
                selected.append((i, q, row[1]))
                if len(selected) == 8:
                    break
        require(len(selected) == 8, "Incomplete probe")
        key = secrets.token_bytes(32)
        with output.open("x", encoding="utf-8") as log:
            model = Worker(1024, 1, key, pool=reader.controller.local_pool)
            try:
                for n, (i, req, original) in enumerate(selected):
                    arms = list(variants(req))
                    for arm, q in arms[n % 3 :] + arms[: n % 3]:
                        q.update(
                            nonce=secrets.token_hex(24), deadline_ns=time.time_ns() + 300 * 10**9
                        )
                        answer, proof = model.infer(0, q)
                        ledger.authenticate(
                            key,
                            q,
                            proof,
                            answer,
                            model.identity,
                            model.prepare(q["text"], q["limit"]),
                        )
                        verify_backend(proof, 1024, threads())
                        record = dict(
                            node=i,
                            arm=arm,
                            answer=answer,
                            flag=ledger.nonanswer(answer),
                            same=answer == original,
                            request=q,
                            proof=proof,
                            elapsed=time.monotonic() - started,
                        )
                        print(json.dumps(record), file=log, flush=True)
                        print(i, arm, record["flag"], record["same"], flush=True)
            finally:
                model.close()


if __name__ == "__main__":
    study_gate.legacy_entry("museum_prompts.main")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    run(args.folder, args.output)
