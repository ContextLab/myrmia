"""Measure original recovery and prompt handling separately, without inference."""

import argparse
from collections import Counter
import json
import hashlib
import random
import tempfile
import time
import tracemalloc
from pathlib import Path
from myrmia import ContentNavigator, ContentReader, ContentTree


def stream():
    """Profile a single streamed turn. Empty reader suggestions isolate framing costs."""
    unit = b"  Simple ordinary words, seed 29. A paragraph has two lines.\nNow it has a second.\n\n"
    calls = Counter()
    largest = covered = 0

    def count(text):
        nonlocal largest
        size = len(text.encode())
        largest = max(largest, size)
        return size

    def record(event):
        nonlocal covered
        calls[event["action"]] += 1
        if event["action"] == "open":
            assert event["start"] <= covered
            covered = event["end"]

    def empty(prompt, limit, window):
        return dict(text="[]", input_tokens=len(prompt.encode()), output_tokens=2, finish="stop")

    with tempfile.TemporaryDirectory() as tmp, ContentTree(Path(tmp) / "run.db") as tree:
        reader = ContentReader(tree, empty, profile="offline", window=4096, record=record)
        worker = ContentNavigator(reader, count)
        with tempfile.TemporaryFile() as source:
            for _ in range(8192):
                source.write(unit)
            size = source.tell()
            source.seek(0)
            tracemalloc.start()
            try:
                worker.turn_stream(source)
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
            assert size == covered == tree.node(tree.snapshot(1)).size
            source.seek(0)
            for part in tree.chunks(tree.snapshot(1)):
                assert source.read(len(part)) == part
            assert not source.read(1)
    print(
        json.dumps(
            dict(
                inference=False,
                verified_bytes=size,
                largest_counted_bytes=largest,
                peak_traced_bytes=peak,
                instructions=calls["extract"],
                readings=calls["gather"],
            )
        )
    )


def branches(lookup, entries):
    """Traverse only through worker commands, comparing against the independent inputs."""
    visits = Counter()
    cursor = [0] * len(entries)
    occurrences = []

    def visit(path):
        (item,) = lookup("branch", path=path)["items"]
        visits["nodes"] += 1
        first, last = item["first_source"], item["last_source"]
        assert first == len(occurrences) + (0 if item["kind"] in ("page", "pages") else 1)
        if item["kind"] != "history":
            assert first == last == item["source"]["source"]
            if item["kind"] not in ("page", "pages"):
                occurrences.append(first)
            assert cursor[first - 1] == item["start"]
        if item["kind"] == "page":
            visits["leaves"] += 1
            command = dict(action="page", path=path)
            while command:
                result = lookup(**command)
                (part,) = result["items"]
                start, stop = part["text_start"], part["text_end"]
                assert start == cursor[first - 1] < stop <= min(start + 1024, item["end"])
                assert part["text"].encode() == entries[first - 1][start:stop]
                visits["reads"] += 1
                visits["bytes"] += stop - start
                cursor[first - 1] = stop
                command = result["next"]
        for i in range(1, item["children"] + 1):
            visit(f"{path}.{i}")
        assert last == len(occurrences)
        if item["kind"] != "history":
            assert cursor[first - 1] == item["end"]

    visit("1")
    assert occurrences == list(range(1, len(entries) + 1))
    assert cursor == list(map(len, entries))
    return dict(visits)


