"""Deterministic scripted worker for zero-credit control-flow experiments.

A scripted worker performs real file IO in its workspace; only the "model"
decision is replaced by a deterministic function. This keeps tests honest
(real reads/writes, real checks) while requiring no provider credits.
"""

import time

from .base import Worker, WorkerResult


class ScriptedWorker(Worker):
    kind = "scripted"

    def __init__(self, worker_id, responder=None, name="scripted", **config):
        super().__init__(worker_id, name=name, **config)
        # responder: callable(WorkerRequest) -> WorkerResult | str
        self._responder = responder or (lambda req: WorkerResult(ok=True, content=""))

    def capabilities(self):
        return {"file-io", "deterministic"}

    def run(self, request):
        started = time.time()
        try:
            out = self._responder(request)
            if isinstance(out, str):
                out = WorkerResult(ok=True, content=out)
            out.latency_s = round(time.time() - started, 4)
            return out
        except Exception as exc:  # a scripted worker may fail on purpose
            return WorkerResult(
                ok=False,
                error=f"{type(exc).__name__}: {exc}",
                latency_s=round(time.time() - started, 4),
            )
