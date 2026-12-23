"""Single-use macOS Ollama process for the dedicated worker experiment."""

from contextlib import contextmanager, ExitStack, closing
import ctypes
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

from benchmarks import queued_trial as trial
from myrmia.admission import Pool
from myrmia.file_sets import unique

HOST = "127.0.0.1"
VERSION = "0.40.25"
COMPAT = "a1a9a56be0082ca72cc8ba69abbd7feb3a652bc856b8d937d3dde55f77f6f0ec"
TAG = "library/" + trial.MODEL.replace(":", "/")
GIB = 2**30


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def inventory(root):
    old = root / "manifests/registry.ollama.ai" / TAG
    new = root / "manifests-v2/ollama.com" / TAG
    blobs = {}
    for src, digest in [(old, COMPAT), (new, trial.DIGEST)]:
        data = src.read_bytes()
        require(trial.digest(data) == digest, "Unexpected local manifest")
        info = json.loads(data, object_pairs_hook=unique)
        for item in [*info["layers"], info["config"]]:
            require(re.fullmatch("sha256:[0-9a-f]{64}", item["digest"]), "Invalid blob ID")
            blob = root / "blobs" / item["digest"].replace(":", "-")
            require(
                blob.is_file() and not blob.is_symlink() and blob.stat().st_size == item["size"],
                "Missing or incomplete blob",
            )
            blobs[blob] = item["size"]
    target = root / "blobs" / ("sha256-" + trial.DIGEST)
    require(
        target in blobs
        and new.is_symlink()
        and new.resolve() == target.resolve()
        and not old.is_symlink(),
        "Unexpected manifest layout",
    )
    return old, new, target, blobs


def clone_store(source, dest):
    old, new, target, blobs = inventory(source)
    clonefile = ctypes.CDLL(None, use_errno=True).clonefile
    clonefile.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
    clonefile.restype = ctypes.c_int
    for src in [old, *blobs]:
        dst = dest / src.relative_to(source)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if clonefile(os.fsencode(src), os.fsencode(dst), 0) != 0:
            raise OSError(ctypes.get_errno(), "Private clone unavailable")
        require(not dst.samefile(src), "Expected private clone")
    link = dest / new.relative_to(source)
    link.parent.mkdir(parents=True)
    link.symlink_to(os.path.relpath(dest / target.relative_to(source), link.parent))
    inventory(dest)
    return dict(blobs=len(blobs), bytes=sum(blobs.values()))


def resources(folder):
    ram = int(trial.command("sysctl", "-n", "hw.memsize"))
    vm = trial.command("vm_stat")
    wired = int(re.search(r"Pages wired down:\s+(\d+)", vm)[1])
    page = int(re.search(r"page size of (\d+) bytes", vm)[1])
    return dict(
        disk=shutil.disk_usage(folder).free,
        unwired=ram - wired * page,
        memory=int(re.search(r"(\d+)%", trial.command("memory_pressure", "-Q"))[1]),
    )


def headroom(stats, *, loading=False):
    require(stats["disk"] >= 20 * GIB, "Insufficient free disk")
    require(stats["memory"] >= 15, "Low memory reserve")
    if loading:
        require(
            stats["memory"] >= 42 and stats["unwired"] >= 40 * GIB,
            "Insufficient memory for cold preload",
        )


def sockets(port, state):
    info = subprocess.run(
        ["/usr/sbin/lsof", "-nP", "-Fpn", "-iTCP:" + str(port), "-sTCP:" + state],
        capture_output=True,
        text=True,
        timeout=5,
    )
    # lsof also tries to stat the Time Machine SMB volume during a TCP-only query.
    warning = r"lsof: WARNING: can't stat\(\) smbfs file system /Volumes/\.timemachine/[^\n]+\n\s+Output information may be incomplete\.\n\s+assuming \"dev=[0-9a-f]+\" from mount table\n"
    require(not info.stderr or re.fullmatch(warning, info.stderr), "Cannot verify local sockets")
    require(info.returncode == (0 if info.stdout else 1), "Socket inspection failed")
    return [v for v in info.stdout.splitlines() if not v.startswith("f")]


def lanes(home, endpoint):
    base = home / ".cache/myrmia/service"
    prefix = trial.digest(endpoint.encode()) + "."
    return {base / (prefix + "0")} | {p for p in base.glob(prefix + "*") if p.suffix[1:].isdigit()}


def reserve(stack, path):
    fd = stack.enter_context(Pool(path).reserve())
    require(not os.fstat(fd).st_size, "Unresolved lease")
    return fd


class Server:
    def __init__(self, port, folder, client_home, home, stack):
        self.port = port
        self.endpoint = f"http://{HOST}:{port}/v1"
        self.folder = folder
        self.client_home = client_home
        self.home = home
        self.locked = {p: reserve(stack, p) for p in lanes(home, self.endpoint)}
        self.process = None

    def owner(self):
        require(self.process.poll() is None, "Private server exited")
        require(
            sockets(self.port, "LISTEN") == [f"p{self.process.pid}", f"n{HOST}:{self.port}"],
            "Unexpected listener",
        )
        require(lanes(self.home, self.endpoint) == set(self.locked), "Service lanes changed")
        for path, fd in self.locked.items():
            require(
                os.path.samestat(os.fstat(fd), path.stat()) and not os.fstat(fd).st_size,
                "Service lease changed",
            )

    def idle(self):
        self.owner()
        require(not sockets(self.port, "ESTABLISHED"), "Other client connected")
        self.client_idle()

    def client_idle(self):
        with ExitStack() as locks:
            for path in lanes(self.client_home, self.endpoint):
                if path.exists():
                    reserve(locks, path)

    def control(self, route, payload=None):
        self.owner()
        with closing(HTTPConnection(HOST, self.port, timeout=180 if payload else 5)) as conn:
            if payload is None:
                conn.request("GET", "/api/" + route)
            else:
                conn.request(
                    "POST",
                    "/api/" + route,
                    json.dumps(payload),
                    {"Content-Type": "application/json"},
                )
            with conn.getresponse() as result:
                require(result.status == 200, "Ollama control request failed")
                return json.loads(result.read(), object_pairs_hook=unique)

    def snapshot(self, *, loaded):
        self.idle()
        version = self.control("version")
        tags = self.control("tags")["models"]
        active = self.control("ps")["models"]
        require(version == {"version": VERSION}, "Unexpected service version")
        require(
            len(tags) == 1 and tags[0]["name"] == trial.MODEL and tags[0]["digest"] == trial.DIGEST,
            "Wrong installed model",
        )
        if loaded:
            verify_active(active)
        else:
            require(active == [], "Unexpected preloaded model")
        self.idle()
        stats = resources(self.folder)
        headroom(stats)
        return dict(version=version, installed=tags[0], active=active, resources=stats)


