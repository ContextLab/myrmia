"""Local OpenJev Flash decisions. Only the weight download contacts Hugging Face."""

from __future__ import annotations

import hashlib
import http.client
import json
import math
import os
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from collections.abc import Mapping

from .hardware import GIB, hardware
from .workers.openai_compat import _get_json, _post_json

API = "http://127.0.0.1:11434/api/"
MODEL = "myrmia-openjev:flash-9b-q4"
REPO = "openjev/OpenJev-Flash-9B-GGUF"
REVISION = "a3acd96966b06c2f161209f888b66235029f9ac1"
FILE = "OpenJev-Flash-9B-Q4_K_M.gguf"
SHA = "6209cf51aec005b00cb80fdfef1b961adde57d5a8f181a377bd3882a4668b91d"
SIZE = 5629109120
_lock = threading.Lock()
_FAILURES = (
    OSError,
    ValueError,
    TypeError,
    KeyError,
    AttributeError,
    IndexError,
    http.client.HTTPException,
    OverflowError,
    subprocess.SubprocessError,
    RecursionError,
)


def _supported(info, installed):
    if info["system"] not in {"Darwin", "Linux"}:
        return False
    if not installed and info["disk"] < 2 * SIZE + 3 * GIB:
        return False
    return info["ram"] >= 10 * GIB or any(g["free"] >= 8 * GIB for g in info["gpus"])


def _blob():
    cache = Path.home() / ".cache/myrmia"
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    if hardware(cache)["disk"] < SIZE + 3 * GIB:
        raise ValueError("Insufficient download space")
    with tempfile.TemporaryFile(dir=cache) as tmp:
        deadline = time.monotonic() + 1800
        digest = hashlib.sha256()
        with urllib.request.urlopen(
            f"https://huggingface.co/{REPO}/resolve/{REVISION}/{FILE}", timeout=90
        ) as src:
            while chunk := src.read(1024 * 1024):
                if time.monotonic() > deadline:
                    raise TimeoutError("OpenJev download timed out")
                if tmp.tell() + len(chunk) > SIZE:
                    raise ValueError("Unexpected model size")
                tmp.write(chunk)
                digest.update(chunk)
        if tmp.tell() != SIZE or digest.hexdigest() != SHA:
            raise ValueError("Weight verification failed")
        tmp.seek(0)
        conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=300)
        try:
            conn.request(
                "POST", "/api/blobs/sha256:" + SHA, body=tmp, headers={"Content-Length": str(SIZE)}
            )
            if conn.getresponse().status not in (200, 201):
                raise ValueError("Ollama rejected the weights")
        finally:
            conn.close()


def _install():
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=10)
    try:
        conn.request("HEAD", "/api/blobs/sha256:" + SHA)
        status = conn.getresponse().status
    finally:
        conn.close()
    if status == 404:
        _blob()
    elif status != 200:
        raise ValueError("Ollama blob storage unavailable")
    result = _post_json(
        API + "create",
        dict(
            model=MODEL,
            files={FILE: "sha256:" + SHA},
            stream=False,
            license="OpenJev Flash 9B by OpenJev, CC BY-NC 4.0. https://huggingface.co/" + REPO,
        ),
        timeout=300,
    )
    if result.get("status") != "success":
        raise ValueError("Ollama could not import OpenJev")


def openjev_status(*, install: bool = False) -> str:
    """Check local support. Pass install=True to fetch verified weights when missing."""
    if os.getenv("MYRMIA_OPENJEV", "auto").lower() != "auto":
        return "disabled"
    if not _lock.acquire(blocking=False):
        return "installing"
    try:
        tags = _get_json(API + "tags", timeout=2)["models"]
        present = any(m["name"] == MODEL for m in tags)
        info = hardware(os.getenv("OLLAMA_MODELS") or "~/.ollama/models")
        if not _supported(info, present):
            if (
                not present
                or info["system"] not in ("Darwin", "Linux")
                or not any(
                    m["name"] == MODEL and m.get("context_length", 0) >= 4096
                    for m in _get_json(API + "ps", timeout=2)["models"]
                )
            ):
                return "insufficient capacity"
        if not present:
            if not install:
                return "available"
            _install()
        details = _post_json(API + "show", {"model": MODEL}, timeout=10)
        sources = [
            line[5:].strip()
            for line in details["modelfile"].splitlines()
            if line.startswith("FROM ")
        ]
        if (
            len(sources) != 1
            or Path(sources[0]).name != "sha256-" + SHA
            or details.get("remote_model")
            or details.get("remote_host")
        ):
            return "unexpected model"
        return "ready"
    except _FAILURES:
        return "unavailable"
    finally:
        _lock.release()


