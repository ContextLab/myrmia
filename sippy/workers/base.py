"""Worker adapter interface."""
import time
from dataclasses import dataclass, field


@dataclass
class WorkerRequest:
    prompt: str
    system: str = ""
    workspace: str = None
    timeout_s: float = 120.0
    max_output_tokens: int = 2048
    temperature: float = 0.2
    meta: dict = field(default_factory=dict)


@dataclass
class WorkerResult:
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

    def test(self):
        """Smoke-test the worker with a tiny prompt. Returns a result dict."""
        req = WorkerRequest(prompt="Reply with exactly: OK", max_output_tokens=16,
                            timeout_s=30)
        started = time.time()
        result = self.run(req)
        return {
            "ok": result.ok,
            "latency_s": round(time.time() - started, 3),
            "content": result.content[:200],
            "error": result.error,
            "cost_usd": result.cost_usd,
        }