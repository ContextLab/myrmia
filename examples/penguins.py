"""Compare mean body mass by species, keeping every measured bird in the denominator."""

import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from myrmia import Client

DATA = Path(__file__).with_name("data") / "penguins.csv"


def measure(request):
    (source,) = Path(request.workspace).glob("*.csv")
    with source.open() as stream:
        rows = list(csv.DictReader(stream))
    values = [int(r["body_mass_g"]) for r in rows if r["body_mass_g"] != "NA"]
    return json.dumps([source.stem, len(values), sum(values)])


def rank(request):
    rows = []
    for path in Path(request.workspace).glob("child-*.txt"):
        species, count, grams = json.loads(path.read_text())
        rows.append((grams / count, species, count))
    return "\n".join(
        f"{name}: {mean:.1f} g (n={n})" for mean, name, n in sorted(rows, reverse=True)
    )


with TemporaryDirectory() as tmp, Client(tmp) as client:
    reader = client.scripted("measure", measure)
    owner = client.scripted("rank", rank)
    with DATA.open() as source:
        records = list(csv.DictReader(source))
    jobs = []
    # Fixed reference totals for this edition, independent of the worker outputs.
    for name, count, grams in [
        ("Adelie", 151, 558800),
        ("Gentoo", 123, 624350),
        ("Chinstrap", 68, 253850),
    ]:
        path = Path(tmp, name + ".csv")
        with path.open("w", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(row for row in records if row["species"] == name)
        jobs.append(
            dict(
                id=name,
                goal=f"Measure {name}",
                worker=reader,
                inputs=[str(path)],
                expected=dict(name="response.txt", content=json.dumps([name, count, grams])),
            )
        )
    expected = "Gentoo: 5076.0 g (n=123)\nChinstrap: 3733.1 g (n=68)\nAdelie: 3700.7 g (n=151)"
    root = dict(
        id="report",
        worker=owner,
        goal="Rank by mean body mass",
        children=[j["id"] for j in jobs],
        expected=dict(name="response.txt", content=expected),
    )
    run = client.submit_plan(root["goal"], dict(root=root, tasks=jobs), max_calls=4).wait(10)
    assert run.status == "completed", run.snapshot()["run"]["error"]
    print(run.artifacts()[0].read_text())
