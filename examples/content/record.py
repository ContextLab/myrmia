"""Record actual local model calls for the content walkthrough."""

import argparse
import json
from pathlib import Path
from time import time

from examples.books import novels
from myrmia.content import ContentTree
from myrmia.content_reader import ContentReader, LocalChat

MODEL = "qwen4:35b-a3b-dflash2-nvfp4"


def read_events(path):
    """JSONL uses physical newlines. Unicode line separators can be part of a message."""
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


class Recorder:
    def __init__(self, folder, run):
        self.path = folder / (run + ".jsonl")
        self.run = run
        self.n = 0

    def __call__(self, event):
        self.n += 1
        with self.path.open("a", encoding="utf-8") as out:
            print(json.dumps(dict(event, recorded=time()), ensure_ascii=False), file=out)
        print(
            self.run,
            self.n,
            event["action"],
            event.get("path", ""),
            event.get("error", ""),
            flush=True,
        )


def add(tree, record, kind, name, text):
    before = tree.root
    root = tree.append(kind, name, text)
    source = tree.source(root, tree.node(root).count - 1)
    record(
        dict(
            action="append",
            key=source.key,
            root=root,
            before=before,
            name=name,
            kind=kind,
            size=source.size,
            pages=sum(x.kind == "page" for x in tree.walk(source.key)),
        )
    )
    if tree.read(source.key) != (text.encode() if isinstance(text, str) else text):
        raise AssertionError("Original mismatch")
    record(dict(action="verify", key=source.key, root=root, name=name, size=source.size))
    return root


def build(folder, model):
    name, text = next(iter(novels().items()))
    record = Recorder(folder, "book-index")
    with ContentTree(folder / "book.db", page_bytes=3000) as tree:
        root = tree.root or add(tree, record, "file", name, text)
        reader = ContentReader(tree, LocalChat(model), profile=model, record=record)
        reader.index(root)
        record(dict(action="ready", key=root, root=root, profile=reader.profile))


# The answers and supporting strings are for evaluation only.
# No build, search or navigation function receives them.
QUESTIONS = {
    "wheels": (
        "When the Tin Woodman built a truck, how many wheels did it have and what did he make them from?",
        "Four wheels made from short pieces of a large tree trunk.",
        ["made the four wheels out of short pieces of a big tree trunk"],
    ),
    "mice": (
        "Why did the Queen of the Field Mice owe the Tin Woodman a favor, and how did her subjects help rescue the Lion?",
        "He saved her from a Wildcat. The mice pulled the Lion on a truck using strings.",
        ["killed the Wildcat and saved my life", "fasten the mice to the truck"],
    ),
    "city": (
        "Why does the Emerald City look green to visitors, and why did Oz arrange that?",
        "Green spectacles make everything look green. Oz wanted the appearance to fit the name.",
        ["to make the name fit better I put green spectacles"],
    ),
}


def compare(folder, model, case, mode, window):
    from myrmia import PassageIndex

    question, expected, anchors = QUESTIONS[case]
    name, text = next(iter(novels().items()))
    record = Recorder(folder, f"book-{case}-{mode}-{window}")
    with ContentTree(folder / "book.db") as tree:
        key = tree.snapshot(1)
        reader = ContentReader(tree, LocalChat(model), profile=model, window=window, record=record)
        if not tree.summary(key, reader.profile) or tree.read(key) != text.encode():
            raise ValueError("Finish the guide to the original book first.")
        record(
            dict(
                action="study",
                key=key,
                question=question,
                mode=mode,
                window=window,
                profile=reader.profile,
            )
        )
        if mode == "tree":
            answer = reader.ask(key, question)
        else:
            if mode == "full":
                evidence = text
            else:
                ranks = PassageIndex({name: text}, section_bytes=620).search(question, 24)
                evidence = ""
                for item in ranks:
                    proposed = evidence + item.render() + "\n"
                    if len((proposed + question).encode()) + 900 <= window:
                        evidence = proposed
            answer = reader.answer(key, question, evidence)
            record(dict(action="result", key=key, text=answer))
        events = read_events(record.path)
        original = [
            e["prompt"] for e in events if e["action"] == ("read" if mode == "tree" else "answer")
        ]
        if not all(a in text for a in anchors):
            raise AssertionError("Invalid reference")
        record(
            dict(
                action="check",
                key=key,
                reference=expected,
                anchors=[
                    dict(
                        text=a,
                        seen=any(a in p for p in original),
                        offset=text.encode().index(a.encode()),
                    )
                    for a in anchors
                ],
            )
        )


def chat(folder, model):
    record = Recorder(folder, "conversation")
    with ContentTree(folder / "conversation.db", page_bytes=3000) as tree:
        reader = ContentReader(tree, LocalChat(model), profile=model, record=record)
        add(
            tree,
            record,
            "prompt",
            "Monday",
            "I left the spare key in the blue mug. Please remember where it is.",
        )
        add(tree, record, "tool", "Garden log", "I watered the basil on the kitchen windowsill.")
        root = add(tree, record, "prompt", "Thursday", "Where is the spare key?")
        first = reader.ask(root, "Where is the spare key?")
        add(tree, record, "response", "Thursday reply", first)
        update = add(
            tree,
            record,
            "prompt",
            "Friday",
            "I moved everything from the blue mug into the green tin.",
        )
        reader.index(update)
        q = "Where is the spare key now? Explain how its location changed."
        add(tree, record, "prompt", "Saturday", q)
    with ContentTree(folder / "conversation.db") as tree:
        record(dict(action="restart", key=tree.root, root=tree.root))
        reader = ContentReader(tree, LocalChat(model), profile=model, record=record)
        answer = reader.ask(tree.root, q)
        add(tree, record, "response", "Saturday reply", answer)
        record(
            dict(
                action="check",
                key=tree.root,
                reference="The key moved from the blue mug to the green tin.",
            )
        )


