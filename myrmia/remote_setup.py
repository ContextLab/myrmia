"""Account-local Ollama bootstrap. Executed via SSH stdin on Linux (Python 3.6+)."""

import fcntl
import hashlib
import json
import os
import platform
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

VERSION = "0.40.22"
ARCHIVE = "ollama-linux-amd64.tar.zst"
SHA256 = "6145ff43ff5238ad5ff4ddec271f45ab87e6f068dd6be8c288b95417e78c4bc2"
ROOT = Path.home() / ".local/share/myrmia/ollama"
_legacy = Path.home() / ".local/share/sippy/ollama"
if not ROOT.exists() and _legacy.is_dir():
    ROOT = _legacy


def _extract(archive, stage):
    if shutil.which("zstd"):
        subprocess.check_call(["tar", "--zstd", "-xf", str(archive), "-C", stage])
        return
    uv = shutil.which("uv") or str(Path.home() / ".local/bin/uv")
    if not os.path.isfile(uv):
        raise ValueError("Install zstd or uv on the remote host first.")
    with archive.open("rb") as src:
        with subprocess.Popen(
            [
                uv,
                "run",
                "--no-project",
                "--python",
                "3.12",
                "--with",
                "zstandard==0.25.0",
                "python",
                "-c",
                "import sys,zstandard; zstandard.ZstdDecompressor().copy_stream(sys.stdin.buffer,sys.stdout.buffer)",
            ],
            stdin=src,
            stdout=subprocess.PIPE,
        ) as decoder:
            subprocess.check_call(["tar", "-xf", "-", "-C", stage], stdin=decoder.stdout)
            if decoder.wait():
                raise ValueError("Could not decompress Ollama.")


