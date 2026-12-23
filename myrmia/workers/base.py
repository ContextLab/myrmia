"""Worker adapter interface."""

import time
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass
class WorkerRequest:
    """Prompt, optional system message and workspace for one worker call.

    The meta mapping includes run_id and task_id for generation calls.
    Verification calls can omit these fields and use a fresh workspace.
    For a reading task, meta["section"] is true and meta["document_scopes"]
    lists the roles this node completes (section, chapter, file or collection).
    Intermediate merges can have an empty tuple. On original sections,
    document_file and document_start give the source name and UTF-8 byte offset.
    During a document task, lookup accepts the same arguments as Run.lookup.
    Paged jobs also supply scan with the arguments of Run.scan. Both
    capabilities expire when the worker attempt ends.
    """

    prompt: str
    system: str = ""
    workspace: str = None
    timeout_s: float = 120.0
    max_output_tokens: int = 2048
    temperature: float = 0.2
    meta: dict = field(default_factory=dict)
    lookup: Callable[..., list[dict]] | None = None
    scan: Callable[..., dict] | None = None


@dataclass
class WorkerResult:
    """Return ok and content on success or ok=False and an error on failure.

    Set meta to {"retryable": False} to stop automatic transport retries.
    """

    ok: bool
    content: str = ""
    error: str = ""
    cost_usd: float = 0.0
    usage: dict = field(default_factory=dict)
    latency_s: float = 0.0
    meta: dict = field(default_factory=dict)


class Worker:
    """Base class for worker adapters."""

    kind = "base"

    def __init__(self, worker_id, name="", **config):
        self.worker_id = worker_id
        self.name = name
        self.config = config

    def capabilities(self):
        return set()

    def estimate_cost(self, request):
        return 0.0

    def run(self, request):
        raise NotImplementedError

    def test(self, timeout_s=30, *, slot=None, authorized=None):
        """Smoke-test the worker with a tiny prompt. Returns a result dict."""
        req = WorkerRequest(
            prompt="Reply with exactly: OK",
            meta={"slot": slot} if slot else {},
            max_output_tokens=128,
            timeout_s=timeout_s,
            temperature=0,
        )
        if authorized:
            req.meta["authorized"] = authorized
        started = time.time()
        result = self.run(req)
        return {
            "ok": result.ok and result.content.strip().upper() == "OK",
            "latency_s": round(time.time() - started, 3),
            "content": result.content[:200],
            "error": result.error
            or ("" if result.content.strip().upper() == "OK" else "Expected OK from the model"),
            "cost_usd": result.cost_usd,
        }
