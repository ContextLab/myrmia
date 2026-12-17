"""Replay a complete four-case evidence trial. No inference, downloads or shared keys."""

from benchmarks import study_gate
import argparse
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import time

from myrmia import Client, ledger
from myrmia.delivery import digest
from myrmia.native import require
from .evidence import fixture, assess


def clone(run, reader, db_file):
    """Copy a ledger and its local trust anchors into an isolated viewer."""
    study_gate.legacy_entry("freight_replay.clone")
    rid = db_file.stem
    destination = ledger.key_path(reader, rid)
    reader.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in (rid, rid + ".seal"):
        shutil.copy(run / "evidence-keys" / name, destination.parent / name)
    with closing(sqlite3.connect(db_file.as_uri() + "?mode=ro", uri=True)) as original:
        with closing(sqlite3.connect(reader.folder / db_file.name)) as replica:
            original.backup(replica)


def stage(source, reader, mode):
    study_gate.legacy_entry("freight_replay.stage")
    docs, goal = fixture(mode)
    run = source / ("demo-" + mode)
    [db_file] = (run / "complete").glob("*.db")
    rid = db_file.stem
    clone(run, reader, db_file)
    receipt = ledger.replay(reader, rid)
    view = reader.view(rid)
    with reader.connection(rid) as db:
        cfg = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
        require(
            cfg["native_worker"] and cfg["goal"] == goal and cfg["context"] == 1024,
            "Wrong configuration",
        )
        require(
            [tuple(x) for x in db.execute("SELECT name,hash FROM files ORDER BY id")]
            == [(n, digest(body.encode())) for n, body in docs.items()],
            "Different input",
        )
        require(assess(db, mode, view, docs), "Incorrect outcome or missing cited evidence")
        usage = db.execute("""SELECT SUM(json_extract(proof,'$.prefill')),
                    SUM(json_extract(proof,'$.generated')), count(*)-count(proof)
                    FROM ev_turns""").fetchone()
        layers = db.execute("SELECT MAX(level) FROM nodes").fetchone()[0]
        return dict(
            case=mode,
            **receipt,
            documents=len(docs),
            bytes=view["credited"],
            levels_above_leaves=layers,
            input_tokens=usage[0],
            output_tokens=usage[1],
            unknown=usage[2],
            answer=view["answer"].splitlines()[0] if view["answer"] else None,
            diagnostic=(view["diagnostic"] or {}).get("code"),
        )


def main():
    study_gate.legacy_entry("freight_replay.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder", type=Path, help="Parent of demo-B, demo-A, demo-missing and demo-conflict"
    )
    parser.add_argument("--serve", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work, Client(work) as client:
        reports = [
            stage(args.folder.resolve(), client.complete_reader, mode)
            for mode in ("B", "A", "missing", "conflict")
        ]
        print(json.dumps(reports, indent=2), flush=True)
        if args.serve:
            with client.board() as url:
                for report in reports:
                    print(
                        report["case"],
                        url.rstrip("/") + "/static/complete.html?id=" + report["id"],
                        flush=True,
                    )
                try:
                    while True:
                        time.sleep(3600)
                except KeyboardInterrupt:
                    pass


if __name__ == "__main__":
    main()