def _runtime():
    prefix = ROOT / VERSION
    binary = prefix / "bin/ollama"
    if binary.is_file():
        return binary
    if (platform.system(), platform.machine()) != ("Linux", "x86_64"):
        raise ValueError(
            "New installations require Linux x86_64. You can also start Ollama yourself."
        )
    archive = ROOT / ("ollama-" + VERSION + ".tar.zst.part")
    if not archive.exists():
        url = "https://github.com/ollama/ollama/releases/download/v" + VERSION + "/" + ARCHIVE
        with tempfile.TemporaryDirectory(dir=str(ROOT)) as temp:
            path = Path(temp, ARCHIVE)
            subprocess.check_call(
                ["curl", "-fsSL", "--proto", "=https", "--max-time", "900", "-o", str(path), url]
            )
            path.rename(archive)
    digest = hashlib.sha256()
    with archive.open("rb") as f:
        for chunk in iter(lambda: f.read(1024**2), b""):
            digest.update(chunk)
    if digest.hexdigest() != SHA256:
        archive.unlink()
        raise ValueError("Ollama release checksum mismatch. Nothing installed.")
    with tempfile.TemporaryDirectory(dir=str(ROOT)) as temp:
        _extract(archive, temp)
        if not os.access(os.path.join(temp, "bin", "ollama"), os.X_OK):
            raise ValueError("Incomplete Ollama archive.")
        os.rename(temp, str(prefix))
    archive.unlink()
    return binary


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _request(port, path, payload=None, timeout=5):
    url = "http://127.0.0.1:%d/api/" % port + path
    req = urllib.request.Request(
        url, json.dumps(payload).encode() if payload else None, {"Content-Type": "application/json"}
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    with opener.open(req, timeout=timeout) as response:
        return json.load(response)


def _listening(port):
    with socket.socket() as sock:
        sock.settimeout(2)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def inspect_service(port):
    if not _listening(port):
        return dict(
            runtime="stopped" if (ROOT / VERSION / "bin/ollama").exists() else "absent",
            installed=[],
        )
    try:
        if _request(port, "version").get("version"):
            return dict(
                runtime="running", installed=[m["name"] for m in _request(port, "tags")["models"]]
            )
    except (OSError, ValueError, KeyError, AttributeError):
        pass
    return dict(runtime="occupied", installed=[])


def _start(port):
    if port < 1024:
        raise ValueError("Choose an unused port above 1023.")
    binary = _runtime()
    env = dict(
        os.environ,
        OLLAMA_HOST="127.0.0.1:%d" % port,
        OLLAMA_MODELS=str(ROOT / "models"),
        OLLAMA_NO_CLOUD="1",
        OLLAMA_KEEP_ALIVE="1m",
        OLLAMA_CONTEXT_LENGTH="8192",
    )
    with (ROOT / "server.log").open("ab") as log:
        proc = subprocess.Popen(
            [str(binary), "serve"],
            env=env,
            cwd=str(ROOT),
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
        )
    for _ in range(120):
        if proc.poll() is not None:
            break
        if _listening(port) and inspect_service(port)["runtime"] == "running":
            (ROOT / ("%d.pid" % port)).write_text(str(proc.pid))
            return
        time.sleep(0.5)
    raise ValueError("Ollama startup failed. Check the runtime server.log.")


def setup(port, model):
    os.umask(0o077)
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (ROOT / "setup.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Another setup is running. Try again when it finishes.")
        info = inspect_service(port)
        if info["runtime"] == "occupied":
            raise ValueError(
                "Another service uses this port. Choose an unused port or an Ollama server."
            )
        if info["runtime"] != "running":
            _start(port)
            info = inspect_service(port)
        if info["runtime"] != "running":
            raise ValueError("The remote server did not become ready.")
        if model is None:
            return
        reused = model in info["installed"]
        if not reused:
            result = _request(port, "pull", dict(model=model, stream=False), timeout=7200)
            if result.get("status") != "success":
                raise ValueError("Ollama pull failed.")
        return dict(model=model, reused=reused)


def _cached():
    """List weight-bearing caches under this account only. A cache may be incomplete."""
    home = Path.home()
    hub = Path(os.environ.get("HF_HOME", str(home / ".cache/huggingface"))) / "hub"
    hub = Path(os.environ.get("HF_HUB_CACHE", str(hub)))
    rows = set()
    for repo in hub.glob("models--*"):
        if any(
            file.is_file()
            for file in repo.glob("snapshots/*/*")
            if file.suffix in (".safetensors", ".bin", ".gguf")
        ):
            rows.add(("Hugging Face", repo.name[8:].replace("--", "/")))
    for repo in (home / ".lmstudio/models").glob("*/*"):
        if any(repo.glob("**/*.gguf")):
            rows.add(("LM Studio", repo.parent.name + "/" + repo.name))
    for location in (
        ROOT / "models",
        Path(os.environ.get("OLLAMA_MODELS", str(home / ".ollama/models"))),
    ):
        for file in (location / "manifests/registry.ollama.ai/library").glob("*/*"):
            if file.is_file():
                rows.add(("Ollama", file.parent.name + ":" + file.name))
    return sorted(rows)


def _served(port):
    if not _listening(port):
        return []
    try:
        url = "http://127.0.0.1:%d/v1/models" % port
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        with opener.open(url, timeout=3) as response:
            data = json.loads(response.read(2000000))
        return [m["id"] for m in data["data"] if isinstance(m["id"], str)]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def inventory(requested, provision, measure):
    """Check known model endpoints and select a user-owned or unused setup port."""
    saved = sorted(
        int(p.stem) for p in ROOT.glob("*.pid") if p.stem.isdigit() and 1024 <= int(p.stem) <= 65535
    )
    ports = list(
        dict.fromkeys(([requested] if requested else []) + saved + [21434, 11434, 1234, 8000, 8080])
    )
    services = {}
    for port in ports:
        models = _served(port)
        if models:
            services[port] = models
    # A known, running Myrmia instance takes precedence over a new installation.
    selected = requested
    if not selected:
        for port in saved:
            if _listening(port) and inspect_service(port)["runtime"] == "running":
                selected = port
                break
    if not selected:
        selected = next((p for p in saved + [21434] if not _listening(p)), None) or _free_port()
    if provision:
        setup(selected, None)
        services[selected] = _served(selected)
    info = inspect_service(selected)
    cached = [
        (source, name)
        for source, name in _cached()
        if not any(name in models for models in services.values())
    ]
    return dict(
        port=selected,
        runtime=info["runtime"],
        services=services,
        cached=cached,
        hardware=measure(ROOT),
    )
