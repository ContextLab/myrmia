"""Two local synthetic probes. No papers or answer keys are loaded."""

from contextlib import contextmanager
import errno
import hashlib
import http.client
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import threading
import time

from .paper_transport import Guard, reconcile, require

SERVER = Path("/Applications/Ollama.app/Contents/Resources/llama-server")
SERVER_SHA = "8ce2fe0554b59b5071d72e59d6f91ff28f82011d30e5ab1fa9294e11d2bdbf7b"
MODEL_SHA = "dde5aa3fc5ffc17176b5e8bdc82f587b24b2678c6c66101bf7da77af9f7ccdff"
MODEL = Path.home() / ".ollama/models/blobs" / ("sha256-" + MODEL_SHA)
PORT = 18543
OPTIONS = [
    "--no-cache-prompt",
    "--host",
    "127.0.0.1",
    "--port",
    str(PORT),
    "-c",
    "4096",
    "-t",
    "8",
    "-ngl",
    "0",
    "--device",
    "none",
    "--no-warmup",
    "-np",
    "1",
    "--no-context-shift",
]
PROBES = [
    [dict(role="user", content="Reply with just the word green.")],
    [
        dict(role="user", content="Which café is open? Reply with the name only."),
        dict(role="assistant", content='MYRMIA {"read":0}'),
        dict(role="user", content='{"text":"Café Étoile is open."}'),
    ],
]


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(2**20), b""):
            h.update(chunk)
    return h.hexdigest()


def save(path, data):
    with path.open("x") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


ARGV = [str(SERVER), "-m", str(MODEL), *OPTIONS]


def manifest():
    import psutil

    require(psutil.__version__ == "7.2.2", "Use the pinned observer")
    root = Path(__file__).resolve().parents[2]
    paths = [
        "plans/allocation/paper-access.md",
        "benchmarks/spending/paper_transport.py",
        "benchmarks/spending/probe_transport.py",
        "tests/test_paper_transport.py",
    ]
    require(sha(SERVER) == SERVER_SHA and sha(MODEL) == MODEL_SHA, "Binary changed")
    return dict(
        revision=subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
        ).strip(),
        scripts={name: sha(root / name) for name in paths},
        observer=psutil.__version__,
        argv_sha256=hashlib.sha256(json.dumps(ARGV).encode()).hexdigest(),
        server=SERVER_SHA,
        model=MODEL_SHA,
        options=OPTIONS,
        python=sys.version,
        messages=PROBES,
    )


def owns_port(pid):
    import psutil

    listeners = [
        c.laddr for c in psutil.Process(pid).net_connections("tcp") if c.status == "LISTEN"
    ]
    return listeners == [("127.0.0.1", PORT)]


def endpoint(process, deadline, folder):
    sequence = 0

    def rpc(path, data=None):
        nonlocal sequence
        require(time.monotonic() < deadline, "Expired")
        require(process.poll() is None and owns_port(process.pid), "Listener changed")
        sequence += 1
        prefix = folder / f"wire-{sequence:02}"
        raw = None if data is None else json.dumps(data).encode()
        save(prefix.with_suffix(".json"), dict(path=path, method="GET" if raw is None else "POST"))
        if raw is not None:
            with prefix.with_suffix(".request").open("xb") as f:
                f.write(raw)
        left = deadline - time.monotonic()
        require(left > 0 and process.poll() is None, "Server unavailable")
        c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=left)
        try:
            if data is None:
                c.request("GET", path)
            else:
                if path == "/v1/chat/completions":
                    from myrmia.admission import before_post

                    c.timeout = before_post(deadline - time.monotonic())
                    require(c.timeout > 0, "Expired before generation")
                c.request("POST", path, raw, {"Content-Type": "application/json"})
            response = c.getresponse()
            save(prefix.with_suffix(".status"), response.status)
            with prefix.with_suffix(".response").open("xb") as f:
                try:
                    body = response.read()
                except http.client.IncompleteRead as exc:
                    f.write(exc.partial)
                    raise
                f.write(body)
            require(response.status == 200, f"{path} returned {response.status}")
            require(time.monotonic() < deadline, "Reply too late")
            return json.loads(body)
        finally:
            c.close()

    return rpc


