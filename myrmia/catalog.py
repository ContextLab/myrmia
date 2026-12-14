"""Match live registry results against the target machine and recheck before setup."""

import os
from pathlib import Path
from urllib.parse import quote

from . import registry, servers
from .hardware import GIB, hardware
from .workers.openai_compat import OpenAICompatWorker, _get_json, _post_json


def _target(endpoint, service):
    if service == "ssh":
        info = servers.host_info(endpoint)
        if info["runtime"] == "absent" and (info["system"], info["arch"]) != ("Linux", "x86_64"):
            raise ValueError(
                "Start Ollama on this server first. Automatic installation requires x86_64 Linux."
            )
        return info
    if service not in ("1234", "11434") or endpoint != f"http://127.0.0.1:{service}/v1":
        raise ValueError("Downloads require the default LM Studio or Ollama port")
    folder = (
        "~/.lmstudio/models"
        if service == "1234"
        else os.getenv("OLLAMA_MODELS", "~/.ollama/models")
    )
    info = hardware(folder)
    models = _get_json(endpoint + "/models", timeout=5)
    installed = [row["id"] for row in models["data"]]
    if service == "1234":
        # LM Studio's API uses aliases. Match the actual repo and quant on disk.
        root = Path(folder).expanduser()
        for file in root.glob("*/*/**/*.gguf"):
            match = registry.QUANT.search(file.name)
            if match and "mmproj" not in file.name.lower():
                repo = "/".join(file.relative_to(root).parts[:2])
                installed.append(repo + ":" + match[1])
    return dict(info, runtime="running", installed=installed)


def fit(info, size, installed=False):
    """Allow context/cache headroom. Never add unified RAM to GPU memory."""
    reserve = 10 if info["runtime"] == "absent" else 3
    if not installed and size + reserve * GIB > info["disk"]:
        return None
    need = size * 1.10 + 4 * GIB
    gpus = sorted((gpu["free"] for gpu in info["gpus"]), reverse=True)
    for count in range(1, len(gpus) + 1):
        if need <= sum(gpus[:count]):
            return "1 GPU" if count == 1 else f"{count} GPUs"
    if need <= info["ram"]:
        return (
            "Unified memory"
            if info["system"] == "Darwin" and info["arch"] == "arm64"
            else "System RAM"
        )
    return None


def options(endpoint, body):
    service = body["service"]
    query = body.get("query", "").strip()
    if len(query) > 120:
        raise ValueError("Search for up to 120 characters.")
    info = _target(endpoint, service)
    lm = service == "1234"
    rows, failures = registry.search(lm, query)
    installed = {name.lower() for name in info["installed"]}
    result = []
    for name, size in rows:
        key = name.lower()
        present = key in installed
        if present and service != "ssh":
            continue
        route = fit(info, size, present)
        if route:
            result.append(dict(name=name, size=round(size / 1e9, 2), fit=route, installed=present))

    def rank(item):
        name = item["name"].lower()
        tag = name.split(":")[-1]
        preferred = tag == "q4_k_m" if lm else "-" not in tag and tag != "latest"
        exact = name == query.lower().replace(" ", ":")
        return (not exact, not preferred, item["fit"] == "System RAM", -item["size"])

    return dict(
        available=sorted(result, key=rank), hardware=info, matched=len(rows), failures=failures
    )


def install(endpoint, body):
    service = body["service"]
    if body.get("testOnly") and service != "ssh":
        raise ValueError("Test-only installation requires SSH. Use test_worker for local models.")
    root = endpoint[:-3]
    if body.get("job") and service == "1234" and endpoint == "http://127.0.0.1:1234/v1":
        job = body["job"]
        if not job.startswith("job_") or not job.replace("_", "").replace("-", "").isalnum():
            raise ValueError("Invalid download ID")
        data = _get_json(root + "/api/v1/models/download/status/" + quote(job, safe=""), timeout=15)
    else:
        if body.get("confirm") is not True:
            raise ValueError("Confirm the model download first.")
        model = body["model"]
        size = registry.verify(service == "1234", model)
        info = _target(endpoint, service)
        if info["runtime"] == "occupied":
            raise ValueError("Another service uses this port. Choose an unused port for Ollama.")
        if not fit(info, size, model in info["installed"]):
            raise ValueError(
                "Insufficient memory or disk space. Search again for a smaller variant."
            )
        if service == "ssh":
            if body.get("testOnly"):
                if model not in info["installed"]:
                    raise ValueError(
                        "This model is no longer installed. Search again to set it up."
                    )
                result = dict(reused=True)
            else:
                result = servers.host_info(endpoint, model)
            worker = OpenAICompatWorker("setup", endpoint=endpoint, model=model, provider="ssh")
            test = worker.test(timeout_s=300)
            if not test["ok"]:
                raise ValueError("Installed, but the worker test failed. " + test["error"])
            return dict(status="completed", model=model, reused=result["reused"], tested=True)
        if service == "11434":
            data = _post_json(root + "/api/pull", dict(model=model, stream=False), timeout=7200)
            if data.get("status") != "success":
                raise ValueError("Ollama pull failed. Check the local server log.")
            return dict(status="completed")
        repo, quant = model.split(":")
        data = _post_json(
            root + "/api/v1/models/download",
            dict(model=f"https://huggingface.co/{repo}", quantization=quant),
            timeout=60,
        )
    return dict(status=data["status"], job=data.get("job_id"), bytes=data.get("downloaded_bytes"))