def _score(prompt, labels):
    from .submission import current

    payload = dict(
        model=MODEL,
        raw=True,
        stream=False,
        keep_alive="2m",
        prompt="<|im_start|>user\n"
        + prompt
        + "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n",
        logprobs=True,
        top_logprobs=20,
        options=dict(temperature=0, num_ctx=4096, num_predict=1),
    )
    session = current.get()
    try:
        if session:
            from .allocation import share
            from .admission import transmit, NotSent

            worker = {"endpoint": API.replace("/api/", "/v1")}
            window = min(90, share(session.remaining(), session.minimum + 2) or 90)
            queued = time.monotonic()
            until = queued + window
            with session.store.transport_slot(worker, window, lambda: False) as token:
                remaining = until - time.monotonic()
                if remaining <= 0:
                    raise ValueError("Helper queue deadline expired")
                role = {"kind": "classifier", "model": MODEL}
                with session.admission():
                    session.charge()
                    session.event(
                        "send",
                        role=role,
                        balance=session.planning_balance(),
                        source_version=session.source_version(),
                        provider="local",
                        queue_s=time.monotonic() - queued,
                        call="classifier",
                        payload=payload,
                        reservation=token,
                        timeout_s=remaining,
                    )
                started = time.monotonic()
                try:
                    data = transmit(
                        lambda timeout: _post_json(API + "generate", payload, timeout=timeout),
                        until,
                        session.remaining,
                        lambda: False,
                        lambda: session.unspent("classifier", role),
                    )
                except NotSent:
                    started = None
                    raise
                finally:
                    if started is not None:
                        session.event(
                            "service",
                            operation="classifier",
                            call="classifier",
                            elapsed_s=time.monotonic() - started,
                        )
        else:
            data = _post_json(API + "generate", payload, timeout=90)
    except Exception as exc:
        if session:
            session.event("transport_error", call="classifier", error=type(exc).__name__)
        raise
    if not isinstance(data, dict):
        if session:
            session.event("malformed", call="classifier")
        raise ValueError("Invalid classifier response")
    if session:
        session.event(
            "receive",
            call="classifier",
            model=data.get("model"),
            content=data.get("response"),
            tokens=data.get("eval_count"),
            usage=dict(
                prompt_tokens=data.get("prompt_eval_count"),
                completion_tokens=data.get("eval_count"),
            ),
        )
    if data["model"] != MODEL or not data["done"] or data["prompt_eval_count"] >= 4095:
        return "", None
    scores = {t["token"]: t["logprob"] for t in data["logprobs"][0]["top_logprobs"]}
    values = [scores[chr(65 + i)] / 1.07 for i in range(len(labels))]
    if not all(map(math.isfinite, values)):
        return "", None
    best = max(values)
    return labels[values.index(best)], 1 / sum(math.exp(v - best) for v in values)


def openjev_choice(question: str, options: Mapping[str, str]) -> tuple[str, float | None]:
    """Score 2–10 labeled options locally. Return ('', None) if unavailable or uncertain to parse.

    The first use can download 5.6 GB of CC BY-NC 4.0 weights. Set MYRMIA_OPENJEV=off
    to suppress both installation and inference. Scores need workload-specific calibration.
    """
    return _choice(question, options)[:2]


def _ready(install):
    from .submission import current
    from .admission import bounded
    from .allocation import share

    session = current.get()
    if not session:
        return openjev_status(install=install) == "ready"
    from .allocation import earlier_work

    if earlier_work(session):
        session.event("bypass", helper="OpenJev", reason="earlier queued work")
        return False
    # A prompt is never authorization for a multi-gigabyte helper install.
    try:
        return (
            bounded(
                lambda: openjev_status(install=False),
                min(5, share(session.remaining(), session.minimum + 2) or 5),
            )
            == "ready"
        )
    except TimeoutError:
        session.event("bypass", helper="OpenJev", reason="discovery cutoff")
        return False


def _choice(question, options, *, install=True):
    if (
        not isinstance(options, Mapping)
        or not isinstance(question, str)
        or not question.strip()
        or not 2 <= len(options) <= 10
        or any(not isinstance(s, str) or not s.strip() for pair in options.items() for s in pair)
    ):
        raise ValueError("Provide a question and two to ten named choices")
    state = json.dumps({"question": question}, ensure_ascii=False)
    listing = "\n".join(
        f"[{chr(65 + i)}] {label}: {description}"
        for i, (label, description) in enumerate(options.items())
    )
    prompt = f"State:\n{state}\n\nQuestion: Which option best answers the question?\nOptions:\n{listing}\n\nAnswer with the letter of the best option only."
    if len(prompt.encode()) > 3900 or "<|im_" in prompt or not _ready(install):
        return "", None, False
    from .submission import current

    session = current.get()
    before = session.used if session else 0
    try:
        return (*_score(prompt, list(options)), True)
    except _FAILURES:
        return "", None, session is None or session.used > before


def direct(label, score):
    return label == "direct" and score is not None and score >= 0.90


def assess(goal, *, install=True):
    return _choice(
        "How should a writer handle this request? " + goal,
        {
            "direct": "A single writer can answer this simple request directly.",
            "plan": "The request needs independent analyses or coordinated steps. Ask a planner.",
        },
        install=install,
    )
