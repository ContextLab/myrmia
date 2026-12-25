"""A second, question-blind index over two complete Oz novels from the repository."""

import argparse
import json
import sqlite3
from pathlib import Path

from examples.books import novels
from examples.content.record import MODEL, read_events, Recorder, add
from myrmia import ContentReader, ContentTree, LocalChat


def books():
    return {n: v for n, v in novels(True).items() if n.startswith(("01 ", "03 "))}


def index(folder, model):
    record = Recorder(folder, "oz-index")
    db = folder / "oz.db"
    if not db.exists() and (folder / "book.db").is_file():
        source = sqlite3.connect(folder / "book.db")
        dest = sqlite3.connect(db)
        try:
            source.backup(dest)
        finally:
            source.close()
            dest.close()
    with ContentTree(db, page_bytes=3000) as tree:
        items = list(books().items())
        count = tree.node(tree.root).count if tree.root else 0
        for i, (name, text) in enumerate(items):
            if i < count:
                node = tree.source(tree.root, i)
                if node.name != name or tree.read(node.key) != text.encode():
                    raise ValueError("Mismatched source")
                record(
                    dict(action="verify", key=node.key, root=tree.root, name=name, size=node.size)
                )
            else:
                add(tree, record, "file", name, text)
        reader = ContentReader(tree, LocalChat(model), profile=model, window=4096, record=record)
        reader.index(tree.root)
        record(dict(action="ready", key=tree.root, root=tree.root, profile=reader.profile))


QUESTIONS = Path(__file__).with_name("questions.json")


def run(folder, model, mode, questions=QUESTIONS):
    with ContentTree(folder / "oz.db") as tree:
        key = tree.snapshot(2)
        if not tree.summary(key, ContentReader(tree, None, profile=model).profile):
            raise ValueError("Finish both books' guides before revealing the questions")
        if (folder / f"oz-{mode}.jsonl").exists():
            raise ValueError("This trial has already started")
        rows = json.loads(questions.read_text())
        if len(rows) != 4 or any(set(row) != {"id", "question"} for row in rows):
            raise ValueError("Expected four questions without answers")
        question = (
            "Use The Wonderful Wizard of Oz and Ozma of Oz. Answer all four numbered "
            "questions. Check each link in both novels. Give the specific facts and short "
            "supporting words from each book. If uncertain, identify the gap.\n"
            + "\n".join(f"{i}. {q['question']}" for i, q in enumerate(rows, 1))
        )
        rec = Recorder(folder, "oz-" + mode)
        window = 430080 if mode == "direct" else 16384
        reader = ContentReader(
            tree, LocalChat(model, timeout=1500), profile=model, window=window, record=rec
        )
        rec(dict(action="study", mode=mode, key=key, root=key, window=window, question=question))
        if mode in ("survey", "references"):
            reader.survey(key, question, references=mode == "references")
        else:
            texts = [s.name + "\n" + tree.read(s.key).decode() for s in tree.sources(key)]
            prompt = question + "\n\n" + "\n\n".join(texts)
            result = reader._call("direct", key, "1", prompt, 1200)
            call = read_events(rec.path)[-1]
            if call["reply"]["input_tokens"] < 90000:
                rec(
                    dict(
                        action="unresolved",
                        key=key,
                        text="Input token count is too small to establish that both books fit.",
                    )
                )
                raise ValueError("Possible truncation. Discard this baseline.")
            rec(dict(action="result", key=key, text=result))


if __name__ == "__main__":
    arg = argparse.ArgumentParser()
    arg.add_argument("folder", type=Path)
    arg.add_argument("--model", default=MODEL)
    arg.add_argument("--only", choices=["index", "survey", "references", "direct"], default="index")
    arg.add_argument("--questions", type=Path, default=QUESTIONS)
    args = arg.parse_args()
    if args.only == "index":
        index(args.folder, args.model)
    else:
        run(args.folder, args.model, args.only, args.questions)
