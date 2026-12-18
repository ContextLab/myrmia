"""A paired HotpotQA distractor pilot through the production Complete reader.

Run from the checkout. Inference and scoring are separate commands.
"""

from benchmarks import study_gate
import argparse
import hashlib
import io
import itertools
import json
import time
from pathlib import Path

from myrmia import Client, delivery, instances
from myrmia.delivery import Llama, digest
from . import hotpot

WINDOW = 1024
LARGE = 8192
MODEL = "llama3.2:3b"
SKIP = 1024
MODES = ("reader", "prefix", "full")
DIRECTIONS = {
    "read": "Copy only the key facts useful for the question or an intermediate link. Include the article title and [sentence IDs]. If unrelated, output NONE. Under 30 words.",
    "merge": "Combine relevant facts from both notes. Preserve names, dates, links and [sentence IDs]. If both are irrelevant return NONE. Under 45 words.",
}
INSTRUCTION = (
    "Use the supplied evidence to answer the question. Return only a short exact answer "
    "or yes or no, followed by | and the minimal supporting sentence IDs for all steps. "
    "Example: Paris | A0,D2. No explanation."
)


def documents(context):
    """Retain every title and sentence exactly, adding only unambiguous labels."""
    if not 1 <= len(context["title"]) <= 26:
        raise ValueError("Unexpected number of articles")
    for i, (title, sentences) in enumerate(
        zip(context["title"], context["sentences"], strict=True)
    ):
        key = chr(65 + i)
        yield (
            f"{key}.txt",
            [f"Article {key}. {title}\n"]
            + [f"[{key}{j}] {sentence}\n" for j, sentence in enumerate(sentences)],
        )


def task(question):
    return f"{INSTRUCTION}\nQuestion: {question}"


def prompt(question, evidence):
    return f"Question: {question}\n{evidence}\n{task(question)}"


def direct(model, question, docs, mode):
    """Give the short baseline the longest leading sequence of complete lines that fits."""
    study_gate.legacy_entry("complete_hotpot.direct")
    lines = [line for _, group in docs for line in group]
    length = model.cfg["context"]
    end = len(lines)
    if mode == "prefix":
        lo, hi = 0, len(lines) + 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if model.count(prompt(question, "".join(lines[:mid]))) + 128 + 18 <= length:
                lo = mid
            else:
                hi = mid
        end = lo
    text = "".join(lines[:end])
    body = prompt(question, text)
    request = model.prepare(body, 128)
    output, proof = model.infer(body, request)
    return dict(
        status="complete",
        response=output,
        calls=1,
        proof=proof,
        input_tokens=proof["prefill"],
        output_tokens=proof["generated"],
        bytes=len(text.encode()),
        lines=end,
        total_lines=len(lines),
    )


def hierarchy(reader, worker, question, docs):
    study_gate.legacy_entry("complete_hotpot.hierarchy")
    originals = ["".join(lines).encode() for _, lines in docs]
    plan = reader.stage(
        [(name, io.BytesIO(raw)) for (name, _), raw in zip(docs, originals, strict=True)],
        goal=task(question),
        worker=worker,
        context=WINDOW,
        fraction=0.6,
        slots=1,
        max_calls=64,
        directions=DIRECTIONS,
    )
    rid = plan["id"]
    print(f"  reader id {rid}", flush=True)
    reader.start(rid)
    state = reader.wait(rid)
    with reader.connection(rid) as db:
        attempts = [dict(r) for r in db.execute("SELECT * FROM attempts ORDER BY id")]
        nodes = [dict(r) for r in db.execute("SELECT * FROM nodes ORDER BY id")]
        questions = [dict(r) for r in db.execute("SELECT * FROM pad ORDER BY id")]
    proofs = [json.loads(a["receipt"]) for a in attempts if a["receipt"]]
    if state["status"] == "complete":
        if state["covered"] != len(docs) or state["credited"] != sum(map(len, originals)):
            raise ValueError("Coverage mismatch")
        for index, original in enumerate(originals):
            intervals = [n for n in nodes if n["role"] == "read" and n["file"] == index]
            cursor = 0
            for n in intervals:
                proof = json.loads(n["receipt"])
                if n["start"] != cursor or digest(original[cursor : n["end"]]) != proof["source"]:
                    raise ValueError("Source range mismatch")
                cursor = n["end"]
            if not intervals or cursor != len(original):
                raise ValueError("Missing source coverage")
    return dict(
        status=state["status"],
        response=state["answer"] or "",
        error=state["error"],
        id=rid,
        calls=state["calls"],
        bytes=state["credited"],
        covered=state["covered"],
        input_tokens=sum(p["prefill"] for p in proofs),
        output_tokens=sum(p["generated"] for p in proofs),
        receipts=len(proofs),
        levels=sorted({n["level"] for n in nodes if n["role"] == "merge"}),
        reconciled=state.get("reconcile", False),
        questions=questions,
    )


