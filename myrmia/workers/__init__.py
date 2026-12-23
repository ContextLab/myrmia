"""Worker adapters.

Two families, kept distinct on purpose (see issue #1 design review):
- Inference endpoints (LM Studio, Ollama, Hugging Face Inference Providers):
  Myrmia supplies the tool loop and verifies outputs.
- Coding CLIs (claude, codex, agy): the CLI owns its tool loop; Myrmia gives it
  a scoped job and collects its output.
"""

from ..resources import DEFAULT_ENDPOINT
from .base import Worker, WorkerRequest, WorkerResult
from .cli_worker import CLIWorker, default_template
from .openai_compat import OpenAICompatWorker, discover_models
from .scripted import ScriptedWorker

__all__ = [
    "Worker",
    "WorkerRequest",
    "WorkerResult",
    "ScriptedWorker",
    "OpenAICompatWorker",
    "discover_models",
    "CLIWorker",
    "default_template",
    "worker_from_row",
    "instantiate",
    "register_scripted_responder",
]

_SCRIPTED_RESPONDERS = {}


def register_scripted_responder(name, fn):
    _SCRIPTED_RESPONDERS[name] = fn


def worker_from_row(row, scripted_responders=None):
    """Build a Worker instance from a workers-table row dict."""
    from .. import local_ollama

    local_ollama.validate(row)
    kind = row["kind"]
    wid = row["id"]
    name = row["name"]
    if kind == "scripted":
        responders = dict(_SCRIPTED_RESPONDERS)
        if scripted_responders:
            responders.update(scripted_responders)
        model = row["model"]  # scripted workers reuse `model` as responder name
        if not model:
            raise ValueError(
                f"scripted worker {wid!r} needs --model <responder name>; "
                f"available: {sorted(responders)}"
            )
        if model not in responders:
            raise ValueError(
                f"scripted worker {wid!r} references unknown responder "
                f"{model!r}; available: {sorted(responders)}"
            )
        return ScriptedWorker(wid, responder=responders[model], name=name)
    if kind == "openai":
        provider = row.get("provider")
        key = None
        if provider in {"ssh", "hf-endpoint"}:
            from ..servers import address, key_for

            if address(provider, row["endpoint"]) != row["endpoint"]:
                raise ValueError("Invalid server address")
            key = key_for(provider, row["credential_source"])
        elif provider:
            from ..cloud import PROVIDERS, credential

            if provider not in PROVIDERS or row["endpoint"] != PROVIDERS[provider].endpoint:
                raise ValueError("Cloud provider and endpoint do not match")
            key = credential(provider, row["credential_source"])
        return OpenAICompatWorker(
            wid,
            name=name,
            endpoint=row["endpoint"] or DEFAULT_ENDPOINT,
            model=row["model"] or "",
            api_key=key,
            ollama=bool(row.get("ollama")),
            provider=provider,
            est_cost_per_call=row["est_cost_per_call"] or 0.0,
        )
    if kind == "cli":
        cli_kind = row["model"] or "claude"  # scripted reuses model; cli uses it as kind
        return CLIWorker(
            wid,
            name=name,
            cmd_template=row["cmd_template"],
            cli_kind=cli_kind,
            est_cost_per_call=row["est_cost_per_call"],
        )
    raise ValueError(f"unknown worker kind: {kind}")


def registration_matches(store, row):
    """Recheck the selected service after waiting for a slot."""
    from .. import local_ollama

    current = store.get_worker(row["id"])
    if not current or any(
        current.get(key) != row.get(key)
        for key in (
            "kind",
            "model",
            "endpoint",
            "provider",
            "credential_source",
            "ollama",
            "reasoning",
            "est_cost_per_call",
            "enabled",
            "cmd_template",
        )
    ):
        return False
    try:
        local_ollama.validate(current)
    except ValueError:
        return False
    return True


def probe_registered(store, row, worker, *, slot=None):
    """Bind the probe and its receipt to the same registration."""

    def unchanged():
        return registration_matches(store, row)

    result = worker.test(slot=slot, authorized=unchanged)
    if row["provider"]:
        result["cost_usd"] = None
    with store.atomic():
        if not unchanged():
            raise ValueError("Worker registration changed during the test")
        store.record_worker_test(row["id"], result)
    return result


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
