"""Record one controlled text request with the stock path worker and local Qwen."""

from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import time

from myrmia import Client
from myrmia import task_edition as edition, task_logic as logic
from myrmia.task_context import Workspace
from myrmia.task_prompts import PathWorker
from . import small_worker as local
from .prompt_quality import server

REQUEST = (
    "In edition 7, from Quay follow nextStop then nextStop then nextStop then nextStop "
    "and return every endpoint."
)


def capture(weight):
    cases = json.loads(Path(__file__).with_name("worker_ten_b.json").read_text(encoding="utf-8"))
    files = next(c["files"] for c in cases if c["id"] == "four-tram-stops")
    docs = [(label, json.dumps(rows).encode()) for label, rows in files]
    meter = local.Meter()
    meter.constrained = "workspace"
    worker = PathWorker(meter, fits=local.fits, max_calls=12)
    events = []
    start = time.monotonic()

    def record(event, **data):
        events.append(dict(event=event, ms=round((time.monotonic() - start) * 1000), **data))

    def observe(frame, event, value):
        # Read Python call/return events only. Never wrap inference, substitute
        # answers, or alter the worker, workspace or verifier.
        if event not in ("call", "return"):
            return
        code = frame.f_code
        if event == "call":
            if code is local.post.__code__:
                fields = frame.f_locals
                if fields["path"] == "v1/chat/completions":
                    record("send", node=len(worker.space.nodes), request=fields["data"])
            elif code is PathWorker._step.__code__:
                f = frame.f_locals
                record("step", ride=f["index"], subjects=f["subjects"], edge=f["edge"])
            elif code is PathWorker._ask.__code__:
                f = frame.f_locals
                record("assign", role=f["role"], expected=f["expected"])
            return
        if code is local.post.__code__:
            f = frame.f_locals
            if f["path"] == "tokenize":
                text = f["data"]["content"]
                record(
                    "tokenize",
                    tokens=len(value["tokens"]),
                    digest=sha256(text.encode()).hexdigest(),
                )
            else:
                choice = value["choices"][0]
                record(
                    "reply",
                    response=choice["message"]["content"],
                    finish=choice["finish_reason"],
                    usage=value["usage"],
                    model=Path(value["model"]).name,
                )
        elif code is PathWorker._fits.__code__:
            record("fit", fits=value, size=len(frame.f_locals["text"].encode()))
        elif code is Workspace.start.__code__:
            record("open", node=value, assignment=frame.f_locals["assignment"])
        elif code is Workspace.finish.__code__:
            f = frame.f_locals
            record(
                "close",
                node=f["node"],
                status=f["state"],
                result=f["result"],
                reason=f.get("reason"),
            )
        elif code is Workspace.request.__code__:
            f = frame.f_locals
            record("tool", node=f["node"], command=f["command"], size=f["size"], result=value)
        elif code is PathWorker._step.__code__:
            f = frame.f_locals
            record("handoff", ride=f["index"], result=value, repairs=worker.stats["exact"])
        elif code is logic.execute.__code__:
            record("execute", answer=asdict(value))
        elif code is logic.verify.__code__:
            record("verify", answer=frame.f_locals["answer"].answer, returned=value)
        elif code is PathWorker.solve.__code__:
            record("solved", answer=value.answer)
        elif code is edition.translation.certificate.__code__:
            record(
                "certificate",
                version=value.version,
                digest=sha256(value.source.encode()).hexdigest(),
            )
        elif code is edition._kernel.__code__:
            record("kernel", version=frame.f_locals["proof"].version)
        elif code is edition.validated.__code__:
            record("validated", answer=value[0].answer)

    with tempfile.TemporaryDirectory() as folder:
        previous = sys.getprofile()
        sys.setprofile(observe)
        try:
            with Client(folder) as client:
                record("input", request=REQUEST, files=[(k, raw.decode()) for k, raw in docs])
                graph = client.stage_query(REQUEST, docs, project="tram", block_size=48, fanout=2)
                rid = graph.id
                record("parsed", spec=asdict(graph.interpret()))
                result = graph.evaluate(worker=worker, install=False)
                record("returned", answer=result.answer)
            with Client(folder) as client:
                record("reopen")
                again = client.task_graph(rid, project="tram").verified_result()
                if again != result:
                    raise ValueError("Saved result differs")
                record("reopened", answer=again.answer)
        finally:
            sys.setprofile(previous)
    return dict(
        model=local.MODELS["qwen35b"],
        weight=weight,
        context=1024,
        max_calls=worker.max_calls,
        events=events,
        counters=dict(worker.stats),
        notes=worker.space.notes,
        trace=meter.records,
    )


if __name__ == "__main__":
    with server("/Applications/Ollama.app/Contents/Resources/llama-server", "qwen35b") as digest:
        print(json.dumps(capture(digest), ensure_ascii=False, separators=(",", ":")))
