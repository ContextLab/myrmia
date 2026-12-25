"""Compare the measured window to the full direct calls. No scoring code or keys."""

import argparse
import json
import os
from pathlib import Path

from examples.content.record import MODEL, Recorder, add
from examples.content.trials import HERE, SMALL, record, requests
from myrmia import ContentTree, ContentReader, LocalChat
from myrmia.content_window import ContentWindow
from myrmia.content_reader import ollama_tokenizer as tokenizer


def fresh():
    return json.loads((HERE / "cases" / "new.json").read_text())


def bounded(folder, case, counter, *, follow_links=False, focus=False):
    name = ("focused-" if focus else "linked-" if follow_links else "window-") + case["id"]
    rec = Recorder(folder, name)
    db = folder / (name + ".db")
    if db.exists() or rec.path.exists():
        raise FileExistsError(name)
    with ContentTree(db, page_bytes=3000) as t:
        for kind, label, data in case["sources"]:
            add(t, rec, kind, label, data)
    with ContentTree(db) as t:
        reader = ContentReader(
            t, LocalChat(MODEL, timeout=1800), profile=MODEL, window=SMALL, record=rec
        )
        try:
            ContentWindow(reader, counter, follow_links=follow_links or focus, fill=not focus).turn(
                case["request"]
            )
        except Exception as exc:
            rec(dict(action="failure", root=t.root, text=f"{type(exc).__name__}: {exc}"))
            return False
        return True


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    counter = tokenizer(MODEL)
    args.folder.mkdir(parents=True, exist_ok=False)
    outcomes = [record(args.folder, c, "single", MODEL) for c in fresh()]
    for case in [*fresh(), *requests()]:
        outcomes.append(bounded(args.folder, case, counter))
    if not all(outcomes):
        raise SystemExit("Recorded incomplete attempts")


if __name__ == "__main__":
    main()
