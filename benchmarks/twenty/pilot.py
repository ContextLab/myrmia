"""Freeze and observe the independent verification pilot in an empty study directory."""

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

from launch import OPTIONS, count_replies
from observe import HOST, PORT, digest, dump, group, read, rpc


def freeze(model, server):
    import myrmia

    package = Path(myrmia.__file__).resolve().parent
    source = Path("candidate/src/myrmia")
    assert package.is_relative_to(Path("candidate/env").resolve())
    hashes = {str(p.relative_to(source)): digest(p) for p in sorted(source.rglob("*.py"))}
    assert hashes and hashes == {
        str(p.relative_to(package)): digest(p) for p in package.rglob("*.py")
    }
    cases = read("cases.json")
    assert [row["id"] for row in cases] == [1, 2, 3, 4]
    assert not Path("candidate/state").exists()
    assert not Path("1-candidate").exists()
    assert shutil.disk_usage(".").free > 20_000_000_000
    with socket.socket() as s:
        assert s.connect_ex((HOST, PORT)) != 0
    dump(Path("requests.json"), [{k: r[k] for k in ("id", "prompt", "files")} for r in cases])
    names = [
        "cases.json",
        "requests.json",
        "protocol.md",
        "observe.py",
        "launch.py",
        "pilot.py",
        "candidate/revision",
    ]
    spec = dict(
        utc=time.time(),
        installed_sources=hashes,
        builds={"candidate": Path("candidate/revision").read_text().strip()},
        hashes={f: digest(f) for f in names},
        order=[dict(group="1-candidate", arm="candidate", ids=[1, 2, 3, 4])],
        server=digest(server),
        options=OPTIONS,
        model=model.name,
        bytes=model.stat().st_size,
        model_mtime=model.stat().st_mtime_ns,
        python=sys.version.split()[0],
    )
    dump(Path("freeze.json"), spec)
    print("Frozen", digest("freeze.json"), flush=True)
    return spec


def run(model, server):
    spec = freeze(model, server)
    os.environ.update(LOCAL_STUDY_MODEL=str(model), MYRMIA_OPENJEV="off")
    folder = Path("1-candidate")
    folder.mkdir()
    with (folder / "server.log").open("xb") as log:
        start = time.monotonic()
        proc = subprocess.Popen([str(server), "-m", str(model), *OPTIONS], stdout=log, stderr=log)
        try:
            while time.monotonic() - start < 250 and proc.poll() is None:
                try:
                    if rpc("/health")["status"] == "ok":
                        break
                except (OSError, RuntimeError, ValueError):
                    pass
                time.sleep(1)
            else:
                dump(
                    folder / "blocked.json",
                    dict(reason="CPU service unavailable", exit=proc.poll()),
                )
                return
            models = rpc("/v1/models")["data"]
            dump(folder / "setup.json", dict(seconds=time.monotonic() - start, models=models))
            if len(models) != 1 or models[0]["id"] != str(model):
                dump(folder / "blocked.json", dict(reason="Model mismatch"))
                return
            group(folder.name)
            count_replies(spec)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(45)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
    print("End", time.time(), flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
