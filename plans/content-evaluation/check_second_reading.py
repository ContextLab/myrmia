"""Check sealed views independently and measure intact and joint passage coverage."""

from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

from examples.content.record import MODEL
from myrmia.content_reader import ollama_tokenizer
from myrmia.content_access import Range
from reopen_recording import MODES, closed, opened, require


def coord(d):
    return d["ordinal"], d["start"], d["end"]


def contains(target, refs):
    i, a, b = target
    return any(i == j and lo <= a and b <= hi for j, lo, hi in refs)


def union(refs):
    joined = []
    for i, a, b in sorted(refs):
        if joined and joined[-1][0] == i and joined[-1][2] >= a:
            _, lo, hi = joined.pop()
            joined.append((i, lo, max(hi, b)))
        else:
            joined.append((i, a, b))
    return joined


def size(refs):
    return sum(b - a for _, a, b in union(refs))


def load(root, folder):
    """Check every body and reconstruct the intended byte sets without using marks."""
    closed(root)
    count = ollama_tokenizer(MODEL)
    hashes = json.loads((folder / "seal.json").read_text())
    require(set(hashes) == {f"{k}{i}-{m}.json" for k in "pbch" for i in range(1, 6) for m in "BO"})
    checked = {}
    for name, digest in hashes.items():
        data = (folder / name).read_bytes()
        require(sha256(data).hexdigest() == digest)
        packet = json.loads(data)
        with opened(root / "study" / (name[:-5] + ".db")) as tree:
            # This check uses full source bytes only on these finite, closed requests.
            originals = {
                i: (node, tree.read(node.key))
                for i, node in enumerate(tree.sources(packet["root"]), 1)
                if node.kind != "binary" and node.size
            }
            shared = list(map(coord, packet["shared"]))
            writer = shared + list(map(coord, packet["seen"]))
            for mode in MODES:
                anchors = [coord(r) for r in packet["matches"] if mode != "direct" or r["direct"]]
                missed = [r for r in anchors if not contains(r, writer)]
                if mode == "all":
                    expected = [(i, 0, len(body)) for i, (_, body) in originals.items()]
                else:
                    expected = []
                    for i, a, b in missed:
                        _, body = originals[i]
                        lo, hi = max(0, a - 640), min(b + 640, len(body))
                        while body[lo] & 192 == 128:
                            lo += 1
                        while hi < len(body) and body[hi] & 192 == 128:
                            hi -= 1
                        expected.append((i, lo, hi))
                messages = packet["modes"][mode]
                batches = []
                tokens = 0
                for message in messages:
                    text = message["prompt"]
                    require(count(text) == message["tokens"] <= 2816)
                    tokens += message["tokens"] + 23
                    data_frame = (
                        "\n\nRequest\n"
                        + packet["goal"]
                        + "\n\nDraft\n"
                        + packet["draft"]
                        + "\n\nOriginals\n"
                    )
                    cursor = text.index(data_frame) + len(data_frame)
                    batch = []
                    for d in message["ranges"]:
                        i, a, b = coord(d)
                        src, body = originals[i]
                        require(
                            src.key == d["key"]
                            and src.kind == d["kind"]
                            and src.name[:96] == d["name"]
                        )
                        require(0 <= a < b <= len(body))
                        label = Range(**d).label()
                        value = label + body[a:b].decode()
                        require(text.startswith(value, cursor))
                        cursor += len(value)
                        batch.append((i, a, b))
                    require(batch and text.startswith("\n\nEnd of originals.", cursor))
                    batches.append(batch)
                shown = [r for batch in batches for r in batch]
                require(shown == sorted(shown) and union(shown) == union(expected))
                for (i, a, b), (j, c, d) in zip(shown, shown[1:]):
                    if i == j:
                        require(c > a and d > b and b - c <= min(1024, (b - a) // 2))
                info = dict(
                    case=name[:2],
                    method=name[3],
                    writer=packet["writer"],
                    mode=mode,
                    matches=len(anchors),
                    omitted=len(missed),
                    messages=len(messages),
                    inputs=tokens,
                    new_bytes=size(shown + writer) - size(writer),
                    failures=0,
                )
                checked[name[:-5], mode] = (info, [writer] + [shared + b for b in batches])
    return checked


def score(checked, marks):
    by_run = defaultdict(list)
    for mark in marks:
        tag = mark["case"] + "-" + mark["method"]
        info, batches = checked[tag, "all"]
        target = tuple(int(mark[k]) for k in ("entry", "start", "end"))
        require(int(mark["writer"]) == info["writer"])
        require(contains(target, batches[0]) == (mark["coverage"] == "full"))
        by_run[tag].append((mark["part"], target))
    require(set(by_run) == {f"{k}{i}-{m}" for k in "bch" for i in range(1, 6) for m in "BO"})
    for tag in by_run:
        require(Counter(by_run[tag]) == Counter(by_run[tag[:-1] + "B"]))
    for method, expected in [("B", 67), ("O", 65)]:
        runs = [tag for tag in by_run if tag.endswith(method)]
        require(sum(len(by_run[tag]) for tag in runs) == 95)
        require(
            sum(contains(t, checked[tag, "all"][1][0]) for tag in runs for _, t in by_run[tag])
            == expected
        )
    for (tag, mode), (info, batches) in checked.items():
        rows = by_run[tag]
        combined = union([r for batch in batches for r in batch])

        def together(part, windows):
            return any(all(contains(t, b) for k, t in rows if k == part) for b in windows)

        parts = {k for k, _ in rows}

        def reached(t, how):
            return any(contains(t, b) for b in checked[tag, how][1])

        def where(t):
            return f"{t[0]}@{t[1]}-{t[2]}"

        unmet = [(k, t) for k, t in rows if not reached(t, mode)]
        yield dict(
            **info,
            marks=len(rows),
            before=sum(contains(t, batches[0]) for _, t in rows),
            intact=sum(any(contains(t, b) for b in batches) for _, t in rows),
            combined=sum(contains(t, combined) for _, t in rows),
            parts=len(parts),
            together_before=sum(together(k, batches[:1]) for k in parts),
            together=sum(together(k, batches) for k in parts),
            apart=" ".join(sorted(k for k in parts if not together(k, batches))),
            missed=" ".join(f"{k}/{where(t)}" for k, t in unmet),
            lost=" ".join(
                f"{k}/{where(t)}"
                for k, t in unmet
                if any(reached(t, m) for m in MODES[: MODES.index(mode)])
            ),
            missed_by_all=" ".join(
                f"{k}/{where(t)}" for k, t in unmet if not any(reached(t, m) for m in MODES)
            ),
        )


if __name__ == "__main__":
    validated = load(*map(Path, sys.argv[1:]))
    with Path(__file__).with_name("fresh-passages.csv").open() as source:
        rows = list(score(validated, csv.DictReader(source)))
    output = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    output.writeheader()
    output.writerows(rows)