def cases(dataset, count):
    study_gate.legacy_entry("complete_hotpot.cases")
    return hotpot.sample(dataset, SKIP + count)[SKIP:]


def metadata(dataset, rows):
    study_gate.legacy_entry("complete_hotpot.metadata")
    return dict(
        dataset_sha256=digest(dataset.read_bytes()),
        ids=[r["id"] for r in rows],
        selection=f"myrmia-v1/ SHA256 ranks {SKIP + 1} through {SKIP + len(rows)} inclusive",
        model=MODEL,
        window=WINDOW,
        large=LARGE,
        task=INSTRUCTION,
        directions=DIRECTIONS,
        modes=list(MODES),
        code={
            p.name: digest(p.read_bytes())
            for p in [
                Path(__file__),
                Path(hotpot.__file__),
                Path(delivery.__file__),
                Path(instances.__file__),
            ]
        },
    )


def run(dataset, rows, folder, endpoint, port):
    study_gate.legacy_entry("complete_hotpot.run")
    folder.mkdir(parents=True, exist_ok=True)
    manifest = folder / "manifest.json"
    results = folder / "predictions.jsonl"
    init = dict(model=MODEL, endpoint=endpoint, slots=1)
    models = {
        k: Llama(dict(init, context=WINDOW if k == "prefix" else LARGE)) for k in ("prefix", "full")
    }
    props = models["full"].call("props")
    path = Path(props["model_path"])
    with path.open("rb") as f:
        weights = hashlib.file_digest(f, "sha256").hexdigest()
    meta = dict(
        metadata(dataset, rows),
        weights=weights,
        backend=models["full"].cfg["identity"],
        endpoint=endpoint,
    )
    if manifest.exists():
        if json.loads(manifest.read_text()) != meta:
            raise ValueError("Study changed. Use a new output directory.")
    else:
        manifest.write_text(json.dumps(meta, indent=2))
    seen = set()
    if results.exists():
        for line in results.read_text().splitlines():
            item = json.loads(line)
            seen.add((item["qid"], item["mode"]))
    with Client(folder / "state", max_workers=1) as client, client.board(port) as url:
        print(url, flush=True)
        worker = next(
            (
                w["id"]
                for w in client.workers()
                if w["model"] == MODEL and w["endpoint"] == endpoint
            ),
            None,
        ) or client.add_worker(MODEL, endpoint=endpoint)
        orders = list(itertools.permutations(MODES))
        for i, row in enumerate(rows):
            qid = row["id"]
            docs = list(documents(row["context"]))
            raw = "".join(line for _, lines in docs for line in lines).encode()
            for mode in orders[i % 6]:
                if (qid, mode) in seen:
                    continue
                start = time.monotonic()
                if mode == "reader":
                    info = hierarchy(client.complete_reader, worker, row["question"], docs)
                else:
                    try:
                        info = direct(models[mode], row["question"], docs, mode)
                    except ValueError as exc:
                        info = dict(
                            status="failed",
                            error=str(exc),
                            response="",
                            calls=None,
                            bytes=0,
                            input_tokens=0,
                            output_tokens=0,
                        )
                item = dict(
                    qid=qid,
                    mode=mode,
                    seconds=round(time.monotonic() - start, 3),
                    documents=len(docs),
                    input_sha256=digest(raw),
                    total_bytes=len(raw),
                    **info,
                )
                with results.open("a") as out:
                    out.write(json.dumps(item, ensure_ascii=False) + "\n")
                print(
                    i + 1,
                    mode,
                    info["status"],
                    info["calls"],
                    item["seconds"],
                    info.get("error", ""),
                    flush=True,
                )


def main():
    study_gate.legacy_entry("complete_hotpot.main")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dataset", type=Path)
    p.add_argument("folder", type=Path)
    p.add_argument("--count", type=int, default=16)
    p.add_argument("--endpoint", default="http://127.0.0.1:8080/v1")
    p.add_argument("--port", default=0, type=int)
    args = p.parse_args()
    run(args.dataset, cases(args.dataset, args.count), args.folder, args.endpoint, args.port)


if __name__ == "__main__":
    main()
