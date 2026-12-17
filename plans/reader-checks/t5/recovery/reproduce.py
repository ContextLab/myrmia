"""Reproduce the archived r28 faults from Git objects without any local run cache."""

from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
BASE = "96f7d3af873b6103af6410c71304078c58a2e89c"


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def checked(path, digest):
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == digest, f"Changed reference: {path}")
    return raw


def reconstruct(src, controls):
    manifest = json.loads(
        checked(
            HERE / "history/files.json",
            "8e9f3263b961096adbc2be2bfd13fa711cd33f32ff8acbd1a526635d686aa8fa",
        )
    )
    info = json.loads(
        checked(
            HERE / "history/restore.json",
            "f60b5b24b5214ba3c8dfd356f7a5f68c5ca2ee0bd3ce41c3749dc89b4212d962",
        )
    )
    for name, expected in info["controls"].items():
        (controls / name).write_bytes(checked(HERE / name, expected))
    files = manifest["files"]
    batch = "".join(f"{BASE}:{name}\n" for name in files)
    stream = io.BytesIO(
        subprocess.check_output(
            ["git", "--no-replace-objects", "cat-file", "--batch"], cwd=HERE, input=batch.encode()
        )
    )
    for name, expected in files.items():
        header = stream.readline().split()
        require(len(header) == 3 and header[1] == b"blob", f"Fetch history including {BASE}")
        data = stream.read(int(header[2]))
        require(stream.read(1) == b"\n", name)
        if name in info["restore"]:
            lines = data.decode().splitlines(keepends=True)
            for start, stop, replacement in reversed(info["restore"][name]):
                lines[start:stop] = replacement
            data = "".join(lines).encode()
        require(sha256(data).hexdigest() == expected, f"Wrong reconstruction: {name}")
        path = src / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return files, info["controls"]


def main():
    with tempfile.TemporaryDirectory() as folder:
        src, controls, home = (Path(folder).resolve() / p for p in ("src", "controls", "home"))
        for path in (src, controls, home):
            path.mkdir()
        files, tests = reconstruct(src, controls)

        def run(code):
            setup = "import os,runpy,sys,unittest\nsys.path[:0]=[os.getcwd(),sys.argv[1]]\nsys.argv=sys.argv[1:]\n"
            return subprocess.run(
                [sys.executable, "-I", "-B", "-c", setup + code, str(controls)],
                cwd=src,
                capture_output=True,
                timeout=300,
                env=dict(
                    HOME=str(home),
                    TMPDIR=str(home),
                    MYRMIA_CPU_THREADS="4",
                    LANG="en_US.UTF-8",
                    PATH="/usr/bin:/bin:/usr/sbin:/sbin",
                ),
            )

        suite = run("unittest.main(module=None,argv=['tests','discover','-s',sys.argv[0]])")
        require(
            suite.returncode == 0
            and b"Ran 13 tests" in suite.stderr
            and b"skipped" not in suite.stderr,
            suite.stderr,
        )
        observed = run("runpy.run_path(sys.argv[0]+'/baseline.py',run_name='__main__')")
        require(
            observed.returncode == 1 and observed.stderr == b"Acceptance failed\n",
            f"Unexpected exit {observed.returncode}: {observed.stderr!r}",
        )
        require(
            sha256(observed.stdout).hexdigest() == tests["observations.json"],
            "Changed baseline observations",
        )
        for root, inventory in ((src, files), (controls, tests)):
            actual = {
                str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
                for p in root.rglob("*")
                if p.is_file()
            }
            require(actual == inventory, "Source changed during replay")
        rows = json.loads(observed.stdout)["results"]
        print(
            f"{len(files)} files verified, 13 control tests passed. Reproduced historical "
            f"failure {tests['observations.json']} ({len(rows)} rows)."
        )


if __name__ == "__main__":
    main()
