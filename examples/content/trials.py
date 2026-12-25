"""Run the fixed content requests without access to the assessment or answer keys."""

import argparse
import json
import os
from pathlib import Path

from examples.content.jobs import CASES
from examples.content.oz import books
from examples.content.record import MODEL, Recorder, add
from myrmia import ContentReader, ContentTree, LocalChat
from myrmia.content_work import ContentWorker

HERE = Path(__file__).parent
SMALL = 16384


def requests():
    for name in ("text", "context", "long"):
        yield from json.loads((HERE / "cases" / (name + ".json")).read_text())
    for name, title in (("math", "Lab session"), ("data", "Pilot results")):
        sources, (request,) = CASES["work-" + name]
        yield dict(id=name, title=title, sources=sources, request=request)
    for name in ("questions", "fresh"):
        rows = json.loads((HERE / (name + ".json")).read_text())
        request = (
            "Use The Wonderful Wizard of Oz and Ozma of Oz. Answer all four numbered "
            "questions. Check each link in both novels. Give the specific facts and short "
            "supporting words from each book. If uncertain, identify the gap.\n"
            + "\n".join(f"{i}. {q['question']}" for i, q in enumerate(rows, 1))
        )
        yield dict(
            id=name,
            title="Oz · " + ("first set" if name == "questions" else "second set"),
            sources=[("file", n, v) for n, v in books().items()],
            request=request,
        )


def record(folder, case, mode, model):
    name = f"{mode}-{case['id']}"
    rec = Recorder(folder, name)
    db = folder / (name + ".db")
    if db.exists() or rec.path.exists():
        raise FileExistsError(name)
    with ContentTree(db, page_bytes=3000) as tree:
        for kind, label, data in case["sources"]:
            add(tree, rec, kind, label, data)
        before = tree.root
    with ContentTree(db) as tree:
        if tree.root != before:
            raise ValueError("Snapshot changed on restart")
        request = case["request"]
        window = SMALL
        worker = ContentWorker
        if mode == "team":
            from myrmia.content_manager import ContentManager

            worker = ContentManager
        elif mode == "single":
            size = len(request.encode()) + sum(
                len(value.encode()) + len(label.encode()) + 64
                for _, label, value in case["sources"]
            )
            window = next(v for v in (SMALL, 131072, 430080) if v >= size + 4096)
        else:
            raise ValueError(mode)
        reader = ContentReader(
            tree, LocalChat(model, timeout=1800), profile=model, window=window, record=rec
        )
        try:
            worker(reader).turn(request)
        except Exception as exc:
            rec(dict(action="failure", root=tree.root, text=f"{type(exc).__name__}: {exc}"))
            return False
        return True


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("mode", choices=["single", "team"])
    parser.add_argument("--model", default=MODEL)
    args = parser.parse_args()
    args.folder.mkdir(parents=True, exist_ok=False)
    failed = []
    for case in requests():
        if not record(args.folder, case, args.mode, args.model):
            failed.append(case["id"])
    if failed:
        raise SystemExit("Recorded failures in " + ", ".join(failed))


if __name__ == "__main__":
    main()
