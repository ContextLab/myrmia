"""Check every added range against the original tree before measuring coverage."""

from collections import defaultdict
from hashlib import sha256
import csv
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from check_second_reading import contains, coord, union
from examples.content.record import MODEL
from myrmia.content_access import Range
from myrmia.content_navigator import ContentNavigator
from myrmia.content_reader import ollama_tokenizer
from myrmia.content_work import Job
from reopen_recording import closed, opened, require
from score_draft_check import hit, read_rows
from second_reading import check


def verify(root, folder):
    closed(root)
    count = ollama_tokenizer(MODEL)
    seals = [json.loads((folder / d / "seal.json").read_bytes()) for d in ("first", "second")]
    require(seals[0] == seals[1] and len(seals[0]) == 40)
    audited = root.parent / "reopen" / "audited"
    checks = json.loads((audited / "seal.json").read_bytes())
    require({t + ".json" for t in seals[0]} == set(checks))
    for tag, expected in seals[0].items():
        name = tag + ".json"
        raw = (folder / "first" / name).read_bytes()
        require(
            raw == (folder / "second" / name).read_bytes() and sha256(raw).hexdigest() == expected
        )
        p = json.loads(raw)
        other = (audited / name).read_bytes()
        require(sha256(other).hexdigest() == checks[name])
        packet = json.loads(other)
        require(all(packet[k] == p[k] for k in ("seen", "shared", "root")))
        matches = {coord(a) for a in packet["matches"]}
        chosen = list(map(coord, p["selected"]))
        direct = list(map(coord, p["direct"]))
        require(
            set(chosen) <= matches
            and set(direct) == {coord(a) for a in packet["matches"] if a["direct"]}
        )
        original = list(map(coord, p["seen"]))
        shared = list(map(coord, p["shared"]))
        known = original + shared
        job = Job(packet["goal"])
        prefix = job.prompt(
            "The request and ordered excerpts from original inputs. Some text was omitted. Bracketed labels identify each entry and its original byte offsets."
        )
        suffix = ContentNavigator._reminder(SimpleNamespace(room=2816, count=count), job)
        with opened(root / "study" / (tag + ".db")) as tree:
            for key in ("original", "2816", "3008"):
                v = p[key]
                refs = [Range(**r) for r in v["ranges"]]
                parts = []
                for ref in refs:
                    check(tree, p["root"], ref)
                    parts.append(ref.label() + tree.read(ref.key, ref.start, ref.end).decode())
                require(prefix + "".join(parts) + suffix == v["prompt"])
                require(
                    count(v["prompt"]) == v["tokens"] <= int(key if key != "original" else 2816)
                )
                observed = list(map(coord, v["ranges"]))
                listed = original + [coord(step["range"]) for step in v["log"] if step["fits"]]
                require(observed == union(listed) and all(contains(r, observed) for r in original))
                if key == "original":
                    require(observed == original)
                    continue
                yield (
                    tag,
                    key,
                    known,
                    observed + shared,
                    chosen,
                    direct,
                    sorted(matches),
                    p["original"]["tokens"],
                    v["tokens"],
                    v["prompt"] != p["original"]["prompt"],
                )


def report(verified, marks):
    for tag, key, old, new, selected, direct, matches, earlier, now, changed in verified:
        group = defaultdict(list)
        for r in marks:
            if r["case"] + "-" + r["method"] != tag:
                continue
            place = tuple(int(r[k]) for k in ("entry", "start", "end"))
            require(contains(place, old) == (r["coverage"] == "full"))
            group[r["part"]].append(place)

        def full(refs):
            return sum(contains(t, refs) for part in group.values() for t in part)

        def partial(refs):
            return sum(
                hit(t, refs, []) and not contains(t, refs) for part in group.values() for t in part
            )

        def joint(refs):
            return sum(all(contains(t, refs) for t in part) for part in group.values())

        def missing(records, refs):
            return sum(not contains(t, refs) for t in records)

        def reaches(records):
            return [(k, t) for k, ts in group.items() for t in ts if hit(t, records, old)]

        touched = reaches(new)
        yield dict(
            case=tag[:2],
            method=tag[-1],
            room=key,
            changed=int(changed),
            before=earlier,
            after=now,
            selected=len(selected),
            selected_before=missing(selected, old),
            selected_after=missing(selected, new),
            direct=len(direct),
            direct_before=missing(direct, old),
            direct_after=missing(direct, new),
            marks=sum(map(len, group.values())),
            full_before=full(old),
            full_after=full(new),
            partial_before=partial(old),
            partial_after=partial(new),
            together_before=joint(old),
            together_after=joint(new),
            reader_hits=len(reaches(matches)),
            writer_gains=len(touched),
            added=" ".join(f"{k}/{i}@{a}-{b}" for k, (i, a, b) in touched),
        )


if __name__ == "__main__":
    table = list(verify(*map(Path, sys.argv[1:])))
    rows = list(report(table, read_rows(Path(__file__).with_name("fresh-passages.csv"))))
    require(len(rows) == 80)
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
