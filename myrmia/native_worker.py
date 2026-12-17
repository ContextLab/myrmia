"""Private native worker process. Optional dependencies are provisioned on first use."""

import json
import mmap
import os
from pathlib import Path
import shutil
import signal
import time
import socket
import subprocess
import sys
import tempfile
import threading

from .delivery import canonical
from .native import BUILD, Runtime, WEIGHTS, require, checksum

BINDING = "llama-cpp-python==0.3.16"


def weights(permit=lambda: None):
    """Reuse a local model or fetch exactly the selected immutable public blob."""
    if "MYRMIA_GGUF" in os.environ:
        return Path(os.environ["MYRMIA_GGUF"])
    installed = Path.home() / ".ollama/models/blobs" / ("sha256-" + WEIGHTS)
    if installed.is_file():
        return installed
    model = Path.home() / ".cache/myrmia/models" / (WEIGHTS + ".gguf")
    if not model.is_file():
        from urllib.request import urlopen

        model.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=model.parent) as tmp:
            candidate = Path(tmp) / "download"
            url = "https://registry.ollama.ai/v2/library/llama3.2/blobs/sha256:" + WEIGHTS
            permit()
            try:
                with urlopen(url, timeout=90) as response, candidate.open("wb") as f:
                    while block := response.read(1024**2):
                        permit()
                        require(f.tell() + len(block) <= 2_100_000_000, "Unexpected model size")
                        f.write(block)
            except OSError as exc:
                raise ValueError(
                    f"On-demand Llama download failed ({exc}). Retry or set MYRMIA_GGUF."
                ) from exc
            require(checksum(candidate) == WEIGHTS, "Unexpected downloaded model digest")
            permit()
            candidate.replace(model)
    return model


def ready(path):
    package = path / "llama_cpp"
    return all((package / file).is_file() for file in ("__init__.py", "llama_cpp.py")) and any(
        f.is_file() and f.stat().st_size > 0 for f in (package / "lib").glob("libllama.*")
    )