def verify_active(active):
    require(len(active) == 1, "Expected one model")
    m = active[0]
    require(
        m["name"] == m.get("model", m["name"]) == trial.MODEL
        and m["digest"] == trial.DIGEST
        and m["context_length"] == 262144,
        "Wrong active model or context",
    )


def members(process):
    """Verify the process group and session even after the leader exits."""
    leader = process.pid
    exited = process.poll() is not None
    group = subprocess.run(
        ["/usr/bin/pgrep", "-g", str(leader), "."], capture_output=True, text=True, timeout=5
    )
    require(
        group.returncode == (0 if group.stdout else 1) and not group.stderr,
        "Cannot inspect private group",
    )
    pids = {int(pid) for pid in group.stdout.splitlines()}
    if not exited:
        pids.add(leader)
    require(not exited or leader not in pids, "Private server PID reused")
    live = set()
    for pid in pids:
        try:
            require(
                os.getpgid(pid) == leader and os.getsid(pid) == leader, "Unexpected session member"
            )
        except ProcessLookupError:
            continue
        live.add(pid)
    return live


def stop(process, port):
    for sig, seconds in [(signal.SIGTERM, 12), (signal.SIGKILL, 5)]:
        if not members(process):
            break
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            break
        until = time.monotonic() + seconds
        while time.monotonic() < until and members(process):
            time.sleep(0.1)
    process.wait(timeout=5)
    require(not members(process), "Private runner still alive")
    require(not sockets(port, "LISTEN"), "Listener still active")


@contextmanager
def managed(server, **options):
    # Defer a signal until Popen returns the process handle. Unwind a timed-out
    # launcher through the same shutdown path as a rejected observation.
    pending = False

    def interrupt(signum, frame):
        nonlocal pending
        pending = True
        if server.process is not None:
            raise KeyboardInterrupt

    with ExitStack() as stack:
        for sig in (signal.SIGINT, signal.SIGTERM):
            stack.callback(signal.signal, sig, signal.signal(sig, interrupt))
        try:
            server.process = subprocess.Popen(
                ["/usr/local/bin/ollama", "serve"], start_new_session=True, **options
            )
            if pending:
                raise KeyboardInterrupt
            yield
        finally:
            for sig in (signal.SIGINT, signal.SIGTERM):
                signal.signal(sig, signal.SIG_IGN)
            if server.process is not None:
                stop(server.process, server.port)
                server.client_idle()


@contextmanager
def isolated(folder):
    require(sys.platform == "darwin", "This experiment uses APFS clonefile on macOS")
    headroom(resources(folder))
    with tempfile.TemporaryDirectory(dir=folder) as temp, ExitStack() as stack:
        base = Path(temp).resolve()
        store = base / "models"
        client_home = folder / "client-home"
        client_home.mkdir(mode=0o700)
        home = Path.home()
        trial.save(folder / "clones.json", clone_store(home / ".ollama/models", store))
        env = dict(
            HOME=str(base),
            PATH="/usr/bin:/bin:/usr/sbin:/sbin",
            TMPDIR=str(base),
            OLLAMA_MODELS=str(store),
            OLLAMA_NO_CLOUD="1",
            OLLAMA_NOPRUNE="1",
            OLLAMA_NUM_PARALLEL="1",
            OLLAMA_MAX_LOADED_MODELS="1",
            OLLAMA_CONTEXT_LENGTH="262144",
        )
        log = stack.enter_context((folder / "ollama.log").open("xb"))
        with socket.socket() as sock:
            sock.bind((HOST, 0))
            port = sock.getsockname()[1]
            server = Server(port, folder, client_home, home, stack)
            env["OLLAMA_HOST"] = f"{HOST}:{port}"
        with managed(
            server,
            cwd=base,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
        ):
            deadline = time.monotonic() + 25
            while not sockets(port, "LISTEN"):
                require(
                    server.process.poll() is None and time.monotonic() < deadline, "Startup failed"
                )
                time.sleep(0.15)
            server.owner()
            yield server
    require(not base.exists(), "Temporary model store was not removed")


def cold(folder):
    """No preload and no question. Verify startup and cleanup in isolation."""
    folder.mkdir(mode=0o700, parents=True)
    with isolated(folder) as server:
        before = server.snapshot(loaded=False)
        trial.save(folder / "service.json", dict(endpoint=server.endpoint, **before))
    trial.save(folder / "closed.json", dict(no_preload=True, clean=True))


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 2:
        raise SystemExit("Specify a fresh directory for the cold startup check")
    cold(Path(sys.argv[1]).resolve())
