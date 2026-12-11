"""Worker adapters.

Two families, kept distinct on purpose (see issue #1 design review):
- Inference endpoints (LM Studio, Ollama, Hugging Face Inference Providers):
  Sippy supplies the tool loop and verifies outputs.
- Coding CLIs (claude, codex, agy): the CLI owns its tool loop; Sippy gives it
  a scoped job and collects its output.
"""
from .base import Worker, WorkerRequest, WorkerResult
from .scripted import ScriptedWorker
from .openai_compat import OpenAICompatWorker, discover_models
from .cli_worker import CLIWorker, default_template

__all__ = ["Worker", "WorkerRequest", "WorkerResult", "ScriptedWorker",
           "OpenAICompatWorker", "discover_models", "CLIWorker", "default_template",
           "worker_from_row", "instantiate", "register_scripted_responder"]

_SCRIPTED_RESPONDERS = {}


def register_scripted_responder(name, fn):
    _SCRIPTED_RESPONDERS[name] = fn


def worker_from_row(row, scripted_responders=None):
    """Build a Worker instance from a workers-table row dict."""
    kind = row["kind"]
    wid = row["id"]
    name = row["name"]
    if kind == "scripted":
        responders = dict(_SCRIPTED_RESPONDERS)
        if scripted_responders:
            responders.update(scripted_responders)
        model = row["model"]  # scripted workers reuse `model` as responder name
        if not model:
            raise ValueError(f"scripted worker {wid!r} needs --model <responder name>; "
                             f"available: {sorted(responders)}")
        if model not in responders:
            raise ValueError(f"scripted worker {wid!r} references unknown responder "
                             f"{model!r}; available: {sorted(responders)}")
        return ScriptedWorker(wid, responder=responders[model], name=name)
    if kind == "openai":
        return OpenAICompatWorker(
            wid, name=name, endpoint=row["endpoint"] or "http://127.0.0.1:1234/v1",
            model=row["model"] or "", api_key=None,
            est_cost_per_call=row["est_cost_per_call"] or 0.0)
    if kind == "cli":
        cli_kind = row["model"] or "claude"  # scripted reuses model; cli uses it as kind
        return CLIWorker(wid, name=name, cmd_template=row["cmd_template"],
                         cli_kind=cli_kind,
                         est_cost_per_call=row["est_cost_per_call"])
    raise ValueError(f"unknown worker kind: {kind}")


def instantiate(rows, scripted_responders=None):
    """Map worker rows to {id: Worker} for enabled workers."""
    out = {}
    for row in rows:
        if not row["enabled"]:
            continue
        try:
            w = worker_from_row(row, scripted_responders)
            out[w.worker_id] = w
        except ValueError:
            continue
    return out