def provision(permit=lambda: None):
    if (Path.home() / ".lmstudio/extensions/backends" / BUILD).is_dir():
        return None
    root = Path.home() / ".cache" / "myrmia" / "runtimes"
    target = root / (BINDING + "-" + sys.implementation.cache_tag)
    if not ready(target):
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            cmd = (
                ["uv", "pip", "install", "--python", sys.executable]
                if shutil.which("uv")
                else [sys.executable, "-m", "pip", "install"]
            )
            permit()
            with subprocess.Popen(
                cmd + ["--target", tmp + "/site", BINDING],
                start_new_session=True,
                env={**os.environ, "CMAKE_ARGS": "-DGGML_METAL=OFF -DGGML_CUDA=OFF"},
            ) as process:
                deadline = time.monotonic() + 1800
                try:
                    while process.poll() is None:
                        permit()
                        require(time.monotonic() < deadline, "On-demand installation timed out")
                        time.sleep(0.2)
                    require(process.returncode == 0, "On-demand installation failed")
                except BaseException:
                    if process.poll() is None:
                        try:
                            os.killpg(process.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    raise
            permit()
            import fcntl

            staged = Path(tmp) / "site"
            require(ready(staged), "On-demand installer returned an incomplete runtime")
            with (root / ".publish").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                permit()
                if not ready(target):
                    if target.exists():
                        target.rename(root / ("incomplete-" + str(time.time_ns())))
                    staged.rename(target)
            require(ready(target), "Published runtime is incomplete")
    return str(target)


class Worker:
    """An isolated process with a private RPC channel per context. No network listener."""

    def __init__(self, context, slots, key, permit=lambda: None, *, pool=None):
        permit()
        path = weights(permit)
        permit()
        binding = provision(permit)
        permit()
        env = dict(os.environ, MYRMIA_GGUF=str(path))
        env.pop("LLAMA_CPP_LIB_PATH", None)
        if binding:
            env["MYRMIA_BINDINGS"] = binding
        else:
            env.pop("MYRMIA_BINDINGS", None)
        channels = [socket.socketpair() for _ in range(slots)]
        self.peers = [s for s, _ in channels]
        self.locks = [threading.Lock() for _ in channels]
        self.streams = [s.makefile("rwb") for s in self.peers]
        self.context = context
        self.slots = slots
        self.flag = tempfile.TemporaryFile()
        self.flag.truncate(1)
        self.cancelled = mmap.mmap(self.flag.fileno(), 1)
        fds = [self.flag.fileno()] + [c.fileno() for _, c in channels]
        from contextlib import ExitStack

        self.reservations = ExitStack()
        with ExitStack() as lifetime:
            lease = [] if pool is None else [lifetime.enter_context(pool.reserve())]
            self.proc = subprocess.Popen(
                [sys.executable, "-m", "myrmia.native_worker", str(context), *map(str, fds)],
                env=env,
                pass_fds=fds + lease,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self.reservations = lifetime.pop_all()
        for _, c in channels:
            c.close()
        try:
            self.identity, self.epoch = self.send(0, "init", key.hex())
            permit()
        except BaseException:
            self.close()
            raise

    def send(self, slot, op, arg):
        with self.locks[slot]:
            self.peers[slot].settimeout(600)
            f = self.streams[slot]
            f.write(canonical([op, arg]) + b"\n")
            f.flush()
            data = f.readline(16 * 1024 * 1024)
            require(
                data and data.endswith(b"\n"), "Native process unavailable. Start a new reading."
            )
            result = json.loads(data)
            if "error" in result:
                raise ValueError(result["error"])
            return result["value"]

    def prepare(self, text, limit):
        return self.send(0, "prepare", [text, limit])

    def encode(self, text):
        return self.send(0, "encode", text)

    def infer(self, slot, request):
        try:
            return self.send(slot, "infer", request)
        except (OSError, EOFError):
            self.close()
            raise

    def cancel(self):
        if not self.cancelled.closed:
            self.cancelled[0] = 1

    def resume(self):
        self.cancelled[0] = 0

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait()
        self.reservations.close()
        self.cancelled.close()
        self.flag.close()
        for f in self.streams + self.peers:
            f.close()


def check_deadline(request):
    for name, clock in (
        ("deadline_ns", time.time_ns),
        ("monotonic_deadline_ns", time.monotonic_ns),
    ):
        if name in request:
            require(clock() < request[name], "Raise the elapsed time limit to resume")


def serve():
    context = int(sys.argv[1])
    cancelled = mmap.mmap(int(sys.argv[2]), 1)

    def permit():
        require(not cancelled[0], "Reading stopped")

    peers = [socket.socket(fileno=int(i)) for i in sys.argv[3:]]
    runtime = None

    def channel(slot):
        nonlocal runtime
        with peers[slot].makefile("rwb") as f:
            for line in f:
                try:
                    op, arg = json.loads(line)
                    if op == "init" and slot == 0 and runtime is None:
                        runtime = Runtime(context, len(peers), bytes.fromhex(arg))
                        value = [runtime.identity, runtime.epoch]
                    elif op == "encode":
                        permit()
                        value = runtime.encode(arg)
                    elif op == "prepare":
                        permit()
                        value = runtime.prepare(*arg)
                    elif op == "infer":

                        def admitted():
                            permit()
                            check_deadline(arg)

                        admitted()
                        value = runtime.infer(slot, arg, admitted)
                    else:
                        raise ValueError("Invalid native operation")
                    result = {"value": value}
                except Exception as exc:
                    result = {"error": str(exc)}
                f.write(canonical(result) + b"\n")
                f.flush()

    for i in range(1, len(peers)):
        threading.Thread(target=channel, args=(i,), daemon=True).start()
    channel(0)


if __name__ == "__main__":
    serve()
