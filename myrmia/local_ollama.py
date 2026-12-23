"""Explicit local Ollama service identity, separate from port-based defaults."""

import os
import re


def validate(worker):
    """Check the stored opt-in before resolving credentials or using the service."""
    if not worker.get("ollama"):
        return
    endpoint = worker.get("endpoint")
    model = worker.get("model")
    match = isinstance(endpoint, str) and re.fullmatch(
        r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/v1", endpoint
    )
    if not match or int(match[1]) in (1234, 11434) or int(match[1]) > 65535:
        raise ValueError("Explicit Ollama requires http://127.0.0.1:PORT/v1 on a nondefault port")
    if (
        worker["ollama"] != 1
        or worker.get("kind") != "openai"
        or worker.get("provider") is not None
        or worker.get("credential_source") is not None
        or worker.get("est_cost_per_call") != 0
        or worker.get("reasoning", "auto") != "auto"
        or (os.getenv("MYRMIA_API_ENDPOINT") == endpoint and os.getenv("MYRMIA_API_KEY"))
    ):
        raise ValueError(
            "Explicit Ollama requires an unpriced local worker without credentials and automatic reasoning"
        )
    from .workers.openai_compat import local_chat_model

    if (
        not isinstance(model, str)
        or model.strip() != model
        or not local_chat_model(model)
        or model.lower().endswith(".gguf")
    ):
        raise ValueError("Specify the loaded Ollama model name without a GGUF filename")


def window(worker, data):
    """Never infer a window from a different or partially loaded model."""
    models = data.get("models") if isinstance(data, dict) else None
    if not isinstance(models, list) or len(models) != 1 or not isinstance(models[0], dict):
        raise ValueError("Expected exactly one loaded Ollama model")
    item = models[0]
    size = item.get("context_length")
    if item.get("name") != worker["model"] or item.get("model", item["name"]) != worker["model"]:
        raise ValueError("Loaded Ollama model does not match the selected worker")
    if type(size) is not int or size <= 0:
        raise ValueError("Unknown active Ollama context length")
    return size


def active(worker, fetch, timeout=3, stopped=lambda: False):
    from http.client import HTTPException
    from .admission import metadata

    validate(worker)
    try:
        data = metadata(
            fetch,
            worker["endpoint"][:-3] + "/api/ps",
            timeout=min(timeout, 3),
            remaining=worker.get("_remaining"),
            stopped=stopped,
        )
    except (OSError, HTTPException, ValueError, RecursionError) as exc:
        raise ValueError("Cannot verify the dedicated Ollama service") from exc
    return window(worker, data)
