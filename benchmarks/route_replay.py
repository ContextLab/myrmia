"""Reopen completed route readings from isolated copies without live inference."""

from benchmarks import study_gate
import argparse
import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from myrmia import Client, ledger

from .freight_replay import clone


def main():
    study_gate.legacy_entry("route_replay.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder", type=Path, help="Reader state directory with complete/ and evidence-keys/"
    )
    parser.add_argument("--serve", action="store_true")
    args = parser.parse_args()
    source = args.folder.resolve()
    with TemporaryDirectory() as tmp, Client(tmp, max_workers=1) as client:
        reader = client.complete_reader
        runs = []
        for file in sorted((source / "complete").glob("*.db")):
            rid = file.stem
            if not (source / "evidence-keys" / (rid + ".seal")).is_file():
                print("No sealed publication", rid, flush=True)
                continue
            clone(source, reader, file)
            receipt = ledger.replay(reader, rid)
            view = reader.view(rid)
            print(
                json.dumps(
                    dict(
                        **receipt,
                        coverage=view["credited"],
                        outcome=view["answer"].splitlines()[0]
                        if view["answer"]
                        else view["diagnostic"]["code"],
                    )
                ),
                flush=True,
            )
            runs.append(rid)
        if not runs:
            raise SystemExit("No sealed readings found")
        if args.serve:
            with client.board() as url:
                for rid in runs:
                    print(url.rstrip("/") + "/static/complete.html?id=" + rid, flush=True)
                try:
                    while True:
                        time.sleep(3600)
                except KeyboardInterrupt:
                    pass


if __name__ == "__main__":
    main()