def prompt(folder, model):
    record = Recorder(folder, "long-prompt")
    text = next(iter(novels().values()))
    body = text[: text.index("Chapter 4\n")]
    original = (
        "Please read these opening chapters. I have a question after the text.\n\n"
        + body
        + "\n\nWho carried Dorothy’s house away? What happened to the house when it landed, and who was under it?"
    )
    with ContentTree(folder / "long-prompt.db", page_bytes=2850) as tree:
        key = add(tree, record, "prompt", "Reading request", original)
        reader = ContentReader(tree, LocalChat(model), profile=model, record=record)
        answer = reader.ask_prompt(key, key)
        add(tree, record, "response", "Reply", answer)
        record(
            dict(
                action="check",
                key=tree.root,
                reference="A cyclone carried the house. It landed on the Wicked Witch of the East, killing her.",
            )
        )


def full_prompt(folder, model):
    """Measure the same original as a single user message in a larger window."""
    record = Recorder(folder, "full-prompt")
    with ContentTree(folder / "long-prompt.db") as tree:
        key = tree.snapshot(1)
        text = tree.read(key).decode()
        reader = ContentReader(tree, LocalChat(model), profile=model, window=65536, record=record)
        record(dict(action="request", key=key, root=key, mode="full"))
        answer = reader._call("direct", key, "1", text, 320)
        record(dict(action="result", key=key, text=answer))


def collection(folder):
    record = Recorder(folder, "collection")
    books = novels(True)
    with ContentTree(folder / "collection.db", page_bytes=3000) as tree:
        for name, text in books.items():
            add(tree, record, "file", name, text)
    with ContentTree(folder / "collection.db") as tree:
        record(dict(action="restart", key=tree.root, root=tree.root))
        for i, (name, text) in enumerate(books.items()):
            source = tree.source(tree.snapshot(i + 1), i)
            if source.name != name or tree.read(source.key) != text.encode():
                raise AssertionError("Reopened source mismatch")
        record(
            dict(
                action="recover",
                key=tree.root,
                root=tree.root,
                size=tree.node(tree.root).size,
                count=len(books),
            )
        )


def recheck(folder, model, case, mode):
    """Keep original trials and record the incremental cost of a second look."""
    base = f"book-{case}-tree-4096"
    original = read_events(folder / (base + ".jsonl"))
    if original[-1]["action"] != "check":
        raise ValueError("Complete the original question first")
    record = Recorder(folder, f"book-{case}-{mode}-4096")
    with ContentTree(folder / "book.db") as tree:
        key = tree.snapshot(1)
        q = original[0]["question"]
        draft = next(e["text"] for e in reversed(original) if e["action"] == "result")
        record(dict(action="review", key=key, base=base, mode=mode, question=q, text=draft))
        reader = ContentReader(tree, LocalChat(model), profile=model, window=4096, record=record)
        result = reader.recheck(key, q, draft, original, match_words=mode == "context")
        record(dict(action="result", key=key, text=result))
        passages = []
        for event in read_events(record.path):
            if event["action"] == "reopen":
                passages.append(tree.read(event["key"], event["start"], event["end"]).decode())
        anchors = [
            dict(a, seen=any(a["text"] in part for part in passages))
            for a in original[-1]["anchors"]
        ]
        record(dict(action="check", key=key, reference=original[-1]["reference"], anchors=anchors))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument(
        "--only",
        nargs="+",
        default=[
            "collection",
            "index",
            "chat",
            "prompt",
            "direct",
            "compare",
            "recheck",
            "context",
        ],
    )
    args = parser.parse_args()
    folder = args.folder
    folder.mkdir(parents=True, exist_ok=True)
    for name in args.only:
        db_name = {"collection": "collection", "chat": "conversation", "prompt": "long-prompt"}.get(
            name
        )
        if db_name and (folder / (db_name + ".db")).exists():
            raise ValueError("Choose a new folder to avoid changing an existing recording.")
        if name == "index":
            build(folder, args.model)
        elif name == "collection":
            collection(folder)
        elif name == "chat":
            chat(folder, args.model)
        elif name == "prompt":
            prompt(folder, args.model)
        elif name == "direct":
            if not (folder / "full-prompt.jsonl").exists():
                full_prompt(folder, args.model)
        elif name in ("recheck", "context"):
            for case in QUESTIONS:
                if not (folder / f"book-{case}-{name}-4096.jsonl").exists():
                    recheck(folder, args.model, case, name)
        elif name == "compare":
            for mode, window in [
                ("tree", 4096),
                ("search", 4096),
                ("full", 229376),
                ("search", 3072),
                ("tree", 3072),
            ]:
                for case in QUESTIONS:
                    target = folder / f"book-{case}-{mode}-{window}.jsonl"
                    if not target.exists():
                        compare(folder, args.model, case, mode, window)
        else:
            raise ValueError(name)


if __name__ == "__main__":
    main()
