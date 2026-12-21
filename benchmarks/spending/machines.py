import hashlib
import sys
import shutil
import time
import subprocess
import contextlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "base/benchmarks/twenty"))
from observe import rpc, dump, read, digest, ENDPOINT  # noqa: E402,F401
from launch import OPTIONS  # noqa: E402

SERVER = Path("/Applications/Ollama.app/Contents/Resources/llama-server")
BIG = next((Path.home() / ".lmstudio/models").rglob("Qwen4-35B-A3B-Q4_K_M.gguf"))
OM = Path.home() / ".ollama/models"
SMALL = (
    OM
    / "blobs"
    / read(OM / "manifests/registry.ollama.ai/library/llama3.2/3b")["layers"][0]["digest"].replace(
        ":", "-"
    )
)


def identity(path):
    with path.open("rb") as f:
        return dict(
            name=path.name,
            size=path.stat().st_size,
            mtime=path.stat().st_mtime_ns,
            sha=hashlib.file_digest(f, "sha256").hexdigest(),
        )


@contextlib.contextmanager
def service(p, model):
    import socket

    if shutil.disk_usage(p).free <= 20_000_000_000:
        raise RuntimeError("Insufficient free space for a new server")
    frozen = read(ROOT / "hardware.json")
    key = "big" if model == BIG else "small"
    if model not in (BIG, SMALL):
        raise ValueError("Unregistered model")
    # These reads are outside the measured Client window. Keep the receipt
    # even if an unrelated update replaced the executable between windows.
    pinned = {key: identity(model), "server": identity(SERVER)}
    dump(p / "identity.json", pinned)
    if any(pinned[k] != frozen[k] for k in pinned):
        raise RuntimeError("Model or server identity changed before launch")
    with socket.socket() as s:
        assert s.connect_ex(("127.0.0.1", 18543)) != 0
    with (p / "server.log").open("xb") as log:
        proc = subprocess.Popen([str(SERVER), "-m", str(model), *OPTIONS], stdout=log, stderr=log)
        try:
            start = time.monotonic()
            while time.monotonic() - start < 250 and proc.poll() is None:
                try:
                    if rpc("/health")["status"] == "ok":
                        break
                except (ValueError, RuntimeError, OSError):
                    pass
                time.sleep(0.5)
            else:
                raise RuntimeError("local service failed " + str(proc.poll()))
            data = rpc("/v1/models")["data"]
            dump(p / "setup.json", dict(models=data, load=time.monotonic() - start, pid=proc.pid))
            assert len(data) == 1 and data[0]["id"] == str(model)
            yield
        finally:
            proc.terminate()
            try:
                proc.wait(30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    dump(
        ROOT / "hardware.json",
        dict(
            server=identity(SERVER),
            big=identity(BIG),
            small=identity(SMALL),
            options=OPTIONS,
            hardware=subprocess.check_output(
                ["sysctl", "machdep.cpu.brand_string", "hw.memsize", "hw.ncpu"]
            ).decode(),
            python=sys.version,
        ),
    )
