"""Observe a single Client.ask from an installed wheel. See plans/stage-1/sole-model.md."""

from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import shutil
import sys
import time

import myrmia
from myrmia import Client, submission
from myrmia.store import Store


def save(folder, name, obj):
    with (folder / (name + ".json")).open("x") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def inventory(folder):
    entries = {}
    for p in sorted(folder.rglob("*")):
        if p.is_symlink():
            raise ValueError("Expected regular input files")
        if p.is_file():
            raw = p.read_bytes()
            entries[p.relative_to(folder).as_posix()] = dict(
                bytes=len(raw), sha256=sha256(raw).hexdigest()
            )
    return entries


def ask(client, folder, worker, project):
    root = folder / "input"
    prompt = (folder / "request.txt").read_bytes().decode("utf8")
    options = dict(worker=worker, sole_model=True)
    if project:
        options["project"] = root
    else:
        options["files"] = {p.name: p.read_bytes().decode("utf8") for p in sorted(root.iterdir())}
    save(
        folder,
        "entry",
        dict(
            prompt=prompt,
            project="input" if project else None,
            files=options.get("files"),
            worker=worker,
            sole_model=True,
            arguments=list(options),
        ),
    )
    start = time.monotonic()
    try:
        text = client.ask(prompt, **options)
    except Exception as exc:
        elapsed = time.monotonic() - start
        result = dict(
            status="exception",
            type=type(exc).__name__,
            message=str(exc),
            details={
                k: getattr(exc, k)
                for k in ("submission_id", "run_id", "status", "category", "task_id", "hint")
                if hasattr(exc, k)
            },
        )
    else:
        elapsed = time.monotonic() - start
        result = dict(status="returned", text=text)
    save(folder, "outcome", dict(result, elapsed=elapsed, when=time.time()))


def snapshot(client, folder, phase):
    """Capture public state without driving, replying, or interpreting a result."""
    dest = folder / phase
    dest.mkdir()
    # Keep the related public reads together if a sibling is still settling.
    with client._store._lock:
        listing = client.submissions()
        save(dest, "submissions", listing)
        [row] = listing
        sid = row["id"]
        trace = client.trace(sid)
        save(dest, "trace", trace)
        save(dest, "usage", client.usage(sid))
        if row["run_id"]:
            run = client.run(row["run_id"])
            save(dest, "snapshot", run.snapshot())
            save(dest, "manifest", run.result_manifest())
            root = (
                folder.resolve() / ("restart" if phase == "reopened" else "state") / "runs" / run.id
            )
            save(dest, "current", [p.relative_to(root).as_posix() for p in run.artifacts()])
            save(dest, "candidates", [p.relative_to(root).as_posix() for p in run.candidates()])
            save(
                dest,
                "publications",
                {
                    task["id"]: [p.relative_to(root).as_posix() for p in run.artifacts(task["id"])]
                    for task in trace["tasks"]
                },
            )
    if row["run_id"]:
        refs = {ref for record in trace["results"] for ref in record["files"]}
        for category in ("checks", "blockers"):
            for p in (root / category).rglob("*"):
                if p.is_file():
                    refs.add(p.relative_to(root).as_posix())
        files = {}
        for ref in sorted(refs):
            try:
                raw = run.file(ref).read_bytes()
            except (ValueError, RuntimeError, OSError) as error:
                files[ref] = dict(unavailable=str(error))
                continue
            target = dest / "files" / ref
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            files[ref] = dict(bytes=len(raw), sha256=sha256(raw).hexdigest())
        save(dest, "files", files)
    archived = {}
    for name in inventory(folder / "input"):
        try:
            raw = client.original(sid, name)
        except (KeyError, ValueError, RuntimeError, OSError) as error:
            archived[name] = dict(unavailable=str(error))
        else:
            archived[name] = dict(bytes=len(raw), sha256=sha256(raw).hexdigest())
    save(dest, "archived", archived)


def reopen(folder):
    # Work on a copy. Reconciliation in a new Client can mutate a database.
    frozen = folder / "closed"
    shutil.copytree(folder / "state", frozen)
    with closing(Store(frozen, read_only=True)) as store:
        [row] = submission.listing(store)
        save(folder, "settled", submission.load(store, row["id"]).trace())
        if store.list_runs(active_only=True):
            raise ValueError("Cannot restart active work without risking another dispatch")
    copy = folder / "restart"
    shutil.copytree(frozen, copy)
    with Client(copy) as client:
        snapshot(client, folder, "reopened")


def observe(folder, options):
    start = time.monotonic()
    with Client(folder / "state") as client:
        if client.submissions() or options["model"] not in client.discover(
            endpoint=options["endpoint"]
        ):
            raise ValueError("Discovery or initial state mismatch")
        worker = client.add_worker(options["model"], endpoint=options["endpoint"])
        save(
            folder,
            "setup",
            dict(
                seconds=time.monotonic() - start,
                package=myrmia.__file__,
                python=sys.version,
                worker=worker,
            ),
        )
        ask(client, folder, worker, options["case"] == "figure")
        snapshot(client, folder, "initial")
    reopen(folder)
    save(
        folder,
        "observation",
        dict(
            seconds=time.monotonic() - start,
            when=time.time(),
            mac_peak_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        ),
    )


if __name__ == "__main__":
    os.umask(0o077)
    if not sys.flags.isolated or not __debug__:
        raise SystemExit("Use the isolated wheel interpreter with assertions")
    # The working directory contains this cell's inputs and no grading material.
    observe(Path.cwd(), json.loads(sys.argv[1]))