def lookup():
    """Compare paginated lookups to a separate scan of the original input bytes."""
    from examples.books import novels
    from myrmia import ContentLookup

    rng = random.Random(831)
    books = novels(full=True)
    data = [s.encode() for s in books.values()]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "books.db"
        with ContentTree(path) as tree:
            for name, original in books.items():
                tree.append("file", name, original)
            root = tree.root
            prompt = ("🦋" * 400000 + "ê " * 131071 + "🌍").encode()
            tree.append("prompt", "long", prompt)
            later = [f"later {i}".encode() for i in range(1000)]
            for i, value in enumerate(later):
                last = tree.append("response" if i % 2 == 0 else "prompt", str(i), value)
        with ContentTree(path) as tree:
            assert tree.root == last
            old = ContentLookup(tree, root)
            current = ContentLookup(tree, last)
            assert old("find", text="later 999")["items"] == []
            assert current("find", source=15, text="later 999")["items"][0]["source"] == 1015
            assert current("find", source=15, text="🌍")["items"][0]["match_end"] == len(prompt)
            total = 0
            for n, raw in enumerate([*data, prompt], 1):
                command = dict(action="read", source=n)
                end = 0
                while command:
                    page = current(**command)
                    (item,) = page["items"]
                    assert item["source"] == n and item["start"] == end < item["end"] <= end + 1024
                    end = item["end"]
                    assert item["text"].encode() == raw[item["start"] : end]
                    command = page["next"]
                assert end == len(raw)
                total += end
            queries = ["Tin Woodman", "Nome King", "Powder of Life"]
            for raw in data:
                for _ in range(3):
                    start = rng.randrange(len(raw) - 64)
                    queries.append(raw[start : start + 32].decode(errors="ignore"))
            hits = pages = 0
            for q in queries:
                expected = []
                for n, raw in enumerate(data, 1):
                    pos = raw.find(q.encode())
                    while pos >= 0:
                        expected.append((n, pos))
                        pos = raw.find(q.encode(), pos + 1)
                seen = []
                command = dict(action="find", text=q)
                while command:
                    page = old(**command)
                    pages += 1
                    assert len(page["items"]) <= 3
                    for item in page["items"]:
                        raw = data[item["source"] - 1]
                        assert raw[item["start"] : item["end"]] == item["text"].encode()
                        assert raw[item["match_start"] : item["match_end"]] == q.encode()
                        seen.append((item["source"], item["match_start"]))
                    command = page["next"]
                assert seen == expected
                hits += len(seen)
            print(
                json.dumps(
                    dict(
                        books=len(data),
                        prompt_bytes=len(prompt),
                        bytes_recovered=total,
                        later_messages=1000,
                        queries=len(queries),
                        pages=pages,
                        verified_hits=hits,
                        hierarchy=branches(current, [*data, prompt, *later]),
                    )
                )
            )


def main():
    started = time.monotonic()
    rng = random.Random(348)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "tree.db"
        src = Path(tmp) / "prompt"
        with src.open("wb") as f:
            for i in range(65536):
                f.write(f"{i:08d} λ🦋 ".encode() + rng.randbytes(384).hex().encode() + b"\r\n")
        checksum = hashlib.sha256()
        with ContentTree(path, page_bytes=6000) as tree, src.open("rb") as data:
            first = tree.append("prompt", "long prompt", data)
            for i in range(10000):
                key = tree.append(("prompt", "response", "tool")[i % 3], str(i), f"message {i}")
        with ContentTree(path) as tree, src.open("rb") as data:
            assert tree.root == key and tree.snapshot(1) == first
            for part in tree.chunks(tree.source(key, 0).key):
                assert data.read(len(part)) == part
                checksum.update(part)
            assert data.read() == b""
            for i in range(10000):
                assert tree.read(tree.source(key, i + 1).key) == f"message {i}".encode()
            for i in range(250):
                offset = rng.randrange(src.stat().st_size - 5000)
                data.seek(offset)
                assert tree.read(first, offset, offset + 5000) == data.read(5000)
            print(
                json.dumps(
                    dict(
                        verified=True,
                        size=src.stat().st_size,
                        entries=tree.node(key).count,
                        levels=tree.node(key).level,
                        ranges=250,
                        sha256=checksum.hexdigest(),
                        seconds=time.monotonic() - started,
                    )
                )
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    check = parser.add_mutually_exclusive_group()
    check.add_argument("--lookup", action="store_true", help="Check original reads and searches")
    check.add_argument("--stream", action="store_true", help="Measure a streamed turn instead")
    args = parser.parse_args()
    if args.lookup:
        lookup()
    elif args.stream:
        stream()
    else:
        main()
