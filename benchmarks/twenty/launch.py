"""Run the frozen blocks in order with one local server at a time."""

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from observe import HOST, PORT, read, dump, rpc, digest

BLOCKS = (
    [1, 4, 7, 11, 15, 17, 19],
    [2, 5, 9, 12, 14, 16, 20],
    [3, 6, 8, 10, 13, 18],
)
ARMS = ["direct", "reference", "candidate"]
OPTIONS = [
    "--no-cache-prompt",
    "--host",
    HOST,
    "--port",
    str(PORT),
    "-c",
    "32768",
    "-t",
    "8",
    "-ngl",
    "0",
    "--device",
    "none",
    "--no-warmup",
    "-np",
    "1",
]


def freeze(model, server):
    rows = sorted(
        [r for name in ["numbers", "sources", "transform"] for r in read(name + ".json")],
        key=lambda r: r["id"],
    )
    assert [r["id"] for r in rows] == list(range(1, 21))
    for row in rows:
        assert all(row.get(k) for k in ("prompt", "title", "rubric"))
        assert all(Path(f).name == f and body for f, body in row["files"].items())
    dump(Path("cases.json"), rows)
    dump(Path("requests.json"), [{k: r[k] for k in ("id", "prompt", "files")} for r in rows])
    order = [
        dict(group=f"{b + 1}-{arm}", arm=arm, ids=ids)
        for b, ids in enumerate(BLOCKS)
        for arm in ARMS[b:] + ARMS[:b]
    ]
    names = [
        "cases.json",
        "requests.json",
        "protocol.md",
        "observe.py",
        "launch.py",
        "reference/revision",
        "candidate/revision",
    ]
    builds = {a: Path(a + "/revision").read_text().strip() for a in ARMS[1:]}
    assert builds["reference"].startswith("e9a8b75") and builds["candidate"].startswith("ef3a3cb")
    with socket.socket() as s:
        assert s.connect_ex((HOST, PORT)) != 0
    assert model.is_file() and shutil.disk_usage(".").free > 20_000_000_000
    dump(
        Path("freeze.json"),
        dict(
            utc=time.time(),
            order=order,
            hashes={f: digest(f) for f in names},
            builds=builds,
            options=OPTIONS,
            server=digest(server),
            model=model.name,
            bytes=model.stat().st_size,
            model_mtime=model.stat().st_mtime_ns,
            python=sys.version.split()[0],
        ),
    )


def count_replies(spec):
    counts = {}
    for block in spec["order"]:
        for i in block["ids"]:
            p = Path(block["group"]) / f"{i:02}"
            if (p / "trace.json").exists():
                replies = [
                    (e["data"]["call"], e["data"].get("content"))
                    for e in read(p / "trace.json")["events"]
                    if e["kind"] == "receive"
                ]
            elif block["arm"] == "direct" and (p / "first.json").exists():
                replies = [("direct", read(p / "first.json").get("text"))]
            else:
                continue
            counts[str(p)] = {}
            for key, text in replies:
                if isinstance(text, str):
                    counts[str(p)][key] = (
                        len(
                            rpc(
                                "/tokenize",
                                dict(content=text, add_special=False, parse_special=False),
                                15,
                            )["tokens"]
                        )
                        if text
                        else 0
                    )
    dump(Path("counts.json"), counts)


def main(model, server):
    freeze(model, server)
    spec = read("freeze.json")
    print("Frozen", digest("freeze.json"), flush=True)
    os.environ.update(LOCAL_STUDY_MODEL=str(model), MYRMIA_OPENJEV="off")
    for block in spec["order"]:
        p = Path(block["group"])
        p.mkdir()
        with (p / "server.log").open("xb") as out:
            assert (model.stat().st_size, model.stat().st_mtime_ns) == (
                spec["bytes"],
                spec["model_mtime"],
            )
            start = time.monotonic()
            proc = subprocess.Popen(
                [str(server), "-m", str(model), *OPTIONS], stdout=out, stderr=out
            )
            try:
                while time.monotonic() - start < 250 and proc.poll() is None:
                    try:
                        if rpc("/health")["status"] == "ok":
                            break
                    except Exception:
                        pass
                    time.sleep(1)
                else:
                    dump(
                        p / "blocked.json", dict(reason="CPU service unavailable", exit=proc.poll())
                    )
                    continue
                info = rpc("/v1/models")["data"]
                dump(p / "setup.json", dict(seconds=time.monotonic() - start, models=info))
                if len(info) != 1 or info[0]["id"] != str(model):
                    dump(p / "blocked.json", dict(reason="Model mismatch"))
                    continue
                arm = block["arm"]
                python = sys.executable if arm == "direct" else str(Path(arm) / "env/bin/python")
                result = subprocess.run([python, "observe.py", str(p)])
                dump(p / "exit.json", dict(code=result.returncode))
                if block == spec["order"][-1]:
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
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
