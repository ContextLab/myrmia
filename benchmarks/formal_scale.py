"""Run the predeclared gate in docs/formal-replay.md. Uses local synthetic data."""

from benchmarks import study_gate
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from myrmia import formal_replay as replay
from myrmia.delivery import digest


def fixture(n, vertices, defect):
    # Two duplicate nonempty files bracket an empty occurrence.
    block = b"Myrmia. " * 512
    i = 0
    for doc, repeats in enumerate((n // 2, 0, n // 2), 1):
        h = hashlib.sha256()
        for _ in range(repeats):
            h.update(block)
        yield ["file", doc, len(block) * repeats, h.hexdigest()]
        data = block if repeats else b""
        for j in range(max(1, repeats)):
            i += 1
            yield ["read", i, j * len(block), len(data), digest(data)]
            yield ["data", data.hex()]
    first = 1
    while first < i:
        last = min(first + 31, i)
        i += 1
        yield ["merge", i, list(range(first, last + 1))]
        first = last + 1
    root = i
    for _ in range(vertices):
        i += 1
        yield ["claim", i, list(range(max(1, i - 100), i))]
    if defect:
        yield ["invalidate", i - 3]
    yield ["end", root, i, digest(b"candidate")]


def child(folder, mode, page):
    study_gate.legacy_entry("formal_scale.child")
    base = Path(folder)
    key = bytes.fromhex(sys.stdin.readline().strip())
    anchor = json.loads(sys.stdin.readline())
    path = base / "log"
    if mode == "reference":
        result = replay.reference(path, anchor, key)
    else:
        result = replay.replay(
            path,
            anchor,
            key,
            base / "work",
            page=page,
            pause=anchor["count"] // 2 if mode == "pause" else None,
            resume=mode == "resume",
        )
    print(json.dumps(result))


def gate(n, vertices, defect, page, restart):
    study_gate.legacy_entry("formal_scale.gate")
    with TemporaryDirectory() as tmp:
        key = secrets.token_bytes(32)
        anchor = replay.seal(
            Path(tmp) / "log",
            fixture(n, vertices, defect),
            key,
            digest(b"structural fixture"),
            digest(b"candidate"),
        )

        def invoke(mode):
            out = subprocess.run(
                [sys.executable, "-m", "benchmarks.formal_scale", "--child", tmp, mode, str(page)],
                input=key.hex() + "\n" + json.dumps(anchor) + "\n",
                text=True,
                capture_output=True,
                timeout=200,
            )
            if out.returncode:
                raise RuntimeError(out.stderr)
            return json.loads(out.stdout)

        expected = invoke("reference")
        start = time.monotonic()
        if restart:
            pause = invoke("pause")
            assert pause["paused"] and pause["cursor"] < anchor["count"]
        actual = invoke("resume" if restart else "replay")
        duration = time.monotonic() - start
        assert expected["accepted"] == (not defect)
        assert expected["error"] == ("Stale support" if defect else "")
        assert all(expected[k] == actual[k] for k in expected)
        assert duration <= replay.Budget().seconds
        print(
            json.dumps(
                dict(
                    actual,
                    corpus=n * 4096,
                    page=page,
                    restart=restart,
                    defective=defect,
                    wall=round(duration, 3),
                )
            ),
            flush=True,
        )


def main():
    study_gate.legacy_entry("formal_scale.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--child", nargs=3, help=argparse.SUPPRESS)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    if args.child:
        path, mode, page = args.child
        child(path, mode, int(page))
        return
    cases = [(100, 250)]
    if args.full:
        cases.append((3200, 10000))
    for n, vertices in cases:
        for page in (37, 251):
            for defect in (False, True):
                for restart in (False, True):
                    gate(n, vertices, defect, page, restart)


if __name__ == "__main__":
    main()
