"""Predeclared exact target/source line coverage. No model calls."""

from pathlib import Path
import tempfile
import random

from myrmia.documents import excerpts


def score(q, targets, amendments, cap):
    with tempfile.TemporaryDirectory() as d:
        paths = []
        for k, v in q["files"].items():
            p = Path(d) / k
            p.write_text(v)
            paths.append(p)
        got = excerpts(paths, q["prompt"] + " " + q["prompt"], cap)
        assert len(got.encode()) <= cap
        return [
            sum(x in got for x in targets),
            sum(x in got for x in amendments),
            int(all(x in got for x in targets + amendments)),
        ]


def generated(seed):
    rng = random.Random(seed)
    ids = [f"W-{i:03d}" for i in range(120)]
    chosen = rng.sample(ids, 5)
    query = (
        "Prepare the delivery list showing quantities and destination for "
        + ", ".join(chosen)
        + ". Apply the attached updates."
    )
    items = {}
    target = []
    updates = []
    for name, col in [("orders", "quantity"), ("route", "destination")]:
        rng.shuffle(ids)
        vals = [
            x
            + "\t"
            + str(rng.randrange(10, 99))
            + "\t"
            + col
            + " code "
            + str(rng.randrange(1000, 9999))
            for x in ids
        ]
        items[name + ".tsv"] = "ID\tvalue\tfield\n" + "\n".join(vals)
        target.extend(v for v in vals if v.split("\t")[0] in chosen)
    rng.shuffle(ids)
    notes = []
    for x in ids:
        v = f"{x} was listed on the early sheet. Correction: replace the previous delivery destination with site {rng.randrange(1000, 9999)}."
        if x in chosen:
            updates.append(v)
        notes.append(v)
    items["updates.txt"] = "\n".join(notes)
    return dict(files=items, prompt=query), target, updates


if __name__ == "__main__":
    for cap in (960, 3200):
        rows, updates, complete = map(sum, zip(*(score(*generated(i), cap) for i in range(24))))
        print(f"{cap} bytes, {rows}/240 rows, {updates}/120 updates, {complete}/24 complete")