def check_port(folder, deadline, *, handoff):
    """Wait only for a new, exclusive prelaunch bind after the previous arm closed."""
    start = time.monotonic()
    cutoff = min(deadline, start + 45)
    busy = 0
    record = dict(handoff=handoff, port=PORT, started=time.time(), ready=False)
    try:
        while True:
            if time.monotonic() >= cutoff:
                raise TimeoutError("No time left for an exclusive service port")
            with socket.socket() as s:
                try:
                    s.bind(("127.0.0.1", PORT))
                except OSError as exc:
                    record["last_errno"] = exc.errno
                    if exc.errno != errno.EADDRINUSE:
                        raise
                    busy += 1
                    if not handoff:
                        raise
                else:
                    if time.monotonic() >= cutoff:
                        raise TimeoutError("Late service port")
                    record["ready"] = True
                    return busy
            time.sleep(max(0, min(0.25, cutoff - time.monotonic())))
    finally:
        save(folder / "port.json", dict(record, busy=busy, elapsed=time.monotonic() - start))


def resources(folder, deadline):
    left = deadline - time.monotonic()
    require(left > 0, "Expired before resource check")
    pressure = subprocess.check_output(["memory_pressure", "-Q"], text=True, timeout=min(10, left))
    free = shutil.disk_usage(folder).free
    require(free >= 20 * 2**30 and int(re.search(r"(\d+)%", pressure)[1]) >= 15, "Resources")
    return pressure, free


@contextmanager
def service(folder, deadline, *, transport=endpoint, handoff=False):
    """One pinned, exclusive local service shared by the diagnostics."""
    pressure, free = resources(folder, deadline)
    if check_port(folder, deadline, handoff=handoff):
        pressure, free = resources(folder, deadline)
    log = folder / "server.log"
    with log.open("xb") as stream:
        require(time.monotonic() < deadline, "Expired before launch")
        process = subprocess.Popen(
            ARGV,
            env={"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(Path.home())},
            stdout=stream,
            stderr=stream,
        )
        timer = None
        try:
            timer = threading.Timer(max(0, deadline - time.monotonic()), process.kill)
            timer.start()
            save(folder / "start.json", dict(pid=process.pid, pressure=pressure, free=free))
            rpc = transport(process, deadline, folder)
            while "listening on" not in log.read_text(errors="replace"):
                require(process.poll() is None and time.monotonic() < deadline, "Load failed")
                time.sleep(0.2)
            require(rpc("/health")["status"] == "ok", "Server unhealthy")
            [model] = rpc("/v1/models")["data"]
            require(model["id"] == str(MODEL), "Wrong model")
            save(folder / "props.json", rpc("/props"))

            yield rpc, log
        finally:
            prior = sys.exc_info()[1]
            problems = _reap(process, timer)
            save(folder / "exit.json", dict(returncode=process.returncode))
            if problems:
                save(
                    folder / "cleanup-errors.json",
                    [dict(error=type(e).__name__, reason=str(e)) for e in problems],
                )
                if prior is None:
                    raise problems[0]


def _reap(process, timer):
    """A deadline may fire during normal cleanup. Reap before disarming."""
    problems = []
    try:
        if process.poll() is not None:
            problems.append(ValueError("Service exited before shutdown"))
        process.terminate()
        status = process.wait(10)
        if status not in (0, -15):
            problems.append(ValueError(f"Service exit status {status}"))
    except BaseException as exc:
        problems.append(exc)
        try:
            process.kill()
            process.wait(10)
        except BaseException as retry:
            problems.append(retry)
    finally:
        if timer is not None:
            try:
                timer.cancel()
                timer.join()
            except BaseException as exc:
                problems.append(exc)
                try:
                    timer.cancel()
                    timer.join()
                except BaseException as retry:
                    problems.append(retry)
    return problems


def run(folder):
    deadline = time.monotonic() + 600
    require(manifest() == json.loads((folder / "freeze.json").read_text()), "Freeze mismatch")
    with service(folder, deadline) as (rpc, log):

        def record(number, name, data):
            save(folder / f"{number}-{name}.json", data)

        guard = Guard(str(MODEL), deadline, record)
        for n, messages in enumerate(PROBES, 1):
            original = dict(
                model=str(MODEL),
                messages=messages,
                stream=False,
                max_tokens=1800,
                temperature=0 if n == 1 else 0.2,
            )
            guard.send(n, original, rpc)
            reconcile(log.read_text(errors="replace"), guard.receipts)
    require(len(guard.receipts) == 2 and time.monotonic() < deadline, "Incomplete trial")
    reconcile(log.read_text(errors="replace"), guard.receipts)
    save(folder / "complete.json", dict(usage=guard.receipts, server_sha256=sha(log)))


def main(action, folder):
    folder = Path(folder)
    if action == "freeze":
        folder.mkdir(mode=0o700)
        save(folder / "freeze.json", manifest())
    elif action == "run":
        with (folder / "attempt").open("x"):
            try:
                run(folder)
            except BaseException as e:
                save(folder / "stop.json", dict(error=type(e).__name__, reason=str(e)))
                raise
    else:
        raise ValueError("Expected freeze or run")


if __name__ == "__main__":
    main(*sys.argv[1:])
