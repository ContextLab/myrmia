from pathlib import Path
from myrmia import Client
import json
import hashlib
import sys
import time

out = Path("captures") / sys.argv[1]
out.mkdir()


def save(key, value):
    (out / (key + ".json")).write_text(json.dumps(value, indent=2))


with Client("state") as c:
    rows = c.submissions()
    save("submissions", rows)
    [row] = rows
    t = c.trace(row["id"])
    save("trace", t)
    print(t["id"], t["run_id"], t["balance"])
    for evt in t["events"]:
        if evt["kind"] == "error":
            print(evt["data"])
    if t["run_id"]:
        run = c.run(t["run_id"])
        print(run.status)
        p = run.result_manifest()["publication"]
        assert p == t["result_manifest"]["publication"]
        if p and p["current"]:
            for i, f in enumerate(p["files"]):
                data = run.file(f).read_bytes()
                (out / f"file{i}").write_bytes(data)
                print(time.time(), f, hashlib.sha256(data).hexdigest(), data)
        save("events", run.events())
        save(
            "candidates",
            {
                str(n): str(f.relative_to(Path("state", "runs", run.id).resolve()))
                for n, f in enumerate(run.candidates())
            },
        )
        for n, f in enumerate(run.candidates()):
            (out / f"candidate{n}").write_bytes(f.read_bytes())

    save(
        "hashes",
        {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in out.iterdir() if not f.suffix},
    )
    save("usage", c.usage(row["id"]))
    expected = json.loads(Path("source.json").read_text())
    assert (
        hashlib.sha256(t["request"]["goal"].encode()).hexdigest()
        == expected["prompt"]
        == hashlib.sha256(Path("prompt").read_bytes()).hexdigest()
    )
    archived = sorted(f["path"] for f in t["files"])
    assert archived == sorted(expected["inputs"]) or (
        not t["run_id"] and t["status"] == "stopped" and not t["balance"]["dispatched"]
    )
    save("absent", sorted(set(expected["inputs"]) - set(archived)))
    assert sorted(str(p.relative_to("inputs")) for p in Path("inputs").rglob("*")) == sorted(
        expected["inputs"]
    )
    if Path.cwd().name == "3":
        assert not Path("meeting-notes.txt").exists()
    for name, digest in expected["inputs"].items():
        f = Path("inputs") / name
        assert hashlib.sha256(f.read_bytes()).hexdigest() == digest
        if name not in archived:
            continue
        data = c.original(row["id"], f.name)
        (out / f.name).write_bytes(data)
        assert hashlib.sha256(data).hexdigest() == digest and data == f.read_bytes()
        print(f.name, hashlib.sha256(data).hexdigest(), data == f.read_bytes())
