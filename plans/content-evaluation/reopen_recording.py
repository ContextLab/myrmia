"""Prepare second readings from the closed longer-input recording. No scoring or model calls."""

import json
import os
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import sqlite3
import subprocess
import sys

from examples.content.record import MODEL
from myrmia import ContentTree
from myrmia.content_access import Range
from myrmia.content_reader import ollama_tokenizer
from second_reading import frame, originals, readings, surroundings

MODES = ("direct", "both", "all")


def require(ok):
    if not ok:
        raise ValueError("Recording or second reading did not verify")


def closed(root):
    require(not (root / ".launch-lock").exists())
    require((root / "standby/exitcode").read_text().strip() == "0")
    require((root / "standby/ended").read_text().strip())
    subprocess.run(
        [
            "shasum",
            "-a",
            "256",
            "-c",
            *(root / (s + ".sha256") for s in ("untouched", "replay", "frozen")),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )

    vocab = root.parent / "remaining"
    require(
        subprocess.check_output([sys.executable, "-B", str(vocab / "vocab.py")])
        == (vocab / "versions").read_bytes()
    )


@contextmanager
def opened(path):
    # An ordinary ContentTree constructor initializes the database.
    tree = ContentTree.__new__(ContentTree)
    tree._db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    with tree:
        yield tree


def groups(root):
    logs = defaultdict(list)
    with (root / "study/events.jsonl").open() as f:
        for line in f:
            event = json.loads(line)
            tag = event["run"]
            if tag.endswith(("-B", "-O")) and event["action"] in (
                "append",
                "task",
                "ranges",
                "work",
                "anchor",
            ):
                logs[tag].append(event)
    require(set(logs) == {f"{k}{i}-{m}" for k in "pbch" for i in range(1, 6) for m in "BO"})
    return logs


def extract(tree, log):
    req, res = [e for e in log if e["action"] == "append"][-2:]
    require(req["kind"] == "prompt" and res["kind"] == "response" and req["root"] == res["before"])
    (answer,) = [e for e in log if e["action"] == "ranges" and e["path"] == "answer"]
    root = answer["key"]
    writer = [e for e in log if e["action"] == "work"][-1]
    draft = tree.read(res["key"]).decode()
    require(draft and draft == writer["reply"]["text"].strip() and writer["key"] == root)
    tasks = [e for e in log if e["action"] == "task"]
    if tasks:
        (task,) = tasks
        require(root == req["root"] and task["key"] == req["key"])
        goal = task["text"]
        shared = [Range(**s) for s in task["slices"]]
    else:
        require(root == req["before"])
        goal = tree.read(req["key"]).decode()
        shared = []
    require(writer["prompt"].startswith("User goal\n" + goal + "\n\nYour part\n"))
    seen = [Range(**r) for r in answer["ranges"]]
    matches = {}
    for e in log:
        if e["action"] == "anchor":
            require(e["key"] == root)
            for loc in e["matches"]:
                r = Range(**loc)
                matches[r] = matches.get(r, False) or e["strength"] == "direct"
    return root, goal, draft, shared, seen, matches, writer["number"]


def prepare(tree, log, count):
    root, goal, draft, shared, seen, matches, number = extract(tree, log)
    prefix, suffix = frame(goal, draft)
    modes = {}
    for mode in MODES:
        selected = [r for r, direct in matches.items() if direct or mode != "direct"]
        if mode == "all":
            refs = originals(tree, root)
        else:
            refs = surroundings(tree, root, seen + shared, selected)
        out = []
        for msg in readings(tree, root, goal, draft, refs, count):
            rendered = (
                prefix
                + "".join(r.label() + tree.read(r.key, r.start, r.end).decode() for r in msg.ranges)
                + suffix
            )
            require(rendered == msg.prompt and count(rendered) == msg.tokens <= 2816)
            out.append(asdict(msg))
        modes[mode] = out
    return dict(
        root=root,
        writer=number,
        goal=goal,
        draft=draft,
        shared=list(map(asdict, shared)),
        seen=list(map(asdict, seen)),
        matches=[dict(**asdict(r), direct=is_direct) for r, is_direct in matches.items()],
        modes=modes,
    )


def build(root, out):
    closed(root)
    count = ollama_tokenizer(MODEL)
    logs = groups(root)
    out.mkdir(mode=0o700)
    hashes = {}
    for tag, log in sorted(logs.items()):
        with opened(root / "study" / (tag + ".db")) as tree:
            try:
                record = prepare(tree, log, count)
            except Exception as exc:
                raise RuntimeError(f"{tag} failed. No seal or comparison available.") from exc
        data = json.dumps(record, ensure_ascii=False, sort_keys=True).encode()
        path = out / (tag + ".json")
        path.write_bytes(data)
        hashes[path.name] = sha256(data).hexdigest()
    closed(root)
    (out / "seal.json").write_text(json.dumps(hashes, sort_keys=True, indent=2))


if __name__ == "__main__":
    os.umask(0o077)
    build(*map(Path, sys.argv[1:]))
